# Jump 'n Bump for two PicoBoy Color Plus, in MicroPython.
#
# Two rabbits, one on each device, connected with the link cable (USB-C
# to USB-C with D+, D- and GND connected, VBUS not). Jump on the other
# rabbit's head to score; the first with 25 hits wins.
#
# Left/right: run.  Up, A or B: jump.  B on the title and after a match.
# Without a second PicoBoy you can hop around alone.
#
# Each device moves its own rabbit and sends where it is about 30 times
# a second (module link). A rabbit that is jumped on decides so itself
# and counts its deaths; the other device sees the counter go up, lets
# its rabbit bounce and takes the hit as its point.
#
# Graphics, level and movement are those of the original Jump 'n Bump
# (C) 1998 Brainchild Design, http://brainchilddesign.com/ -- ported from
# the GPL source (main.c). This file and jumpnbump_*.{bin,png} are
# therefore under the GNU General Public License, version 2 or later.
#
# Files: jumpnbump_titel.png, jumpnbump_daten.bin
import gc
import random
import time
import deflate
import micropython
import pbc
import link

END_SCORE = 25
VIEW_W, VIEW_H = 240, 256
LEVEL_W = 352
TICK_MS = 16                 # the original runs at 60 steps a second
MAX_TICKS = 5                # steps per picture at most (slow pictures slow the game)

# the level: 0 air, 1 solid, 2 water, 3 ice, 4 spring (levelmap.txt, plus the floor row)
BAN = bytes(int(c) for c in (
    '1110000000000000000000'
    '1000000000001000011000'
    '1000111100001100000000'
    '1000000000011110000011'
    '1100000000111000000001'
    '1110001111110000000001'
    '1000000000000011110001'
    '1000000000000000000011'
    '1110011100000000000111'
    '1000000000003100000001'
    '1000000000031110000001'
    '1011110000311111111001'
    '1000000000000000000001'
    '1100000000000000000011'
    '2222222214000001333111'
    '1111111111111111111111'
    '1111111111111111111111'))

# rabbit animations: stand, run, jump, fall, into water, swim, die
# (number of pictures, restart picture, then picture and steps for each)
ANIM = ((1, 0, 0, 0x7fff),
        (4, 0, 0, 4, 1, 4, 2, 4, 3, 4),
        (1, 0, 4, 0x7fff),
        (4, 2, 5, 8, 6, 10, 7, 3, 6, 3),
        (1, 0, 6, 0x7fff),
        (2, 1, 5, 8, 4, 0x7fff),
        (1, 0, 8, 5))

SPR_OBJECTS = 36             # first object sprite (spring 0-5, fur 44.., flesh 76-79)
SPR_DIGITS = 116

rgb = pbc.rgb
WHITE = pbc.WHITE
BAR = rgb(96, 96, 96)
BROWN = rgb(214, 150, 90)
YELLOW = rgb(255, 222, 60)

ticks = time.ticks_ms
diff = time.ticks_diff


# ---- title --------------------------------------------------------------

def ctext(fn, wfn, s, y, color, bg=None):
    fn(s, (240 - wfn(s)) // 2, y, color, bg)


def show_title():
    img = pbc.load_image('jumpnbump_titel.png', None)
    pbc.show(img, 0, 0)
    img = None
    gc.collect()
    pbc.fill_rect(30, 196, 180, 50, pbc.BLACK)
    ctext(pbc.text12, pbc.text12_width, '2 players, link cable', 202, WHITE)
    while pbc.was_pressed_b() or pbc.was_pressed_a():
        pass
    t0 = ticks()
    shown = None
    while not pbc.was_pressed_b():
        on = (diff(ticks(), t0) // 450) & 1 == 0
        if on != shown:
            shown = on
            ctext(pbc.text18, pbc.text18_width, 'Press B', 220, WHITE if on else pbc.BLACK, pbc.BLACK)
        time.sleep_ms(15)


show_title()
pbc.fill(pbc.BLACK)
ctext(pbc.text12, pbc.text12_width, 'Loading...', 130, WHITE)
gc.collect()

# ---- data ---------------------------------------------------------------

frame = pbc.Canvas(VIEW_W, VIEW_H)       # the picture is put together here
fb = frame.buf
pal = bytearray(512)
level = bytearray(LEVEL_W * 256)
mask = bytearray(44 * 256)
with open('jumpnbump_daten.bin', 'rb') as f:
    head = f.read(8)
    if head[:4] != b'JNB1':
        raise ValueError('jumpnbump_daten.bin')
    n_spr = head[4] | head[5] << 8
    tab = bytearray(n_spr * 8)
    pix = bytearray(head[6] | head[7] << 8)
    d = deflate.DeflateIO(f, deflate.ZLIB)
    for buf in (pal, level, mask, tab, pix):
        d.readinto(buf)
    d = None
hud = pbc.Canvas(200, 24)                # the score bar, between the round corners
gc.collect()


@micropython.viper
def draw_level(fb: ptr16, lv: ptr8, pal: ptr16, camx: int):
    # the visible 240x256 of the level picture, palette index -> colour
    i = 0
    s = camx
    end = 240 * 256
    while i < end:
        e = i + 240
        while i < e:
            fb[i] = pal[lv[s]]
            fb[i + 1] = pal[lv[s + 1]]
            fb[i + 2] = pal[lv[s + 2]]
            fb[i + 3] = pal[lv[s + 3]]
            fb[i + 4] = pal[lv[s + 4]]
            fb[i + 5] = pal[lv[s + 5]]
            fb[i + 6] = pal[lv[s + 6]]
            fb[i + 7] = pal[lv[s + 7]]
            i += 8
            s += 8
        s += 112


@micropython.viper
def draw_sprite(fb: ptr16, pal: ptr16, mask: ptr8, tab: ptr8, pix: ptr8,
                n: int, x: int, y: int, camx: int):
    # like put_pob() of the original: not where the foreground mask is set
    t = n * 8
    w = int(tab[t])
    h = int(tab[t + 1])
    hx = int(tab[t + 2])
    hy = int(tab[t + 3])
    if hx > 127:
        hx -= 256
    if hy > 127:
        hy -= 256
    src = int(tab[t + 4]) | (int(tab[t + 5]) << 8)
    x0 = x - hx
    y0 = y - hy
    for row in range(h):
        py = y0 + row
        if py < 0 or py >= 256:
            src += w
            continue
        m = py * 44
        o = py * 240 - camx
        for col in range(w):
            c = int(pix[src])
            src += 1
            if c:
                px = x0 + col
                dx = px - camx
                if 0 <= dx < 240 and not (int(mask[m + (px >> 3)]) & (0x80 >> (px & 7))):
                    fb[o + px] = pal[c]


# ---- the rabbit of this device --------------------------------------------

me = 0                       # 0 the white rabbit, 1 the brown one
px = py = 0                  # position, 16.16 fixed point like the original
xa = ya = 0                  # speed
direction = 0                # 0 right, 1 left
jump_ready = 1
jump_abort = 0
in_water = 0
anim = frm = frm_tick = 0
image = 0
dead = False
deaths = 0
rnd_no = 0                   # number of the match
sound = 0                    # what happened in this step: 1 jump, 2 spring, 4 splash

# the other rabbit, as last heard
o_on = False
o_x = o_y = 0                # pixels
o_xa = o_ya = 0
o_image = 0
o_deaths = 0
o_round = 0

spring_t = 0                 # steps the spring animation still runs
parts = []                   # gore: [x, y, xa, ya, sprite, steps left]


def ban(x, y):
    tx = x >> 4
    ty = y >> 4
    if ty < 0:
        return 0
    if ty > 16:
        ty = 16
    if tx < 0:
        tx = 0
    elif tx > 21:
        tx = 21
    return BAN[ty * 22 + tx]


def set_anim(a):
    global anim, frm, frm_tick, image
    anim = a
    frm = 0
    frm_tick = 0
    image = ANIM[a][2] + direction * 9


def place():
    """A random place to stand, not next to the other rabbit."""
    global px, py, xa, ya, direction, jump_ready, in_water, dead
    while True:
        tx = random.getrandbits(8) % 22
        ty = random.getrandbits(8) % 16
        if BAN[ty * 22 + tx] == 0 and BAN[ty * 22 + 22 + tx] in (1, 3):
            if o_on and abs((tx << 4) - o_x) < 32 and abs((ty << 4) - o_y) < 32:
                continue
            break
    px = tx << 20
    py = ty << 20
    xa = ya = 0
    direction = 0
    jump_ready = 1
    in_water = 0
    dead = False
    set_anim(0)


def run(left):
    global xa, direction
    s1 = px >> 16
    s2 = py >> 16
    below_l = ban(s1, s2 + 16)
    below = ban(s1 + 8, s2 + 16)
    below_r = ban(s1 + 15, s2 + 16)
    v = -xa if left else xa              # speed in the wanted direction
    if below == 3 or (below_l != 1 and below_r == 3) or (below_l == 3 and below_r != 1):
        v += 1024 if v < 0 else 768      # ice
    elif v < 0:
        v += 16384
    else:
        v += 12288
    if v > 98304:
        v = 98304
    xa = -v if left else v
    direction = 1 if left else 0
    if anim == 0:
        set_anim(1)


def step(k_left, k_right, k_up):
    """One step (1/60 s) of this device's rabbit: steer_players() of the original."""
    global px, py, xa, ya, jump_ready, jump_abort, in_water, frm, frm_tick, image, sound, spring_t
    if not dead:
        if k_left and k_right:
            run(direction == 0)
        elif k_left:
            run(True)
        elif k_right:
            run(False)
        else:
            s1 = px >> 16
            s2 = py >> 16
            below_l = ban(s1, s2 + 16)
            below = ban(s1 + 8, s2 + 16)
            below_r = ban(s1 + 15, s2 + 16)
            if (below == 1 or below == 4 or
                    ((below_l == 1 or below_l == 4) and below_r != 3) or
                    (below_l != 3 and (below_r == 1 or below_r == 4))):
                if xa < 0:
                    xa += 16384
                    if xa > 0:
                        xa = 0
                else:
                    xa -= 16384
                    if xa < 0:
                        xa = 0
            if anim == 1:
                set_anim(0)

        if jump_ready and k_up:
            s1 = px >> 16
            s2 = py >> 16
            if s2 < -16:
                s2 = -16
            a = ban(s1, s2 + 16)
            b = ban(s1 + 15, s2 + 16)
            if a == 1 or a == 3 or b == 1 or b == 3:
                ya = -280000
                set_anim(2)
                jump_ready = 0
                jump_abort = 1
                sound |= 1
            if ((ban(s1, s2 + 7) == 0 or ban(s1 + 15, s2 + 7) == 0) and
                    (ban(s1, s2 + 8) == 2 or ban(s1 + 15, s2 + 8) == 2)):
                ya = -196608
                in_water = 0
                set_anim(2)
                jump_ready = 0
                jump_abort = 1
                sound |= 1
        if not k_up:
            jump_ready = 1
            if in_water == 0 and ya < 0 and jump_abort:
                ya += 32768
                if ya > 0:
                    ya = 0

        px += xa
        if px < 0:
            px = 0
            xa = 0
        if (px >> 16) + 15 > 351:
            px = 336 << 16
            xa = 0
        s2 = py >> 16 if py > 0 else 0
        s1 = px >> 16
        a = ban(s1, s2)
        b = ban(s1, s2 + 15)
        if a == 1 or a == 3 or a == 4 or b == 1 or b == 3 or b == 4:
            px = ((s1 + 16) & 0xfff0) << 16
            xa = 0
        s1 = px >> 16
        a = ban(s1 + 15, s2)
        b = ban(s1 + 15, s2 + 15)
        if a == 1 or a == 3 or a == 4 or b == 1 or b == 3 or b == 4:
            px = (((s1 + 16) & 0xfff0) - 16) << 16
            xa = 0

        py += ya
        s1 = px >> 16
        s2 = py >> 16
        if s2 < 0:
            s2 = 0
        a = ban(s1, s2 + 15)
        b = ban(s1 + 15, s2 + 15)
        if ban(s1 + 8, s2 + 15) == 4 or (a == 4 and b != 1) or (a != 1 and b == 4):
            py = ((py >> 16) & 0xfff0) << 16
            ya = -400000
            set_anim(2)
            jump_ready = 0
            jump_abort = 0
            spring_t = 18
            sound |= 2

        s1 = px >> 16
        s2 = py >> 16
        if s2 < 0:
            s2 = 0
        a = ban(s1, s2)
        b = ban(s1 + 15, s2)
        if a == 1 or a == 3 or a == 4 or b == 1 or b == 3 or b == 4:
            py = ((s2 + 16) & 0xfff0) << 16
            ya = 0
            set_anim(0)

        s1 = px >> 16
        s2 = py >> 16
        if s2 < 0:
            s2 = 0
        a = ban(s1, s2 + 15)
        b = ban(s1 + 15, s2 + 15)
        if ban(s1 + 8, s2 + 8) == 2:
            if in_water == 0:
                in_water = 1
                set_anim(4)
                if ya >= 32768:
                    sound |= 4
            ya -= 1536
            if ya < 0 and anim != 5:
                set_anim(5)
            if ya < -65536:
                ya = -65536
            if ya > 65535:
                ya = 65535
            if a == 1 or a == 3 or b == 1 or b == 3:
                py = (((s2 + 16) & 0xfff0) - 16) << 16
                ya = 0
        elif a == 1 or a == 3 or a == 4 or b == 1 or b == 3 or b == 4:
            in_water = 0
            py = (((s2 + 16) & 0xfff0) - 16) << 16
            ya = 0
            if anim != 0 and anim != 1:
                set_anim(0)
        else:
            if in_water == 0:
                ya += 12288
                if ya > 327680:
                    ya = 327680
            else:
                py = (py & ~0xffff) + 0x10000
                ya = 0
            in_water = 0
        if ya > 36864 and anim != 3 and in_water == 0:
            set_anim(3)

    frm_tick += 1
    a = ANIM[anim]
    if frm_tick >= a[frm * 2 + 3]:
        frm += 1
        if frm >= a[0]:
            if anim != 6:
                frm = a[1]
            else:
                place()                  # dead: back in at another place
                return
        frm_tick = 0
    image = a[frm * 2 + 2] + direction * 9


def gore(x, y, who):
    """Fur and flesh fly from pixel (x, y)."""
    del parts[:]
    for i in range(14):
        if i < 5:
            s = SPR_OBJECTS + 44 + who * 8 + (i & 7)
        else:
            s = SPR_OBJECTS + 76 + (i & 3)
        parts.append([(x + 6 + random.getrandbits(2)) << 16, (y + 6 + random.getrandbits(2)) << 16,
                      (random.getrandbits(16) - 32768) * 3, (random.getrandbits(16) - 32768) * 3,
                      s, 150 + random.getrandbits(6)])


def step_parts(n):
    """Moves the gore n steps (simplified from update_objects())."""
    i = 0
    while i < len(parts):
        p = parts[i]
        p[5] -= n
        if p[5] <= 0:
            parts.pop(i)
            continue
        i += 1
        for _ in range(n):
            x = p[0] + p[2]
            y = p[1] + p[3]
            sx = x >> 16
            sy = y >> 16
            if sx < 2 or sx > 349:
                p[2] = -p[2] >> 1
                x = p[0]
            b = ban(sx, sy) if sy >= 0 else 0
            if b == 1 or b == 3 or b == 4:
                if p[3] > 0:             # lands: slide to a halt
                    p[3] = -p[3] >> 2
                    p[2] = p[2] * 3 >> 2
                    if p[3] > -16384:
                        p[2] = p[3] = 0
                else:
                    p[3] = -p[3] >> 1
                y = p[1]
            elif b == 2:                 # sinks slowly
                p[2] = p[2] * 15 >> 4
                p[3] = 8192
            else:
                p[3] += 3072
                if p[3] > 327680:
                    p[3] = 327680
            p[0] = x
            p[1] = y


def die():
    global dead, deaths
    dead = True
    deaths = (deaths + 1) & 255
    set_anim(6)
    gore(px >> 16, py >> 16, me)
    pbc.tone(140, 220)


def meet():
    """This rabbit and the other one: collision_check() of the original,
    the half that concerns this device's rabbit."""
    global px, xa, ya
    if dead or not o_on or o_image % 9 == 8:
        return
    x = px >> 16
    y = py >> 16
    dx = x - o_x
    dy = y - o_y
    if dx <= -12 or dx >= 12 or dy <= -12 or dy >= 12:
        return
    if dy > 5 or dy < -5:
        if dy > 0:                       # the other one is above
            if o_ya >= 0:
                die()
            elif ya < 0:
                ya = 0
        # this one is above and falling: the other device decides that it
        # is hit, and bounce() follows when its counter has gone up
        return
    if dx < 0:
        if xa > 0:
            px = (o_x - 12) << 16
        elif o_xa >= 0:
            px -= xa
        xa = o_xa
        if xa > 0:
            xa = -xa
    else:
        if xa < 0:
            px = (o_x + 12) << 16
        elif o_xa <= 0:
            px -= xa
        xa = o_xa
        if xa < 0:
            xa = -xa


def stomped(was_y):
    """The other rabbit's place has just come in. Its news arrive only 30
    times a second, so it may fall past this rabbit's head between two of
    them: hit as well if it was above before and has come down to here."""
    if dead or o_image % 9 == 8 or o_ya < 0:
        return
    x = px >> 16
    y = py >> 16
    if -12 < x - o_x < 12 and was_y < y - 5 and o_y > y - 12 and was_y > y - 60:
        die()


def bounce():
    """This rabbit has just jumped on the other one."""
    global ya, jump_abort
    if not dead:
        ya = -ya
        if ya > -262144:
            ya = -262144
        jump_abort = 1


# ---- the score bar ------------------------------------------------------------

hud_now = None


def draw_hud(text=None):
    """Bar below the picture: white rabbit's hits left, brown rabbit's right."""
    global hud_now
    mine = o_deaths if o_on and o_round == rnd_no else 0
    a, b = (mine, deaths) if me == 0 else (deaths, mine)
    if text is None and not o_on:
        text = 'no 2nd PicoBoy'
    want = (a, b, me, text)
    if want == hud_now:
        return
    hud_now = want
    hud.fill(BAR)
    if text:
        hud.text12(text, (200 - pbc.text12_width(text)) // 2, 6, WHITE)
    else:
        hud.text18('%d' % a, 40, 3, WHITE)
        s = '%d' % b
        hud.text18(s, 160 - pbc.text18_width(s), 3, BROWN)
        s = 'YOU' if me == 0 else ''
        hud.text12(s, 6, 6, YELLOW)
        if me == 1:
            hud.text12('YOU', 168, 6, YELLOW)
    pbc.show(hud, 20, 256)


def new_round(n):
    global rnd_no, deaths
    rnd_no = n
    deaths = 0
    del parts[:]
    place()


# ---- main loop ------------------------------------------------------------------

def banner(lines):
    y = 104
    pbc.fill_rect(30, y - 8, 180, 22 * len(lines) + 14, pbc.BLACK)
    for s, c in lines:
        ctext(pbc.text18, pbc.text18_width, s, y, c)
        y += 22


def play():
    global me, o_on, o_x, o_y, o_xa, o_ya, o_image, o_deaths, o_round, sound, spring_t
    pbc.fill_rect(0, 256, 240, 24, BAR)
    place()
    link.start()
    t_step = ticks()
    seen_deaths = 0
    over = False
    t_over = 0
    while True:
        # ---- the other rabbit
        if link.connected():
            if not o_on:
                o_on = True
                me = 0 if link.first() else 1
                new_round(rnd_no)
                seen_deaths = None
                over = False
            got = link.get()
            if got is not None and len(got) == 7:
                was = o_x, o_y
                o_round, o_x, o_y, o_image, o_xa, o_ya, o_deaths = got
                o_xa <<= 10
                o_ya <<= 10
                if o_round > rnd_no:                 # the other one started a new match
                    new_round(o_round)
                    seen_deaths = o_deaths
                    over = False
                elif o_round < rnd_no:
                    seen_deaths = None               # it has not followed yet
                elif seen_deaths is None:
                    seen_deaths = o_deaths
                elif o_deaths != seen_deaths:        # it was hit: our point
                    seen_deaths = o_deaths
                    gore(was[0], was[1], 1 - me)
                    bounce()
                    pbc.tone(140, 220)
                else:
                    stomped(was[1])
        elif o_on:
            o_on = False
            over = False
            new_round(rnd_no + 1)
        link.send((rnd_no, px >> 16, py >> 16, image, xa >> 10, ya >> 10, deaths))

        # ---- this rabbit
        mine = o_deaths if o_on and o_round == rnd_no else 0
        if o_on and not over and (mine >= END_SCORE or deaths >= END_SCORE):
            over = True
            won = mine >= END_SCORE
            draw_hud()
            banner((('YOU WIN!' if won else 'YOU LOSE', YELLOW if won else WHITE),
                    ('Press B', WHITE)))
            t_over = ticks()
        if over:
            if diff(ticks(), t_over) < 1500:         # B is also the jump button: not at once
                pbc.was_pressed_b()
            elif pbc.was_pressed_b():
                new_round(max(rnd_no, o_round) + 1)
                over = False
            else:
                time.sleep_ms(20)
                t_step = ticks()
                continue

        now = ticks()
        n = diff(now, t_step) // TICK_MS
        if n > MAX_TICKS:
            n = MAX_TICKS
            t_step = now
        else:
            t_step = time.ticks_add(t_step, n * TICK_MS)
        if n:
            k_left = pbc.pressed_left()
            k_right = pbc.pressed_right()
            k_up = pbc.pressed_up() or pbc.pressed_a() or pbc.pressed_b()
            sound = 0
            for _ in range(n):
                step(k_left, k_right, k_up)
                meet()
            if spring_t:
                spring_t = max(0, spring_t - n)
            if parts:
                step_parts(n)
            if sound & 2:
                pbc.tone(880, 90)
            elif sound & 1:
                pbc.tone(520, 35)
            elif sound & 4:
                pbc.tone(260, 60)

        # ---- the picture
        x = px >> 16
        camx = x + 8 - VIEW_W // 2
        if camx < 0:
            camx = 0
        elif camx > LEVEL_W - VIEW_W:
            camx = LEVEL_W - VIEW_W
        draw_level(fb, level, pal, camx)
        draw_sprite(fb, pal, mask, tab, pix,
                    SPR_OBJECTS + (5 if not spring_t else 5 - spring_t // 3 if spring_t < 18 else 0),
                    144, 224, camx)
        for p in parts:
            draw_sprite(fb, pal, mask, tab, pix, p[4], p[0] >> 16, p[1] >> 16, camx)
        if o_on and o_round == rnd_no:
            draw_sprite(fb, pal, mask, tab, pix, o_image + (1 - me) * 18, o_x, o_y, camx)
        draw_sprite(fb, pal, mask, tab, pix, image + me * 18, x, py >> 16, camx)
        pbc.show(frame, 0, 0)
        draw_hud()


try:
    play()
finally:
    link.stop()
    pbc.tone_off()
