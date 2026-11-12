"""Boot logo 3 (FLS/logo.fls entry 3): "Rikoeishon Geemu" (katakana) -> TEXT (Koei's own
romanisation of the brand is "Recoeition", change TEXT if that spelling is wanted).

logo.fls: 4 entries; 1-3 are 256x192 4bpp linear frames (LZ10, 256x256 buffers), shown full screen after the Koei logo and
"AN EIJI FUKUZAWA PRODUCTION". Entry 3 palette (LZ10, all literals): index 1 = black background,
2..15 = grey ramp ascending to the brightest (the game fades it in through the palette). JP text ink:
x 39-214, y 83-108, thin upright sans. The English is drawn with DejaVu Sans Condensed, anti-aliased by
mapping coverage a -> index 1 + round(14 a), centred on the JP ink box.
"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from flscodec import FLS, lz10_dec, lz10_enc, replace_blob
from gfxlib import FONTS
from PIL import Image, ImageFont, ImageDraw

F = 'FLS/logo.fls'; ENTRY = 3; W, H = 256, 256   # entry says 256x192; the buffer is 256x256 (rows 192+ unused)
TEXT = 'A REKOEITION GAME'
FONT, SIZE = 'dvc', 22
CX, CY = (39 + 214) / 2, (85 + 106) / 2

def render():
    f = ImageFont.truetype(FONTS[FONT], SIZE)
    bb = f.getbbox(TEXT)
    L = Image.new('L', (W, H), 0); d = ImageDraw.Draw(L)
    cap = f.getbbox('H')
    x = round(CX - (bb[2] - bb[0]) / 2) - bb[0]
    y = round(CY - (cap[3] - cap[1]) / 2) - cap[1]
    d.text((x, y), TEXT, font=f, fill=255)
    A = L.load(); px = bytearray(W * H)
    for j in range(W * H):
        px[j] = 1 + round(14 * A[j % W, j // W] / 255)
    xs = [j % W for j in range(W * H) if px[j] > 1]
    assert min(xs) >= 8 and max(xs) <= W - 9, (min(xs), max(xs))
    return bytes(px[2 * i] | (px[2 * i + 1] << 4) for i in range(W * H // 2))

def preview_img(raw):
    im = Image.new('L', (W, H)); p = im.load()
    for j in range(W * H):
        p[j % W, j // W] = max(0, ((raw[j // 2] >> (4 * (j & 1))) & 15) - 1) * 18
    return im

def run(fs, out, prev=None, log=print):
    src = open(os.path.join(fs, F), 'rb').read()
    fl = FLS(src); e = fl.ents[ENTRY]
    assert e[0] == 0 and e[1] == W and e[2] == 192
    old = lz10_dec(fl.blobs[ENTRY][1]); assert len(old) == W * H // 2
    raw = render(); comp = lz10_enc(raw); assert lz10_dec(comp) == raw
    data = replace_blob(src, ENTRY, 'img', comp)
    assert lz10_dec(FLS(data).blobs[ENTRY][1]) == raw
    dst = os.path.join(out, F); os.makedirs(os.path.dirname(dst), exist_ok=True); open(dst, 'wb').write(data)
    if prev:
        s = Image.new('L', (W, 2 * H + 4), 128); s.paste(preview_img(old), (0, 0)); s.paste(preview_img(raw), (0, H + 4))
        s.resize((W * 2, s.height * 2), Image.NEAREST).save(os.path.join(prev, 'FLS__logo.fls.png'))
    log(f'  {F}#{ENTRY}: "{TEXT}" ({len(fl.blobs[ENTRY][1])} -> {len(comp)} bytes, file {len(src)} -> {len(data)})')
