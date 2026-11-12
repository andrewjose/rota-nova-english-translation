#!/usr/bin/env python3
"""help_wrap.py - build-time word wrap for English HELP pages (DK4 Rota Nova, VWF build).

The patched HELP layout (vwf.py, 0x0207CE1C) wraps by width only: after any byte that brings the
pen to x >= 241 px it starts a new row, so English words are split mid-word.  This module inserts
explicit '\n' at word boundaries so that the game's own width wrap never triggers.

    wrap_text(csv_text) -> csv_text   (CSV notation: '\\n' = newline, links {label:N})
    rows(csv_text)      -> list of on-screen rows (str) as the game will lay them out
    check(csv_text)     -> list of problems (rows > MAX_ROWS, row wider than the wrap limit)

Model of the layout (verified against the ARM code and in the emulator):
  * pen x in px; ASCII advance = VWF width table (vwf.make_font), SJIS = 12 px;
  * a row breaks after the byte that makes x >= 241 (a following '\n' is then swallowed);
  * a link label is moved whole to the next row if it would pass x > 241;
  * the text surface holds 10 rows (0-9, title included): anything drawn on row 10+ overruns
    the 256x128 surface (y = row*12) and corrupts the HELP screen (page fails to open / dead links).
Lines are filled greedily up to LIMIT px (prefix before the last glyph < 241, i.e. the game's
wrap is never reached).  Words wider than a line are split at the last glyph that fits.
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
WRAP = 241           # cmp r9,#0xf1 in the patched layout
MAX_ROWS = 10        # rows 0..9 fit in the 256x128 text surface (row pitch 12)
_TBL = None             # VWF advance table for 0x20..0x7F (set_arm9 / set_fixed)

def _table():
    if _TBL is None:
        raise RuntimeError('help_wrap: call set_arm9(original_arm9) or set_fixed() first')
    return _TBL

def set_arm9(arm9_bytes):
    """width table = vwf.make_font() of the ORIGINAL (unpatched) arm9, exactly what vwf.py installs."""
    global _TBL
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import vwf
    _TBL = vwf.make_font(bytearray(arm9_bytes), True)[1]

def set_fixed():
    """--no-vwf builds: every ASCII byte is 6 px."""
    global _TBL
    _TBL = bytes([6] * 96)

def cw(ch):
    """advance of one character (str) in px"""
    b = ch.encode('cp932')
    if len(b) == 2: return 12
    c = b[0]
    t = _table()
    return t[c - 0x20] if 0x20 <= c < 0x80 else 6

TOKEN = re.compile(r'\{[^{}:]*:\d+\}|\\n|.', re.S)

def _tokens(text):
    """split a CSV-notation line into atoms: ('n',) newline, ('l', label, raw) link, ('c', ch)"""
    out = []
    for m in TOKEN.finditer(text):
        s = m.group(0)
        if s == '\\n': out.append(('n', s))
        elif s.startswith('{') and len(s) > 2: out.append(('l', s[1:s.rindex(':')], s))
        else: out.append(('c', s))
    return out

def _wlist(atom):
    """per-glyph widths of an atom"""
    if atom[0] == 'c': return [cw(atom[1])]
    if atom[0] == 'l': return [cw(c) for c in atom[1]]
    return []

def _fits(x, ws):
    """can glyph widths ws be appended at pen x without the game wrapping before the last one?"""
    for w in ws[:-1]:
        x += w
        if x >= WRAP: return False
    return True

def wrap_text(text):
    paras = text.split('\\n')
    out = []
    for p in paras:
        out.append(_wrap_para(p))
    return '\\n'.join(out)

def _wrap_para(p):
    atoms = _tokens(p)
    # group into words: a word = maximal run of non-space atoms (links are part of words)
    words = []; cur = []
    for a in atoms:
        if a[0] == 'c' and a[1] == ' ':
            words.append(cur); cur = []
        else:
            cur.append(a)
    words.append(cur)
    lines = []; line = ''; x = 0; first = True
    sp = cw(' ')
    for wd in words:
        ws = [w for a in wd for w in _wlist(a)]
        raw = ''.join(a[-1] if a[0] == 'l' else a[1] for a in wd)
        if first:
            add_ws = ws
        else:
            add_ws = [sp] + ws
        if _fits(x, add_ws + [0]) or (not ws and _fits(x, add_ws)):
            line += ('' if first else ' ') + raw; x += sum(add_ws); first = False
            continue
        # does not fit: break before the word
        if not first and _fits(0, ws + [0]):
            lines.append(line); line = raw; x = sum(ws); continue
        # word longer than a line (or first word): split by glyph; links are never split
        if not first:
            # try to put part of it on the current line only if it is plain text
            lines.append(line); line = ''; x = 0
        for a in wd:
            aw = _wlist(a)
            if line and not _fits(x, aw + [0]):
                lines.append(line); line = ''; x = 0
            line += a[-1] if a[0] == 'l' else a[1]; x += sum(aw)
        first = False
    lines.append(line)
    return '\\n'.join(lines)

def rows(text):
    """simulate the game layout on CSV text; returns list of row strings (links shown as labels)"""
    R = [[]]; x = 0; swallow = False
    for a in _tokens(text):
        if a[0] == 'n':
            if swallow: swallow = False; continue
            R.append([]); x = 0; continue
        swallow = False
        if a[0] == 'l':
            st = x
            for c in a[1]:
                x += cw(c)
                if x > WRAP: x -= st; st = 0; R.append([])
            R[-1].append('{' + a[1] + '}')
        else:
            R[-1].append(a[1]); x += cw(a[1])
        if x >= WRAP:
            R.append([]); x = 0; swallow = True
    out = [''.join(r) for r in R]
    while out and out[-1] == '': out.pop()
    return out

def wrap_checked(text, where=''):
    """wrap + check; raises ValueError if the page cannot fit the HELP surface."""
    w = wrap_text(text); p = check(w)
    if p: raise ValueError('HELP %s: %s' % (where, '; '.join(p)))
    return w

def natural_breaks(text):
    """rows that the game breaks by width (not by an explicit newline)"""
    n = 0; x = 0
    for a in _tokens(text):
        if a[0] == 'n': x = 0; continue
        if a[0] == 'l':
            st = x
            for c in a[1]:
                x += cw(c)
                if x > WRAP: x -= st; st = 0; n += 1
        else: x += cw(a[1])
        if x >= WRAP: n += 1; x = 0
    return n

def check(text):
    probs = []
    r = rows(text)
    if len(r) > MAX_ROWS: probs.append('%d rows (max %d)' % (len(r), MAX_ROWS))
    nb = natural_breaks(text)
    if nb: probs.append('%d width-forced breaks remain' % nb)
    return probs

if __name__ == '__main__':
    import csv
    src = sys.argv[1]
    set_arm9(open(sys.argv[2], 'rb').read())   # original (Japanese) arm9.bin
    bad = 0
    for r in csv.DictReader(open(src, encoding='utf-8-sig')):
        if r['file'] != 'COMMON/HELP.DK4' or not r['english'].strip(): continue
        w = wrap_text(r['english']); p = check(w)
        if p:
            bad += 1; print(r['index'], p)
    print('pages with problems:', bad)
