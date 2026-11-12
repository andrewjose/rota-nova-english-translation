#!/usr/bin/env python3
"""tilepanel_patch.py - half-width ASCII for the overlay-0 tile renderer (sea Info/Attack/Explore
panels, "No foes in range").  Fixes DR11 (garbled sea-mode panels in v0.2).

How the panels work (found in v0.2, checked against the JP layout):
  * Renderer 0x01FFB4BC (overlay 0, ITCM) reads the string 2 bytes at a time, looks every pair up
    as one SJIS code with 0x020D198C (code -> 22-byte 11x11 glyph, 2 bytes/row, MSB = left pixel)
    and draws it 12 px further right in ONE long 16-px-high strip (no wrapping at all).
  * The strip is cut into 32x16 OBJs (8 tiles = 0x100 bytes each). Where each 32-px block goes on
    the top screen is a fixed OAM cell per panel (sub OAM, dumped from the game):
        Info    (0x147778/0x147828): title blocks 0-4 at x=56, rows at y=32/48/64:
                                     blocks 6-11 | 12-18 | 21-26           (x = 8, 16 px rows)
        Explore (0x147540/0x15f72c): as Info, then 27-33 | 36-42 | 45-51 | 54-55
        Attack  (0x147674/0x15f870): title blocks 0-5 at x=56, then 6-13 | 15-20 | 21-28 | 30-37 | 39-46
    Blocks 5, 19-20, 34-35, ... are never shown. In 12-px glyph slots this is: rows start at slot
    0,16,32,56,72,96,120,144 (Info/Explore) and 0,16,40,56,80,104 (Attack); visible slots per row
    13|16,18,16,18,18,18,5 and 16|21,16,21,21,21. v0.2 wrapped every 16 slots, so text drifted
    into the hidden blocks ("scree" lost, "Explore Mod", "Allie / annot").
Fix: 0x020D198C gets a pre-check (hook in ITCM): a "code" whose high byte is 0x20-0x7F is really
  two ASCII characters c1 c2 (no SJIS lead byte is < 0x81); it returns a 12-px cell with c1 at
  pixels 0-4 and c2 at 6-10, built from the half-width (VWF/descender) ASCII font. So every
  12-px slot holds TWO characters at a fixed 6 px pitch, like plain ASCII text elsewhere, and
  names.csv can hold ASCII for these strings. Strings must have EVEN length (renderer steps 2
  bytes; the builder below pads). Real SJIS codes (>= 0x8140) and every other caller are unchanged.
  The other caller of 0x020D198C (0x01FF83AC) only passes SJIS codes.

apply(arm9: bytearray) -> dict: 1 word at 0x020D198C + a 26-word block (magic TPG1) appended to
  the ITCM autoload block (after VWF/NLF/BTW1; must stay below 0x01FF9F00, the kit's trampoline).
  Checks the original bytes; a second call is a no-op.  Apply LAST (grows the ITCM block).
layout(kind, title, rows) -> str: builds the even-length ASCII string for a panel (see PANELS).
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

BASE = 0x02000000; MODPARAMS = 0xB4C
ITCM_LIMIT = 0x01FF9F00          # 0x01FFA000 is overlay 0; keep the kit trampoline (0x01FF9F00) free
FONT = 0x02125A60                # ASCII font, 11 bytes/glyph, glyphs 0x21-0x7F
MAGIC = b'TPG1'
SITE = 0x020D198C
ORIG = 'c0668d59606d06aa1744e9b9eadbe541cf8e50b1'  # SHA-1 of the original first instruction (stmdb sp!, {lr})
ORIG_NEXT = '4b4fa7116c03c972cd853cccb6ae108a64961e57'  # SHA-1 of the next two instructions (identifies the glyph lookup)
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)

ASM = """
    sub   r1, r0, #0x2000
    cmp   r1, #0x6000
    bhs   orig
    push  {r4, r5, r6, lr}
    ldr   ip, font
    ldr   r3, buf
    mov   r1, r0, lsr #8
    and   r1, r1, #0xff
    and   r2, r0, #0xff
    mov   r4, #0
    sub   r6, r1, #0x21
    cmp   r6, #0x5f
    movlo r4, #11
    mullo r5, r6, r4
    addlo r4, r5, ip
    mov   r5, #0
    sub   r6, r2, #0x21
    cmp   r6, #0x5f
    movlo r5, #11
    mullo r0, r6, r5
    addlo r5, r0, ip
    mov   r6, #0
lp: mov   r0, #0
    cmp   r4, #0
    ldrbne r0, [r4, r6]
    mov   r0, r0, lsl #8
    cmp   r5, #0
    ldrbne r1, [r5, r6]
    orrne r0, r0, r1, lsl #2
    mov   r1, r0, lsr #8
    strb  r1, [r3], #1
    strb  r0, [r3], #1
    add   r6, r6, #1
    cmp   r6, #11
    blt   lp
    ldr   r0, buf
    pop   {r4, r5, r6, pc}
orig:
    push  {lr}
    b     %(back)#x
font: .word %(font)#x
buf:  .word %(buf)#x
"""
N_INS = 41                       # instructions + 2 literal words above
BUF_OFF = 4 + N_INS * 4          # 24-byte glyph buffer right after the code

def _asm(src, addr): return bytes(_ks.asm(src, addr)[0])
def _b(src, dst): return struct.pack('<I', 0xEA000000 | (((dst - src - 8) >> 2) & 0xFFFFFF))

def build(addr):
    """addr = RAM address of the magic. Returns (blob, entry)."""
    buf = addr + BUF_OFF
    code = _asm(ASM % dict(back=SITE + 4, font=FONT, buf=buf), addr + 4)
    assert len(code) == N_INS * 4, len(code)
    blob = bytearray(MAGIC + code + b'\0' * 24)
    while len(blob) % 32: blob.append(0)
    return bytes(blob), addr + 4

def _autoload(a):
    ls, le, ds = struct.unpack_from('<3I', a, MODPARAMS)
    secs = []; p = ds - BASE
    for o in range(ls - BASE, le - BASE, 12):
        ram, size, bss = struct.unpack_from('<3I', a, o)
        secs.append(dict(entry=o, ram=ram, size=size, bss=bss, file=p)); p += size
    return secs
def _itcm(a):
    for s in _autoload(a):
        if 0x01FF8000 <= s['ram'] < 0x01FFA000: return s
    raise SystemExit('tilepanel: no ITCM autoload section')
def _find(d, magic):
    i = d.find(magic)
    while i >= 0 and i % 4: i = d.find(magic, i + 1)
    return i

def apply(arm9):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    s = _itcm(a); d = bytes(a[s['file']:s['file'] + s['size']])
    so = SITE - BASE
    i = _find(d, MAGIC)
    if i >= 0:
        blob, fn = build(s['ram'] + i)
        if d[i:i + 4 + N_INS * 4] != blob[:4 + N_INS * 4] or bytes(a[so:so + 4]) != _b(SITE, fn):
            raise SystemExit('tilepanel: a different TPG1 patch is present')
        return dict(already=True, fn=hex(fn))
    if _sha1(a[so:so + 4]) != ORIG: raise SystemExit('tilepanel: unexpected bytes at 0x020D198C')
    if _sha1(a[so + 4:so + 12]) != ORIG_NEXT:
        raise SystemExit('tilepanel: 0x020D198C is not the glyph lookup')
    if s['bss']: raise SystemExit('tilepanel: ITCM section has bss')
    old_end = s['ram'] + s['size']
    blob, fn = build(old_end)
    new_end = old_end + len(blob)
    if new_end > ITCM_LIMIT: raise SystemExit('tilepanel: ITCM gap too small (%#x)' % new_end)
    a[so:so + 4] = _b(SITE, fn)
    ins = s['file'] + s['size']
    a[ins:ins] = blob
    n = len(blob)
    ent = s['entry'] + (n if s['entry'] >= ins else 0)
    struct.pack_into('<I', a, ent + 4, s['size'] + n)
    ls, le = struct.unpack_from('<2I', a, MODPARAMS)
    if ls - BASE >= ins: struct.pack_into('<2I', a, MODPARAMS, ls + n, le + n)
    lits = [o for o in range(0, 0x170000, 4) if struct.unpack_from('<I', a, o)[0] == old_end]
    if len(lits) != 1: raise SystemExit('tilepanel: expected one ITCM arena literal, got %r' % lits)
    struct.pack_into('<I', a, lits[0], new_end)
    return dict(already=False, fn=hex(fn), bytes=n, new_itcm_end=hex(new_end))

# ------------------------------------------------------------------ text layout helper
# (first slot, visible slots) per row; 1 slot = 12 px = 2 ASCII chars. Title rows start at x=56.
PANELS = {
    'info':    dict(title=(0, 13), rows=[(16, 16), (32, 18), (56, 16)], max=143),
    'explore': dict(title=(0, 13), rows=[(16, 16), (32, 18), (56, 16), (72, 18), (96, 18), (120, 18), (144, 5)], max=307),
    'attack':  dict(title=(0, 16), rows=[(16, 21), (40, 16), (56, 21), (80, 21), (104, 21)], max=259),
    'nofoes':  dict(title=None, rows=[(0, 8), (8, 8)], max=35, full=True),   # bottom screen label
}
def layout(kind, title, rows, center_rows=False):
    P = PANELS[kind]; s = []
    def put(slot, txt, cap):
        if len(txt) > cap * 2: raise ValueError('%s: %r is %d chars > %d' % (kind, txt, len(txt), cap * 2))
        p = slot * 2
        if len(s) > p: raise ValueError('%s: overlap at %r' % (kind, txt))
        s.extend(' ' * (p - len(s))); s.extend(txt)
    if P['title']:
        cap = P['title'][1] * 2
        st = max(0, round((128 - 56 + 0.5) / 6 - len(title) / 2))   # centre on screen x=128
        put(0, ' ' * st + title, P['title'][1])
    if len(rows) > len(P['rows']): raise ValueError('%s: too many rows' % kind)
    for (slot, cap), txt in zip(P['rows'], rows):
        if center_rows: txt = ' ' * ((cap * 2 - len(txt)) // 2) + txt
        put(slot, txt, cap)
    out = ''.join(s).rstrip(' ')
    if P.get('full'): out = out.ljust((P['rows'][-1][0] + P['rows'][-1][1]) * 2)   # sprite not cleared
    if len(out) % 2: out += ' '
    if len(out) > P['max']: raise ValueError('%s: %d bytes > %d' % (kind, len(out), P['max']))
    assert all(0x20 <= ord(c) < 0x7F for c in out)
    return out

TEXT = {   # names.csv rows (english) for the 7 tile-renderer strings
    'info': ('Info Mode', ['View info on towns and ships', 'on screen. Choose a target.']),
    'attack': ('Attack Mode', ['Attack a fleet or town on screen.', 'Pick a target to start a battle.',
                               'Attacking puts you at war with that', 'faction, and your Amity drops sharply.',
                               'You cannot attack allied factions.']),
    'explore': ('Explore Mode', ['Press A to explore the area.', 'You may find water, food, items',
                                 'and more. If nothing is found,', 'crew fatigue rises by 3.',
                                 'While exploring, sailors may', 'desert or wild beasts attack.']),
    'nofoes': (None, ['No foes', 'in range']),
}
ROWS = {0x147778: 'info', 0x147828: 'info', 0x147540: 'explore', 0x15f72c: 'explore',
        0x147674: 'attack', 0x15f870: 'attack', 0x147f34: 'nofoes'}
def names_rows():
    out = []
    for off, k in sorted(ROWS.items()):
        t, r = TEXT[k]
        out.append(('%#x' % off, layout(k, t, r, center_rows=(k == 'nofoes'))))
    return out

if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == 'text':
        for off, s in names_rows(): print(off, len(s), repr(s))
    else:
        a = bytearray(open(sys.argv[1], 'rb').read()); print(apply(a)); print(apply(a))
        if len(sys.argv) > 2: open(sys.argv[2], 'wb').write(a)
