#!/usr/bin/env python3
"""Builds the graphics for Pictris (PBC+, MicroPython).

    python3 pictris_grafik.py            writes ../pictris_*.png

Needs Pillow. The title uses roh/pictris_titel_roh.jpg (896x1200).
All files are 8-bit palette PNGs, which pbc.load_image() reads.
"""
import os, random
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..')
FONT = '/usr/share/fonts/pc/Px_IBM_BIOS.ttf'      # 8x8 pixel font for the labels

T = 13                                            # tile size
# piece colours (index 1..7): I O T S Z J L -- own assignment
COLORS = [(140, 220, 20), (255, 60, 200), (255, 210, 0), (0, 205, 225),
          (255, 125, 0), (240, 35, 45), (40, 95, 255)]
CELL = (11, 15, 34)                               # empty cell
GRID = (20, 27, 54)                               # grid line
PANEL = (8, 11, 26)                               # value areas (same in pictris.py)
BG = (5, 7, 18)


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def block(col, size=T):
    """Shaded block with a bright edge and a small gloss mark."""
    im = Image.new('RGB', (size, size), mix(col, (0, 0, 0), 0.62))
    d = ImageDraw.Draw(im)
    s = size - 1
    d.rectangle([1, 1, s - 1, s - 1], fill=mix(col, (0, 0, 0), 0.30))    # lower right bevel
    d.polygon([(1, 1), (s - 1, 1), (1, s - 1)], fill=mix(col, (255, 255, 255), 0.45))
    f = 3 if size >= 10 else 1
    d.rectangle([f, f, s - f, s - f], fill=col)                          # face
    if size >= 10:
        gl = mix(col, (255, 255, 255), 0.85)
        d.line([(4, 4), (6, 4)], fill=gl)
        d.line([(4, 4), (4, 6)], fill=gl)
        d.point((s - 4, s - 4), fill=mix(col, (0, 0, 0), 0.18))
    return im


def empty():
    im = Image.new('RGB', (T, T), CELL)
    d = ImageDraw.Draw(im)
    d.line([(T - 1, 0), (T - 1, T - 1)], fill=GRID)
    d.line([(0, T - 1), (T - 1, T - 1)], fill=GRID)
    return im


def ghost(col):
    im = empty()
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, T - 2, T - 2], fill=mix(CELL, col, 0.14), outline=mix(CELL, col, 0.62))
    for p in ((0, 0), (T - 2, 0), (0, T - 2), (T - 2, T - 2)):
        d.point(p, fill=CELL)
    return im


def flash():
    im = Image.new('RGB', (T, T), (255, 255, 255))
    ImageDraw.Draw(im).rectangle([0, 0, T - 1, T - 1], outline=(190, 225, 255))
    return im


def save(im, name, colors=None):
    if colors:
        im = im.quantize(colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    else:
        im = im.convert('P', palette=Image.Palette.ADAPTIVE, colors=256)
    p = os.path.join(OUT, name)
    im.save(p, optimize=True)
    print(name, im.size, os.path.getsize(p), 'bytes')


def tiles():
    """Sheet: 0 empty, 1-7 blocks, 8-14 ghosts, 15 flash, 16 grey, 17 flash dim."""
    grey = block((120, 128, 150))
    dim = Image.blend(flash(), empty(), 0.55)
    lst = [empty()] + [block(c) for c in COLORS] + [ghost(c) for c in COLORS] + [flash(), grey, dim]
    im = Image.new('RGB', (T * len(lst), T))
    for i, t in enumerate(lst):
        im.paste(t, (i * T, 0))
    save(im, 'pictris_kacheln.png')


def stars(d, w, h, n, seed):
    r = random.Random(seed)
    for _ in range(n):
        x, y = r.randrange(w), r.randrange(h)
        c = r.choice([(40, 52, 96), (60, 76, 130), (26, 34, 70)])
        d.point((x, y), fill=c)
        if r.random() < 0.15:
            d.line([(x - 1, y), (x + 1, y)], fill=c)
            d.line([(x, y - 1), (x, y + 1)], fill=c)


def bevel(d, box, light, dark, n=1):
    x0, y0, x1, y1 = box
    for i in range(n):
        d.line([(x0 + i, y0 + i), (x1 - i, y0 + i)], fill=light)
        d.line([(x0 + i, y0 + i), (x0 + i, y1 - i)], fill=light)
        d.line([(x1 - i, y0 + i), (x1 - i, y1 - i)], fill=dark)
        d.line([(x0 + i, y1 - i), (x1 - i, y1 - i)], fill=dark)


# Layout shared with pictris.py: well at (19, 17), 10x19 cells of 13 px.
# The panel has round corners (radius 42 px): frame and side panels are
# placed so that nothing of them lies in a hidden corner.
WX, WY = 19, 17
ROWS = 19
PANELS = [('NEXT', 27, 54, COLORS[3]), ('SCORE', 84, 40, COLORS[2]), ('LEVEL', 127, 40, COLORS[0]),
          ('LINES', 170, 40, COLORS[4]), ('BEST', 213, 40, COLORS[1])]
PX, PW = 157, 80


def background():
    im = Image.new('RGB', (240, 280), BG)
    d = ImageDraw.Draw(im)
    for y in range(280):                          # faint vertical gradient
        d.line([(0, y), (239, y)], fill=mix(BG, (14, 12, 40), y / 280))
    stars(d, 240, 280, 70, 7)
    # well frame: dark gap, steel bevel, coloured pin stripe
    x0, y0, x1, y1 = WX, WY, WX + 10 * T - 1, WY + ROWS * T - 1
    d.rectangle([x0 - 5, y0 - 5, x1 + 5, y1 + 5], fill=(58, 70, 112))
    bevel(d, (x0 - 5, y0 - 5, x1 + 5, y1 + 5), (132, 150, 205), (24, 30, 58), 2)
    d.rectangle([x0 - 2, y0 - 2, x1 + 2, y1 + 2], outline=(0, 205, 225))
    d.rectangle([x0 - 1, y0 - 1, x1 + 1, y1 + 1], outline=(3, 4, 12))
    for (cx, cy) in ((x0 - 5, y0 - 5), (x1 + 2, y0 - 5), (x0 - 5, y1 + 2), (x1 + 2, y1 + 2)):
        d.rectangle([cx, cy, cx + 3, cy + 3], fill=(255, 210, 0), outline=(120, 90, 0))
    e = empty()
    for r in range(ROWS):
        for c in range(10):
            im.paste(e, (x0 + c * T, y0 + r * T))
    # side panels
    f = ImageFont.truetype(FONT, 8)
    for name, y, h, col in PANELS:
        d.rectangle([PX, y, PX + PW - 1, y + h - 1], fill=PANEL)
        d.rectangle([PX, y, PX + PW - 1, y + 13], fill=mix(col, (0, 0, 0), 0.72))
        d.line([(PX, y + 13), (PX + PW - 1, y + 13)], fill=mix(col, (0, 0, 0), 0.35))
        bevel(d, (PX, y, PX + PW - 1, y + h - 1), mix(col, (0, 0, 0), 0.25), mix(col, (0, 0, 0), 0.6))
        for p in ((PX, y), (PX + PW - 1, y), (PX, y + h - 1), (PX + PW - 1, y + h - 1)):
            d.point(p, fill=BG)
        d.rectangle([PX + 4, y + 4, PX + 8, y + 8], fill=col)             # small block bullet
        d.point((PX + 5, y + 5), fill=(255, 255, 255))
        w = int(d.textlength(name, font=f))
        d.text((PX + 12 + (PW - 16 - w) // 2, y + 3), name, font=f, fill=mix(col, (255, 255, 255), 0.55))
    save(im, 'pictris_feld.png')


LETTERS = {
    'P': ['11110', '10001', '10001', '11110', '10000', '10000', '10000'],
    'I': ['111', '010', '010', '010', '010', '010', '111'],
    'C': ['01111', '10000', '10000', '10000', '10000', '10000', '01111'],
    'T': ['11111', '00100', '00100', '00100', '00100', '00100', '00100'],
    'R': ['11110', '10001', '10001', '11110', '10100', '10010', '10001'],
    'S': ['01111', '10000', '10000', '01110', '00001', '00001', '11110'],
}


def logo(im, text, top, b=6):
    """Letters built from small shaded blocks, one colour per letter."""
    cols = sum(len(LETTERS[ch][0]) for ch in text) + len(text) - 1
    left = (im.width - cols * b) // 2
    cells = []
    x = left
    order = [5, 4, 2, 0, 3, 6, 1]                 # red orange yellow green cyan blue pink
    for n, ch in enumerate(text):
        g = LETTERS[ch]
        for r, row in enumerate(g):
            for c, v in enumerate(row):
                if v == '1':
                    cells.append((x + c * b, top + r * b, COLORS[order[n % 7]]))
        x += (len(g[0]) + 1) * b
    d = ImageDraw.Draw(im)
    for (cx, cy, _) in cells:                     # drop shadow, then dark outline
        d.rectangle([cx + 1, cy + 2, cx + b + 3, cy + b + 4], fill=(0, 0, 6))
    for (cx, cy, _) in cells:
        d.rectangle([cx - 2, cy - 2, cx + b + 1, cy + b + 1], fill=(10, 10, 28))
    for (cx, cy, _) in cells:
        d.rectangle([cx - 1, cy - 1, cx + b, cy + b], fill=(245, 248, 255))
    for (cx, cy, col) in cells:
        im.paste(block(col, b), (cx, cy))


def falling(im):
    """The generated picture shows falling pieces that do not exist in the
    game (three and five blocks). Paint the sky over them and draw three
    real four-block pieces in the same neon look."""
    from PIL import ImageFilter
    import random
    rnd = random.Random(7)
    y0, y1 = 62, 182
    d = ImageDraw.Draw(im)
    # sky: per row the darkest colour of the row (the gaps between the pieces)
    for y in range(y0, y1):
        row = sorted((im.getpixel((x, y)) for x in range(0, 240, 3)), key=sum)
        d.line([(0, y), (239, y)], fill=row[len(row) // 8])
    for _ in range(26):
        x, y = rnd.randrange(240), rnd.randrange(y0, y1)
        v = rnd.choice((70, 90, 120, 170))
        d.point((x, y), fill=(v, v, min(255, v + 40)))
    b = 21                                        # block size
    pieces = (                                    # cells, colour, x, y
        (((0, 0), (0, 1), (1, 1), (1, 2)), (40, 215, 255), 30, 96),      # S, upright
        (((0, 0), (1, 0), (2, 0), (1, 1)), (255, 60, 215), 92, 78),      # T
        (((0, 0), (0, 1), (0, 2), (1, 2)), (255, 150, 30), 164, 104),    # L
    )
    glow = Image.new('RGB', im.size, (0, 0, 0))
    g = ImageDraw.Draw(glow)
    for cells, col, px, py in pieces:
        for cx, cy in cells:
            x, y = px + cx * b, py + cy * b
            g.rectangle([x - 3, y - 3, x + b + 2, y + b + 2], fill=col)
        x, y = px + min(c[0] for c in cells) * b, py
        w = (max(c[0] for c in cells) + 1 - min(c[0] for c in cells)) * b
        for k in range(26):                       # trail above the piece
            g.line([(x + 2, y - 4 - k), (x + w - 3, y - 4 - k)],
                   fill=tuple(c * (26 - k) // 70 for c in col))
    glow = glow.filter(ImageFilter.GaussianBlur(5))
    im.paste(Image.composite(Image.blend(im, glow, 0.5), im, Image.new('L', im.size, 0)), (0, 0))
    box = (0, y0 - 30, 240, y1 + 6)
    part = im.crop(box)
    from PIL import ImageChops
    im.paste(ImageChops.add(part, glow.crop(box).point(lambda v: v * 6 // 10)), box)
    d = ImageDraw.Draw(im)
    for cells, col, px, py in pieces:
        dark = tuple(c * 5 // 11 for c in col)
        light = tuple(min(255, c + 110) for c in col)
        for cx, cy in cells:
            x, y = px + cx * b, py + cy * b
            d.rectangle([x, y, x + b - 1, y + b - 1], fill=(8, 8, 26))
            d.rectangle([x + 1, y + 1, x + b - 2, y + b - 2], fill=col)
            d.rectangle([x + 3, y + 3, x + b - 4, y + b - 4], fill=dark)
            d.rectangle([x + 5, y + 5, x + b - 6, y + b - 6], fill=col)
            d.line([(x + 5, y + 5), (x + b - 6, y + 5)], fill=light)
            d.line([(x + 5, y + 5), (x + 5, y + b - 6)], fill=light)


def title():
    src = Image.open(os.path.join(HERE, 'roh', 'pictris_titel_roh.jpg')).convert('RGB')
    top = 90
    im = src.crop((0, top, 896, top + 1045)).resize((240, 280), Image.LANCZOS)
    falling(im)
    logo(im, 'PICTRIS', 25)                       # low enough to clear the round corners
    d = ImageDraw.Draw(im)
    # panel for "Press B" and the high score (text drawn by the game)
    d.rectangle([28, 221, 211, 269], fill=(3, 4, 12))
    d.rectangle([30, 223, 209, 267], fill=PANEL, outline=(0, 205, 225))
    for p in ((30, 223), (209, 223), (30, 267), (209, 267)):
        d.point(p, fill=(3, 4, 12))
    save(im, 'pictris_titel.png', 96)


if __name__ == '__main__':
    tiles()
    background()
    title()
