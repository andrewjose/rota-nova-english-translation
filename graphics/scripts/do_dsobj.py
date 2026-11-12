"""GRP/DSOBJ.DK4 and GRP/DSOBJR.DK4: raw 4bpp OBJ tiles (1D mapping, loaded to OBJ VRAM as-is).

DSOBJ (main OBJ, sea/port HUD):
  tiles   0..191  six 64x32 Common ring-menu buttons (X menu)  pal 0 = lit, pal 1 = dim; text = index 15
  tiles 368..383  16x16 compass glyphs E S W N (kanji)               white index 1, black index 15 shadow (+1,+1)
  tiles 384..391  16x16 date glyphs month/day (sea HUD date box)   same style as the digits (tiles 256..275)
DSOBJR tiles 185..280: three 64x32 sprites (192x32), "Press START or / touch the bottom screen" (Japanese),
  antialiased white text with a dark outline, ramp palette (index 1 = darkest, 15 = white)."""
import sys, os, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfxlib import FONTS
from PIL import Image, ImageFont, ImageDraw

class Spr:
    """index-space view of one 1D-mapped sprite inside a raw 4bpp tile buffer"""
    def __init__(self, buf, tile, w, h): self.b, self.t, self.w, self.h = buf, tile, w, h
    def _o(self, x, y):
        t = self.t + (y // 8) * (self.w // 8) + x // 8
        return t * 32 + (y % 8) * 4 + (x % 8) // 2, x & 1
    def get(self, x, y):
        o, s = self._o(x, y); return (self.b[o] >> (4 * s)) & 15
    def set(self, x, y, v):
        o, s = self._o(x, y); self.b[o] = (self.b[o] & (0x0f if s else 0xf0)) | (v << (4 * s))
    def clear(self):
        for y in range(self.h):
            for x in range(self.w): self.set(x, y, 0)
    def image(self, pal):
        im = Image.new('RGB', (self.w, self.h))
        for y in range(self.h):
            for x in range(self.w):
                v = self.get(x, y); im.putpixel((x, y), pal[v] if v else (255, 0, 255))
        return im

# palettes captured from the running game (only used for previews)
PAL_BTN = [(0,0,0),(64,40,0),(56,72,0),(64,80,8),(80,96,0),(88,120,8),(96,136,0),(112,112,56),(136,120,80),
           (176,176,120),(224,208,128),(240,216,120),(248,248,176),(248,248,208),(240,248,224),(248,248,248)]
PAL_HUD = [(0,0,0)] + [(248,248,248)] * 14 + [(8,0,0)]
PAL_RAMP = [(0,0,0),(8,0,0),(8,16,16),(24,32,32),(40,48,48),(56,64,64),(80,96,96),(96,112,120),(112,128,136),
            (128,144,152),(144,160,168),(152,176,184),(176,200,200),(184,216,216),(200,232,240),(208,248,248)]

# ring buttons, in tile order (tile = 32*i)
BUTTONS = ['System', 'Crew', 'Deck', 'Info', 'Chart', 'Items']   # kinou, suifu hensei, kanpan gamen, jouhou, kouroto, aitemu
BTN_FONT = (FONTS['dv'], 12)
BTN_AREA = (5, 4, 54, 19)      # interior that may hold new text (inclusive)
BTN_CLEAN = (4, 3, 55, 20)     # interior restored from the clean background (JP text reaches x=55)
BTN_CAP = (6, 16)              # rows the JP glyphs used; caps are centred on them

# 7x9 glyphs for the HUD (1 = white stroke); the shadow is added at (+1,+1)
HUD_GLYPHS = {
 '/': ['......#', '.....#.', '.....#.', '....#..', '...#...', '..#....', '.#.....', '.#.....', '#......'],
 'E': ['######.', '#......', '#......', '#......', '#####..', '#......', '#......', '#......', '######.'],
 'S': ['.####..', '#....#.', '#......', '#......', '.####..', '.....#.', '.....#.', '#....#.', '.####..'],
 'W': ['#.....#', '#.....#', '#.....#', '#..#..#', '#..#..#', '#..#..#', '#.#.#.#', '##...##', '#.....#'],
 'N': ['#.....#', '##....#', '#.#...#', '#.#...#', '#..#..#', '#...#.#', '#...#.#', '#....##', '#.....#'],
}

def hud_glyph(sp, ch, x0, y0, white=1, shadow=15):
    sp.clear()
    if ch is None: return
    rows = HUD_GLYPHS[ch]
    pts = {(x0 + i, y0 + j) for j, r in enumerate(rows) for i, c in enumerate(r) if c == '#'}
    for x, y in pts:
        q = (x + 1, y + 1)
        if q not in pts and q[0] < sp.w and q[1] < sp.h: sp.set(*q, shadow)
    for x, y in pts: sp.set(x, y, white)

def buttons(buf, log=print):
    sps = [Spr(buf, 32 * i, 64, 32) for i in range(6)]
    # every button has the same frame + diagonal gradient; per-pixel mode of non-text pixels restores it
    clean = {}
    for y in range(32):
        for x in range(64):
            vals = [s.get(x, y) for s in sps if s.get(x, y) != 15]
            clean[x, y] = collections.Counter(vals).most_common(1)[0][0] if vals else 15
    f = ImageFont.truetype(*BTN_FONT)
    x0, y0, x1, y1 = BTN_AREA
    cb = f.getbbox('H'); caph = cb[3] - cb[1]
    for sp, s in zip(sps, BUTTONS):
        cx0, cy0, cx1, cy1 = BTN_CLEAN
        for y in range(cy0, cy1 + 1):
            for x in range(cx0, cx1 + 1): sp.set(x, y, clean[x, y])
        L = Image.new('1', (64, 32), 0); d = ImageDraw.Draw(L); d.fontmode = '1'
        bb = f.getbbox(s); w = bb[2] - bb[0]
        if w > x1 - x0 + 1: log(f'  WARN button {s!r} {w}px too wide')
        tx = x0 + (x1 - x0 + 1 - w) // 2 - bb[0]
        ty = BTN_CAP[0] + (BTN_CAP[1] - BTN_CAP[0] + 1 - caph) // 2 - cb[1]
        d.text((tx, ty), s, font=f, fill=1)
        for y in range(32):
            for x in range(64):
                if L.getpixel((x, y)):
                    if not (x0 <= x <= x1 and y0 <= y <= y1): log(f'  WARN {s!r} pixel outside interior'); continue
                    sp.set(x, y, 15)
    return sps

def prompt(buf, lines=('Press START or', 'touch the bottom screen'), log=print):
    sps = [Spr(buf, 185 + 32 * i, 64, 32) for i in range(3)]
    W, H = 192, 32
    f = ImageFont.truetype(FONTS['libb'], 12)
    L = Image.new('L', (W, H), 0); d = ImageDraw.Draw(L)
    cb = f.getbbox('H')
    for i, (s, top, cx) in enumerate(zip(lines, (2, 17), (87, 86))):
        w = f.getlength(s)
        x = max(2, min(W - 3 - w, cx - w / 2))
        d.text((round(x), top - cb[1]), s, font=f, fill=255)
    A = L.load()
    a = lambda x, y: A[x, y] if 0 <= x < W and 0 <= y < H else 0
    for sp in sps: sp.clear()
    for y in range(H):
        for x in range(W):
            v = a(x, y)
            if v >= 40: idx = max(2, round(1 + 14 * v / 255))
            elif any(a(x + dx, y + dy) >= 100 for dx in (-1, 0, 1) for dy in (-1, 0, 1)): idx = 1
            else: continue
            if x in (0, W - 1) or y in (0, H - 1): log('  WARN prompt touches the edge')
            sps[x // 64].set(x % 64, y, idx)
    return sps

def run(fs, out, prev=None, log=print):
    pv = []
    # ---- DSOBJ
    F = 'GRP/DSOBJ.DK4'; src = open(os.path.join(fs, F), 'rb').read(); buf = bytearray(src)
    before = [Spr(bytearray(src), 32 * i, 64, 32).image(PAL_BTN) for i in range(6)]
    after = [s.image(PAL_BTN) for s in buttons(buf, log)]
    hb = [Spr(bytearray(src), t, 16, 16).image(PAL_HUD) for t in (368, 372, 376, 380, 384, 388)]
    # date box: month digit | 'tsuki' | day digits | 'nichi'  ->  "1/ 6", "12/20"
    hud_glyph(Spr(buf, 384, 16, 16), '/', 3, 1)   # x0=3 matches the shipped image
    hud_glyph(Spr(buf, 388, 16, 16), None, 0, 0)
    for t, ch in zip((368, 372, 376, 380), 'ESWN'):
        hud_glyph(Spr(buf, t, 16, 16), ch, 1, 1)
    ha = [Spr(buf, t, 16, 16).image(PAL_HUD) for t in (368, 372, 376, 380, 384, 388)]
    dst = os.path.join(out, F); os.makedirs(os.path.dirname(dst), exist_ok=True); open(dst, 'wb').write(buf)
    log(f'  {F}: 6 ring buttons, date month/day glyphs, compass E S W N')
    # ---- DSOBJR
    F = 'GRP/DSOBJR.DK4'; src = open(os.path.join(fs, F), 'rb').read(); buf = bytearray(src)
    def strip(b):
        im = Image.new('RGB', (192, 32))
        for i in range(3): im.paste(Spr(b, 185 + 32 * i, 64, 32).image(PAL_RAMP), (64 * i, 0))
        return im
    pb = strip(bytearray(src)); prompt(buf, log=log); pa = strip(buf)
    open(os.path.join(out, F), 'wb').write(buf)
    log(f'  {F}: "Press START or / touch the bottom screen" prompt')
    if prev:
        S = Image.new('RGB', (2 * 64 + 8 + 2 * 192 + 8, max(6 * 34, 2 * 34 + 6 * 18)), (40, 40, 40))
        for i, (b, a) in enumerate(zip(before, after)):
            S.paste(b, (0, i * 34)); S.paste(a, (68, i * 34))
        S.paste(pb, (144, 0)); S.paste(pa, (144, 34))
        for i, (b, a) in enumerate(zip(hb, ha)):
            S.paste(b, (144 + i * 20, 72)); S.paste(a, (144 + i * 20, 92))
        S.resize((S.width * 3, S.height * 3), Image.NEAREST).save(os.path.join(prev, 'GRP__DSOBJ.png'))

if __name__ == '__main__': run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
