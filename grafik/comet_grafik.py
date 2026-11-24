#!/usr/bin/env python3
"""Builds the graphics for Comet Combat (PicoBoy Color Plus, MicroPython).

    python3 comet_grafik.py [NAME]    writes ../comet_bg.png, ../comet_sprites.png,
                                        ../comet_titel0.png .. ../comet_titel3.png

NAME is the name set as the logo into the title picture, two lines if needed (default: COMET COMBAT). To
rename the game, run this script with the new name and change the constant NAME
in comet.py.

comet_bg.png        240 x 262, the star field behind the game: a faint nebula
                      and stars in three brightness steps
comet_sprites.png   96 x 16, transparent background: four frames of the probe
                      (20 x 16 each), then the ship symbol for the lives (9 x 10)
comet_titel0..3.png the title, 240 x 280 in four strips of 70 lines, from
                      roh/comet_titel_roh.jpg (or drawn here if that is missing)
                      plus the logo
"""
import os, sys, math, random
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..')
RAW = os.path.join(HERE, 'roh', 'comet_titel_roh.jpg')
NAME = sys.argv[1] if len(sys.argv) > 1 else 'COMET COMBAT'

FONTS = ('/usr/share/fonts/truetype/lato/Lato-Black.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
         '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf')


def noise(w, h, rnd, octaves=(4, 8, 16, 32), gain=0.55):
    """Soft cloud noise 0..255: random grids of rising detail, blended."""
    acc = None
    amp, total = 1.0, 0
    for n in octaves:
        g = Image.new('L', (n, max(2, n * h // w)))
        g.putdata([rnd.randrange(256) for _ in range(g.width * g.height)])
        g = g.resize((w, h), Image.BICUBIC)
        total += amp
        acc = g if acc is None else Image.blend(acc, g, amp / total)
        amp *= gain
    return ImageOps.autocontrast(acc)


def stars(im, rnd, n, margin=0):
    """Stars in three steps: many faint, some medium, a few bright with a small cross."""
    px = im.load()
    w, h = im.size
    for i in range(n):
        x, y = rnd.randrange(margin, w - margin), rnd.randrange(margin, h - margin)
        k = rnd.random()
        tint = rnd.choice(((1, 1, 1), (.8, .9, 1), (1, .9, .75), (.75, .85, 1)))
        if k < .62:
            v = rnd.randrange(60, 100)
        elif k < .92:
            v = rnd.randrange(120, 170)
        else:
            v = 235
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if 0 <= x + dx < w and 0 <= y + dy < h:
                    px[x + dx, y + dy] = tuple(int(90 * t) for t in tint)
        px[x, y] = tuple(int(v * t) for t in tint)


def background():
    rnd = random.Random(7)
    w, h = 240, 262
    a = noise(w, h, rnd)
    b = noise(w, h, rnd)
    im = Image.new('RGB', (w, h))
    px = im.load()
    pa, pb = a.load(), b.load()
    bayer = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)
    for y in range(h):
        for x in range(w):
            # two clouds, violet and teal, kept dark so that the game stays readable
            u = max(0, pa[x, y] - 118) / 137
            v = max(0, pb[x, y] - 128) / 127
            d = (bayer[(y & 3) * 4 + (x & 3)] - 7.5) / 16 * 0.16       # ordered dither
            u = max(0, min(5, int(u * 6 + d * 6 + .5))) / 6 if u > 0 else 0
            v = max(0, min(5, int(v * 6 + d * 6 + .5))) / 6 if v > 0 else 0
            px[x, y] = (int(5 + 58 * u + 4 * v), int(6 + 12 * u + 46 * v), int(20 + 62 * u + 56 * v))
    stars(im, rnd, 110)
    im = im.quantize(48, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    im.save(os.path.join(OUT, 'comet_bg.png'), optimize=True)
    return im


# ---------------------------------------------------------------- sprites

def probe(frame):
    """The probe: a faceted crystal body with four spikes and a pulsing core."""
    S = 8                                           # drawn large, then reduced
    im = Image.new('RGBA', (20 * S, 16 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda *pts: [(x * S, y * S) for x, y in pts]
    dark, mid, lite, rim = (86, 20, 120), (170, 40, 190), (255, 110, 230), (255, 200, 250)
    metal, metal_d = (150, 160, 190), (70, 78, 110)
    # spikes
    d.polygon(P((0, 8), (5, 6.6), (5, 9.4)), fill=metal)
    d.polygon(P((20, 8), (15, 6.6), (15, 9.4)), fill=metal_d)
    d.polygon(P((10, 0), (8.8, 4), (11.2, 4)), fill=metal)
    d.polygon(P((10, 16), (8.8, 12), (11.2, 12)), fill=metal_d)
    # body: a rhombus in four facets, light from the top left
    c = (10, 8)
    t, r, b, l = (10, 2.2), (16.6, 8), (10, 13.8), (3.4, 8)
    d.polygon(P(l, t, c), fill=lite)
    d.polygon(P(t, r, c), fill=mid)
    d.polygon(P(l, b, c), fill=mid)
    d.polygon(P(b, r, c), fill=dark)
    d.line(P(l, t, r, b, l), fill=rim, width=S // 2)
    # core
    core = ((120, 255, 140), (220, 255, 200), (120, 255, 140), (30, 150, 70))[frame]
    d.ellipse((7.6 * S, 5.6 * S, 12.4 * S, 10.4 * S), fill=(20, 40, 30))
    d.ellipse((8.3 * S, 6.3 * S, 11.7 * S, 9.7 * S), fill=core)
    im = im.resize((20, 16), Image.LANCZOS)
    # running lights on the spike tips
    px = im.load()
    tips = ((0, 8), (10, 0), (19, 8), (10, 15))
    px[tips[frame]] = (255, 240, 120, 255)
    px[tips[frame][0] - (frame == 2), tips[frame][1]] = (255, 240, 120, 255)
    return im


def life():
    im = Image.new('RGBA', (9, 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.polygon(((4, 0), (4, 6), (0, 9), (0, 8)), fill=(120, 245, 225))
    d.polygon(((4, 0), (8, 8), (8, 9), (4, 6)), fill=(24, 150, 190))
    im.putpixel((4, 4), (255, 140, 30, 255))
    return im


def sprites():
    sheet = Image.new('RGBA', (96, 16), (0, 0, 0, 0))
    for f in range(4):
        sheet.paste(probe(f), (f * 20, 0))
    sheet.paste(life(), (80, 0))
    # hard transparency, then a palette with index 0 = transparent
    a = sheet.getchannel('A').point(lambda v: 255 if v > 110 else 0)
    pal = sheet.convert('RGB').quantize(47, dither=Image.Dither.NONE)
    idx = Image.new('P', sheet.size, 0)
    p = pal.getpalette()[:47 * 3]
    idx.putpalette([255, 0, 255] + p)
    idx.paste(pal.point(lambda v: v + 1), (0, 0), a)
    idx.save(os.path.join(OUT, 'comet_sprites.png'), transparency=0, optimize=True)
    return sheet


# ---------------------------------------------------------------- title

def comet(im, cx, cy, r, rnd, cols, tail):
    """A comet: irregular lit body with craters and a glowing tail that points away
    in direction tail (degrees), drawn onto im."""
    acc = Image.new('L', im.size, 0)
    ta = math.radians(tail)
    dx, dy = math.cos(ta), math.sin(ta)
    for i in range(14):                             # the tail: stacked wedges that add up
        k = i / 13
        ln = r * (8 - 5.5 * k)
        wd = r * (1.0 - .7 * k)
        lay = Image.new('L', im.size, 0)
        ImageDraw.Draw(lay).polygon([(cx - dy * wd, cy + dx * wd), (cx + dy * wd, cy - dx * wd),
                                     (cx + dx * ln + dy * wd * .15, cy + dy * ln - dx * wd * .15)], fill=int(9 + 12 * k))
        acc = ImageChops.add(acc, lay)
    lay = Image.new('L', im.size, 0)
    ImageDraw.Draw(lay).ellipse((cx - r * 1.45, cy - r * 1.45, cx + r * 1.45, cy + r * 1.45), fill=60)
    acc = ImageChops.add(acc, lay).filter(ImageFilter.GaussianBlur(r / 8))
    im.paste(cols[1], (0, 0), acc)
    d = ImageDraw.Draw(im)
    n = 11
    rad = [r * rnd.uniform(.74, 1) for _ in range(n)]
    a0 = rnd.random() * 6.28
    pts = [(cx + math.sin(a0 + i * 6.283 / n) * rad[i], cy - math.cos(a0 + i * 6.283 / n) * rad[i]) for i in range(n)]
    d.polygon(pts, fill=cols[0])
    d.polygon([(cx + (x - cx) * .66 - r * .18, cy + (y - cy) * .66 - r * .18) for x, y in pts], fill=cols[1])
    d.polygon([(cx + (x - cx) * .3 - r * .36, cy + (y - cy) * .3 - r * .36) for x, y in pts], fill=cols[2])
    d.line(pts + pts[:1], fill=cols[2], width=max(1, int(r / 12)))
    for _ in range(3):
        a, q = rnd.random() * 6.28, rnd.uniform(.25, .6) * r
        s = r * rnd.uniform(.09, .16)
        x, y = cx + math.sin(a) * q + r * .15, cy + math.cos(a) * q + r * .15
        d.ellipse((x - s, y - s * .8, x + s, y + s * .8), fill=cols[3])


def drawn_title():
    """Title picture without a raw image: nebula, comets with tails and the ship."""
    rnd = random.Random(21)
    S = 3
    w, h = 240 * S, 280 * S
    a = noise(w, h, rnd, (3, 6, 12, 24, 48)).load()
    b = noise(w, h, rnd, (3, 6, 12, 24, 48)).load()
    im = Image.new('RGB', (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            u = max(0, a[x, y] - 105) / 150
            v = max(0, b[x, y] - 115) / 140
            px[x, y] = (int(5 + 96 * u + 8 * v), int(7 + 22 * u + 76 * v), int(24 + 112 * u + 96 * v))
    stars(im, rnd, 520)
    cols = (((64, 104, 150), (132, 190, 228), (214, 244, 255), (36, 62, 100)),
            ((52, 110, 108), (112, 180, 164), (196, 246, 226), (26, 66, 68)),
            ((98, 82, 140), (160, 144, 204), (228, 216, 255), (58, 46, 90)))
    for cx, cy, r, c in ((200, 118, 8, 1), (26, 124, 7, 2), (178, 168, 19, 2), (50, 146, 26, 0)):
        comet(im, cx * S, cy * S, r * S, rnd, cols[c], -152)
    d = ImageDraw.Draw(im)
    # the ship, flying up to the right, with its flame and two shots
    ang = math.radians(-50)
    X, Y = 128, 150
    rot = lambda x, y: ((X + x * math.cos(ang) - y * math.sin(ang)) * S, (Y + x * math.sin(ang) + y * math.cos(ang)) * S)
    dot = lambda p, q, c: d.ellipse((p[0] - q, p[1] - q, p[0] + q, p[1] + q), fill=c)
    d.polygon([rot(-6, 11), rot(0, 30), rot(6, 11)], fill=(255, 140, 30))
    d.polygon([rot(-3.5, 11), rot(0, 22), rot(3.5, 11)], fill=(255, 240, 120))
    d.polygon([rot(0, -19), rot(0, 9), rot(-13, 15)], fill=(120, 245, 225))
    d.polygon([rot(0, -19), rot(13, 15), rot(0, 9)], fill=(24, 150, 190))
    d.line([rot(0, -19), rot(-13, 15), rot(0, 9), rot(13, 15), rot(0, -19)], fill=(220, 255, 250), width=2)
    dot(rot(0, -1), 6, (255, 140, 30))
    dot(rot(-.6, -1.6), 3, (255, 240, 120))
    for k in (30, 50):
        d.line([rot(0, -k), rot(0, -k - 9)], fill=(90, 235, 255), width=2 * S)
        dot(rot(0, -k - 9), 4, (255, 255, 255))
    return im.resize((240, 280), Image.LANCZOS)


def logo(im, name):
    """Sets the name into the upper third: bold letters with a gradient, rim and shadow.
    A name of several words goes onto two lines if one line would get too small."""
    font = None
    for f in FONTS:
        if os.path.exists(f):
            font = f
            break
    S = 4
    probe_d = ImageDraw.Draw(Image.new('L', (1, 1)))

    def fit(text, top):
        size = top
        while True:                                 # the largest size that fits the width
            ft = ImageFont.truetype(font, size * S) if font else ImageFont.load_default()
            box = probe_d.textbbox((0, 0), text, font=ft)
            if box[2] - box[0] <= 204 * S or not font:
                return ft, box, size
            size -= 1

    lines = [name]
    if ' ' in name and fit(name, 44)[2] < 34:
        words = name.split(' ')
        k = min(range(1, len(words)), key=lambda i: abs(len(' '.join(words[:i])) - len(' '.join(words[i:]))))
        lines = [' '.join(words[:k]), ' '.join(words[k:])]
    top = min(fit(t, 46 if len(lines) == 1 else 40)[2] for t in lines)
    y = 16 if len(lines) > 1 else 28
    for text in lines:
        ft, box, _ = fit(text, top)
        lw, lh = box[2] - box[0], box[3] - box[1]
        m = Image.new('L', (lw + 16 * S, lh + 16 * S), 0)
        ImageDraw.Draw(m).text((8 * S - box[0], 8 * S - box[1]), text, font=ft, fill=255)
        rim = m.filter(ImageFilter.MaxFilter(4 * S + 1))        # 2 px rim
        big = Image.new('RGBA', m.size, (0, 0, 0, 0))
        grad = Image.new('RGBA', m.size)
        gd = ImageDraw.Draw(grad)
        for gy in range(m.height):
            t = min(1, max(0, (gy - 8 * S) / lh))
            c = (int(235 - 150 * t), 255, 255) if t < .5 else (int(60 - 30 * t), int(190 - 80 * t), int(255 - 20 * t))
            gd.line((0, gy, m.width, gy), fill=c + (255,))
        big.paste((14, 20, 70, 255), (0, 0), rim)
        big.paste(grad, (0, 0), m)
        small = big.resize((m.width // S, m.height // S), Image.LANCZOS)
        x = (240 - small.width) // 2
        sh = Image.new('RGBA', small.size, (0, 0, 0, 0))
        sh.paste((0, 0, 0, 170), (0, 0), small.getchannel('A'))
        im.paste(sh, (x + 2, y - 8 + 3), sh)
        im.paste(small, (x, y - 8), small)
        y += lh // S + 8
    d = ImageDraw.Draw(im)                          # a line with end points below the name
    d.line((30, y + 1, 209, y + 1), fill=(255, 206, 80))
    for ex in (30, 209):
        d.rectangle((ex - 1, y, ex + 1, y + 2), fill=(255, 244, 200))


def title(name=NAME):
    if os.path.exists(RAW):
        src = Image.open(RAW).convert('RGB')
        w, h = src.size
        ch = min(h, w * 7 // 6)
        cw = ch * 6 // 7
        im = src.crop(((w - cw) // 2, (h - ch) // 2, (w - cw) // 2 + cw, (h - ch) // 2 + ch)).resize((240, 280), Image.LANCZOS)
    else:
        im = drawn_title()
    # darken the band at the bottom, where the game writes "Press B" and the high score
    px = im.load()
    for y in range(180, 280):
        k = 1 - .6 * min(1, (y - 180) / 16)
        for x in range(240):
            r, g, b = px[x, y]
            px[x, y] = (int(r * k), int(g * k), int(b * k))
    logo(im, name)
    # 112 colours picked from the picture, dithered; the accents (ship, flame, shots) are
    # too small in area for the median cut to keep, so they are set afterwards
    acc = ((255, 140, 30), (255, 240, 120), (120, 245, 225), (24, 150, 190), (90, 235, 255), (255, 255, 255),
           (255, 206, 80), (220, 255, 250))
    q = im.quantize(112, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
    pal = q.getpalette()[:112 * 3]
    qp, px = q.load(), im.load()
    for i, c in enumerate(acc):
        pal += c
        for y in range(280):
            for x in range(240):
                p = px[x, y]
                if abs(p[0] - c[0]) + abs(p[1] - c[1]) + abs(p[2] - c[2]) < 36:
                    qp[x, y] = 112 + i
    q.putpalette(pal)
    im = q
    # Four strips of 70 lines: the game loads and shows them one after the other, so it never
    # needs one free block of 134 KB next to its two field canvases.
    for i in range(4):
        im.crop((0, i * 70, 240, i * 70 + 70)).save(os.path.join(OUT, 'comet_titel%d.png' % i), optimize=True)
    return im


if __name__ == '__main__':
    background(); sprites(); title()
    names = ['comet_bg.png', 'comet_sprites.png'] + ['comet_titel%d.png' % i for i in range(4)]
    for n in names:
        print(n, os.path.getsize(os.path.join(OUT, n)), 'Bytes')
    print('total', sum(os.path.getsize(os.path.join(OUT, n)) for n in names), 'Bytes')
