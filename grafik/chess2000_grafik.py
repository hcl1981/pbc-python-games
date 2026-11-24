#!/usr/bin/env python3
"""Builds the graphics for the chess game (PicoBoy Color Plus, MicroPython).

    python3 chess2000_grafik.py [NAME]     writes ../chess2000_figuren.png and
                                        ../chess2000_titel0.png .. ../chess2000_titel3.png

NAME is the text set as the logo on the title picture (default: CHESS 2000); it is
scaled to fit the width, e.g.  python3 chess2000_grafik.py 'PICO CHESS'.

chess2000_figuren.png  224 x 98, transparent background:
                    y  0..27   white pawn, knight, bishop, rook, queen, king (28 px cells)
                    y 28..55   the same in black
                    y 56..83   eight board squares: light, dark  x  plain, last move,
                               selected, king in check
                    y 84..97   the twelve pieces small (12 x 14) for the captured lists

The display has round corners (radius 42 px): the board is 224 px wide so that its
corner squares stay visible, and the logo keeps clear of the upper corners.
chess2000_titel0..3.png  the title, 240 x 280 in four strips of 70 lines, from
                    a scene drawn here (or roh/chess2000_brett.jpg, if present) plus the logo

The pieces are made here from the outlines of the chess symbols of the free font
DejaVu Sans: filled, given a dark rim, shaded and scaled down.
"""
import os, sys, random, math
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..')
NAME = sys.argv[1] if len(sys.argv) > 1 else 'CHESS 2000'
SANS = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
SERIF = '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf'

Q = 8                                   # the pieces are drawn Q times enlarged
C = 28                                  # size of a board square

# fill light, fill dark, rim, inner lines
WHITE = ((255, 250, 232), (214, 190, 150), (58, 36, 22), (96, 66, 44))
BLACK = ((104, 100, 118), (38, 36, 48), (10, 8, 14), (176, 170, 190))
LIGHT, DARK = (232, 204, 160), (168, 116, 74)


# ---------------------------------------------------------------- pieces

def glyph(i):
    """Symbol i (0 pawn .. 5 king) as a mask on a C*Q field, standing on a common base line."""
    ch = '♟♞♝♜♛♚'[i]
    f = ImageFont.truetype(SANS, 27 * Q)
    m = Image.new('L', (C * Q * 2, C * Q * 2), 0)
    ImageDraw.Draw(m).text((C * Q // 2, C * Q // 4), ch, font=f, fill=255)
    box = m.getbbox()
    m = m.crop(box)
    out = Image.new('L', (C * Q, C * Q), 0)
    out.paste(m, ((C * Q - m.width) // 2, C * Q - 2 * Q - Q // 2 - m.height))
    return out.point(lambda v: 255 if v > 127 else 0)


def filled(m):
    """The mask with all enclosed holes closed."""
    big = Image.new('L', (m.width + 2, m.height + 2), 0)
    big.paste(m, (1, 1))
    ImageDraw.floodfill(big, (0, 0), 128)
    return big.crop((1, 1, m.width + 1, m.height + 1)).point(lambda v: 0 if v == 128 else 255)


def grow(m, r):
    return m.filter(ImageFilter.MaxFilter(2 * r + 1))


def shrink(m, r):
    return m.filter(ImageFilter.MinFilter(2 * r + 1))


def piece(i, col, size=C, rim=None):
    """Piece i in the colours col, size x size (RGBA)."""
    q = Q
    g = glyph(i)
    sil = filled(g)
    rim = rim or q                                   # rim of about one final pixel
    outer = grow(sil, rim)
    lines = ImageChops.subtract(sil, g)              # the cut-outs of the symbol become inner lines
    lines = grow(lines, 1)
    n = C * q
    im = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    # body with a soft light from the upper left
    shade = Image.new('L', (n, n), 0)
    sp = shade.load()
    box = sil.getbbox()
    for y in range(n):
        for x in range(n):
            tx = (x - box[0]) / max(1, box[2] - box[0])
            ty = (y - box[1]) / max(1, box[3] - box[1])
            sp[x, y] = int(255 * min(1, max(0, 0.72 * tx + 0.42 * ty - 0.12)))
    body = Image.composite(Image.new('RGB', (n, n), col[1]), Image.new('RGB', (n, n), col[0]), shade)
    # dark edge on the lower right inside the body, bright one on the upper left
    lo = ImageChops.subtract(sil, ImageChops.offset(sil, -q, -q))
    hi = ImageChops.subtract(sil, ImageChops.offset(sil, q, q))
    body.paste(tuple(v * 7 // 10 for v in col[1]), (0, 0), lo.point(lambda v: v * 150 // 255))
    body.paste(tuple(min(255, v + 40) for v in col[0]), (0, 0), hi.point(lambda v: v * 170 // 255))
    im.paste(col[2], (0, 0), outer)
    im.paste(body, (0, 0), sil)
    im.paste(col[3], (0, 0), lines)
    im = im.resize((size, size), Image.LANCZOS)
    a = im.getchannel('A').point(lambda v: 255 if v >= 110 else 0)
    im.putalpha(a)
    return im


def small(i, col):
    """Small piece for the captured lists, 12 x 14."""
    im = piece(i, col, 15, Q * 3 // 2)
    box = im.getbbox()
    x = max(0, min(3, (box[0] + box[2]) // 2 - 6))   # the middle 12 columns of the figure
    return im.crop((x, 1, x + 12, 15))


# ---------------------------------------------------------------- board squares

def square(base, tint=None, check=False):
    """Wooden board square with a faint grain; tint = (colour, strength)."""
    rnd = random.Random(sum(base) + (7 if tint else 0))
    im = Image.new('RGB', (C, C), base)
    p = im.load()
    ph = [rnd.uniform(0, 6.3) for _ in range(3)]
    for y in range(C):
        for x in range(C):
            g = math.sin(y * 0.9 + math.sin(x * 0.21 + ph[0]) * 1.6 + ph[1]) * 5 + math.sin(y * 2.3 + x * 0.07 + ph[2]) * 3
            c = [v + g * (1.0, 0.9, 0.7)[k] for k, v in enumerate(base)]
            if tint:
                t = tint[1]
                c = [c[k] * (1 - t) + tint[0][k] * t for k in range(3)]
            if check:
                r = math.hypot(x - 13.5, y - 13.5) / 20
                t = max(0.0, 1 - r * r) * 0.9
                c = [c[k] * (1 - t) + (236, 40, 30)[k] * t for k in range(3)]
            p[x, y] = tuple(int(min(255, max(0, v))) for v in c)
    d = ImageDraw.Draw(im)
    edge = tuple(v * 9 // 10 for v in p[0, 0])
    d.line((0, C - 1, C - 1, C - 1), fill=edge)                  # hairline joint
    d.line((C - 1, 0, C - 1, C - 1), fill=edge)
    return im


def sheet():
    im = Image.new('RGBA', (224, 98), (0, 0, 0, 0))
    for row, col in enumerate((WHITE, BLACK)):
        for i in range(6):
            im.alpha_composite(piece(i, col), (i * C, row * C))
            im.alpha_composite(small(i, col), ((row * 6 + i) * 12, 84))
    for k, base in enumerate((LIGHT, DARK)):
        x = k * 4 * C
        im.paste(square(base), (x, 2 * C))
        im.paste(square(base, ((250, 226, 60), 0.42)), (x + C, 2 * C))
        im.paste(square(base, ((70, 200, 120), 0.55)), (x + 2 * C, 2 * C))
        im.paste(square(base, check=True), (x + 3 * C, 2 * C))
    # palette picture, index 0 = transparent
    a = im.getchannel('A')
    pal = im.convert('RGB').quantize(200, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    idx = pal.point(lambda v: v + 1)
    idx.putpalette([255, 0, 255] + pal.getpalette()[:200 * 3])
    idx.paste(0, (0, 0), a.point(lambda v: 0 if v else 255))
    idx.save(os.path.join(OUT, 'chess2000_figuren.png'), transparency=0, optimize=True)
    return im



# ---------------------------------------------------------------- title

def backdrop():
    """Title picture without the logo: roh/chess2000_brett.jpg, or a scene drawn here."""
    p = os.path.join(HERE, 'roh', 'chess2000_brett.jpg')
    if os.path.exists(p):
        src = Image.open(p).convert('RGB')
        w, h = src.size                            # 896 x 1200 -> 6:7
        ch = w * 7 // 6
        top = (h - ch) * TITLE_CROP // 100
        return src.crop((0, top, w, top + ch)).resize((240, 280), Image.LANCZOS)
    S = 3
    W, H = 240 * S, 280 * S
    im = Image.new('RGB', (W, H))
    px = im.load()
    hz = 150 * S                                   # horizon of the board
    for y in range(H):
        for x in range(W):
            if y < hz:                             # dark room with a warm glow behind the pieces
                g = math.exp(-(((x - W / 2) / (150 * S)) ** 2 + ((y - hz) / (110 * S)) ** 2))
                px[x, y] = (int(14 + 96 * g), int(10 + 46 * g), int(22 + 14 * g))
            else:                                  # board in perspective
                d = (y - hz) / (H - hz)
                z = 1 / (0.16 + d * 0.84)
                u = (x - W / 2) / W * z * 5.2
                v = z * 3.1
                k = (math.floor(u) + math.floor(v)) & 1
                c = LIGHT if k else DARK
                f = 0.25 + 0.75 * d ** 0.6
                px[x, y] = tuple(int(c[i] * f) for i in range(3))
    im = im.resize((240, 280), Image.LANCZOS).convert('RGBA')
    # a few large pieces with soft shadows
    for i, col, x, y, s in ((3, BLACK, 4, 62, 84), (2, WHITE, 176, 62, 84), (5, BLACK, 100, 44, 100),
                            (4, WHITE, 34, 64, 118), (0, WHITE, 150, 150, 66), (1, BLACK, -4, 142, 84)):
        p = piece(i, col, s, Q // 2)
        sh = Image.new('RGBA', (s, s), (0, 0, 0, 0))
        sh.paste((0, 0, 0, 120), (0, 0), p.getchannel('A'))
        sh = sh.resize((s, s // 4)).filter(ImageFilter.GaussianBlur(2))
        layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
        layer.paste(sh, (x + s // 8, y + s - s // 5))
        im.alpha_composite(layer)
        layer = Image.new('RGBA', im.size, (0, 0, 0, 0))
        layer.paste(p, (x, y))
        im.alpha_composite(layer)
    return im.convert('RGB')


TITLE_CROP = 50                                    # which part of the raw picture, 0 top .. 100 bottom


def title(name=NAME):
    im = backdrop()
    # logo: serif capitals as wide as the screen allows, gold with rim and shadow
    size = 60
    while True:
        f = ImageFont.truetype(SERIF, size)
        box = f.getbbox(name)
        if box[2] - box[0] <= 176 or size < 12:
            break
        size -= 1
    lw, lh = box[2] - box[0], box[3] - box[1]
    m = Image.new('L', (lw + 12, lh + 12), 0)
    ImageDraw.Draw(m).text((6 - box[0], 6 - box[1]), name, font=f, fill=255)
    m = m.point(lambda v: 255 if v > 110 else 0)
    lx, ly = (240 - lw) // 2 - 6, 30 - 6
    rim = grow(m, 2)
    im.paste((0, 0, 0), (lx + 2, ly + 3), grow(m, 3))
    im.paste((52, 22, 6), (lx, ly), rim)
    grad = Image.new('RGB', m.size)
    for y in range(m.height):
        t = max(0, min(1, (y - 6) / max(1, lh - 1)))
        c = (255, int(246 - 110 * t), int(170 - 140 * t))
        if abs(t - 0.5) < 0.06:
            c = (255, 255, 230)                    # shine across the middle
        ImageDraw.Draw(grad).line((0, y, m.width, y), fill=c)
    im.paste(grad, (lx, ly), m)
    d = ImageDraw.Draw(im)
    y = ly + lh + 16
    d.line((44, y, 195, y), fill=(255, 214, 110))
    d.line((44, y + 1, 195, y + 1), fill=(120, 70, 20))
    d.polygon((120, y - 3, 124, y, 120, y + 4, 116, y), fill=(255, 236, 170))
    px = im.load()
    for y in range(192, 280):                      # dark foot for the texts the game writes there
        t = min(1.0, (y - 192) / 10) * 0.72
        for x in range(240):
            px[x, y] = tuple(int(v * (1 - t) + (14, 9, 8)[k] * t) for k, v in enumerate(px[x, y]))
    im = im.quantize(128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    for i in range(4):                             # four strips: the game shows them one by one
        im.crop((0, i * 70, 240, i * 70 + 70)).save(os.path.join(OUT, 'chess2000_titel%d.png' % i), optimize=True)
    return im


if __name__ == '__main__':
    sheet()
    title()
    for n in sorted(os.listdir(OUT)):
        if n.startswith('chess2000_') and n.endswith('.png'):
            print(n, os.path.getsize(os.path.join(OUT, n)), 'bytes')
