# Chess for the PicoBoy Color Plus (MicroPython)
#
# One player against the computer (three levels) or two players on one device.
# Joystick = cursor, A = pick a piece / drop it, B = cancel, B without a
# selection = menu (resume, undo, new game, exit). The game is saved after
# every move.
#
# Files: chess2000_figuren.png, chess2000_titel0..3.png, chess2000.sav, chess2000.hi
#
# The chess core (board, move generator, search) has no display code and also
# runs under plain Python on a PC: exec this file with __name__ != '__main__'.

import time, random, os
from array import array
try:
    import pbc, micropython, gc
    now = time.ticks_ms
except ImportError:                     # PC: chess core only
    pbc = None
    now = lambda: int(time.time() * 1000)

    class micropython:
        viper = staticmethod(lambda f: f)
    ptr8 = ptr32 = lambda x: x

NAME = 'Chess 2000'                         # display name of the game

# ---- chess core -------------------------------------------------------
# Board: 0x88 layout, square = rank * 16 + file, a1 = 0. Pieces: 1 pawn,
# 2 knight, 3 bishop, 4 rook, 5 queen, 6 king, +8 for black.
# Move: from | to << 7 | promotion << 14 | flag << 17 | order score << 20,
# flag 1 = en passant, 2 = castling, 4 = double step.

B = bytearray(128)
# S: 0 side to move (0/8), 1 castling rights (1 K, 2 Q, 4 k, 8 q), 2 e.p. square
# (127 = none), 3 halfmove clock, 4/5 king squares, 6 node counter, 7 stop flag,
# 8 height of the undo stack
S = array('i', [0] * 10)
M = array('i', [0] * 2048)             # move lists of all plies, one after another
U = array('i', [0] * 1100)             # undo stack: game history first, search on top
D = array('i', (-33, -31, -18, -14, 14, 18, 31, 33, -16, -1, 1, 16, -17, -15, 15, 17))
V = array('i', (0, 80, 300, 315, 480, 930, 0, 0))
T = bytearray(1024)                     # piece-square tables, white's view
CR = bytearray(b'\x0f' * 128)           # castling rights that survive a move from/to a square
for i, v in ((0, 13), (4, 12), (7, 14), (112, 7), (116, 3), (119, 11)):
    CR[i] = v
for i in range(128):
    r = i >> 4
    f = i & 7
    cf = min(f, 7 - f)
    c = cf + min(r, 7 - r)
    T[128 + i] = 20 + (r - 1) * (r - 1) * 2 + (0, 0, 1, 3)[cf] * r * 2
    T[256 + i] = c * 9
    T[384 + i] = c * 4 + (r > 0) * 8
    T[512 + i] = cf * 3 + (r == 6) * 20
    T[640 + i] = c * 2
    T[768 + i] = 40 - min(r, 2) * 20 + (r == 0) * (20, 26, 12, 0, 0, 4, 26, 20)[f]
    T[896 + i] = c * 10
START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0'


def set_fen(fen):
    p = fen.split()
    for i in range(128):
        B[i] = 0
    i = 112
    for c in p[0]:
        if c == '/':
            i -= 24
        elif c.isdigit():
            i += int(c)
        else:
            k = 'pnbrqk'.find(c.lower()) + 1
            B[i] = k if c.isupper() else k | 8
            if k == 6:
                S[4 + (not c.isupper())] = i
            i += 1
    S[0] = 8 if p[1] == 'b' else 0
    S[1] = sum(1 << 'KQkq'.find(c) for c in p[2] if c != '-')
    S[2] = 127 if p[3] == '-' else ord(p[3][0]) - 97 + (ord(p[3][1]) - 49) * 16
    S[3] = int(p[4]) if len(p) > 4 else 0
    S[8] = 0


@micropython.viper
def attacked(q: int, by: int) -> int:
    # Is square q attacked by a piece of colour by?
    b = ptr8(B)
    d = ptr32(D)
    k = q + by * 4 - 16
    if not (k - 1) & 0x88 and b[k - 1] == by | 1:
        return 1
    if not (k + 1) & 0x88 and b[k + 1] == by | 1:
        return 1
    i = 0
    while i < 8:
        to = q + d[i]
        if not to & 0x88 and b[to] == by | 2:
            return 1
        i += 1
    while i < 16:
        dd = d[i]
        to = q + dd
        if not to & 0x88 and b[to] == by | 6:
            return 1
        while not to & 0x88:
            v = b[to]
            if v:
                if v == by | 5 or v == by | (4 if i < 12 else 3):
                    return 1
                break
            to += dd
        i += 1
    return 0


@micropython.viper
def gen(p: int, caps: int) -> int:
    # Pseudo-legal moves (caps: captures and queening only) into M from index p
    # on; returns the index behind the last one.
    b = ptr8(B)
    m = ptr32(M)
    d = ptr32(D)
    s = ptr32(S)
    us = s[0]
    ep = s[2]
    f = 0
    while f < 120:
        pc = b[f]
        if pc and pc & 8 == us:
            t = pc & 7
            if t == 1:
                dr = 16 - us * 4
                to = f + dr
                pr = 0
                if to >> 4 == 7 - (us >> 3) * 7:
                    pr = 5
                k = to - 1
                while k <= to + 1:
                    if not k & 0x88:
                        v = b[k]
                        if v:
                            if v & 8 != us:
                                x = f | k << 7 | ((v & 7) * 16 + 99) << 20
                                if pr:
                                    j = 5
                                    while j > 1:
                                        m[p] = x | j << 14 | j << 24
                                        p += 1
                                        j -= 1
                                else:
                                    m[p] = x
                                    p += 1
                        elif k == ep:
                            m[p] = f | k << 7 | 0x7320000
                            p += 1
                    k += 2
                if not b[to]:
                    if pr:
                        m[p] = f | to << 7 | 0x9614000
                        p += 1
                        if not caps:
                            j = 4
                            while j > 1:
                                m[p] = f | to << 7 | j << 14
                                p += 1
                                j -= 1
                    elif not caps:
                        m[p] = f | to << 7
                        p += 1
                        if f >> 4 == 1 + (us >> 3) * 5 and not b[to + dr]:
                            m[p] = f | to + dr << 7 | 0x80000
                            p += 1
            else:
                i = 8
                e = 16
                if t == 2:
                    i = 0
                    e = 8
                elif t == 3:
                    i = 12
                elif t == 4:
                    e = 12
                while i < e:
                    dd = d[i]
                    to = f + dd
                    while not to & 0x88:
                        v = b[to]
                        if v:
                            if v & 8 != us:
                                m[p] = f | to << 7 | ((v & 7) * 16 + 100 - t) << 20
                                p += 1
                            break
                        if not caps:
                            m[p] = f | to << 7
                            p += 1
                        if t == 2 or t == 6:
                            break
                        to += dd
                    i += 1
                if t == 6 and not caps:
                    r = s[1] >> (us >> 2)
                    if r & 3 and not int(attacked(f, us ^ 8)):
                        if r & 1 and not b[f + 1] and not b[f + 2] and not int(attacked(f + 1, us ^ 8)):
                            m[p] = f | f + 2 << 7 | 0x40000
                            p += 1
                        if r & 2 and not b[f - 1] and not b[f - 2] and not b[f - 3] and not int(attacked(f - 1, us ^ 8)):
                            m[p] = f | f - 2 << 7 | 0x40000
                            p += 1
        f += 1
        if f & 8:
            f += 8
    return p


@micropython.viper
def make(mv: int):
    b = ptr8(B)
    s = ptr32(S)
    u = ptr32(U)
    cr = ptr8(CR)
    f = mv & 127
    to = mv >> 7 & 127
    fl = mv >> 17 & 7
    pc = b[f]
    cap = b[to]
    us = pc & 8
    n = s[8]
    u[n] = cap | s[1] << 4 | s[2] << 8 | s[3] << 16
    s[8] = n + 1
    b[f] = 0
    b[to] = pc
    s[3] += 1
    s[2] = 127
    t = pc & 7
    if t == 1:
        s[3] = 0
        pr = mv >> 14 & 7
        if pr:
            b[to] = us | pr
        elif fl == 1:
            b[to + us * 4 - 16] = 0
        elif fl == 4:
            # the e.p. square only counts when a pawn stands ready to capture
            e = us ^ 9
            if (not (to - 1) & 0x88 and b[to - 1] == e) or (not (to + 1) & 0x88 and b[to + 1] == e):
                s[2] = (f + to) >> 1
    elif t == 6:
        s[4 + (us >> 3)] = to
        if fl == 2:
            if to > f:
                b[to + 1] = 0
                b[to - 1] = us | 4
            else:
                b[to - 2] = 0
                b[to + 1] = us | 4
    if cap:
        s[3] = 0
    s[1] &= cr[f] & cr[to]
    s[0] = us ^ 8


@micropython.viper
def unmake(mv: int):
    b = ptr8(B)
    s = ptr32(S)
    u = ptr32(U)
    n = s[8] - 1
    s[8] = n
    x = u[n]
    f = mv & 127
    to = mv >> 7 & 127
    fl = mv >> 17 & 7
    pc = b[to]
    us = pc & 8
    if mv >> 14 & 7:
        pc = us | 1
    b[f] = pc
    b[to] = x & 15
    if fl == 1:
        b[to + us * 4 - 16] = us ^ 9
    elif fl == 2:
        if to > f:
            b[to + 1] = us | 4
            b[to - 1] = 0
        else:
            b[to - 2] = us | 4
            b[to + 1] = 0
    if pc & 7 == 6:
        s[4 + (us >> 3)] = f
    s[1] = x >> 4 & 15
    s[2] = x >> 8 & 255
    s[3] = x >> 16
    s[0] = us


@micropython.viper
def evalu() -> int:
    # Material and piece-square tables, seen from the side to move.
    b = ptr8(B)
    t = ptr8(T)
    s = ptr32(S)
    v = ptr32(V)
    sc = 0
    ph = 0
    f = 0
    while f < 120:
        pc = b[f]
        if pc:
            k = pc & 7
            if pc & 8:
                sc -= v[k] + t[k * 128 + (f ^ 0x70)]
            else:
                sc += v[k] + t[k * 128 + f]
            if k > 1:
                ph += k
        f += 1
        if f & 8:
            f += 8
    if ph < 30:                         # endgame: the kings come to the centre
        f = s[4]
        k = s[5] ^ 0x70
        sc += t[896 + f] - t[768 + f] - t[896 + k] + t[768 + k]
    if s[0]:
        sc = 0 - sc
    return sc


@micropython.viper
def search(dp: int, al: int, be: int, p: int) -> int:
    # Alpha-beta; at depth 0 and below only captures are followed.
    s = ptr32(S)
    m = ptr32(M)
    n = s[6] + 1
    s[6] = n
    if not n & 255:
        tick()
    if s[7]:
        return 0
    us = s[0]
    if dp == 0 and int(attacked(s[4 + (us >> 3)], us ^ 8)):
        dp = 1                          # in check: look one ply further
    q = 0
    best = -32000
    if dp <= 0:
        q = 1
        best = int(evalu())
        if best >= be or dp < -7 or p > 1900:
            return best
        if best > al:
            al = best
    e = int(gen(p, q))
    i = p
    srt = 1
    while i < e:
        x = m[i]
        if srt:                         # pick the most promising move next
            j = i + 1
            k = i
            while j < e:
                if m[j] > x:
                    x = m[j]
                    k = j
                j += 1
            m[k] = m[i]
            m[i] = x
            if x < 0x100000:
                srt = 0
        make(x)
        if int(attacked(s[4 + (us >> 3)], us ^ 8)):
            unmake(x)
        else:
            q |= 2
            v = 0 - int(search(dp - 1, 0 - be, 0 - al, e))
            unmake(x)
            if v > best:
                best = v
                if v > al:
                    al = v
                    if v >= be:
                        break
        i += 1
    if not q:                           # no legal move: mate or stalemate
        if int(attacked(s[4 + (us >> 3)], us ^ 8)):
            return -29000 - dp
        return 0
    return best


@micropython.viper
def phash() -> int:
    # Key of the position for the repetition rule.
    b = ptr8(B)
    s = ptr32(S)
    h = s[0] + s[1] * 16 + s[2] * 256
    f = 0
    while f < 120:
        h = (h * 1000003 + b[f]) & 0x3fffffff
        f += 1
        if f & 8:
            f += 8
    return h


def in_check():
    return attacked(S[4 + (S[0] >> 3)], S[0] ^ 8)


def legal():
    # List of all legal moves (order score still in the upper bits).
    r = []
    us = S[0]
    for i in range(gen(0, 0)):
        mv = M[i]
        make(mv)
        if not attacked(S[4 + (us >> 3)], us ^ 8):
            r.append(mv)
        unmake(mv)
    return r


def tick():
    # Called by the search every 256 nodes.
    t = now()
    if t - t_end > 0:
        S[7] = 1
    if pbc:
        think_anim(t)


def think(ms, maxd, seen):
    # Best move found within ms milliseconds and maxd plies. seen: keys of
    # positions that were on the board before (repeating them counts as a draw).
    global t_end
    mvs = legal()
    for i in range(len(mvs) - 1, 0, -1):    # shuffle, then captures first
        j = random.getrandbits(8) % (i + 1)
        mvs[i], mvs[j] = mvs[j], mvs[i]
    mvs.sort(key=lambda m: -(m >> 20))
    t0 = now()
    t_end = t0 + ms
    S[6] = S[7] = 0
    best = mvs[0]
    for d in range(1, maxd + 1):
        al = -32000
        bm = 0
        for mv in mvs:
            make(mv)
            if phash() in seen:
                v = 0
            else:
                v = -search(d - 1, -32000, -al, 0)
            unmake(mv)
            if S[7]:
                break
            if v > al:
                al = v
                bm = mv
        if bm:                              # also keeps a move found before time ran out
            best = bm
            mvs.remove(bm)
            mvs.insert(0, bm)
        if S[7] or al > 28000 or len(mvs) < 2 or (now() - t0) * 4 > ms:
            break
    return best


# ---- display and game -------------------------------------------------

SAV = '/chess2000.sav'
HI = '/chess2000.hi'
LEVELS = ((1500, 2), (5000, 4), (12000, 6))     # thinking time in ms, depth limit
if pbc:
    KEY = pbc.MAGENTA
    WHITE = pbc.WHITE
    GOLD = pbc.rgb(255, 204, 90)
    DIM = pbc.rgb(150, 124, 96)
    RED = pbc.rgb(255, 80, 60)
    BG = pbc.rgb(26, 18, 14)
    ROW = pbc.rgb(92, 56, 30)
    CUR = pbc.rgb(60, 220, 255)
    PR = (pbc.pressed_right, pbc.pressed_left, pbc.pressed_up, pbc.pressed_down)
    WP = (pbc.was_pressed_right, pbc.was_pressed_left, pbc.was_pressed_up, pbc.was_pressed_down)
mode = 2            # 1 = against the computer, 2 = two players
human = 0           # colour of the player against the computer (0 white, 8 black)
level = 1
rep = an = 0


def flush():
    for f in WP:
        f()
    pbc.was_pressed_a()
    pbc.was_pressed_b()
    pbc.was_pressed_center()


def fire():
    a = pbc.was_pressed_a()
    return pbc.was_pressed_center() or a


def stick():
    # Direction just pressed or held long enough to repeat, else -1.
    global rep
    t = now()
    for d in range(4):
        if WP[d]():
            rep = t + 350
            return d
    for d in range(4):
        if PR[d]() and t - rep > 0:
            rep = t + 120
            return d
    return -1


def centre(s, y, col, bg=None, big=False):
    if big:
        pbc.text18(s, 120 - pbc.text18_width(s) // 2, y, col, bg)
    else:
        pbc.text12(s, 120 - pbc.text12_width(s) // 2, y, col, bg)


def frame(y, h):
    pbc.fill_rect(38, y, 164, h, BG)
    pbc.rect(38, y, 164, h, GOLD)
    pbc.rect(40, y + 2, 160, h - 4, ROW)


def menu(head, items, bot=0):
    # Small menu (bot: its lower edge); returns the index chosen with A, or -1 after B.
    n = len(items)
    h = 34 + n * 20
    y = bot - h if bot else 140 - h // 2
    frame(y, h)
    centre(head, y + 8, GOLD)
    flush()
    k = 0
    while True:
        for i in range(n):
            bg = ROW if i == k else BG
            pbc.fill_rect(46, y + 27 + i * 20, 148, 18, bg)
            centre(items[i], y + 30 + i * 20, WHITE if i == k else DIM, bg)
        while True:
            d = stick()
            if d > 1:
                k = (k + d * 2 - 5) % n
                pbc.tone(1200, 8)
                break
            if fire():
                pbc.tone(1600, 20)
                return k
            if pbc.was_pressed_b():
                return -1
            pbc.delay(20)


def draw(i):
    # Paint square i: wood, piece, marks.
    f = i & 7
    r = i >> 4
    k = (f + r & 1 ^ 1) * 4
    pc = B[i]
    if i == sel:
        k += 2
    elif i == chk:
        k += 3
    elif i in last:
        k += 1
    sq.blit(sheet, -k * 28, -56)
    if pc:
        sq.blit(sheet, 28 - (pc & 7) * 28, -(pc >> 3) * 28, KEY)
    for m in tgt:
        if m >> 7 & 127 == i:               # a square the chosen piece may go to
            if pc or m >> 17 & 1:
                sq.ellipse(14, 14, 12, 12, CUR)
                sq.ellipse(14, 14, 11, 11, CUR)
            else:
                sq.ellipse(14, 14, 4, 4, CUR, True)
            break
    if i == cur:
        sq.rect(0, 0, 28, 28, WHITE)
        sq.rect(1, 1, 26, 26, CUR)
        sq.rect(2, 2, 24, 24, CUR)
    pbc.show(sq, 8 + (7 - f if flip else f) * 28, 28 + (r if flip else 7 - r) * 28)


def board():
    for i in range(120):
        if not i & 8:
            draw(i)


def bars(msg='', col=0):
    # Both status lines, centred because the display corners are round: whose
    # move next to the board, the captured pieces in the outer row.
    cnt = [0] * 16
    for i in range(120):
        cnt[B[i]] += 1
    for c in (0, 8):
        top = (c == 8) != flip
        y = 0 if top else 252
        pbc.fill_rect(0, y, 240, 28, BG)
        a = []
        for t in (5, 4, 3, 2, 1):
            a += [t] * ((0, 8, 2, 2, 2, 1)[t] - cnt[t | c ^ 8])
        x = 118 - len(a) * 4
        for t in a:
            ic.blit(sheet, (1 - t - (c ^ 8) * 3 // 4) * 12, -84)
            pbc.show(ic, x, y + (1 if top else 13))
            x += 8
        s = ('White', 'Black')[c >> 3]
        k = DIM
        if S[0] == c:
            k = col if msg and col else GOLD
            s = msg or ('Your move' if mode == 1 else s + ' to move')
        centre(s, y + (15 if top else 1), k)


def think_anim(t):
    # Three dots behind "Thinking", driven by the search.
    global an
    k = t >> 8 & 3
    if k != an:
        an = k
        for i in range(3):
            pbc.fill_rect(123 + pbc.text12_width('Thinking') // 2 + i * 6, 23, 3, 3, GOLD if i < k else BG)


def new(fen):
    global hist, keys, last, sel, tgt, cur, flip, fen0, chk
    set_fen(fen)
    fen0 = fen
    hist = []
    keys = [phash()]
    last = tgt = ()
    sel = chk = -1
    flip = mode == 1 and human == 8
    cur = 100 if flip else 20


def push(mv):
    global last
    make(mv)
    hist.append(mv & 0xfffff)
    keys.append(phash())
    last = (mv & 127, mv >> 7 & 127)


def undo():
    # Take back one move, against the computer its reply as well.
    global last
    n = 2 if mode == 1 and S[0] == human else 1
    while n and hist:
        unmake(hist.pop())
        keys.pop()
        n -= 1
    last = (hist[-1] & 127, hist[-1] >> 7 & 127) if hist else ()


def save():
    try:
        with open(SAV, 'w') as f:
            f.write('%d %d %d\n%s\n%s' % (mode, human, level, fen0, ' '.join([str(m) for m in hist])))
    except Exception:
        pass


def resume():
    # Load the saved game by replaying its moves; False if there is none.
    global mode, human, level
    try:
        with open(SAV) as f:
            a = f.read().split('\n')
        mode, human, level = [int(x) for x in a[0].split()]
        new(a[1])
        for x in a[2].split():
            x = int(x)
            if x not in [m & 0xfffff for m in legal()]:
                break
            push(x)
        return True
    except Exception:
        return False


def read_hi():
    try:
        with open(HI) as f:
            r = [int(x) for x in f.read().split()]
        if len(r) == 3:
            return r
    except Exception:
        pass
    return [0, 0, 0]


def result(lg):
    # '' while the game goes on, else why it ended.
    if not lg:
        return 'Checkmate' if chk >= 0 else 'Stalemate'
    if S[3] >= 100:
        return '50-move rule'
    if keys.count(keys[-1]) > 2:
        return 'Repetition'
    if len(hist) > 900:
        return 'Move limit'
    a = [B[i] & 7 | (i + (i >> 4) & 1) << 3 for i in range(120) if B[i] and B[i] & 7 != 6]
    for x in a:                             # bare kings, one minor piece, or bishops of one colour
        if x & 7 != 3 and len(a) > 1 or x & 7 != 2 and x & 7 != 3 or x != a[0]:
            return ''
    return 'Not enough material'


def resel(s):
    # Select square s (-1: nothing) and repaint what changes.
    global sel, tgt
    old = [m >> 7 & 127 for m in tgt] + [sel, s]
    sel = s
    tgt = [m for m in lg if m & 127 == s]
    for i in old + [m >> 7 & 127 for m in tgt]:
        if i >= 0:
            draw(i)


def player():
    # The player's turn: returns the move, or 0 when B asks for the menu.
    global cur
    while True:
        d = stick()
        if d >= 0:
            n = cur + (1, -1, 16, -16)[d] * (-1 if flip else 1)
            if not n & 0x88:
                o = cur
                cur = n
                draw(o)
                draw(n)
        if fire():
            m = [x for x in tgt if x >> 7 & 127 == cur]
            if m:
                x = m[0]
                if x >> 14 & 7:
                    k = menu('Promote to', ('Queen', 'Rook', 'Bishop', 'Knight'))
                    board()
                    if k < 0:
                        continue
                    x = m[k]
                resel(-1)
                return x
            resel(cur)
            if sel >= 0 and not tgt:
                resel(-1)
                pbc.tone(180, 40)
            elif tgt:
                pbc.tone(900, 10)
        elif pbc.was_pressed_b():
            if sel < 0:
                return 0
            resel(-1)
        pbc.delay(15)


def game_over(res):
    w = S[0] ^ 8                            # the side that gave mate
    head = 'DRAW'
    if res == 'Checkmate':
        head = 'CHECKMATE'
        res = ('White', 'Black')[w >> 3] + ' wins'
    if mode == 1:
        k = 1
        if head != 'DRAW':
            k = 0 if w == human else 2
            res = ('You win!', '', 'Computer wins')[k]
        hi[k] += 1
        try:
            with open(HI, 'w') as f:
                f.write('%d %d %d' % tuple(hi))
        except Exception:
            pass
    try:
        os.remove(SAV)
    except Exception:
        pass
    good = head != 'DRAW' and (mode == 2 or w == human)
    pbc.led_green(good)
    pbc.led_red(mode == 1 and k == 2)
    for f in (523, 659, 784, 1047) if good else (392, 330, 262):
        pbc.tone(f, 110)
        pbc.delay(130)
    flush()
    k = 1
    while True:                             # B hides the panel to look at the board
        if k:
            frame(104, 72)
            centre(head, 112, GOLD, None, True)
            centre(res, 137, WHITE)
            centre('A: title   B: board', 154, DIM)
        else:
            board()
        while not pbc.was_pressed_b():
            if fire():
                pbc.leds_off()
                return
            pbc.delay(20)
        k ^= 1


def play():
    global lg, chk
    pbc.fill(BG)
    while True:
        gc.collect()
        lg = legal()
        chk = S[4 + (S[0] >> 3)] if in_check() else -1
        res = result(lg)
        pbc.led_red(chk >= 0 and not res)
        board()
        if res:
            bars(res if res == 'Checkmate' else 'Draw', RED)
            return game_over(res)
        if mode == 1 and S[0] != human:
            bars('Thinking')
            t = now()
            mv = think(LEVELS[level][0], LEVELS[level][1], keys)
            pbc.delay(max(0, 500 - now() + t))
            flush()
        else:
            bars('Check!' if chk >= 0 else '', RED)
            mv = player()
            if not mv:
                k = menu(NAME, ('Resume', 'Undo', 'New game', 'Exit to title'))
                if k == 3:
                    return
                if k == 1:
                    undo()
                elif k == 2:
                    new(START)
                if k > 0:
                    save()
                continue
        cap = B[mv >> 7 & 127] or mv >> 17 & 1
        push(mv)
        save()
        pbc.tone(330 if cap else 660, 40 if cap else 25)


def title():
    # Returns True when a game is set up, False to quit.
    global mode, human, level
    while True:
        for i in range(4):                  # the picture comes in four strips to save memory
            gc.collect()
            pbc.show(pbc.load_image('/chess2000_titel%d.png' % i, None), 0, i * 70)
        gc.collect()
        centre('Wins %d   Draws %d   Losses %d' % tuple(hi), 226, GOLD)
        centre('A: start   B: exit', 244, WHITE)
        flush()
        t = 0
        while not fire():
            if t % 16 == 0:
                centre('PRESS A', 202, WHITE if t & 16 else GOLD, None, True)
            if pbc.was_pressed_b():
                return False
            t += 1
            pbc.delay(30)
        try:
            open(SAV).close()
            it = ('Continue', '1 Player', '2 Players')
        except OSError:
            it = ('1 Player', '2 Players')
        k = menu(NAME, it, 224) + 3 - len(it)
        if k == 0 and resume():
            return True
        if k == 1:
            c = menu('Play as', ('White', 'Black', 'Random'), 224)
            if c < 0:
                continue
            k = menu('Level', ('Easy', 'Medium', 'Hard'), 224)
            if k < 0:
                continue
            mode = 1
            human = random.getrandbits(1) * 8 if c > 1 else c * 8
            level = k
        elif k == 2:
            mode = 2
        else:
            continue
        new(START)
        return True


def main():
    global sheet, sq, ic, hi
    gc.collect()
    sheet = pbc.load_image('/chess2000_figuren.png')
    sq = pbc.Canvas(28, 28)
    ic = pbc.Canvas(12, 14, transparent=KEY)
    try:
        while True:
            hi = read_hi()
            if not title():
                break
            play()
    finally:
        pbc.tone_off()
        pbc.leds_off()


if __name__ == '__main__':
    main()
