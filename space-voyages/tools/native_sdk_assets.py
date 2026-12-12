#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Export locally prepared SceneAssets to stock SDK prop/audio/overlay resources.

No game content is distributed. --source is a verified, locally generated
SceneAssets cache. --out must be a NEW folder inside the installed plugin,
normally assets/native-sdk42. The public file APIs read only the plugin folder.
"""
from __future__ import annotations

import argparse
from array import array
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
import tempfile
import wave

import rgba_image as Image
from asset_formats import glb_read, sphere

FORMAT = 1
READY = 'native-ready.txt'
CHECKSUMS = 'native-inventory.sha256'


def encoded(value):
    return (json.dumps(value, indent=2, ensure_ascii=True) + '\n').encode('utf-8')


def sha(raw):
    import hashlib
    return hashlib.sha256(raw).hexdigest()


def group_id(entry):
    return re.sub(r'_part\d+$', '', entry['id'])


def png_texture(out, image):
    image = image.convert('RGBA')
    key = sha(struct.pack('<II', *image.size) + image.tobytes())
    relative = 'textures/' + key + '.png'
    path = out / relative
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, format='PNG', optimize=False)
    return '../' + relative


class Glb:
    def __init__(self, name):
        self.name = name
        self.data = bytearray()
        self.doc = {'asset': {'version': '2.0', 'generator': 'Space Voyages native SDK resource exporter'},
                    'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'name': name, 'mesh': 0}],
                    'meshes': [{'name': name, 'primitives': []}], 'bufferViews': [], 'accessors': [],
                    'materials': [], 'images': [], 'textures': [], 'samplers': []}
        self.materials = {}
        self.vertex_count = self.index_count = 0

    def view(self, raw, target, stride=None):
        self.data.extend(bytes((-len(self.data)) % 4))
        view = {'buffer': 0, 'byteOffset': len(self.data), 'byteLength': len(raw), 'target': target}
        if stride:
            view['byteStride'] = stride
        self.doc['bufferViews'].append(view)
        self.data.extend(raw)
        return len(self.doc['bufferViews']) - 1

    def accessor(self, view, count, kind, component=5126, offset=0, bounds=None):
        item = {'bufferView': view, 'byteOffset': offset, 'componentType': component, 'count': count, 'type': kind}
        if bounds:
            item['min'], item['max'] = bounds
        self.doc['accessors'].append(item)
        return len(self.doc['accessors']) - 1

    def material(self, texture, entry, emissive=False):
        key = (texture, entry.get('wrap_s', 10497), entry.get('wrap_t', 10497), entry.get('alpha_mode', 'OPAQUE'),
               entry.get('alpha_cutoff', .5), emissive)
        if key in self.materials:
            return self.materials[key]
        texture_index = len(self.doc['textures'])
        self.doc['images'].append({'uri': texture})
        self.doc['samplers'].append({'magFilter': 9729, 'minFilter': 9729, 'wrapS': key[1], 'wrapT': key[2]})
        self.doc['textures'].append({'source': texture_index, 'sampler': texture_index})
        material = {'name': self.name + '_' + str(texture_index), 'doubleSided': True,
                    'alphaMode': key[3], 'alphaCutoff': key[4],
                    'pbrMetallicRoughness': {'baseColorTexture': {'index': texture_index},
                                           'baseColorFactor': [1, 1, 1, 1], 'metallicFactor': 0, 'roughnessFactor': 1}}
        if key[3] == 'OPAQUE':
            material['extras'] = {'opaque': True}
        if emissive:
            material['emissiveFactor'] = [1, 1, 1]
            material['emissiveTexture'] = {'index': texture_index}
        self.doc['materials'].append(material)
        result = len(self.doc['materials']) - 1
        self.materials[key] = result
        return result

    def primitive(self, vertices, indices, texture, entry, gain=1, emissive=False):
        count = len(vertices) // 48
        if not count or len(vertices) != count * 48 or not indices or len(indices) % 3 or min(indices) < 0 or max(indices) >= count:
            raise ValueError('Invalid native GLB primitive')
        rows = list(struct.iter_unpack('<12f', vertices))
        if not all(math.isfinite(x) for row in rows for x in row):
            raise ValueError('Non-finite native GLB attribute')
        lo = [min(row[c] for row in rows) for c in range(3)]
        hi = [max(row[c] for row in rows) for c in range(3)]
        vb = self.view(vertices, 34962, 48)
        ii = array('I', indices)
        if sys.byteorder != 'little':
            ii.byteswap()
        ib = self.view(ii.tobytes(), 34963)
        attributes = {name: self.accessor(vb, count, kind, offset=offset, bounds=(lo, hi) if name == 'POSITION' else None)
                      for name, kind, offset in (('POSITION', 'VEC3', 0), ('NORMAL', 'VEC3', 12), ('TEXCOORD_0', 'VEC2', 24), ('COLOR_0', 'VEC4', 32))}
        self.doc['meshes'][0]['primitives'].append({'attributes': attributes, 'indices': self.accessor(ib, len(indices), 'SCALAR', 5125),
                                                   'material': self.material(texture, entry, emissive), 'mode': 4})
        self.vertex_count += count
        self.index_count += len(indices)

    def finish(self, path, gain=1):
        self.doc['buffers'] = [{'byteLength': len(self.data)}]
        self.doc['extras'] = {'axes': 'game units, Z up', 'rgb_gain': gain,
                              'color_policy': 'COLOR_0 RGB divided by per-group power-of-two gain; restore with public prop tint.'}
        document = json.dumps(self.doc, separators=(',', ':'), ensure_ascii=True).encode('utf-8')
        document += b' ' * ((-len(document)) % 4)
        binary = bytes(self.data) + bytes((-len(self.data)) % 4)
        raw = struct.pack('<III', 0x46546c67, 2, 28 + len(document) + len(binary))
        raw += struct.pack('<II', len(document), 0x4e4f534a) + document
        raw += struct.pack('<II', len(binary), 0x004e4942) + binary
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return {'file': path.as_posix(), 'vertices': self.vertex_count, 'indices': self.index_count,
                'primitives': len(self.doc['meshes'][0]['primitives']), 'rgb_gain': gain, 'sha256': sha(raw)}


def entry_parts(source, entry, gain):
    """Undo atlas packing losslessly, without baking/clamping repeated UV coordinates."""
    raw = (source / entry['vertices']).read_bytes()
    index_raw = (source / entry['indices']).read_bytes()
    stride = entry.get('vertex_stride', 32)
    image = Image.frombytes('RGBA', (entry['width'], entry['height']), (source / entry['rgba']).read_bytes())
    blocks = entry.get('sources') if stride == 64 else None
    blocks = blocks or [{'vertex_base': 0, 'vertex_count': entry['vertex_count'], 'index_base': 0, 'index_count': entry['index_count']}]
    vertex_total = index_total = 0
    for block in blocks:
        base, count, first, length = (block[k] for k in ('vertex_base', 'vertex_count', 'index_base', 'index_count'))
        if base != vertex_total or first != index_total:
            raise ValueError('Native material blocks do not partition their source buffers')
        rows = struct.iter_unpack('<' + str(stride // 4) + 'f', raw[base * stride:(base + count) * stride])
        converted = bytearray()
        for row in rows:
            color = row[8:12] if stride >= 48 else (1, 1, 1, 1)
            if not all(0 <= c / gain <= 1 for c in color[:3]) or not 0 <= color[3] <= 1:
                raise ValueError('Native vertex color cannot be represented by the group tint gain')
            converted.extend(struct.pack('<12f', *row[:8], *(c / gain for c in color[:3]), color[3]))
            if stride == 64 and tuple(row[12:16]) != tuple(block['rect']):
                raise ValueError('Atlas rectangle differs from its source material')
        indices = [v[0] - base for v in struct.iter_unpack('<I', index_raw[first * 4:(first + length) * 4])]
        tile = image
        if stride == 64:
            w, h, x, y = [int(round(value * side)) for value, side in zip(block['rect'], (image.width, image.height, image.width, image.height))]
            if not (w > 0 and h > 0 and 0 <= x < x + w <= image.width and 0 <= y < y + h <= image.height):
                raise ValueError('Atlas source tile lies outside its image')
            tile = image.crop((x, y, x + w, y + h))
        yield bytes(converted), indices, tile
        vertex_total += count
        index_total += length
    if (vertex_total, index_total) != (entry['vertex_count'], entry['index_count']):
        raise ValueError('Native material blocks leave geometry unexported')


def group_gain(source, entries):
    maximum = 1.0
    for entry in entries:
        stride = entry.get('vertex_stride', 32)
        if stride >= 48:
            for row in struct.iter_unpack('<' + str(stride // 4) + 'f', (source / entry['vertices']).read_bytes()):
                maximum = max(maximum, *row[8:11])
    return 2 ** math.ceil(math.log2(maximum))


def image_asset(source, output, role, relative, width, height, images, rows):
    raw = (source / relative).read_bytes()
    if len(raw) != width * height * 4:
        raise ValueError('Overlay RGBA dimensions differ')
    name = 'images/' + role
    (output / (name + '.rgba.bin')).write_bytes(raw)
    Image.frombytes('RGBA', (width, height), raw).save(output / (name + '.png'))
    images[role] = {'rgba': name + '.rgba.bin', 'png': name + '.png', 'width': width, 'height': height, 'rgba_sha256': sha(raw)}
    rows.append(f'image {role} {name}.rgba.bin {width} {height}')


def wav_bytes(pcm, rate, channels, begin=0, end=0):
    frame_bytes = channels * 2
    if not pcm or len(pcm) % frame_bytes or not (0 <= begin < (end or len(pcm) // frame_bytes) <= len(pcm) // frame_bytes):
        raise ValueError('Invalid native PCM/WAV loop dimensions')
    fmt = struct.pack('<HHIIHH', 1, channels, rate, rate * frame_bytes, frame_bytes, 16)
    body = b'WAVE' + b'fmt ' + struct.pack('<I', len(fmt)) + fmt
    if end:
        # RIFF smpl uses inclusive loop end; our source manifests use exclusive end.
        smpl = struct.pack('<9I', 0, 0, round(1_000_000_000 / rate), 60, 0, 0, 0, 1, 0)
        smpl += struct.pack('<6I', 0, 0, begin, end - 1, 0, 0)
        body += b'smpl' + struct.pack('<I', len(smpl)) + smpl
    body += b'data' + struct.pack('<I', len(pcm)) + pcm
    return b'RIFF' + struct.pack('<I', len(body)) + body


def plume_mesh():
    """Existing authored 3-ring/8-sided ShipEffects cone, rotated from +Z to +X."""
    vertices = []
    for extent, radius in ((0, 1), (.35, .6), (1, .02)):
        for side in range(9):
            angle = side * math.tau / 8
            y, z = math.cos(angle), math.sin(angle)
            vertices.append((extent, y * radius, z * radius, 0, y, z, side / 8, extent, 1, 1, 1, 1))
    indices = []
    for ring in range(2):
        for side in range(8):
            a = ring * 9 + side; b = a + 1; c = a + 9; d = c + 1
            indices.extend((a, b, c, b, d, c))
    return b''.join(struct.pack('<12f', *v) for v in vertices), indices


def optional_sprites(source, output, images, rows):
    absent = {'hit', 'explosion', 'projectile-impact', 'projectile-explosion'}
    for filename, tag, prefix in (('flight-effects.tsv', 'sprite', ''), ('weapons.tsv', 'effect', 'projectile-')):
        for line in (source / filename).read_text(encoding='ascii').splitlines():
            fields = line.split()
            if not fields or fields[0] != tag or len(fields) != 9:
                continue
            role = prefix + fields[1]
            if role not in absent:
                continue
            relative = fields[2]
            width, height, columns, atlas_rows, frames = map(int, fields[3:8])
            fps = float(fields[8])
            image_asset(source, output, role, relative, width, height, images, rows)
            images[role].update(columns=columns, rows=atlas_rows, frames=frames, fps=fps)
            rows.append(f'sprite {role} images/{role}.rgba.bin {width} {height} {columns} {atlas_rows} {frames} {fps:.9g}')
            absent.remove(role)
    return sorted(absent)


def export_audio(source, out, rows):
    result = {}
    for line in (source / 'audio.tsv').read_text(encoding='ascii').splitlines():
        fields = line.split()
        if not fields or fields[0] != 'clip':
            continue
        role, relative = fields[1:3]
        rate, channels, frames, begin, end = map(int, fields[3:])
        pcm = (source / relative).read_bytes()
        if len(pcm) != frames * channels * 2:
            raise ValueError('Native role PCM byte count differs')
        filename = 'audio/' + role + '.wav'
        (out / filename).write_bytes(wav_bytes(pcm, rate, channels, begin, end))
        info = {'file': filename, 'sample_rate': rate, 'channels': channels, 'frames': frames,
                'loop_begin_frame': begin, 'loop_end_frame': end, 'pcm_sha256': sha(pcm), 'gain': 1, 'pitch': 1}
        intro = loop = '-'
        if end:
            loop = 'audio/' + role + '.loop.wav'
            (out / loop).write_bytes(wav_bytes(pcm[begin * channels * 2:end * channels * 2], rate, channels))
            info['loop_file'] = loop
            if begin:
                intro = 'audio/' + role + '.intro.wav'
                (out / intro).write_bytes(wav_bytes(pcm[:begin * channels * 2], rate, channels))
                info['intro_file'] = intro
        rows.append(f'clip {role} {filename} {rate} {channels} {frames} {begin} {end} {intro} {loop}')
        result[role] = info
    return result


def music_source(source, identity):
    """Only sector records already verified from the owned Gemlik header/VAG inputs."""
    path = source / 'audio-extension.json'
    if not path.is_file():
        return None
    audio = json.loads(path.read_text(encoding='utf-8'))
    music = audio.get('clips', {}).get('music', {})
    parts = music.get('parts')
    if not parts:
        return None
    if len(parts) != 2 or audio.get('disc_identity') != identity:
        raise ValueError('Native music source identity differs from the verified disc')
    for part, track in zip(parts, (2, 3)):
        if (part.get('native_level'), part.get('track_index'), part.get('sample_rate')) != (13, track, 44100):
            raise ValueError('Native music must be verified Gemlik intro2/loop3')
        sector, size = part.get('sector'), part.get('vag_bytes')
        if (type(sector) is not int or type(size) is not int or sector < 1500 or size <= 48
                or sector * 2048 + size > identity['iso_bytes'] or not re.fullmatch('[0-9a-f]{64}', part.get('vag_sha256', ''))):
            raise ValueError('Invalid verified native music VAG range/hash')
    return {'intro_sector': parts[0]['sector'], 'loop_sector': parts[1]['sector'], 'native_level': 13,
            'tracks': [2, 3], 'parts': parts, 'disc_identity': identity,
            'source': 'Verified owned-disc Gemlik header/VAG sectors; JetFighterUpdateL13 requests2, music_StartTrackBody queues3.'}


def verify(output):
    manifest = json.loads((output / 'native-assets.json').read_text(encoding='utf-8'))
    if manifest.get('schema') != FORMAT or manifest.get('region') not in ('pal', 'ntsc'):
        raise ValueError('Unsupported native SDK asset manifest')
    if (output / READY).read_bytes() != f'SVSDK42ASSET1\n{manifest["region"]}\n'.encode('ascii'):
        raise ValueError('Incomplete native SDK assets')
    actual = inventory(output)
    if actual != manifest['files']:
        raise ValueError('Native SDK asset inventory changed')
    if (output / CHECKSUMS).read_bytes() != checksum_bytes(actual):
        raise ValueError('Native SDK checksums differ')
    for mesh in manifest['meshes'].values():
        doc, _ = glb_read(output / mesh['file'])
        for image in doc['images']:
            texture = (output / mesh['file']).parent / image['uri']
            if not texture.resolve().is_relative_to(output.resolve()) or not texture.is_file():
                raise ValueError('GLB texture escapes or is missing from native cache')
    for clip in manifest['audio'].values():
        with wave.open(str(output / clip['file']), 'rb') as wav:
            if (wav.getframerate(), wav.getnchannels(), wav.getnframes()) != (clip['sample_rate'], clip['channels'], clip['frames']):
                raise ValueError('Native WAV dimensions differ')
            pcm = wav.readframes(wav.getnframes())
            if sha(pcm) != clip['pcm_sha256']:
                raise ValueError('Native WAV PCM changed')
        unit = clip['channels'] * 2
        for key, begin, end in (('intro_file', 0, clip['loop_begin_frame']), ('loop_file', clip['loop_begin_frame'], clip['loop_end_frame'])):
            if key in clip:
                with wave.open(str(output / clip[key]), 'rb') as wav:
                    if wav.readframes(wav.getnframes()) != pcm[begin * unit:end * unit]:
                        raise ValueError('Native WAV intro/loop is not the exact original slice')
    return {'verified': True, 'region': manifest['region'], 'mesh_groups': len(manifest['meshes']),
            'audio_roles': len(manifest['audio']), 'files': len(actual)}


def inventory(output):
    return {p.relative_to(output).as_posix(): {'bytes': p.stat().st_size, 'sha256': sha(p.read_bytes())}
            for p in sorted(output.rglob('*')) if p.is_file() and p.relative_to(output).as_posix() not in ('native-assets.json', READY, CHECKSUMS)}


def checksum_bytes(files):
    return ''.join(f'{files[name]["sha256"]}  {name}\n' for name in sorted(files)).encode('utf-8')


def export(source, output, expected_region=None):
    import prepare_assets
    source, output = source.resolve(), output.resolve()
    if output.exists() or output.is_relative_to(source) or source.is_relative_to(output):
        raise ValueError('Native output must be a NEW folder separate from its source cache')
    source_check = prepare_assets.verify_cache(source, expected_region)
    source_manifest_raw = (source / 'asset-manifest.json').read_bytes()
    source_manifest = json.loads(source_manifest_raw)
    source_assets = json.loads((source / 'assets.json').read_text(encoding='utf-8'))
    groups = {}
    for entry in source_assets['assets']:
        groups.setdefault(group_id(entry), []).append(entry)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.' + output.name + '.preparing-', dir=output.parent) as temporary:
        out = Path(temporary) / 'complete'
        for folder in ('models', 'textures', 'images', 'audio'):
            (out / folder).mkdir(parents=True, exist_ok=True)
        rows = ['format 1']
        meshes = {}
        for name, entries in groups.items():
            print('Native SDK GLB: ' + name, flush=True)
            gain = group_gain(source, entries)
            writer = Glb(name)
            for entry in entries:
                for vertices, indices, image in entry_parts(source, entry, gain):
                    writer.primitive(vertices, indices, png_texture(out, image), entry)
            info = writer.finish(out / ('models/' + name + '.glb'), gain)
            info['file'] = 'models/' + name + '.glb'
            info['source_assets'] = [entry['id'] for entry in entries]
            meshes[name] = info
            rows.append(f'mesh {name} {info["file"]} {gain}')
        sky = Image.frombytes('RGBA', (2048, 1024), (source / 'space_sky.rgba.bin').read_bytes())
        vv, ii = sphere(64, 32)
        sky_vertices = b''.join(struct.pack('<12f', *v[:3], *(-c for c in v[3:6]), *v[6:8], 1, 1, 1, 1) for v in vv)
        inward = [i for at in range(0, len(ii), 3) for i in (ii[at], ii[at + 2], ii[at + 1])]
        writer = Glb('space_sky')
        writer.primitive(sky_vertices, inward, png_texture(out, sky), {'wrap_s': 10497, 'wrap_t': 33071}, emissive=True)
        info = writer.finish(out / 'models/space_sky.glb'); info['file'] = 'models/space_sky.glb'
        info['geometry'] = 'Authored inward unit sphere; original native flight sky panorama, no fabricated game geometry.'
        meshes['space_sky'] = info; rows.append('mesh space_sky models/space_sky.glb 1')
        flame = Image.frombytes('RGBA', (32, 32), (source / 'flame.rgba.bin').read_bytes())
        writer = Glb('flame')
        cone_vertices, cone_indices = plume_mesh()
        writer.primitive(cone_vertices, cone_indices, png_texture(out, flame), {'alpha_mode': 'BLEND', 'wrap_s': 33071, 'wrap_t': 33071}, emissive=True)
        info = writer.finish(out / 'models/flame.glb'); info['file'] = 'models/flame.glb'
        meshes['flame'] = info; rows.append('mesh flame models/flame.glb 1')
        images = {}
        for role, name, width, height in (('font', 'font.rgba.bin', 256, 128), ('radar', 'radar.rgba.bin', 128, 128),
                                         ('flame', 'flame.rgba.bin', 32, 32), ('reticle-ring', 'reticle-ring.rgba.bin', 64, 64),
                                         ('reticle-marks', 'reticle-marks.rgba.bin', 64, 64), ('reticle-center', 'reticle-center.rgba.bin', 32, 32)):
            image_asset(source, out, role, name, width, height, images, rows)
        images['flame'].update(columns=1, rows=1, frames=1, fps=0)
        indices, palette = (source / 'health.indices.bin').read_bytes(), (source / 'health.palette.rgba.bin').read_bytes()
        health = b''.join(palette[i * 4:i * 4 + 4] for i in indices)
        (out / 'images/health.rgba.bin').write_bytes(health)
        Image.frombytes('RGBA', (128, 128), health).save(out / 'images/health.png')
        images['health'] = {'rgba': 'images/health.rgba.bin', 'png': 'images/health.png', 'width': 128, 'height': 128,
                            'indices': 'images/health.indices.bin', 'palette': 'images/health.palette.rgba.bin'}
        rows.append('image health images/health.rgba.bin 128 128')
        (out / 'images/health.indices.bin').write_bytes(indices); (out / 'images/health.palette.rgba.bin').write_bytes(palette)
        (out / 'images/font.tsv').write_bytes((source / 'font.tsv').read_bytes())
        absent_sprites = optional_sprites(source, out, images, rows)
        for name in ('flight-effects.tsv', 'weapons.tsv'):
            native_rows = []
            for line in (source / name).read_text(encoding='ascii').splitlines():
                fields = line.split()
                if fields and fields[0] == 'health':
                    fields[1:3] = ['images/health.indices.bin', 'images/health.palette.rgba.bin']
                elif fields and fields[0] in ('sprite', 'reticle', 'effect'):
                    role = ('reticle-' if fields[0] == 'reticle' else 'projectile-' if fields[0] == 'effect' else '') + fields[1]
                    fields[2] = 'images/' + role + '.rgba.bin'
                native_rows.append(' '.join(fields))
            (out / name).write_bytes(('\n'.join(native_rows) + '\n').encode('ascii'))
        audio = export_audio(source, out, rows)
        native_music = music_source(source, source_manifest['disc_identity'])
        if native_music:
            rows.append(f'music-source {native_music["intro_sector"]} {native_music["loop_sector"]}')
        (out / 'native-assets.tsv').write_bytes(('\n'.join(rows) + '\n').encode('ascii'))
        if prepare_assets.file_inventory(source) != source_manifest['files'] or (source / 'asset-manifest.json').read_bytes() != source_manifest_raw:
            raise ValueError('Source cache changed during native export')
        manifest = {'schema': FORMAT, 'region': source_manifest['region'], 'requires_public_api': '1.42',
                    'path_scope': 'All resource paths relative to this native-assets.tsv directory, under the installed plugin.', 'source_meshes': len(source_assets['assets']),
                    'destinations': 18, 'source_manifest_sha256': sha(source_manifest_raw), 'source_verified_unchanged': True,
                    'meshes': meshes, 'images': images, 'audio': audio,
                    'audio_policy': 'Exact original PCM in 16-bit WAV; smpl markers retained, plus exact intro/loop slices because stock SDK loops whole buffers.',
                    'color_policy': 'Power-of-two RGB scaling per group and public prop tint preserve original overbright RGB while COLOR_0 remains conforming.',
                    'optional_sprites_absent_in_source': absent_sprites,
                    'music_source': native_music,
                    'files': inventory(out)}
        (out / 'native-assets.json').write_bytes(encoded(manifest))
        (out / CHECKSUMS).write_bytes(checksum_bytes(manifest['files']))
        (out / READY).write_bytes(f'SVSDK42ASSET1\n{manifest["region"]}\n'.encode('ascii'))
        result = verify(out)
        if output.exists():
            raise ValueError('Native output appeared during export; refusing to overwrite it')
        out.rename(output)
    return {'output': str(output), **result}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--region', choices=('pal', 'ntsc'))
    args = parser.parse_args(argv)
    if args.verify:
        result = verify(args.verify.resolve())
    elif args.source and args.out:
        result = export(args.source, args.out, args.region)
    else:
        parser.error('provide --source and --out, or --verify')
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
