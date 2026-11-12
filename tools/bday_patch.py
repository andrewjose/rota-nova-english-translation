#!/usr/bin/env python3
"""bday_patch.py - birthday calendar on the character-select screen (MO01).

How the original draws it (traced for v0.3.1):
  0x020A04D4 creates a 240x72 off-screen text surface (window at obj+4, 0x020D3AFC w=0xF0 h=0x48)
  and prints six strings into it with the text printer (obj on the stack, sp+0x20, 0x020D5404):
      line 0  " 1 2 ... 910 (full-width)\n"   (names.csv 0x1502ec)   days 1-10, 24 px per cell (2 full-width chars)
      line 1  "11 ... 20 (fw)\n"          (0x150318)            days 11-20
      line 2  "21 ... 30 (fw)\n"          (0x150344)            days 21-30
      line 3  "31 (fw)\n"                   (0x150370)            day 31
      line 4  "tsuki\n"                     (0x150378)            month suffix, 12 px
      line 5  "tanjoubi"                   (0x15037c)            box title, 36 px
  The screen never shows that surface directly: it copies rectangles out of it.
      day d (cursor grid, 0x0209FC10): src x = 24*((d-1)%10), y = 12*((d-1)/10), 24x12
      month header (0x020A014C):       the DAY cell of index month-1, 24x12, drawn at (0x72,0x38)
                                       + "tsuki" src (0,48) 12x12, drawn at (0x8A,0x38)
      title:                           src (0,60) 36x12
  So every number must sit inside its own 24-px cell. With the VWF (space 4 px, digits 6 px) no
  string of spaces can do that (single-digit cells need 18 px of padding), hence "3  4Mo",
  numbers split between cells and the misaligned cursor in v0.3.

Fix:
  * The first five prints (0x020A05E8..0x020A0620) become one `bl bday_draw`. bday_draw (ITCM pool)
    prints from a table of (x, y, text) entries, setting the printer pen (obj+0x24 x, +0x28 y, relative
    to obj+4/+8) before each one, with auto-wrap (obj+0x14) off while it runs:
      day d     right-aligned in its cell: x = 24*((d-1)%10) + 24 - 6*digits, y = 12*((d-1)/10)
                (JP had the full-width digit in the right half of the cell; same look)
      month m   3-letter name centred in a 20-px cell on line 4: x = 20*(m-1) + pad, y = 48
    then leaves the pen at (0, 60) for the untouched "tanjoubi"/"Birthday" print.
  * Month header: src cell (24*(i%10), 12*(i/10)) 24 wide -> (20*i, 48) 20 wide; it is drawn at
    x 0x80 instead of 0x72 so the name is centred between the arrows (JP "3-tsuki" centre ~ x 138).
    The month-suffix blit is pointed at src (0,36) (blank: "31" is right-aligned in its cell).
  * names.csv rows 0x1502ec-0x150378 are no longer printed (kept in the CSV; harmless).
apply(arm9: bytearray, widths: 96-byte advance table for 0x20..0x7F) -> dict.
Needs the ne_patches ITCM pool (apply right after ne_patches.build_arm9). Second call is a no-op.
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
import ne_patches as NE

BASE = 0x02000000
MAGIC = b'BDY1'
PRINT = 0x020D5404
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
CELL, ROWH, MCELL, MROW = 24, 12, 20, 48
HDR_X_NEW = 0x80

def _w(a, addr): return struct.unpack_from('<I', a, addr - BASE)[0]
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
def _asm(s, addr): return bytes(_ks.asm(s, addr)[0])

# (address, SHA-1 of the original instruction, new asm)
FIRST = 0x020A05E8          # ldr r1,=row1 ; add r0,sp,#0x20 ; bl print  (x5, last one at 0x020A0620)
LAST = 0x020A0624           # ldr r1,="tanjoubi" (kept)
SITES = [
    (0x020A0154, '3c0c406a9510cd662372007b6848a4689a4d6894', 'mov r2, #%d' % MCELL),      # month blit width 24 -> 20
    (0x020A0188, 'f7144d463bda9b1e012f4eb037f2dfc9ee12c46d', 'mul r2, r7, r2'),           # src x = 20 * month index
    (0x020A018C, 'fb2fb3eea266ed83259f73e1ff432a50861edcdc', 'mov r3, #%d' % MROW),       # src y = 48 (line 4)
    (0x020A01E4, '85f6f282f75759de7c46166d9a299065bd59ca3f', 'mov r3, #0x24'),            # suffix blit src (0,36): blank
]
HDR_POS = 0x02119E74        # {x, y} where the month cell is drawn (u32 pair)

def _text_x(s, widths):
    return sum(widths[ord(c) - 0x20] for c in s)

def table(widths):
    t = bytearray()
    def ent(x, y, s):
        b = s.encode('ascii'); t.extend(bytes([x, y, len(b)]) + b + b'\0')
    for d in range(1, 32):
        s = str(d); c, r = (d - 1) % 10, (d - 1) // 10
        ent(c * CELL + CELL - _text_x(s, widths), r * ROWH, s)
    for i, m in enumerate(MONTHS):
        ink = _text_x(m, widths) - 1                      # advance includes 1 px spacing
        ent(i * MCELL + max(0, (MCELL - ink) // 2), MROW, m)
    t.append(0xFF)
    return bytes(t)

CODE = """
    push {r4, r5, r6, lr}
    mov  r4, r0
    ldr  r6, [r4, #0x14]
    mov  r0, #0
    str  r0, [r4, #0x14]
    adr  r5, tbl
loop:
    ldrb r0, [r5]
    cmp  r0, #0xff
    beq  done
    ldr  r1, [r4, #4]
    add  r0, r0, r1
    str  r0, [r4, #0x24]
    ldrb r0, [r5, #1]
    ldr  r1, [r4, #8]
    add  r0, r0, r1
    str  r0, [r4, #0x28]
    add  r1, r5, #3
    ldrb r0, [r5, #2]
    add  r5, r1, r0
    add  r5, r5, #1
    mov  r0, r4
    bl   %#x
    b    loop
done:
    ldr  r0, [r4, #4]
    str  r0, [r4, #0x24]
    ldr  r0, [r4, #8]
    add  r0, r0, #60
    str  r0, [r4, #0x28]
    str  r6, [r4, #0x14]
    pop  {r4, r5, r6, pc}
tbl:
"""

def build(addr, widths):
    code = _asm(CODE % PRINT, addr + 4)
    return MAGIC + code + table(widths)

def _patched_words(L):
    out = {s: _asm(n, s) for s, o, n in SITES}
    out[FIRST] = _asm('add r0, sp, #0x20', FIRST)
    out[FIRST + 4] = _asm('bl %#x' % L, FIRST + 4)
    for a in range(FIRST + 8, LAST, 4): out[a] = _asm('mov r0, r0', a)
    return out

def apply(arm9, widths):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    raw = NE.read_pool(a)
    if raw is None: raise SystemExit('bday_patch: no ITCM pool (apply after ne_patches.build_arm9)')
    i = raw.find(MAGIC)
    while i >= 0 and i % 4: i = raw.find(MAGIC, i + 1)
    if i >= 0:
        L = NE.POOL_RAM + i + 4
        ok = all(bytes(a[s - BASE:s - BASE + 4]) == w for s, w in _patched_words(L).items())
        if not ok: raise SystemExit('bday_patch: a different BDY1 patch is present')
        return dict(already=True, helper=hex(L))
    for s, o, n in SITES:
        if _sha1(a[s - BASE:s - BASE + 4]) != o: raise SystemExit('bday_patch: unexpected bytes at %#x' % s)
    exp = 'c9df6d2826f1a26d9c8af2d32c26fdf7d3309822'   # SHA-1 of ldr r1,[pc,#0x74] ; add r0,sp,#0x20 (row 1)
    if _sha1(a[FIRST - BASE:FIRST - BASE + 8]) != exp or _w(a, FIRST + 8) >> 24 != 0xEB:
        raise SystemExit('bday_patch: unexpected calendar print code at %#x' % FIRST)
    if _sha1(a[HDR_POS - BASE:HDR_POS - BASE + 8]) != 'fd048f475acfc61b2c4d3283fe8bd9b06da20d0d':   # {0x72, 0x38}
        raise SystemExit('bday_patch: unexpected header position at %#x' % HDR_POS)
    pool = NE.Pool(raw)
    at = pool.alloc(b'', 4)
    blob = build(at, widths)
    pool.b += blob
    if len(pool.b) > NE.POOL_MAX: raise SystemExit('bday_patch: ITCM pool overflow')
    NE.write_pool(a, pool.b)
    L = at + 4
    for s, w in _patched_words(L).items(): a[s - BASE:s - BASE + 4] = w
    struct.pack_into('<I', a, HDR_POS - BASE, HDR_X_NEW)
    return dict(helper=hex(L), size=len(blob))
