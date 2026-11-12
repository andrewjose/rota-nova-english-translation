#!/usr/bin/env python3
"""cannonpick_patch.py - Shipyard > Refit > Equip > Cannons picker cells (MO17).

Traced: each picker cell (0x02019880..) prints into a 144x12 text surface that the screen
shows as TWO lines of 72 px (x 0-71 = line 1, x 72-143 = line 2):
    printf(printer, "%-12s<iryoku>%s", name, power)       0x020199BC -> 0x020D5200 (names.csv 0x133140)
    "Long" label at pen x 0x6C (= line 2, x 36) for long-range guns
JP pads the name to 12 half-width units = exactly 72 px, so <iryoku>N starts line 2. With the VWF the
padded name is 33-59 px, "Pow" lands at the end of line 1 and the digit is split across the fold
("Pedrero  Pow3" + stray ":" on line 2).

Fix: the printf call becomes `bl cpk_print` (ITCM pool). cpk_print prints the name with "%s", sets
the pen to x = left + 72 (start of line 2), and prints the rest of the format after its first
"%...s" conversion ("Pow%s") with the power value. Result = the JP layout: name on line 1,
"Pow N" at the start of line 2, "Long" after it at x 36. The CSV string stays "%-12sPow%s" (the
padding spec is ignored); anything before the first %s is not printed.
apply(arm9: bytearray) -> dict. Needs the ne_patches ITCM pool. Second call is a no-op.
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
import ne_patches as NE

BASE = 0x02000000
MAGIC = b'CPK1'
SITE = 0x020199BC            # bl 0x020D5200 (printf into the cell printer)
ORIG_SITE = '916220cdd864602d5f7704363c4294e4dc87e9a9'   # SHA-1 of that original bl
PRINTF = 0x020D5200
LINE2_X = 72
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
def _asm(s, addr): return bytes(_ks.asm(s, addr)[0])
def _w(a, addr): return struct.unpack_from('<I', a, addr - BASE)[0]

CODE = """
    push {r4, r5, r6, lr}
    mov  r4, r0
    mov  r6, r3
skip:                        @ r5 = first char after the first conversion (pct ... s)
    ldrb r0, [r1], #1
    cmp  r0, #0
    beq  nofmt
    cmp  r0, #0x25
    bne  skip
spec:
    ldrb r0, [r1], #1
    cmp  r0, #0
    beq  nofmt
    cmp  r0, #0x73
    bne  spec
    mov  r5, r1
    b    go
nofmt:
    sub  r5, r1, #1          @ points at the terminating NUL -> prints nothing
go:
    mov  r0, r4
    adr  r1, s_fmt
    bl   %#x
    ldr  r0, [r4, #4]
    add  r0, r0, #%d
    str  r0, [r4, #0x24]
    ldr  r0, [r4, #8]
    str  r0, [r4, #0x28]
    mov  r0, r4
    mov  r1, r5
    mov  r2, r6
    bl   %#x
    pop  {r4, r5, r6, pc}
s_fmt:
"""

def build(addr):
    code = _asm(CODE % (PRINTF, LINE2_X, PRINTF), addr + 4)
    blob = MAGIC + code + b'%s\0\0'
    return blob

def apply(arm9):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    raw = NE.read_pool(a)
    if raw is None: raise SystemExit('cannonpick_patch: no ITCM pool (apply after ne_patches.build_arm9)')
    i = raw.find(MAGIC)
    while i >= 0 and i % 4: i = raw.find(MAGIC, i + 1)
    if i >= 0:
        L = NE.POOL_RAM + i + 4
        if bytes(a[SITE - BASE:SITE - BASE + 4]) != _asm('bl %#x' % L, SITE):
            raise SystemExit('cannonpick_patch: a different CPK1 patch is present')
        return dict(already=True, helper=hex(L))
    if _sha1(a[SITE - BASE:SITE - BASE + 4]) != ORIG_SITE:
        raise SystemExit('cannonpick_patch: unexpected bytes at %#x' % SITE)
    pool = NE.Pool(raw)
    at = pool.alloc(b'', 4)
    pool.b += build(at)
    NE.write_pool(a, pool.b)
    L = at + 4
    a[SITE - BASE:SITE - BASE + 4] = _asm('bl %#x' % L, SITE)
    return dict(helper=hex(L))
