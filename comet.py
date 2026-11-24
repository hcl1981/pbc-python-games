# Comet Combat for the PicoBoy Color Plus (MicroPython)
#
# Space shooter: a small ship in a field of drifting comets. The edges of the
# field wrap around. A hit splits a large comet into two medium ones, a medium
# one into two small ones. A cleared field brings the next, faster wave. Now and
# then a probe crosses the field and shoots at the ship.
#
# Joystick left/right = turn, up = thrust, A = fire, centre or down = emergency
# jump, B = pause. On the title screen A = start and B = quit.
#
# Files: comet_bg.png, comet_sprites.png, comet_titel0..3.png, comet.hi

import pbc, time, random, gc, math
from array import array

NAME = 'COMET COMBAT'  # display name; the logo in the title picture is
                                # set with the same name in grafik/comet_grafik.py
HI_FILE = '/comet.hi'

W = 240  # playing field in pixels
H = 262
OY = 18  # the field starts below the status line
FW = W << 8  # positions are kept in 1/256 pixel,
FH = H << 8  # speeds in 1/256 pixel per 1024 ms
ND = 48  # headings of the ship
NR = 24  # rotation steps of a comet
NRF = NR << 8
NP = 44  # particles
KEY = pbc.MAGENTA

RAD = (16, 10, 6)  # comet radius: large, medium, small
KB = (289, 121, 56)  # squared reach for a shot ...
KS = (300, 160, 90)  # ... and for the ship
PTS = (20, 50, 100)
PTX = ('20', '50', '100')
SPD = (20 * 256, 32 * 256, 46 * 256)
# Outline of the three comet shapes: radius in percent at nine angles.
SHAPES = ((100, 80, 96, 72, 94, 100, 76, 92, 84),
          (92, 100, 70, 90, 98, 78, 100, 74, 96),
          (100, 90, 74, 98, 82, 100, 70, 94, 88))
# Ship, nose up: left half, right half, long flame, short flame.
SHIP_PTS = ((0, -9, 0, 4, -6, 7), (0, -9, 6, 7, 0, 4),
            (-3, 5, 0, 14, 3, 5), (-2, 5, 0, 10, 2, 5))

rgb = pbc.rgb
WHITE = pbc.WHITE
CYAN = rgb(90, 235, 255)
GOLD = rgb(255, 206, 80)
DIM = rgb(52, 70, 120)
HB = rgb(8, 10, 28)  # background of status line and panels
RED = rgb(255, 70, 80)
GREEN = rgb(110, 255, 130)
ORANGE = rgb(255, 140, 30)
YELLOW = rgb(255, 240, 120)
SHIP_L = rgb(120, 245, 225)
SHIP_D = rgb(24, 150, 190)
FAR = (rgb(90, 100, 150), rgb(150, 160, 200))
# Comet colours (ice, teal rock, violet rock): body, lit face, rim, crater.
COLS = ((rgb(48, 86, 136), rgb(120, 180, 226), rgb(220, 246, 255), rgb(28, 52, 92)),
        (rgb(38, 94, 96), rgb(104, 176, 160), rgb(206, 250, 232), rgb(20, 58, 62)),
        (rgb(80, 64, 126), rgb(154, 138, 204), rgb(232, 222, 255), rgb(48, 38, 82)))
SHIP_C = (SHIP_L, SHIP_D, WHITE, ORANGE, YELLOW)
JUMP_C = (CYAN, WHITE, rgb(160, 120, 255))
PROBE_C = (rgb(255, 90, 220), GREEN, WHITE, ORANGE)

# Sounds: frequency, milliseconds, ...
S_FIRE = (1500, 16, 1150, 16)
S_HIT = ((150, 40, 105, 70), (210, 35, 150, 50), (300, 28, 230, 32))
S_DIE = (420, 60, 330, 60, 260, 70, 200, 80, 150, 100, 105, 150)
S_JUMP = (500, 25, 800, 25, 1250, 25, 1800, 30)
S_UP = (784, 70, 988, 70, 1175, 70, 1568, 140)
S_PROBE = (660, 50, 440, 50, 660, 50, 440, 50)
S_PSHOT = (880, 22, 620, 26)
S_BOOM = (520, 30, 260, 40, 130, 60, 90, 90)

rb = random.getrandbits
PL = pbc.pressed_left
PR = pbc.pressed_right
PU = pbc.pressed_up
PA = pbc.pressed_a
WL = pbc.was_pressed_left
WR = pbc.was_pressed_right
WU = pbc.was_pressed_up
WD = pbc.was_pressed_down
WC = pbc.was_pressed_center
WA = pbc.was_pressed_a
WB = pbc.was_pressed_b
ticks = time.ticks_ms
tdiff = time.ticks_diff
tone = pbc.tone


# ---- tables and graphics ----------------------------------------------

def load():
    global C, BG, SN, CS, SHIP, ROCK, PROBE, LIFE, poly, fr
    global PX, PY, PVX, PVY, PLF, PC, shots, eshots, pops, rocks, hits
    gc.collect()
    C = pbc.Canvas(W, H)  # the frame that goes to the display
    try:
        BG = pbc.load_image('/comet_bg.png', None)
    except Exception:
        BG = pbc.Canvas(W, H)
    poly = C.poly
    fr = C.fill_rect
    PROBE = []
    LIFE = pbc.Canvas(9, 10, transparent=KEY)
    LIFE.fill(KEY)
    try:
        sh = pbc.load_image('/comet_sprites.png')
        for i in range(4):
            p = pbc.Canvas(20, 16, transparent=KEY)
            p.blit(sh, -i * 20, 0)
            PROBE.append(p)
        LIFE.blit(sh, -80, 0)
        del sh
    except Exception:  # no sheet: plain shapes instead
        p = pbc.Canvas(20, 16, transparent=KEY)
        p.fill(KEY)
        p.ellipse(10, 8, 8, 5, PROBE_C[0], True)
        PROBE = [p] * 4
        LIFE.ellipse(4, 5, 3, 4, SHIP_L, True)
    # All tables are allocated first and filled afterwards, so that the float
    # garbage of the calculation does not scatter them over the heap.
    z6 = bytes(12)
    z18 = bytes(36)
    SN = [0] * ND
    CS = [0] * ND
    SHIP = [[array('h', z6) for _ in range(ND)] for _ in SHIP_PTS]
    # Comets: per size and shape the outline, the lit face (smaller, shifted
    # towards the light at the top left) and two craters for every rotation step.
    ROCK = [[([array('h', z18) for _ in range(NR)], [array('h', z18) for _ in range(NR)],
              array('b', bytes(NR * 4))) for _ in SHAPES] for _ in RAD]
    gc.collect()
    pi2 = math.pi * 2
    sin = math.sin
    cos = math.cos
    for i in range(ND):
        SN[i] = s = int(256 * sin(i * pi2 / ND))
        CS[i] = c = int(256 * cos(i * pi2 / ND))
        for p, l in zip(SHIP_PTS, SHIP):  # the ship in every heading
            a = l[i]
            for k in range(0, 6, 2):
                a[k] = (p[k] * c - p[k + 1] * s + 128) >> 8
                a[k + 1] = (p[k] * s + p[k + 1] * c + 128) >> 8
    for R, row in zip(RAD, ROCK):
        for sh, (o, n, cr) in zip(SHAPES, row):
            for k in range(NR):
                a = o[k]
                b = n[k]
                for j in range(9):
                    t = (j / 9 + k / NR) * pi2
                    x = sin(t) * sh[j] * R / 100
                    y = -cos(t) * sh[j] * R / 100
                    a[j * 2] = round(x)
                    a[j * 2 + 1] = round(y)
                    b[j * 2] = round(x * .62 - R * .2)
                    b[j * 2 + 1] = round(y * .62 - R * .2)
                for j, t, q in ((0, .9, .5), (2, 3.6, .42)):
                    t += k / NR * pi2
                    cr[k * 4 + j] = round(sin(t) * R * q) - 1
                    cr[k * 4 + j + 1] = round(-cos(t) * R * q) - 1
            gc.collect()
    PX = [0] * NP
    PY = [0] * NP
    PVX = [0] * NP
    PVY = [0] * NP
    PLF = [0] * NP
    PC = [0] * NP
    # A shot: x, y, vx, vy, life in ms, x and y in pixels, tail dx, dy.
    shots = [[0] * 9 for _ in range(4)]
    eshots = [[0] * 9 for _ in range(2)]
    pops = [['', 0, 0, 0, 0] for _ in range(4)]  # text, x, y, life, colour
    rocks = []
    hits = []
    gc.collect()


def centre(f, w, s, y, col, bg=None):
    f(s, 120 - w(s) // 2, y, col, bg)


def panel(t, sub='', col=GOLD, y=110, h=52):
    pbc.fill_rect(36, y, 168, h, HB)
    pbc.rect(36, y, 168, h, col)
    pbc.rect(38, y + 2, 164, h - 4, DIM)
    centre(pbc.text18, pbc.text18_width, t, y + 8, col)
    if sub:
        centre(pbc.text12, pbc.text12_width, sub, y + 32, WHITE)


def hud():
    pbc.fill_rect(0, 0, 240, OY, HB)
    pbc.hline(0, OY - 1, 240, DIM)
    pbc.text12('W%d' % wave, 145, 3, WHITE, HB)
    pbc.text12('HI %05d' % hi, 76, 3, GOLD, HB)
    hud_lives()
    pbc.text12('%05d' % score, 25, 3, CYAN, HB)


def hud_lives():
    # The display corners are round (radius 42): keep clear of them.
    pbc.fill_rect(176, 3, 42, 12, HB)
    if lives > 3:
        pbc.show(LIFE, 178, 4)
        pbc.text12('x%d' % lives, 190, 3, WHITE, HB)
    else:
        for i in range(lives):
            pbc.show(LIFE, 178 + i * 11, 4)


def add(pts, txt, x, y, col=GOLD):
    # Points for the player; the number floats up from where it was earned.
    global score, hi, lives, bonus, pn
    score += pts
    pbc.text12('%05d' % score, 25, 3, CYAN, HB)
    if score > hi:
        hi = score
        pbc.text12('HI %05d' % hi, 76, 3, GOLD, HB)
    p = pops[pn]
    pn = (pn + 1) & 3
    p[0] = txt
    y = max(y - 8, 14)
    p[1] = min(max(x - 8, 2), 212) if 44 < y < 200 else min(max(x - 8, 44), 168)
    p[2] = y
    p[3] = 700
    p[4] = col
    if score >= bonus:  # extra ship every 10000 points
        bonus += 10000
        lives += 1
        hud_lives()
        sound(S_UP, 3)
        pbc.led_green(1)
        p = pops[pn]
        pn = (pn + 1) & 3
        p[0] = '1UP'
        p[1] = 108
        p[2] = 40
        p[3] = 1400
        p[4] = GREEN


def sound(s, prio=1):
    global snd, si, sq, st
    if si >= len(snd) or prio >= sq:
        snd = s
        si = 0
        sq = prio
        st = 0


def flush():
    for f in (WL, WR, WU, WD, WC, WA, WB):
        f()


# ---- high score -------------------------------------------------------

def read_hi():
    try:
        with open(HI_FILE) as f:
            return max(0, int(f.read()))
    except Exception:
        return 0


def save_hi():
    try:
        with open(HI_FILE, 'w') as f:
            f.write(str(hi))
    except Exception:
        pass


# ---- things in the field ----------------------------------------------

def spark(x, y, vx, vy, life, col):
    global pi
    i = pi
    pi = (i + 1) % NP
    PX[i] = x
    PY[i] = y
    PVX[i] = vx
    PVY[i] = vy
    PLF[i] = life
    PC[i] = col


def burst(x, y, n, cols, sp, life):
    # n particles fly apart from pixel (x, y).
    x <<= 8
    y <<= 8
    m = len(cols)
    for _ in range(n):
        d = rb(8) % ND
        s = sp * (rb(4) + 3) >> 4
        spark(x, y, SN[d] * s, CS[d] * s, life * (rb(3) + 5) >> 3, cols[rb(8) % m])


def rock(z, x, y, d, sp):
    d %= ND
    sp = sp * (rb(5) + 48) >> 6  # 75 .. 123 percent
    o, n, cr = ROCK[z][rb(8) % 3]
    rv = (rb(8) % 5 + 2) * 200
    if rb(1):
        rv = -rv
    rocks.append([x, y, SN[d] * sp >> 8, -CS[d] * sp >> 8, z, rb(8) % NR << 8, rv,
                  o, n, cr, COLS[rb(8) % 3], RAD[z], d])


def new_wave(sx, sy):
    # Large comets come in from the edges, away from the ship.
    global wave, wtxt
    wave += 1
    wtxt = 'WAVE %d' % wave
    pbc.text12('W%d' % wave, 145, 3, WHITE, HB)
    for _ in range(min(2 + wave, 7)):
        for _ in range(10):
            if rb(1):
                x = rb(16) % FW
                y = rb(1) * (FH - 1)
            else:
                x = rb(1) * (FW - 1)
                y = rb(16) % FH
            if abs((x - sx + FW // 2) % FW - FW // 2) + abs((y - sy + FH // 2) % FH - FH // 2) > 90 << 8:
                break
        rock(0, x, y, rb(8), SPD[0] * min(90 + wave * 10, 200) // 100)
    gc.collect()


def split(r):
    rocks.remove(r)
    z = r[4]
    x = r[0]
    y = r[1]
    c = r[10]
    burst(x >> 8, y >> 8, 11 - z * 3, c[1:3], 70 - z * 12, 520 - z * 90)
    add(PTS[z], PTX[z], x >> 8, y >> 8)
    sound(S_HIT[z], 1)
    if z < 2:
        sp = SPD[z + 1] * min(90 + wave * 10, 200) // 100
        k = rb(2) + 3
        rock(z + 1, x, y, r[12] + k, sp)
        rock(z + 1, x, y, r[12] - k - rb(1), sp)


def drock(r, k, x, y):
    c = r[10]
    o = r[7][k]
    poly(x, y, o, c[0], 1)
    poly(x, y, r[8][k], c[1], 1)
    poly(x, y, o, c[2])
    q = r[11]
    fr(x - (q >> 1), y - (q * 9 >> 4), (q >> 2) + 1, q + 4 >> 3, c[2])  # glint of the ice
    if q > 6:
        q = r[9]
        k <<= 2
        fr(x + q[k], y + q[k + 1], 3, 2, c[3])
        fr(x + q[k + 2], y + q[k + 3], 2, 2, c[3])


def dship(x, y, d, fl):
    if fl:
        poly(x, y, SHIP[fl][d], ORANGE if fl == 2 else YELLOW, 1)
    poly(x, y, SHIP[0][d], SHIP_L, 1)
    poly(x, y, SHIP[1][d], SHIP_D, 1)
    fr(x - (SN[d] >> 8) - 1, y + (CS[d] >> 8) - 1, 2, 2, ORANGE)


def pause():
    # Returns True when the player wants to go back to the title.
    pbc.tone_off()
    panel('PAUSED', 'B: resume    A: title', CYAN)
    flush()
    while True:
        if WB():
            break
        if WA():
            return True
        pbc.delay(20)
    flush()
    return False


def play():
    # One game. Returns 0 = no ships left, -1 = back to the title.
    global lives, si, st
    c = C
    buf = c.buf
    bgb = BG.buf
    pixel = c.pixel
    line = c.line
    blit = c.blit
    text12 = c.text12
    show = pbc.show
    sx = FW >> 1  # ship: position, speed, heading
    sy = FH >> 1
    svx = svy = 0
    sa = d = 0
    dead = 0  # ms until the next ship appears
    inv = 2000  # ms the ship cannot be hurt
    cool = 0  # ms until the next shot
    want = False  # a shot was asked for during the cool-down
    jcd = 0  # ms until the next jump
    jbar = -1
    nw = 1  # ms until the next wave
    banner = 0
    en = 0  # probe: 0 = away, else direction -1 / 1
    ex = ey = evy = 0
    et = 14000 + rb(13)  # ms until the probe comes
    ef = ez = 0
    now = 0
    fc = 0
    t0 = ticks()
    while True:
        t = ticks()
        dt = tdiff(t, t0)
        t0 = t
        if dt > 80:
            dt = 80
        elif dt < 1:
            dt = 1
        now += dt
        fc += 1
        if WB():
            if pause():
                return -1
            t0 = ticks()
            continue
        if si < len(snd) and now >= st:  # next note of the running sound
            tone(snd[si], snd[si + 1])
            st = now + snd[si + 1]
            si += 2

        # ---- ship ----
        fl = 0
        live = False
        spx = sx >> 8
        spy = sy >> 8
        if dead > 0:
            dead -= dt
            if dead <= 0:
                pbc.led_red(0)
                if lives == 0:
                    return 0
                sx = FW >> 1
                sy = FH >> 1
                svx = svy = sa = d = 0
                inv = 2500
                flush()
        else:
            l = WL()  # a short tap turns one step
            r = WR()
            if PL():
                sa -= dt * 9
            elif l:
                sa -= 256
            if PR():
                sa += dt * 9
            elif r:
                sa += 256
            d = (sa >> 8) % ND
            l = WU()
            if PU() or l:
                fl = 2 + (fc & 1)
                svx += SN[d] * 170 * dt >> 10
                svy -= CS[d] * 170 * dt >> 10
                a = svx >> 4
                b = svy >> 4
                if a * a + b * b > 11000000:  # top speed about 205 pixels per second
                    svx -= svx >> 4
                    svy -= svy >> 4
                if fc & 1:  # exhaust
                    spark(sx - SN[d] * 9, sy + CS[d] * 9, svx - SN[d] * (60 + rb(5)) + (rb(5) - 16 << 8),
                          svy + CS[d] * (60 + rb(5)) + (rb(5) - 16 << 8), 260, ORANGE if rb(1) else YELLOW)
            svx -= svx * dt >> 11  # slight drag
            svy -= svy * dt >> 11
            sx = (sx + (svx * dt >> 10)) % FW
            sy = (sy + (svy * dt >> 10)) % FH
            spx = sx >> 8
            spy = sy >> 8
            if cool > 0:
                cool -= dt
            if WA():
                want = True
            if (want or PA()) and cool <= 0:
                for b in shots:
                    if b[4] <= 0:
                        b[0] = sx + SN[d] * 9
                        b[1] = sy - CS[d] * 9
                        b[2] = svx + SN[d] * 235
                        b[3] = svy - CS[d] * 235
                        b[4] = 880
                        b[5] = b[0] >> 8
                        b[6] = b[1] >> 8
                        b[7] = SN[d] * 5 >> 8
                        b[8] = -CS[d] * 5 >> 8
                        cool = 190
                        sound(S_FIRE, 0)
                        break
                want = False
            if jcd > 0:
                jcd -= dt
                WC()
                WD()
            elif WC() or WD():  # emergency jump to a free spot
                burst(spx, spy, 10, JUMP_C, 60, 300)
                for _ in range(8):
                    sx = (rb(16) % (W - 88) + 44) << 8      # not into a hidden corner
                    sy = (rb(16) % (H - 70) + 26) << 8
                    for r in rocks:
                        if abs(r[0] - sx) + abs(r[1] - sy) < 48 << 8:
                            break
                    else:
                        break
                svx = svy = 0
                spx = sx >> 8
                spy = sy >> 8
                burst(spx, spy, 10, JUMP_C, 40, 300)
                sound(S_JUMP, 2)
                jcd = 2500
                if inv < 500:
                    inv = 500
            if inv > 0:
                inv -= dt
            else:
                live = True
        crash = False

        # ---- draw: background, far stars ----
        buf[:] = bgb
        for i in range(10):
            pixel(((i * 97 + 13) - (now >> 7 + (i & 1))) % W, i * 53 % H + 4, FAR[i & 1])

        # ---- comets ----
        for r in rocks:
            x = (r[0] + (r[2] * dt >> 10)) % FW
            y = (r[1] + (r[3] * dt >> 10)) % FH
            r[0] = x
            r[1] = y
            r[5] = k = (r[5] + (r[6] * dt >> 10)) % NRF
            k >>= 8
            x >>= 8
            y >>= 8
            z = r[4]
            q = KB[z]
            for b in shots:
                if b[4] > 0:
                    dx = (b[5] - x + 120) % 240 - 120
                    dy = (b[6] - y + 131) % 262 - 131
                    if dx * dx + dy * dy < q:
                        b[4] = 0
                        hits.append(r)
                        break
            if live:
                dx = (spx - x + 120) % 240 - 120
                dy = (spy - y + 131) % 262 - 131
                if dx * dx + dy * dy < KS[z]:
                    crash = True
            drock(r, k, x, y)
            q = r[11]
            ax = x + W if x < q else x - W if x > W - q else x
            ay = y + H if y < q else y - H if y > H - q else y
            if ax != x:
                drock(r, k, ax, y)
                if ay != y:
                    drock(r, k, ax, ay)
            if ay != y:
                drock(r, k, x, ay)
        if rocks and fc & 1:  # ice dust trails behind the comets
            r = rocks[rb(8) % len(rocks)]
            q = r[11]
            spark(r[0] - (r[2] * q >> 5) + (rb(11) - 1024), r[1] - (r[3] * q >> 5) + (rb(11) - 1024),
                  r[2] >> 2, r[3] >> 2, 420, r[10][1 + rb(1)])
        if hits:
            for r in hits:
                split(r)
            hits.clear()

        # ---- probe ----
        if en:
            ex += en * (44 + wave * 3 << 8) * dt >> 10
            ey = (ey + (evy * dt >> 10)) % FH
            x = ex >> 8
            y = ey >> 8
            ez -= dt
            if ez <= 0:  # change course
                ez = 500 + rb(9)
                evy = (rb(2) - 1) % 3 * 9000 - 9000
            ef -= dt
            if ef <= 0 and live and 8 < x < W - 8:
                ef = max(1500 - wave * 70, 800)
                b = eshots[0] if eshots[0][4] <= 0 else eshots[1]
                if b[4] <= 0:  # aim at the ship, not too exactly
                    j = max(44 - wave * 5, 10)
                    dx = spx - x + rb(8) % j - (j >> 1)
                    dy = spy - y + rb(8) % j - (j >> 1)
                    q = max(abs(dx), abs(dy)) + (min(abs(dx), abs(dy)) >> 1) + 1
                    b[0] = ex
                    b[1] = ey
                    b[2] = dx * 30000 // q
                    b[3] = dy * 30000 // q
                    b[4] = 1900
                    b[5] = x
                    b[6] = y
                    sound(S_PSHOT, 1)
            hit = False
            for b in shots:
                if b[4] > 0 and abs(b[5] - x) < 10 and abs(b[6] - y) < 8:
                    b[4] = 0
                    hit = True
            if live and abs(spx - x) < 13 and abs(spy - y) < 11:
                crash = hit = True
            if hit:
                burst(x, y, 16, PROBE_C, 90, 600)
                sound(S_BOOM, 2)
                add(500, '500', x, y, PROBE_C[0])
            if hit or x < -12 or x > W + 12:
                en = 0
                et = 15000 + rb(13) + rb(12)
                pbc.led_yellow(0)
            else:
                blit(PROBE[now >> 7 & 3], x - 10, y - 8, KEY)
        elif rocks and dead <= 0:
            et -= dt
            if et <= 0:
                en = 1 if rb(1) else -1
                ex = -11 << 8 if en > 0 else W + 11 << 8
                ey = (rb(16) % (H - 60) + 30) << 8
                ef = 900
                ez = 0
                sound(S_PROBE, 2)
                pbc.led_yellow(1)

        # ---- shots ----
        for b in shots:
            l = b[4]
            if l > 0:
                b[4] = l - dt
                x = (b[0] + (b[2] * dt >> 10)) % FW
                y = (b[1] + (b[3] * dt >> 10)) % FH
                b[0] = x
                b[1] = y
                b[5] = x = x >> 8
                b[6] = y = y >> 8
                line(x, y, x - b[7], y - b[8], CYAN)
                fr(x - 1, y - 1, 2, 2, WHITE)
        for b in eshots:
            l = b[4]
            if l > 0:
                b[4] = l - dt
                x = (b[0] + (b[2] * dt >> 10)) % FW
                y = (b[1] + (b[3] * dt >> 10)) % FH
                b[0] = x
                b[1] = y
                x >>= 8
                y >>= 8
                fr(x - 1, y - 2, 3, 5, RED)
                fr(x - 2, y - 1, 5, 3, RED)
                fr(x - 1, y - 1, 3, 3, YELLOW if fc & 2 else WHITE)
                if live and abs(x - spx) < 6 and abs(y - spy) < 6:
                    b[4] = 0
                    crash = True

        # ---- ship ----
        if crash:
            lives -= 1
            hud_lives()
            burst(spx, spy, 26, SHIP_C, 110, 900)
            sound(S_DIE, 4)
            pbc.led_red(1)
            dead = 1900
            svx = svy = 0
        elif dead <= 0 and (inv <= 0 or inv >> 6 & 1):
            dship(spx, spy, d, fl)
            ax = spx + W if spx < 10 else spx - W if spx > W - 10 else spx
            ay = spy + H if spy < 10 else spy - H if spy > H - 10 else spy
            if ax != spx:
                dship(ax, spy, d, fl)
            if ay != spy:
                dship(spx, ay, d, fl)

        # ---- particles, floating numbers, banner ----
        for i in range(NP):
            l = PLF[i]
            if l > 0:
                PLF[i] = l = l - dt
                PX[i] = x = PX[i] + (PVX[i] * dt >> 10)
                PY[i] = y = PY[i] + (PVY[i] * dt >> 10)
                if l > 240:
                    fr(x >> 8, y >> 8, 2, 2, PC[i])
                else:
                    pixel(x >> 8, y >> 8, PC[i])
        for p in pops:
            l = p[3]
            if l > 0:
                p[3] = l - dt
                text12(p[0], p[1], p[2] - (700 - l >> 5), p[4])
                if l <= dt:
                    pbc.led_green(0)
        if banner > 0:
            banner -= dt
            if banner > 250 or fc & 1:
                c.text18(wtxt, 120 - c.text18_width(wtxt) // 2, 96, GOLD)
        show(c, 0, OY)

        # ---- jump meter in the status line, next wave ----
        l = 40 - jcd * 40 // 2500 if jcd > 0 else 40
        if l != jbar:
            jbar = l
            pbc.fill_rect(176, OY - 2, l, 2, CYAN)
            pbc.fill_rect(176 + l, OY - 2, 40 - l, 2, RED)
        if nw > 0:
            nw -= dt
            if nw <= 0:
                new_wave(sx, sy)
                banner = 1500
                t0 = ticks()
        elif not rocks and not en:
            nw = 1400


def game_over(new):
    panel('GAME OVER', 'Score %d' % score, RED, 96, 80)
    for f in (392, 330, 262):
        tone(f, 180)
        pbc.delay(200)
    flush()
    t = 0
    while t < 600 and not (WA() or WB() or WC()):
        if new:  # new high score flashes
            centre(pbc.text12, pbc.text12_width, 'NEW HIGH SCORE!', 154, GOLD if t & 8 else RED)
            pbc.led_green(t & 8)
        elif t == 0:
            centre(pbc.text12, pbc.text12_width, 'Press A', 154, CYAN)
        t += 1
        pbc.delay(30)
    pbc.leds_off()


def title():
    # Returns True to start a game, False to quit.
    try:
        for i in range(4):  # the picture comes in four strips to save memory
            gc.collect()
            pbc.show(pbc.load_image('/comet_titel%d.png' % i, None), 0, i * 70)
    except Exception:  # no picture: the plain name
        pbc.fill(HB)
        centre(pbc.text24, pbc.text24_width, NAME, 40, GOLD)
    gc.collect()
    centre(pbc.text12, pbc.text12_width, 'HIGH SCORE %05d' % hi, 224, GOLD)
    centre(pbc.text12, pbc.text12_width, 'A: start   B: exit', 252, DIM)
    flush()
    t = 0
    while True:
        if t % 16 == 0:
            centre(pbc.text18, pbc.text18_width, 'PRESS A', 196, WHITE if t & 16 else DIM)
        if WA():
            return True
        if WB():
            return False
        t += 1
        pbc.delay(30)


def main():
    global hi, score, lives, wave, bonus, pn, pi, snd, si, sq, st
    hi = read_hi()
    load()
    try:
        while title():
            old = hi
            score = wave = pn = pi = si = sq = st = 0
            snd = ()
            lives = 3
            bonus = 10000
            del rocks[:]
            for b in shots + eshots + pops:
                b[3] = b[4] = 0
            for i in range(NP):
                PLF[i] = 0
            hud()
            r = play()
            pbc.leds_off()
            if hi > old:
                save_hi()
            if r == 0:
                game_over(hi > old)
    finally:
        pbc.tone_off()
        pbc.leds_off()


main()
