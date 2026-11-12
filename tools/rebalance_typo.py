#!/usr/bin/env python3
"""rebalance_typo.py <tr_dir> <rom.nds> [--dry] [--only KEY]
Re-breaks every row that typeset_check flags as 'stranded' or 'span_break' (in place in <tr_dir>).
Balanced breaking: DP over word breaks minimising sum of squared slack (all lines, default names),
with the printer wrap rule (typeset_check.line_fits) as a hard constraint for the default names AND the
worst-case names (if the row has name tokens), the validate.py 42-unit limit and <= max(4, current lines).
Protected spans (no break inside): [FI] [FA]; glossary multi-word names (typeset_check._protected);
quoted titles <= 4 words; number/%s + its unit; title + name ("Admiral [FU]", "Captain Rocco").
Hard: no stranded one-word last line (unless the line above ends a sentence).
Fallback levels: drop title glue, then number glue, then the 'keep sentence breaks' preference.
Whitelisted deliberate layouts (validate_extra WHITELIST, MESFILE 36-38) and rows with leading-space
lines are never touched. Rows it cannot solve are listed (exit code 0; HAND list printed)."""
import csv, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import typeset_check as tc

W = 216
TITLES = set('Admiral Captain Capt. King Queen Lord Lady Sir Prince Princess Emperor Empress Sultan Governor '
             'General Commander Master Mr. Mrs. Ms. Dr. Father Saint St. Don Dona Madame Count Duke Baron Pope '
             'Bishop Chief Sheikh Shogun Lieutenant Mate Brother Sister Uncle Aunt Grandpa Granny Old'.split())
WEAK = set('a an the of to my your our his her their its and in for with at by on from as'.split())
CONJ = set('and but or so because since while when if that which who where until unless though although '
           'than before after once then yet nor'.split())
SENT = re.compile(r'(\.\.\.|[.!?])["\')]*$')
CLAUSE = re.compile(r'([,;:]|--)["\')]*$')

def protected_gaps(words, spans_rx):
    """-> dict gap_index -> level ; gap k = between words[k] and words[k+1].
    level 3 = must (tokens, glossary, quotes), 2 = number+unit, 1 = title+name"""
    flat = ' '.join(words)
    starts = []; p = 0
    for w in words: starts.append(p); p += len(w) + 1
    gpos = {starts[k + 1] - 1: k for k in range(len(words) - 1)}     # char index of the space
    res = {}
    def mark(a, b, lvl):
        for q, k in gpos.items():
            if a < q < b: res[k] = max(res.get(k, 0), lvl)
    for m in re.finditer(r'\[FI\] \[FA\]', flat): mark(m.start(), m.end(), 3)
    if spans_rx:
        for m in spans_rx.finditer(flat): mark(m.start(), m.end(), 3)
    for m in re.finditer(r'"([^"]*)"', flat):                         # quoted titles / short quotes
        if 1 <= len(m.group(1).split()) <= 4: mark(m.start(), m.end(), 3)
    for k in range(len(words) - 1):
        a, b = words[k], words[k + 1]
        if re.fullmatch(r'[$(]?(\d[\d,.]*|%s)', a) and re.match(r'[a-z]', b): res[k] = max(res.get(k, 0), 2)
        if (a.strip('("') in TITLES and (a == 'St.' or a[-1] not in ',.!?;:')
                and re.match(r'(\[F[AIOU]\]|[A-Z])', b)): res[k] = max(res.get(k, 0), 1)
    return res

PCT_WORST = 'M' * 18       # runtime %s (fleet/company/port/ship name): checker uses '000', we stay safe

def fits_all(t, ctxs, tbl):
    if not all(tc.line_fits(tc.expand(t, c), tbl) for c in ctxs): return False
    if '%s' in t:
        for c in ctxs:
            if not tc.line_fits(tc.expand(t.replace('%s', PCT_WORST), c), tbl): return False
    return True

def solve(en, ctxs, tbl, cap, spans_rx, min_level, hard_sent):
    lines0 = en.split('\\n')
    words = []; orig_brk = set(); sent_brk = set()
    for li, l in enumerate(lines0):
        words += l.split()
        if li < len(lines0) - 1 and words:
            orig_brk.add(len(words) - 1)
            if SENT.search(words[-1]): sent_brk.add(len(words) - 1)
    n = len(words)
    if n == 0: return None
    prot = {k for k, l in protected_gaps(words, spans_rx).items() if l >= min_level}
    defs = ctxs[:-1] if (len(ctxs) > 1 and ctxs[-1] is tc.WORST) else ctxs
    memo = {}
    def line(i, j):
        if (i, j) not in memo:
            t = ' '.join(words[i:j])
            ok = (fits_all(t, ctxs, tbl)
                  and len(tc.TOK.sub('Xxxxxxxx', t)) <= tc.MAXCH
                  and (j == n or (j - 1) not in prot))
            w = sum(tc.text_w(tc.expand(t, c), tbl) for c in defs) / len(defs)
            memo[(i, j)] = (ok, w)
        return memo[(i, j)]
    def brk_cost(j):          # break after words[j-1], before words[j]
        w = words[j - 1]; c = 0
        if SENT.search(w): c -= 3000
        elif CLAUSE.search(w): c -= 1200
        elif j < n and words[j].lower().strip('"(') in CONJ: c -= 800
        if w.lower().strip('"(') in WEAK: c += 2500
        if re.fullmatch(r'\[F[AIOU]\]', w): c += 300
        if (j - 1) in orig_brk: c -= 400
        return c
    cur = len(lines0); best = None
    for k in range(1, min(cap, n) + 1):
        INF = float('inf'); D = {(0, 0): (0.0, None)}
        for ln in range(1, k + 1):
            for j in range(ln, n - (k - ln) + 1):
                b = (INF, None)
                for i in range(ln - 1, j):
                    if (i, ln - 1) not in D: continue
                    ok, w = line(i, j)
                    if not ok: continue
                    # hard: sentence breaks kept (all must lie on a break)
                    if hard_sent and any(s in sent_brk for s in range(i, j - 1)): continue
                    c = D[(i, ln - 1)][0] + (W - w) ** 2 * (0.5 if ln == k else 1.0)
                    single = (j - i == 1)
                    if ln < k:
                        c += brk_cost(j)
                        if single and k > 1: c += 2000
                    elif k > 1 and single and not (SENT.search(words[i - 1]) or words[i - 1][-1] in ')"'):
                        continue                                    # stranded last word: forbidden
                    if c < b[0]: b = (c, i)
                if b[1] is not None: D[(j, ln)] = b
        if (n, k) not in D: continue
        cost = D[(n, k)][0] + 500 * abs(k - cur)
        out = []; j = n
        for ln in range(k, 0, -1):
            i = D[(j, ln)][1]; out.append(' '.join(words[i:j])); j = i
        if best is None or cost < best[0]: best = (cost, '\\n'.join(out[::-1]))
    return None if best is None else best[1]

def rebalance(en, ctxs, tbl, cap, spans_rx):
    for hard_sent in (True, False):
        for lvl in (1, 2, 3):
            r = solve(en, ctxs, tbl, cap, spans_rx, lvl, hard_sent)
            if r is not None: return r, (lvl, hard_sent)
    return None, None

def main():
    tr, rom = sys.argv[1], sys.argv[2]; dry = '--dry' in sys.argv
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    tbl = tc._load_table(rom)
    wl, mc = tc._whitelist(); spans = tc._protected(tr)
    spans_rx = re.compile(r'(?<![A-Za-z])(?:' + '|'.join(re.escape(x) for x in spans) + r')(?![A-Za-z])') if spans else None
    summ, iss = tc.check(tr, tbl)
    todo = {i['key'] for i in iss if i['issue'] in ('stranded', 'span_break')}
    rowinfo = {r['key']: r for r in tc.rows_of(tr)}
    changed = []; hand = []; skipped = []
    for name in ('script.csv', 'messages.csv'):
        p = os.path.join(tr, name)
        rows = list(csv.DictReader(open(p, encoding='utf-8-sig')))
        for r in rows:
            key = ('%s|%s|%s|%s' % (r['file'], r['block'], r['ins'], r['slot']) if name == 'script.csv'
                   else 'MESFILE|%s|%s' % (r['entry'], r['index']))
            if key not in todo or (only and key != only): continue
            ri = rowinfo[key]; en = r['english']
            if ri['vkey'] in wl or (ri['src'] == 'mes' and ri['entry'] in mc) or re.search(r'(^|\\n) ', en):
                skipped.append(key); continue
            ctxs = tc.contexts(ri) + ([tc.WORST] if tc.TOK.search(en.replace('[IC]', '')) else [])
            cap = max(4, en.count('\\n') + 1)
            new, how = rebalance(en, ctxs, tbl, cap, spans_rx)
            if new is None or new == en: hand.append((key, en)); continue
            iss2 = tc.check_row(dict(ri, en=new), tbl, (wl, mc), spans)
            bad = [x for x in iss2 if x[0] in ('stranded', 'span_break', 'overflow_default', 'overflow_worst', 'leading_space')]
            if bad: hand.append((key, en + '  ## ' + repr(bad) + ' -> ' + new)); continue
            assert new.replace('\\n', ' ').split() == en.replace('\\n', ' ').split()
            changed.append((key, en, new, how)); r['english'] = new
        if not dry:
            with open(p, 'w', newline='', encoding='utf-8-sig') as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(os.path.dirname(os.path.abspath(tr)), 'rebalance_changes.csv'), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh); w.writerow(['key', 'old_english', 'new_english', 'glue_level_used', 'sentence_breaks_kept'])
        for k, o, nw, how in changed: w.writerow([k, o, nw, how[0], how[1]])
    print('todo %d  changed %d  hand %d  skipped(whitelist/indent) %d' % (len(todo), len(changed), len(hand), len(skipped)))
    for k, e in hand: print('HAND', k, '|', e)
    for k in skipped: print('SKIP', k)

if __name__ == '__main__':
    main()
