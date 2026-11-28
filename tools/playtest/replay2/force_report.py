"""force_report.py - coverage + issue report for force.py runs.

  python3 -I force_report.py --keys never_shown_keys.csv --runs OUT1 [OUT2 ...] --report FORCE_REPORT.md --issues force_issues.csv

Screen checks come from force.py (ink per line vs the font, too wide, ink outside the box, non-ASCII, blank
glyphs, menu ink/width). Text checks are added here on the printed (expanded) text of every captured box:
  - unexpanded control tokens left in the text ('[XX]' or bytes < 0x20 other than newline);
  - more than 4 lines in one printed page string (the box holds 4);
  - a page whose last line is a single short word while the page has 2+ lines (orphan, Andrew's rule);
  - printed text that does not match the target row (the walker landed somewhere else).
"""
import csv, argparse, collections, os, re

def page_lines(t): return t.replace('\\n', '\n').split('\n')

def text_checks(t):
    f = []
    if re.search(r'\[[A-Z0-9]{1,4}\]', t): f.append('token_left')
    if any(ord(c) < 0x20 and c != '\n' for c in t.replace('\\n', '\n')): f.append('ctrl_byte')
    if any(ord(c) >= 0x80 for c in t): f.append('nonascii_text')
    L = page_lines(t)
    if len(L) > 4: f.append('over4lines:%d' % len(L))
    if len(L) >= 2:       # a sentence that wraps and leaves one word alone on the last line
        last = L[-1].strip(); prev = L[-2].rstrip()
        if last and ' ' not in last and re.search('[A-Za-z]', last) and prev and \
                not re.search(r'[.!?,:;…"\')\]-]$', prev):
            f.append('orphan:%s' % last)
    if re.search(r'(?<!\.)\.\.(?!\.)', t): f.append('double_period')
    return f

def tok_match(exp, got):
    """exp: ROM bytes with \\x1c<letter> name/number tokens; got: printed str. Tokens match any run."""
    parts = re.split(rb'(\x1c.)', bytes(exp))
    rx = b''.join(b'.*?' if len(p) == 2 and p[:1] == b'\x1c' else re.escape(p) for p in parts)
    g = got.replace('\\n', '\n').encode('latin-1')
    return re.match(rx + b'$', g, re.S) is not None or re.match(rx, g, re.S) is not None or \
        (len(exp) > 0 and g.startswith(bytes(exp).split(b'\x1c')[0][:16]) and bytes(exp).split(b'\x1c')[0] != b'')

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--keys', required=True); ap.add_argument('--runs', nargs='+', required=True)
    ap.add_argument('--report', required=True); ap.add_argument('--issues', required=True)
    ap.add_argument('--reason', default='flag-gated'); ap.add_argument('--rom', required=True)
    a = ap.parse_args()
    keys = [r for r in csv.DictReader(open(a.keys)) if r['reason'].strip('"').startswith(a.reason)]
    uniq = {}
    for r in keys: uniq[(r['file'][7], r['block'], r['ins'], r['slot'])] = r
    T = {}; rows = []
    for d in a.runs:
        p = os.path.join(d, 'targets.csv')
        if os.path.exists(p):
            for r in csv.DictReader(open(p)): T[(r['file'], r['block'], r['ins'], r['slot'])] = r
        p = os.path.join(d, 'rows.csv')
        if os.path.exists(p): rows += list(csv.DictReader(open(p)))
    st = collections.Counter(); perfile = collections.defaultdict(collections.Counter)
    for k in uniq:
        s = T[k]['status'] if k in T else 'not_run'
        st[s] += 1; perfile[k[0]][s] += 1
    import sys, struct
    sys.path[:0] = [os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))]
    from scfmt import parse_block
    import ndspy.rom
    rom = ndspy.rom.NintendoDSRom.fromFile(a.rom); BL = {}
    def ins(f, b, i):
        if f not in BL:
            raw = rom.getFileByName('data/SC%s.DK4' % f); n = struct.unpack_from('<I', raw, 4)[0]
            o = struct.unpack_from('<%dI' % (n + 1), raw, 8); BL[f] = [raw[o[j]:o[j + 1]] for j in range(n)]
        return parse_block(BL[f][int(b)])[1][int(i)]
    issues = []; firstbox = set()
    for r in rows:
        fl = [x for x in r['flags'].split(';') if x and x != 'nomatch']
        key = (r['file'], r['block'], r['ins'], r['slot'])
        if r['kind'] in ('text', 'choice') and key not in firstbox:
            firstbox.add(key)
            x = ins(*key[:3]); exp = dict(x.texts).get(int(r['slot']) if r['kind'] == 'choice' else 0)
            if exp is not None and not tok_match(exp, r['text']): fl.append('nomatch')
        if r['kind'] != 'choice1': fl += text_checks(r['text'])
        if fl: issues.append(dict(file=r['file'], block=r['block'], ins=r['ins'], slot=r['slot'], kind=r['kind'],
                                  flags=';'.join(fl), shot=r['shot'], text=r['text']))
    with open(a.issues, 'w', newline='') as f:
        w = csv.DictWriter(f, ['file', 'block', 'ins', 'slot', 'kind', 'flags', 'shot', 'text']); w.writeheader()
        for x in issues: w.writerow(x)
    fc = collections.Counter(x.split(':')[0] for i in issues for x in i['flags'].split(';'))
    with open(a.report, 'w') as f:
        f.write('# force.py coverage: %s rows\n\n' % a.reason)
        f.write('Target rows (unique file/block/ins/slot): %d\n\n' % len(uniq))
        f.write('| Status | Rows |\n|---|---|\n')
        for s, n in st.most_common(): f.write('| %s | %d |\n' % (s, n))
        f.write('\n| File | ' + ' | '.join(sorted(st)) + ' |\n|---|' + '---|' * len(st) + '\n')
        for fi in sorted(perfile): f.write('| SC%s | ' % fi + ' | '.join(str(perfile[fi][s]) for s in sorted(st)) + ' |\n')
        f.write('\nBoxes/menus captured: %d. Rows with a flag: %d.\n\n' % (len(rows), len(issues)))
        f.write('| Flag | Count |\n|---|---|\n')
        for k, n in fc.most_common(): f.write('| %s | %d |\n' % (k, n))
    print(open(a.report).read())

if __name__ == '__main__':
    main()
