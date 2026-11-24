#!/usr/bin/env python3
"""Builds the graphics for W'n'R (PBC+ MicroPython memory game).

    python3 wnr_grafik.py [--name NAME] [--sub TEXT] [output directory]

Writes
  wnr_titel0..3.png   title picture 240x280 in four strips of 70 rows,
                       with the logo NAME (default "W'n'R") and the
                       small line TEXT below it (default "Watch 'n' Repeat")
  wnr_feld0..3.png    playing field 240x280 (all keys off), four strips
  wnr_tasten0..1.png   sprite sheets 172x168 with the keys as 86x84 patches
                       (key with its surroundings; left: off, right: lit);
                       sheet 0 = up, down, sheet 1 = left, right
  wnr_mitte.png        the centre display with its surroundings (68x84)

Everything is drawn here with Pillow and numpy, there is no raw picture.
Field and sheet are reduced to the display's colours with an ordered dither
that depends on the screen position, so a patch fits into the field without
a visible seam. The logo uses the first font found in FONTS.
"""
import argparse
import math
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = [os.path.expanduser('~/.local/share/fonts/Microgramma D Extended Bold.otf'),
         '/usr/share/fonts/truetype/lato/Lato-Black.ttf',
         '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']
SS = 4                                   # supersampling factor
W, H = 240, 280

# Keys: up, down, left, right (the order the game uses)
COL = ((40, 222, 255), (255, 212, 40), (64, 232, 96), (255, 72, 222))

# Layout of the playing field (must match wnr.py)
CX, CY = 120, 142
BW, BH = 70, 68                          # key size
KEYS = ((120, 64), (120, 220), (43, 142), (197, 142))   # key centres
PW, PH = 86, 84                          # patch size (key + 8 px for the glow)
CW = 68                                  # width of the centre patch
HUD_H = 22                               # status line at the top
FOOT_Y = 263                             # progress chain below this line


# ---- small paint box on float arrays (h, w, 3), values 0..1 -------------

def arr(c):
    return np.array(c, dtype=np.float32) / 255.0


def mask_of(size, draw):
    """Supersampled mask 0..1; draw(d, s) paints with fill=255 at scale s."""
    m = Image.new('L', (size[0] * SS, size[1] * SS), 0)
    draw(ImageDraw.Draw(m), SS)
    return m


def blur(m, r):
    return m.filter(ImageFilter.GaussianBlur(r * SS))


def fl(m):
    return np.asarray(m, dtype=np.float32)[..., None] / 255.0


def paint(img, m, col, a=1.0):
    """Cover img with colour col (triple or array) where mask m is set."""
    k = (fl(m) if isinstance(m, Image.Image) else m) * a
    img *= 1.0 - k
    img += k * (arr(col) if isinstance(col, tuple) else col)


def glow(img, m, col, a=1.0):
    """Add light (screen blend)."""
    k = (fl(m) if isinstance(m, Image.Image) else m) * a
    img[:] = 1.0 - (1.0 - img) * (1.0 - k * arr(col))


def rrect(box, r):
    return lambda d, s: d.rounded_rectangle([v * s for v in box], r * s, fill=255)


def shift(m, dx, dy):
    out = Image.new('L', m.size, 0)
    out.paste(m, (int(dx * SS), int(dy * SS)))
    return out


def minus(a, b):
    return Image.fromarray(np.clip(np.asarray(a).astype(np.int16) - np.asarray(b), 0, 255)
                           .astype(np.uint8))


def grid(size):
    """Pixel coordinates (in 1x units) of the supersampled picture."""
    y, x = np.mgrid[0:size[1] * SS, 0:size[0] * SS].astype(np.float32)
    return (x + 0.5) / SS, (y + 0.5) / SS


def finish(img):
    im = Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGB')
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


# ---- one key ------------------------------------------------------------

def key(img, size, cx, cy, w, h, d, on, halo=0.0, window=None):
    """Paint a key with centre (cx, cy) into img. d = 0..3 picks colour and arrow.
    halo: radius of the light around a lit key; window: mask that limits the light."""
    col = COL[d]
    c = arr(col)
    r = min(w, h) * 0.24
    depth = max(2.0, h * 0.07)           # visible side of the key cap
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    body = mask_of(size, rrect((x0, y0, x1, y1), r))
    face = mask_of(size, rrect((x0, y0, x1, y1 - depth), r))
    X, Y = grid(size)

    # socket: light lower rim, then the dark well
    paint(img, mask_of(size, rrect((x0 - 3, y0 - 2, x1 + 3, y1 + 4), r + 3)), (44, 50, 84), 0.9)
    paint(img, mask_of(size, rrect((x0 - 3, y0 - 3, x1 + 3, y1 + 3), r + 3)), (3, 4, 10))

    if on and halo:
        for rad, a in ((halo, 0.85), (halo * 0.45, 0.6), (halo * 0.18, 0.5)):
            g = fl(blur(body, rad))
            if window is not None:
                g = g * window
            glow(img, g, col, a)

    # side of the cap
    paint(img, body, tuple(int(v * (0.62 if on else 0.16)) for v in col))

    # top face
    ty = np.clip((Y - y0) / (y1 - depth - y0), 0, 1)[..., None]
    if on:
        dist = np.sqrt(((X - cx) / (w * 0.62)) ** 2 + ((Y - (cy - depth)) / (h * 0.62)) ** 2)
        t = np.clip(dist, 0, 1)[..., None] ** 1.5
        fc = (1 - t) * (0.72 * 1.0 + 0.28 * c) + t * c
        fc = fc * (1.0 - 0.14 * ty)
    else:
        grey = float(c.mean())
        base = 0.78 * c + 0.22 * grey
        fc = base * (0.46 - 0.19 * ty)
    paint(img, face, fc)

    # bevel: light upper edge, dark lower edge
    paint(img, minus(face, shift(face, 0, 1.6)), (255, 255, 255), 0.75 if on else 0.30)
    paint(img, minus(face, shift(face, 0, -1.6)), (0, 0, 0), 0.30)

    # gloss on the upper half
    gl = fl(mask_of(size, rrect((x0 + w * 0.07, y0 + h * 0.06, x1 - w * 0.07, y0 + h * 0.46), r * 0.72)))
    ga = np.clip(1.0 - (Y - y0) / (h * 0.46), 0, 1)[..., None] ** 1.3
    paint(img, gl * ga, (255, 255, 255), 0.42 if on else 0.20)
    spot = mask_of(size, lambda dd, s: dd.ellipse([(x0 + w * 0.14) * s, (y0 + h * 0.10) * s,
                                                   (x0 + w * 0.34) * s, (y0 + h * 0.19) * s], fill=255))
    paint(img, blur(spot, 0.7), (255, 255, 255), 0.75 if on else 0.32)

    # arrow
    a = min(w, h) * 0.17
    my = cy - depth / 2 + 1
    pts = {0: ((0, -a), (-a, a * 0.72), (a, a * 0.72)),
           1: ((0, a), (-a, -a * 0.72), (a, -a * 0.72)),
           2: ((-a, 0), (a * 0.72, -a), (a * 0.72, a)),
           3: ((a, 0), (-a * 0.72, -a), (-a * 0.72, a))}[d]

    def tri(off):
        return mask_of(size, lambda dd, s: dd.polygon([((cx + px) * s, (my + py + off) * s)
                                                       for px, py in pts], fill=255))
    if on:
        paint(img, tri(1.2), tuple(int(v * 0.55) for v in col), 0.55)
        paint(img, tri(0), (255, 255, 255))
    else:
        paint(img, tri(1.0), (0, 0, 0), 0.55)
        paint(img, tri(0), tuple(int(v * 0.62) for v in col))


# ---- playing field ------------------------------------------------------

def field_background():
    """Dark board with a dot grid and faint rings around the centre."""
    X, Y = np.mgrid[0:H, 0:W].astype(np.float32)[::-1]
    r = np.sqrt((X - CX + 0.5) ** 2 + (Y - CY + 0.5) ** 2)
    v = np.clip(1.0 - r / 210.0, 0, 1)[..., None]
    img = arr((5, 6, 15)) * (1 - v) + arr((17, 21, 46)) * v
    for rad in (56, 96, 136, 176):                      # echo rings
        ring = np.clip(1.0 - np.abs(r - rad) / 1.2, 0, 1)[..., None]
        img += ring * arr((10, 13, 26))
    dots = ((X.astype(int) % 10 == 5) & (Y.astype(int) % 10 == 2))[..., None]
    img += dots * arr((16, 20, 36))
    img[:HUD_H - 1] = arr((16, 16, 40))                 # status line
    img[HUD_H - 1] = arr((46, 54, 98))
    img[FOOT_Y:] = arr((8, 8, 16))                      # strip for the chain
    img[FOOT_Y] = arr((30, 35, 66))
    big = np.repeat(np.repeat(img, SS, axis=0), SS, axis=1)
    return np.ascontiguousarray(big, dtype=np.float32)


def centre_display(img):
    """Small display between the keys."""
    s = 28
    inset(img, (CX - s, CY - s, CX + s, CY + s))


def inset(img, box):
    """Flat dark display with a frame; the game writes into it."""
    size = (W, H)
    paint(img, mask_of(size, rrect((box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 4), 11)), (44, 50, 84), 0.9)
    paint(img, mask_of(size, rrect((box[0] - 3, box[1] - 3, box[2] + 3, box[3] + 3), 11)), (30, 35, 62))
    paint(img, mask_of(size, rrect((box[0] - 1.5, box[1] - 1.5, box[2] + 1.5, box[3] + 1.5), 9.5)), (70, 82, 140))
    paint(img, mask_of(size, rrect(box, 8)), (8, 8, 24))


def field(lit=-1):
    img = field_background()
    centre_display(img)
    inset(img, (12, 32, 66, 72))          # score, top left
    inset(img, (174, 32, 228, 72))        # best, top right
    win = None
    if lit >= 0:                          # the light must end inside the patch
        kx, ky = KEYS[lit]
        px, py = patch_pos(lit)
        m = mask_of((W, H), rrect((px + 5, py + 5, px + PW - 5, py + PH - 5), 6))
        win = fl(blur(m, 1.6)) ** 1.5
        edge = fl(mask_of((W, H), rrect((px + 4, py + 4, px + PW - 4, py + PH - 4), 0)))
        win = win * (edge > 0.999)
    for d, (kx, ky) in enumerate(KEYS):
        key(img, (W, H), kx, ky, BW, BH, d, d == lit, 4.5, win)
    return finish(img)


def patch_pos(d):
    kx, ky = KEYS[d]
    return kx - PW // 2, ky - PH // 2


# ---- title --------------------------------------------------------------

def font(px):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, px)
    return ImageFont.load_default()


def logo_mask(name, max_w, max_h):
    """Supersampled mask of the name, as large as fits into max_w x max_h."""
    px = 80 * SS
    while True:
        f = font(px)
        sp = px * 0.06                    # extra letter spacing
        ws = [f.getlength(ch) for ch in name]
        tw = sum(ws) + sp * (len(name) - 1)
        box = f.getbbox(name)
        th = box[3] - box[1]
        if (tw <= max_w * SS and th <= max_h * SS) or px < 8 * SS:
            break
        px -= SS
    m = Image.new('L', (W * SS, 70 * SS), 0)
    d = ImageDraw.Draw(m)
    x = (W * SS - tw) / 2
    y = (70 * SS - th) / 2 - box[1]
    for ch, cw in zip(name, ws):
        d.text((x, y), ch, font=f, fill=255)
        x += cw + sp
    return m, th / SS


def title(name, sub):
    size = (W, H)
    X, Y = grid(size)
    tcx, tcy, pitch = 120, 131, 40
    kw, kh = 38, 36
    keys = ((tcx, tcy - pitch), (tcx, tcy + pitch), (tcx - pitch, tcy), (tcx + pitch, tcy))
    lit = 3
    lx, ly = keys[lit]

    # background: deep blue, lighter behind the cross, coloured haze from the lit key
    r = np.sqrt((X - tcx) ** 2 + (Y - tcy) ** 2)
    v = np.clip(1.0 - r / 190.0, 0, 1)[..., None] ** 1.4
    img = (arr((4, 4, 12)) * (1 - v) + arr((24, 22, 66)) * v).astype(np.float32)
    rl = np.sqrt((X - lx) ** 2 + (Y - ly) ** 2)
    glow(img, np.clip(1.0 - rl / 150.0, 0, 1)[..., None] ** 2.2, COL[lit], 0.45)
    glow(img, np.clip(1.0 - np.sqrt((X - 30) ** 2 + (Y - 30) ** 2) / 150.0, 0, 1)[..., None] ** 2,
         COL[0], 0.20)

    # stars
    rng = np.random.default_rng(7)
    stars = Image.new('L', (W * SS, H * SS), 0)
    sd = ImageDraw.Draw(stars)
    for _ in range(70):
        sx, sy = rng.uniform(4, W - 4), rng.uniform(4, 200)
        rad = rng.choice((0.5, 0.5, 0.8, 1.1))
        sd.ellipse([(sx - rad) * SS, (sy - rad) * SS, (sx + rad) * SS, (sy + rad) * SS],
                   fill=int(rng.uniform(70, 200)))
    glow(img, stars, (150, 170, 255), 0.7)

    # echo: rings of light running away from the lit key
    for i, rad in enumerate((40, 58, 78, 100, 124, 150)):
        a = 0.62 * (0.74 ** i)
        ring = np.clip(1.0 - np.abs(rl - rad) / (1.1 + i * 0.25), 0, 1)[..., None]
        soft = np.clip(1.0 - np.abs(rl - rad) / (5.0 + i), 0, 1)[..., None] ** 2
        glow(img, ring, (255, 150, 240), a)
        glow(img, soft, COL[lit], a * 0.55)

    # the cross of keys; a base plate holds them together
    plate = mask_of(size, lambda d, s: (
        d.rounded_rectangle([(tcx - kw / 2 - 5) * s, (tcy - pitch - kh / 2 - 5) * s,
                             (tcx + kw / 2 + 5) * s, (tcy + pitch + kh / 2 + 5) * s], 15 * s, fill=255),
        d.rounded_rectangle([(tcx - pitch - kw / 2 - 5) * s, (tcy - kh / 2 - 5) * s,
                             (tcx + pitch + kw / 2 + 5) * s, (tcy + kh / 2 + 5) * s], 15 * s, fill=255)))
    paint(img, blur(shift(plate, 0, 5), 5), (0, 0, 0), 0.6)            # shadow
    paint(img, shift(plate, 0, 1.5), (58, 62, 112))
    ty = np.clip((Y - (tcy - 80)) / 160.0, 0, 1)[..., None]
    paint(img, plate, arr((30, 32, 64)) * (1 - ty) + arr((13, 14, 32)) * ty)
    paint(img, minus(plate, shift(plate, 0, 1.2)), (120, 130, 210), 0.5)
    # light of the lit key on the plate
    glow(img, fl(plate) * np.clip(1.0 - rl / 60.0, 0, 1)[..., None] ** 1.5, COL[lit], 0.55)

    for d, (kx, ky) in enumerate(keys):
        if d != lit:
            key(img, size, kx, ky, kw, kh, d, False)
    # wide light around the lit key, then the key itself
    kb = mask_of(size, rrect((lx - kw / 2, ly - kh / 2, lx + kw / 2, ly + kh / 2), 10))
    glow(img, blur(kb, 26), COL[lit], 0.75)
    glow(img, blur(kb, 12), COL[lit], 0.7)
    key(img, size, lx, ly, kw, kh, lit, True, 5.0)
    # reflections of the light on the neighbours' edges
    for d in (0, 1):
        kx, ky = keys[d]
        edge = mask_of(size, rrect((kx + kw / 2 - 3, ky - kh / 2 + 5, kx + kw / 2 - 0.5, ky + kh / 2 - 8), 1.5))
        glow(img, blur(edge, 0.8), COL[lit], 0.55)
    # lens flare across the lit key
    fx = np.exp(-((Y - (ly - 3)) / 1.3) ** 2) * np.exp(-((X - lx) / 46.0) ** 2)
    fy = np.exp(-((X - lx) / 1.3) ** 2) * np.exp(-((Y - (ly - 3)) / 30.0) ** 2)
    glow(img, (fx + fy * 0.7)[..., None], (255, 225, 250), 0.85)
    glow(img, np.exp(-(rl / 9.0) ** 2)[..., None], (255, 255, 255), 0.5)

    # lower part: darker, with a flat panel for the texts of the game
    dk = np.clip((Y - 180) / 40.0, 0, 1)[..., None]
    paint(img, dk, (3, 3, 10), 0.72)
    pb = (34, 219, 206, 257)
    paint(img, mask_of(size, rrect((pb[0] - 1.5, pb[1] - 1.5, pb[2] + 1.5, pb[3] + 1.5), 9.5)), (64, 72, 150))
    paint(img, mask_of(size, rrect(pb, 8)), (8, 8, 24))

    # logo with echoes of itself
    LY = 25
    m, th = logo_mask(name, 208, 30)
    full = Image.new('L', (W * SS, H * SS), 0)
    full.paste(m, (0, int((LY - 35) * SS)))
    fat = full.filter(ImageFilter.MaxFilter(4 * SS + 1))           # outline, 2 px
    thin = full.filter(ImageFilter.MaxFilter(2 * SS + 1))
    for i in (3, 2, 1):                                            # echoes below
        e = minus(shift(thin, 0, i * 4), shift(full, 0, i * 4))
        e = minus(e, fat) if i == 1 else e
        col = ((255, 72, 222), (170, 90, 255), (70, 120, 255))[i - 1]
        glow(img, blur(e, 1.2), col, 0.5 / i)
        glow(img, e, col, 0.95 - i * 0.22)
    glow(img, blur(fat, 9), (40, 160, 255), 0.75)
    glow(img, blur(fat, 3.5), (90, 220, 255), 0.6)
    paint(img, fat, (6, 8, 30))
    top = LY - th / 2
    t = np.clip((Y - top) / th, 0, 1)[..., None]
    fill = np.where(t < 0.52, arr((255, 255, 255)) * (1 - t * 0.5) + arr((150, 240, 255)) * (t * 0.5),
                    arr((60, 200, 255)) * (1 - (t - 0.52) * 1.3) + arr((40, 90, 235)) * ((t - 0.52) * 1.3))
    paint(img, full, fill.astype(np.float32))
    paint(img, minus(full, shift(full, 0, 1.0)), (255, 255, 255), 0.9)
    if sub:                                                        # small line below the logo
        f = font(9 * SS)
        sm = Image.new('L', (W * SS, H * SS), 0)
        sd = ImageDraw.Draw(sm)
        sp = 1.2 * SS
        tw = sum(f.getlength(ch) for ch in sub) + sp * (len(sub) - 1)
        x = (W * SS - tw) / 2
        for ch in sub:
            sd.text((x, 60 * SS), ch, font=f, fill=255, anchor='ls')
            x += f.getlength(ch) + sp
        paint(img, sm.filter(ImageFilter.MaxFilter(2 * SS + 1)), (6, 8, 30), 0.9)
        paint(img, sm, (255, 190, 245))
    return finish(img)


# ---- output -------------------------------------------------------------

BAYER = (np.array(((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5)),
                  dtype=np.float32) + 0.5) / 16.0


def dither565(im, ox=0, oy=0):
    """Reduce to the colours of the display (5/6/5 bits) with an ordered dither.
    The pattern depends on the screen position (ox, oy = position of im on the
    screen), so a patch cut from another picture continues it without a seam."""
    a = np.asarray(im).astype(np.float32)
    y, x = np.mgrid[0:im.height, 0:im.width]
    th = BAYER[(y + oy) % 4, (x + ox) % 4][..., None]
    step = np.array((8, 4, 8), dtype=np.float32)
    q = np.floor(a / step + th * 0.999) * step
    return Image.fromarray(np.clip(q, 0, (248, 252, 248)).astype(np.uint8), 'RGB')


def strips(im, out, stem):
    n = 0
    for i in range(4):
        p = os.path.join(out, '%s%d.png' % (stem, i))
        im.crop((0, i * 70, W, i * 70 + 70)).save(p, optimize=True)
        n += os.path.getsize(p)
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', default="W'n'R", help='name shown as the logo of the title picture')
    ap.add_argument('--sub', default="Watch 'n' Repeat", help='small line below the logo (may be empty)')
    ap.add_argument('--preview', help='also write full previews (title, field) into this directory')
    ap.add_argument('out', nargs='?', default=os.path.join(HERE, '..'))
    a = ap.parse_args()

    off = field()
    offd = dither565(off)
    sheet = Image.new('RGB', (PW * 2, PH * 5), (0, 0, 0))
    for d in range(4):
        px, py = patch_pos(d)
        box = (px, py, px + PW, py + PH)
        on = field(d).crop(box)
        ref = off.crop(box)
        # the border of a lit patch must equal the unlit field
        da = np.abs(np.asarray(on).astype(int) - np.asarray(ref))
        border = max(da[0].max(), da[-1].max(), da[:, 0].max(), da[:, -1].max())
        assert border == 0, 'glow reaches the patch border (key %d: %d)' % (d, border)
        sheet.paste(offd.crop(box), (0, d * PH))
        sheet.paste(dither565(on, px, py), (PW, d * PH))
    sheet.paste(offd.crop((CX - CW // 2, CY - PH // 2, CX + CW // 2, CY + PH // 2)), (0, 4 * PH))

    n = strips(offd, a.out, 'wnr_feld')
    print('wnr_feld0..3.png', n)
    n = 0
    for i, box in enumerate(((0, 0, PW * 2, PH * 2), (0, PH * 2, PW * 2, PH * 4))):
        p = os.path.join(a.out, 'wnr_tasten%d.png' % i)
        sheet.crop(box).save(p, optimize=True)
        n += os.path.getsize(p)
    print('wnr_tasten0..1.png', n)
    p = os.path.join(a.out, 'wnr_mitte.png')
    sheet.crop((0, PH * 4, CW, PH * 5)).save(p, optimize=True)
    print('wnr_mitte.png', os.path.getsize(p))

    t = title(a.name, a.sub)
    tp = t.quantize(256, method=Image.MEDIANCUT, dither=Image.FLOYDSTEINBERG)
    n = strips(tp, a.out, 'wnr_titel')
    print('wnr_titel0..3.png', n)

    if a.preview:
        tp.convert('RGB').save(os.path.join(a.preview, 'vorschau_titel.png'))
        offd.save(os.path.join(a.preview, 'vorschau_feld.png'))
        sheet.save(os.path.join(a.preview, 'vorschau_tasten.png'))


if __name__ == '__main__':
    main()
