# W'n'R (Watch 'n' Repeat) for the PicoBoy Color Plus (MicroPython)
#
# Memory game for one player, after the two-player game of the same name in the
# i2collection. The device plays a sequence on four light keys (up, down,
# left, right), each with its own colour and tone. Repeat it with the
# joystick; every round the sequence grows by one and plays a bit faster.
# A wrong key or waiting too long ends the game.
#
# Variants: Classic, Reverse (enter the sequence backwards) and Blind
# (from round 5 on the keys stay dark, only the tones are played).
#
# Title: joystick left/right = variant, A = start, B = quit.
# Game: joystick = keys, B = pause (B again = resume, A = title).
#
# Files: wnr_titel0..3.png, wnr_feld0..3.png, wnr_tasten0..1.png,
# wnr_mitte.png, wnr.hi

import pbc, time, random, gc

NAME = "W'n'R"                  # name shown in the game (the logo is in the title picture)

MODES = ('CLASSIC', 'REVERSE', 'BLIND')
HINTS = ('Repeat the sequence', 'Repeat it backwards', 'Listen from round 5')
BLIND_FROM = 5
MAXLEN = 99
TIMEOUT = 4000                  # ms to find the next key

# Keys in this order: up, down, left, right
TONE = (880, 587, 740, 1100)
RGB = ((0, 60, 70), (70, 50, 0), (0, 70, 10), (70, 0, 60))
COLS = (pbc.rgb(40, 222, 255), pbc.rgb(255, 212, 40), pbc.rgb(64, 232, 96), pbc.rgb(255, 72, 222))
PX = (77, 77, 0, 154)           # where the 86 x 84 patch of each key goes
PY = (22, 178, 100, 100)
PR = (pbc.pressed_up, pbc.pressed_down, pbc.pressed_left, pbc.pressed_right)

WHITE = pbc.WHITE
GOLD = pbc.rgb(255, 204, 70)
ICE = pbc.rgb(150, 235, 255)
GREEN = pbc.rgb(90, 240, 120)
RED = pbc.rgb(255, 70, 70)
DIM = pbc.rgb(110, 120, 170)
DOT = pbc.rgb(40, 46, 84)       # chain link not reached yet
FRAME = pbc.rgb(70, 82, 140)
HI_FILE = '/wnr.hi'


class Quit(Exception):          # back to the title from the pause
    pass


# ---- graphics ---------------------------------------------------------

def load():
    global P, mid, CB
    gc.collect()
    P = []                      # P[key * 2 + lit], 86 x 84 each
    for n in range(2):          # two sheets, so no large block of memory is needed
        sh = pbc.load_image('/wnr_tasten%d.png' % n, None)
        for i in range(4):
            c = pbc.Canvas(86, 84)
            c.blit(sh, -(i & 1) * 86, -(i >> 1) * 84)
            P.append(c)
        sh = None
        gc.collect()
    mid = pbc.load_image('/wnr_mitte.png', None)    # centre display with its surroundings
    CB = mid.pixel(34, 42)      # background of the display
    gc.collect()


def picture(stem):
    # A full-screen picture comes in four strips to save memory.
    c = None
    for i in range(4):
        c = None
        gc.collect()
        c = pbc.load_image('/wnr_%s%d.png' % (stem, i), None)
        pbc.show(c, 0, i * 70)
    return c                    # the last strip, to pick colours from


def centre(f, w, s, y, col, bg=None):
    f(s, 120 - w(s) // 2, y, col, bg)


def t12(s, y, col, bg=None):
    centre(pbc.text12, pbc.text12_width, s, y, col, bg)


def t18(s, y, col, bg=None):
    centre(pbc.text18, pbc.text18_width, s, y, col, bg)


def light(d):
    global lit
    if lit >= 0 and lit != d:
        unlight()
    if lit != d:
        pbc.show(P[d * 2 + 1], PX[d], PY[d])
        lit = d


def unlight():
    global lit
    if lit >= 0:
        pbc.show(P[lit * 2], PX[lit], PY[lit])
        lit = -1
    pbc.rgb_led_off()


def sound(d, ms):
    pbc.tone(TONE[d], ms)
    pbc.rgb_led(*RGB[d])


def status(s, col):
    pbc.fill_rect(128, 4, 90, 14, HB)       # the round screen corners hide x < 22 and x > 217 here
    pbc.text12(s, 128, 5, col, HB)


def hud():
    # Mode and status side by side in the middle of the top line, score and best in the two corner displays.
    s = MODES[mode]
    pbc.text12(s, 112 - pbc.text12_width(s), 5, COLS[(0, 3, 1)[mode]], HB)
    pbc.fill_rect(119, 11, 3, 3, DIM)
    pbc.text('SCORE', 19, 37, DIM)
    pbc.text('BEST', 185, 37, DIM)
    points()


def points():
    for v, x, col in ((score, 39, WHITE), (his[mode], 201, GOLD)):
        s = str(v)
        pbc.fill_rect(x - 18, 49, 36, 20, CB)
        pbc.text18(s, x - pbc.text18_width(s) // 2, 50, col, CB)


def display():
    # Round number in the centre display.
    pbc.show(mid, 86, 100)
    pbc.text('ROUND', 100, 119, DIM)
    s = str(len(seq))
    pbc.text24(s, 120 - pbc.text24_width(s) // 2, 131, WHITE, CB)
    global bar
    bar = -1


def timebar(left):
    # Time left to answer, as a bar in the display.
    global bar
    w = left * 40 // TIMEOUT
    if w != bar:
        bar = w
        pbc.fill_rect(100, 161, w, 3, GREEN if left > 1500 else RED)
        pbc.fill_rect(100 + w, 161, 40 - w, 3, CB)


def dot(i, col):
    # One link of the progress chain below the keys.
    n = len(seq)
    p = 9 if n <= 20 else 6 if n <= 30 else 4 if n <= 45 else 2     # at most 198 px wide
    s = (6, 4, 3, 1)[(9, 6, 4, 2).index(p)]
    pbc.fill_rect(120 - (n * p - p + s) // 2 + i * p, 271 - s // 2 - 1, s, s, col)


def chain():
    pbc.fill_rect(8, 265, 224, 12, FB)
    for i in range(len(seq)):
        dot(i, DOT)


def panel(t, sub, col):
    # Message over the middle row; restore() removes it again.
    pbc.fill_rect(30, 108, 180, 68, CB)
    pbc.rect(30, 108, 180, 68, col)
    pbc.rect(32, 110, 176, 64, FRAME)
    t18(t, 118, col)
    t12(sub, 148, WHITE)


def restore():
    pbc.show(P[4], PX[2], PY[2])
    pbc.show(P[6], PX[3], PY[3])
    display()


def flush():
    pbc.was_pressed_up()
    pbc.was_pressed_down()
    pbc.was_pressed_left()
    pbc.was_pressed_right()
    pbc.was_pressed_a()
    pbc.was_pressed_b()
    pbc.was_pressed_center()


# ---- high scores (one per variant) -------------------------------------

def read_hi():
    try:
        with open(HI_FILE) as f:
            h = [max(0, int(v)) for v in f.read().split()]
        return (h + [0, 0, 0])[:3]
    except Exception:
        return [0, 0, 0]


def save_hi():
    try:
        with open(HI_FILE, 'w') as f:
            f.write('%d %d %d' % tuple(his))
    except Exception:
        pass


# ---- input ------------------------------------------------------------

def stick():
    # Returns a direction once per push, -1 otherwise. Only a clear single
    # direction counts: a diagonal is ignored until the stick is released.
    global armed, cand, cand_t
    c = -1
    k = 0
    for d in range(4):
        if PR[d]():
            c = d
            k += 1
    if k == 0:
        armed = True
        cand = -1
    elif k > 1:
        armed = False
    elif armed:
        t = time.ticks_ms()
        if c != cand:
            cand = c
            cand_t = t
        elif time.ticks_diff(t, cand_t) >= 15:
            armed = False
            return c
    return -1


def pause():
    pbc.tone_off()
    unlight()
    panel('PAUSED', 'B: resume    A: title', ICE)
    flush()
    while not pbc.was_pressed_b():
        if pbc.was_pressed_a():
            raise Quit
        pbc.delay(20)
    restore()
    flush()


def nap(ms):
    # Wait; B pauses the game. Returns True if it was paused meanwhile.
    end = time.ticks_add(time.ticks_ms(), ms)
    while time.ticks_diff(end, time.ticks_ms()) > 0:
        if pbc.was_pressed_b():
            pause()
            return True
        time.sleep_ms(5)
    return False


# ---- game -------------------------------------------------------------

def watch():
    # Play the sequence. After a pause it starts again from the beginning.
    n = len(seq)
    on = max(150, 400 - 13 * (n - 1))
    off = max(70, 200 - 7 * (n - 1))
    blind = mode == 2 and n >= BLIND_FROM
    while True:
        chain()
        status('LISTEN' if blind else 'WATCH', ICE)
        if nap(600):
            continue
        ok = True
        for i in range(n):
            d = seq[i]
            if blind:
                pbc.tone(TONE[d], on)
            else:
                light(d)
                sound(d, on)
            dot(i, WHITE)
            if nap(on):
                ok = False
                break
            unlight()
            dot(i, DIM)
            if nap(off):
                ok = False
                break
        if ok:
            return


def answer():
    # The player repeats the sequence. Returns True if it was right.
    global armed, pos
    n = len(seq)
    rev = mode == 1
    chain()
    status('REWIND' if rev else 'REPEAT', GOLD)
    flush()                                 # nothing pushed during the show counts
    armed = False
    pos = 0
    off_t = 0
    t0 = time.ticks_ms()
    while pos < n:
        if pbc.was_pressed_b():
            pause()
            armed = False
            t0 = time.ticks_ms()
        d = stick()
        t = time.ticks_ms()
        if d >= 0:
            k = n - 1 - pos if rev else pos
            if d != seq[k]:
                fail(seq[k], 'WRONG!')
                return False
            light(d)
            sound(d, 160)
            dot(k, COLS[d])
            off_t = time.ticks_add(t, 160)
            pos += 1
            t0 = t
        elif lit >= 0 and time.ticks_diff(t, off_t) >= 0 and not PR[lit]():
            unlight()                       # stays lit while the stick is held
        left = TIMEOUT - time.ticks_diff(t, t0)
        if left <= 0:
            fail(seq[n - 1 - pos if rev else pos], 'TOO SLOW!')
            return False
        timebar(left)
        time.sleep_ms(4)
    time.sleep_ms(max(0, time.ticks_diff(off_t, time.ticks_ms())))
    unlight()
    timebar(0)
    return True


def fail(d, msg):
    # Low tone, red LED, and the key that would have been right blinks.
    unlight()
    status(msg, RED)
    pbc.led_red(1)
    pbc.rgb_led(80, 0, 0)
    pbc.tone(196, 250)
    pbc.delay(280)
    pbc.tone(131, 500)
    pbc.delay(350)
    for _ in range(4):
        light(d)
        pbc.rgb_led(*RGB[d])
        pbc.delay(170)
        unlight()
        pbc.delay(130)
    pbc.led_red(0)


def cheer():
    # Round done: short jingle, green LED.
    status('GOOD!', GREEN)
    pbc.led_green(1)
    pbc.rgb_led(0, 70, 0)
    for f in (988, 1319, 1568):
        pbc.tone(f, 55)
        pbc.delay(65)
    paused = nap(380)
    pbc.led_green(0)
    pbc.rgb_led_off()
    return paused


def play():
    # One game. Returns the score, or -1 if the player went back to the title.
    global seq, lit, HB, FB, pos, score
    seq = []
    lit = -1
    pos = 0
    score = 0
    c = picture('feld')
    FB = c.pixel(120, 60)                   # colour behind the chain
    c = None
    gc.collect()
    HB = pbc.rgb(16, 16, 40)                # colour of the status line
    hud()
    display()
    panel(NAME + ' ' + MODES[mode], HINTS[mode], COLS[(0, 3, 1)[mode]])
    pbc.delay(1500)
    restore()
    try:
        while len(seq) < MAXLEN:
            d = random.getrandbits(2)
            if len(seq) > 1 and seq[-1] == d and seq[-2] == d:
                d = (d + 1 + random.getrandbits(1)) & 3     # never three times the same key
            seq.append(d)
            display()
            watch()
            if not answer():
                break
            score = len(seq)
            if score > his[mode]:
                his[mode] = score
            points()
            cheer()
    except Quit:
        score = -1
    pbc.tone_off()
    pbc.rgb_led_off()
    pbc.leds_off()
    return score


def game_over(new):
    done = score >= MAXLEN
    pbc.fill_rect(30, 96, 180, 92, CB)
    pbc.rect(30, 96, 180, 92, GOLD if done else RED)
    pbc.rect(32, 98, 176, 88, FRAME)
    t18('PERFECT!' if done else 'GAME OVER', 104, GOLD if done else RED)
    t12('%s  -  Score %d' % (MODES[mode], score), 132, WHITE)
    t12('Best %d' % his[mode], 148, GOLD)
    for f in ((784, 988, 1175, 1568) if done or new else (392, 330, 262)):
        pbc.tone(f, 170)
        pbc.delay(190)
    flush()
    t = 0
    while t < 600 and not (pbc.was_pressed_a() or pbc.was_pressed_b() or pbc.was_pressed_center()):
        if new:                             # a new high score flashes
            t12('NEW HIGH SCORE!', 166, GOLD if t & 8 else RED)
            pbc.led_green(t & 8)
        elif t == 0:
            t12('Press A', 166, ICE)
        t += 1
        pbc.delay(30)
    pbc.leds_off()


def title():
    # Returns True to start a game, False to quit.
    global mode
    c = picture('titel')
    bg = c.pixel(120, 28)                   # colour of the text panel
    c = None
    gc.collect()
    t12('A: start   B: exit', 261, DIM)
    flush()
    t = 0
    new = True
    while True:
        if new:
            new = False
            pbc.fill_rect(38, 222, 164, 32, bg)
            t18('<  %s  >' % MODES[mode], 222, COLS[(0, 3, 1)[mode]], bg)
            t12('BEST %d' % his[mode], 241, GOLD, bg)
        if t % 16 == 0:
            t18('PRESS A', 197, WHITE if t & 16 else DIM)
        if pbc.was_pressed_a():
            return True
        if pbc.was_pressed_b():
            return False
        if pbc.was_pressed_right() or pbc.was_pressed_down():
            mode = (mode + 1) % 3
            new = True
            pbc.tone(TONE[mode], 40)
        if pbc.was_pressed_left() or pbc.was_pressed_up():
            mode = (mode + 2) % 3
            new = True
            pbc.tone(TONE[mode], 40)
        t += 1
        pbc.delay(30)


def main():
    global his, mode
    his = read_hi()
    mode = 0
    load()
    try:
        while title():
            old = his[mode]
            if play() >= 0:
                game_over(his[mode] > old)
            if his[mode] > old:
                save_hi()
    finally:
        pbc.tone_off()
        pbc.leds_off()
        pbc.rgb_led_off()


main()
