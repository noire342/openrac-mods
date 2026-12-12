#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build deterministic, audited Space Voyages code-only runtime/source archives.

  python tools/package_release.py --build-package build/package/space_voyages \
      --runtime build/runtime --out dist/space-voyages

The output directory must be new. No game installation, local cache or QA
directory is read. ZIP timestamps/order/permissions are fixed, so identical
input bytes produce identical artifacts. --verify checks an existing archive.
"""
from __future__ import annotations

import argparse
import build_runtime
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import struct
import tempfile
from urllib.parse import unquote, urlsplit
import zipfile

VERSION = '0.9.0-preview.6'
MOD_ID = 'space-voyages'
SDK_COMMIT = '77eb8339821ed5ad9ee2fabf0d81b83b970126b4'
SDK_API = '1.42'
STOCK_HOOKS = frozenset(('rac1.ship.travel_to', 'rac1.ship.init_transition', 'rac1.save.request_autosave'))
SDK_METADATA = {'repository': 'https://github.com/OpenRAC/OpenRAC', 'commit': SDK_COMMIT, 'interface': SDK_API}
VALIDATION_SCOPE = 'Stock manifest and code-only archive audit; no runtime or gameplay verification.'
MOD_ROOT = Path(__file__).resolve().parents[1]
DLL = 'lib/windows-x86_64/space_voyages.dll'
BIN = 'tools/windows-x86_64/'
HELPER = BIN + 'space-voyages-assets.exe'
CORE = BIN + 'python312.dll'
BINARIES = {DLL, HELPER, CORE}
RUNTIME = {HELPER, CORE} | {BIN + path for path in build_runtime.FILES}
VENDOR = 'tools/vendor/openrac/'
AUDIT = 'RELEASE-AUDIT.json'
SUMS = 'SHA256SUMS'
STAMP = (2026, 1, 1, 0, 0, 0)
FORBIDDEN_SUFFIXES = {'.bin', '.rgba', '.png', '.glb', '.gltf', '.wav', '.pcm', '.vag', '.iso', '.chd', '.dmp',
                      '.sav', '.srm', '.ps2', '.mcd', '.moddata', '.pdb', '.obj', '.lib', '.a', '.pyc', '.zip'}
TEXT_SUFFIXES = {'.md', '.txt', '.py', '.cpp', '.hpp', '.h', '.c', '.inc', '.json', '.tsv', '.yml', '.lock'}
FORBIDDEN_PARTS = {'.git', '.qa', '__pycache__', 'engine', 'support', 'native-levels', 'local-assets',
                   'native-assets', 'saves', 'cards', 'memcard', 'official-client', 'client-bridge-tests'}
FORBIDDEN_NAMES = {'cache-ready.txt', 'cache-inventory.sha256', 'asset-manifest.json', 'inventory.json', 'provenance.json',
                   'native-ready.txt', 'native-inventory.sha256', 'space-scene.patch', 'prepare_client.py',
                   'check_manifest_compat.py', 'test_manifest_compat.py'}
DOCS = ('README.md', 'LICENSE', 'CHANGELOG.md', 'sdk.lock', 'docs/QUICKSTART.md', 'docs/OFFICIAL_SDK.md',
        'docs/ASSET_PREPARATION.md', 'docs/SDK42.md', 'docs/SHIP_PROVIDERS.md', 'docs/API.md',
        'docs/CUSTOM_DESTINATIONS.md', 'docs/VELDIN_GARAGE.md', 'docs/ASSETS.md', 'docs/AUDIO.md',
        'docs/VALIDATION.md', 'docs/validation/stock-sdk42.json', 'docs/validation/sdk42-2026-12-03.json',
        'docs/validation/official-sdk-2026-11-22.json')
HEADERS = tuple('include/' + n for n in ('space_voyages_api.h', 'space_voyages_bridge.h', 'space_voyages_ships.h',
                                        'openrac_veldin_campaign_v1.h', 'openrac_veldin_campaign_v2.h', 'openrac_veldin_garage_v1.h'))
EXAMPLES = tuple('examples/ship-provider/' + n for n in ('CMakeLists.txt', 'LICENSE', 'openrac-mod.json', 'provider.c', 'README.md'))
TOOLS = tuple('tools/' + n for n in (
    'asset_runtime.py', 'build_runtime.py', 'audio_bake/asset_host.cpp', 'rgba_image.py',
    'asset_formats.py', 'asteroid_assets.py', 'audio_assets.py', 'batch_assets.py', 'build_assets.py',
    'flight_effects_assets.py', 'station_assets.py', 'weapon_assets.py', 'verify_assets.py', 'prepare_assets.py',
    'prepare_local.py', 'test_prepare_local.py', 'check_catalog.py', 'vendor_openrac.py', 'package_release.py', 'native_sdk_assets.py', 'test_native_sdk_assets.py', 'requirements-assets-build.txt',
    'audio_bake/CMakeLists.txt', 'audio_bake/main.cpp', 'test_asset_formats.py', 'test_asteroid_assets.py',
    'test_audio_assets.py', 'test_audio_distance_assets.py', 'test_batch_assets.py', 'test_flight_effects_assets.py',
    'test_prepare_assets.py', 'test_region_assets.py', 'test_station_assets.py', 'test_weapon_assets.py', 'test_package_release.py'))
SRC_NAMES = '''
asset_inventory.cpp asset_inventory.hpp asset_preparation.cpp asset_preparation.hpp assets.cpp assets.hpp
asteroid_contacts.cpp asteroid_contacts.hpp asteroid_field.cpp asteroid_field.hpp asteroid_hit_flash.hpp
asteroid_renderer.cpp asteroid_renderer.hpp boarding_timeline.hpp campaign_progress.cpp campaign_progress.hpp
catalog.cpp catalog.hpp client_api.hpp control_labels.hpp control_text.hpp destination_client.cpp destination_client.hpp
destination_gateway.cpp destination_gateway.hpp destination_route.hpp diagnostic_pilot.hpp diagnostic_scene_control.hpp
disc_binding.hpp flight.cpp flight.hpp flight_presentation.hpp garage_bridge.cpp garage_bridge.hpp
garage_destination_adapter.hpp garage_provider.hpp gl_api.hpp health_meter.hpp hud_text.hpp input_adapter.hpp math.hpp
mod.cpp native_ship_menus.hpp official_assets.cpp official_assets.hpp official_audio.cpp official_audio.hpp
official_renderer.cpp official_renderer.hpp official_travel.cpp official_travel.hpp
projectile_renderer.cpp projectile_renderer.hpp registered_destination.hpp
render_math.hpp renderer.cpp renderer.hpp reticle.hpp scene_audio.cpp scene_audio.hpp scene_audio_sdk.hpp sdk_services.hpp
ship_damage.cpp ship_damage.hpp ship_effects.cpp ship_effects.hpp ship_identity.hpp ship_pause.hpp ship_preference.hpp
ship_registry.cpp ship_registry.hpp space_combat.cpp space_combat.hpp travel_policy.hpp voyage.cpp voyage.hpp waypoint.hpp
'''.split()
TEST_NAMES = '''
asset_inventory_test.cpp asset_preparation_test.cpp assets_test.cpp asteroid_contacts_test.cpp asteroid_field_test.cpp
asteroid_renderer_test.cpp asteroid_voyage_test.cpp audio_assets_test.cpp boarding_timeline_test.cpp campaign_progress_test.cpp
campaign_progress_v2_test.cpp client_fixture.hpp control_text_test.cpp destination_client_test.cpp destination_gateway_test.cpp
destination_route_test.cpp diagnostic_pilot_test.cpp diagnostic_scene_control_test.cpp disc_binding_test.cpp effect_assets_test.cpp
flight_test.cpp garage_bridge_test.cpp garage_provider_fixture.c health_meter_test.cpp input_adapter_test.cpp native_ship_menus_test.cpp
official_audio_test.cpp official_renderer_test.cpp official_travel_test.cpp
presentation_test.cpp projectile_renderer_test.cpp render_math_test.cpp renderer_test.cpp reticle_test.cpp scene_audio_sdk_test.cpp
scene_audio_test.cpp sdk_bridge_test.cpp sdk_services_test.cpp session_audio_test.cpp session_destination_test.cpp session_test.cpp
ship_damage_test.cpp ship_effects_test.cpp ship_identity_test.cpp ship_preference_test.cpp ship_provider_session.inc ship_registry_test.cpp space_combat_test.cpp
voyage_test.cpp
'''.split()
SOURCE_ONLY = ('.gitattributes', 'CMakeLists.txt', 'openrac-mod.json') + tuple('src/' + n for n in SRC_NAMES) + tuple('tests/' + n for n in TEST_NAMES)
NATIVE_SUFFIXES = {'.dll', '.exe', '.pyd'}


def encoded(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + '\n').encode('utf-8')


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def safe_name(name):
    path = PurePosixPath(name)
    if not name or name.startswith('/') or '\\' in name or ':' in name or '..' in path.parts or path.as_posix() != name:
        raise ValueError('Unsafe archive path: ' + name)
    return path


def read_file(root, relative):
    safe_name(relative)
    original = root / relative
    path = original.resolve()
    if original.is_symlink() or not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError('Missing or aliased allowlisted source file: ' + relative)
    before = path.stat()
    raw = path.read_bytes()
    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise ValueError('Input changed while packaging: ' + relative)
    return raw


def pe_x64(raw, dll):
    if len(raw) < 128 or raw[:2] != b'MZ':
        raise ValueError('Expected an x64 Windows PE executable/library')
    at = struct.unpack_from('<I', raw, 0x3c)[0]
    if at + 24 > len(raw) or raw[at:at + 4] != b'PE\0\0':
        raise ValueError('Invalid Windows PE header')
    machine = struct.unpack_from('<H', raw, at + 4)[0]
    characteristics = struct.unpack_from('<H', raw, at + 22)[0]
    if machine != 0x8664 or bool(characteristics & 0x2000) != dll:
        raise ValueError('Expected the exact x64 DLL/EXE binary kind')


def unpacked_pe(raw, dll):
    pe_x64(raw, dll)
    at = struct.unpack_from('<I', raw, 0x3c)[0]
    count = struct.unpack_from('<H', raw, at + 6)[0]
    sections = at + 24 + struct.unpack_from('<H', raw, at + 20)[0]
    if count > 96 or sections + count * 40 > len(raw):
        raise ValueError('Invalid native PE section bounds')
    for offset in range(sections, sections + count * 40, 40):
        name = raw[offset:offset + 8].rstrip(b'\0').upper()
        if name.startswith((b'UPX', b'.UPX')):
            raise ValueError('UPX-packed native code is forbidden')


def vendor_entries(mod_root):
    manifest_raw = read_file(mod_root, VENDOR + 'UPSTREAM.json')
    manifest = json.loads(manifest_raw)
    if manifest.get('schema') != 1 or manifest.get('project') != 'OpenRAC' or not manifest.get('files'):
        raise ValueError('Missing audited OpenRAC source manifest')
    entries = {VENDOR + 'UPSTREAM.json': manifest_raw, VENDOR + 'STANDALONE': read_file(mod_root, VENDOR + 'STANDALONE')}
    for relative, expected in manifest['files'].items():
        raw = read_file(mod_root, VENDOR + relative)
        if len(raw) != expected['bytes'] or digest(raw) != expected['sha256']:
            raise ValueError('Vendored corresponding source changed: ' + relative)
        entries[VENDOR + relative] = raw
    required = ('COPYING', 'LICENSE.md', 'THIRD_PARTY_NOTICES.md', 'editor/LICENSE', 'port/audio/spu.cpp',
                'port/audio/sound_player.cpp', 'editor/disc.py', 'editor/port.py')
    if any(VENDOR + name not in entries for name in required):
        raise ValueError('Incomplete vendored corresponding source/licenses')
    return entries


def inventory(entries):
    return {name: {'bytes': len(raw), 'sha256': digest(raw)} for name, raw in sorted(entries.items())}


def checksums(entries):
    return ''.join(f'{digest(raw)}  {name}\n' for name, raw in sorted(entries.items())).encode('utf-8')


def include_closure(entries):
    """Every quoted C/C++ include must resolve inside the archive or the official SDK."""
    count = 0
    roots = ('.', 'src', 'include', 'tests', 'tools/vendor/openrac/port')
    for name, raw in entries.items():
        if PurePosixPath(name).suffix.lower() not in ('.c', '.cpp', '.h', '.hpp', '.inc'):
            continue
        for include in re.findall(rb'^\s*#\s*include\s*"([^"\r\n]+)"', raw, re.MULTILINE):
            target = include.decode('utf-8')
            if target.startswith('openrac/'):
                continue  # explicit external build dependency: the pinned official SDK
            search = (str(PurePosixPath(name).parent), *roots)
            candidates = [posixpath.normpath(posixpath.join(folder, target)) for folder in search]
            if not any(candidate in entries for candidate in candidates):
                raise ValueError(f'Corresponding source omits quoted include: {name} -> {target}')
            count += 1
    return count


def readme_links(entries):
    return markdown_links(entries, ('README.md',))


def markdown_links(entries, documents=None):
    count = 0
    # Vendored upstream license references describe that upstream repository;
    # they are preserved verbatim. Check all authored user/developer guides.
    if documents is None:
        documents = [n for n in entries if n.endswith('.md') and not n.startswith(VENDOR)]
    for document in documents:
        try:
            guide = entries[document].decode('utf-8')
        except UnicodeDecodeError as error:
            raise ValueError('Guide must be UTF-8: ' + document) from error
        for target in re.findall(r'(?<!!)\[[^\]]+\]\(([^)]+)\)', guide):
            target = target.strip('<>')
            link = urlsplit(target)
            if link.scheme or link.netloc or not link.path:
                continue
            relative = posixpath.normpath(posixpath.join(str(PurePosixPath(document).parent), unquote(link.path)))
            safe_name(relative)
            if relative not in entries and not any(name.startswith(relative.rstrip('/') + '/') for name in entries):
                raise ValueError(f'Guide/README link is absent from the archive: {document} -> {relative}')
            count += 1
    return count


def stock_manifest(manifest, kind):
    """Certify only the reviewed stock manifest, never gameplay compatibility."""
    if (manifest.get('format'), manifest.get('id'), manifest.get('version'), manifest.get('api')) != (
            2, MOD_ID, VERSION, SDK_API):
        raise ValueError(f'Expected the reviewed Space Voyages {VERSION} stock-API {SDK_API} manifest')
    if manifest.get('reads_games') != ['rac1']:
        raise ValueError('Automatic preparation needs exactly the rac1 disc permission')
    hooks = manifest.get('hooks')
    if not isinstance(hooks, list) or not all(isinstance(hook, str) for hook in hooks) or len(hooks) != len(STOCK_HOOKS) or set(hooks) != STOCK_HOOKS:
        raise ValueError('Stock manifest must declare exactly the three reviewed official named hooks')
    if manifest.get('games') != {'rac1': ['pal']} or 'vulkan_queue' in manifest or 'assets' in manifest:
        raise ValueError('Expected the stock R&C1 PAL manifest without private Vulkan transport or bundled assets')
    if kind == 'runtime' and manifest.get('plugin') != {'windows-x86_64': DLL}:
        raise ValueError('Expected the standalone Windows DLL manifest without bundled assets')
    return {'api': SDK_API, 'hooks': sorted(STOCK_HOOKS)}


def audit_entries(entries, kind):
    allowed_binaries = BINARIES if kind == 'runtime' else set()
    for name, raw in entries.items():
        path = safe_name(name)
        if any(part.lower() in FORBIDDEN_PARTS for part in path.parts) or path.name.lower() in FORBIDDEN_NAMES:
            raise ValueError('Private/cache/game-data path in release: ' + name)
        suffix = path.suffix.lower()
        if suffix in FORBIDDEN_SUFFIXES or '.rgba.' in path.name.lower():
            raise ValueError('Game/built asset extension is forbidden: ' + name)
        if suffix in NATIVE_SUFFIXES:
            if name not in allowed_binaries:
                raise ValueError('Unapproved binary in release: ' + name)
            unpacked_pe(raw, dll=name in (DLL, CORE))
            if b'MEI\014\013\012\013\016' in raw:
                raise ValueError('Frozen Python archives are not part of offline preparation')
        elif suffix not in TEXT_SUFFIXES and path.name not in ('LICENSE', 'COPYING', 'STANDALONE', SUMS, '.gitattributes'):
            raise ValueError('File is outside the release text/source allowlist: ' + name)
        elif b'\0' in raw:
            raise ValueError('Binary data disguised as source/text: ' + name)
    binaries = {name for name in entries if PurePosixPath(name).suffix.lower() in NATIVE_SUFFIXES}
    if binaries != allowed_binaries:
        raise ValueError('Release binary set is incomplete')
    manifest = stock_manifest(json.loads(entries['openrac-mod.json']), kind)
    vendor = json.loads(entries[VENDOR + 'UPSTREAM.json'])['files']
    expected = set(DOCS + HEADERS + EXAMPLES + TOOLS) | allowed_binaries | {'openrac-mod.json'}
    expected.update({VENDOR + 'UPSTREAM.json', VENDOR + 'STANDALONE'})
    expected.update(VENDOR + name for name in vendor)
    if kind == 'runtime':
        expected.update(RUNTIME)
    if kind == 'source':
        expected.update(SOURCE_ONLY)
    if entries.keys() != expected:
        raise ValueError('Unexpected or missing release files: ' + str(sorted(expected ^ entries.keys())))
    if inventory({name: entries[VENDOR + name] for name in vendor}) != vendor:
        raise ValueError('Vendored source inventory differs')
    return {'files': len(entries), 'bytes': sum(map(len, entries.values())),
            'extensions': dict(sorted(Counter(PurePosixPath(name).suffix.lower() or '[none]' for name in entries).items())),
            'binaries': sorted(binaries), 'game_asset_files': 0, 'stock_manifest': manifest,
            'quoted_include_references': include_closure(entries), 'readme_local_links': readme_links(entries),
            'guide_local_links': markdown_links(entries)}


def with_audit(entries, kind):
    result = audit_entries(entries, kind)
    report = {'schema': 1, 'id': MOD_ID, 'version': VERSION, 'kind': kind,
              'sdk': SDK_METADATA, 'validation_scope': VALIDATION_SCOPE,
              'game_assets_included': False, 'content_audit': result, 'files': inventory(entries)}
    files = dict(entries)
    files[AUDIT] = encoded(report)
    files[SUMS] = checksums(files)
    return files


def write_zip(path, entries):
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=9, strict_timestamps=True) as archive:
        for name, raw in sorted(entries.items(), key=lambda row: (row[0] != 'openrac-mod.json', row[0])):
            info = zipfile.ZipInfo(name, STAMP)
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o100755 if name in BINARIES else 0o100644) << 16
            archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def verify_archive(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or len(names) != len({name.casefold() for name in names}):
            raise ValueError('Duplicate or colliding archive names')
        if any(i.file_size > 128 * 1024 * 1024 or i.date_time != STAMP for i in archive.infolist()):
            raise ValueError('Noncanonical archive sizes/timestamps')
        entries = {name: archive.read(name) for name in names}
    report = json.loads(entries[AUDIT])
    kind = report.get('kind')
    if kind not in ('runtime', 'source') or report.get('version') != VERSION or report.get('id') != MOD_ID:
        raise ValueError('Unsupported release audit')
    if report.get('sdk') != SDK_METADATA or report.get('validation_scope') != VALIDATION_SCOPE or report.get('game_assets_included') is not False:
        raise ValueError('Release audit must name the exact stock SDK pin and manifest-only validation scope')
    if entries[SUMS] != checksums({n: r for n, r in entries.items() if n != SUMS}):
        raise ValueError('Archive SHA-256 inventory differs')
    payloads = {n: r for n, r in entries.items() if n not in (SUMS, AUDIT)}
    if report['files'] != inventory(payloads) or report['content_audit'] != audit_entries(payloads, kind):
        raise ValueError('Release audit inventory differs')
    return {'verified': True, 'kind': kind, 'files': len(entries), 'sha256': digest(path.read_bytes()), 'game_asset_files': 0}


def package(build_package, runtime_root, out, mod_root=MOD_ROOT):
    out = out.resolve()
    if out.exists():
        raise ValueError('Release output must be a NEW directory')
    manifest_raw = read_file(build_package, 'openrac-mod.json')
    manifest = json.loads(manifest_raw)
    stock_manifest(manifest, 'runtime')
    stock_manifest(json.loads(read_file(mod_root, 'openrac-mod.json')), 'source')
    common = {name: read_file(mod_root, name) for name in DOCS + HEADERS + EXAMPLES + TOOLS}
    vendor = vendor_entries(mod_root)
    common.update(vendor)
    host = {name: read_file(runtime_root, name.removeprefix(BIN)) for name in RUNTIME}
    runtime = {**common, **host,
               'openrac-mod.json': manifest_raw, DLL: read_file(build_package, DLL)}
    source = {**common, **{name: read_file(mod_root, name) for name in SOURCE_ONLY}}
    runtime = with_audit(runtime, 'runtime')
    source = with_audit(source, 'source')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.' + out.name + '.packaging-', dir=out.parent) as temporary:
        stage = Path(temporary) / 'complete'
        stage.mkdir()
        runtime_name = f'{MOD_ID}-{VERSION}-windows-x86_64.zip'
        source_name = f'{MOD_ID}-{VERSION}-source.zip'
        write_zip(stage / runtime_name, runtime)
        write_zip(stage / source_name, source)
        artifacts = {name: verify_archive(stage / name) for name in (runtime_name, source_name)}
        external = {'schema': 1, 'id': MOD_ID, 'version': VERSION, 'sdk_commit': SDK_COMMIT,
                    'validation_scope': VALIDATION_SCOPE, 'game_assets_included': False, 'artifacts': artifacts}
        (stage / 'release-audit.json').write_bytes(encoded(external))
        (stage / SUMS).write_bytes(checksums({p.name: p.read_bytes() for p in stage.iterdir() if p.is_file()}))
        if out.exists():
            raise ValueError('Release output appeared while packaging; refusing overwrite')
        stage.rename(out)
    return {'output': str(out), **external}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-package', type=Path, help='CMake-generated package/space_voyages folder')
    parser.add_argument('--runtime', dest='runtime_root', type=Path, help='Output from build_runtime.py')
    parser.add_argument('--out', type=Path, help='NEW output directory for runtime/source ZIPs, audit and SHA256SUMS')
    parser.add_argument('--verify', type=Path, help='Audit an existing runtime or source release archive')
    args = parser.parse_args(argv)
    try:
        if args.verify:
            result = verify_archive(args.verify)
        elif args.build_package and args.runtime_root and args.out:
            result = package(args.build_package.resolve(), args.runtime_root, args.out)
        else:
            parser.error('provide --build-package, --runtime and --out, or --verify')
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, KeyError, struct.error, zipfile.BadZipFile) as error:
        parser.exit(1, 'Space Voyages release packaging failed: ' + str(error) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
