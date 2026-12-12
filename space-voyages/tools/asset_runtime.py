# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed entry point of the bundled Windows extractor."""
import os
from pathlib import Path
import struct
import sys
import tempfile

import prepare_assets
import native_sdk_assets
import audio_assets


def self_test():
    for name in ('_winapi', 'winreg', '_socket', '_ctypes'):
        if name in sys.builtin_module_names:
            raise RuntimeError('Unexpected module ' + name)
    for name in ('system', 'kill', 'startfile', 'spawnv', 'execv'):
        if hasattr(os, name):
            raise RuntimeError('Unexpected os function ' + name)
    import signal
    if hasattr(signal, 'set_wakeup_fd'):
        raise RuntimeError('Unexpected signal wakeup API')
    prepare_assets.verify_vendor()
    prepare_assets.activate_editor()
    import level, lighting, port, formats
    import rgba_image
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / 'test audio'
        root.mkdir()
        tex = root / 'texture.png'
        rgba_image.frombytes('RGBA', (1, 1), b'abcd').save(tex)
        if rgba_image.open(tex).tobytes() != b'abcd':
            raise RuntimeError('PNG roundtrip failed')
        raw = bytearray(48)
        raw[:4] = b'VAGp'
        struct.pack_into('>II', raw, 12, 16, 44100)
        (root / 'in.vag').write_bytes(raw + bytes((12, 1)) + b'\x11' * 14)
        audio_assets.call_tool(prepare_assets.audio_baker(),
                               ['vag', root/'in.vag', root/'out.pcm', root/'info.json'])
        if struct.unpack('<28h', (root/'out.pcm').read_bytes()) != (1,) * 28:
            raise RuntimeError('ADPCM smoke test failed')
    print('Offline disc readers, level exporter, PNG and audio ready')


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        self_test()
    else:
        raise SystemExit(prepare_assets.main())
