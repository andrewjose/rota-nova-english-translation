#!/usr/bin/env python3
"""nlflush_patch.py - fix "stray letter at end of line" in the DK4 Rota Nova text printer.

Bug (original game code, latent in Japanese, exposed by English):
  The mode-5 text surface (vtable 0x021603E4 and its derived class 0x02152DB8, char-draw
  0x020D4DA8) buffers single-byte characters in PAIRS: an ASCII char is stored as "pending"
  (obj+0x3C x, +0x40 y, +0x44 char) and only drawn, together with the next single-byte
  char, by flush 0x020D4EC4 (DrawString of the 2-char string at the pending position).
  The printer's newline routine 0x020D596C (explicit '\n' and auto-wrap) does NOT flush.
  So when a line ends with an odd number of single-byte chars since the last SJIS char,
  the last char stays pending; the first char of the next line is then drawn as its pair
  partner at the END of the previous line ("...sets sail.R"), while the printer still
  advances x for it on the new line (next line starts indented by that char's width).

Fix: hook the entry of newline 0x020D596C. If the object's char-draw method is 0x020D4DA8,
  call flush(obj, 0) first (draws the pending char alone at its own position and clears
  pending; no-op when nothing is pending), then run the original newline.
  Code (13 words incl. literal + magic) is appended to the ITCM autoload block after the VWF block
  (free up to overlay 0 at 0x01FFA000), using the same plumbing as pipeline/tools/vwf.py.

Usage:  import nlflush_patch; info = nlflush_patch.apply(arm9_bytearray)
Apply AFTER every other arm9 patch (it grows the ITCM autoload block, like vwf.py).
Idempotent: a second apply() is a no-op.
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

BASE = 0x02000000
MODPARAMS = 0xB4C
ITCM_LIMIT = 0x01FFA000
MAGIC = b'NLF1'
NEWLINE = 0x020D596C          # printer newline (x = left, y += line height)
FLUSH = 0x020D4EC4            # pair-buffer flush(this, second_char)
CHARDRAW = 0x020D4DA8         # pair-buffering char-draw method (vtable +0x0C)
ORIG_FIRST = 'c53440cd392b8ef4133588e5daaa73352652ae25'   # SHA-1 of the original first instruction of the newline routine
CHARDRAW_SHA1 = 'f8e8e16b6fd834b00f03556cf8fa555429ae01b6'   # SHA-1 of the first instruction of the pair-buffering char-draw
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)

ASM = """
    push {r4, lr}
    mov r4, r0
    ldr r1, [r4]
    ldr r1, [r1, #0xc]
    ldr r2, [pc, #24]
    cmp r1, r2
    movne r0, r4
    bne %(cont)#x
    mov r1, #0
    bl %(flush)#x
    mov r0, r4
    b %(cont)#x
    .word %(chardraw)#x
"""

def _asm(src, addr):
    return bytes(_ks.asm(src, addr)[0])

def _b(src, dst, link=False):
    off = ((dst - src - 8) >> 2) & 0xFFFFFF
    return struct.pack('<I', (0xEB000000 if link else 0xEA000000) | off)

def _autoload(a):
    ls, le, ds = struct.unpack_from('<3I', a, MODPARAMS)
    secs = []; p = ds - BASE
    for o in range(ls - BASE, le - BASE, 12):
        ram, size, bss = struct.unpack_from('<3I', a, o)
        secs.append(dict(entry=o, ram=ram, size=size, bss=bss, file=p)); p += size
    return secs

def _itcm(a):
    for s in _autoload(a):
        if 0x01FF8000 <= s['ram'] < 0x02000000: return s
    raise SystemExit('no ITCM autoload section')

def build(addr):
    """blob placed at ITCM address `addr` (MAGIC first, code at addr+4)."""
    code_at = addr + 4
    src = ASM % dict(cont=NEWLINE + 4, flush=FLUSH, chardraw=CHARDRAW)
    code = _asm(src, code_at)
    # sanity: ldr r2,[pc,#24] at +16 reads code_at+16+8+24 = code_at+48 -> the .word
    assert len(code) == 13 * 4 and struct.unpack_from('<I', code, 12 * 4)[0] == CHARDRAW
    blob = bytearray(MAGIC + code)
    while len(blob) % 32: blob.append(0)
    return bytes(blob), code_at

def apply(arm9):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    s = _itcm(a)
    d = bytes(a[s['file']:s['file'] + s['size']])
    i = d.find(MAGIC)
    while i >= 0 and i % 4: i = d.find(MAGIC, i + 1)
    if i >= 0:      # already installed
        blob, code_at = build(s['ram'] + i)
        assert d[i:i + len(blob)] == blob, 'different NLF1 block present'
        assert a[NEWLINE - BASE:NEWLINE - BASE + 4] == _b(NEWLINE, code_at)
        return dict(already=True, itcm=hex(code_at))
    if _sha1(a[NEWLINE - BASE:NEWLINE - BASE + 4]) != ORIG_FIRST:
        raise SystemExit('unexpected bytes at newline 0x020D596C')
    if _sha1(a[CHARDRAW - BASE:CHARDRAW - BASE + 4]) != CHARDRAW_SHA1:
        raise SystemExit('unexpected bytes at char-draw 0x020D4DA8')
    if s['bss']: raise SystemExit('ITCM section has bss')
    old_end = s['ram'] + s['size']
    blob, code_at = build(old_end)
    new_end = old_end + len(blob)
    if new_end > ITCM_LIMIT: raise SystemExit('ITCM gap too small')
    a[NEWLINE - BASE:NEWLINE - BASE + 4] = _b(NEWLINE, code_at)
    ins = s['file'] + s['size']
    a[ins:ins] = blob
    n = len(blob)
    ent = s['entry'] + (n if s['entry'] >= ins else 0)
    struct.pack_into('<I', a, ent + 4, s['size'] + n)
    ls, le = struct.unpack_from('<2I', a, MODPARAMS)
    if ls - BASE >= ins:
        struct.pack_into('<2I', a, MODPARAMS, ls + n, le + n)
    # OS_GetInitArenaLo(ITCM) literal == old end of the ITCM autoload data
    lits = [o for o in range(0, 0x170000, 4) if struct.unpack_from('<I', a, o)[0] == old_end]
    if len(lits) != 1: raise SystemExit('expected exactly one ITCM arena literal, got %r' % lits)
    for o in lits: struct.pack_into('<I', a, o, new_end)
    return dict(already=False, itcm=hex(code_at), bytes=n, arena_literal=hex(BASE + lits[0]),
                new_itcm_end=hex(new_end))

if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read()); print(apply(a))
    open(sys.argv[2], 'wb').write(a)
