#!/usr/bin/env python3
"""validate.py <chunk.csv> [more.csv...]  - checks the english column of translation chunks.
Exit 1 if any ERROR. Rules: see STYLE.md."""
import sys, csv, re
MAXW = 42
TOK = re.compile(r'\[(F[AIOU]|IC)\]')
def width(line): return sum(1 if ord(c) < 128 else 2 for c in line)
errs = warns = missing = 0
for p in sys.argv[1:]:
    for n, r in enumerate(csv.DictReader(open(p, encoding='utf-8-sig')), 2):
        jp, en = r['japanese'], r['english']
        is_help = r.get('file', '').endswith('HELP.DK4')
        where = f'{p}:{n}'
        def E(m):
            global errs; errs += 1; print('ERROR', where, m, '|', en[:70])
        def W(m):
            global warns; warns += 1; print('warn ', where, m, '|', en[:70])
        if not en.strip():
            if jp.strip(): missing += 1
            continue
        try: en.encode('ascii')
        except UnicodeEncodeError: E('non-ASCII character (use plain ASCII only)')
        if sorted(re.findall(r'F[AIOU]', TOK.sub('', jp) if False else jp)) != sorted(t for t in TOK.findall(en) if t[0] == 'F'):
            E('name tokens differ: jp %s vs en %s' % (re.findall(r'F[AIOU]', jp), TOK.findall(en)))
        if jp.count('%s') != en.count('%s'): E('%s count differs')
        rest = TOK.sub('', en)
        if '[' in rest or ']' in rest: E('stray [ or ] (only [FA] [FI] [FO] [FU] [IC] allowed)')
        if re.search(r'%(?!s)', en): E('stray %')
        if '\\' in en.replace('\\n', ''): E('stray backslash')
        if is_help:
            if sorted(re.findall(r':(\d+)\}', jp)) != sorted(re.findall(r':(\d+)\}', en)): E('HELP link targets differ')
        else:
            if '{' in en or '}' in en: E('braces not allowed')
        lines = en.split('\\n'); jl = len(jp.split('\\n'))
        if not is_help:
            if len(lines) > max(4, jl): E(f'{len(lines)} lines (max {max(4, jl)})')
            for l in lines:
                w = width(TOK.sub('Xxxxxxxx', l))
                if w > MAXW: E(f'line too wide ({w} > {MAXW}): {l[:50]}')
print(f'== {errs} errors, {warns} warnings, {missing} untranslated rows')
sys.exit(1 if errs else 0)
