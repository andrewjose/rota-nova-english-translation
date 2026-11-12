#!/usr/bin/env python3
"""itempanel_patch.py - item info panel column positions (DH09 "Proof of Glo-", D10/DRIL-014 "Effect34").

The item panel (item-get popup 0x0204E3F0, item list panel 0x0204D594) prints line 2 with the
text printer at fixed x positions on a 144-px surface:
    category x=0 | room/user ("-" if none) x=0x34 | "Effect" x=0x68 | "%2d " value x=0x84 (0x86)
Printing at x clears the rest of the line, so the category is cut where the room column starts,
and "Effect" (27 px VWF, JP "kouka" was 24) ends at 131 = 1 px before the value -> "Effect34".
The value cannot move right: the surface ends at 144 (checked on screen, x=0x88 clips the 2nd digit).

v0.3 fix (immediates): room column 0x34 -> 0x3B (category <= 56 px), "Effect" 0x68 -> 0x65 (ends at
128, value stays at 132/134 -> 4-6 px gap). That still cut "Proof of Glory" (61 px VWF).

v0.3.1 fix: the room column x is no longer a constant. Each `mov r2,#0x34` that sets the room x
becomes `bl ipw_*`, a 5-word helper (block IPW1 appended to the ITCM autoload, same plumbing as
vwf.py) that reads the printer's pen x after the category was printed and returns
        room_x = max(0x3B, pen_x + 3)
(the printer object is on the caller's stack: popup sp+0x00 -> pen x at sp+0x24; list sp+0x0C -> sp+0x30;
`bl` does not move sp). Every category <= 56 px gets exactly the v0.3 position (0x3B); a longer one
pushes only its own row's room column right ("Proof of Glory" 61 px -> room at 64; its items have no
room, "-"). Worst case still clear of "Effect" (x=101): 98 - 39 ("Gun Deck") = categories <= 56 px keep
room at 59 (59 + 39 = 98); a category of N > 56 px leaves 101 - (N + 3) px for the room text.
Works for fixed-width builds too (pen x is whatever the font advanced).

apply(arm9: bytearray) -> dict. Checks original (or v0.3) bytes; second call is a no-op.
Apply after vwf/font_descender/nlflush (it grows ITCM) and before tilepanel_patch (ITCM limit).
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

BASE = 0x02000000; MODPARAMS = 0xB4C
ITCM_LIMIT = 0x01FF9F00          # keep the kit trampoline (0x01FF9F00) free, as tilepanel_patch does
MAGIC = b'IPW1'
ROOM_MIN, GAP = 0x3B, 3
EFFECT_SITES = [  # (address, register, SHA-1 of the original instruction, new imm)
    (0x0204D6C4, 2, 'e8407a8334bfc66548d86043222f940c856a13e3', 0x65),   # item list panel: "Effect"
    (0x0204E4C0, 2, 'e8407a8334bfc66548d86043222f940c856a13e3', 0x65),   # item-get popup: "Effect"
]
ROOM_SITES = [  # (address, SHA-1 of the original instruction, v0.3 imm, stack offset of the printer pen x, helper label)
    (0x0204D698, '18215f82913882079239327cab81334b20227889', 0x3B, 0x30, 'ipw_list'),
    (0x0204E494, '18215f82913882079239327cab81334b20227889', 0x3B, 0x24, 'ipw_popup'),
]
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
def _asm(s, addr): return bytes(_ks.asm(s, addr)[0])
def _mov(reg, imm): return (0xE3A00000 | (reg << 12) | imm).to_bytes(4, 'little')
def _bl(src, dst): return struct.pack('<I', 0xEB000000 | (((dst - src - 8) >> 2) & 0xFFFFFF))

def _helper(off):
    return ('ldr r2, [sp, #%#x]\n add r2, r2, #%d\n cmp r2, #%#x\n movlt r2, #%#x\n bx lr\n'
            % (off, GAP, ROOM_MIN, ROOM_MIN))

def build(addr):
    """blob at ITCM address addr: MAGIC, then one 5-word helper per ROOM_SITES entry"""
    blob = bytearray(MAGIC); labels = {}
    for site, o, v3, off, name in ROOM_SITES:
        at = addr + len(blob); labels[name] = at
        blob += _asm(_helper(off), at)
    while len(blob) % 32: blob.append(0)
    return bytes(blob), labels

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
    raise SystemExit('itempanel: no ITCM autoload section')
def _find(d, magic):
    i = d.find(magic)
    while i >= 0 and i % 4: i = d.find(magic, i + 1)
    return i

def _get(a, s): return bytes(a[s - BASE:s - BASE + 4])

def apply(arm9):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    s = _itcm(a); d = bytes(a[s['file']:s['file'] + s['size']])
    i = _find(d, MAGIC)
    if i >= 0:                                   # already installed: verify, no-op
        blob, L = build(s['ram'] + i)
        ok = d[i:i + len(blob)] == blob and all(_get(a, st) == _bl(st, L[nm]) for st, o, v, off, nm in ROOM_SITES) \
            and all(_get(a, st) == _mov(r, n) for st, r, o, n in EFFECT_SITES)
        if not ok: raise SystemExit('itempanel: a different IPW1 patch is present')
        return dict(already=True, helpers={k: hex(v) for k, v in L.items()})
    for st, r, o, n in EFFECT_SITES:
        if _sha1(_get(a, st)) != o and _get(a, st) != _mov(r, n):
            raise SystemExit('itempanel: unexpected bytes at %#x: %s' % (st, _get(a, st).hex()))
    for st, o, v3, off, nm in ROOM_SITES:
        if _sha1(_get(a, st)) != o and _get(a, st) != _mov(2, v3):
            raise SystemExit('itempanel: unexpected bytes at %#x: %s' % (st, _get(a, st).hex()))
    if s['bss']: raise SystemExit('itempanel: ITCM section has bss')
    old_end = s['ram'] + s['size']
    blob, L = build(old_end)
    new_end = old_end + len(blob)
    if new_end > ITCM_LIMIT: raise SystemExit('itempanel: ITCM gap too small')
    for st, r, o, n in EFFECT_SITES: a[st - BASE:st - BASE + 4] = _mov(r, n)
    for st, o, v3, off, nm in ROOM_SITES: a[st - BASE:st - BASE + 4] = _bl(st, L[nm])
    ins = s['file'] + s['size']
    a[ins:ins] = blob
    n = len(blob)
    ent = s['entry'] + (n if s['entry'] >= ins else 0)
    struct.pack_into('<I', a, ent + 4, s['size'] + n)
    ls, le = struct.unpack_from('<2I', a, MODPARAMS)
    if ls - BASE >= ins: struct.pack_into('<2I', a, MODPARAMS, ls + n, le + n)
    lits = [o for o in range(0, 0x170000, 4) if struct.unpack_from('<I', a, o)[0] == old_end]
    if len(lits) != 1: raise SystemExit('itempanel: expected exactly one ITCM arena literal, got %r' % lits)
    struct.pack_into('<I', a, lits[0], new_end)
    return dict(already=False, helpers={k: hex(v) for k, v in L.items()}, bytes=n, new_itcm_end=hex(new_end))

if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read()); print(apply(a)); print(apply(a))
    if len(sys.argv) > 2: open(sys.argv[2], 'wb').write(a)
