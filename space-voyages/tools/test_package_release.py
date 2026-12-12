"""Deterministic release/exclusion tests using synthetic PE/code fixtures only."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

import package_release as release


def pe(dll=False):
    raw = bytearray(256)
    raw[:2] = b'MZ'
    struct.pack_into('<I', raw, 0x3c, 128)
    raw[128:132] = b'PE\0\0'
    struct.pack_into('<H', raw, 132, 0x8664)
    struct.pack_into('<H', raw, 150, 0x2000 if dll else 2)
    return bytes(raw)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.mod = self.root / 'mod'
        self.build = self.root / 'build'
        self.runtime = self.root / 'runtime'
        for n in release.RUNTIME:
            path = self.runtime / n.removeprefix(release.BIN)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(pe(True) if n == release.CORE else b'text fixture')
        self.baker = self.runtime / 'space-voyages-assets.exe'
        for name in release.DOCS + release.HEADERS + release.EXAMPLES + release.TOOLS + release.SOURCE_ONLY:
            path = self.mod / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'authored synthetic source/document fixture\n')
        source_files = ('COPYING', 'LICENSE.md', 'THIRD_PARTY_NOTICES.md', 'editor/LICENSE', 'port/audio/spu.cpp',
                        'port/audio/sound_player.cpp', 'editor/disc.py', 'editor/port.py')
        vendor_manifest = {'schema': 1, 'project': 'OpenRAC', 'files': {}}
        for name in source_files:
            path = self.mod / release.VENDOR / name
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = b'synthetic corresponding source\n'
            path.write_bytes(raw)
            vendor_manifest['files'][name] = {'bytes': len(raw), 'sha256': release.digest(raw)}
        (self.mod / release.VENDOR / 'UPSTREAM.json').write_bytes(release.encoded(vendor_manifest))
        (self.mod / release.VENDOR / 'STANDALONE').write_bytes(b'source-only fixture\n')
        self.baker.write_bytes(pe())
        (self.build / release.DLL).parent.mkdir(parents=True)
        (self.build / release.DLL).write_bytes(pe(dll=True))
        self.manifest = {'format': 2, 'id': release.MOD_ID, 'version': release.VERSION, 'api': release.SDK_API,
                         'reads_games': ['rac1'], 'hooks': sorted(release.STOCK_HOOKS),
                         'plugin': {'windows-x86_64': release.DLL}, 'games': {'rac1': ['pal']}}
        (self.build / 'openrac-mod.json').write_bytes(release.encoded(self.manifest))
        (self.mod / 'openrac-mod.json').write_bytes(release.encoded(self.manifest))

    def tearDown(self):
        self.temporary.cleanup()

    def package(self, name='release'):
        out = self.root / name
        release.package(self.build, self.runtime, out, mod_root=self.mod)
        return out

    def test_artifacts_are_byte_reproducible_with_complete_corresponding_source(self):
        first = self.package('one')
        second = self.package('two')
        self.assertEqual({p.name: p.read_bytes() for p in first.iterdir()}, {p.name: p.read_bytes() for p in second.iterdir()})
        runtime = next(first.glob('*windows-x86_64.zip'))
        source = next(first.glob('*source.zip'))
        self.assertEqual(release.verify_archive(runtime)['game_asset_files'], 0)
        self.assertEqual(release.verify_archive(source)['kind'], 'source')
        with zipfile.ZipFile(source) as archive:
            self.assertIn('CMakeLists.txt', archive.namelist())
            self.assertIn('tools/audio_bake/main.cpp', archive.namelist())
            for name in ('official_assets', 'official_audio', 'official_renderer', 'official_travel'):
                self.assertIn(f'src/{name}.cpp', archive.namelist())
                self.assertIn(f'src/{name}.hpp', archive.namelist())
            for name in ('official_audio', 'official_renderer', 'official_travel'):
                self.assertIn(f'tests/{name}_test.cpp', archive.namelist())
            self.assertIn('tools/native_sdk_assets.py', archive.namelist())
            self.assertIn('tools/test_native_sdk_assets.py', archive.namelist())
            self.assertIn('docs/validation/stock-sdk42.json', archive.namelist())
            self.assertFalse(any(n.endswith(('.dll', '.exe')) for n in archive.namelist()))
        for path in (runtime, source):
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                self.assertFalse(any('official-client/' in name or 'client-bridge-tests/' in name or
                                     name.endswith(('space-scene.patch', 'prepare_client.py', 'check_manifest_compat.py',
                                                    'test_manifest_compat.py')) for name in names))
                report = json.loads(archive.read(release.AUDIT))
                self.assertEqual(report['sdk'], release.SDK_METADATA)
                self.assertEqual(report['content_audit']['stock_manifest'],
                                 {'api': release.SDK_API, 'hooks': sorted(release.STOCK_HOOKS)})
                self.assertEqual(report['validation_scope'], release.VALIDATION_SCOPE)
                if path == runtime:
                    self.assertIn('tools/prepare_local.py', names)
                    self.assertEqual(set(report['content_audit']['binaries']), release.BINARIES)
                    self.assertFalse(any('_internal/' in n or n.endswith(('.pyd', '.pyc')) for n in names))

    def test_untracked_qa_assets_and_private_sdk_are_never_discovered(self):
        for name in ('native-assets/font.png', 'support/sdk-1.14/openrac_mod.h', '.qa/private.bin', 'src/private_qa.cpp',
                     'tools/official-client/space-scene.patch', 'tools/official-client/prepare_client.py',
                     'tools/official-client/source.json', 'tools/client-bridge-tests/pcm_test.cpp'):
            path = self.mod / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'do not publish')
        (self.build / 'disc.iso').write_bytes(b'not a real disc')
        out = self.package()
        for path in out.glob('*.zip'):
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                self.assertFalse(any('private_qa' in name or '/sdk-1.14/' in name or name.endswith(('.png', '.iso', '.bin')) for name in names))

    def test_only_exact_x64_binary_names_and_no_asset_extensions_are_allowed(self):
        for name in ('font.rgba.bin', 'ship.glb', 'music.wav', 'disc.iso', 'cards/save.ps2', '.qa/trace.md', 'openrac.exe',
                     'tools/official-client/source.json', 'tools/client-bridge-tests/pcm_test.cpp',
                     'tools/space-scene.patch', 'tools/prepare_client.py', 'tools/check_manifest_compat.py',
                     'native-ready.txt', 'native-inventory.sha256'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.audit_entries({name: b'fixture'}, 'source')
        with self.assertRaises(ValueError):
            release.audit_entries({release.DLL: pe(True)}, 'source')
        with self.assertRaisesRegex(ValueError, 'DLL/EXE'):
            release.pe_x64(pe(False), dll=True)

    def test_runtime_rejects_reintroduction_of_frozen_dependencies_or_unknown_scripts(self):
        path = next(self.package().glob('*windows-x86_64.zip'))
        with zipfile.ZipFile(path) as archive:
            entries = {n: archive.read(n) for n in archive.namelist() if n not in (release.SUMS, release.AUDIT)}
        for name in ('_internal/python312.dll', 'PIL/_imaging.pyd', 'ucrtbase.dll', 'python.exe',
                     'base_library.zip', 'unreviewed.py'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.audit_entries({**entries, 'tools/windows-x86_64/' + name: b'fixture'}, 'runtime')
        del entries[release.HELPER]
        with self.assertRaisesRegex(ValueError, 'binary set'):
            release.audit_entries(entries, 'runtime')

    def test_packed_binary_wrong_kind_or_frozen_launcher_fails_before_publication(self):
        packed = bytearray(pe())
        struct.pack_into('<H', packed, 134, 1)
        packed[152:160] = b'UPX0\0\0\0\0'
        for raw, message in ((packed, 'UPX-packed'), (pe(True), 'DLL/EXE'),
                             (pe() + b'MEI\014\013\012\013\016', 'Frozen Python')):
            self.baker.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, message):
                self.package()
            self.assertFalse((self.root / 'release').exists())

    def test_corresponding_source_include_closure_and_readme_links(self):
        entries = {'tests/session_test.cpp': b'#include "ship_provider_session.inc"\n#include "openrac/openrac_mod.h"\n'}
        with self.assertRaisesRegex(ValueError, 'omits quoted include'):
            release.include_closure(entries)
        entries['tests/ship_provider_session.inc'] = b'/* synthetic included test */\n'
        self.assertEqual(release.include_closure(entries), 1)
        links = {'README.md': b'[guide](docs/QUICKSTART.md) [provider](examples/ship-provider)'}
        with self.assertRaisesRegex(ValueError, 'README link'):
            release.readme_links(links)
        links.update({'docs/QUICKSTART.md': b'text', 'examples/ship-provider/provider.c': b'code'})
        self.assertEqual(release.readme_links(links), 2)
        links['docs/QUICKSTART.md'] = b'legacy encoding \x97'
        with self.assertRaisesRegex(ValueError, 'UTF-8: docs/QUICKSTART.md'):
            release.markdown_links(links)

    def test_vendor_changes_are_rejected(self):
        path = self.mod / release.VENDOR / 'port/audio/spu.cpp'
        path.write_bytes(b'changed source')
        with self.assertRaisesRegex(ValueError, 'corresponding source changed'):
            self.package()

    def test_manifest_path_escape_and_overwriting_are_rejected(self):
        self.manifest['plugin'] = {'windows-x86_64': '../game.exe'}
        (self.build / 'openrac-mod.json').write_bytes(release.encoded(self.manifest))
        with self.assertRaisesRegex(ValueError, 'standalone Windows'):
            self.package()
        self.manifest['plugin'] = {'windows-x86_64': release.DLL}
        (self.build / 'openrac-mod.json').write_bytes(release.encoded(self.manifest))
        out = self.package()
        with self.assertRaisesRegex(ValueError, 'NEW directory'):
            release.package(self.build, self.runtime, out, self.mod)
        with self.assertRaisesRegex(ValueError, 'Unsafe archive'):
            release.safe_name('../game.iso')

    def test_only_exact_stock_api_version_hooks_and_transport_are_packaged(self):
        changes = (
            ('version', '0.9.0-preview.1', 'reviewed Space Voyages'),
            ('api', '1.20', 'stock-API'),
            ('reads_games', ['rac1', 'rac2'], 'disc permission'),
            ('hooks', ['rac1.space.transition', 'rac1.level.initialize_runtime', 'rac1.save.request_autosave'], 'official named hooks'),
            ('hooks', sorted(release.STOCK_HOOKS) + ['rac1.ship.travel_to'], 'official named hooks'),
            ('hooks', sorted(release.STOCK_HOOKS) + ['rac1.private.unreviewed'], 'official named hooks'),
            ('hooks', ['rac1.ship.travel_to', 'rac1.ship.init_transition', None], 'official named hooks'),
            ('vulkan_queue', True, 'private Vulkan transport'),
            ('assets', 'assets', 'bundled assets'),
            ('games', {'rac1': ['ntsc-u']}, 'PAL manifest'),
        )
        for target in (self.build, self.mod):
            path = target / 'openrac-mod.json'
            for key, value, message in changes:
                with self.subTest(target=target.name, key=key, value=value):
                    invalid = {**self.manifest, key: value}
                    path.write_bytes(release.encoded(invalid))
                    with self.assertRaisesRegex(ValueError, message):
                        self.package()
                    self.assertFalse((self.root / 'release').exists())
                    path.write_bytes(release.encoded(self.manifest))

    def test_archive_verification_rejects_rechecksummed_private_manifest_and_false_scope(self):
        path = next(self.package().glob('*windows-x86_64.zip'))
        with zipfile.ZipFile(path) as archive:
            original = {name: archive.read(name) for name in archive.namelist()}
        entries = dict(original)
        manifest = json.loads(entries['openrac-mod.json'])
        manifest['hooks'][0] = 'rac1.space.transition'
        entries['openrac-mod.json'] = release.encoded(manifest)
        report = json.loads(entries[release.AUDIT])
        report['files'] = release.inventory({name: raw for name, raw in entries.items() if name not in (release.AUDIT, release.SUMS)})
        entries[release.AUDIT] = release.encoded(report)
        entries[release.SUMS] = release.checksums({name: raw for name, raw in entries.items() if name != release.SUMS})
        tampered = self.root / 'private-manifest.zip'
        release.write_zip(tampered, entries)
        with self.assertRaisesRegex(ValueError, 'official named hooks'):
            release.verify_archive(tampered)

        entries = dict(original)
        report = json.loads(entries[release.AUDIT])
        report['validation_scope'] = 'Complete stock gameplay compatibility'
        entries[release.AUDIT] = release.encoded(report)
        entries[release.SUMS] = release.checksums({name: raw for name, raw in entries.items() if name != release.SUMS})
        false_scope = self.root / 'false-scope.zip'
        release.write_zip(false_scope, entries)
        with self.assertRaisesRegex(ValueError, 'manifest-only validation scope'):
            release.verify_archive(false_scope)

    def test_tampered_archive_payload_fails_checksum_verification(self):
        out = self.package()
        path = next(out.glob('*windows-x86_64.zip'))
        with zipfile.ZipFile(path) as archive:
            entries = {name: archive.read(name) for name in archive.namelist()}
        entries[release.DLL] += b'changed bytes'
        tampered = self.root / 'tampered.zip'
        release.write_zip(tampered, entries)
        with self.assertRaisesRegex(ValueError, 'SHA-256 inventory'):
            release.verify_archive(tampered)


if __name__ == '__main__':
    unittest.main()
