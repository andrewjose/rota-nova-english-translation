"""Japanese UI text inside the About Online PC-game screenshots, and the two town lanterns (v0.3.3).

_pxl/online/Online24, 27, 31, 33.pxl (8bpp 256x192): the windows, balloons and chat lines of the screenshots.
_pxl/kbj04.pxl (tavern lantern) and kbj08.pxl (inn lantern), 8bpp.
The CERO rating badge in Online00.pxl is left as it is on purpose (2026-12-22): a certification mark.

Method: text pixels = pixels that differ from the local background by more than a threshold; they are refilled by
diffusion (Laplace) from the untouched pixels around them, so windows keep their own texture; then the English is
drawn with the tiny font below. Only palette entries the image already uses are written. The palette is unchanged.
"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *

# 5 px caps, 4 px x-height, 1 px descender. Drawn for this project (not from the game).
G = {
'A':'.#. #.# ### #.# #.#','B':'##. #.# ##. #.# ##.','C':'.## #.. #.. #.. .##','D':'##. #.# #.# #.# ##.','E':'### #.. ##. #.. ###','F':'### #.. ##. #.. #..',
'G':'.## #.. #.# #.# .##','H':'#.# #.# ### #.# #.#','I':'# # # # #','J':'..# ..# ..# #.# .#.','K':'#.# #.# ##. #.# #.#','L':'#.. #.. #.. #.. ###',
'M':'#...# ##.## #.#.# #...# #...#','N':'#..# ##.# #.## #..# #..#','O':'.#. #.# #.# #.# .#.','P':'##. #.# ##. #.. #..','Q':'.#. #.# #.# ### .##','R':'##. #.# ##. #.# #.#',
'S':'.## #.. .#. ..# ##.','T':'### .#. .#. .#. .#.','U':'#.# #.# #.# #.# ###','V':'#.# #.# #.# #.# .#.','W':'#...# #...# #.#.# #.#.# .#.#.','X':'#.# #.# .#. #.# #.#','Y':'#.# #.# .#. .#. .#.','Z':'### ..# .#. #.. ###',
'a':'... .## #.# #.# .##','b':'#.. ##. #.# #.# ##.','c':'.. .# #. #. .#','d':'..# .## #.# #.# .##','e':'... .#. ### #.. .##','f':'.# #. ## #. #.','g':'... .## #.# .## ..# ##.',
'h':'#.. ##. #.# #.# #.#','i':'# . # # #','j':'.# .. .# .# .# #.','k':'#.. #.# ##. ##. #.#','l':'# # # # #','m':'..... ####. #.#.# #.#.# #.#.#','n':'... ##. #.# #.# #.#','o':'... .#. #.# #.# .#.',
'p':'... ##. #.# #.# ##. #..','q':'... .## #.# #.# .## ..#','r':'.. .# #. #. #.','s':'.. .# #. .# #.','t':'#. ## #. #. .#','u':'... #.# #.# #.# .##','v':'... #.# #.# #.# .#.','w':'..... #...# #.#.# #.#.# .#.#.',
'x':'... #.# .#. .#. #.#','y':'... #.# #.# .## ..# ##.','z':'... ### .#. #.. ###','.':'. . . . #',',':'.. .. .. .. .# #.','!':'# # # . #','?':'##. ..# .#. ... .#.',"'":'# # . . .',':':'. # . # .','-':'... ... ### ... ...',
'1':'.# ## .# .# .#','2':'##. ..# .#. #.. ###','3':'##. ..# .#. ..# ##.',
}
SP = 2                                              # space = 2 px + the gaps around it
def gl(c): return [r for r in G[c].split()]
def tw(s):
    w = 0
    for c in s: w += (SP if c == ' ' else len(gl(c)[0])) + 1
    return w - 1

WHITE, BLUE, GREY, NAVY, INK = (250, 250, 250), (128, 164, 250), (176, 190, 206), (8, 20, 56), (28, 28, 40)

def box_med(im, x, y, rx, ry, rect, dark):
    """background estimate: the mean of the calmer third (darkest for light text, brightest for dark text) near (x,y)"""
    x0, y0, x1, y1 = rect
    v = sorted(lum(im.px(i, j)) for j in range(max(y0, y - ry), min(y1, y + ry) + 1) for i in range(max(x0, x - rx), min(x1, x + rx) + 1))
    n = max(1, len(v) // 3); v = v[:n] if dark else v[-n:]
    return sum(v) / len(v)

def wipe(im, rect, dark=True, thr=16, grow=1, rx=6, ry=3, full=False):
    """remove text inside rect (x0,y0,x1,y1 inclusive); full = refill the whole rect"""
    x0, y0, x1, y1 = rect
    M = set()
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            d = lum(im.px(x, y)) - (0 if full else box_med(im, x, y, rx, ry, rect, dark))
            if full or (d if dark else -d) > thr: M.add((x, y))
    if grow and not full:
        M |= {(x + i, y + j) for x, y in M for i in (-1, 0, 1) for j in (-1, 0, 1) if x0 <= x + i <= x1 and y0 <= y + j <= y1}
    W, H = im.p.w, im.p.h; val = {}
    order = sorted(M, key=lambda t: (t[1], t[0]))
    for x, y in order:                              # start value: nearest clean pixels on the row
        got = []
        for s in (-1, 1):
            i = x + s
            while 0 <= i < W and (i, y) in M: i += s
            if 0 <= i < W and x0 - 1 <= i <= x1 + 1: got.append((abs(i - x), im.px(i, y)))
        if not got: got = [(1, im.px(x, y0 - 1 if y0 else y1 + 1))]
        t = sum(1 / g[0] for g in got); val[x, y] = [sum(g[1][c] / g[0] for g in got) / t for c in range(3)]
    for _ in range(60):
        for x, y in order:
            nb = [(x + i, y + j) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= x + i < W and 0 <= y + j < H]
            nb = [val[q] if q in val else im.px(*q) for q in nb]
            val[x, y] = [sum(n[c] for n in nb) / len(nb) for c in range(3)]
    for (x, y), v in val.items(): im.p.set(x, y, im.nearest(tuple(int(c + .5) for c in v), im.used))
    return len(M)

def put(im, x, y, s, col=WHITE, shadow=None, outline=None):
    """y = top row of the capitals"""
    pts = set()
    for c in s:
        if c == ' ': x += SP + 1; continue
        g = gl(c)
        for j, r in enumerate(g):
            for i, p in enumerate(r):
                if p == '#': pts.add((x + i, y + j))
        x += len(g[0]) + 1
    if outline:
        for a, b in {(a + i, b + j) for a, b in pts for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))} - pts:
            if 0 <= a < im.p.w and 0 <= b < im.p.h: im.p.set(a, b, im.nearest(outline, im.used))
    if shadow:
        for a, b in {(a + 1, b + 1) for a, b in pts} - pts:
            bg = im.px(a, b); im.p.set(a, b, im.nearest(tuple(int(q * (1 - shadow)) for q in bg), im.used))
    for a, b in pts: im.p.set(a, b, im.nearest(col, im.used))
    return x - 1

def ctr(im, x0, x1, y, s, col, **k):
    w = tw(s)
    if w > x1 - x0 + 1: raise SystemExit('online ui: %r is %d px, slot %d' % (s, w, x1 - x0 + 1))
    put(im, x0 + (x1 - x0 + 1 - w) // 2, y, s, col, **k)

def plate(im, x0, y0, x1, y1):
    """light label plate, 7 rows (the JP one is 4-5 rows, too low for 5 px capitals): its own light colour, corners cut"""
    v = sorted((lum(im.px(x, y)), im.p.get(x, y)) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)); c = v[int(len(v) * .85)][1]
    for y in range(y0 - 2, y0 + 5):
        for x in range(x0 - 1, x1 + 2):
            if not (y in (y0 - 2, y0 + 4) and x in (x0 - 1, x1 + 1)): im.p.set(x, y, c)

CHAT = (2, 159, 146, 183)
CHAT_Y = (159, 165, 171, 177)                       # four lines of 6 px (the JP window has five of 5 px)
def chat(im, lines, thr=16):
    wipe(im, CHAT, thr=thr)
    for y, (who, s) in zip(CHAT_Y, lines):
        if who is None:
            assert tw(s) <= 142, s; put(im, 3, y, s, BLUE, shadow=.35); continue
        assert tw(who) <= 38 and tw(s) <= 103, (who, s, tw(who), tw(s))
        if who: put(im, 3, y, who, shadow=.35); put(im, 41, y, ':', GREY)
        put(im, 44, y, s, shadow=.35)

def o24(im):
    wipe(im, (11, 3, 34, 8), rx=8, thr=30); ctr(im, 9, 36, 3, 'PROFILE', WHITE)
    wipe(im, (41, 3, 75, 8), dark=False); put(im, 42, 3, 'Your information', NAVY)
    wipe(im, (137, 42, 182, 58), thr=12)
    put(im, 137, 41, 'Local pirate', shadow=.35); put(im, 137, 47, 'No company', GREY, shadow=.35); put(im, 137, 53, 'Royal knight', shadow=.35)
    for y, s in ((61, 'STATUS'), (96, 'ASSETS')):
        plate(im, 131, y + 1, 155, y + 4); ctr(im, 131, 155, y, s, INK)
    wipe(im, (176, 106, 190, 112)); put(im, 177, 107, 'None', shadow=.35)
    plate(im, 194, 122, 205, 125); ctr(im, 193, 206, 121, 'Exit', INK)
    chat(im, (('Local boy', 'Scary seas! So many pirates!'), ('Drunkard', "Turn back! Ottoman waters!"),
              ('Clerk', 'Setting sail?'), (None, 'Supplies restocked.')))

def balloon(im, x0, y0, x1, y1, lines, y):
    w = im.nearest((255, 255, 255), im.used)
    for j in range(y0, y1 + 1):
        for i in range(x0, x1 + 1): im.p.set(i, j, w)
    for k, s in enumerate(lines): ctr(im, x0, x1, y + 6 * k, s, INK)

def o27(im):
    wipe(im, (8, 1, 26, 6), full=True); put(im, 10, 2, 'Lisbon', outline=(40, 40, 60))
    balloon(im, 47, 66, 79, 75, ('Thanks!',), 68); balloon(im, 68, 78, 100, 87, ('A steal!',), 80)
    balloon(im, 105, 106, 133, 111, ('Hello!',), 106); balloon(im, 220, 68, 251, 77, ('Keep in', 'touch.'), 67)
    chat(im, (('Zappy', 'A steal!'), (None, 'PurpleRose bowed to Zappy.'), ('Fernando', 'Hello!'), ('PurpleRose', 'Thanks!')))
    wipe(im, (229, 186, 253, 191), rx=10); ctr(im, 229, 253, 186, 'INPUT', WHITE)

def o31(im):
    wipe(im, (1, 1, 28, 6), full=True); put(im, 3, 2, 'Byrsa Hill', outline=(40, 40, 60))
    wipe(im, (35, 107, 103, 126), thr=14)
    put(im, 36, 107, 'Julian', BLUE); put(im, 36, 113, 'These ruins must be those of Carthage,'); put(im, 36, 119, 'razed by Rome.')
    chat(im, (('Julian', 'Yes. What we dug up here'), ('', 'all but confirms it.'), ('Julian', 'These ruins must be those'), ('', 'of Carthage, razed by Rome.')))

def o33(im):
    wipe(im, (11, 3, 46, 8), rx=8, thr=30); ctr(im, 11, 46, 3, 'QUEST', WHITE)
    wipe(im, (53, 3, 103, 8), dark=False); put(im, 54, 3, 'Quest information', NAVY)
    S = dict(shadow=.35)
    wipe(im, (69, 44, 81, 48), dark=False, thr=10, rx=8); put(im, 69, 44, 'Info', INK)
    wipe(im, (96, 44, 108, 48), dark=False, thr=10, rx=8); put(im, 97, 44, 'Log', INK)
    for r, x, y, s in (((67, 37, 101, 42), 68, 37, 'Port Assault Order'), ((175, 37, 193, 42), 176, 37, 'No limit'),
                       ((68, 51, 80, 56), 68, 51, 'ATK'), ((89, 51, 110, 56), 90, 51, 'Spain'), ((118, 51, 132, 56), 119, 51, 'DEF'), ((140, 51, 161, 56), 140, 51, 'Portugal'),
                       ((70, 57, 109, 62), 70, 57, 'City'), (None, 85, 57, 'Casablanca'), ((80, 63, 102, 67), 81, 63, 'Off Lisbon'), ((80, 68, 113, 72), 81, 68, 'Gibraltar'),
                       ((127, 63, 140, 68), 128, 63, 'Wins'), ((152, 63, 162, 68), 153, 63, 'Pts'),
                       ((69, 92, 90, 96), 70, 92, 'Even match!'), ((69, 97, 79, 102), 70, 98, 'Win'), ((69, 105, 82, 109), 70, 105, 'Inf.'),
                       ((136, 92, 149, 97), 137, 92, 'All'), ((136, 99, 149, 104), 137, 99, '1st'), ((136, 105, 149, 109), 137, 105, '2nd'), ((136, 110, 149, 115), 137, 110, '3rd')):
        if r: wipe(im, r)
        put(im, x, y, s, **S)
    for x0, x1, y, s in ((127, 147, 58, 'SOLO'), (70, 90, 87, 'TOTAL'), (136, 156, 87, 'WINS')):
        plate(im, x0, y, x1, y + 3); ctr(im, x0, x1, y - 1, s, INK)
    plate(im, 178, 121, 195, 124); ctr(im, 177, 196, 120, 'Stats', INK)
    plate(im, 200, 121, 210, 124); ctr(im, 199, 211, 120, 'Exit', INK)
    chat(im, (('Tavera', 'You may not do this alone.'), ('', 'Form a fleet with allies!'), (None, 'Quest accepted.'), (None, 'Bernard struck a victory pose.')))

# 7 px capitals for the lanterns
B = {'A':'.##. #..# #..# #### #..# #..# #..#','L':'#.. #.. #.. #.. #.. #.. ###','E':'#### #... #... ###. #... #... ####','I':'### .#. .#. .#. .#. .#. ###','N':'#..# ##.# ##.# #.## #.## #..# #..#'}
def bigword(im, cx, y, s, col, shade=None):
    g = [B[c].split() for c in s]; x = cx - (sum(len(k[0]) + 1 for k in g) - 1) // 2; pts = set()
    for k in g:
        pts |= {(x + i, y + j) for j, r in enumerate(k) for i, p in enumerate(r) if p == '#'}; x += len(k[0]) + 1
    if shade:
        for a, b in {(a + i, b + j) for a, b in pts for i, j in ((1, 0), (0, 1), (1, 1))} - pts:
            im.p.set(a, b, im.nearest(tuple(int(q * shade) for q in im.px(a, b)), im.used))
    for a, b in pts: im.p.set(a, b, im.nearest(col, im.used))

def ale(im):
    """tavern lantern: smooth the red paper between its own rims, lighter towards the middle, then ALE"""
    P = im.p; rows = {}
    for y in range(15, 38):
        xs = [x for x in range(P.w) if lum(im.px(x, y)) > 26]; rows[y] = (max(12, min(xs)), min(35, max(xs)))
    src = {(x, y): im.px(x, y) for y in rows for x in range(P.w)}
    for y, (a, b) in rows.items():
        l = [sum(src[a + i, y][c] for i in (1, 2)) / 2 for c in range(3)]; r = [sum(src[b - i, y][c] for i in (1, 2)) / 2 for c in range(3)]
        if lum(l) - lum(r) > 25: l = r                # a stroke end touches the rim: use the other rim
        elif lum(r) - lum(l) > 25: r = l
        if not 17 <= y <= 36: continue
        for x in range(a + 3, b - 2):
            t = (x - a) / (b - a); g = 2.718281828 ** (-((x - 24) / 6.5) ** 2 - ((y - 25.5) / 9.5) ** 2)
            v = [(l[c] * (1 - t) + r[c] * t) * (1 - .6 * g) + (196, 88, 84)[c] * .6 * g for c in range(3)]
            P.set(x, y, im.nearest(tuple(int(k) for k in v), im.used))
    bigword(im, 24, 23, 'ALE', (250, 236, 205), .5)

def inn(im):
    """inn lantern: refill the paper under the brush strokes, then INN"""
    clean_plate(im, 17, 26, 38, 41, margin=1, frac=.88, seed=4)
    bigword(im, 28, 30, 'INN', (110, 52, 30))

JOBS = [('_pxl/online/Online24.pxl', o24), ('_pxl/online/Online27.pxl', o27), ('_pxl/online/Online31.pxl', o31), ('_pxl/online/Online33.pxl', o33),
        ('_pxl/kbj04.pxl', ale), ('_pxl/kbj08.pxl', inn)]

def run(fs, out, prev=None, log=print):
    for F, fn in JOBS:
        im = Img(os.path.join(fs, F)); before = im.image()
        im.used = tuple(sorted(set(im.p.pix)))       # only palette entries this picture already uses
        fn(im)
        dst = os.path.join(out, F); os.makedirs(os.path.dirname(dst), exist_ok=True); im.save(dst)
        if prev: preview(before, im.image(), os.path.join(prev, F.replace('/', '__') + '.png'), 4)
    log('online ui + lanterns: %d' % len(JOBS))
