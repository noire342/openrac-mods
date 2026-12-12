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
    if set(scan['libraries']) != {release.DLL, release.BAKER}:
        raise SystemExit('Unexpected native code in release')
    if findings or {'Network', 'Clipboard', 'Starts programs'}.intersection(labels):
        raise SystemExit('Unexpected catalog findings or native capabilities')
    with tempfile.TemporaryDirectory() as tmp:
        plugin = Path(tmp) / 'plugins/space-voyages'
        with zipfile.ZipFile(archive) as z:
            z.extractall(plugin)
        subprocess.run([sys.executable, '-B', 'tools/prepare_local.py', '--help'], cwd=plugin, check=True)
        result = subprocess.run([sys.executable, '-B', 'tools/prepare_local.py'], cwd=plugin,
                                capture_output=True, text=True)
        if result.returncode != 1 or 'Game data directory or ISO does not exist' not in result.stderr or (plugin / 'assets').exists():
            raise SystemExit('Missing-disc check failed: ' + result.stderr)


if __name__ == '__main__':
    main()
