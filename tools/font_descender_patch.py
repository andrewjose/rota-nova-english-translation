#!/usr/bin/env python3
"""font_descender_patch.py - give the half-width ASCII font real descenders (g j p q y , ;).

Finding: NOT a renderer clip. The glyph fetch 0x020D1820 copies 11 bytes per glyph
(font 0x02125A60, stride 11, first glyph 0x21) and zeroes byte 11; DrawString's per-char
routine 0x020D16B4 draws all 11 rows (cmp #0xb) into a 12 px line pitch. The font DATA puts
the baseline on the last row (row 10) - caps occupy rows 2-10 - so there is no room below the
baseline and g/j/p/q/y/,/; are squashed upward (same as the original Japanese ROM's font).

Fix (data only, no code, widths unchanged so the VWF table stays valid):
  * every glyph except '_' moves up 1 row (row 0 is blank in all 95 glyphs, so nothing is lost);
    baseline becomes row 9, row 10 is free for descenders;
  * g j p q y , ; are redrawn with 1-row descenders inside their original ink columns.
Text sits 1 px higher in its line; 11-row cell, 12 px pitch and all box sizes are unchanged.

Punctuation (v0.3, DH02/DRIL-011/DH08), applied in the same call after the descender step:
  * '~' was a flat bar on row 0 (JIS X 0201 overline) -> a real tilde at mid x-height (rows 4-6);
  * '"' and "'" were slanted closing marks (so opening quotes looked like closing ones) ->
    neutral straight marks on rows 1-3 (cap top). Their VWF advance (VWF1 width table) is
    updated to the new ink width + 1 if the table holds the old VWF value (fixed-width builds
    keep 6 px). '`' '^' '*' and the rest were checked and are fine.

Usage: import font_descender_patch; font_descender_patch.apply(arm9_bytearray)
Applies to the v0.1 VWF font or (v0.3.1, --no-vwf) the original fixed-width font (or a font that
already has either step); refuses unknown font bytes; idempotent. Must run after vwf (it reads/updates the VWF1 width table).
"""
import hashlib

FONT = 0x125A60            # arm9 file offset (RAM 0x02125A60)
N, STRIDE = 0x7F - 0x21 + 1, 11

def _rows(*pats):
    return bytes(sum(0x80 >> i for i, ch in enumerate(p) if ch == '#') for p in pats)

E = '......'
NEW = {   # rows 0..10, baseline = row 9
    'g': _rows(E, E, E, E, '.###', '#..#', '#..#', '#..#', '.###', '...#', '###.'),
    'p': _rows(E, E, E, E, '###.', '#..#', '#..#', '#..#', '###.', '#...', '#...'),
    'q': _rows(E, E, E, E, '.###', '#..#', '#..#', '#..#', '.###', '...#', '...#'),
    'y': _rows(E, E, E, E, '#..#', '#..#', '#..#', '#..#', '.###', '...#', '###.'),
    'j': _rows(E, '#', E, E, '#', '#', '#', '#', '#', '#', '#'),
    ',': _rows(E, E, E, E, E, E, E, E, '##', '.#', '#.'),
    ';': _rows(E, E, '##', E, E, E, E, E, '##', '.#', '#.'),
}

def _glyph(a, c): o = FONT + (ord(c) - 0x21) * STRIDE; return bytes(a[o:o + STRIDE])

def _lo(g):
    m = 0
    for v in g: m |= v
    return min([i for i in range(8) if m & (0x80 >> i)] + [0])

def _new(a, c, fixed):
    """redrawn glyph; in the fixed-width (original, not left-aligned) font it keeps the original
    glyph's left ink column (j: 2, ';': 1, others 0) so it stays centred in its 6 px cell"""
    return bytes(v >> _lo(_glyph(a, c)) for v in NEW[c]) if fixed else NEW[c]

def build(a, fixed=False):
    out = bytearray()
    for k in range(N):
        c = chr(0x21 + k); g = _glyph(a, c)
        if c in NEW: out += _new(a, c, fixed)
        elif c == '_': out += g
        else:
            assert g[0] == 0, 'row 0 used by %r' % c
            out += g[1:] + b'\0'
    return bytes(out)

def _inkcols(b):
    m = 0
    for v in b: m |= v
    return max([i + 1 for i in range(8) if m & (0x80 >> i)] + [0])

PUNCT = {   # rows 0..10, baseline = row 9 (same grid as NEW)
    '~': _rows(E, E, E, E, '.#...', '#.#.#', '...#.', E, E, E, E),
    '"': _rows(E, '#.#', '#.#', '#.#', E, E, E, E, E, E, E),
    "'": _rows(E, '#', '#', '#', E, E, E, E, E, E, E),
}
PUNCT_OLD = {   # SHA-1 of the v0.1/v0.2 glyphs (after the descender shift) that the punctuation step replaces
    '~': '96b8f8697246026855a8b53f2766e6c337f2bd1e',
    '"': '069729bb39dd6312ba9affc54feb57c383746eb2',
    "'": '7983dfeef8affba6719c17e8796fc119d9d7f904',
}

def _vwf_table(a):
    """file offset of the VWF1 width table (chars 0x20..0x7F) in the ITCM autoload block, or None."""
    import struct
    ls, le, ds = struct.unpack_from('<3I', a, 0xB4C); p = ds - 0x02000000
    for o in range(ls - 0x02000000, le - 0x02000000, 12):
        ram, size, bss = struct.unpack_from('<3I', a, o)
        if 0x01FF8000 <= ram < 0x01FFA000:
            d = bytes(a[p:p + size]); i = d.find(b'VWF1')
            while i >= 0 and i % 4: i = d.find(b'VWF1', i + 1)
            return None if i < 0 else p + i + 32          # magic + 7 instructions of vwf_w
        p += size
    return None

def _punct(a):
    done = []
    tbl = _vwf_table(a)
    for c, new in PUNCT.items():
        o = FONT + (ord(c) - 0x21) * STRIDE; cur = bytes(a[o:o + STRIDE])
        if cur == new: continue
        if hashlib.sha1(cur).hexdigest() != PUNCT_OLD[c]: raise SystemExit('font: unexpected glyph %r at 0x02125A60; refusing' % c)
        a[o:o + STRIDE] = new; done.append(c)
        if tbl is not None:
            t = tbl + ord(c) - 0x20
            if a[t] == _inkcols(cur) + 1: a[t] = _inkcols(new) + 1   # VWF advance; fixed 6 stays
    return ''.join(done)

def apply(arm9):
    a = arm9
    res = dict(already=True)
    if _glyph(a, 'p') != NEW['p']:          # descender step not applied yet
        cur = bytes(a[FONT:FONT + N * STRIDE])
        h = hashlib.sha1(cur).hexdigest()
        if h not in (V01_SHA1, ORIG_SHA1):
            raise SystemExit('ASCII font at 0x02125A60 is neither the v0.1 VWF font nor the original; refusing')
        fixed = h == ORIG_SHA1            # --no-vwf build: original fixed-width font
        new = build(a, fixed)
        for c in NEW:   # widths (ink columns) must not grow, VWF width table stays valid
            assert _inkcols(_new(a, c, fixed)) <= _inkcols(_glyph(a, c)), c
        a[FONT:FONT + N * STRIDE] = new
        res = dict(already=False, bytes=len(new), glyphs_redrawn=''.join(NEW))
    p = _punct(a)
    if p: res['already'] = False; res['punct_redrawn'] = p
    return res

V01_SHA1 = '86774ba759f7a811e58ad13723fe6897b3ee57ea'
ORIG_SHA1 = '818785bd2d8caf4649b1a3ad79ec0c66b7be9cd8'   # original JP font (fixed width; --no-vwf builds)
if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read()); print(apply(a)); open(sys.argv[2], 'wb').write(a)
