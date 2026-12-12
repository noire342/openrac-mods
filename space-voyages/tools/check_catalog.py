#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the upstream OpenRAC catalog checks against the final Windows ZIP."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

import package_release as release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, required=True, help='OpenRAC/openrac-mods checkout')
    parser.add_argument('--dist', type=Path, required=True, help='Output from package_release.py')
    args = parser.parse_args()
    sys.path.insert(0, str(args.catalog.resolve() / 'tools'))
    import binary_scan
    import trust

    archive = args.dist / f'{release.MOD_ID}-{release.VERSION}-windows-x86_64.zip'
    print(release.verify_archive(archive))
    scan = binary_scan.scan_archive(archive.read_bytes())
    labels, findings = trust.findings(scan)
    print(binary_scan.report(scan, None))
    print('Labels:', labels, 'Review findings:', findings)
    if set(scan['libraries']) != release.BINARIES:
        raise SystemExit('Unexpected native code in release')
    launchers = {name: set(lib['capabilities']['starts programs']) for name, lib in scan['libraries'].items()
                 if 'starts programs' in lib['capabilities']}
    if launchers != {release.DLL: {'CreateProcessW'}}:
        raise SystemExit('Only the mod may start the fixed extractor: ' + str(launchers))
    if findings or {'Network', 'Clipboard'}.intersection(labels):
        raise SystemExit('Unexpected catalog findings or native capabilities')
    with tempfile.TemporaryDirectory() as tmp:
        plugin = Path(tmp) / 'game data à/plugins/space-voyages'
        with zipfile.ZipFile(archive) as z:
            z.extractall(plugin)
        smoke_test(plugin)


def smoke_test(plugin):
    import os
    env = {**os.environ, 'PATH': os.environ['SystemRoot'] + r'\System32',
           'PYTHONHOME': 'invalid', 'PYTHONPATH': 'invalid'}
    def run(*args, missing=False):
        result = subprocess.run([plugin/release.HELPER, *args], cwd=plugin.parent,
                                capture_output=True, encoding='utf-8', env=env, timeout=180)
        print(result.stdout, result.stderr, flush=True)
        if result.returncode != int(missing) or (missing and 'Game data directory or ISO does not exist' not in result.stderr):
            raise RuntimeError('Packaged helper returned ' + str(result.returncode))

    run('--self-test')
    run('--help')
    scene = plugin.parents[1] / 'mod data/scene-assets/native-assets-v1-pal'
    run('--data', plugin/'absent', '--region', 'pal', '--out', scene, missing=True)
    # Invalid disc with the cache inside the supplied game directory. The
    # disc reader must reject it before staging anything.
    disc = plugin.parents[1]/'iso_data/rac1/disc.iso'
    disc.parent.mkdir(parents=True)
    disc.write_bytes(b'invalid disc')
    result = subprocess.run([plugin/release.HELPER, '--data', plugin.parents[1], '--region', 'pal',
                             '--out', scene], cwd=plugin.parent, env=env, capture_output=True,
                            encoding='utf-8', timeout=30)
    if result.returncode != 1 or 'No supported pal R&C1 ISO' not in result.stderr:
        raise RuntimeError('Disc validation failed: ' + result.stderr)
    if scene.exists():
        raise RuntimeError('A missing disc must not produce a scene')
    import test_prepare_assets as sample
    import prepare_assets as p
    scene.mkdir(parents=True)
    sample.synthetic_pack(scene)
    (scene/'space_sky.rgba.bin').write_bytes(bytes(2048*1024*4))
    for role,dim in [('ring',64),('marks',64),('center',32)]:
        (scene/f'reticle-{role}.rgba.bin').write_bytes(bytes(dim*dim*4))
    identity={'region':'pal','iso_bytes':4214784000}
    parts=[dict(native_level=13,track_index=track,sample_rate=44100,sector=sector,vag_bytes=2048,vag_sha256='a'*64) for track,sector in [(2,1598841),(3,1598960)]]
    p.write_json(scene/'audio-extension.json',dict(disc_identity=identity,clips={'music':dict(parts=parts)}))
    files=p.file_inventory(scene)
    p.write_json(scene/p.MANIFEST,dict(schema=1,pipeline_version=1,status='complete',region='pal',files=files,disc_identity=identity))
    p.write_cache_inventory(scene,files)
    (scene/p.READY).write_bytes(b'SVASSET1\npal\n')

    run('--verify', scene, '--region', 'pal')
    sdk = plugin/'assets/native-sdk42-v1-pal'
    run('--native-from', scene, '--region', 'pal', '--out', sdk)
    run('--verify-native', sdk)
    if list(plugin.rglob('__pycache__')):
        raise RuntimeError('The helper modified the installed scripts')


if __name__ == '__main__':
    main()
