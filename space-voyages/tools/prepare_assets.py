#!/usr/bin/env python3
"""Prepare Space Voyages assets locally from an owned R&C1 disc.

No game resources are distributed, downloaded or modified. A complete new
cache is published atomically only after the native-source checks pass.
"""
from __future__ import annotations

import argparse
from array import array
from contextlib import contextmanager
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import time

import asteroid_assets
import audio_assets
import batch_assets
import build_assets
import flight_effects_assets
import weapon_assets

SCHEMA = 1
PIPELINE_VERSION = 1
READY = 'cache-ready.txt'
MANIFEST = 'asset-manifest.json'
CHECKSUMS = 'cache-inventory.sha256'
REQUIRED_LEVELS = (6, 13, 17, 98)
HERE = Path(__file__).resolve().parent
VENDOR = HERE / 'vendor/openrac'
EDITOR = VENDOR / 'editor'


def say(message):
    print('Space Voyages: ' + message, flush=True)


def sha256(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + '\n', encoding='utf-8', newline='\n')


def file_inventory(root):
    return {p.relative_to(root).as_posix(): {'bytes': p.stat().st_size, 'sha256': sha256(p)}
            for p in sorted(root.rglob('*')) if p.is_file() and p.relative_to(root).as_posix() not in (MANIFEST, READY, CHECKSUMS)}


def checksum_bytes(files):
    # Standard sha256sum format. Only the three top-level control files are
    # excluded; files with those names in subdirectories remain covered.
    return ''.join(f'{files[name]["sha256"]}  {name}\n' for name in sorted(files)).encode('utf-8')


def write_cache_inventory(root, files):
    with (root / CHECKSUMS).open('xb') as stream:
        stream.write(checksum_bytes(files))


def checked_file(root, relative):
    if not isinstance(relative, str) or not relative or ':' in relative or '\\' in relative:
        raise ValueError('Unsafe asset reference')
    path = (root / relative).resolve()
    if relative.startswith('/') or '..' in Path(relative).parts or not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError('Asset reference escapes the cache or is missing: ' + relative)
    return path


def verify_vendor():
    metadata = read_json(VENDOR / 'UPSTREAM.json')
    for relative, expected in metadata['files'].items():
        path = checked_file(VENDOR, relative)
        if path.stat().st_size != expected['bytes'] or sha256(path) != expected['sha256']:
            raise ValueError('Bundled OpenRAC source is incomplete or changed: ' + relative)
    return sha256(VENDOR / 'UPSTREAM.json')


def activate_editor():
    # Keep the real source layout: OpenRAC locates its own tools and game metadata.
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(EDITOR))
    from disc import Disc
    return Disc


def disc_candidates(data):
    data = data.resolve()
    if data.is_file():
        return [data]
    if not data.is_dir():
        raise ValueError('Game data directory or ISO does not exist: ' + str(data))
    preferred = ('disc.iso', 'iso_data/rac1/disc.iso', 'data/iso_data/rac1/disc.iso',
                 'rac1/data/iso_data/rac1/disc.iso', 'active/rac1/data/iso_data/rac1/disc.iso')
    candidates = [data / relative for relative in preferred if (data / relative).is_file()]
    # Installed launcher layouts vary. Bound discovery to the supplied directory.
    visited = 0
    for folder, dirs, names in os.walk(data, followlinks=False):
        visited += 1
        if visited > 4096:
            break
        relative = Path(folder).relative_to(data)
        dirs[:] = sorted(d for d in dirs if not d.startswith('.') and d not in ('node_modules', 'native-assets', 'levels')) if len(relative.parts) < 5 else []
        candidates.extend(Path(folder) / name for name in sorted(names) if name.lower().endswith('.iso'))
    return list(dict.fromkeys(p.resolve() for p in candidates))


def resolve_disc(data, region):
    Disc = activate_editor()
    rejected = []
    for candidate in disc_candidates(data):
        try:
            with Disc(candidate) as disc:
                version = disc.version  # validates the boot executable's known size and SHA-1
            if version.key == region:
                return candidate
            rejected.append(f'{candidate.name}: verified {version.key}, requested {region}')
        except (OSError, ValueError, struct.error) as error:
            rejected.append(f'{candidate.name}: {error}')
    detail = '; '.join(rejected[:3])
    raise ValueError(f'No supported {region} R&C1 ISO in {data}. Select PAL v2.00 or NTSC-U v1.00 owned disc data.' + (' ' + detail if detail else ''))


def validate_levels(levels, region):
    for number in REQUIRED_LEVELS:
        root = levels / f'level_{number:02}'
        manifest = read_json(root / 'manifest.json')
        if (manifest.get('game'), manifest.get('version'), manifest.get('level'), manifest.get('format')) != ('rac1', region, number, 4):
            raise ValueError(f'Level {number} must be an unmodified R&C1 {region} format-4 export')
        placements = read_json(root / 'placements.json')
        if placements.get('format') != 4:
            raise ValueError('Unsupported native placements format')
        if number in (6, 13, 17):
            checked_file(root, manifest['terrain'])
            for placement in placements['ties']:
                checked_file(root, manifest['classes']['tie'][str(placement['class'])]['mesh'])
        for class_id in ((531, 532, 533) if number == 98 else (212, 1412, 1009) if number == 13 else ()):
            checked_file(root, manifest['classes']['moby'][str(class_id)]['mesh'])
    checked_file(levels, 'level_98/sky.png')


def export_levels(iso, region, output):
    """Use OpenRAC's readers/writer, selecting only the scenery and classes used here."""
    activate_editor()
    from disc import Disc
    from level import load_flight, load_level
    from lighting import normal_table
    from port import PortLevelWriter

    class RequiredWriter(PortLevelWriter):
        def write_mobys(self, placements, classes):
            wanted = {531, 532, 533} if self.level.id == 98 else {212, 1412, 1009} if self.level.id == 13 else set()
            return super().write_mobys([p for p in placements if p['class_id'] in wanted],
                                      {k: v for k, v in classes.items() if k in wanted})

        def write_objects(self, family, classes, placements):
            if family == 'tie' and self.level.id != 98:
                return super().write_objects(family, classes, placements)

        def write_environment(self, data):
            if self.level.id == 98:
                return super().write_environment(data)

        def write_collision(self, *args):
            pass

        def write_shrub_billboards(self, *args):
            pass

    output.mkdir()
    with Disc(iso) as disc:
        if disc.version.key != region:
            raise ValueError('Disc region changed before export')
        survey = disc.survey()
        normals = normal_table(disc.executable(), disc.version.normal_table)
        for number in REQUIRED_LEVELS:
            say(f'exporting required native level {number:02}')
            native = load_flight(disc, survey) if number == 98 else load_level(disc, survey['levels'][number])
            RequiredWriter(output, native, normals).write(0)
            del native
            gc.collect()
    validate_levels(output, region)


def audio_baker(explicit=None):
    if '_space_audio' in sys.builtin_module_names:
        if explicit:
            raise ValueError('The packaged extractor uses its built-in audio renderer')
        return Path(sys.executable)
    if explicit:
        path = explicit.resolve()
    else:
        name = 'space_native_audio_bake.exe' if os.name == 'nt' else 'space_native_audio_bake'
        path = HERE / 'windows-x86_64' / name if os.name == 'nt' else HERE / name
    if not path.is_file():
        raise ValueError('Native audio renderer is missing. Build tools/audio_bake or reinstall the Windows ZIP.')
    return path


def verify_payload(root, region):
    """Self-contained verification: no build paths, ISO or external level export needed."""
    root = root.resolve()
    manifest = read_json(root / 'assets.json')
    if (manifest.get('format'), manifest.get('region'), manifest.get('full_galaxy'), manifest.get('batched')) != (1, region, True, True):
        raise ValueError('Expected the complete canonical batched galaxy')
    records = manifest['assets']
    ids = {e['id'] for e in records}
    if len(ids) != len(records) or len(records) > 1024:
        raise ValueError('Duplicate or excessive mesh count')
    planets = {'planet_' + name for _, name in build_assets.PLANETS}
    if {n for n in ids if n.startswith('planet_')} != planets:
        raise ValueError('Canonical 15-planet catalog is incomplete')
    if not {'ship_531', 'ship_532', 'ship_533', 'asteroid_0', 'asteroid_1', 'projectile_laser'} <= ids or any('original' in name for name in ids):
        raise ValueError('Canonical ship/asteroid/weapon catalog is incomplete')
    if {e.get('assembly') for e in records if e.get('assembly') in batch_assets.ROOTS} != set(batch_assets.ROOTS):
        raise ValueError('Canonical 3-station catalog is incomplete')
    lines = (root / 'assets.tsv').read_text(encoding='ascii').splitlines()
    if len(lines) != len(records):
        raise ValueError('JSON/TSV mesh count differs')
    aggregate = 0
    for entry, line in zip(records, lines):
        keys = ('id', 'vertices', 'indices', 'rgba', 'width', 'height', 'vertex_stride', 'wrap_s', 'wrap_t', 'alpha_mode')
        expected = [str(entry.get(k, {'vertex_stride': 32, 'wrap_s': 10497, 'wrap_t': 10497, 'alpha_mode': 'OPAQUE'}.get(k))) for k in keys]
        if line.split() != expected:
            raise ValueError('JSON/TSV mesh entry differs: ' + entry['id'])
        stride, count, indices = entry.get('vertex_stride', 32), entry['vertex_count'], entry['index_count']
        if stride not in (32, 48, 64) or not (0 < count <= 262144) or indices <= 0 or indices % 3:
            raise ValueError('Invalid mesh dimensions')
        width, height = entry['width'], entry['height']
        if not (0 < width <= 4096 and 0 < height <= 4096):
            raise ValueError('Invalid texture dimensions')
        vb = checked_file(root, entry['vertices']).read_bytes()
        ib = checked_file(root, entry['indices']).read_bytes()
        rgba = checked_file(root, entry['rgba'])
        if len(vb) != count * stride or len(ib) != indices * 4 or rgba.stat().st_size != width * height * 4:
            raise ValueError('Mesh/texture byte count mismatch')
        ii = array('I'); ii.frombytes(ib)
        if sys.byteorder != 'little':
            ii.byteswap()
        if max(ii) >= count:
            raise ValueError('Mesh index outside the vertex buffer')
        for row in struct.iter_unpack('<' + 'f' * (stride // 4), vb):
            if not all(math.isfinite(v) for v in row) or abs(sum(v * v for v in row[3:6]) - 1) > .001:
                raise ValueError('Non-finite mesh or invalid native normal')
            if entry['id'].startswith('asteroid_') and sum(v * v for v in row[:3]) > 1.000001:
                raise ValueError('Asteroid exceeds its collision bound')
        aggregate += len(vb) + len(ib) + width * height * 4
    if aggregate > 512 * 1024 * 1024:
        raise ValueError('Runtime aggregate asset budget exceeded')
    for name, size in (('font.rgba.bin', 256*128*4), ('radar.rgba.bin', 128*128*4),
                       ('health.indices.bin', 128*128), ('health.palette.rgba.bin', 1024), ('flame.rgba.bin', 32*32*4)):
        if checked_file(root, name).stat().st_size != size:
            raise ValueError('Native UI/effect byte count differs: ' + name)
    if len((root / 'font.tsv').read_text().splitlines()) != 233:
        raise ValueError('Native font metrics are incomplete')
    for filename in ('flight-effects.tsv', 'weapons.tsv', 'audio.tsv'):
        if (root / filename).read_text(encoding='ascii').splitlines()[0] != 'format 1':
            raise ValueError('Unsupported semantic manifest')
    roles = set()
    for line in (root / 'audio.tsv').read_text(encoding='ascii').splitlines()[1:]:
        row = line.split()
        if row[0] != 'clip':
            continue
        role, relative = row[1:3]
        rate, channels, frames, begin, end = map(int, row[3:])
        if role in roles or not (8000 <= rate <= 96000 and channels in (1, 2) and 0 <= begin < (end or frames) <= frames):
            raise ValueError('Invalid semantic audio clip')
        roles.add(role)
        if checked_file(root, relative).stat().st_size != frames * channels * 2:
            raise ValueError('Decoded PCM byte count mismatch')
    if roles != set(audio_assets.ROLES):
        raise ValueError('All 13 original Gemlik audio roles are required')
    return {'verified': True, 'meshes': len(records), 'destinations': 18,
            'reader_aggregate_bytes': aggregate, 'audio_roles': len(roles),
            'finite_unit_normals': True, 'canonical_ships': [531, 532, 533], 'original_capture_required': False}


def verify_cache(root, region=None, require_inventory=True):
    manifest = read_json(root / MANIFEST)
    actual_region = manifest.get('region')
    if manifest.get('schema') != SCHEMA or manifest.get('pipeline_version') != PIPELINE_VERSION or manifest.get('status') != 'complete' or actual_region not in ('pal', 'ntsc') or (region and actual_region != region):
        raise ValueError('Unsupported, incomplete or mixed-region cache')
    if (root / READY).read_bytes() != f'SVASSET1\n{actual_region}\n'.encode('ascii'):
        raise ValueError('Cache completion marker is invalid')
    if file_inventory(root) != manifest['files']:
        raise ValueError('Cache file inventory changed')
    if require_inventory or (root / CHECKSUMS).exists():
        if (root / CHECKSUMS).read_bytes() != checksum_bytes(manifest['files']):
            raise ValueError('Cache SHA-256 inventory is incomplete or changed')
    return verify_payload(root, actual_region)


def upgrade_cache_inventory(root):
    """Maintainer migration for pre-release caches, after full existing verification."""
    verify_cache(root, require_inventory=False)
    manifest = read_json(root / MANIFEST)
    if not (root / CHECKSUMS).exists():
        write_cache_inventory(root, manifest['files'])
    return verify_cache(root)


def prepare(data, region, out, levels=None, baker=None):
    out = out.resolve()
    if out.exists():
        raise ValueError('Output already exists; choose a NEW cache directory')
    source_path = data.resolve()
    if out == source_path or out.is_relative_to(source_path) or (source_path.is_dir() and source_path.is_relative_to(out)):
        raise ValueError('Cache output must be separate from the source game data')
    if levels and (out == levels.resolve() or out.is_relative_to(levels.resolve()) or levels.resolve().is_relative_to(out)):
        raise ValueError('Cache output must be separate from source levels')
    started = time.monotonic()
    vendor_hash = verify_vendor()
    tool = audio_baker(baker)
    iso = resolve_disc(data, region)
    before = iso.stat()
    source = build_assets.Source(iso, EDITOR, region)
    identity = source.identity
    source.close()
    say('verified ' + identity['label'] + ' boot SHA-1 ' + identity['executable_sha1'])
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.' + out.name + '.preparing-', dir=out.parent) as temporary:
        stage = Path(temporary)
        native_levels = levels.resolve() if levels else stage / 'levels'
        if levels:
            validate_levels(native_levels, region)
            say('using validated native level exports supplied by the user')
        else:
            export_levels(iso, region, native_levels)
        say('building all 18 destinations and canonical three ships')
        base = stage / '01-native'
        build_assets.main(['--iso', str(iso), '--editor', str(EDITOR), '--levels', str(native_levels),
                           '--region', region, '--out', str(base), '--full-galaxy'])
        checks = {'native': __import__('verify_assets').verify(base)}
        say('batching lossless native station atlases')
        batched = stage / '02-batched'
        checks['batching'] = batch_assets.build(base, batched)
        rocks = stage / '03-asteroids'
        say('adding native asteroid variants and engine flames')
        checks['asteroids'] = asteroid_assets.build(batched, native_levels, region, rocks)
        effects = stage / '04-effects'
        checks['flight_effects'] = flight_effects_assets.build(rocks, native_levels, iso, EDITOR, region, effects)
        weapons = stage / '05-weapons'
        checks['weapons'] = weapon_assets.build(effects, native_levels, region, weapons)
        visibility = stage / '06-visibility'
        checks['visibility'] = weapon_assets.build_visibility(weapons, iso, EDITOR, region, visibility)
        audio = stage / '07-audio'
        say('rendering original Gemlik audio locally with OpenRAC SPU/ADSR code')
        checks['audio'] = audio_assets.build(visibility, iso, EDITOR, tool, region, audio, stage / 'audio-source')
        final = stage / 'complete'
        checks['native_distance'] = audio_assets.add_native_distance(audio, final)
        checks['complete_payload'] = verify_payload(final, region)
        after = iso.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError('Source ISO changed during preparation')
        result = {'schema': SCHEMA, 'pipeline_version': PIPELINE_VERSION, 'status': 'complete', 'region': region,
                  'disc_identity': identity, 'catalog': {'planets': 15, 'stations': 3, 'destinations': 18, 'ships': [531, 532, 533]},
                  'source_policy': 'All game resources derived locally from the owned disc; no Original/Garage RAM capture.',
                  'vendor_manifest_sha256': vendor_hash, 'audio_baker_sha256': sha256(tool),
                  'source_iso_unchanged': True, 'elapsed_seconds': round(time.monotonic() - started, 3),
                  'checks': checks, 'files': file_inventory(final)}
        write_json(final / MANIFEST, result)
        write_cache_inventory(final, result['files'])
        (final / READY).write_bytes(f'SVASSET1\n{region}\n'.encode('ascii'))
        verify_cache(final, region)
        if out.exists():
            raise ValueError('Output appeared during preparation; refusing to overwrite it')
        final.rename(out)  # same-volume atomic publication, never os.replace
    say(f'complete: {out} ({result["elapsed_seconds"]:.1f}s)')
    return {'schema': SCHEMA, 'pipeline_version': PIPELINE_VERSION, 'status': 'complete', 'region': region,
            'output': str(out), 'elapsed_seconds': result['elapsed_seconds'], 'checks': result['checks']['complete_payload']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data', type=Path, help='Installed OpenRAC game/data directory containing the owned ISO, or the ISO itself')
    parser.add_argument('--region', choices=('pal', 'ntsc'))
    parser.add_argument('--out', type=Path, help='New cache directory; never overwritten')
    parser.add_argument('--levels', type=Path, help='Optional unmodified OpenRAC format-4 exports; only required levels are read')
    parser.add_argument('--audio-baker', type=Path, help='Optional matching native offline renderer (supplied in the Windows ZIP)')
    parser.add_argument('--verify', type=Path, help='Verify an existing complete cache without an ISO or editor installation')
    parser.add_argument('--native-from', type=Path, help='Export an existing verified SceneAssets cache to stock SDK GLB/WAV resources; --out is a NEW plugin-local folder')
    parser.add_argument('--native-out', type=Path, help='Also export stock SDK resources to this NEW plugin-local folder after ordinary preparation')
    parser.add_argument('--verify-native', type=Path, help='Verify an existing plugin-local native SDK resource folder')
    args = parser.parse_args(argv)
    try:
        if args.verify_native:
            import native_sdk_assets
            result = native_sdk_assets.verify(args.verify_native.resolve())
        elif args.native_from and args.out:
            import native_sdk_assets
            result = native_sdk_assets.export(args.native_from, args.out, args.region)
        elif args.verify:
            result = verify_cache(args.verify.resolve(), args.region)
        elif args.data and args.region and args.out:
            if args.native_out and args.native_out.resolve().exists():
                raise ValueError('Native SDK output already exists; choose a NEW plugin-local folder')
            # OpenRAC can put writable mod data under the game directory.
            # Bind to the verified read-only ISO before checking output overlap.
            source = resolve_disc(args.data, args.region) if args.data.is_dir() else args.data
            result = prepare(source, args.region, args.out, args.levels, args.audio_baker)
            if args.native_out:
                import native_sdk_assets
                result['native_sdk_resources'] = native_sdk_assets.export(args.out, args.native_out)
        else:
            parser.error('provide --data, --region and --out; --native-from and --out; --verify; or --verify-native')
        print(json.dumps(result, indent=2), flush=True)
        return 0
    except (OSError, ValueError, KeyError, AssertionError, struct.error) as error:
        print('Space Voyages asset preparation failed: ' + str(error), file=sys.stderr, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
