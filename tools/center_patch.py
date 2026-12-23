#!/usr/bin/env python3
"""center_patch.py - labels centred in narrow slots, and the Goods Info panel of the trade screen (v0.3.3).

Bug: the game centres a label with  x = slot/2 - strlen * 3  (6 px per byte, right for Japanese: 12 px per 2 bytes).
English letters are narrower than 6 px, so x is too small; once it is negative the printer draws NOTHING. On
Market > Prices every category name of 7+ letters was therefore a blank button (8 of 18), and Sound-test names over
21 bytes disappeared.
Fix: in the seven narrow-slot sites the strlen call becomes `bl units0` (VWF1 block: SJIS 2 units, ASCII
ceil(px / 6); never larger than strlen for ASCII, equal for Japanese). Wide titles (centred in 256 px) are left alone.

Prices buttons hold 36 px. Names wider than that get a short label there and only there (table CTL1 in the ITCM pool);
the screen shows the full name in its header when the category is selected.

Trade > Goods Info (72 x 36 px surface) printed "category rate%" on line 2: 81 px for the longest one, the percent sign was cut.
The names rows 0x15A058 / 0x15A074 now put the rate on line 3, where the game also prints "Short" / "In Vogue" at x = 0; those
four pen positions move to x = 33, right after "100%".

apply_pool(arm9, table): before VWF (needs the ne_patches pool; table = the build's 96-byte width table)
apply_code(arm9): after VWF. Both check the original instructions.
"""
import struct
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
import ne_patches as NE

BASE = 0x02000000
MAGIC = b'CTL1'
STRLEN, CATNAME = 0x020CED28, 0x020C5BA0
CAT_TABLE, NCAT = 0x0211B444, 18
CAT_SITE = 0x020BE800
CAT_PX = 36
SHORT = {'Delicacies': 'Delicac.', 'Stimulants': 'Stimul.', 'Aromatics': 'Aromat.', 'Ornaments': 'Ornam.', 'Seasonings': 'Season.'}
# strlen calls: ship name on the refit screen, item panel, Prices category, Prices region, save/load list, Sound test SFX, BGM
UNITS_SITES = [0x0201A2E8, 0x0204D5EC, 0x020BE808, 0x020BE9D0, 0x020EF4B8, 0x02108ED0, 0x0210927C]
NOTE_SITES = [0x020C3E38, 0x020C3E68, 0x020C3FB4, 0x020C3FE4]      # mov r3, #0 = pen x of "Short" / "In Vogue"
NOTE_X = 33
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)
def _asm(s, addr=0): return bytes(_ks.asm(s, addr)[0])
def _rd(a, addr, n=4): return bytes(a[addr - BASE:addr - BASE + n])
def _wr(a, addr, b): a[addr - BASE:addr - BASE + len(b)] = b
def _expect(a, addr, src):
    if _rd(a, addr) != _asm(src, addr): raise SystemExit('center_patch: unexpected code at %#x' % addr)

def _names(a, pool):
    return [NE.read_cstr(a, pool, struct.unpack_from('<I', a, CAT_TABLE - BASE + 4 * i)[0]).decode('cp932') for i in range(NCAT)]

def apply_pool(arm9, table):
    """table = the build's width table (typeset_check). -> {full name: label used on the Prices buttons}"""
    a = arm9; raw = NE.read_pool(a)
    if raw is None or MAGIC in raw: raise SystemExit('center_patch: needs the ne_patches pool, once')
    _expect(a, CAT_SITE, 'bl %#x' % CATNAME)
    pool = NE.Pool(raw); px = lambda s: sum(table[ord(c) - 0x20] if ' ' <= c < '\x7f' else 12 for c in s)
    used = {}; ptrs = []
    for n in _names(a, pool):
        lab = n if px(n) <= CAT_PX else SHORT.get(n)
        if lab is None or px(lab) > CAT_PX: raise SystemExit('center_patch: category %r (%d px) needs a label <= %d px in SHORT' % (n, px(n), CAT_PX))
        used[n] = lab; ptrs.append(0 if lab == n else pool.alloc(lab.encode('ascii') + b'\0', 4))
    tbl = pool.alloc(MAGIC + struct.pack('<%dI' % NCAT, *ptrs), 4) + 4
    at = pool.alloc(b'', 4)
    pool.b += _asm('''push {r4, lr}; mov r4, r0; bl %#x; cmp r4, #%d; ldrlo r1, =%#x; ldrlo r1, [r1, r4, lsl #2]
                      movhs r1, #0; cmp r1, #0; movne r0, r1; pop {r4, pc}''' % (CATNAME, NCAT, tbl), at)
    NE.write_pool(a, pool.b)
    _wr(a, CAT_SITE, _asm('bl %#x' % at, CAT_SITE))
    return used

def apply_code(arm9):
    import vwf
    a = arm9; ram, _ = vwf.find_block(a)
    if ram is None: raise SystemExit('center_patch: apply after vwf.apply_vwf')
    units0 = vwf.build_itcm(ram, bytes(96))[1]['units0']
    for s in UNITS_SITES:
        _expect(a, s, 'bl %#x' % STRLEN); _wr(a, s, _asm('bl %#x' % units0, s))
    for s in NOTE_SITES:
        _expect(a, s, 'mov r3, #0'); _wr(a, s, _asm('mov r3, #%d' % NOTE_X, s))
    return dict(units0=hex(units0), sites=len(UNITS_SITES))
