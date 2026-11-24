#!/usr/bin/env python3
"""Builds the graphics for Tabman (PicoBoy Color Plus, MicroPython).

    python3 tabman_grafik.py          writes ../tabman_tiles.png, ../tabman_sprites.png,
                                      ../tabman_titel0.png .. ../tabman_titel3.png

tabman_tiles.png    34 x 4 tiles of 16 px, one row per board colour:
                    0..15 trace pieces (bit 0 = up, 1 = right, 2 = down, 3 = left),
                    16 empty, 17 data dot, 18/19 power chip (two blink frames),
                    20 gate of the bug house, 21 floor of the bug house,
                    22..27 / 28..33 rounded border in the lower left / right corner
tabman_sprites.png  16 x 4 cells of 16 px, transparent background:
                    row 0 robot (8 walk frames: right, left, up, down x 2; 4 frames
                    falling apart; life symbol), rows 1..3 beetle, spider, fly
                    (8 walk frames, 2 scared, 2 blinking)
tabman_titel0..3.png  the title, 240 x 280 in four strips of 70 lines: the first map
                    drawn as a board seen at an angle, the figures and the logo
                    (needs numpy)
"""
import os, random
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..')
T = 16

# ---------------------------------------------------------------- tiles

GOLD, GOLD_HI, GOLD_LO, HOLE = (226, 172, 44), (255, 236, 140), (142, 92, 18), (46, 30, 8)
# board colours: base, hatch line, clearance around traces, house floor
BOARDS = (
    ((8, 62, 40), (12, 74, 48), (3, 36, 22), (2, 26, 18)),      # green
    ((14, 36, 88), (20, 46, 104), (5, 18, 50), (3, 12, 36)),    # blue
    ((40, 42, 50), (50, 52, 62), (18, 18, 24), (10, 10, 14)),   # graphite
    ((56, 22, 80), (68, 30, 94), (30, 8, 46), (20, 4, 32)),     # purple
)


def board_tile(b):
    """Empty tile: solder mask with a faint hatched ground plane."""
    im = Image.new('RGB', (T, T), b[0])
    for y in range(T):
        for x in range(T):
            if (x + y) % 8 == 0 or (x - y) % 8 == 0:
                im.putpixel((x, y), b[1])
    return im


def trace_mask(bits):
    """Shape of a trace piece on a 48 x 48 field, the tile sits in the middle.
    Arms run on into the neighbouring tiles so that the shading joins up."""
    m = Image.new('1', (48, 48), 0)
    d = ImageDraw.Draw(m)
    lo, hi = 16 + 5, 16 + 10                       # trace is 6 px wide
    n = bin(bits).count('1')
    if bits & 1: d.rectangle((lo, 0, hi, hi), fill=1)
    if bits & 4: d.rectangle((lo, lo, hi, 47), fill=1)
    if bits & 2: d.rectangle((lo, lo, 47, hi), fill=1)
    if bits & 8: d.rectangle((0, lo, hi, hi), fill=1)
    if n == 2 and bits not in (5, 10):             # elbow: cut the outer corner, fill the inner one
        ox = lo if bits & 2 else hi
        oy = lo if bits & 4 else hi
        sx = 1 if bits & 2 else -1
        sy = 1 if bits & 4 else -1
        for i in range(3):
            for j in range(3 - i):
                m.putpixel((ox + sx * i, oy + sy * j), 0)
        ix, iy = ox + sx * 6, oy + sy * 6
        for i in range(3):
            for j in range(3 - i):
                m.putpixel((ix + sx * i, iy + sy * j), 1)
    if n != 2:                                     # solder pad at ends and junctions
        r = 5.5 if n < 2 else 4.5
        d.ellipse((23.5 - r, 23.5 - r, 23.5 + r, 23.5 + r), fill=1)
    return m, n != 2


def trace_tile(bits, b):
    m, pad = trace_mask(bits)
    im = Image.new('RGB', (T, T))
    im.paste(board_tile(b))
    g = lambda x, y: m.getpixel((x, y))
    for y in range(T):
        for x in range(T):
            X, Y = x + 16, y + 16
            if g(X, Y):
                c = GOLD
                if not g(X, Y - 1) or not g(X - 1, Y): c = GOLD_HI
                if not g(X, Y + 1) or not g(X + 1, Y): c = GOLD_LO
                im.putpixel((x, y), c)
            elif any(g(X + i, Y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                im.putpixel((x, y), b[2])
    if pad:                                        # drill hole
        for x, y in ((7, 7), (8, 7), (7, 8), (8, 8)):
            im.putpixel((x, y), HOLE)
    return im


def corner_tiles(b, mirror):
    """The border trace in a lower corner as one wide curve that follows the round display
    corner (radius 42 px). Returns six tiles: squares (0,13) (0,14) (0,15) (1,14) (1,15) (2,15)
    of the lower left corner, or their mirror images for the lower right one."""
    def inside(x, y):                              # block of 3 x 3 tiles, curve centre at its top right
        if mirror: x = 47 - x
        x += 0.5; y += 0.5
        if y < 0: return 5 <= x < 11               # straight border above
        if x > 48: return 37 <= y < 43             # straight border to the side
        return 37 <= ((48 - x) ** 2 + y * y) ** 0.5 < 43
    im = Image.new('RGB', (48, 48))
    for i in range(9):
        im.paste(board_tile(b), (i % 3 * T, i // 3 * T))
    for y in range(48):
        for x in range(48):
            if inside(x, y):
                c = GOLD
                if not inside(x, y - 1) or not inside(x - 1, y): c = GOLD_HI
                if not inside(x, y + 1) or not inside(x + 1, y): c = GOLD_LO
                im.putpixel((x, y), c)
            elif any(inside(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                im.putpixel((x, y), b[2])
    cells = ((0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2))
    return [im.crop(((2 - cx if mirror else cx) * T, cy * T, (2 - cx if mirror else cx) * T + T, cy * T + T))
            for cx, cy in cells]


def dot_tile(b):
    im = board_tile(b)
    glow = tuple((c + k) // 2 for c, k in zip(b[0], (40, 200, 230)))
    for x in range(6, 10):
        for y in range(6, 10):
            corner = x in (6, 9) and y in (6, 9)
            im.putpixel((x, y), glow if corner else (70, 232, 255))
    for p in ((7, 7), (8, 7), (7, 8), (8, 8)):
        im.putpixel(p, (230, 255, 255))
    return im


def chip_tile(b, lit):
    """Power pick-up: a small IC with pins and a status light."""
    im = board_tile(b)
    d = ImageDraw.Draw(im)
    pin, pin_lo = (206, 210, 220), (120, 124, 138)
    for i in (4, 7, 10):                           # pins on all four sides
        d.rectangle((1, i, 2, i + 1), fill=pin); d.rectangle((13, i, 14, i + 1), fill=pin)
        d.rectangle((i, 1, i + 1, 2), fill=pin); d.rectangle((i, 13, i + 1, 14), fill=pin)
        d.point((1, i + 1), pin_lo); d.point((14, i + 1), pin_lo)
        d.point((i + 1, 14), pin_lo); d.point((i + 1, 1), pin_lo)
    d.rectangle((3, 3, 12, 12), fill=(26, 26, 34))
    d.line((3, 3, 12, 3), fill=(74, 76, 92)); d.line((3, 3, 3, 12), fill=(74, 76, 92))
    d.line((4, 12, 12, 12), fill=(8, 8, 12)); d.line((12, 4, 12, 12), fill=(8, 8, 12))
    if lit:
        d.rectangle((5, 5, 10, 10), fill=(255, 150, 20))
        d.rectangle((6, 6, 9, 9), fill=(255, 226, 90))
        d.rectangle((7, 7, 8, 8), fill=(255, 255, 230))
    else:
        d.rectangle((6, 6, 9, 9), fill=(150, 70, 16))
        d.rectangle((7, 7, 8, 8), fill=(214, 120, 30))
    return im


def gate_tile(b):
    im = Image.new('RGB', (T, T), b[3])
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 15, 4), fill=b[0])
    for x in range(0, 16, 4):                      # dashed jumper wire
        d.rectangle((x, 6, x + 2, 8), fill=(255, 120, 190))
        d.line((x, 6, x + 2, 6), fill=(255, 210, 235))
    return im


def tiles():
    sheet = Image.new('RGB', (34 * T, len(BOARDS) * T))
    for row, b in enumerate(BOARDS):
        cells = [trace_tile(i, b) for i in range(16)]
        cells += [board_tile(b), dot_tile(b), chip_tile(b, True), chip_tile(b, False),
                  gate_tile(b), Image.new('RGB', (T, T), b[3])]
        cells += corner_tiles(b, False) + corner_tiles(b, True)
        for i, c in enumerate(cells):
            sheet.paste(c, (i * T, row * T))
    sheet = sheet.quantize(64, dither=Image.Dither.NONE)
    sheet.save(os.path.join(OUT, 'tabman_tiles.png'), optimize=True)
    return sheet


# -------------------------------------------------------------- sprites

PAL = {
    '.': None, 'K': (38, 20, 16), 'W': (255, 255, 255), 'B': (16, 16, 28),
    # robot
    'O': (255, 138, 22), 'L': (255, 196, 92), 'D': (186, 78, 10), 'M': (70, 34, 10),
    'C': (90, 240, 255), 'G': (150, 156, 170), 'T': (44, 46, 58), 't': (120, 124, 140),
    # beetle
    'R': (226, 38, 44), 'r': (255, 124, 110), 'S': (110, 8, 24),
    # spider
    'V': (150, 76, 224), 'v': (204, 150, 255),
    # fly
    'F': (30, 196, 176), 'f': (140, 244, 224), 'w': (206, 240, 252), 'g': (120, 160, 190),
    'd': None,                                     # shade of the body colour, set per figure
}
SHADE = {'beetle': (140, 14, 30), 'spider': (92, 36, 150), 'fly': (12, 120, 116)}
# legs and feelers are brighter than the outline, otherwise they vanish on the dark board
LEGS = {'beetle': (206, 70, 66), 'spider': (176, 118, 240), 'fly': (96, 226, 204)}

ROBOT = (
    ".......CC.......",
    ".......CC.......",
    ".......GG.......",
    "..KKKKKKKKKKKK..",
    ".KLLLLLLLLLLLLK.",
    ".KLOOOOOOOOOODK.",
    ".KLEEEEOOEEEEDK.",
    ".KLEEEEOOEEEEDK.",
    ".KLEEEEOOEEEEDK.",
    ".KLEEEEOOEEEEDK.",
    ".KLOOOOOOOOOODK.",
    ".KLOOMMMMMMOODK.",
    ".KDDDDDDDDDDDDK.",
    "..KKKKKKKKKKKK..",
    "..TtTtT..TtTtT..",
    "..TTTTT..TTTTT..",
)
ROBOT_EYES = ((3, 6), (9, 6))

BEETLE = ((
    "...K........K...",
    "....K......K....",
    ".....KKKKKK.....",
    "...KKrrRKRRKK...",
    "..KrrRRRKRRRRK..",
    ".KrRRSRRKRRSRdK.",
    ".KrRRRRRKRRRRdK.",
    "KKRRRRRRKRRRRdKK",
    ".KREEEERREEEEdK.",
    ".KREEEERREEEEdK.",
    "KKREEEERREEEEdKK",
    ".KREEEERREEEEdK.",
    ".KdRRRRRRRRRRdK.",
    "KKKddddddddddKKK",
    "...KKKKKKKKKK...",
    "..K..K....K..K..",
), (
    "....K......K....",
    "....K......K....",
    ".....KKKKKK.....",
    "...KKrrRKRRKK...",
    "..KrrRRRKRRRRK..",
    ".KrRRSRRKRRSRdK.",
    "KKrRRRRRKRRRRdKK",
    ".KRRRRRRKRRRRdK.",
    ".KREEEERREEEEdK.",
    "KKREEEERREEEEdKK",
    ".KREEEERREEEEdK.",
    ".KREEEERREEEEdK.",
    "KKdRRRRRRRRRRdKK",
    ".KKddddddddddKK.",
    "...KKKKKKKKKK...",
    "...K.K....K.K...",
))
BEETLE_EYES = ((3, 8), (9, 8))

SPIDER = ((
    "................",
    ".K............K.",
    "K.K..KKKKKK..K.K",
    "K..KKvvVVVVKK..K",
    "..KvvVVVVVVVVK..",
    "KKvVVVVVVVVVVdKK",
    ".KvEEEEVVEEEEdK.",
    "KKVEEEEVVEEEEdKK",
    ".KVEEEEVVEEEEdK.",
    "KKVEEEEVVEEEEdKK",
    ".KVVVVVVVVVVVdK.",
    "K.KdVVVKKVVVdK.K",
    "K..KKddddddKK..K",
    ".K...KKKKKK...K.",
    ".K............K.",
    "................",
), (
    "................",
    "K..............K",
    "K.K..KKKKKK..K.K",
    ".K.KKvvVVVVKK.K.",
    "..KvvVVVVVVVVK..",
    ".KvVVVVVVVVVVdK.",
    "KKvEEEEVVEEEEdKK",
    ".KVEEEEVVEEEEdK.",
    "KKVEEEEVVEEEEdKK",
    ".KVEEEEVVEEEEdK.",
    "KKVVVVVVVVVVVdKK",
    "..KdVVVKKVVVdK..",
    ".K.KKddddddKK.K.",
    "K....KKKKKK....K",
    "K..............K",
    "................",
))
SPIDER_EYES = ((3, 6), (9, 6))

FLY = ((
    ".gg..........gg.",
    "gwwg........gwwg",
    "gwwwg.KKKK.gwwwg",
    ".gwwwKffFFKwwwg.",
    "..gwKfFFFFdKwg..",
    "..KfFFFFFFFFdK..",
    ".KfEEEEFFEEEEdK.",
    ".KFEEEEFFEEEEdK.",
    ".KFEEEEFFEEEEdK.",
    ".KFEEEEFFEEEEdK.",
    ".KFFFFFFFFFFFdK.",
    "..KdFFFKKFFFdK..",
    "...KKddddddKK...",
    "..K..KKKKKK..K..",
    ".K....K..K....K.",
    "................",
), (
    "................",
    "................",
    "......KKKK......",
    "gggg.KffFFK.gggg",
    "gwwwKfFFFFdKwwwg",
    ".gKfFFFFFFFFdKg.",
    ".KfEEEEFFEEEEdK.",
    ".KFEEEEFFEEEEdK.",
    ".KFEEEEFFEEEEdK.",
    ".KFEEEEFFEEEEdK.",
    ".KFFFFFFFFFFFdK.",
    "..KdFFFKKFFFdK..",
    "...KKddddddKK...",
    "..K..KKKKKK..K..",
    "...K..K..K..K...",
    "................",
))
FLY_EYES = ((3, 6), (9, 6))

LIFE = (
    "....CC....",
    ".KKKKKKKK.",
    "KLLLLLLLLK",
    "KLWWOOWWDK",
    "KLWBOOBWDK",
    "KLOOOOOODK",
    "KDDDDDDDDK",
    ".KKKKKKKK.",
    ".TT....TT.",
)

# pupil offset inside the 4 x 4 eye for right, left, up, down
PUPIL = ((2, 1), (0, 1), (1, 0), (1, 2))


def figure(rows, eyes, pupil, shade=None, recolour=None, legs=None):
    """Turns a character picture into an RGBA cell and paints the eyes.
    legs: colour for outline pixels that touch no body pixel (legs, feelers)."""
    im = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    at = lambda x, y: rows[y][x] if 0 <= y < len(rows) and 0 <= x < len(rows[0]) else '.'
    for y, row in enumerate(rows):
        assert len(row) == len(rows[0]), row
        for x, ch in enumerate(row):
            if ch == 'E': continue
            c = shade if ch == 'd' else PAL[ch]
            if c is None: continue
            if recolour: c = recolour.get(ch, c)
            if legs and ch == 'K' and all(at(x + i, y + j) in '.K' for i in (-1, 0, 1) for j in (-1, 0, 1)):
                c = legs
            im.putpixel((x, y), c + (255,))
    for ex, ey in eyes:
        for i in range(4):
            for j in range(4):
                im.putpixel((ex + i, ey + j), (255, 255, 255, 255))
        if pupil is None:                          # scared: small pupils that look inwards
            px = 2 if ex < 8 else 1
            im.putpixel((ex + px, ey + 2), PAL['B'] + (255,))
        else:
            for i in range(2):
                for j in range(2):
                    im.putpixel((ex + pupil[0] + i, ey + pupil[1] + j), PAL['B'] + (255,))
    return im


def robot(d, f):
    rows = list(ROBOT)
    if f:                                          # treads roll, antenna light flickers
        rows[14] = "..tTtTt..tTtTt.."
    im = figure(rows, ROBOT_EYES, PUPIL[d])
    if f:
        for x in (7, 8):
            im.putpixel((x, 0), (230, 255, 255, 255))
    if d == 2:                                     # going up: no mouth
        for x in range(5, 11):
            im.putpixel((x, 11), PAL['O'] + (255,))
    return im


def robot_falls_apart(step):
    """Death animation: the robot shorts out and crumbles."""
    rnd = random.Random(7)
    src = figure(ROBOT, ROBOT_EYES, (1, 1))
    im = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    for y in range(T):
        for x in range(T):
            p = src.getpixel((x, y))
            if not p[3]: continue
            r = rnd.random()
            if r < step * 0.27: continue           # piece is gone
            ny = min(15, y + (step if r < 0.6 else 0))
            if step >= 2:
                g = (p[0] + p[1] + p[2]) // 3
                p = ((p[0] + g) // 2, (p[1] + g) // 2, (p[2] + g) // 2, 255)
            im.putpixel((x, ny), p)
    for _ in range(4 + 2 * step if step < 3 else 3):   # sparks
        x, y = rnd.randrange(16), rnd.randrange(14)
        im.putpixel((x, y), (255, 240, 120, 255))
    return im


SCARED = {'K': (24, 30, 96), 'R': (112, 146, 255), 'V': (112, 146, 255), 'F': (112, 146, 255),
          'r': (190, 210, 255), 'v': (190, 210, 255), 'f': (190, 210, 255), 'S': (70, 96, 210),
          'w': (150, 170, 240), 'g': (60, 76, 170)}
BLINK = {'K': (96, 104, 160), 'R': (238, 240, 255), 'V': (238, 240, 255), 'F': (238, 240, 255),
         'r': (255, 255, 255), 'v': (255, 255, 255), 'f': (255, 255, 255), 'S': (190, 196, 236),
         'w': (255, 255, 255), 'g': (150, 160, 210)}


def sprites():
    sheet = Image.new('RGBA', (16 * T, 4 * T), (0, 0, 0, 0))
    for d in range(4):
        for f in range(2):
            sheet.paste(robot(d, f), ((d * 2 + f) * T, 0))
    for s in range(4):
        sheet.paste(robot_falls_apart(s + 1), ((8 + s) * T, 0))
    life = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    for y, row in enumerate(LIFE):
        for x, ch in enumerate(row):
            if PAL[ch]: life.putpixel((x, y), PAL[ch] + (255,))
    sheet.paste(life, (12 * T, 0))
    bugs = (('beetle', BEETLE, BEETLE_EYES), ('spider', SPIDER, SPIDER_EYES), ('fly', FLY, FLY_EYES))
    for row, (name, frames, eyes) in enumerate(bugs, 1):
        sh = SHADE[name]
        for d in range(4):
            for f in range(2):
                sheet.paste(figure(frames[f], eyes, PUPIL[d], sh, None, LEGS[name]), ((d * 2 + f) * T, row * T))
        for f in range(2):
            sheet.paste(figure(frames[f], eyes, None, (70, 96, 210), SCARED, (150, 172, 244)), ((8 + f) * T, row * T))
            sheet.paste(figure(frames[f], eyes, None, (190, 196, 236), BLINK, (224, 228, 252)), ((10 + f) * T, row * T))
    # palette PNG with one transparent entry keeps the file small and loads on the device
    alpha = sheet.getchannel('A')
    pal = sheet.convert('RGB').quantize(63, dither=Image.Dither.NONE)
    idx = pal.point(lambda v: v + 1)
    idx.paste(0, mask=alpha.point(lambda a: 255 if a < 128 else 0))
    p = pal.getpalette()[:63 * 3]
    idx.putpalette([255, 0, 255] + p)
    idx.save(os.path.join(OUT, 'tabman_sprites.png'), transparency=0, optimize=True)
    return sheet


# ---------------------------------------------------------------- title

def logo_font(size):
    for p in ('/usr/share/fonts/pc/Px_IBM_BIOS.ttf',
              '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


# The title is drawn from the game's own parts: a real map as a circuit board, seen at an angle
# from the front, with the robot and the three bugs standing on it. No raw picture is needed.

TS = 48                     # floor texture: pixels per square
MARGIN = 5                  # squares of plain board around the maze
SS = 3                      # the scene is drawn 3 x as large and scaled down at the end

TITLE_MAP = (               # same layout as the first map in tabman.py (left half, mirrored)
    "########", "#o.....#", "#.##.#.#", "#....#..", "#.##.##.", "#.......", "##.#.##-", "#..#.#HH",
    "#.##.###", "#.......", "#.#.##.#", "#.#....#", "#.#.##..", "#o..#..#", "###...##", "########")


def floor_texture():
    """The board from straight above: (picture, glow layer). All traces run at right angles."""
    rnd = random.Random(11)
    g = [r + r[6::-1] for r in TITLE_MAP]
    W, H = (15 + 2 * MARGIN) * TS, (16 + 2 * MARGIN) * TS
    o = MARGIN * TS
    im = Image.new('RGB', (W, H), (8, 60, 40))
    d = ImageDraw.Draw(im)
    wall = lambda x, y: 0 <= x < 15 and 0 <= y < 16 and g[y][x] in '#-'

    # board details outside the maze: fine tracks with vias, chips, resistors, drill holes
    fine, fine_hi = (16, 92, 58), (30, 124, 80)
    for _ in range(46):
        while True:
            x, y = rnd.randrange(0, W, TS // 2), rnd.randrange(0, H, TS // 2)
            if not (o - TS < x < o + 15 * TS + TS and o - TS < y < o + 16 * TS + TS): break
        pts = [(x, y)]
        for _ in range(rnd.randint(2, 4)):
            if len(pts) % 2: x += rnd.choice((-3, -2, 2, 3, 4)) * TS // 2
            else: y += rnd.choice((-3, -2, 2, 3)) * TS // 2
            pts.append((x, y))
        if any(o - TS // 2 < px < o + 15 * TS + TS // 2 and o - TS // 2 < py < o + 16 * TS + TS // 2 for px, py in pts):
            continue
        d.line(pts, fill=fine, width=5)
        d.line([(px - 1, py - 1) for px, py in pts], fill=fine_hi, width=1)
        for px, py in (pts[0], pts[-1]):
            d.ellipse((px - 8, py - 8, px + 8, py + 8), fill=(190, 150, 50))
            d.ellipse((px - 3, py - 3, px + 3, py + 3), fill=(4, 30, 20))
    for _ in range(26):
        while True:
            x, y = rnd.randrange(TS, W - 2 * TS, TS // 2), rnd.randrange(TS, H - 2 * TS, TS // 2)
            if not (o - 2 * TS < x < o + 15 * TS + TS // 2 and o - 2 * TS < y < o + 16 * TS + TS // 2): break
        if rnd.random() < 0.6:                     # chip with pins
            w, h = rnd.choice(((60, 60), (84, 48), (48, 72)))
            for q in range(6, w - 6, 12):
                d.rectangle((x + q, y - 7, x + q + 5, y + h + 7), fill=(196, 200, 210))
            d.rectangle((x + 4, y + 4 + 5, x + w + 4, y + h + 9), fill=(3, 30, 20))
            d.rectangle((x, y, x + w, y + h), fill=(26, 28, 36))
            d.line((x, y, x + w, y), fill=(84, 88, 104), width=2)
            d.ellipse((x + 5, y + 6, x + 11, y + 12), fill=(70, 74, 90))
        else:                                      # resistor
            d.rectangle((x - 8, y + 5, x + 56, y + 9), fill=(196, 200, 210))
            d.rectangle((x + 2, y + 5, x + 50, y + 19), fill=(3, 30, 20))
            d.rectangle((x, y, x + 48, y + 14), fill=(196, 160, 110))
            for q, c in ((8, (150, 40, 30)), (18, (40, 40, 40)), (28, (200, 120, 20))):
                d.rectangle((x + q, y, x + q + 5, y + 14), fill=c)
    # faint outline of the maze area, like a silk screen frame
    d.rectangle((o - 12, o - 12, o + 15 * TS + 12, o + 16 * TS + 12), outline=(20, 100, 64), width=3)

    # house floor
    d.rectangle((o + 6 * TS - 4, o + 7 * TS - 4, o + 9 * TS + 4, o + 8 * TS + 4), fill=(2, 26, 18))

    # trace walls as a mask: straight arms, square corners, round pads at ends and junctions
    m = Image.new('L', (W, H), 0)
    md = ImageDraw.Draw(m)
    hw = 9
    pads = []
    for y in range(16):
        for x in range(15):
            if g[y][x] != '#': continue
            cx, cy = o + x * TS + TS // 2, o + y * TS + TS // 2
            n = 0
            md.rectangle((cx - hw, cy - hw, cx + hw, cy + hw), fill=255)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if wall(x + dx, y + dy):
                    n += 1
                    ex, ey = cx + dx * TS // 2, cy + dy * TS // 2
                    md.rectangle((min(cx, ex) - hw * abs(dy), min(cy, ey) - hw * abs(dx),
                                  max(cx, ex) + hw * abs(dy), max(cy, ey) + hw * abs(dx)), fill=255)
            if n != 2:
                md.ellipse((cx - 16, cy - 16, cx + 16, cy + 16), fill=255)
                pads.append((cx, cy))
    from PIL import ImageChops, ImageFilter
    shadow = ImageChops.offset(m, 7, 12).filter(ImageFilter.GaussianBlur(5)).point(lambda v: v * 6 // 10)
    im.paste((0, 18, 12), (0, 0), shadow)
    side = m
    for k in range(1, 8):                          # the traces stand a little above the board
        side = ImageChops.lighter(side, ImageChops.offset(m, 0, k))
    im.paste((128, 82, 14), (0, 0), side)
    im.paste((232, 178, 44), (0, 0), m)
    rim = ImageChops.subtract(m, ImageChops.offset(m, 3, 3))
    im.paste((255, 238, 150), (0, 0), rim)
    low = ImageChops.subtract(m, ImageChops.offset(m, -2, -2))
    im.paste((190, 132, 26), (0, 0), low)
    d = ImageDraw.Draw(im)
    for cx, cy in pads:
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(40, 26, 6))
        d.arc((cx - 5, cy - 5, cx + 5, cy + 5), 0, 90, fill=(255, 238, 150), width=1)
    gx, gy = o + 7 * TS, o + 6 * TS + TS // 2          # gate
    for q in range(0, TS, 12):
        d.rectangle((gx + q, gy - 4, gx + q + 7, gy + 4), fill=(255, 120, 190))
        d.line((gx + q, gy - 4, gx + q + 7, gy - 4), fill=(255, 214, 236), width=2)

    # data dots and power chips, with a separate glow layer
    glow = Image.new('RGB', (W, H), 0)
    gd = ImageDraw.Draw(glow)
    for y in range(16):
        for x in range(15):
            cx, cy = o + x * TS + TS // 2, o + y * TS + TS // 2
            if g[y][x] == '.' and not (y == 9 and 5 <= x <= 9):   # the robot has eaten a few
                gd.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=(8, 84, 98))
                d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=(70, 232, 255))
                d.ellipse((cx - 3, cy - 4, cx + 2, cy + 1), fill=(236, 255, 255))
            elif g[y][x] == 'o':
                for q in (-10, 0, 10):
                    d.rectangle((cx + q - 3, cy - 21, cx + q + 3, cy + 21), fill=(206, 210, 220))
                    d.rectangle((cx - 21, cy + q - 3, cx + 21, cy + q + 3), fill=(206, 210, 220))
                d.rectangle((cx - 16, cy - 16, cx + 16, cy + 16), fill=(26, 26, 34))
                d.line((cx - 16, cy - 16, cx + 16, cy - 16), fill=(84, 88, 104), width=2)
                d.rectangle((cx - 8, cy - 8, cx + 8, cy + 8), fill=(255, 150, 20))
                d.rectangle((cx - 4, cy - 4, cx + 4, cy + 4), fill=(255, 240, 150))
                gd.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=(190, 100, 10))
    glow = glow.filter(ImageFilter.GaussianBlur(6))
    return im, glow


def homography(src, dst):
    """3 x 3 matrix that maps the four src points onto the four dst points."""
    import numpy as np
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    h = np.linalg.solve(np.array(a, float), np.array(b, float))
    return np.append(h, 1).reshape(3, 3)


class Pen:
    """Draws a figure in its own units: x to the right, y upwards from the feet."""
    def __init__(s, d, cx, by, k):
        s.d, s.cx, s.by, s.k = d, cx, by, k
        s.w = max(2, round(k * 3.2))               # outline width

    def p(s, x, y): return (s.cx + x * s.k, s.by - y * s.k)

    def ell(s, x, y, rx, ry, fill, line=None, w=None):
        x0, y0 = s.p(x - rx, y + ry); x1, y1 = s.p(x + rx, y - ry)
        s.d.ellipse((x0, y0, x1, y1), fill=fill, outline=line, width=w or s.w)

    def ball(s, x, y, rx, ry, dark, base, light, line=(30, 14, 12)):
        """Shaded blob: light comes from the upper left."""
        s.ell(x, y, rx, ry, dark, line)
        s.ell(x - rx * 0.08, y + ry * 0.1, rx * 0.84, ry * 0.8, base)
        s.ell(x - rx * 0.3, y + ry * 0.38, rx * 0.42, ry * 0.32, light)

    def poly(s, pts, fill, line=None):
        q = [s.p(*t) for t in pts]
        s.d.polygon(q, fill=fill)
        if line: s.d.line(q + [q[0]], fill=line, width=s.w, joint='curve')

    def line(s, pts, fill, w):
        q = [s.p(*t) for t in pts]
        s.d.line(q, fill=fill, width=max(1, round(w * s.k)), joint='curve')
        r = w * s.k / 2
        for x, y in (q[0], q[-1]):
            s.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def eye(s, x, y, r, look=(0.3, -0.25)):
        s.ell(x, y, r, r * 1.08, (255, 255, 255), (30, 14, 12))
        px, py = x + look[0] * r, y + look[1] * r
        s.ell(px, py, r * 0.5, r * 0.56, (16, 16, 28))
        s.ell(px - r * 0.18, py + r * 0.22, r * 0.17, r * 0.17, (255, 255, 255))

    def shadow(s, rx, ry, y=0):
        for i in range(5):                         # soft edge from a few stacked ellipses
            f = 1 + (4 - i) * 0.09
            s.ell(4, y - ry * 0.25, rx * f, ry * f, (0, 10, 6, 46))


K = (30, 14, 12)                                   # outline colour of the figures


def draw_robot(d, cx, by, k):
    s = Pen(d, cx, by, k)
    s.shadow(52, 15)
    for sx in (-1, 1):                             # treads
        s.poly([(sx * 14, 0), (sx * 46, 0), (sx * 48, 6), (sx * 46, 20), (sx * 14, 20), (sx * 12, 6)], (44, 46, 58), K)
        for q in range(18, 46, 7):
            s.line([(sx * q, 3), (sx * q, 9)], (120, 124, 140), 2.4)
    body = [(-42, 14), (42, 14), (42, 86), (-42, 86)]
    s.poly(body, (186, 78, 10), K)                                          # shaded front
    s.poly([(-42, 22), (36, 22), (36, 86), (-42, 86)], (255, 138, 22))
    s.poly([(-42, 86), (42, 86), (34, 104), (-34, 104)], (255, 200, 96), K)  # top face
    s.poly([(-38, 88), (10, 88), (8, 100), (-32, 100)], (255, 226, 150))
    s.line([(-38, 82), (-38, 30)], (255, 190, 90), 3)                        # shine on the left edge
    s.line([(-42, 86), (42, 86)], K, 2.4)
    s.line(body + [body[0]], K, 3.2)
    for x, y in ((-34, 78), (34, 78), (-34, 22), (34, 22)):                  # rivets
        s.ell(x, y, 2.6, 2.6, (120, 50, 6))
    s.eye(-18, 58, 15)
    s.eye(18, 58, 15)
    s.poly([(-15, 26), (15, 26), (15, 36), (-15, 36)], (70, 34, 10), K)      # speaker mouth
    for q in (-9, -3, 3, 9):
        s.line([(q, 29), (q, 33)], (230, 130, 40), 1.6)
    for sx in (-1, 1):                                                       # ear bolts
        s.poly([(sx * 42, 46), (sx * 50, 48), (sx * 50, 64), (sx * 42, 66)], (150, 156, 170), K)
    s.line([(0, 104), (0, 124)], K, 6)
    s.line([(0, 104), (0, 124)], (170, 176, 190), 3)
    for r, a in ((17, 40), (12, 70)):                                        # glowing antenna tip
        s.ell(0, 128, r, r, (90, 240, 255, a))
    s.ell(0, 128, 7.5, 7.5, (90, 240, 255), K)
    s.ell(-2, 130, 2.6, 2.6, (240, 255, 255))


def draw_beetle(d, cx, by, k):
    s = Pen(d, cx, by, k)
    s.shadow(54, 14)
    leg, leg_hi = (60, 12, 20), (150, 40, 44)
    for sx in (-1, 1):
        for a, b, c in ((40, 62, 66), (34, 54, 52), (24, 40, 36)):
            s.line([(sx * a, 26), (sx * b, 30), (sx * c, 1)], leg, 6)
            s.line([(sx * a, 28), (sx * b, 32)], leg_hi, 2)
        s.line([(sx * 10, 40), (sx * 22, 74), (sx * 34, 78)], leg, 4)        # feelers
    s.ball(0, 44, 48, 36, (140, 14, 30), (226, 38, 44), (255, 124, 110))
    s.line([(0, 80), (0, 30)], (110, 8, 24), 3)                              # wing seam
    for x, y, r in ((-24, 52, 7), (22, 58, 6), (-14, 68, 4), (30, 40, 5)):
        s.ell(x, y, r, r * 0.9, (110, 8, 24))
    s.ell(-22, 64, 9, 5, (255, 196, 190))
    s.ball(0, 22, 30, 20, (50, 8, 16), (96, 16, 30), (140, 40, 52))          # head
    s.eye(-13, 26, 12)
    s.eye(13, 26, 12)


def draw_spider(d, cx, by, k):
    s = Pen(d, cx, by, k)
    s.shadow(60, 14)
    leg, leg_hi = (112, 52, 184), (196, 140, 250)
    s.ball(0, 58, 36, 30, (92, 36, 150), (150, 76, 224), (204, 150, 255))    # back part
    for sx in (-1, 1):
        for i, (kx, ky, fx) in enumerate(((44, 70, 70), (52, 56, 62), (48, 44, 52), (38, 34, 40))):
            s.line([(sx * 20, 34), (sx * kx, ky), (sx * fx, 1)], K, 7)
            s.line([(sx * 20, 34), (sx * kx, ky), (sx * fx, 1)], leg, 4)
            s.line([(sx * 22, 36), (sx * kx, ky + 1)], leg_hi, 1.8)
    s.ball(0, 30, 30, 24, (92, 36, 150), (150, 76, 224), (204, 150, 255))    # front part
    s.eye(-13, 34, 12.5)
    s.eye(13, 34, 12.5)
    for sx in (-1, 1):
        s.ell(sx * 8, 52, 3.4, 3.4, (255, 255, 255), K, 1)                    # small extra eyes
        s.line([(sx * 6, 12), (sx * 8, 5)], (255, 255, 255), 3)               # fangs


def draw_fly(d, cx, by, k, hover=46):
    s = Pen(d, cx, by, k)
    s.shadow(30, 8)
    s = Pen(d, cx, by - hover * k, k)
    for sx in (-1, 1):                                                       # wings, see-through
        pts = [(sx * 8, 40), (sx * 30, 78), (sx * 52, 84), (sx * 58, 66), (sx * 36, 44)]
        s.poly(pts, (206, 240, 252, 170))
        s.line(pts + [pts[0]], (120, 170, 200), 2)
        s.line([(sx * 12, 44), (sx * 46, 74)], (240, 252, 255), 1.6)
    for sx in (-1, 1):
        for a in (10, 20):
            s.line([(sx * a, 14), (sx * (a + 6), 2)], (8, 70, 70), 3)         # dangling legs
    s.ball(0, 30, 28, 24, (12, 120, 116), (30, 196, 176), (140, 244, 224))
    s.line([(-14, 12), (14, 12)], (12, 120, 116), 2.4)
    s.eye(-12, 34, 12)
    s.eye(12, 34, 12)


def title():
    import numpy as np
    from PIL import ImageChops
    Wd, Hd = 240 * SS, 280 * SS
    tex, glow = floor_texture()
    T = lambda fx, fy: ((fx + MARGIN) * TS, (fy + MARGIN) * TS)             # square -> texture pixel
    # camera: the row above the maze is far away and small, the bottom rows are near and large
    src = [T(0, 0), T(15, 0), T(15, 12.6), T(0, 12.6)]
    dst = [(18 * SS, 118 * SS), (222 * SS, 118 * SS), (352 * SS, 286 * SS), (-112 * SS, 286 * SS)]
    Hf = homography(src, dst)                      # texture -> screen
    c = (np.linalg.inv(Hf) / np.linalg.inv(Hf)[2, 2]).flatten()[:8]         # screen -> texture, for PIL
    floor = tex.transform((Wd, Hd), Image.PERSPECTIVE, tuple(c), Image.BICUBIC)
    light = glow.transform((Wd, Hd), Image.PERSPECTIVE, tuple(c), Image.BICUBIC)
    cover = Image.new('L', tex.size, 255).transform((Wd, Hd), Image.PERSPECTIVE, tuple(c), Image.BILINEAR)

    # background: dark sky for the logo; the board fades into it towards the back
    sky = Image.new('RGB', (Wd, Hd))
    sd = ImageDraw.Draw(sky)
    for y in range(Hd):
        t = min(1, y / (130 * SS))
        sd.line((0, y, Wd, y), fill=(int(2 + 2 * t), int(8 + 22 * t), int(16 + 8 * t)))
    fog = Image.new('L', (Wd, Hd))
    fd = ImageDraw.Draw(fog)
    for y in range(Hd):
        t = (y / SS - 98) / 62
        fd.line((0, y, Wd, y), fill=int(255 * max(0, min(1, t)) ** 0.9))
    im = Image.composite(floor, sky, ImageChops.multiply(fog, cover))
    im = ImageChops.add(im, ImageChops.multiply(light, Image.merge('RGB', [fog] * 3)))
    shade = Image.new('L', (Wd, Hd))               # the near edge a little darker again, frames the scene
    hd = ImageDraw.Draw(shade)
    for y in range(Hd):
        t = max(0, (y / SS - 250) / 30)
        hd.line((0, y, Wd, y), fill=int(255 * (1 - 0.35 * t)))
    im = ImageChops.multiply(im, Image.merge('RGB', [shade] * 3))

    def stand(fx, fy):                             # screen position and size of one square there
        v = Hf @ np.array([*T(fx, fy), 1.0]); w = Hf @ np.array([*T(fx + 1, fy), 1.0])
        return v[0] / v[2], v[1] / v[2], w[0] / w[2] - v[0] / v[2]

    d = ImageDraw.Draw(im, 'RGBA')
    figures = (                                    # back to front; size in squares, figure is ~100 units wide
        (draw_fly, 4.5, 5.6, 1.7),
        (draw_spider, 10.8, 7.9, 1.9),
        (draw_beetle, 4.05, 9.6, 1.9),
        (draw_robot, 7.5, 9.85, 2.1),
    )
    for fn, fx, fy, size in figures:
        x, y, sq = stand(fx, fy)
        fn(d, x, y, sq * size / 100)
    im = im.resize((240, 280), Image.LANCZOS)

    # logo: 8 px bitmap font, enlarged 4 x, gold gradient with rim and shadow
    f = logo_font(8)
    small = Image.new('L', (60, 10), 0)
    ImageDraw.Draw(small).text((0, 0), 'TABMAN', font=f, fill=255)
    box = small.getbbox()
    small = small.crop(box)
    S = 4
    big = small.resize((small.width * S, small.height * S), Image.NEAREST).point(lambda v: 255 if v > 127 else 0)
    lw, lh = big.size
    lx, ly = (240 - lw) // 2, 30
    rim = Image.new('L', (lw + 8, lh + 8), 0)
    for dx in range(-3, 4):
        for dy in range(-3, 4):
            if dx * dx + dy * dy <= 10:
                rim.paste(255, (4 + dx, 4 + dy), big)
    im.paste((0, 0, 0), (lx - 4 + 3, ly - 4 + 4), rim)             # shadow
    im.paste((60, 26, 4), (lx - 4, ly - 4), rim)                    # dark rim
    grad = Image.new('RGB', (lw, lh))
    for y in range(lh):
        t = y / (lh - 1)
        c = (255, int(244 - 120 * t), int(150 - 130 * t))
        if y % S == 0: c = tuple(min(255, v + 30) for v in c)       # shine on top of every font pixel
        ImageDraw.Draw(grad).line((0, y, lw, y), fill=c)
    im.paste(grad, (lx, ly), big)
    d = ImageDraw.Draw(im)
    d.line((lx, ly + lh + 9, lx + lw - 1, ly + lh + 9), fill=(70, 232, 255))
    for x in (lx, lx + lw - 1):                                     # data line with end pads
        d.rectangle((x - 2, ly + lh + 7, x + 2, ly + lh + 11), fill=(230, 255, 255))

    im = im.quantize(200, method=Image.Quantize.MEDIANCUT, kmeans=3, dither=Image.Dither.FLOYDSTEINBERG)
    # Four strips of 70 lines: the game loads and shows them one after the other, so it never
    # needs one free block of 134 KB next to its own board canvas.
    for i in range(4):
        im.crop((0, i * 70, 240, i * 70 + 70)).save(os.path.join(OUT, 'tabman_titel%d.png' % i), optimize=True)
    return im


if __name__ == '__main__':
    tiles(); sprites(); title()
    for n in ['tabman_tiles.png', 'tabman_sprites.png'] + ['tabman_titel%d.png' % i for i in range(4)]:
        print(n, os.path.getsize(os.path.join(OUT, n)), 'Bytes')
