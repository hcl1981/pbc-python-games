#!/usr/bin/env python3
"""Builds the data for Jump 'n Bump (PBC+ MicroPython game).

    python3 jumpnbump_grafik.py [output directory]

Reads the original Jump 'n Bump data in roh/jumpnbump/ (Brainchild Design,
GPL v2 or later, see roh/jumpnbump/COPYING) and writes

  jumpnbump_titel.png   the title picture, 240x280
  jumpnbump_daten.bin   palette, level picture, foreground mask and all
                        sprites in one file (layout below)

Layout of jumpnbump_daten.bin: 8 bytes header (b'JNB1', number of sprites
as uint16, size of the sprite pixels as uint16), then one zlib stream with
  512 bytes     palette, 256 colours RGB565 little-endian
  90112 bytes   level picture 352x256, one palette index per pixel
  11264 bytes   foreground mask 352x256, 1 bit per pixel (44 bytes a row)
  n * 8 bytes   sprite table: width, height, hotspot x, hotspot y (int8),
                offset into the pixels (uint32)
  rest          sprite pixels, one palette index each, 0 = transparent
Sprites: 0-35 the two rabbits (18 pictures each), 36-115 the objects
(objects.pcx 0-79), 116-125 the digits. Needs Pillow for the title only.
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..')
RAW = os.path.join(HERE, 'roh', 'jumpnbump')
W, H, PLAY_W = 400, 256, 352


def read_pcx(path):
    """(width, height, indices, palette) of an 8-bit PCX file."""
    raw = open(path, 'rb').read()
    assert raw[0] == 0x0A and raw[3] == 8 and raw[65] == 1, path
    w = (raw[8] | raw[9] << 8) - (raw[4] | raw[5] << 8) + 1
    h = (raw[10] | raw[11] << 8) - (raw[6] | raw[7] << 8) + 1
    bpl = raw[66] | raw[67] << 8
    pix = bytearray(w * h)
    pos = 128
    for y in range(h):
        line = bytearray()
        while len(line) < bpl:
            a = raw[pos]
            pos += 1
            if a & 0xC0 == 0xC0:
                line.extend([raw[pos]] * (a & 0x3F))
                pos += 1
            else:
                line.append(a)
        pix[y * w:(y + 1) * w] = line[:w]
    pal = raw[-768:] if raw[-769] == 0x0C else None
    return w, h, pix, pal


def read_gob(name):
    """Sprites of an atlas: list of (w, h, hotspot x, hotspot y, pixels)."""
    w, h, pix, _ = read_pcx(os.path.join(RAW, name + '.pcx'))
    imgs, cur = [], {}
    for line in open(os.path.join(RAW, name + '.txt')):
        if ':' not in line:
            continue
        key, val = [s.strip() for s in line.split(':', 1)]
        if key == 'image':
            if cur:
                imgs.append(cur)
            cur = {}
        elif key != 'num_images':
            cur[key] = int(val)
    imgs.append(cur)
    out = []
    for i in imgs:
        data = bytearray()
        for row in range(i['height']):
            s = (i['y'] + row) * w + i['x']
            data += pix[s:s + i['width']] if i['y'] + row < h else bytes(i['width'])
        out.append((i['width'], i['height'], i['hotspot_x'], i['hotspot_y'], bytes(data)))
    return out


def main():
    w, h, level, pal = read_pcx(os.path.join(RAW, 'level.pcx'))
    assert (w, h) == (W, H) and pal
    _, _, mask, _ = read_pcx(os.path.join(RAW, 'mask.pcx'))
    palette = b''.join(struct.pack('<H', (pal[i * 3] & 0xF8) << 8 | (pal[i * 3 + 1] & 0xFC) << 3 | pal[i * 3 + 2] >> 3)
                       for i in range(256))
    lv = b''.join(bytes(level[y * W:y * W + PLAY_W]) for y in range(H))
    bits = bytearray(44 * H)
    for y in range(H):
        for x in range(PLAY_W):
            if mask[y * W + x]:
                bits[y * 44 + (x >> 3)] |= 0x80 >> (x & 7)

    sprites = read_gob('rabbit')[:36] + read_gob('objects')[:80] + read_gob('numbers')[:10]
    assert len(sprites) == 126
    table, pixels = b'', b''
    for sw, sh, hx, hy, data in sprites:
        table += struct.pack('<BBbbI', sw, sh, hx, hy, len(pixels))
        pixels += data
    assert len(pixels) < 65536
    blob = palette + lv + bytes(bits) + table + pixels
    z = zlib.compressobj(9, zlib.DEFLATED, 12)          # 4 KB window: little RAM to unpack
    packed = z.compress(blob) + z.flush()
    path = os.path.join(OUT, 'jumpnbump_daten.bin')
    open(path, 'wb').write(b'JNB1' + struct.pack('<HH', len(sprites), len(pixels)) + packed)
    print('%s: %d Bytes (unpacked %d), %d sprites, %d sprite pixels'
          % (path, 8 + len(packed), len(blob), len(sprites), len(pixels)))

    from PIL import Image
    title = Image.open(os.path.join(RAW, 'title.png')).convert('RGB')
    assert title.size == (960, 1120)
    title = title.resize((240, 280), Image.LANCZOS)
    path = os.path.join(OUT, 'jumpnbump_titel.png')
    title.save(path, optimize=True)
    print('%s: %d Bytes' % (path, os.path.getsize(path)))


if __name__ == '__main__':
    main()
