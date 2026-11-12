#!/usr/bin/env python3
"""validate_extra.py <script.csv|messages.csv> [...]  - extra layout rules for the v0.3 text pass.
ERROR: a line that starts with a space after \\n (or a row that starts with a space), unless the row
       is a deliberate layout listed in WHITELIST (right-aligned ending lines in SC1 156 and SC0 166.101-107,
       the SC2 70 wedding scene, right-aligned letter signatures) or a centered title/promo row (MESFILE 36-38).
ERROR: a line break between two name tokens (e.g. "[FI]\\n[FA]").
warn : last line is a lone 1-4 letter word (orphan).
Exit 1 if any ERROR."""
import sys, csv, re
WHITELIST = set(['SC0,166,101,0', 'SC0,166,103,0', 'SC0,166,105,0', 'SC0,166,107,0', 'SC0,166,312,0', 'SC0,166,313,0', 'SC0,216,24,0', 'SC0,221,5,0', 'SC0,226,15,0', 'SC0,235,9,0', 'SC0,247,10,0', 'SC0,248,10,0', 'SC1,156,61,0', 'SC1,156,63,0', 'SC1,156,64,0', 'SC1,156,66,0', 'SC1,156,86,0', 'SC1,156,88,0', 'SC1,156,90,0', 'SC1,156,91,0', 'SC1,156,93,0', 'SC1,208,24,0', 'SC1,213,5,0', 'SC1,218,15,0', 'SC1,226,9,0', 'SC1,238,10,0', 'SC1,239,10,0', 'SC2,58,4,0', 'SC2,67,28,0', 'SC2,68,116,0', 'SC2,70,257,0', 'SC2,70,258,0', 'SC2,70,259,0', 'SC2,204,24,0', 'SC2,209,5,0', 'SC2,214,15,0', 'SC2,223,9,0', 'SC2,235,10,0', 'SC2,236,10,0'])
MSG_CENTERED = {36, 37, 38}   # MESFILE title-screen / promo rows, centered on purpose
def rkey(r):
    if 'block' in r:
        return '%s,%s,%s,%s' % (r['file'].replace('data/', '').replace('.DK4', ''), r['block'], r['ins'], r['slot'])
    return 'MES:%s,%s' % (r['entry'], r['index'])
errs = warns = 0
for p in sys.argv[1:]:
    for n, r in enumerate(csv.DictReader(open(p, encoding='utf-8-sig')), 2):
        en = r['english']; k = rkey(r)
        if not en or r.get('file', '').endswith('HELP.DK4'): continue
        def E(m):
            global errs; errs += 1; print('ERROR', '%s:%d' % (p, n), k, m, '|', en[:70])
        def W(m):
            global warns; warns += 1; print('warn ', '%s:%d' % (p, n), k, m, '|', en[:70])
        exempt = k in WHITELIST or (k.startswith('MES:') and int(r['entry']) in MSG_CENTERED)
        if not exempt and (re.search(r'\\n ', en) or en.startswith(' ')):
            E('line starts with a space (JP indent copied?)')
        if re.search(r'\[F[AIOU]\] ?\\n ?\[F[AIOU]\]', en):
            E('line break between name tokens')
        last = en.split('\\n')[-1].strip()
        if '\\n' in en and re.fullmatch(r"[a-z][a-z']{0,3}[.,!?]*(\.\.\.)?[!?]*\)?\"?", last):
            W('orphan last word: ' + last)
print(f'== {errs} errors, {warns} warnings')
sys.exit(1 if errs else 0)
