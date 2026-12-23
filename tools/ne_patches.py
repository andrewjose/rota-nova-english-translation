#!/usr/bin/env python3
"""patches.py - arm9 code patches for Daikoukai Jidai IV: Rota Nova (DS, ADKJ).

Two features, both built on one "extra pool": a block of data/code appended to arm9.bin
and copied by crt0's autoload loop into unused ITCM (0x01FFB880-0x01FFFFC0, ~18 KB;
overlay 0 occupies 0x01FFA000-0x01FFB860, nothing references the rest).

Public interface
----------------
build_arm9(rows_or_csv, arm9, *, align=4, repack=False, name_entry=True,
           half_width=True, double_len=True, log=print) -> bytes
    Replaces the earlier string inserter (arm9_tool.py, not published): writes names.csv English into
    arm9, relocating strings that outgrow their slot first into free in-image space,
    then into the ITCM pool; rewrites every pointer site; applies the Latin name-entry
    patch (name_entry_kana rows are ignored and their slots reclaimed); verifies.
    Input arm9 must be the ORIGINAL arm9 (no pool yet).

apply_name_entry(arm9: bytearray, fs_dir=None, *, half_width=True, double_len=True)
    Stand-alone name-entry patch (no names.csv); edits `arm9` in place (it grows).

Name entry (CTextPadView, arm9 0x020AE8xx-0x020B1xxx)
    49 reading keys -> Latin layout:
      A B C D E | Z . , ' -
      F G H I J | 0 1 2 3 4
      K L M N O | 5 6 7 8 9
      P Q R S T | ! ? & / _(space)
      U V W X Y | a(all letters) *(symbols) ( )
    v0.1-v0.3.2 had a hiragana and a katakana page on the last two keys; KEEP_KANA = True (dk4.py/build.py
    --keep-kana) brings them back. Nothing else depends on the switch.
    Tapping a key shows its candidates (letters: upper, lower); tap one to insert.
    half_width: on OK, full-width ASCII look-alikes are stored as 1-byte ASCII
      (hook at 0x020AFC64, the single strcpy that hands the name back to the game);
      on open, ASCII in the default name is widened again so caret/backspace work
      (hook at 0x020AFE6C).
    double_len: the per-call byte limit is doubled (cap 0x20 = CTargetStringView
      buffer) so 8-char names become 16 Latin letters; output is truncated to the
      caller's original byte limit on a character boundary (hook at 0x020AFE60).
"""
import sys, os, csv, struct, hashlib
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

BASE = 0x02000000
MP = 0xB4C                        # module params (file offset)
POOL_RAM = 0x01FFB880             # first free ITCM byte after overlay 0 (+bss), 32-aligned
POOL_END = 0x01FFFFC0             # keep 64 bytes slack below 0x02000000
POOL_MAX = POOL_END - POOL_RAM

# name entry tables
KEY_TBL = 0x155408                # 49 x char* key labels
ROW_TBL = 0x15FE4C                # 50 x {u16 lo,u16 hi, char* base, char* variants}
XROW_TBL = 0x155250               # 2 extra rows ("ei" alphabet / "ki" symbols)
SJIS_TBL, SJIS_N = 0x125EC4, 3340
HOOK_STRCPY = 0x020AFC64          # bl strcpy(out, view+0xb4)  -> narrow copy
HOOK_SETDEF = 0x020AFE6C          # bl CTargetStringView::SetText(view, default) -> widen
HOOK_SETMAX = 0x020AFE60          # str r1,[r4,#0xd8] -> double limit
SETTEXT = 0x020B0C4C
# SHA-1 of the original instruction at each hook
EXPECT = {HOOK_STRCPY: '476d75dcdab2c7a425a4520bd1dcee4863d482a0', HOOK_SETDEF: 'b9d91c25a9a56c3c26984d510b0a6930f224a02e', HOOK_SETMAX: '9a22c1ef4c78b7dccddc104bbaa82595eb6c1d40'}

FW = {}  # ASCII -> full-width SJIS look-alike (Unicode full-width forms; space, " and ' differ)
for c in range(0x21, 0x7F): FW[c] = chr(c - 0x21 + 0xFF01)
FW[0x20] = '\u3000'; FW[0x22] = '\u201d'; FW[0x27] = '\u2019'
KEEP_KANA = False                 # True: last two keys = hiragana / katakana pages (as in v0.1-v0.3.2)
NO_NARROW = {0x25, 0x5C, 0x7B, 0x7D}   # never turn into % \ { } (format / markup chars)

def u32(a, o): return struct.unpack_from('<I', a, o)[0]
def sj(s): return s.encode('cp932')

# ------------------------------------------------------------------ autoload pool
def autoload_entries(a):
    ls, le, src = u32(a, MP) - BASE, u32(a, MP + 4) - BASE, u32(a, MP + 8) - BASE
    ents = []; p = src
    for o in range(ls, le, 12):
        ram, size, bss = struct.unpack_from('<3I', a, o)
        ents.append([ram, size, bss, bytes(a[p:p + size])]); p += size
    assert p == ls and le == len(a), 'unexpected autoload layout'
    return ents

def read_pool(a):
    for ram, size, bss, data in autoload_entries(a):
        if ram == POOL_RAM: return bytearray(data)
    return None

def write_pool(a, pool):
    """Replace/add the ITCM pool autoload entry. Mutates bytearray a."""
    if len(pool) > POOL_MAX: raise SystemExit(f'ITCM pool overflow: {len(pool)} > {POOL_MAX} bytes')
    ents = [e for e in autoload_entries(a) if e[0] != POOL_RAM]
    pool = bytes(pool) + b'\0' * (-len(pool) % 4)
    ents.append([POOL_RAM, len(pool), 0, pool])
    src = u32(a, MP + 8) - BASE
    body = b''.join(e[3] for e in ents)
    lst = b''.join(struct.pack('<3I', *e[:3]) for e in ents)
    ls = src + len(body)
    del a[src:]
    a += body + lst
    struct.pack_into('<II', a, MP, BASE + ls, BASE + ls + len(lst))

class Pool:
    def __init__(self, data=None): self.b = bytearray(data or b'')
    def alloc(self, data, align=4):
        self.b += b'\0' * (-len(self.b) % align)
        addr = POOL_RAM + len(self.b); self.b += data
        if len(self.b) > POOL_MAX: raise SystemExit(f'ITCM pool overflow ({len(self.b)} > {POOL_MAX})')
        return addr
    def read_cstr(self, addr):
        o = addr - POOL_RAM; e = self.b.index(0, o); return bytes(self.b[o:e])

def read_cstr(a, pool, addr):
    if POOL_RAM <= addr < POOL_RAM + POOL_MAX:
        return pool.read_cstr(addr)
    o = addr - BASE; return bytes(a[o:a.index(0, o)])

# ------------------------------------------------------------------ name entry
LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXY'
RIGHT = ['Z', '.', ',', "'", '-', '0', '1', '2', '3', '4', '5', '6', '7', '8', '9', '!', '?', '&', '/', '_']

def _key_layout(a):
    codes = [struct.unpack_from('<H', a, SJIS_TBL + 2 * i)[0] for i in range(SJIS_N)]
    hira = ''.join(bytes([c >> 8, c & 0xFF]).decode('cp932') for c in codes if 0x829F <= c <= 0x82F1) + '\u30fc'
    kata = ''.join(bytes([c >> 8, c & 0xFF]).decode('cp932') for c in codes if 0x8340 <= c <= 0x8396) + '\u30fc'
    keys = []   # (label, candidates or None for extra-row keys)
    for ch in LETTERS + 'Z':
        keys.append((FW[ord(ch)], FW[ord(ch)] + FW[ord(ch.lower())]))
    for ch in RIGHT[1:]:
        lab = FW[ord(ch)]
        keys.append((lab, '\u3000' if ch == '_' else lab))
    keys += [('\uff41', None), ('\u2606', None), ('\u3042', hira), ('\u30a2', kata)]
    if not KEEP_KANA: keys[-2:] = [(FW[ord(c)], FW[ord(c)]) for c in '()']
    assert len(keys) == 49 and len(hira) <= 90 and len(kata) <= 90
    return keys

def _asm(code, addr):
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
    enc, _ = ks.asm(code, addr)
    return bytes(enc)

def _bl(src, dst):
    off = (dst - (src + 8)) >> 2
    assert -(1 << 23) <= off < (1 << 23)
    return struct.pack('<I', 0xEB000000 | (off & 0xFFFFFF))

def _name_entry(a, pool, half_width=True, double_len=True):
    keys = _key_layout(a)
    empty = pool.alloc(b'\0\0')
    lab_addr = {}
    for lab, cand in keys:
        lab_addr[lab] = pool.alloc(sj(lab) + b'\0')
    # key label table
    for i, (lab, _) in enumerate(keys):
        struct.pack_into('<I', a, KEY_TBL + 4 * i, lab_addr[lab])
    # 50 candidate rows: keys with own candidates, then empties
    rows = [(lab, cand) for lab, cand in keys if cand is not None]
    assert len(rows) <= 50
    for r in range(50):
        o = ROW_TBL + 12 * r
        if r < len(rows):
            lab, cand = rows[r]
            struct.pack_into('<III', a, o, 0, lab_addr[lab], pool.alloc(sj(cand) + b'\0'))
        else:
            struct.pack_into('<III', a, o, 0, empty, empty)
    # extra rows: keep the original alphabet / symbol candidate strings, relabel
    struct.pack_into('<I', a, XROW_TBL + 4, lab_addr['\uff41'])
    struct.pack_into('<I', a, XROW_TBL + 16, lab_addr['\u2606'])
    if not (half_width or double_len): return
    for site, w in EXPECT.items():
        if hashlib.sha1(bytes(a[site - BASE:site - BASE + 4])).hexdigest() != w: raise SystemExit(f'unexpected code at {site:#x}')
    # tables: WIDE[c-0x20] = full-width code (big-endian u16 value), NARROW = same minus excluded
    wide = bytearray(); narrow = bytearray()
    for c in range(0x20, 0x7F):
        v = int.from_bytes(sj(FW[c]), 'big') if c in FW else 0
        wide += struct.pack('<H', v); narrow += struct.pack('<H', 0 if c in NO_NARROW else v)
    t_wide = pool.alloc(bytes(wide)); t_narrow = pool.alloc(bytes(narrow))
    wbuf = pool.alloc(b'\0' * 0x24)
    if double_len:
        at = pool.alloc(b'', 4)
        code = _asm('lsl r1, r1, #1; cmp r1, #0x20; movgt r1, #0x20; str r1, [r4, #0xd8]; bx lr', at)
        pool.b[at - POOL_RAM:] = code
        a[HOOK_SETMAX - BASE:HOOK_SETMAX - BASE + 4] = _bl(HOOK_SETMAX, at)
    if half_width:
        # narrow copy: r0=dst r1=src r7=max bytes (caller's limit, live in 0x020AFBB0)
        at = pool.alloc(b'', 4)
        code = f"""
        push {{r4, r5, r6, r8, lr}}
        mov r4, #0
        ldr r8, ={t_narrow:#x}
        Lloop: ldrb r2, [r1]
        cmp r2, #0
        beq Ldone
        cmp r2, #0x81
        blo Lone
        cmp r2, #0xa0
        blo Ltwo
        cmp r2, #0xe0
        blo Lone
        Ltwo: ldrb r3, [r1, #1]
        cmp r3, #0
        beq Ldone
        orr r5, r3, r2, lsl #8
        mov r6, #0
        Lsrch: mov r12, r6, lsl #1
        ldrh r12, [r8, r12]
        cmp r12, r5
        beq Lfound
        add r6, r6, #1
        cmp r6, #95
        blt Lsrch
        add r12, r4, #2
        cmp r12, r7
        bgt Ldone
        strb r2, [r0, r4]
        add r4, r4, #1
        strb r3, [r0, r4]
        add r4, r4, #1
        add r1, r1, #2
        b Lloop
        Lfound: add r6, r6, #0x20
        add r12, r4, #1
        cmp r12, r7
        bgt Ldone
        strb r6, [r0, r4]
        mov r4, r12
        add r1, r1, #2
        b Lloop
        Lone: add r12, r4, #1
        cmp r12, r7
        bgt Ldone
        strb r2, [r0, r4]
        mov r4, r12
        add r1, r1, #1
        b Lloop
        Ldone: mov r2, #0
        strb r2, [r0, r4]
        pop {{r4, r5, r6, r8, pc}}
        """
        code = _asm(code, at); pool.b[at - POOL_RAM:] = code
        a[HOOK_STRCPY - BASE:HOOK_STRCPY - BASE + 4] = _bl(HOOK_STRCPY, at)
        # widen: r0=view r1=default -> SetText(view, wbuf)
        at = pool.alloc(b'', 4)
        code = f"""
        push {{r4, r5, r6, lr}}
        ldr r2, ={wbuf:#x}
        mov r4, #0
        ldr r6, ={t_wide:#x}
        Wl: ldrb r3, [r1]
        cmp r3, #0
        beq Wd
        cmp r3, #0x80
        bhs Wna
        cmp r3, #0x20
        blo W1
        cmp r3, #0x7f
        bhs W1
        sub r12, r3, #0x20
        mov r12, r12, lsl #1
        ldrh r12, [r6, r12]
        cmp r12, #0
        beq W1
        add r5, r4, #2
        cmp r5, #0x20
        bgt Wd
        mov r5, r12, lsr #8
        strb r5, [r2, r4]
        add r4, r4, #1
        strb r12, [r2, r4]
        add r4, r4, #1
        add r1, r1, #1
        b Wl
        Wna: cmp r3, #0xa0
        blo W2
        cmp r3, #0xe0
        blo W1
        W2: ldrb r5, [r1, #1]
        cmp r5, #0
        beq Wd
        add r12, r4, #2
        cmp r12, #0x20
        bgt Wd
        strb r3, [r2, r4]
        add r4, r4, #1
        strb r5, [r2, r4]
        add r4, r4, #1
        add r1, r1, #2
        b Wl
        W1: add r12, r4, #1
        cmp r12, #0x20
        bgt Wd
        strb r3, [r2, r4]
        add r4, r4, #1
        add r1, r1, #1
        b Wl
        Wd: mov r3, #0
        strb r3, [r2, r4]
        mov r1, r2
        pop {{r4, r5, r6, lr}}
        b {SETTEXT:#x}
        """
        code = _asm(code, at); pool.b[at - POOL_RAM:] = code
        a[HOOK_SETDEF - BASE:HOOK_SETDEF - BASE + 4] = _bl(HOOK_SETDEF, at)

def apply_name_entry(arm9, fs_dir=None, *, half_width=True, double_len=True):
    """Stand-alone: patch name entry into `arm9` (bytearray, edited in place)."""
    pool = Pool(read_pool(arm9))
    _name_entry(arm9, pool, half_width, double_len)
    write_pool(arm9, pool.b)
    return arm9

# ------------------------------------------------------------------ strings
def enc(t): return t.replace('\\n', '\n').encode('cp932')

def load_rows(src):
    if isinstance(src, (list, tuple)): rows = [dict(r) for r in src]
    else:
        with open(src, encoding='utf-8-sig', newline='') as f: rows = list(csv.DictReader(f))
    for r in rows:
        r['off'] = int(r['offset'], 16); r['max'] = int(r['max_bytes'])
        r['sites'] = [int(x, 16) for x in r['ref_sites'].split(';') if x]
        r['english'] = r.get('english') or ''
    return rows

def build_arm9(src, arm9, *, align=4, repack=False, name_entry=True, half_width=True,
               double_len=True, log=print):
    rows = load_rows(src)
    a = bytearray(arm9); orig = bytes(arm9)
    if read_pool(a) is not None: raise SystemExit('build_arm9 needs the original arm9 (pool already present)')
    pool = Pool(); errors = []
    for r in rows:
        if orig[r['off']:r['off'] + len(enc(r['japanese']))] != enc(r['japanese']):
            errors.append(f"{r['offset']}: arm9 does not match CSV japanese")
    if errors: raise SystemExit('\n'.join(errors[:20]))
    def _ne(r):   # strings owned by the name-entry tables (rewritten by _name_entry)
        return r['sites'] and all(KEY_TBL <= x < KEY_TBL + 49 * 4 or ROW_TBL <= x < ROW_TBL + 50 * 12
                                  or x in (XROW_TBL + 4, XROW_TBL + 16) for x in r['sites'])
    kana = [r for r in rows if _ne(r)] if name_entry else []
    kana_ids = {id(r) for r in kana}
    fixed = [r for r in rows if r['ref_type'] == 'fixed']
    reloc = [r for r in rows if r['ref_type'] != 'fixed' and id(r) not in kana_ids]
    for r in fixed:
        if r['english']:
            b = enc(r['english'])
            if len(b) > r['max']: errors.append(f"{r['offset']} fixed field: {len(b)} > {r['max']}: {r['english']!r}"); continue
            a[r['off']:r['off'] + r['max'] + 1] = b + b'\0' * (r['max'] + 1 - len(b))
    free = [(r['off'], r['off'] + r['max'] + 1) for r in kana]   # reclaimed (tables are rewritten)
    for s, e in free: a[s:e] = b'\0' * (e - s)
    need = []
    if repack:
        for r in reloc:
            s, e = r['off'], r['off'] + r['max'] + 1
            a[s:e] = b'\0' * (e - s); free.append((s, e))
            need.append((r, enc(r['english'] or r['japanese'])))
    else:
        for r in reloc:
            s, e = r['off'], r['off'] + r['max'] + 1
            if not r['english']:
                fs = (s + len(enc(r['japanese'])) + 1 + align - 1) // align * align
                if fs < e: free.append((fs, e))
                continue
            b = enc(r['english'])
            if len(b) + 1 <= e - s:
                a[s:e] = b + b'\0' * (e - s - len(b))
                fs = (s + len(b) + 1 + align - 1) // align * align
                if fs < e: free.append((fs, e))
            else:
                a[s:e] = b'\0' * (e - s); free.append((s, e)); need.append((r, b))
    # merge adjacent free ranges
    free.sort(); merged = []
    for s, e in free:
        if merged and merged[-1][1] >= s: merged[-1][1] = max(merged[-1][1], e)
        else: merged.append([s, e])
    need.sort(key=lambda x: -len(x[1]))
    placed = {}; in_img = 0
    for r, b in need:
        n = len(b) + 1; best = None
        for reg in merged:
            s2 = (reg[0] + align - 1) // align * align
            room = reg[1] - s2
            if room >= n and (best is None or room < best[1]): best = (reg, room, s2)
        if best:
            reg, _, s2 = best; a[s2:s2 + n] = b + b'\0'; reg[0] = s2 + n
            placed[id(r)] = BASE + s2; in_img += 1
        else:
            placed[id(r)] = pool.alloc(b + b'\0', 1 if align < 4 else align)
    for r in reloc:
        if id(r) not in placed: continue
        for site in r['sites']:
            if u32(orig, site) != BASE + r['off']:
                errors.append(f"{r['offset']}: site {site:#x} holds {u32(orig, site):#x}"); continue
            struct.pack_into('<I', a, site, placed[id(r)])
    pool_strings = len(pool.b)
    if name_entry: _name_entry(a, pool, half_width, double_len)
    # verify
    for r in reloc:
        want = enc(r['english'] or r['japanese'])
        for site in r['sites']:
            if read_cstr(a, pool, u32(a, site)) != want: errors.append(f"{r['offset']}: verify failed at {site:#x}")
    for r in fixed:
        if bytes(a[r['off']:a.index(0, r['off'])]) != enc(r['english'] or r['japanese']):
            errors.append(f"{r['offset']}: fixed verify failed")
    if errors: raise SystemExit('\n'.join(errors[:30]))
    write_pool(a, pool.b)
    log(f"arm9: {len(need)} strings moved ({in_img} in-image, {len(need) - in_img} to ITCM pool, "
        f"{pool_strings} B); pool total {len(pool.b)}/{POOL_MAX} B; "
        f"in-image free left {sum(e - s for s, e in merged)} B")
    return bytes(a)

if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('csv'); ap.add_argument('out')
    ap.add_argument('--in', dest='inp', required=True, help='ORIGINAL arm9.bin')
    ap.add_argument('--align', type=int, default=4); ap.add_argument('--repack', action='store_true')
    ap.add_argument('--no-name-entry', action='store_true')
    x = ap.parse_args()
    out = build_arm9(x.csv, open(x.inp, 'rb').read(), align=x.align, repack=x.repack,
                     name_entry=not x.no_name_entry)
    open(x.out, 'wb').write(out); print('wrote', x.out, len(out))
