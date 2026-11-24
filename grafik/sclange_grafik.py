#!/usr/bin/env python3
"""Builds the graphics for Sclange (PBC+ MicroPython game).

    python3 sclange_grafik.py [output directory]

Writes sclange_titel.png (240x280 title picture with logo),
sclange_kacheln.png (sprite sheet, 16 px tiles, 8 per row) and
sclange_kopf.png (240x44 score bar). Needs Pillow; the logo uses a
system font (first one found in FONTS).
"""
import math
import os
import random
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..')
RAW = os.path.join(HERE, 'roh', 'sclange_titel_roh.jpg')
FONTS = ['/usr/share/fonts/truetype/msttcorefonts/ariblk.ttf',
         '/usr/share/fonts/truetype/lato/Lato-Black.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']
T = 16                                   # tile size
HW = 7                                   # half the width of the body

# Snake colours: highlight, light, mid, dark, outline
S_HL, S_LI, S_MI, S_DK, S_OL = ((178, 246, 96), (112, 222, 60), (58, 184, 54),
                                (26, 128, 50), (8, 52, 30))
D_HL, D_LI, D_MI, D_DK, D_OL = ((214, 222, 170), (168, 190, 120), (120, 150, 96),
                                (78, 104, 78), (30, 44, 40))   # crashed head
GROUND = ((29, 82, 46), (35, 92, 50))   # soft checkerboard


def shade(d, e, pal):
    """Colour from distance to the centre line (d) and to the edge (e)."""
    if e < 1:
        return pal[4]
    if e < 2:
        return pal[3]
    if d < 1:
        return pal[0]
    if d < 3:
        return pal[1]
    return pal[2]


def tile(fn, pal=(S_HL, S_LI, S_MI, S_DK, S_OL)):
    """fn(x, y) at pixel centres -> None (transparent) or (d, e)."""
    im = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    for y in range(T):
        for x in range(T):
            r = fn(x + 0.5, y + 0.5)
            if r is not None:
                im.putpixel((x, y), shade(r[0], r[1], pal) + (255,))
    return im


def rot4(im):
    """The tile and its three clockwise turns: right, down, left, up."""
    return [im, im.rotate(-90), im.rotate(180), im.rotate(90)]


def straight(x, y):
    d = abs(y - 8)
    return (d, HW - d) if d < HW else None


def bulge(x, y):
    hw = HW + 1.3 * math.exp(-((x - 8) / 4.0) ** 2)
    d = abs(y - 8)
    return (d * HW / hw, hw - d) if d < hw else None


def corner(x, y):
    # joins the right and the bottom side: ring around the corner (16, 16)
    r = math.hypot(x - 16, y - 16)
    d = abs(r - 8)
    return (d, HW - d) if d < HW else None


def tail(x, y):
    # joined on the right, tip pointing left
    if x < 2:
        return None
    hw = HW * ((x - 2) / 14.0) ** 0.6
    d = abs(y - 8)
    return (d, min(hw - d, (x - 2) * 0.8)) if d < hw else None


def head(x, y):
    # looks to the right, neck on the left
    r = math.hypot((x - 8.4) / 7.6, (y - 8) / 8.0)
    best = None
    if r < 1:
        best = (r * 5.5, (1 - r) * 7.8)
    d = abs(y - 8)
    if x < 4 and d < HW and (best is None or HW - d > best[1]):
        best = (d, HW - d)
    return best


def body_tiles():
    h = tile(straight)
    for y in range(2, 14):               # ring between two segments
        h.putpixel((0, y), S_DK + (255,))
    for x, y0, y1 in ((6, 7, 8), (7, 6, 9), (8, 5, 10), (9, 5, 10), (10, 6, 9), (11, 7, 8)):
        for y in range(y0, y1 + 1):      # diamond on the back
            h.putpixel((x, y), S_DK + (255,))
    for x, y in ((8, 7), (9, 7), (8, 8), (9, 8)):
        h.putpixel((x, y), S_MI + (255,))
    return h


def head_tile(kind):
    pal = (D_HL, D_LI, D_MI, D_DK, D_OL) if kind == 'dead' else (S_HL, S_LI, S_MI, S_DK, S_OL)
    im = tile(head, pal)
    px = im.load()
    white, black = (255, 255, 255, 255), (12, 16, 24, 255)
    ex = 5 if kind == 'open' else 7
    for ey, py in ((2, 3), (10, 11)):    # an eye on each side, seen from above
        if kind == 'dead':
            for dx, dy in ((0, 0), (3, 0), (1, 1), (2, 1), (1, 2), (2, 2), (0, 3), (3, 3)):
                px[ex + dx, ey + dy] = black
        else:
            for dx in range(4):
                for dy in range(4):
                    px[ex + dx, ey + dy] = white
            for dx in (2, 3):
                for dy in (0, 1):
                    px[ex + dx, py + dy] = black
    if kind == 'open':                   # mouth with tongue
        for x in range(9, 16):
            w = (x - 8) * 0.62
            for y in range(T):
                if abs(y + 0.5 - 8) < w and px[x, y][3]:
                    px[x, y] = (96, 14, 30, 255) if abs(y + 0.5 - 8) < w - 1 else S_OL + (255,)
        for x in range(10, 14):
            px[x, 7] = px[x, 8] = (236, 70, 90, 255)
    else:
        nose = pal[3] + (255,)
        px[13, 6] = px[13, 9] = nose
        px[14, 6] = px[14, 9] = nose
    return im


def fruit(kind):
    im = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    px = im.load()
    if kind == 'apple':
        cols = ((255, 214, 204), (255, 96, 80), (226, 38, 44), (160, 16, 40))
        ol = (70, 8, 24)

        def inside(x, y):
            return (math.hypot(x - 5.9, (y - 9.2) / 1.08) < 4.9
                    or math.hypot(x - 10.1, (y - 9.2) / 1.08) < 4.9)
    else:
        cols = ((226, 206, 255), (168, 120, 250), (118, 62, 214), (72, 30, 150))
        ol = (36, 12, 80)

        def inside(x, y):
            return math.hypot((x - 8) / 5.6, (y - 9.3) / 5.9) < 1
    for y in range(T):
        for x in range(T):
            cx, cy = x + 0.5, y + 0.5
            if not inside(cx, cy):
                continue
            edge = not all(inside(cx + dx, cy + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
            g = math.hypot(cx - 5.5, cy - 7.0)
            if edge:
                c = ol
            elif g < 1.3:
                c = cols[0]
            elif g < 3.6:
                c = cols[1]
            elif g < 6.6:
                c = cols[2]
            else:
                c = cols[3]
            px[x, y] = c + (255,)
    stem, leaf, leaf2 = (120, 72, 30, 255), (96, 206, 60, 255), (40, 140, 48, 255)
    for x, y in ((8, 1), (8, 2), (7, 3), (7, 4)):
        px[x, y] = stem
    for x, y in ((9, 2), (10, 1), (11, 1), (10, 2), (11, 2), (12, 2)):
        px[x, y] = leaf
    for x, y in ((12, 1), (10, 3), (11, 3)):
        px[x, y] = leaf2
    if kind == 'plum':                   # seam of the plum
        for y in range(6, 13):
            px[9 if y < 10 else 8, y] = cols[3] + (255,)
    return im


def ground(i, tufts):
    im = Image.new('RGBA', (T, T), GROUND[i] + (255,))
    px = im.load()
    rnd = random.Random(7 + i + 10 * tufts)
    li = tuple(min(255, c + 16) for c in GROUND[i]) + (255,)
    dk = tuple(max(0, c - 12) for c in GROUND[i]) + (255,)
    for _ in range(5):                   # faint speckles
        px[rnd.randrange(T), rnd.randrange(T)] = dk
    for _ in range(tufts):               # small grass tufts
        x, y = rnd.randrange(2, T - 3), rnd.randrange(4, T - 2)
        px[x, y] = px[x, y - 1] = px[x + 2, y] = px[x + 1, y - 2] = li
        px[x + 1, y] = dk
    return im


def puff(step):
    im = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    if step == 0:
        for x, y, r in ((5, 6, 3), (10, 5, 3), (8, 10, 4), (4, 11, 2), (12, 10, 2)):
            dr.ellipse((x - r, y - r, x + r, y + r), fill=(214, 236, 200, 255))
        for x, y, r in ((6, 6, 1), (9, 9, 2)):
            dr.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 255))
    else:
        for x, y in ((3, 4), (11, 3), (7, 8), (13, 11), (4, 12), (9, 13)):
            dr.rectangle((x, y, x + 1, y + 1), fill=(190, 220, 180, 255))
    return im


def build_sheet():
    tiles = [ground(0, 0), ground(1, 0), ground(0, 2), ground(1, 2),
             fruit('apple'), fruit('plum'), puff(0), puff(1)]
    tiles += rot4(head_tile('normal')) + rot4(head_tile('open'))
    tiles += rot4(head_tile('dead')) + rot4(tile(tail))
    h = body_tiles()
    b = tile(bulge)
    tiles += [h, h.rotate(-90), b, b.rotate(-90)] + rot4(tile(corner))
    sheet = Image.new('RGBA', (8 * T, 4 * T), (0, 0, 0, 0))
    for i, t in enumerate(tiles):
        sheet.paste(t, (i % 8 * T, i // 8 * T))
    sheet.save(os.path.join(OUT, 'sclange_kacheln.png'), optimize=True)
    return tiles


def build_header(tiles):
    W, H = 240, 44
    im = Image.new('RGB', (W, H))
    px = im.load()
    for y in range(H):
        f = y / (H - 1)
        c = (int(14 + 8 * f), int(24 + 22 * f), int(58 + 14 * f))
        for x in range(W):
            px[x, y] = c
    dr = ImageDraw.Draw(im)
    dr.rectangle((0, H - 4, W, H - 4), fill=S_OL)
    dr.rectangle((0, H - 3, W, H - 3), fill=S_LI)
    dr.rectangle((0, H - 2, W, H - 2), fill=S_MI)
    dr.rectangle((0, H - 1, W, H - 1), fill=S_OL)
    # two inset boxes (score, best), kept clear of the round display corners
    for x0 in (24, 124):
        dr.rounded_rectangle((x0, 6, x0 + 91, 33), 5, fill=(6, 12, 30), outline=(52, 86, 130))
        dr.line((x0 + 5, 34, x0 + 87, 34), fill=(30, 52, 86))
    im.paste(tiles[4], (29, 12), tiles[4])
    # trophy
    gold, gold_d, gold_l = (250, 200, 40), (176, 120, 20), (255, 240, 150)
    tx, ty = 129, 12
    dr.rectangle((tx + 4, ty + 1, tx + 11, ty + 8), fill=gold)
    dr.rectangle((tx + 5, ty + 9, tx + 10, ty + 9), fill=gold)
    dr.rectangle((tx + 7, ty + 10, tx + 8, ty + 12), fill=gold_d)
    dr.rectangle((tx + 4, ty + 13, tx + 11, ty + 14), fill=gold)
    dr.rectangle((tx + 4, ty + 14, tx + 11, ty + 14), fill=gold_d)
    for sx in (tx + 1, tx + 12):         # handles
        dr.rectangle((sx, ty + 2, sx + 2, ty + 2), fill=gold_d)
        dr.rectangle((sx, ty + 6, sx + 2, ty + 6), fill=gold_d)
    dr.rectangle((tx + 1, ty + 2, tx + 1, ty + 6), fill=gold_d)
    dr.rectangle((tx + 14, ty + 2, tx + 14, ty + 6), fill=gold_d)
    dr.rectangle((tx + 5, ty + 2, tx + 6, ty + 6), fill=gold_l)
    dr.rectangle((tx + 10, ty + 1, tx + 11, ty + 8), fill=gold_d)
    im.save(os.path.join(OUT, 'sclange_kopf.png'), optimize=True)


def build_title():
    raw = Image.open(RAW).convert('RGB')
    w, h = raw.size
    ch = w * 7 // 6
    top = min(h - ch, 112)
    im = raw.crop((0, top, w, top + ch)).resize((240, 280), Image.LANCZOS)
    font = next(f for f in FONTS if os.path.exists(f))
    text = 'SCLANGE'
    size = 60
    while True:
        fnt = ImageFont.truetype(font, size)
        box = fnt.getbbox(text)
        if box[2] - box[0] <= 206:
            break
        size -= 1
    tw, th = box[2] - box[0], box[3] - box[1]
    x, y = (240 - tw) // 2 - box[0], 34 - box[1]
    mask = Image.new('L', (240, 280), 0)
    ImageDraw.Draw(mask).text((x, y), text, font=fnt, fill=255)
    hard = mask.point(lambda v: 255 if v > 110 else 0)
    outline = hard.filter(ImageFilter.MaxFilter(7))
    shadow = Image.new('L', (240, 280), 0)
    shadow.paste(outline, (2, 4))
    im.paste((2, 6, 20), (0, 0), shadow)
    im.paste((10, 56, 30), (0, 0), outline)
    grad = Image.new('RGB', (240, 280))
    gp = grad.load()
    y0 = 34
    for yy in range(280):
        f = min(1.0, max(0.0, (yy - y0) / max(1, th)))
        c = (int(250 - 150 * f), int(250 - 30 * f), int(120 - 70 * f))
        for xx in range(240):
            gp[xx, yy] = c
    im.paste(grad, (0, 0), hard)
    # glossy top edge of the letters
    edge = Image.new('L', (240, 280), 0)
    edge.paste(hard, (0, 1))
    hi = Image.composite(Image.new('L', (240, 280), 0), hard, edge)
    im.paste((255, 255, 220), (0, 0), hi)
    im = im.quantize(64, method=Image.MEDIANCUT, dither=Image.NONE)
    im.save(os.path.join(OUT, 'sclange_titel.png'), optimize=True)


if __name__ == '__main__':
    build_header(build_sheet())
    build_title()
    for n in ('sclange_titel.png', 'sclange_kacheln.png', 'sclange_kopf.png'):
        print(n, os.path.getsize(os.path.join(OUT, n)), 'bytes')
