# Sclange for the PicoBoy Color Plus: the classic snake game.
#
# Joystick: steer (turns are buffered).  B: pause.  On the title: A starts,
# B leaves the game.  Apples make the snake longer; a plum shows up now
# and then for a few seconds and is worth bonus points.
# Score = length - 3 + bonus.
#
# Files: sclange_titel.png, sclange_kacheln.png, sclange_kopf.png;
# the high score is kept in sclange.hi.
import gc
import random
import time
import pbc

T = 16                       # tile size in pixels
COLS = 13                    # the round display corners (radius 42) stay clear
ROWS = 13
N = COLS * ROWS
FX = 16                      # top left corner of the field
FY = 58
START_LEN = 3
STEP_START = 145     # ms per step at the start
STEP_MIN = 70        # fastest step
PLUM_BONUS = 4               # extra points for a plum (it also adds a segment)
PLUM_MS = 6000               # how long a plum stays
PLUM_BLINK_MS = 1800         # it blinks at the end
PLUM_PAUSE_MS = 3000         # no new plum right after one
PLUM_CHANCE = 45             # one in ... per step

# Tile numbers in sclange_kacheln.png (8 per row)
T_APPLE, T_PLUM, T_PUFF = 4, 5, 6
T_HEAD, T_DEAD, T_TAIL = 8, 16, 20
BODY = {5: 24, 10: 25, 3: 28, 6: 29, 12: 30, 9: 31}   # by joined sides
SIDE = {1: 1, COLS: 2, -1: 4, -COLS: 8}               # neighbour offset -> side bit
DIRI = {1: 0, COLS: 1, -1: 2, -COLS: 3}               # neighbour offset -> direction
DX = (1, 0, -1, 0)           # directions: 0 right, 1 down, 2 left, 3 up
DY = (0, 1, 0, -1)

rgb = pbc.rgb
WHITE = pbc.WHITE
YELLOW = rgb(255, 222, 60)
GRAY = rgb(150, 164, 190)
RED = rgb(255, 90, 70)
LIME = rgb(112, 222, 60)
BOX_BG = rgb(6, 12, 30)      # inside of the score boxes
PANEL_BG = rgb(10, 18, 44)
KEY = pbc.MAGENTA
HISCORE_FILE = 'sclange.hi'

WAS = (pbc.was_pressed_right, pbc.was_pressed_down,
       pbc.was_pressed_left, pbc.was_pressed_up)
HELD = (pbc.pressed_right, pbc.pressed_down, pbc.pressed_left, pbc.pressed_up)
TEXT = {12: (pbc.text12, pbc.text12_width), 18: (pbc.text18, pbc.text18_width),
        24: (pbc.text24, pbc.text24_width)}

ticks = time.ticks_ms
diff = time.ticks_diff

title = pbc.load_image('sclange_titel.png', None)
gc.collect()
sheet = pbc.load_image('sclange_kacheln.png')
header = pbc.load_image('sclange_kopf.png', None)
cell = pbc.Canvas(T, T)
strip = pbc.Canvas(240, 22)

grid = bytearray(N)          # 0 free, 1 snake, 2 apple, 3 plum
fat = bytearray(N)           # 1 where the snake has swallowed something
snake = []                   # cell numbers, tail first
tune = []                    # notes waiting to be played: (frequency, ms)
tune_t = 0
led_t = 0
led_on = False


# ---- high score -------------------------------------------------------

def load_hiscore():
    try:
        with open(HISCORE_FILE) as f:
            return max(0, int(f.read().strip()))
    except (OSError, ValueError):
        return 0


def save_hiscore(v):
    try:
        with open(HISCORE_FILE, 'w') as f:
            f.write(str(v))
    except OSError:
        pass


# ---- sound, LEDs, waiting ---------------------------------------------

def play(*notes):
    """Queue a short tune; pump() plays it without stopping the game."""
    global tune_t
    tune[:] = notes
    tune_t = ticks()


def pump():
    """Call often: plays queued notes and switches the LEDs off again."""
    global tune_t, led_on
    now = ticks()
    if tune and diff(now, tune_t) >= 0:
        f, ms = tune.pop(0)
        if f:
            pbc.tone(f, ms)
        tune_t = time.ticks_add(now, ms)
    if led_on and diff(now, led_t) >= 0:
        pbc.leds_off()
        led_on = False


def led(fn, ms):
    global led_t, led_on
    pbc.leds_off()
    fn()
    led_on = True
    led_t = time.ticks_add(ticks(), ms)


def wait(ms):
    end = time.ticks_add(ticks(), ms)
    while diff(end, ticks()) > 0:
        pump()
        time.sleep_ms(4)


def flush_keys():
    for f in WAS:
        f()
    pbc.was_pressed_a()
    pbc.was_pressed_b()
    pbc.was_pressed_center()


# ---- drawing ----------------------------------------------------------

def put(i, t=-1):
    """Draw the lawn of cell i and, on top of it, tile t of the sheet."""
    x = i % COLS
    y = i // COLS
    g = ((x + y) & 1) + (2 if (i * i * 13 + i * 7) % 11 < 2 else 0)
    cell.blit(sheet, -g * T, 0)
    if t >= 0:
        cell.blit(sheet, -(t & 7) * T, -(t >> 3) * T, KEY)
    pbc.show(cell, FX + x * T, FY + y * T)


def draw_segment(k, head=T_HEAD):
    """Draw snake segment k (0 is the tail) with the fitting tile."""
    c = snake[k]
    n = len(snake)
    if k == n - 1:
        t = head
    elif k == 0:
        t = T_TAIL + DIRI[snake[1] - c]
    else:
        m = SIDE[snake[k - 1] - c] | SIDE[snake[k + 1] - c]
        t = BODY[m]
        if fat[c] and t < 26:
            t += 2
    put(c, t)


def redraw(i):
    g = grid[i]
    if g == 1:
        draw_segment(snake.index(i), T_HEAD + heading + mouth)
    else:
        put(i, (-1, -1, T_APPLE, T_PLUM)[g])


def ctext(size, s, y, color, bg=None):
    fn, width = TEXT[size]
    fn(s, (240 - width(s)) // 2, y, color, bg)


def panel(row, rows):
    """A text box over the field, rows are field rows; returns its y."""
    y = FY + row * T
    h = rows * T
    pbc.fill_rect(24, y, 192, h, PANEL_BG)
    pbc.rect(24, y, 192, h, rgb(8, 52, 30))
    pbc.rect(25, y + 1, 190, h - 2, LIME)
    pbc.rect(26, y + 2, 188, h - 4, rgb(26, 128, 50))
    return y


def unpanel(row, rows):
    for r in range(row, row + rows):
        for c in range(COLS):
            redraw(r * COLS + c)


def draw_number(x_right, v, color):
    s = str(v)
    pbc.text18(s, x_right - pbc.text18_width(s), 10, color, BOX_BG)


def draw_score(color=WHITE):
    draw_number(109, score, color)
    if score > hiscore:
        draw_number(209, score, YELLOW)


def draw_field():
    pbc.show(header, 0, 0)
    pbc.fill_rect(0, 44, 240, 236, rgb(10, 34, 24))
    w = COLS * T
    h = ROWS * T
    pbc.rect(FX - 2, FY - 2, w + 4, h + 4, rgb(8, 52, 30))
    pbc.rect(FX - 1, FY - 1, w + 2, h + 2, rgb(26, 128, 50))
    for i in range(N):
        redraw(i)
    draw_number(109, score, WHITE)
    draw_number(209, hiscore, GRAY)


def title_text(size, s, y, color, on=True):
    """Text with a shadow over the title picture (or the bare picture)."""
    strip.blit(title, 0, -y)
    if on:
        fn = strip.text18 if size == 18 else strip.text12
        x = (240 - TEXT[size][1](s)) // 2
        fn(s, x + 1, 2, 0)
        fn(s, x + 2, 3, 0)
        fn(s, x, 1, color)
    pbc.show(strip, 0, y)


# ---- game -------------------------------------------------------------

def free_cell():
    for _ in range(40):
        i = random.randrange(N)
        if not grid[i]:
            return i
    rest = [i for i in range(N) if not grid[i]]
    return random.choice(rest) if rest else -1


def countdown():
    y = panel(2, 4)
    ctext(18, 'GET READY!', y + 8, WHITE)
    leds = (pbc.led_red, pbc.led_yellow, pbc.led_green)
    for i in range(3):
        pbc.fill_rect(100, y + 30, 40, 28, PANEL_BG)
        ctext(24, str(3 - i), y + 31, (RED, YELLOW, LIME)[i])
        pbc.leds_off()
        leds[i]()
        play((660, 70))
        wait(700)
    pbc.fill_rect(30, y + 6, 180, 52, PANEL_BG)
    ctext(24, 'GO!', y + 18, LIME)
    play((990, 160))
    wait(300)
    pbc.leds_off()
    unpanel(2, 4)


def pause():
    """Returns True if the player wants to go back to the title."""
    pbc.tone_off()
    y = panel(4, 5)
    ctext(24, 'PAUSED', y + 8, YELLOW)
    ctext(12, 'B: resume', y + 40, WHITE)
    ctext(12, 'A: back to title', y + 56, GRAY)
    flush_keys()
    while True:
        if pbc.was_pressed_b():
            unpanel(4, 5)
            flush_keys()
            return False
        if pbc.was_pressed_a():
            return True
        time.sleep_ms(15)


def crash_animation():
    draw_segment(len(snake) - 1, T_DEAD + heading)
    led(pbc.led_red, 900)
    play((196, 120), (147, 160), (98, 260))
    wait(650)
    n = len(snake)
    ms = max(6, min(36, 1100 // n))
    for k in range(n + 2):               # the snake goes up in puffs, tail first
        if k < n:
            put(snake[k], T_PUFF)
            grid[snake[k]] = 0
            if not k & 1:
                pbc.tone(180 + 420 * k // n, ms)
        if 0 < k <= n:
            put(snake[k - 1], T_PUFF + 1)
        if k > 1:
            put(snake[k - 2])
        time.sleep_ms(ms)
    pbc.leds_off()


def game_over(new_best):
    wait(250)
    y = panel(3, 7)
    ctext(24, 'GAME OVER', y + 10, RED)
    ctext(18, 'Score: %d' % score, y + 42, WHITE)
    if new_best:
        play((523, 90), (659, 90), (784, 90), (1047, 220))
        led(pbc.led_green, 1200)
    else:
        ctext(12, 'Best: %d' % hiscore, y + 68, GRAY)
    ctext(12, 'Press A', y + 90, LIME)
    flush_keys()
    t0 = ticks()
    shown = None
    while True:
        age = diff(ticks(), t0)
        if new_best:                     # the good news blinks
            on = age % 700 < 500
            if on != shown:
                shown = on
                ctext(12, 'NEW HIGH SCORE!', y + 68, YELLOW if on else PANEL_BG, PANEL_BG)
        if age > 500 and (pbc.was_pressed_a() or pbc.was_pressed_center()
                          or pbc.was_pressed_b()):
            return
        pump()
        time.sleep_ms(10)


def run_game():
    """One round; returns when the player is back at the title."""
    global score, hiscore, heading, mouth
    for i in range(N):
        grid[i] = 0
        fat[i] = 0
    snake[:] = [7 * COLS + 3 + k for k in range(START_LEN)]
    for c in snake:
        grid[c] = 1
    heading = 0
    mouth = 0
    score = 0
    bonus = 0
    grid[free_cell()] = 2
    draw_field()
    countdown()
    flush_keys()

    turns = []                           # buffered turns
    plum = -1                            # cell of the plum
    plum_end = 0
    plum_lock = time.ticks_add(ticks(), PLUM_PAUSE_MS)
    plum_seen = True
    flash_end = None                     # score is highlighted until then
    next_step = time.ticks_add(ticks(), STEP_START)

    while True:
        # ---- between two steps: keys, sound, blinking plum ----
        while True:
            now = ticks()
            if diff(next_step, now) <= 0:
                break
            for k in range(4):
                if WAS[k]():
                    ref = turns[-1] if turns else heading
                    if k != ref and k != ref ^ 2 and len(turns) < 3:
                        turns.append(k)
            if pbc.was_pressed_b():
                t0 = ticks()
                if pause():
                    if score > hiscore:
                        hiscore = score
                        save_hiscore(hiscore)
                    return
                lost = diff(ticks(), t0)
                plum_end = time.ticks_add(plum_end, lost)
                plum_lock = time.ticks_add(plum_lock, lost)
                next_step = time.ticks_add(ticks(), 250)
                continue
            if plum >= 0:
                left = diff(plum_end, now)
                if left <= 0:
                    grid[plum] = 0
                    put(plum)
                    if mouth and snake[-1] + (1, COLS, -1, -COLS)[heading] == plum:
                        mouth = 0
                        draw_segment(len(snake) - 1, T_HEAD + heading)
                    plum = -1
                    plum_lock = time.ticks_add(now, PLUM_PAUSE_MS)
                elif left < PLUM_BLINK_MS:
                    seen = (left // 150) & 1 == 0
                    if seen != plum_seen:
                        plum_seen = seen
                        put(plum, T_PLUM if seen else -1)
            if flash_end is not None and diff(now, flash_end) >= 0:
                flash_end = None
                draw_score()
            pump()
            time.sleep_ms(3)

        # ---- one step ----
        if turns:
            heading = turns.pop(0)
        else:                            # a held direction also counts
            for k in range(4):
                if k != heading and k != heading ^ 2 and HELD[k]():
                    heading = k
                    break
        h = snake[-1]
        x = h % COLS + DX[heading]
        y = h // COLS + DY[heading]
        c = y * COLS + x
        if (x < 0 or x >= COLS or y < 0 or y >= ROWS
                or (grid[c] == 1 and c != snake[0])):
            break
        food = grid[c]
        if food >= 2:
            fat[c] = 1
            if food == 3:
                bonus += PLUM_BONUS
                plum = -1
                plum_lock = time.ticks_add(now, PLUM_PAUSE_MS)
                play((1047, 40), (1319, 40), (1568, 40), (2093, 90))
                led(pbc.led_yellow, 250)
            else:
                play((880, 35), (1319, 55))
                led(pbc.led_green, 120)
        else:
            old = snake.pop(0)
            grid[old] = 0
            fat[old] = 0
            put(old)
            draw_segment(0)
        snake.append(c)
        grid[c] = 1
        n = len(snake)
        if food == 2:
            a = free_cell()
            if a < 0:                    # the whole field is snake
                score = n - START_LEN + bonus
                draw_score()
                break
            grid[a] = 2
            put(a, T_APPLE)
        elif (plum < 0 and diff(now, plum_lock) > 0 and n < N - 4
              and random.randrange(PLUM_CHANCE) == 0):
            plum = free_cell()
            grid[plum] = 3
            plum_end = time.ticks_add(now, PLUM_MS)
            plum_seen = True
            put(plum, T_PLUM)
            play((1568, 30), (0, 30), (1568, 30))
        # mouth open if something to eat is right ahead
        x += DX[heading]
        y += DY[heading]
        mouth = 4 if (0 <= x < COLS and 0 <= y < ROWS
                      and grid[y * COLS + x] >= 2) else 0
        draw_segment(n - 2)
        draw_segment(n - 1, T_HEAD + heading + mouth)
        if food >= 2:
            score = n - START_LEN + bonus
            draw_score(YELLOW)
            flash_end = time.ticks_add(now, 350)
        step = max(STEP_MIN, STEP_START - 2 * (n - START_LEN))
        next_step = time.ticks_add(next_step, step)
        if diff(next_step, ticks()) < step // 2:      # never try to catch up
            next_step = time.ticks_add(ticks(), step // 2)

    crash_animation()
    new_best = score > hiscore
    if new_best:
        hiscore = score
        save_hiscore(hiscore)
        draw_number(209, hiscore, YELLOW)
    game_over(new_best)


def show_title():
    """Returns True for a new game, False to leave."""
    pbc.show(title, 0, 0)
    title_text(18, 'HIGH SCORE  %d' % hiscore, 78, YELLOW)
    flush_keys()
    t0 = ticks()
    shown = None
    while True:
        on = (diff(ticks(), t0) // 450) & 1 == 0
        if on != shown:
            shown = on
            title_text(18, 'Press A', 254, WHITE, on)
        if pbc.was_pressed_a():
            return True
        if pbc.was_pressed_b():
            return False
        pump()
        time.sleep_ms(15)


score = 0
heading = 0
mouth = 0
hiscore = load_hiscore()
try:
    while show_title():
        run_game()
finally:
    pbc.tone_off()
    pbc.leds_off()
