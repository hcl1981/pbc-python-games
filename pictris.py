# Pictris for the PicoBoy Color Plus (MicroPython, module pbc).
#
# Falling-block puzzle on a 10 x 19 well.
#   left/right  move (repeats while held)     down    fall fast
#   up or A     rotate                        centre  drop at once
#   B           pause (B again: go on, A: back to the title)
# On the title screen A starts and B quits.
#
# Files: pictris_titel.png, pictris_feld.png, pictris_kacheln.png;
# the high score is kept in pictris.hi.
#
# Everything is drawn straight to the panel as 13 x 13 tiles, and only
# the cells that change are sent, so no full-screen buffer is kept.
import gc
import random
import time
import pbc

T = 13                    # tile size in pixels
ROWS = 19                 # visible rows of the well
# The display has round corners (radius 42 px); well, frame and side
# panels are placed so that none of them reaches into a hidden corner.
WX, WY = 19, 17           # top left corner of the well
PX, PW = 157, 80          # side panels: left edge and width
P_NEXT, P_SCORE, P_LEVEL, P_LINES, P_BEST = 27, 84, 127, 170, 213
HI_FILE = 'pictris.hi'

POINTS = (0, 40, 100, 300, 1200)   # times (level + 1)
PER_LEVEL = 15            # pieces until the next level
FALL_START = 500          # ms per row at level 0, times 0.8 per level
FALL_MIN = 50
SOFT = 40                 # ms per row while down is held
DAS, ARR = 190, 55        # hold delay and repeat rate for left/right
LOCK_MIN = 300            # a resting piece can still be moved this long

# tile numbers in pictris_kacheln.png
EMPTY, GHOST, FLASH, GREY, DIM = 0, 8, 15, 16, 17

WHITE = pbc.WHITE
YELLOW = pbc.rgb(255, 210, 0)
CYAN = pbc.rgb(0, 205, 225)
GREYTXT = pbc.rgb(150, 160, 190)


def _rotations(n, cells):
    """The four turns of a piece inside its n x n box."""
    out = []
    for _ in range(4):
        out.append(tuple(cells))
        cells = [(n - 1 - y, x) for x, y in cells]
    return out

# box size and cells of the seven pieces; the tile is index + 1
BOX = (4, 2, 3, 3, 3, 3, 3)
SHAPES = [_rotations(n, c) for n, c in zip(BOX, (
    ((0, 1), (1, 1), (2, 1), (3, 1)),
    ((0, 0), (1, 0), (0, 1), (1, 1)),
    ((1, 0), (0, 1), (1, 1), (2, 1)),
    ((1, 0), (2, 0), (0, 1), (1, 1)),
    ((0, 0), (1, 0), (1, 1), (2, 1)),
    ((0, 0), (0, 1), (1, 1), (2, 1)),
    ((2, 0), (0, 1), (1, 1), (2, 1))))]

tiles = []                # one small canvas per tile
panel_bg = 0              # colour of the value areas, read from the picture


def load_tiles():
    sheet = pbc.load_image('pictris_kacheln.png', None)
    for i in range(sheet.width // T):
        c = pbc.Canvas(T, T)
        c.blit(sheet, -i * T, 0)
        tiles.append(c)


def show_picture(name, x, y):
    """Decode a full-screen PNG, show it and free it again.
    (x, y) is a pixel inside its text panel."""
    global panel_bg
    gc.collect()
    img = pbc.load_image(name, None)
    pbc.show(img)
    panel_bg = img.pixel(x, y)
    img = None
    gc.collect()


def read_hi():
    try:
        with open(HI_FILE) as f:
            return max(0, int(f.read().strip()))
    except (OSError, ValueError):
        return 0


def write_hi(v):
    try:
        with open(HI_FILE, 'w') as f:
            f.write(str(v))
    except OSError:
        pass


def flush_keys():
    for f in (pbc.was_pressed_up, pbc.was_pressed_down, pbc.was_pressed_left,
              pbc.was_pressed_right, pbc.was_pressed_center,
              pbc.was_pressed_a, pbc.was_pressed_b):
        f()


def cell(x, y, t):
    pbc.show(tiles[t], WX + x * T, WY + y * T)


def centred(font, width, s, cx, y, col, bg):
    font(s, cx - width(s) // 2, y, col, bg)


def value(py, s, col=WHITE):
    """Write a number into the side panel that starts at py."""
    pbc.fill_rect(PX + 2, py + 15, PW - 4, 24, panel_bg)
    if pbc.text18_width(s) <= PW - 4:
        centred(pbc.text18, pbc.text18_width, s, PX + PW // 2, py + 15, col, panel_bg)
    else:
        centred(pbc.text12, pbc.text12_width, s, PX + PW // 2, py + 19, col, panel_bg)


def box(row, rows, edge):
    """Message box across the well; returns its top y."""
    y = WY + row * T
    pbc.fill_rect(WX, y, 10 * T, rows * T, panel_bg)
    pbc.rect(WX, y, 10 * T, rows * T, edge)
    pbc.rect(WX + 1, y + 1, 10 * T - 2, rows * T - 2, edge)
    return y


def box_text(font, width, s, y, col):
    centred(font, width, s, WX + 5 * T, y, col, panel_bg)


class Game:
    def __init__(self, best):
        self.F = [[0] * 10 for _ in range(ROWS)]    # fixed blocks, 0 = empty
        self.ov = {}              # cells of piece and shadow now on screen
        self.score = 0
        self.level = 0
        self.lines = 0
        self.count = 0            # pieces since the last level change
        self.fall = FALL_START
        self.best = best
        self.bag = []
        self.nxt = self.draw_bag()
        self.led_off = None

    def draw_bag(self):
        # Every piece comes once in seven, in random order.
        if not self.bag:
            b = list(range(7))
            for i in range(6, 0, -1):
                j = random.randrange(i + 1)
                b[i], b[j] = b[j], b[i]
            self.bag = b
        return self.bag.pop()

    def fits(self, r, x, y):
        F = self.F
        for cx, cy in SHAPES[self.t][r]:
            cx += x
            cy += y
            if cx < 0 or cx > 9 or cy >= ROWS:
                return False
            if cy >= 0 and F[cy][cx]:
                return False
        return True

    def spawn(self):
        """Next piece to the top; False if there is no room."""
        t = self.t = self.nxt
        self.nxt = self.draw_bag()
        self.r = 0
        self.x = (10 - BOX[t]) // 2
        self.y = -1 if t == 0 else 0
        self.show_next()
        return self.fits(0, self.x, self.y)

    def show_next(self):
        t = self.nxt
        pbc.fill_rect(PX + 2, P_NEXT + 15, PW - 4, 37, panel_bg)
        cells = SHAPES[t][0]
        x0 = min(c[0] for c in cells)
        y0 = min(c[1] for c in cells)
        w = max(c[0] for c in cells) - x0 + 1
        h = max(c[1] for c in cells) - y0 + 1
        ox = PX + (PW - w * T) // 2
        oy = P_NEXT + 15 + (37 - h * T) // 2
        for cx, cy in cells:
            pbc.show(tiles[t + 1], ox + (cx - x0) * T, oy + (cy - y0) * T)

    def draw_piece(self):
        """Bring piece and landing shadow up to date, changed cells only."""
        t, x, y = self.t, self.x, self.y
        cells = SHAPES[t][self.r]
        gy = y
        while self.fits(self.r, x, gy + 1):
            gy += 1
        self.gy = gy
        new = {}
        if gy != y:
            for cx, cy in cells:
                if cy + gy >= 0:
                    new[(cy + gy) * 10 + cx + x] = GHOST + t
        for cx, cy in cells:
            if cy + y >= 0:
                new[(cy + y) * 10 + cx + x] = t + 1
        old = self.ov
        for k in old:
            if k not in new:
                cell(k % 10, k // 10, EMPTY)
        for k in new:
            v = new[k]
            if old.get(k) != v:
                cell(k % 10, k // 10, v)
        self.ov = new

    def draw_rows(self, a, b):
        F = self.F
        for y in range(a, b):
            row = F[y]
            for x in range(10):
                cell(x, y, row[x])

    def show_stats(self):
        value(P_SCORE, str(self.score))
        value(P_LEVEL, str(self.level + 1))
        value(P_LINES, str(self.lines))

    def lock(self):
        """Fix the piece, clear full rows, count score and level."""
        F = self.F
        t = self.t
        for cx, cy in SHAPES[t][self.r]:
            if cy + self.y >= 0:
                F[cy + self.y][cx + self.x] = t + 1
        self.ov = {}              # the piece tiles stay as fixed blocks
        full = [y for y in range(ROWS) if 0 not in F[y]]
        n = len(full)
        if n:
            self.clear_rows(full)
            self.lines += n
            self.score += POINTS[n] * (self.level + 1)
        self.count += 1
        if self.count >= PER_LEVEL:
            self.count = 0
            self.level += 1
            self.fall = max(FALL_MIN, int(self.fall * 0.8))
            pbc.led_green(True)
            self.led_off = time.ticks_add(time.ticks_ms(), 400)
            pbc.tone(784, 70)
            pbc.delay(80)
            pbc.tone(1175, 110)
        if n or self.count == 0:
            self.show_stats()

    def clear_rows(self, full):
        """Flash the full rows, then let the rest drop."""
        F = self.F
        n = len(full)
        big = n == 4
        pbc.led_yellow(True)
        if big:
            pbc.led_red(True)
            pbc.led_green(True)
            pbc.rgb_led(60, 60, 60)
        step = 0
        for tile in (FLASH, DIM, FLASH, DIM, EMPTY):
            pbc.tone((1320 if big else 880) + step * (220 if big else 110), 45)
            for y in full:
                for x in range(10):
                    cell(x, y, tile)
            step += 1
            pbc.delay(45)
        pbc.leds_off()
        pbc.rgb_led_off()
        last = full[-1]
        old = [None if y in full else F[y] for y in range(last + 1)]
        for y in full:            # top to bottom keeps the indices valid
            del F[y]
            F.insert(0, [0] * 10)
        for y in range(last + 1):
            row = F[y]
            was = old[y]
            for x in range(10):
                if row[x] != (was[x] if was else 0):
                    cell(x, y, row[x])

    def pause(self):
        """True if the player wants to go back to the title."""
        pbc.tone(440, 30)
        y = box(7, 6, CYAN)
        box_text(pbc.text18, pbc.text18_width, 'PAUSED', y + 10, WHITE)
        box_text(pbc.text12, pbc.text12_width, 'B: resume', y + 38, GREYTXT)
        box_text(pbc.text12, pbc.text12_width, 'A: quit to title', y + 54, GREYTXT)
        flush_keys()
        while True:
            if pbc.was_pressed_b():
                break
            if pbc.was_pressed_a():
                return True
            time.sleep_ms(15)
        self.draw_rows(7, 13)
        self.ov = {}
        self.draw_piece()
        flush_keys()
        return False

    def play(self):
        """One game. True when it ended with game over, False on quit."""
        ticks_ms = time.ticks_ms
        diff = time.ticks_diff
        self.show_stats()
        value(P_BEST, str(self.best), YELLOW)
        flush_keys()
        self.spawn()
        self.draw_piece()
        fall_t = ticks_ms()
        rep_t = 0
        rep = 0                   # direction being repeated
        soft_ok = True            # down must be released after each piece
        while True:
            now = ticks_ms()
            if self.led_off is not None and diff(now, self.led_off) >= 0:
                pbc.led_green(False)
                self.led_off = None
            if pbc.was_pressed_b():
                if self.pause():
                    return False
                fall_t = now = ticks_ms()
                rep = 0
            dirty = False
            x, y, r = self.x, self.y, self.r

            # left / right: every press counts, then repeat while held
            dx = 0
            if pbc.was_pressed_left():
                dx = rep = -1
                rep_t = time.ticks_add(now, DAS)
            if pbc.was_pressed_right():
                dx = rep = 1
                rep_t = time.ticks_add(now, DAS)
            if rep and not dx:
                if not (pbc.pressed_left() if rep < 0 else pbc.pressed_right()):
                    rep = 0
                elif diff(now, rep_t) >= 0:
                    dx = rep
                    rep_t = time.ticks_add(now, ARR)
            if dx and self.fits(r, x + dx, y):
                x = self.x = x + dx
                dirty = True

            # rotate, pushing away from a wall or block if needed
            up = pbc.was_pressed_up()
            if (pbc.was_pressed_a() or up) and self.t != 1:
                nr = (r + 1) % 4
                for k in (0, -1, 1, -2, 2):
                    if self.fits(nr, x + k, y):
                        x = self.x = x + k
                        r = self.r = nr
                        dirty = True
                        pbc.tone(660, 12)
                        break

            down = pbc.pressed_down()
            if not down:
                soft_ok = True
            soft = down and soft_ok
            landed = False
            if pbc.was_pressed_center():
                if dirty:
                    self.draw_piece()
                self.y = self.gy
                dirty = True
                landed = True
                pbc.tone(150, 30)
            else:
                wait = diff(now, fall_t)
                if wait >= (min(SOFT, self.fall) if soft else self.fall):
                    if self.fits(r, x, y + 1):
                        self.y = y + 1
                        fall_t = now
                        dirty = True
                    elif soft or wait >= max(self.fall, LOCK_MIN):
                        landed = True
                        pbc.tone(220, 15)
            if dirty:
                self.draw_piece()
            if landed:
                self.lock()
                soft_ok = False
                if not self.spawn():
                    self.draw_piece()
                    return True
                self.draw_piece()
                fall_t = ticks_ms()
            else:
                time.sleep_ms(4)

    def game_over(self):
        """Grey out the well, show the result, wait for A."""
        F = self.F
        pbc.led_red(True)
        for y in range(ROWS - 1, -1, -1):
            row = F[y]
            for x in range(10):
                if row[x] or (y * 10 + x) in self.ov:
                    cell(x, y, GREY)
            pbc.tone(400 - y * 12, 20)
            pbc.delay(25)
        pbc.leds_off()
        new = self.score > self.best
        if new:
            self.best = self.score
            write_hi(self.best)
            value(P_BEST, str(self.best), YELLOW)
        y = box(5, 9, pbc.RED)
        box_text(pbc.text18, pbc.text18_width, 'GAME OVER', y + 9, WHITE)
        box_text(pbc.text12, pbc.text12_width, 'Score', y + 34, GREYTXT)
        box_text(pbc.text18, pbc.text18_width, str(self.score), y + 50, WHITE)
        if new:
            box_text(pbc.text12, pbc.text12_width, 'New high score!', y + 76, YELLOW)
            for f in (784, 988, 1175, 1568):
                pbc.tone(f, 90)
                pbc.delay(100)
        pbc.delay(400)
        flush_keys()
        t0 = time.ticks_ms()
        last = -1
        while not pbc.was_pressed_a():
            ph = time.ticks_diff(time.ticks_ms(), t0) // 350 % 2
            if ph != last:
                last = ph
                box_text(pbc.text12, pbc.text12_width, 'Press A', y + 96,
                         WHITE if ph else GREYTXT)
                if new:
                    box_text(pbc.text12, pbc.text12_width, 'New high score!',
                             y + 76, YELLOW if ph else pbc.ORANGE)
                    pbc.led_yellow(ph)
            time.sleep_ms(15)
        pbc.leds_off()
        return self.best


def title(best):
    """Title screen. True = start a game, False = quit."""
    show_picture('pictris_titel.png', 120, 260)
    bg = panel_bg
    centred(pbc.text12, pbc.text12_width, 'HIGH SCORE  %d' % best, 120, 250, YELLOW, bg)
    flush_keys()
    t0 = time.ticks_ms()
    last = -1
    while True:
        if pbc.was_pressed_a():
            random.seed(time.ticks_us())
            pbc.tone(880, 60)
            return True
        if pbc.was_pressed_b():
            return False
        ph = time.ticks_diff(time.ticks_ms(), t0) // 400 % 2
        if ph != last:
            last = ph
            centred(pbc.text18, pbc.text18_width, 'PRESS A', 120, 225,
                    bg if ph else WHITE, bg)
        time.sleep_ms(15)


def main():
    load_tiles()
    best = read_hi()
    try:
        while title(best):
            show_picture('pictris_feld.png', PX + 40, P_BEST + 30)
            g = Game(best)
            if g.play():
                best = g.game_over()
    finally:
        pbc.tone_off()
        pbc.leds_off()
        pbc.rgb_led_off()


if __name__ == '__main__':
    main()
