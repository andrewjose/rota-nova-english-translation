#!/usr/bin/env python3
"""bootfix_patch.py - make the ARM9 wait for the ARM7 boot copy before it clears its bss
(white screens on both displays in melonDS; DeSmuME and hardware are unaffected).

The race (checked against the original arm9/arm7):
  * ARM9 module params (arm9 +0xB4C): bss 0x02170340-0x02387A20. The ARM7 binary is loaded at
    0x02380000 (0x271E8 bytes): its crt0 (0x02380000-0x02380198) and the source of its first
    autoload chunk (0x023801B0-0x0238FD1C) lie inside the ARM9 bss.
  * ARM9 crt0: 0x02000884 bl 0x02000934 (MIi_UncompressBackward, no-op: arm9 is not compressed),
    0x02000888 bl 0x020009E0 (do_autoload), 0x0200088C.. clears bss with zero words.
  * ARM7 crt0 runs its autoload loop from 0x02380118: chunk 1 -> 0x037F8000 (0xFB6C bytes),
    chunk 2 from 0x0238FD1C -> 0x027E0000 (0x174B4 bytes, then 0x18B8 bss), then jumps to WRAM.
    If ARM9 zeroes 0x02380000.. while ARM7 still executes there, ARM7 dies.
Fix: the bl at 0x02000888 goes to a stub that polls 0x023F6DD8 (the 4 MB mirror of 0x027F6DD8;
  ARM9 region 2 at 0x027E0000 is no-access, region 1 is cached, so each poll invalidates the
  dcache line first) until it reads 0x1AFFFFD4 (`bne 0x027F6D30`, the word ARM7 chunk 2 puts
  there, 0x6DC bytes before the end of the chunk), then tail-calls do_autoload (lr still points
  at 0x0200088C). It gives up after 0x100000 polls (DSi-mode 16 MB RAM has no mirror there).
  After the marker ARM7 needs ~0x800 more stores; ARM9 must zero 0x20FCC0 bytes before it
  reaches 0x02380000, so the margin is large.

Where the stub lives: appended after the end of the arm9 binary (after the autoload table).
  The loader puts the whole arm9 file in RAM at 0x02000000, so the stub is in RAM when crt0 runs;
  it is inside the ARM9 bss and gets zeroed, but only after it has returned (the bss clear
  starts at 0x0200088C). ITCM is not an option: ITCM is filled by do_autoload, i.e. after the
  hook point. Apply LAST: a later patch that grows an autoload block (ITCM: vwf, btnlabel,
  tilepanel...) would shift the stub; apply() detects that on the next call.

apply(arm9: bytearray, arm7: bytes|None = None) -> dict. Checks the original bytes (SHA-1);
  pass arm7 to also check the ARM7 marker word and autoload table. A second call is a no-op.
"""
import struct
import hashlib
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()

BASE = 0x02000000; MODPARAMS = 0xB4C
MAGIC = b'BFX1'
SITE = 0x02000888                # bl 0x020009E0 (do_autoload)
TARGET = 0x020009E0
ARM7_BASE = 0x02380000
POLL = 0x023F6DD8                # 4 MB mirror of 0x027F6DD8
MARK = 0x1AFFFFD4                # bne 0x027F6D30 (ARM7 chunk 2)
TRIES = 0x100000

ORIG_SITE = '37f52a7b9feb14eee506716d17242b992e8fa8c8'   # SHA-1 of the bl at 0x02000888
ORIG_CLEAR = '29f209281b63613681eea1847ee6a214afca0bb1'  # SHA-1 of 0x0200088C-0x020008AB (bss clear loop)
ORIG_AUTOLOAD = '8bce8571128b5a70bf6e73e69d80b4b3a23ade96'  # SHA-1 of 0x020009E0-0x02000A5B (do_autoload)
ARM7_MP = 0x198                  # ARM7 module params offset
ARM7_TABLE = '0075ea5ffb215ce32ae37aa98889b5d6363f6802'  # SHA-1 of the 24-byte ARM7 autoload table
ARM7_WORD = 'f096b4c6c3600f7f19f08b44a28889670c671e65'   # SHA-1 of the marker word in the ARM7 image
_ks = Ks(KS_ARCH_ARM, KS_MODE_ARM)

ASM = """
    ldr   r1, poll
    ldr   r2, mark
    mov   r3, #%(tries)#x
lp: mcr   p15, 0, r1, c7, c6, 1
    ldr   r0, [r1]
    cmp   r0, r2
    beq   go
    subs  r3, r3, #1
    bne   lp
go: b     %(target)#x
poll: .word %(poll)#x
mark: .word %(mark)#x
"""
N_WORDS = 12

def _asm(src, addr): return bytes(_ks.asm(src, addr)[0])
def _bl(src, dst): return struct.pack('<I', 0xEB000000 | (((dst - src - 8) >> 2) & 0xFFFFFF))

def build(addr):
    """addr = RAM address of the magic. Returns (blob, entry)."""
    code = _asm(ASM % dict(tries=TRIES, target=TARGET, poll=POLL, mark=MARK), addr + 4)
    assert len(code) == N_WORDS * 4, len(code)
    return MAGIC + code, addr + 4

def _arm7_word_off(arm7):
    """file offset in arm7 of the word that ARM7 autoload copies to 0x027F6DD8."""
    ls, le, ds = struct.unpack_from('<3I', arm7, ARM7_MP)
    p = ds - ARM7_BASE
    for o in range(ls - ARM7_BASE, le - ARM7_BASE, 12):
        ram, size, bss = struct.unpack_from('<3I', arm7, o)
        if ram <= (POLL | 0x400000) < ram + size: return p + (POLL | 0x400000) - ram
        p += size
    raise SystemExit('bootfix: no ARM7 autoload chunk covers 0x027F6DD8')

def check_arm7(arm7):
    ls, le = struct.unpack_from('<2I', arm7, ARM7_MP)
    if _sha1(arm7[ls - ARM7_BASE:le - ARM7_BASE]) != ARM7_TABLE:
        raise SystemExit('bootfix: unexpected ARM7 autoload table')
    o = _arm7_word_off(arm7)
    if _sha1(arm7[o:o + 4]) != ARM7_WORD or struct.unpack_from('<I', arm7, o)[0] != MARK:
        raise SystemExit('bootfix: unexpected ARM7 word for 0x027F6DD8')
    return o

def _find(a, magic):
    i = a.rfind(magic)
    while i >= 0 and i % 4: i = a.rfind(magic, 0, i)
    return i

def apply(arm9, arm7=None):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    if arm7 is not None: check_arm7(arm7)
    so = SITE - BASE
    if _sha1(a[so + 4:so + 0x24]) != ORIG_CLEAR: raise SystemExit('bootfix: 0x0200088C is not the bss clear')
    if _sha1(a[TARGET - BASE:TARGET - BASE + 0x7C]) != ORIG_AUTOLOAD:
        raise SystemExit('bootfix: 0x020009E0 is not do_autoload')
    i = _find(a, MAGIC)
    if i >= 0:
        blob, fn = build(BASE + i)
        if bytes(a[i:i + len(blob)]) != blob or bytes(a[so:so + 4]) != _bl(SITE, fn):
            raise SystemExit('bootfix: a different/shifted BFX1 patch is present (bootfix must be applied last)')
        return dict(already=True, fn=hex(fn))
    if _sha1(a[so:so + 4]) != ORIG_SITE: raise SystemExit('bootfix: unexpected bytes at 0x02000888')
    bss0, bss1 = struct.unpack_from('<2I', a, MODPARAMS + 12)
    while len(a) % 4: a.append(0)
    addr = BASE + len(a)
    blob, fn = build(addr)
    if not (addr >= bss0 and addr + len(blob) <= ARM7_BASE):
        raise SystemExit('bootfix: stub address %#x outside [bss start, ARM7 base)' % addr)
    a += blob
    a[so:so + 4] = _bl(SITE, fn)
    return dict(already=False, fn=hex(fn), bytes=len(blob), bss=(hex(bss0), hex(bss1)),
                overlap=bss1 > ARM7_BASE)

if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read())
    a7 = open(sys.argv[2], 'rb').read() if len(sys.argv) > 2 and sys.argv[2] != '-' else None
    print(apply(a, a7)); print(apply(a, a7))
    if len(sys.argv) > 3: open(sys.argv[3], 'wb').write(a)
