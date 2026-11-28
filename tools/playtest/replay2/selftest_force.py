"""selftest_force.py ROM BASE.dst: proves force.py's screen checks are live.

Blanks glyph 'e' in RAM after every savestate load, forces SC0 block 1 rows 11 and 17 and prints the flags:
both boxes must report ink_l* mismatches (a run with no 'e' blanked reports none).
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import force
rom, base = sys.argv[1], sys.argv[2]
F = force.Forcer(0, base, os.path.join(os.path.dirname(os.path.abspath(base)), 'selftest_out'), 'A', 9000, 720, rom)
orig = F.ds.load
def load(p):
    orig(p)
    for i in range(11): F.ds.mem.write_byte(0x02125A60 + (ord('e') - 0x21) * 11 + i, 0)
F.ds.load = load
F.ins_of(1, -1); byidx = {i: x for (i, x) in F.parsed[1].values()}
ts = [dict(ins=i, pos=byidx[i].pos, kind='text', slot=None, x=byidx[i], rows=[]) for i in (11, 17)]
rows = []
print('STATUS', F.run_plan(0, 1, ts, rows)[0])
bad = 0
for r in rows:
    print('ROW', repr(r['text'][:40]), '->', r['flags'])
    if 'e' in r['text'] and 'ink_' not in r['flags']: bad += 1
print('SELFTEST', 'PASS' if rows and not bad else 'FAIL')
