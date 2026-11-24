# Tabman for the PicoBoy Color Plus (MicroPython)
#
# Maze game on a circuit board. The robot Tabman collects all data dots while
# three bugs (beetle, spider, fly) hunt it. A power chip makes the bugs
# catchable for a short time.
#
# Joystick = steer (a direction is remembered until the next junction),
# B = pause, on the title screen A = start and B = quit.
#
# Files: tabman_tiles.png, tabman_sprites.png, tabman_titel0..3.png, tabman.hi

import pbc, time, random, gc

# Left half of each map (8 columns of 16 rows), the right half is mirrored.
# '#' trace, '.' dot, 'o' power chip, '-' gate, 'H' bug house, 'P' start.
# The square next to each lower corner must be '#': the border trace runs
# through it in a wide curve, because the display has round corners (radius 42).
MAPS = (
    "########" "#o.....#" "#.##.#.#" "#....#.." "#.##.##." "#......." "##.#.##-" "#..#.#HH"
    "#.##.###" "#......P" "#.#.##.#" "#.#....#" "#.#.##.." "#o..#..#" "###...##" "########",

    "########" "#o......" "#.#####." "#......." "#.##.###" "#......." "#.##.##-" "#.#..#HH"
    "#.#.####" "#......P" "#.#.##.#" "#...#..." "#.#.#.##" "#o....##" "#####..." "########",

    "########" "#o..#..." "#.#.#.#." "#.#...#." "#.###.#." "#......." "#.#.###-" "#.#..#HH"
    "#.##.###" "#......P" "###.##.#" "#.....o#" "#.##.#.#" "#....#.#" "######.." "########",

    "########" "#......." "#.##.##." "#.#o..#." "#.#.#.#." "#......." "#.#.###-" "#.#..#HH"
    "#.##.###" "#......P" "#.#.#.##" "#.#.#..." "#.#.###." "#..o###." "###....." "########",

    "########" "#...#..." "#.#.#.##" "#.#o...." "#.#.###." "#......." "###.###-" "#....#HH"
    "#.##.###" "#......P" "#.#.##.#" "#o#....." "#.#.##.#" "#...#..." "###...##" "########",
)

OY = 24                         # the maze starts below the status line
KEY = pbc.MAGENTA               # transparent colour of the sprites
DX = (1, -1, 0, 0)              # directions: right, left, up, down
DY = (0, 0, -1, 1)
REV = (1, 0, 3, 2)
PR = (pbc.pressed_right, pbc.pressed_left, pbc.pressed_up, pbc.pressed_down)
WP = (pbc.was_pressed_right, pbc.was_pressed_left, pbc.was_pressed_up, pbc.was_pressed_down)

WHITE = pbc.WHITE
CYAN = pbc.rgb(70, 232, 255)
GOLD = pbc.rgb(255, 204, 70)
DIM = pbc.rgb(40, 96, 84)
HB = pbc.rgb(4, 22, 16)         # background of status line and panels
HI_FILE = '/tabman.hi'


class Actor:
    def __init__(s, row, hx=112):
        s.row = row             # row in the sprite sheet
        s.hx = hx               # place in the house
        s.x = s.y = 0           # position in the maze, pixels
        s.lx = s.ly = -99       # where it was drawn last
        s.d = -1                # direction of travel, -1 = standing
        s.f = 3                 # direction it looks at
        s.acc = 0               # movement left over from the last frame
        s.st = 2                # bugs: 0 waiting in the house, 1 leaving, 2 roaming
        s.t = 0                 # bugs: time to leave the house
        s.sc = False            # bugs: catchable
        s.jx = 0                # shiver offset
        s.img = None


# ---- graphics ---------------------------------------------------------

def cut(sheet, col, row, key):
    c = pbc.Canvas(16, 16, transparent=key)
    c.blit(sheet, -col * 16, -row * 16)
    return c


def load():
    global maze, scr, tc, tsheet, S, grid, ex, pl, bugs, actors
    gc.collect()
    maze = pbc.Canvas(240, 256)             # the board without the figures
    scr = pbc.Canvas(26, 26)                # one figure with its surroundings
    tc = pbc.Canvas(16, 16)                 # one tile
    tsheet = pbc.load_image('/tabman_tiles.png', None)
    sh = pbc.load_image('/tabman_sprites.png')
    S = [[cut(sh, c, r, KEY) for c in range(13 if r == 0 else 12)] for r in range(4)]
    del sh
    gc.collect()
    grid = bytearray(240)                   # 0 free, 1 trace, 2 dot, 3 chip, 4 gate, 5 house, 6 corner
    ex = bytearray(240)                     # open directions per square, one bit each
    pl = Actor(0)
    bugs = (Actor(1), Actor(2, 96), Actor(3, 128))
    actors = bugs + (pl,)


def tile(i, n):
    # Paint tile picture n onto square i of the board; tc keeps the picture.
    tc.blit(tsheet, -n * 16, -theme * 16)
    maze.blit(tc, i % 15 * 16, i // 15 * 16)


def build(level):
    global dots, theme, chips
    m = MAPS[level % len(MAPS)]
    theme = level % 4
    dots = 0
    chips = []
    for y in range(16):
        for x in range(15):
            c = m[y * 8 + (x if x < 8 else 14 - x)]
            grid[y * 15 + x] = max(0, ' #.o-H'.find(c))
    grid[211] = grid[223] = 6               # inside the rounded lower corners: no trace of its own
    for i in range(240):
        g = grid[i]
        x = i % 15
        y = i // 15
        b = e = 0
        for d in range(4):
            nx = x + DX[d]
            ny = y + DY[d]
            if 0 <= nx < 15 and 0 <= ny < 16:
                n = grid[ny * 15 + nx]
                if n == 1 or n == 4:
                    b |= (2, 8, 1, 4)[d]    # tile sheet: bit 0 up, 1 right, 2 down, 3 left
                elif n < 4:
                    e |= 1 << d
        ex[i] = e
        if g == 1:
            tile(i, b)
        else:
            tile(i, (16, 0, 17, 18, 20, 21, 16)[g])
            if g == 2 or g == 3:
                dots += 1
                if g == 3:
                    chips.append(i)
    for k in range(6):                      # the border follows the round display corners
        i = (195, 210, 225, 211, 226, 227)[k]
        tile(i, 22 + k)
        tile(i + 14 - 2 * (i % 15), 28 + k)


def patch(x, y):
    # Redraw the 26 x 26 area around a figure: board first, then every figure in reach.
    ox = min(max(x - 5, 0), 214)
    oy = min(max(y - 5, 0), 230)
    scr.blit(maze, -ox, -oy)
    for a in actors:
        ax = a.x + a.jx - ox
        ay = a.y - oy
        if -16 < ax < 26 and -16 < ay < 26:
            scr.blit(a.img, ax, ay, KEY)
    pbc.show(scr, ox, oy + OY)


def render():
    for a in actors:
        x = a.x
        y = a.y
        if abs(x - a.lx) > 4 or abs(y - a.ly) > 4:
            patch(a.lx, a.ly)               # it jumped: clean the old place as well
        patch(x, y)
        a.lx = x
        a.ly = y


def refresh():
    pbc.show(maze, 0, OY)
    render()


def centre(f, w, s, y, col):
    f(s, 120 - w(s) // 2, y, col)


def panel(t, sub='', col=GOLD, y=118, h=52):
    pbc.fill_rect(36, y, 168, h, HB)
    pbc.rect(36, y, 168, h, col)
    pbc.rect(38, y + 2, 164, h - 4, DIM)
    centre(pbc.text18, pbc.text18_width, t, y + 8, col)
    if sub:
        centre(pbc.text12, pbc.text12_width, sub, y + 32, WHITE)


def hud():
    pbc.fill_rect(0, 0, 240, OY, HB)
    pbc.hline(0, OY - 1, 240, DIM)
    pbc.text12('L%d' % (level + 1), 187, 8, WHITE, HB)
    hud_lives()
    hud_score(True)


def hud_lives():
    pbc.fill_rect(138, 9, 44, 10, HB)
    for i in range(min(lives, 4)):
        pbc.show(S[0][12], 138 + i * 11, 9)


def hud_score(full=False):
    global hi, lives, bonus
    pbc.text12('%05d' % score, 20, 8, CYAN, HB)
    if score > hi:
        hi = score
        full = True
    if full:
        pbc.text12('HI %05d' % hi, 68, 8, GOLD, HB)
    if score >= bonus:                      # extra robot every 10000 points
        bonus += 10000
        lives += 1
        hud_lives()
        pbc.tone(1568, 150)


def flush():
    for f in WP:
        f()
    pbc.was_pressed_a()
    pbc.was_pressed_b()
    pbc.was_pressed_center()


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


# ---- game rules -------------------------------------------------------

def place():
    # Everyone back to the start squares.
    global want
    want = -1
    pl.x = 112
    pl.y = 144
    pl.d = -1
    pl.f = 3
    pl.acc = 0
    for i in range(3):
        b = bugs[i]
        b.x = b.hx
        b.y = 112
        b.d = 3
        b.st = 0
        b.sc = False
        b.jx = 0
        b.acc = 0
        b.t = now + 500 + i * max(900, 2600 - level * 150)
    frames()


def frames():
    # Pick the picture of every figure for this frame.
    f = now >> 7 & 1
    pl.img = S[0][pl.f * 2 + (f if pl.d >= 0 else 0)]
    late = pw_end - now < 1200 and now // 150 & 1
    for b in bugs:
        if b.sc:
            b.img = S[b.row][(10 if late else 8) + f]
            b.jx = (now >> 5 & 1) * 2 - 1
        else:
            b.img = S[b.row][b.d * 2 + f]
            b.jx = 0


def eat(i, g):
    global score, dots, pw_end, chain
    grid[i] = 0
    dots -= 1
    tile(i, 16)
    if g == 2:
        score += 10
        pbc.tone(990 if dots & 1 else 1320, 10)
    else:
        score += 50
        pw_end = now + max(2000, 5000 - level * 300)
        chain = 0
        pbc.led_yellow(1)
        pbc.tone(440, 60)
        for b in bugs:
            if b.st:
                b.sc = True
                if b.st == 2:
                    b.d = REV[b.d]
    hud_score()


def step_player():
    p = pl
    d = p.d
    if not (p.x | p.y) & 15:                # on a square: eat, turn or stop
        i = (p.y >> 4) * 15 + (p.x >> 4)
        g = grid[i]
        if g > 1:
            eat(i, g)
        m = ex[i]
        if want >= 0 and m >> want & 1:
            d = want
        elif d >= 0 and not m >> d & 1:
            d = -1
    elif d >= 0 and want == REV[d]:                    # turning back works anywhere
        d = want
    p.d = d
    if d >= 0:
        p.f = d
        p.x += DX[d]
        p.y += DY[d]


def step_bug(b):
    st = b.st
    x = b.x
    y = b.y
    if st == 0:
        if now >= b.t:
            b.st = 1
        return
    if st == 1:                             # to the middle of the house, then up through the gate
        if x < 112:
            b.x = x + 1
            b.d = 0
        elif x > 112:
            b.x = x - 1
            b.d = 1
        elif y > 80:
            b.y = y - 1
            b.d = 2
        else:
            b.st = 2
            b.d = random.getrandbits(1)
        return
    if not (x | y) & 15:
        tx = x >> 4
        ty = y >> 4
        m = ex[ty * 15 + tx]
        o = m & ~(1 << REV[b.d]) or m       # never turn back, except in a dead end
        d = b.d
        if b.sc or random.getrandbits(8) < b.row * b.row * 20:
            # scared, or in the mood to wander: beetle seldom, spider sometimes, fly mostly
            while True:
                d = random.getrandbits(2)
                if o >> d & 1:
                    break
        else:
            gx = pl.x + 8 >> 4
            gy = pl.y + 8 >> 4
            if b.row == 2:                  # the spider aims ahead of the robot
                gx += DX[pl.f] * 3
                gy += DY[pl.f] * 3
            best = 9999
            for k in range(4):
                if o >> k & 1:
                    ax = tx + DX[k] - gx
                    ay = ty + DY[k] - gy
                    q = ax * ax + ay * ay
                    if q < best:
                        best = q
                        d = k
        b.d = d
    b.x += DX[b.d]
    b.y += DY[b.d]


def catch(b):
    global score, chain
    pts = 200 << chain
    if chain < 2:
        chain += 1
    score += pts
    x = b.x
    y = b.y
    b.x = b.hx
    b.y = 112
    b.d = 3
    b.st = 0
    b.sc = False
    b.jx = 0
    b.t = now + 3000
    frames()
    render()
    ty = y - 16 if y > 20 else y + 16       # points float above the robot
    pbc.text12(str(pts), x - 2, ty + OY, WHITE)
    for f in (660, 880, 1320):
        pbc.tone(f, 70)
        pbc.delay(80)
    patch(x, ty - 2)
    patch(x, y)
    hud_score()


def die():
    pbc.led_yellow(0)
    pbc.led_red(1)
    for b in bugs:
        b.jx = 0
    for k in range(4):
        pl.img = S[0][8 + k]
        render()
        pbc.tone(520 - k * 110, 120)
        pbc.delay(150)
    pbc.delay(500)
    pbc.led_red(0)


def stick():
    global want
    w = -1
    for d in range(4):
        if PR[d]() and (w < 0 or w == pl.d):
            w = d
    for d in range(4):                      # a short tap between two frames counts too
        if WP[d]():
            w = d
    if w >= 0:
        want = w


def pause():
    # Returns True when the player wants to go back to the title.
    pbc.tone_off()
    panel('PAUSED', 'B: resume    A: title', CYAN)
    flush()
    while True:
        if pbc.was_pressed_b():
            break
        if pbc.was_pressed_a():
            return True
        pbc.delay(20)
    refresh()
    flush()
    return False


def ready(t):
    render()
    panel(t, 'Ready!')
    pbc.tone(784, 90)
    pbc.delay(1100)
    refresh()
    flush()


def run():
    # One level. Returns 1 = board cleared, 0 = no robots left, -1 = back to title.
    global now, pw_end, lives
    ps = min(64 + level * 4, 112)           # speed of the robot in pixels per second
    bs = ps * min(86 + level, 96) // 100    # bugs are a bit slower
    t0 = time.ticks_ms()
    blink = 0
    bar = -1
    while True:
        t = time.ticks_ms()
        dt = time.ticks_diff(t, t0)
        t0 = t
        if dt > 50:
            dt = 50
        now += dt
        if pbc.was_pressed_b():
            if pause():
                return -1
            t0 = time.ticks_ms()
            continue
        stick()

        pl.acc += ps * dt
        for _ in range(pl.acc // 1000):
            step_player()
        pl.acc %= 1000
        for b in bugs:
            b.acc += (bs * 6 // 10 if b.sc else bs) * dt
            for _ in range(b.acc // 1000):
                step_bug(b)
            b.acc %= 1000

        if pw_end:                          # power phase: bar in the status line
            w = (pw_end - now) * 192 // 5000
            if w <= 0:
                w = 0
                pw_end = 0
                pbc.led_yellow(0)
                for b in bugs:
                    b.sc = False
            elif w < 30 and w & 3 == 0:
                pbc.tone(1760, 8)
            if w != bar:
                bar = w
                pbc.fill_rect(24, 21, w, 2, CYAN)
                pbc.fill_rect(24 + w, 21, 192 - w, 2, HB)

        if now - blink > 280:               # the power chips blink
            blink = now
            for i in chips:
                if grid[i] == 3:
                    tile(i, 18 + (now // 280 & 1))
                    pbc.show(tc, i % 15 * 16, i // 15 * 16 + OY)

        frames()
        dead = False
        for b in bugs:
            if b.st and abs(b.x - pl.x) < 10 and abs(b.y - pl.y) < 10:
                if b.sc:
                    catch(b)
                    t0 = time.ticks_ms()
                else:
                    dead = True
        if dead:
            die()
            lives -= 1
            hud_lives()
            if lives == 0:
                return 0
            pw_end = 0
            pbc.fill_rect(24, 21, 192, 2, HB)
            place()
            ready('OUCH!')
            t0 = time.ticks_ms()
            continue
        render()
        if dots == 0:
            return 1
        w = 20 - time.ticks_diff(time.ticks_ms(), t)   # 50 frames per second
        if w > 0:
            time.sleep_ms(w)


def play():
    global score, lives, level, now, pw_end, chain, bonus
    score = 0
    lives = 3
    level = 0
    bonus = 10000
    while True:
        now = 0
        pw_end = 0
        chain = 0
        build(level)
        place()
        pbc.show(maze, 0, OY)
        hud()
        ready('LEVEL %d' % (level + 1))
        r = run()
        pbc.leds_off()
        if r <= 0:
            return r
        pbc.led_green(1)                    # board cleared
        panel('CLEARED!', 'Board %d done' % (level + 1), CYAN)
        for f in (784, 988, 1175, 1568):
            pbc.tone(f, 110)
            pbc.delay(130)
        pbc.delay(900)
        pbc.led_green(0)
        level += 1


def game_over(new):
    panel('GAME OVER', 'Score %d' % score, pbc.RED, 104, 80)
    for f in (392, 330, 262):
        pbc.tone(f, 180)
        pbc.delay(200)
    flush()
    t = 0
    while t < 600 and not (pbc.was_pressed_a() or pbc.was_pressed_b() or pbc.was_pressed_center()):
        if new:                             # new high score flashes
            centre(pbc.text12, pbc.text12_width, 'NEW HIGH SCORE!', 162, GOLD if t & 8 else pbc.RED)
            pbc.led_green(t & 8)
        elif t == 0:
            centre(pbc.text12, pbc.text12_width, 'Press A', 162, CYAN)
        t += 1
        pbc.delay(30)
    pbc.leds_off()


def title():
    # Returns True to start a game, False to quit.
    for i in range(4):                      # the picture comes in four strips to save memory
        gc.collect()
        pbc.show(pbc.load_image('/tabman_titel%d.png' % i, None), 0, i * 70)
    gc.collect()
    centre(pbc.text12, pbc.text12_width, 'HIGH SCORE %05d' % hi, 104, GOLD)
    flush()
    t = 0
    while True:
        if t % 16 == 0:
            centre(pbc.text18, pbc.text18_width, 'PRESS A', 80, WHITE if t & 16 else DIM)
        if pbc.was_pressed_a():
            return True
        if pbc.was_pressed_b():
            return False
        t += 1
        pbc.delay(30)


def main():
    global hi
    hi = read_hi()
    load()
    try:
        while title():
            old = hi
            r = play()
            if hi > old:
                save_hi()
            if r == 0:
                game_over(hi > old)
    finally:
        pbc.tone_off()
        pbc.leds_off()


main()
