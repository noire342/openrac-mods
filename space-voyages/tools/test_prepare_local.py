"""Exercise installed-plugin paths with synthetic data only."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import prepare_local as setup


class OfflineSetup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        # Windows runners may expose TEMP through an 8.3 alias (RUNNER~1).
        self.data = Path(tmp.name).resolve() / 'game data'
        self.plugin = self.data / 'plugins/space-voyages'
        self.plugin.mkdir(parents=True)
        setup.pipeline.write_json(self.plugin / 'openrac-mod.json', {'id': 'space-voyages'})

    def test_setup_finds_installed_iso_and_resumes_after_partial_export(self):
        iso = self.data / 'iso_data/rac1/disc.iso'
        iso.parent.mkdir(parents=True)
        iso.write_bytes(b'fake')
        def extract(source, region, out, baker):
            self.assertEqual((source, region), (iso, 'pal'))
            self.assertEqual(baker, self.plugin / 'tools/windows-x86_64/space_native_audio_bake.exe')
            out.mkdir(parents=True)
        def export(scene, out, region):
            self.assertTrue(scene.is_dir())
            self.assertEqual(region, 'pal')
            out.mkdir()
        with patch.object(setup.pipeline, 'resolve_disc', return_value=iso) as resolve, \
             patch.object(setup.pipeline, 'prepare', side_effect=extract) as build, \
             patch.object(setup.pipeline, 'verify_cache'), \
             patch.object(setup.native, 'verify', return_value={'region': 'pal'}), \
             patch.object(setup.native, 'export', side_effect=OSError('disk full')) as convert:
            with self.assertRaisesRegex(OSError, 'disk full'):
                setup.prepare(self.plugin)
            convert.side_effect = export
            scene, sdk = setup.prepare(self.plugin)
            self.assertEqual(scene, self.plugin / 'assets/native-assets-v1-pal')
            self.assertEqual(sdk, self.plugin / 'assets/native-sdk42-v1-pal')
            self.assertEqual(setup.prepare(self.plugin), (scene, sdk))
            resolve.assert_called_once_with(iso, 'pal')
            self.assertEqual((build.call_count, convert.call_count), (1, 2))
            self.assertEqual(iso.read_bytes(), b'fake')

    def test_wrong_region_and_damaged_cache_are_preserved(self):
        root = self.plugin / 'assets'
        scene, sdk = root / 'native-assets-v1-pal', root / 'native-sdk42-v1-pal'
        scene.mkdir(parents=True)
        sdk.mkdir()
        (scene / 'keep').write_bytes(b'original')
        with patch.object(setup.pipeline, 'resolve_disc') as resolve, \
             patch.object(setup.pipeline, 'prepare', side_effect=lambda src, region, out, baker: out.mkdir()), \
             patch.object(setup.pipeline, 'verify_cache', side_effect=[ValueError('bad checksum'), {}]), \
             patch.object(setup.native, 'verify', side_effect=[{'region':'ntsc'}, {'region':'pal'}]), \
             patch.object(setup.native, 'export', side_effect=lambda src, out, region: out.mkdir()):
            a, b = setup.prepare(self.plugin, Path('my disc.iso'))
            resolve.assert_called_once_with(Path('my disc.iso'), 'pal')
            self.assertEqual((a.name, b.name), (scene.name + '-retry-1', sdk.name + '-retry-1'))
            self.assertEqual((scene / 'keep').read_bytes(), b'original')
            self.assertTrue(sdk.is_dir())

    def test_bad_input_never_creates_cache(self):
        with self.assertRaises(ValueError):
            setup.prepare(self.plugin, self.data / 'missing.iso')
        self.assertFalse((self.plugin / 'assets').exists())

    def test_full_retry_range_fails_closed(self):
        for i in range(16):
            (self.plugin / ('cache' + (f'-retry-{i}' if i else ''))).mkdir()
        def invalid(_):
            raise ValueError('incomplete')
        with self.assertRaisesRegex(ValueError, 'No free slot'):
            setup.cache(self.plugin, 'cache', invalid, lambda _: self.fail('unexpected overwrite'))
