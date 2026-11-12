#!/usr/bin/env python3
"""vwf.py - variable-width half-width font for Daikoukai Jidai IV: Rota Nova (DS, ADKJ).

    apply_vwf(arm9: bytearray)        full VWF (DrawString, text printer, measure, centering, HELP)
    apply_help_fix(arm9: bytearray)   no VWF; only fixes HELP so single ASCII bytes lay out
                                      correctly (all widths 6 px). Use this if VWF is not wanted.

Both modify `arm9` in place (it GROWS: the ITCM autoload block is extended) and return a dict
summary. They verify every original instruction first (by SHA-1), are a no-op if the same patch is already
present, and raise if the bytes are anything else. Only one of the two may be applied.

New code + width table live in ITCM right after the existing ITCM autoload block
(0x01FF9B20 in the original; free up to overlay 0 at 0x01FFA000).
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

BASE = 0x02000000
MODPARAMS = 0xB4C           # arm9 file offset of the SDK module params
ITCM_LIMIT = 0x01FFA000     # overlay 0 is linked here
FONT = 0x02125A60           # 95 glyphs (0x21-0x7F) x 11 bytes, 6 px wide, MSB = left
MAGIC = b'VWF1'

# ---------------------------------------------------------------- width table
def make_font(arm9, vwf=True):
    """returns (new_font_bytes, table[96] for chars 0x20..0x7F)"""
    f = bytearray(arm9[FONT - BASE:FONT - BASE + 95 * 11])
    tbl = [6] * 96
    if not vwf:
        return bytes(f), bytes(tbl)
    # draw the missing underscore (bottom row, 5 px)
    u = (ord('_') - 0x21) * 11
    if not any(f[u:u + 11]):
        f[u + 10] = 0xF8
    tbl[0] = 4                                   # space
    # capital I gets serifs so it differs from l (both are a bare 1 px stroke in this font)
    i = (ord('I') - 0x21) * 11
    rows = [r for r in range(11) if f[i + r]]
    if rows and all(f[i + r] == 0x20 for r in rows):
        for r in rows: f[i + r] = 0x40
        f[i + rows[0]] = 0xE0; f[i + rows[-1]] = 0xE0
    for c in range(0x21, 0x80):
        g = f[(c - 0x21) * 11:(c - 0x21) * 11 + 11]
        m = 0
        for b in g: m |= b
        cols = [k for k in range(8) if m & (0x80 >> k)]
        if not cols:
            tbl[c - 0x20] = 3; continue
        lo, hi = cols[0], cols[-1]
        if chr(c).isdigit():
            continue                             # tabular digits: keep 6 px, keep position
        if lo:                                   # left-align the glyph
            for r in range(11):
                f[(c - 0x21) * 11 + r] = (g[r] << lo) & 0xFF
        tbl[c - 0x20] = hi - lo + 2              # ink + 1 px spacing
    return bytes(f), bytes(tbl)

# ---------------------------------------------------------------- ITCM code
ITCM_ASM = r"""
vwf_w:                      @ r0 = byte -> r0 = advance in px. clobbers r0 only.
    and   r0, r0, #0xff
    sub   r0, r0, #0x20
    cmp   r0, #0x5f
    movhi r0, #6
    bxhi  lr
    ldrb  r0, [pc, r0]      @ table follows the next instruction
    bx    lr
tbl:
    .space 96
ds_adv:                     @ DrawString ASCII advance (was: add r5,r5,#6)
    mov   ip, lr
    ldrb  r0, [r7]
    bl    vwf_w
    add   r5, r5, r0
    bx    ip
pr_adv:                     @ text printer ASCII advance (was: ldr r2,[sp,#0x34])
    ldr   r2, [sp, #0x34]
    cmp   r2, #6
    bxne  lr
    mov   ip, lr
    ldrb  r0, [r9, #-1]
    bl    vwf_w
    mov   r2, r0
    bx    ip
help_acc:                   @ HELP link label: sb += width(r0), r0 preserved
    mov   ip, lr
    mov   r3, r0
    bl    vwf_w
    add   r9, r9, r0
    mov   r0, r3
    bx    ip
units0:                     @ strlen replacement for printer centering
    mov   r1, #0
    mov   r2, #0
measure:                    @ replaces 0x020CF348: r0=str, r1=*count|0, r2=*hasSJIS|0 -> units
    push  {r4-r8, lr}
    mov   r4, #0
    mov   r5, #0
    mov   r6, #0
    mov   r7, #0
m_loop:
    ldrb  r3, [r0]
    cmp   r3, #0
    beq   m_done
    cmp   r3, #0xa
    beq   m_done
    cmp   r3, #0x1b
    bne   m_chr
    ldrb  ip, [r0, #1]
    cmp   ip, #0
    beq   m_chr
    add   r0, r0, #1
    cmp   ip, #0x41
    cmpne ip, #0x43
    bne   m_esc2
    ldrb  ip, [r0, #1]
    cmp   ip, #0
    addne r0, r0, #1
m_esc2:
    add   r0, r0, #1
    b     m_loop
m_chr:
    cmp   r3, #0x81
    blo   m_asc
    cmp   r3, #0xfc
    bhi   m_asc
    ldrb  ip, [r0, #1]
    cmp   ip, #0
    beq   m_asc
    mov   r4, #1
    add   r5, r5, #1
    add   r6, r6, #2
    add   r0, r0, #2
    b     m_loop
m_asc:
    mov   r8, r0
    mov   r0, r3
    bl    vwf_w
    add   r7, r7, r0
    add   r0, r8, #1
    b     m_loop
m_done:
    add   r7, r7, #5
    mov   ip, #0x2a00
    orr   ip, ip, #0xab
    mul   r3, r7, ip
    lsr   r3, r3, #16
    add   r6, r6, r3
    add   r5, r5, r3
    cmp   r1, #0
    strne r5, [r1]
    cmp   r2, #0
    strne r4, [r2]
    mov   r0, r6
    pop   {r4-r8, pc}
"""

_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)

def asm(src, addr):
    enc, _ = _ks.asm(src, addr)
    return bytes(enc)

def build_itcm(addr, tbl):
    src = '\n'.join(l.split('@')[0].rstrip() for l in ITCM_ASM.splitlines())
    code = asm(src, addr + 4)
    # symbol offsets: every instruction is 4 bytes, `.space 96` is 96
    labels = {}; pos = addr + 4
    for l in src.splitlines():
        s = l.strip()
        if not s: continue
        if s.endswith(':'): labels[s[:-1]] = pos
        elif s.startswith('.space'): pos += int(s.split()[1])
        else: pos += 4
    assert pos == addr + 4 + len(code), (hex(pos), len(code))
    t = labels['tbl'] - addr
    blob = bytearray(MAGIC + code)
    blob[t:t + 96] = tbl
    while len(blob) % 32: blob.append(0)
    return bytes(blob), labels

# ---------------------------------------------------------------- autoload plumbing
def autoload_info(a):
    ls, le, ds = struct.unpack_from('<3I', a, MODPARAMS)
    secs = []; p = ds - BASE
    for o in range(ls - BASE, le - BASE, 12):
        ram, size, bss = struct.unpack_from('<3I', a, o)
        secs.append(dict(entry=o, ram=ram, size=size, bss=bss, file=p)); p += size
    return secs

def itcm_section(a):
    for s in autoload_info(a):
        if 0x01FF8000 <= s['ram'] < 0x02000000: return s
    raise SystemExit('no ITCM autoload section')

def find_block(a):
    s = itcm_section(a)
    # look for our magic inside the ITCM section data
    d = bytes(a[s['file']:s['file'] + s['size']])
    i = d.find(MAGIC)
    while i >= 0 and i % 4: i = d.find(MAGIC, i + 1)
    return (s['ram'] + i, s['file'] + i) if i >= 0 else (None, None)

def grow_itcm(a, blob):
    s = itcm_section(a)
    if s['bss']: raise SystemExit('ITCM section has bss; layout changed')
    old_end = s['ram'] + s['size']
    new_end = old_end + len(blob)
    if new_end > ITCM_LIMIT: raise SystemExit('ITCM gap too small (%#x > %#x)' % (new_end, ITCM_LIMIT))
    ins = s['file'] + s['size']
    a[ins:ins] = blob
    n = len(blob)
    struct.pack_into('<I', a, s['entry'] + n + 4, s['size'] + n) if s['entry'] >= ins else \
        struct.pack_into('<I', a, s['entry'] + 4, s['size'] + n)
    ls, le = struct.unpack_from('<2I', a, MODPARAMS)
    if ls - BASE >= ins:
        struct.pack_into('<2I', a, MODPARAMS, ls + n, le + n)
    # OS_GetInitArenaLo(ITCM) literal(s) == old end of ITCM autoload
    lits = [o for o in range(0, 0x170000, 4) if struct.unpack_from('<I', a, o)[0] == old_end]
    for o in lits: struct.pack_into('<I', a, o, new_end)
    return old_end, lits

# ---------------------------------------------------------------- patch sites
def bl(src, dst):
    off = (dst - src - 8) >> 2
    return struct.pack('<I', 0xEB000000 | (off & 0xFFFFFF))

def b_(src, dst):
    off = (dst - src - 8) >> 2
    return struct.pack('<I', 0xEA000000 | (off & 0xFFFFFF))

def I(s, addr=0): return asm(s, addr)

def help_sites(L):
    """HELP layout 0x0207CE1C: switch the column counter from half-width units to pixels and
    lay out non-SJIS text one byte at a time (the original copies bytes in pairs)."""
    S = []   # (address, SHA-1 of the original instruction, new instruction)
    S += [(0x0207CED4, '8093ca112da21a14f6ad9e9214ff0ba92086f3be', 'mov r1,#1'),               # SJIS x = col
          (0x0207CF0C, 'f67b0af779010c91daaec5716d8215c277126e94', 'add r9,r9,#0xc'),
          (0x0207CF3C, 'caf167bde4a788996e7b7b15112a5c309dab9b7f', ('bl', L['help_acc'])),  # link label byte widths
          (0x0207CF40, '5ae05771272962c415ebf21ab723cd04a66df0ad', 'cmp r9,#0xf1'),
          (0x0207CF50, '9446f9a13ab414da43bd77ed12df62b6af893df1', 'subgt r9,r9,r7'),
          (0x0207CF54, '94234390da404e36a0d94aed3098f94b785d5fcb', 'movgt r7,r5'),
          (0x0207CF74, '1a366bb578e7c2663b55291cf6f9a40985ab3408', 'sub r2,r9,r7'),            # link width in px
          (0x0207CF84, 'd242efdd8e95d32e2377d03e53fd583a1147e0dc', 'mov r0,#1'),
          (0x0207CBF8, '14651882c2454a9d72f886c3a49e270bcb338430', 'mov r3,#1'),               # link hit-rect scale
          (0x0207D00C, '5ae05771272962c415ebf21ab723cd04a66df0ad', 'cmp r9,#0xf1')]         # wrap at 241 px
    new = ['mov r2,#0xc', 'strb r0,[sp,#0x38]', 'mul r2,r8,r2', 'strb r5,[sp,#0x39]',
           'str r9,[sp,#0x9c]', 'str r2,[sp,#0xa0]', 'add r0,sp,#0x78', 'mov r1,r4',
           'add r10,r10,#1', ('bl', 0x020D5404), 'ldrb r0,[r10,#-1]', ('bl', L['vwf_w']),
           'add r9,r9,r0', ('b', 0x0207D00C), 'mov r0,r0']
    old = [  # SHA-1 of the 15 original words at 0x0207CFD0..0x0207D008
           '8093ca112da21a14f6ad9e9214ff0ba92086f3be',
           '354b6be7aa78eb5ca9b199edeea3fd0e211e5c0f',
           '3328e95d156d598813179cc8e2967f0f30fedf69',
           'a1cfe418a6e60f7cc2e4497cc878820397014210',
           'd10e4cb0f14952285425fe15604647965a000dd1',
           '35bc8c63f345c63ff0fc73415ec92670367f4429',
           'e7069509308c31152443d354d880b76d833a32de',
           'ff531af3426f8c5045601058223757deda55dc2a',
           '4cd812410b08ad2dc6008bd6f7c1fe32f69701ba',
           '11fbac4d2b288b24e7ead10b15e2fb668cd02d39',
           '01231324d05ce99c31d7124c5fccf5db50ab1b72',
           'c51ccfe5fcbd737a438a73c1b6a99fa1816692a0',
           '4b1583daa5b74ba9e05e7c07ee2ddc409d19a988',
           '7ab9ac7a5169960a12994857863cd64c6cf86a56',
           'f67b0af779010c91daaec5716d8215c277126e94',
    ]
    for k in range(15):
        S.append((0x0207CFD0 + 4 * k, old[k], new[k]))
    return S

def vwf_sites(L):
    return [(0x020D169C, '048afc5a70d5c9db34f2499f87b2e31e9595c3ff', ('bl', L['ds_adv'])),
            (0x020D57E4, '6c902b748d5689bcd07f23b2d356d02192fe24ca', ('bl', L['pr_adv'])),
            (0x020CF348, 'f8e8e16b6fd834b00f03556cf8fa555429ae01b6', ('b', L['measure'])),
            (0x020D52F8, 'd03890ce88804c85ebe178859f000a07a3a01958', ('bl', L['units0']))]

def enc(x, addr):
    if isinstance(x, tuple):
        return (bl if x[0] == 'bl' else b_)(addr, x[1])
    return I(x, addr)

def _apply(a, vwf):
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    font, tbl = make_font(a, vwf)
    ram, fo = find_block(a)
    if ram is not None:
        # already installed: verify it is the same mode, then no-op
        blob, L = build_itcm(ram, tbl)
        if bytes(a[fo:fo + len(blob)]) != blob:
            raise SystemExit('a different VWF/HELP patch is already installed')
        sites = help_sites(L) + (vwf_sites(L) if vwf else [])
        for addr, o, n in sites:
            if a[addr - BASE:addr - BASE + 4] != enc(n, addr):
                raise SystemExit('VWF block present but site %#x not patched' % addr)
        return dict(already=True, itcm=hex(ram))
    s = itcm_section(a)
    ram = s['ram'] + s['size']
    blob, L = build_itcm(ram, tbl)
    sites = help_sites(L) + (vwf_sites(L) if vwf else [])
    for addr, o, n in sites:            # verify before touching anything
        if _sha1(a[addr - BASE:addr - BASE + 4]) != o:
            raise SystemExit('unexpected bytes at %#x: %s (SHA-1 of the original instruction does not match)'
                             % (addr, a[addr - BASE:addr - BASE + 4].hex()))
    for addr, o, n in sites:
        a[addr - BASE:addr - BASE + 4] = enc(n, addr)
    if vwf:
        a[FONT - BASE:FONT - BASE + len(font)] = font
    old_end, lits = grow_itcm(a, blob)       # last: shifts bytes after the ITCM data
    return dict(already=False, itcm=hex(ram), itcm_bytes=len(blob), arena_literals=[hex(BASE + o) for o in lits],
                labels={k: hex(v) for k, v in L.items()}, table=list(tbl))

def apply_vwf(arm9): return _apply(arm9, True)
def apply_help_fix(arm9): return _apply(arm9, False)

if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read())
    r = (apply_help_fix if '--help-only' in sys.argv else apply_vwf)(a)
    print({k: v for k, v in r.items() if k != 'table'})
    if len(sys.argv) > 2 and not sys.argv[2].startswith('--'):
        open(sys.argv[2], 'wb').write(a)
