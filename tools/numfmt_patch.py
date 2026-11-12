#!/usr/bin/env python3
"""numfmt_patch.py - numbers inserted into text print as ASCII digits (English build).

Finding: the game has two int->string helpers that return a slot of the same 32x128-byte ring
buffer (0x022A44EC):
  0x020ABEE4  itoa_ascii(n)  -> "1300"             (25 callers)
  0x020ABF50  itoa_sjis(n)   -> full-width "1300" (0x82,0x4F+d)  (77 callers: MESFILE %s arguments,
              "%s gold", "%s days", fleet numbers, ship-info "%6s%%" ...)
Every itoa_sjis caller passes the result to sprintf/message formatters that print through the
normal printer/DrawString (none feeds the SJIS-only overlay-0 tile renderer; checked by xref).
With VWF, full-width digits are 12 px each and look letter-spaced ("1 3 0 0 gold").

Fix: the first instruction of itoa_sjis becomes `b itoa_ascii` (same argument, same ring buffer,
same return convention). ASCII digits keep the fixed 6 px VWF width (digits are tabular in
vwf.py), so columns padded with %Ns stay right-aligned (better than before: a full-width digit
is 12 px but counts as 2 bytes of padding).

apply(arm9: bytearray) -> dict.  Checks the original bytes of both functions; idempotent.
Order: independent of vwf/font_descender/nlflush (touches no ITCM, does not resize arm9).
"""
import struct
import hashlib
def _sha1(b): return hashlib.sha1(bytes(b)).hexdigest()
BASE = 0x02000000
ASCII_FN, SJIS_FN = 0x020ABEE4, 0x020ABF50
SJIS_LEN = 0x020ABFCC - SJIS_FN          # function + literal pool
def _b(src, dst):
    return struct.pack('<I', 0xEA000000 | (((dst - src - 8) >> 2) & 0xFFFFFF))
ORIG_HEAD = '2106b48953221e218fbb34a8cea004d883f43141'        # SHA-1 of the first 4 instructions of itoa_sjis
ORIG_HEAD_TAIL = 'eb8e7d0254e536974280fc93a5ab232cc2e920a4'   # ... of instructions 2-4 (instruction 1 is the one patched)
ORIG_DIGIT = 'ff9ed357b51b03e7db3daf157cb48aeefb56acdb'       # the SJIS digit add (at +0x4C)
ORIG_ASCII = '5dcb55cf0dfc33a65ea9c9d6537ca125b06c0ba0'      # first 3 instructions of itoa_ascii

def apply(arm9):
    a = arm9
    if not isinstance(a, bytearray): raise TypeError('arm9 must be a bytearray')
    s, t = SJIS_FN - BASE, ASCII_FN - BASE
    if _sha1(a[t:t + 12]) != ORIG_ASCII:
        raise SystemExit('numfmt: unexpected bytes at itoa_ascii 0x020ABEE4')
    if bytes(a[s:s + 4]) == _b(SJIS_FN, ASCII_FN) and _sha1(a[s + 4:s + 16]) == ORIG_HEAD_TAIL:
        return dict(already=True)
    if _sha1(a[s:s + 16]) != ORIG_HEAD or _sha1(a[s + 0x4C:s + 0x50]) != ORIG_DIGIT:
        raise SystemExit('numfmt: unexpected bytes at itoa_sjis 0x020ABF50')
    a[s:s + 4] = _b(SJIS_FN, ASCII_FN)
    return dict(already=False, patched=hex(SJIS_FN), branch_to=hex(ASCII_FN))

if __name__ == '__main__':
    import sys
    a = bytearray(open(sys.argv[1], 'rb').read()); print(apply(a)); print(apply(a))
    if len(sys.argv) > 2: open(sys.argv[2], 'wb').write(a)
