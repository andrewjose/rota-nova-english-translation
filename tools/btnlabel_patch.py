#!/usr/bin/env python3
"""btnlabel_patch.py - bottom-bar button labels sized to their real (VWF) pixel width.

Bug (H27 / S2-18): the button bar (0x020CA890 -> label slot 0x020CA780, 6 slots) draws every label
into one shared strip surface, packed left to right, and gives each slot
        width = (strlen(label) >> 1) * 12          (0x020CA7A4..0x020CA7B0)
i.e. the Japanese 12 px per 2 bytes. The strip is never cleared; a Japanese label overwrote its
whole slot, but English VWF text is narrower than strlen*6, so the end of the slot still shows
pixels of whatever label was drawn there before ("At Seaig", "Back d", "Quit tv"), and odd
lengths are cut short (3-byte "Max" gets a 12 px slot -> "Ma").
The slot width is also what the bar uses to size and place the button frame.

Fix: width = pixel width of the label as drawn (ASCII via the VWF width table, SJIS 12 px),
rounded up to an even number. 4 words at 0x020CA7A4 + a 15-word helper (magic BTW1) appended to
the ITCM autoload block after the VWF/NLF blocks (free up to overlay 0 at 0x01FFA000).
Japanese labels get exactly the old width (12 px per SJIS char).

apply(arm9: bytearray) -> dict.  Requires vwf.apply_vwf (uses its width routine vwf_w at
VWF1 block + 4). Apply AFTER vwf, font_descender and nlflush (it grows the ITCM block too).
Checks original bytes; second call is a no-op.
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
BASE = 0x02000000; MODPARAMS = 0xB4C; ITCM_LIMIT = 0x01FFA000
MAGIC = b'BTW1'
SITE = 0x020CA7A4
ORIG = 'fe42dac48a5d9a6165de100b40c020a8538f3c5f'  # SHA-1 of the 4 original words (bl strlen; lsr r1,r0,#1; mov r0,#0xc; mul r4,r1,r0)
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
def _asm(s, addr): return bytes(_ks.asm(s, addr)[0])
def _bl(src, dst): return struct.pack('<I', 0xEB000000 | (((dst - src - 8) >> 2) & 0xFFFFFF))

ASM = """
    push {r4, r5, lr}
    mov r4, r0
    mov r5, #0
lp: ldrb r0, [r4], #1
    cmp r0, #0
    beq dn
    cmp r0, #0x81
    blo as
    cmp r0, #0xfc
    bhi as
    ldrb r1, [r4]
    cmp r1, #0
    beq dn
    add r4, r4, #1
    add r5, r5, #12
    b lp
as: bl %(vwf_w)#x
    add r5, r5, r0
    b lp
dn: add r0, r5, #1
    bic r0, r0, #1
    pop {r4, r5, pc}
"""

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
def _find(d, magic):
    i = d.find(magic)
    while i >= 0 and i % 4: i = d.find(magic, i + 1)
    return i

def build(addr, vwf_w):
    code = _asm(ASM % dict(vwf_w=vwf_w), addr + 4)
    blob = bytearray(MAGIC + code)
    while len(blob) % 32: blob.append(0)
    return bytes(blob), addr + 4
def new_site(fn):
    return _bl(SITE, fn) + _asm('mov r4, r0', SITE + 4) + _asm('mov r0, #0xc', SITE + 8) + _asm('mov r0, r0', SITE + 12)

def apply(arm9):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    s = _itcm(a); d = bytes(a[s['file']:s['file'] + s['size']])
    v = _find(d, b'VWF1')
    if v < 0: raise SystemExit('btnlabel: VWF block not found (apply vwf.apply_vwf first)')
    vwf_w = s['ram'] + v + 4
    so = SITE - BASE
    i = _find(d, MAGIC)
    if i >= 0:
        blob, fn = build(s['ram'] + i, vwf_w)
        if d[i:i + len(blob)] != blob or bytes(a[so:so + 16]) != new_site(fn):
            raise SystemExit('btnlabel: a different BTW1 patch is present')
        return dict(already=True, fn=hex(fn))
    if _sha1(a[so:so + 16]) != ORIG: raise SystemExit('btnlabel: unexpected bytes at 0x020CA7A4')
    if bytes(a[vwf_w - s['ram'] + s['file']:][:4]) != bytes.fromhex('ff0000e2'):
        raise SystemExit('btnlabel: vwf_w not at VWF1+4')
    if s['bss']: raise SystemExit('ITCM section has bss')
    old_end = s['ram'] + s['size']
    blob, fn = build(old_end, vwf_w)
    new_end = old_end + len(blob)
    if new_end > ITCM_LIMIT: raise SystemExit('ITCM gap too small')
    a[so:so + 16] = new_site(fn)
    ins = s['file'] + s['size']
    a[ins:ins] = blob
    n = len(blob)
    ent = s['entry'] + (n if s['entry'] >= ins else 0)
    struct.pack_into('<I', a, ent + 4, s['size'] + n)
    ls, le = struct.unpack_from('<2I', a, MODPARAMS)
    if ls - BASE >= ins: struct.pack_into('<2I', a, MODPARAMS, ls + n, le + n)
    lits = [o for o in range(0, 0x170000, 4) if struct.unpack_from('<I', a, o)[0] == old_end]
    if len(lits) != 1: raise SystemExit('expected exactly one ITCM arena literal, got %r' % lits)
    struct.pack_into('<I', a, lits[0], new_end)
    return dict(already=False, fn=hex(fn), bytes=n, new_itcm_end=hex(new_end))

if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read()); print(apply(a)); print(apply(a))
    if len(sys.argv) > 2: open(sys.argv[2], 'wb').write(a)
