#!/usr/bin/env python3
"""MESFILE.DK4 / HELP.DK4 dumper + reinserter for Daikoukai Jidai IV Rota Nova (DS, ADKJ).

  dump  <fs_dir> <out.csv>
  build <fs_dir> <in.csv> <out_dir> [--cache8k|--no-cache8k] [--repack] [--fullwidth]
        [--rom in.nds --out-rom out.nds]

fs_dir: extracted ROM filesystem containing COMMON/MESFILE.DK4, COMMON/HELP.DK4, arm9.bin.
CSV columns: file, entry, index, japanese, english   (english blank -> japanese is used)

Text escapes in CSV cells: \\n newline, \\\\ backslash, \\xHH raw byte.
HELP links are written {label:N} with N = decimal target page (0-201).
"""
import sys, struct, csv, argparse, os, hashlib

# ---------------- arm9 layout (RAM base 0x02000000) ----------------
ENT_TBL   = 0x14186C   # 41 x (u16 first_msg_index, u16 entry_byte_size)
OFF_TBL   = 0x141910   # u16 offset-within-entry for each global msg id
N_ENTRIES = 41         # hard-coded: cmp r3,#0x29 / mov r0,#0x28 in entryForMsg (0x02053628)
N_MSGS    = 3668       # OFF_TBL[3668] is the 0 sentinel at 0x1435B8; path string follows at 0x1435BC
SLOT_SIZE_ORIG = 0x1000
SLOT_SIZE_8K   = 0x2000
MSG_MAX   = 679        # copy target this+0x2030 (0x0229070C); next referenced global at 0x022909B4
MSG_WARN  = 444        # longest original message span
# single-slot 8 KB cache patch in slotFor (0x020535E0): (file offset, SHA-1 of the original word, new word)
CACHE_PATCH = [
    (0x535FC, '4f2e303819528f775e16176c25dc2bb5478338aa', bytes.fromhex('010053e3')),  # -> cmp r3,#1
    (0x53604, 'f5416936229d3dd4ca7f08f8080c51b953d85306', bytes.fromhex('0000a0e3')),  # -> mov r0,#0
    (0x53608, '89b95b33781279f96c815fbd1f3651c6614f2519', bytes.fromhex('1eff2fe1')),  # -> bx lr
]
HELP_PAGES = 202
HELP_MAX  = 0x4740     # buffer 0x02233040; next referenced global 0x02237780
HELP_WARN = 1024

MES = 'COMMON/MESFILE.DK4'
HELP = 'COMMON/HELP.DK4'

# ---------------- ILNK ----------------
def ilnk_read(b):
    assert b[:4] == b'ILNK'
    n = struct.unpack_from('<I', b, 4)[0]
    offs = [struct.unpack_from('<I', b, 8 + 4 * i)[0] for i in range(n + 1)]
    assert offs[0] == 8 + 4 * (n + 1) and offs[-1] == len(b)
    return [b[offs[i]:offs[i + 1]] for i in range(n)]

def ilnk_write(ents):
    n = len(ents)
    pos = 8 + 4 * (n + 1)
    offs = []
    for e in ents:
        offs.append(pos); pos += len(e)
    offs.append(pos)
    return b'ILNK' + struct.pack('<I', n) + b''.join(struct.pack('<I', o) for o in offs) + b''.join(ents)

# ---------------- text <-> bytes ----------------
def is_lead(x): return 0x81 <= x <= 0x9F or 0xE0 <= x <= 0xFC

def bytes_to_text(b, help_links=False):
    out = []; i = 0; n = len(b); inlab = False
    while i < n:
        x = b[i]
        if is_lead(x) and i + 1 < n:
            pair = b[i:i + 2]
            try:
                ch = pair.decode('cp932')
                if ch.encode('cp932') != pair: raise ValueError
                out.append(ch)
            except Exception:
                out.append('\\x%02X\\x%02X' % (pair[0], pair[1]))
            i += 2; continue
        if help_links and x == 0x7B:          # {
            inlab = True; out.append('{'); i += 1; continue
        if help_links and inlab and x == 0x3A:  # :<page byte>}
            assert b[i + 2] == 0x7D, b[i:i + 3]
            out.append(':%d}' % b[i + 1]); inlab = False; i += 3; continue
        if x == 0x0A: out.append('\\n')
        elif x == 0x5C: out.append('\\\\')
        elif 0x20 <= x < 0x7F: out.append(chr(x))
        elif 0xA1 <= x <= 0xDF: out.append(bytes([x]).decode('cp932'))
        else: out.append('\\x%02X' % x)
        i += 1
    return ''.join(out)

FW = {chr(c): chr(c - 0x21 + 0xFF01) for c in range(0x21, 0x7F)}
FW[' '] = '\u3000'   # ideographic (full-width) space

def text_to_bytes(t, help_links=False, fullwidth=False):
    out = bytearray(); i = 0; n = len(t)
    while i < n:
        c = t[i]
        if c == '\\' and i + 1 < n:
            d = t[i + 1]
            if d == 'n': out.append(0x0A); i += 2; continue
            if d == '\\': out.append(0x5C); i += 2; continue
            if d == 'x': out.append(int(t[i + 2:i + 4], 16)); i += 4; continue
        if help_links and c == '{':
            j = t.index('}', i)
            lab, sep, num = t[i + 1:j].rpartition(':')
            if not sep: raise ValueError('HELP link without :page -> %r' % t[i:j + 1])
            page = int(num)
            if not 0 <= page < HELP_PAGES: raise ValueError('bad link page %d' % page)
            out += b'{' + text_to_bytes(lab, False, fullwidth) + b':' + bytes([page]) + b'}'
            i = j + 1; continue
        if c == '%' and t[i + 1:i + 2] == 's':
            out += b'%s'; i += 2; continue
        if fullwidth and c in FW: c = FW[c]
        out += c.encode('cp932'); i += 1
    return bytes(out)

def pad_mes(m):
    """MESFILE rule: if len%4: '\\0' + spaces up to 4-byte boundary; else nothing."""
    if len(m) == 0: return b'\x00   '
    r = len(m) % 4
    return m if r == 0 else m + b'\x00' + b' ' * (3 - r)

def pad_help(p):
    """HELP rule: content + 1..4 NULs to 4-byte boundary."""
    k = 4 - (len(p) % 4)
    return p + b'\x00' * k

# ---------------- dump ----------------
def read_mes(fs):
    a = open(os.path.join(fs, 'arm9.bin'), 'rb').read()
    ents = ilnk_read(open(os.path.join(fs, MES), 'rb').read())
    assert len(ents) == N_ENTRIES
    pairs = [struct.unpack_from('<HH', a, ENT_TBL + 4 * i) for i in range(N_ENTRIES)]
    O = [struct.unpack_from('<H', a, OFF_TBL + 2 * k)[0] for k in range(N_MSGS + 1)]
    msgs = []
    for i, (st, sz) in enumerate(pairs):
        assert sz == len(ents[i])
        en = pairs[i + 1][0] if i + 1 < N_ENTRIES else N_MSGS
        for k in range(st, en):
            o = O[k]; nx = O[k + 1] if k + 1 < en else sz
            span = ents[i][o:nx]
            m = span.split(b'\x00', 1)[0]
            assert pad_mes(m) == span, (k, span)
            msgs.append((i, k, m))
    return msgs, pairs

def dump(fs, out):
    msgs, _ = read_mes(fs)
    pages = ilnk_read(open(os.path.join(fs, HELP), 'rb').read())
    with open(out, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh)
        w.writerow(['file', 'entry', 'index', 'japanese', 'english'])
        for i, k, m in msgs:
            w.writerow([MES, i, k, bytes_to_text(m), ''])
        for p, pg in enumerate(pages):
            c = pg.split(b'\x00', 1)[0]
            assert pad_help(c) == pg
            w.writerow([HELP, p, p, bytes_to_text(c, help_links=True), ''])
    print('dumped %d messages, %d help pages -> %s' % (len(msgs), len(pages), out))

# ---------------- build ----------------
def pack_entries(spans, limit, orig_starts=None):
    """Return list of start indices (len 41). Keep original partition if it fits."""
    if orig_starts:
        ok = True
        for i, st in enumerate(orig_starts):
            en = orig_starts[i + 1] if i + 1 < N_ENTRIES else len(spans)
            if sum(len(s) for s in spans[st:en]) > limit: ok = False; break
        if ok: return list(orig_starts)
    starts = [0]; cur = 0
    for k, s in enumerate(spans):
        if cur + len(s) > limit:
            starts.append(k); cur = 0
        cur += len(s)
    if len(starts) > N_ENTRIES:
        raise SystemExit('MESFILE needs %d entries of %d bytes; only %d available (total %d bytes)'
                         % (len(starts), limit, N_ENTRIES, sum(map(len, spans))))
    # an entry holding exactly one message at offset 0 breaks the length calc
    # (next offset 0 - 0 = 0, not negative) -> steal one message from previous entry
    for i in range(len(starts)):
        en = starts[i + 1] if i + 1 < len(starts) else len(spans)
        if en - starts[i] == 1 and i > 0:
            starts[i] -= 1
            prev_en = starts[i]
            if prev_en - starts[i - 1] < 2 or sum(len(s) for s in spans[starts[i]:en]) > limit:
                raise SystemExit('cannot rebalance single-message entry %d' % i)
    while len(starts) < N_ENTRIES: starts.append(len(spans))   # empty trailing entries
    return starts

def build(fs, csvp, outdir, cache8k=None, repack=False, fullwidth=False, rom=None, out_rom=None):
    a = bytearray(open(os.path.join(fs, 'arm9.bin'), 'rb').read())
    _, orig_pairs = read_mes(fs)
    mes = {}; help_ = {}; warns = []
    with open(csvp, newline='', encoding='utf-8-sig') as fh:
        for r in csv.DictReader(fh):
            eng = r.get('english') or ''
            use_eng = eng.strip() != ''
            txt = eng if use_eng else r['japanese']
            fw = fullwidth and use_eng
            if r['file'] == MES:
                mes[int(r['index'])] = text_to_bytes(txt, False, fw)
            elif r['file'] == HELP:
                help_[int(r['index'])] = text_to_bytes(txt, True, fw)
    if sorted(mes) != list(range(N_MSGS)): raise SystemExit('CSV must contain MESFILE indices 0..%d' % (N_MSGS - 1))
    if sorted(help_) != list(range(HELP_PAGES)): raise SystemExit('CSV must contain HELP pages 0..%d' % (HELP_PAGES - 1))

    spans = [pad_mes(mes[k]) for k in range(N_MSGS)]
    for k, s in enumerate(spans):
        if len(s) > MSG_MAX: raise SystemExit('message %d is %d bytes (> %d output buffer)' % (k, len(s), MSG_MAX))
        if len(s) > MSG_WARN: warns.append('message %d is %d bytes (longer than any original: unverified)' % (k, len(s)))
    total = sum(map(len, spans))
    orig_starts = None if repack else [p[0] for p in orig_pairs]
    if cache8k is None:
        # auto: only apply the 8 KB patch if the text no longer fits 41 x 4 KB
        try:
            starts = pack_entries(spans, SLOT_SIZE_ORIG, orig_starts); cache8k = False
        except SystemExit:
            cache8k = True
    limit = SLOT_SIZE_8K if cache8k else SLOT_SIZE_ORIG
    starts = pack_entries(spans, limit, orig_starts)

    ents = []; offs = [0] * (N_MSGS + 1)
    for i, st in enumerate(starts):
        en = starts[i + 1] if i + 1 < N_ENTRIES else N_MSGS
        buf = bytearray()
        for k in range(st, en):
            offs[k] = len(buf); buf += spans[k]
        if len(buf) > limit or len(buf) > 0xFFFF: raise SystemExit('entry %d too big: %d' % (i, len(buf)))
        ents.append(bytes(buf))
    for i, st in enumerate(starts):
        struct.pack_into('<HH', a, ENT_TBL + 4 * i, st, len(ents[i]))
    for k in range(N_MSGS):
        struct.pack_into('<H', a, OFF_TBL + 2 * k, offs[k])
    assert struct.unpack_from('<H', a, OFF_TBL + 2 * N_MSGS)[0] == 0   # sentinel untouched
    if cache8k:
        for off, old, new in CACHE_PATCH:
            cur = bytes(a[off:off + 4])
            if hashlib.sha1(cur).hexdigest() != old and cur != new: raise SystemExit('unexpected arm9 bytes at %#x' % off)
            a[off:off + 4] = new

    pages = []
    for p in range(HELP_PAGES):
        c = help_[p]
        if 0 in c: raise SystemExit('HELP page %d contains NUL' % p)
        if len(c) >= HELP_MAX: raise SystemExit('HELP page %d too long (%d)' % (p, len(c)))
        if len(c) > HELP_WARN: warns.append('HELP page %d is %d bytes' % (p, len(c)))
        pages.append(pad_help(c))

    os.makedirs(os.path.join(outdir, 'COMMON'), exist_ok=True)
    mesb = ilnk_write(ents); helpb = ilnk_write(pages)
    open(os.path.join(outdir, MES), 'wb').write(mesb)
    open(os.path.join(outdir, HELP), 'wb').write(helpb)
    open(os.path.join(outdir, 'arm9.bin'), 'wb').write(a)
    print('MESFILE %d bytes in %d used entries (limit %d/entry, cache8k=%s); HELP %d bytes'
          % (len(mesb), sum(1 for e in ents if e), limit, cache8k, len(helpb)))
    for w in warns[:20]: print('WARN', w)
    if len(warns) > 20: print('WARN ... %d more' % (len(warns) - 20))
    if rom and out_rom:
        import ndspy.rom
        r = ndspy.rom.NintendoDSRom.fromFile(rom)
        r.files[r.filenames.idOf(MES)] = mesb
        r.files[r.filenames.idOf(HELP)] = helpb
        r.arm9 = bytes(a)
        r.saveToFile(out_rom)
        print('wrote', out_rom)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest='cmd', required=True)
    d = sp.add_parser('dump'); d.add_argument('fs'); d.add_argument('csv')
    b = sp.add_parser('build'); b.add_argument('fs'); b.add_argument('csv'); b.add_argument('outdir')
    g = b.add_mutually_exclusive_group()
    g.add_argument('--cache8k', dest='cache8k', action='store_true', default=None)
    g.add_argument('--no-cache8k', dest='cache8k', action='store_false')
    b.add_argument('--repack', action='store_true')
    b.add_argument('--fullwidth', action='store_true', help='convert ASCII in english column to full-width SJIS')
    b.add_argument('--rom'); b.add_argument('--out-rom')
    x = ap.parse_args()
    if x.cmd == 'dump': dump(x.fs, x.csv)
    else: build(x.fs, x.csv, x.outdir, x.cache8k, x.repack, x.fullwidth, x.rom, x.out_rom)
