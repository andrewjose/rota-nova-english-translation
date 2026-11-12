#!/usr/bin/env python3
"""sc_tool.py - dump / rebuild Daikoukai Jidai IV Rota Nova (DS) scenario scripts (data/SC0-3.DK4).

  sc_tool.py dump  <SCn.DK4> <out.csv>
  sc_tool.py build <SCn.DK4> <in.csv> <out.DK4> [--force]
  sc_tool.py check <SCn.DK4>            (parse every block, verify jumps)

CSV columns: block, ins, slot, kind, speaker, pos, japanese, english
  - Only rows with a non-empty `english` cell are replaced (unless --force: then
    `japanese` is re-encoded for every row - used to prove round-trip).
  - Text escapes: \\n = newline (0x0A), {XX} = raw byte, {XXXX} = raw 2-byte pair.
    A literal backslash/brace is written as {5C}/{7B}/{7D}.
  - Text is encoded as cp932 (Shift-JIS); plain ASCII stays single-byte.
Rebuild fixes: string padding, relative jump offsets (ops 01xx-04xx), choice-string
offset tables (41xx, 21xx, 22xx), CS block size header, 4-byte block padding, ILNK table.
"""
import sys, os, csv, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scfmt import parse_block, build_block

MAX_BLOCK = 0x2400  # stack buffer in the event runner (arm9 0x02023E04, frame 0x241C)

# ---------- ILNK ----------
def ilnk_read(raw):
    assert raw[:4] == b'ILNK'
    n = struct.unpack_from('<I', raw, 4)[0]
    offs = list(struct.unpack_from('<%dI' % (n + 1), raw, 8))
    assert offs[-1] == len(raw), 'unexpected ILNK trailer'
    return [raw[offs[i]:offs[i + 1]] for i in range(n)], offs

def ilnk_write(blocks):
    n = len(blocks); hdr = 8 + 4 * (n + 1)
    offs = []; p = hdr
    for b in blocks:
        assert len(b) % 4 == 0
        offs.append(p); p += len(b)
    offs.append(p)
    return b'ILNK' + struct.pack('<I', n) + struct.pack('<%dI' % (n + 1), *offs) + b''.join(blocks)

# ---------- text escaping ----------
def t_decode(b):
    out = []; i = 0
    while i < len(b):
        x = b[i]
        if (0x81 <= x <= 0x9f or 0xe0 <= x <= 0xfc) and i + 1 < len(b):
            pair = b[i:i + 2]
            try:
                c = pair.decode('cp932')
                if c.encode('cp932') == pair and len(c) == 1:
                    out.append(c); i += 2; continue
            except UnicodeDecodeError:
                pass
            out.append('{%02X%02X}' % (pair[0], pair[1])); i += 2; continue
        if x == 0x0a: out.append('\\n')
        elif 0x20 <= x <= 0x7e and x not in (0x5c, 0x7b, 0x7d): out.append(chr(x))
        elif 0xa1 <= x <= 0xdf: out.append(bytes([x]).decode('cp932'))
        else: out.append('{%02X}' % x)
        i += 1
    return ''.join(out)

def t_encode(s):
    out = bytearray(); i = 0
    while i < len(s):
        c = s[i]
        if c == '\\' and s[i:i + 2] == '\\n':
            out.append(0x0a); i += 2; continue
        if c == '{':
            j = s.index('}', i); h = s[i + 1:j]
            out += bytes.fromhex(h); i = j + 1; continue
        if ord(c) < 0x80: out.append(ord(c))
        else: out += c.encode('cp932')
        i += 1
    if 0 in out: raise ValueError('NUL inside string: %r' % s)
    return bytes(out)

# ---------- commands ----------
def dump(src, dst):
    blocks, _ = ilnk_read(open(src, 'rb').read())
    rows = []
    for bi, blk in enumerate(blocks):
        _, ins, _ = parse_block(blk)
        for k, x in enumerate(ins):
            for slot, t in x.texts:
                spk = x.meta.get('spk', '')
                rows.append([bi, k, slot, x.kind, spk, x.pos, t_decode(t), ''])
    with open(dst, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['block', 'ins', 'slot', 'kind', 'speaker', 'pos', 'japanese', 'english'])
        w.writerows(rows)
    print(f'{src}: {len(blocks)} blocks, {len(rows)} strings -> {dst}')

def build(src, csvpath, dst, force=False):
    blocks, _ = ilnk_read(open(src, 'rb').read())
    reps = {}
    with open(csvpath, newline='', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            txt = r['english'] if r['english'] else (r['japanese'] if force else '')
            if not txt: continue
            reps.setdefault(int(r['block']), {})[(int(r['ins']), int(r['slot']))] = t_encode(txt)
    out = []; warn = 0
    for bi, blk in enumerate(blocks):
        nb = build_block(blk, reps[bi]) if bi in reps else blk
        if len(nb) > MAX_BLOCK:
            warn += 1
            print(f'WARNING block {bi}: {len(nb)} bytes > {MAX_BLOCK:#x} buffer (orig {len(blk)})')
        out.append(nb)
    data = ilnk_write(out)
    open(dst, 'wb').write(data)
    print(f'{dst}: {len(data)} bytes ({len(data) - os.path.getsize(src):+d}), {sum(len(v) for v in reps.values())} strings replaced, {warn} oversize blocks')
    return warn

def check(path):
    blocks, _ = ilnk_read(open(path, 'rb').read())
    bad = 0
    for bi, blk in enumerate(blocks):
        try:
            h, ins, tail = parse_block(blk)
            starts = {x.pos for x in ins} | {8 + h['size']}
            for x in ins:
                if x.kind == 'jump' and x.jump not in starts:
                    raise ValueError(f'jump {x.pos}->{x.jump} not on instruction boundary')
            if len(blk) > MAX_BLOCK: raise ValueError(f'block too large {len(blk)}')
        except Exception as e:
            bad += 1; print(f'block {bi}: {e}')
    print(f'{path}: {len(blocks)} blocks, {bad} bad')
    return bad

if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: print(__doc__); sys.exit(1)
    if a[0] == 'dump': dump(a[1], a[2])
    elif a[0] == 'build': sys.exit(1 if build(a[1], a[2], a[3], '--force' in a) else 0)
    elif a[0] == 'check': sys.exit(1 if check(a[1]) else 0)
    else: print(__doc__); sys.exit(1)
