#!/usr/bin/env python3
"""typeset_check.py - pixel-exact typesetting check for DK4 Rota Nova dialogue/message text.

Model (verified on the real printer 0x020D5404 in Unicorn, wrap on, rect 0..228):
  * pen x starts at 0; an ASCII byte advances by the VWF width table (VWF1 block in ITCM), an SJIS
    pair by 12 px; '\\n' starts a new line.
  * BEFORE drawing any char the printer checks  right <= x + 2*cell (cell = 6 px)  and, if true,
    forces a line break (auto-wrap, mid-word).  So with the 228 px dialogue box a char may only
    START at x <= 215; e.g. a run of 'm' wraps at 216 and a run of 'a' at 220.
  * the dialogue box (and MESFILE windows) is 228 px x 4 lines; more lines page like the JP text.
  * choice1 rows are menu items (no wrap; 252 px menu cap).
Names (F/I expander 0x02053914): [FI]=First, [FA]=Last, [FU]=First+' '+Middle+' '+Last (empty parts
  skipped), [FO]=Faction.  Defaults per scenario file (char-select screen, v0.3):
    SC0 Rafael / - / Castor / "Castor & Co."      SC1 Hodram / Joachim / Bergstron / "Bergstron Navy"
    SC2 Ril / - / Argot / "Argot & Co."           SC3 Maria / Huamei / Li / "Li Family"
  Worst case (name entry: 16 bytes for First/Middle/Last, 18 for Faction; widest glyph = 6 px, kana
  = 12 px per 2 bytes, so the same): First/Last 'M'x16 (96 px), Faction 'M'x18 (108 px), [FU] =
  First+' '+Last (196 px; a 3-part 16+16+16 [FU] is 296 px and cannot fit ANY line -> inherent).
  MESFILE %s: runtime text, measured as '000' (18 px) - not part of the worst case.

Reports per row (script.csv text/choice + MESFILE rows of messages.csv):
  overflow_default  forced auto-wrap with the default names of that scenario (MESFILE: all 4 heroes)
  overflow_worst    forced auto-wrap with worst-case names
  stranded          last line is a single word that would also fit on the line above
  leading_space     a line starts with a space (validate_extra WHITELIST / centred MESFILE rows exempt)
  span_break        a line break inside a protected span (glossary multi-word name, "quoted title",
                    name token + its trailing punctuation, [FI] [FA])
  menu_wide         choice1 item wider than 252 px
  slot_wide         names.csv row wider than the fixed slot of its group (W_SLOT)
API:
  table_from_arm9(arm9)            -> 96-byte width table (VWF1 block; all 6 if no VWF block)
  check(tr_dir, table)             -> (summary dict, list of issue dicts)
  rebalance(row_text, ctx, table, max_lines) -> new text or None (balanced re-break, worst-case safe)
CLI:
  python3 -I typeset_check.py <translation_dir> <arm9.bin|rom.nds> [--csv out.csv] [--fix out_dir]
    --fix writes rebalanced copies of script.csv/messages.csv to out_dir (only overflowing rows change)
"""
import csv, os, re, sys, struct

W_BOX = 228          # dialogue box width (harness trace2.py; kit replay)
CELL = 6             # printer cell width; wrap test = right <= x + 2*CELL
W_MENU = 252
W_SLOT = {'goods_categories': 48}   # names.csv groups drawn in a fixed-width slot (Plaza > Trends: 48 px, cut on the left)
SPACE_W = None       # set from table

DEFAULTS = {
    0: dict(I='Rafael', M='', A='Castor', O='Castor & Co.'),
    1: dict(I='Hoodlum', M='Joakim', A='Bergstrom', O='Bergstrom Navy'),
    2: dict(I='Lil', M='', A='Argot', O='Argot & Co.'),
    3: dict(I='Maria', M='Huamei', A='Li', O='Li Family'),
}
WORST = dict(I='M' * 16, M='', A='M' * 16, O='M' * 18)
PCT_S = '000'
TOK = re.compile(r'\[(F[AIOU]|IC)\]')

# ------------------------------------------------------------------ widths
def table_from_arm9(arm9):
    """width table (chars 0x20..0x7F) as installed in a built arm9 (VWF1 block); all 6 if none."""
    a = bytes(arm9)
    ls, le, ds = struct.unpack_from('<3I', a, 0xB4C); p = ds - 0x02000000
    for o in range(ls - 0x02000000, le - 0x02000000, 12):
        ram, size, bss = struct.unpack_from('<3I', a, o)
        if 0x01FF8000 <= ram < 0x01FFA000:
            d = a[p:p + size]; i = d.find(b'VWF1')
            while i >= 0 and i % 4: i = d.find(b'VWF1', i + 1)
            if i >= 0: return bytes(d[i + 32:i + 32 + 96])
        p += size
    return bytes([6] * 96)

def table_for_original(arm9_orig):
    """the table a VWF build will install (vwf + font_descender punctuation update)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import vwf, font_descender_patch
    a = bytearray(arm9_orig); vwf.apply_vwf(a); font_descender_patch.apply(a)
    return table_from_arm9(a)

def adv(ch, tbl):
    o = ord(ch)
    if 0x20 <= o < 0x80: return tbl[o - 0x20]
    return 12 if o > 0xFF else 6

def text_w(s, tbl): return sum(adv(c, tbl) for c in s)

def expand(text, names):
    """CSV english -> on-screen string (\\n -> newline, tokens -> names, %s -> '000')"""
    def rep(m):
        t = m.group(1)
        if t == 'IC': return 'I'
        if t == 'FU': return ' '.join(x for x in (names['I'], names['M'], names['A']) if x)
        return names[t[1]]
    return TOK.sub(rep, text).replace('%s', PCT_S).replace('\\n', '\n')

def simulate(s, tbl, W=W_BOX):
    """-> (lines[(text, px)], forced_breaks). Mirrors the printer's wrap test."""
    lines = []; cur = ''; x = 0; forced = 0
    for c in s:
        if c == '\n':
            lines.append((cur, x)); cur = ''; x = 0; continue
        if W <= x + 2 * CELL:
            lines.append((cur, x)); cur = ''; x = 0; forced += 1
        cur += c; x += adv(c, tbl)
    lines.append((cur, x))
    return lines, forced

def line_fits(s, tbl, W=W_BOX):
    """one explicit line (no '\\n'): every char starts at x < W - 12"""
    x = 0
    for c in s:
        if W <= x + 2 * CELL: return False
        x += adv(c, tbl)
    return True

# ------------------------------------------------------------------ rows
def hero_of(file):
    m = re.search(r'SC(\d)', file or '')
    return int(m.group(1)) if m else None

def contexts(row):
    """name sets the row is shown with by default"""
    h = hero_of(row.get('file'))
    return [DEFAULTS[h]] if h is not None else list(DEFAULTS.values())

def rows_of(tr_dir):
    out = []
    for r in csv.DictReader(open(os.path.join(tr_dir, 'script.csv'), encoding='utf-8-sig')):
        out.append(dict(src='script', key='%s|%s|%s|%s' % (r['file'], r['block'], r['ins'], r['slot']),
                        vkey='%s,%s,%s,%s' % (r['file'].replace('data/', '').replace('.DK4', ''), r['block'], r['ins'], r['slot']),
                        file=r['file'], kind=r['kind'], jp=r['japanese'], en=r['english']))
    for r in csv.DictReader(open(os.path.join(tr_dir, 'messages.csv'), encoding='utf-8-sig')):
        if r['file'] != 'COMMON/MESFILE.DK4': continue
        out.append(dict(src='mes', key='MESFILE|%s|%s' % (r['entry'], r['index']), vkey='MES:%s,%s' % (r['entry'], r['index']),
                        entry=int(r['entry']), file=r['file'], kind='mes', jp=r['japanese'], en=r['english']))
    return out

def _whitelist():
    try:
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'validate_extra.py')
        src = open(p, encoding='utf-8').read()
        wl = eval(re.search(r'WHITELIST = (set\(\[.*?\]\))', src, re.S).group(1))
        mc = eval(re.search(r'MSG_CENTERED = (\{.*?\})', src).group(1))
        return wl, mc
    except Exception:
        return set(), {36, 37, 38}

def _protected(tr_dir):
    spans = set()
    g = os.path.join(tr_dir, '..', 'glossary.csv')
    if os.path.exists(g):
        for r in csv.DictReader(open(g, encoding='utf-8-sig')):
            e = r['english'].strip()
            if r['category'] == 'term' or not (2 <= len(e.split()) <= 4) or len(e) > 30: continue
            if not e[0].isupper() or '(' in e: continue
            spans.add(e)
    return sorted(spans, key=len, reverse=True)

SPAN_RE = [re.compile(r'\[FI\]\\n\[FA\]'), re.compile(r'\[F[AIOU]\]\\n[.,!?\'"]'),
           re.compile(r'"[A-Z][\w\'-]*(?: [\w\'-]+)?\\n[\w\'-]+(?: [\w\'-]+)?"')]   # short quoted title (<= 3 words)

_SPAN_CACHE = {}
def span_breaks(en, spans):
    hits = [m.group(0) for rx in SPAN_RE for m in rx.finditer(en)]
    if '\\n' in en and spans:
        key = id(spans)
        if key not in _SPAN_CACHE:
            _SPAN_CACHE[key] = re.compile(r'(?<![A-Za-z])(?:' + '|'.join(re.escape(x) for x in spans) + r')(?![A-Za-z])')
        flat = en.replace('\\n', ' ')
        pos = 0; nl = set()
        for part in en.split('\\n')[:-1]:
            pos += len(part); nl.add(pos); pos += 1
        for m in _SPAN_CACHE[key].finditer(flat):
            if any(m.start() < q < m.end() for q in nl): hits.append(m.group(0))
    return hits

# ------------------------------------------------------------------ check
def check_row(r, tbl, wl=(set(), set()), spans=()):
    en = r['en']
    if not en.strip(): return []
    iss = []
    if r['kind'] == 'choice1':
        for ctx in contexts(r) + [WORST]:
            s = expand(en, ctx)
            if text_w(s, tbl) > W_MENU:
                iss.append(('menu_wide', '%d px' % text_w(s, tbl))); break
        return iss
    dmax = 0; dforced = 0
    for ctx in contexts(r):
        lines, f = simulate(expand(en, ctx), tbl); dforced = max(dforced, f)
        dmax = max(dmax, max(w for _, w in lines))
    if dforced: iss.append(('overflow_default', '%d px, %d forced break(s)' % (dmax, dforced)))
    if TOK.search(en.replace('[IC]', '')):
        lines, f = simulate(expand(en, WORST), tbl)
        if f: iss.append(('overflow_worst', '%d px, %d forced break(s)' % (max(w for _, w in lines), f)))
    L = en.split('\\n')
    if len(L) > 1:
        last = L[-1].strip()
        prev = L[-2].rstrip()
        if last and ' ' not in last and prev and prev[-1] not in '.!?)"' and not prev.endswith('...'):
            if all(line_fits(expand(prev + ' ' + last, ctx), tbl) for ctx in contexts(r) + [WORST]):
                iss.append(('stranded', last))
    exempt = r['vkey'] in wl[0] or (r['src'] == 'mes' and r['entry'] in wl[1])
    if not exempt and any(l.startswith(' ') for l in L):
        iss.append(('leading_space', ''))
    for h in span_breaks(en, spans):
        iss.append(('span_break', h))
    return iss

def check(tr_dir, tbl):
    wl = _whitelist(); spans = _protected(tr_dir)
    out = []
    for r in rows_of(tr_dir):
        for kind, det in check_row(r, tbl, wl, spans):
            out.append(dict(key=r['key'], issue=kind, detail=det, english=r['en']))
    p = os.path.join(tr_dir, 'names.csv')
    for r in csv.DictReader(open(p, encoding='utf-8-sig')) if os.path.exists(p) else ():
        cap = W_SLOT.get(r['group'])
        if cap and text_w(r['english'], tbl) > cap:
            out.append(dict(key='names|' + r['offset'], issue='slot_wide', detail='%d px in %d' % (text_w(r['english'], tbl), cap), english=r['english']))
    summ = {}
    for i in out: summ[i['issue']] = summ.get(i['issue'], 0) + 1
    return summ, out

def summary_line(summ):
    keys = ['overflow_default', 'overflow_worst', 'stranded', 'leading_space', 'span_break', 'menu_wide', 'slot_wide']
    return ', '.join('%s %d' % (k, summ.get(k, 0)) for k in keys)

# ------------------------------------------------------------------ rebalance
NB = '\x01'          # glue: "[FI] [FA]" never breaks
TARGET = 200         # balanced-breaking target width (px, default names)
MAXCH = 42           # validate.py line limit (half-width units, name token = 8)

def _strip(w): return w.strip('"\'.,!?;:()')

def _words(en, spans=()):
    """words of a row + set of word indices after which the original text had a line break.
    "[FI] [FA]", glossary multi-word names and short "Quoted Titles" are glued into one word."""
    t = re.sub(r'\[FI\] \[FA\]', '[FI]' + NB + '[FA]', en)
    raw = []                                            # (word, break_after)
    lines = t.split('\\n')
    for li, line in enumerate(lines):
        ws = line.split()
        raw += [[w, False] for w in ws]
        if li < len(lines) - 1 and raw: raw[-1][1] = True
    sp_words = [sp.split() for sp in spans]
    out = []; i = 0
    while i < len(raw):
        take = 1
        for sw in sp_words:
            m = len(sw)
            if i + m <= len(raw) and [_strip(w) for w, _ in raw[i:i + m]] == sw[:-1] + [_strip(raw[i + m - 1][0])] \
                    and _strip(raw[i + m - 1][0]) == sw[-1] and raw[i][0].lstrip('"(').startswith(sw[0]):
                take = max(take, m); break
        w0 = raw[i][0]
        if take == 1 and re.match(r'"[A-Z]', w0) and not re.search(r'"[.,!?]*$', w0[1:]):
            for j in range(i + 1, min(len(raw), i + 4)):
                if '"' in raw[j][0]:
                    if len(' '.join(w for w, _ in raw[i:j + 1])) <= 24: take = j - i + 1
                    break
        out.append([NB.join(w for w, _ in raw[i:i + take]), raw[i + take - 1][1]])
        i += take
    words = [w for w, _ in out]
    brk = set(k for k, (_, b) in enumerate(out) if b)
    return words, brk

def _line(words, i, j): return ' '.join(words[i:j]).replace(NB, ' ')

def _cost_break(w):
    """bonus for ending a line with word w"""
    if re.search(r'(\.\.\.|[.!?])["\')]*$', w): return -2500
    if re.search(r'[,;:]["\')]*$', w): return -900
    if re.fullmatch(r'\[F[AIOU]\]', w): return 300           # do not leave a bare name at a line end
    if w.lower() in ('a', 'an', 'the', 'i', 'of', 'to', 'my', 'your', 'and', 'in'): return 1500
    return 0

def rebalance(en, ctxs, tbl, max_lines, spans=()):
    r = _rebalance(en, ctxs, tbl, max_lines, spans)
    return r if r is not None or not spans else _rebalance(en, ctxs, tbl, max_lines, ())

def _rebalance(en, ctxs, tbl, max_lines, spans):
    """balanced re-break of a whole row (Knuth-Plass style DP over word breaks):
    every line must fit (printer wrap rule) for every ctx in ctxs; cost = squared slack against TARGET
    with the FIRST ctx (default names) for all but the last line, bonuses for breaking after sentence /
    clause punctuation and for keeping an original break, penalties for extra lines and a one-word
    last line. Line count = current .. max_lines. -> new english or None."""
    words, brk = _words(en, spans)
    n = len(words); cur = en.count('\\n') + 1
    if n == 0: return en
    fits = {}; wdef = {}
    def ok(i, j):
        if (i, j) not in fits:
            t = _line(words, i, j)
            fits[(i, j)] = (all(line_fits(expand(t, c), tbl) for c in ctxs)
                            and len(TOK.sub('Xxxxxxxx', t)) <= MAXCH)
            wdef[(i, j)] = text_w(expand(t, ctxs[0]), tbl)
        return fits[(i, j)]
    best = None
    for k in range(1, max_lines + 1):
        if k > n: break
        INF = float('inf'); D = {(0, 0): (0.0, None)}
        for line in range(1, k + 1):
            for j in range(line, n - (k - line) + 1):
                b = (INF, None)
                for i in range(line - 1, j):
                    if (i, line - 1) not in D or not ok(i, j): continue
                    c = D[(i, line - 1)][0]
                    if line < k:
                        sl = ((TARGET - wdef[(i, j)]) / 4.0) ** 2 if wdef[(i, j)] < TARGET else 0
                        c += sl / 4 if _cost_break(words[j - 1]) <= -2500 else sl
                        c += _cost_break(words[j - 1]) + (-600 if (j - 1) in brk else 0)
                    else:
                        if j - i == 1 and k > 1: c += 3000
                    if c < b[0]: b = (c, i)
                if b[1] is not None: D[(j, line)] = b
        if (n, k) not in D: continue
        cost = D[(n, k)][0] + 2500 * max(0, k - cur) + 800 * max(0, cur - k)
        out = []; j = n
        for line in range(k, 0, -1):
            i = D[(j, line)][1]; out.append(_line(words, i, j)); j = i
        if best is None or cost < best[0]: best = (cost, '\\n'.join(out[::-1]))
    return None if best is None else best[1]

OVERRIDE = {   # hand-set breaks where the balanced DP gives an awkward result
    '...\\nYou must be [FU].': '...\\nYou must be\\n[FU].',
}

def fix_dir(tr_dir, tbl, out_dir, log=print):
    """write rebalanced script.csv/messages.csv to out_dir; returns (changed, failed) lists"""
    os.makedirs(out_dir, exist_ok=True); changed = []; failed = []; spans = _protected(tr_dir)
    for name in ('script.csv', 'messages.csv'):
        rows = list(csv.DictReader(open(os.path.join(tr_dir, name), encoding='utf-8-sig')))
        for r in rows:
            if name == 'messages.csv' and r['file'] != 'COMMON/MESFILE.DK4': continue
            if name == 'script.csv' and r['kind'] == 'choice1': continue
            en = r['english']
            if not en.strip(): continue
            rr = dict(file=r['file'])
            ctxs = contexts(rr) + ([WORST] if TOK.search(en.replace('[IC]', '')) else [])
            if all(line_fits(expand(l, c), tbl) for l in en.split('\\n') for c in ctxs): continue
            mx = max(4, len(r['japanese'].split('\\n')))
            new = OVERRIDE.get(en) or rebalance(en, ctxs, tbl, mx, spans)
            key = '%s|%s' % (r['file'], '|'.join(r[k] for k in (('block', 'ins', 'slot') if name == 'script.csv' else ('entry', 'index'))))
            if new is None: failed.append((key, en)); log('  CANNOT rebalance', key, '|', en)
            else:
                changed.append((key, en, new)); r['english'] = new
        with open(os.path.join(out_dir, name), 'w', newline='', encoding='utf-8-sig') as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    return changed, failed

def _load_table(p):
    b = open(p, 'rb').read()
    if p.endswith('.nds'):
        import ndspy.rom
        rom = ndspy.rom.NintendoDSRom(b)
        t = table_from_arm9(rom.arm9)
        return t if t != bytes([6] * 96) else table_for_original(rom.arm9)
    return table_from_arm9(b)

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('tr'); ap.add_argument('arm9_or_rom')
    ap.add_argument('--csv'); ap.add_argument('--fix'); ap.add_argument('-v', action='store_true')
    a = ap.parse_args()
    tbl = _load_table(a.arm9_or_rom)
    if a.fix:
        ch, fl = fix_dir(a.tr, tbl, a.fix)
        print('rebalanced %d rows, %d need rewording' % (len(ch), len(fl)))
        for k, o, n in ch: print('  %s\n    - %s\n    + %s' % (k, o, n))
        a.tr = a.fix
    summ, iss = check(a.tr, tbl)
    if a.v:
        for i in iss: print('%-17s %-34s %s | %s' % (i['issue'], i['key'], i['detail'], i['english'][:80]))
    if a.csv:
        with open(a.csv, 'w', newline='', encoding='utf-8-sig') as fh:
            w = csv.DictWriter(fh, fieldnames=['key', 'issue', 'detail', 'english']); w.writeheader(); w.writerows(iss)
    print('typeset_check:', summary_line(summ))
