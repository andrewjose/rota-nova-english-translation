"""About Online slideshow (Title > Extras > About Online), MO11.

_pxl/online/Online50-62.pxl: 4bpp 256x192 caption overlays for the bottom screen (index 0 = transparent,
index 15 = white). JP: 1-bit white 11x11 kanji, lines every 14 px, left edge x=39/40, block centred
around y~89. English: the game's own half-width font as the VWF build draws it (font bytes 0x02125A60 +
VWF1 width table, derived from YOUR original arm9 at build time by gfxlib.vwf_font()), same colour and 1-px index-1 outline, same left edge,
same 14 px pitch, block centred on the JP block's centre. '#' draws the JP heading square (5x5).
_pxl/online/Online00.pxl: 8bpp ad page. Only the two small Japanese lines under the logo are redrawn
("Windows-ban" / "kuwashiku wa kaki URL no koushiki saito de"); logos, rating mark and URL are untouched.
"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *

FONT = WID = None   # set in run() from gfxlib.vwf_font() (not stored in this repository)
PITCH, LEFT, MAXR = 14, 40, 246

CAPTIONS = {
 50: ["Become the captain of a sailing ship",
      "and set out across the endless ocean",
      "of an online world!"],
 51: ["Team up with other players,",
      "or overcome it all on your own.",
      "Every meeting and every adventure",
      "brings a new story!"],
 52: ["Seek out new ports and trade goods,",
      "or just hunt pirates all day long.",
      "You act of your own free will.",
      "You can even get a bounty on your head!"],
 53: ["Open up new waters to sail",
      "and set off on greater adventures.",
      "Dive right into seas full of",
      "thrills and spectacle!"],
 54: ["There are about 50 jobs to choose from.",
      "Gain experience to change jobs.",
      "Grow your character any way you like!"],
 55: ["# Adventure #",
      "Countless mysteries lie hidden",
      "in this vast world...",
      "Seek out ruins and treasures,",
      "and chase great discoveries!"],
 56: ["# Trade #",
      "Deal in hundreds of trade goods.",
      "Buy and sell to move the market!",
      "When you find rare goods,",
      "open a bazaar and start selling!"],
 57: ["# Combat #",
      "Use cannon fire and boarding",
      "to protect explorers and merchants!",
      "Of course, players can also band",
      "together as pirates!!"],
 58: ["On your travels, many meetings with",
      "event characters await you.",
      "Each nation you serve unfolds",
      "its own story!"],
 59: ["Your actions shape the world!",
      "In great sea battles for national pride,",
      "your vote may decide which port",
      "comes under attack!"],
 60: ["Call out to players you meet",
      "and form a fleet together.",
      "Use your members' skills to",
      "solve riddles and fight pirates."],
 61: ["Ships come in all sizes and types.",
      "Customize materials, guns, sails,",
      "crests and more as you please!"],
 62: ["The Pyramids, the Leaning Tower of Pisa...",
      "ruins and cities built in full 3D.",
      "A boundless stage for adventure",
      "spreads out before your eyes!"],
}
LOGO_LINES = ("Windows Edition", "Details at the official site:")

def adv(ch):
    if ch == '#': return 7
    return WID[ord(ch) - 0x20]

def width(s): return sum(adv(c) for c in s)

def draw_line(set_px, x, y, s):
    for c in s:
        if c == '#':
            for j in range(3, 8):
                for i in range(5): set_px(x + i, y + j)
        elif c != ' ':
            o = (ord(c) - 0x21) * 11
            for j in range(11):
                r = FONT[o + j]
                for k in range(8):
                    if r >> (7 - k) & 1: set_px(x + k, y + j)
        x += adv(c)

def caption(fs, out, prev, n):
    F = '_pxl/online/Online%02d.pxl' % n
    im = Img(os.path.join(fs, F)); before = im.image(); p = im.p
    assert p.bpp == 4 and p.pal[15] == 0xFFFF and p.pal[0] == 0 and p.pal[1] == 0x8000
    ink = [y for y in range(p.h) if any(p.get(x, y) for x in range(p.w))]
    centre = (ink[0] + ink[-1]) / 2
    for y in range(p.h):
        for x in range(p.w): p.set(x, y, 0)
    lines = CAPTIONS[n]
    top = round(centre - (PITCH * (len(lines) - 1) + 11) / 2)
    def set_px(x, y):
        assert 0 <= x < p.w and 0 <= y < p.h; p.set(x, y, 15)
    for i, s in enumerate(lines):
        if LEFT + width(s) > MAXR: raise SystemExit('online caption %d too wide: %r (%d px)' % (n, s, width(s)))
        draw_line(set_px, LEFT, top + i * PITCH, s)
    # JP glyphs carry a 1-px orthogonal outline in index 1 (opaque black 0x8000); index 0 is transparent
    W, H = p.w, p.h
    edge = [(x, y) for y in range(H) for x in range(W) if p.get(x, y) == 0 and any(
        0 <= x + dx < W and 0 <= y + dy < H and p.get(x + dx, y + dy) == 15 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]
    for x, y in edge: p.set(x, y, 1)
    dst = os.path.join(out, F); os.makedirs(os.path.dirname(dst), exist_ok=True); im.save(dst)
    if prev: preview(before, im.image(), os.path.join(prev, F.replace('/', '__') + '.png'), 2)

def logo(fs, out, prev):
    F = '_pxl/online/Online00.pxl'
    im = Img(os.path.join(fs, F)); before = im.image(); p = im.p
    white = im.nearest((255, 255, 255))
    # the two JP lines sit on plain white: x 66-206, y 145-167 (URL starts at y 169, logos are outside)
    for y in range(145, 168):
        for x in range(62, 208):
            r, g, b = im.px(x, y)
            p.set(x, y, white)
    L = render_mask(p.w, p.h, [LOGO_LINES[0]], 'dvb', 9, (62, 145, 146, 10))
    draw_outlined(im, L, (16, 16, 24), boost=1.3)
    L = render_mask(p.w, p.h, [LOGO_LINES[1]], 'dvb', 9, (62, 157, 146, 10))
    draw_outlined(im, L, (16, 16, 24), boost=1.3)
    dst = os.path.join(out, F); os.makedirs(os.path.dirname(dst), exist_ok=True); im.save(dst)
    if prev: preview(before, im.image(), os.path.join(prev, F.replace('/', '__') + '.png'), 2)

def run(fs, out, prev=None, log=print):
    global FONT, WID
    FONT, WID = vwf_font()
    for n in sorted(CAPTIONS): caption(fs, out, prev, n)
    logo(fs, out, prev)
    log('online: %d captions + logo page' % len(CAPTIONS))
