# SPDX-License-Identifier: GPL-3.0-or-later
"""Only the RGBA operations used by Space Voyages. No desktop or device APIs."""
from pathlib import Path
import struct
import zlib
from vendor.openrac.editor import pngio


class Resampling:
    NEAREST = 0


def new(mode, size):
    return frombytes(mode, size, bytes(4 * size[0] * size[1]))


def open(source):
    raw = source.read() if hasattr(source, 'read') else Path(source).read_bytes()
    w, h, rgba = pngio.read(raw)
    return frombytes('RGBA', (w, h), rgba)


def frombytes(mode, size, data):
    if mode != 'RGBA' or min(size) <= 0 or len(data) != 4 * size[0] * size[1]:
        raise ValueError('Invalid RGBA texture')
    return Image(size, data)


def _chunk(kind, payload):
    return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', zlib.crc32(kind + payload))


class Image:
    def __init__(self, size, data):
        self.size = self.width, self.height = size
        self.data = bytearray(data)

    def convert(self, mode):
        if mode != 'RGBA':
            raise ValueError('Only RGBA textures are supported')
        return self

    def tobytes(self):
        return bytes(self.data)

    def load(self):
        return self

    def __getitem__(self, xy):
        return self.getpixel(xy)

    def getpixel(self, xy):
        x, y = xy
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError(xy)
        return struct.unpack_from('4B', self.data, 4 * (y * self.width + x))

    def getextrema(self):
        return tuple((min(channel), max(channel)) for channel in (self.data[i::4] for i in range(4)))

    def putdata(self, pixels):
        raw = b''.join(map(bytes, pixels))
        if len(raw) != len(self.data):
            raise ValueError('Unexpected pixel count')
        self.data[:] = raw

    def paste(self, source, xy):
        x, y = xy
        w, h = source.size
        if x < 0 or y < 0 or x + w > self.width or y + h > self.height:
            raise ValueError('Atlas paste outside bounds')
        raw = source.tobytes()
        for row in range(h):
            start = 4 * ((y + row) * self.width + x)
            self.data[start:start + 4*w] = raw[row * 4*w:(row + 1) * 4*w]

    def crop(self, box):
        x, y, right, bottom = box
        if not (0 <= x < right <= self.width and 0 <= y < bottom <= self.height):
            raise ValueError('Invalid atlas rectangle')
        pixels = b''.join(self.data[4*(row*self.width+x):4*(row*self.width+right)]
                          for row in range(y, bottom))
        return frombytes('RGBA', (right-x, bottom-y), pixels)

    def resize(self, size, resample):
        # The atlas builder only stretches single columns into edge gutters.
        width, height = size
        if self.width != 1 or height != self.height or resample != Resampling.NEAREST:
            raise ValueError('Expected a one-pixel atlas edge')
        return frombytes('RGBA', size, b''.join(self.data[i:i+4] * width for i in range(0, height*4, 4)))

    def save(self, path, format='PNG', optimize=False):
        if format != 'PNG':
            raise ValueError('Only PNG output is supported')
        stride = 4 * self.width
        rows = b''.join(b'\0' + self.data[i:i+stride] for i in range(0, len(self.data), stride))
        header = struct.pack('>IIBBBBB', self.width, self.height, 8, 6, 0, 0, 0)
        Path(path).write_bytes(pngio.SIGNATURE + _chunk(b'IHDR', header)
                               + _chunk(b'IDAT', zlib.compress(rows)) + _chunk(b'IEND', b''))
