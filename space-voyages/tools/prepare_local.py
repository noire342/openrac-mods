#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional developer command. The packaged mod prepares caches automatically."""
from __future__ import annotations

import argparse
from pathlib import Path
import struct
import subprocess
import sys
import wave

sys.dont_write_bytecode = True
import native_sdk_assets as native
import prepare_assets as pipeline

PLUGIN = Path(__file__).resolve().parents[1]
REGION = 'pal'
CACHE_ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AssertionError, struct.error, wave.Error, EOFError)


def cache(root, name, verify, build):
    """Match the DLL's bounded search order. Never repair files in place."""
    free = None
    for attempt in range(16):
        path = root / (name + (f'-retry-{attempt}' if attempt else ''))
        if path.is_symlink() or path.resolve().parent != root:
            continue
        if not path.exists():
            if free is None:
                free = path
            continue
        try:
            verify(path)
        except CACHE_ERRORS as error:
            pipeline.say(f'Keeping invalid cache {path.name} untouched ({error})')
        else:
            pipeline.say(f'Reusing {path.name}')
            return path
    if free is None:
        raise ValueError(f'No free slot for {name}. Move old caches out of {root} and retry.')
    build(free)
    verify(free)
    return free


def prepare(plugin, data=None):
    plugin = plugin.resolve()
    if pipeline.read_json(plugin / 'openrac-mod.json').get('id') != 'space-voyages':
        raise ValueError('Run the script from the installed Space Voyages package.')
    root = plugin / 'assets'
    if root.is_symlink() or root.resolve() != root:
        raise ValueError('The assets folder must be a real directory inside the plugin.')

    def build_scene(out):
        # Resolve the disc first. The default game data folder also contains
        # plugins/, so pass just the verified read-only ISO to the pipeline.
        source = data
        if source is None:
            if plugin.parent.name.lower() != 'plugins':
                raise ValueError('Cannot locate OpenRAC data here. Supply --data with your PAL ISO path.')
            source = plugin.parent.parent / 'iso_data/rac1/disc.iso'
        iso = pipeline.resolve_disc(source, REGION)
        host = plugin / 'tools/windows-x86_64/space-voyages-assets.exe'
        if host.is_file():
            result = subprocess.run([host, '--data', iso, '--region', REGION, '--out', out])
            if result.returncode:
                raise ValueError('Bundled scene extraction failed')
        else:
            pipeline.prepare(iso, REGION, out, baker=plugin / 'tools/windows-x86_64/space_native_audio_bake.exe')

    def check_native(path):
        if native.verify(path)['region'] != REGION:
            raise ValueError('Wrong SDK cache region')

    scene = cache(root, 'native-assets-v1-pal', lambda path: pipeline.verify_cache(path, REGION), build_scene)
    sdk = cache(root, 'native-sdk42-v1-pal', check_native, lambda out: native.export(scene, out, REGION))
    return scene, sdk


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, help='Your PAL v2.00 ISO or the directory containing it')
    args = parser.parse_args(argv)
    try:
        scene, sdk = prepare(PLUGIN, args.data)
    except CACHE_ERRORS as error:
        print(f'Space Voyages setup failed: {error}', file=sys.stderr)
        print('For a nonstandard install use --data "C:/path/to/disc.iso". See docs/QUICKSTART.md.', file=sys.stderr)
        return 1
    print(f'PAL caches verified: {scene} and {sdk}. You can now start OpenRAC.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
