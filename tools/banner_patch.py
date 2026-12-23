#!/usr/bin/env python3
"""banner_patch.py - English title in the DS banner (the name the DS menu and flashcart menus show).

Banner layout: +0x00 version, +0x02 CRC16 (init 0xFFFF, poly 0xA001) of +0x20..+0x83F, +0x20 icon, +0x220 palette,
+0x240 six titles (JP EN FR DE IT ES), 0x100 bytes each, UTF-16LE, up to 3 lines. All six hold the same Japanese
text in the original, so all six get the English one. The icon is not touched.
"""
import hashlib, struct

TITLE = 'Uncharted Waters IV\nROTA NOVA\nKOEI'
SLOTS, SLOT0, SLOT = 6, 0x240, 0x100
ORIG_SHA1 = '170b7fa8453143b6ebb70fe39c0e831952c7dae4'          # SHA-1 of the original title area (+0x240..+0x83F)


def crc16(data):
    c = 0xFFFF
    for x in data:
        c ^= x
        for _ in range(8): c = (c >> 1) ^ 0xA001 if c & 1 else c >> 1
    return c


def titles(banner):
    return [bytes(banner[SLOT0 + i * SLOT:SLOT0 + (i + 1) * SLOT]).decode('utf-16le').split('\0')[0] for i in range(SLOTS)]


def apply(banner, title=TITLE):
    b = bytearray(banner); end = SLOT0 + SLOTS * SLOT
    if struct.unpack_from('<H', b, 0)[0] != 1 or struct.unpack_from('<H', b, 2)[0] != crc16(b[0x20:end]):
        raise SystemExit('banner: unexpected version or CRC')
    if hashlib.sha1(bytes(b[SLOT0:end])).hexdigest() != ORIG_SHA1: raise SystemExit('banner: not the original title text')
    t = title.encode('utf-16le')
    if len(t) > SLOT - 2 or title.count('\n') > 2: raise SystemExit('banner: title too long')
    for i in range(SLOTS): b[SLOT0 + i * SLOT:SLOT0 + (i + 1) * SLOT] = t.ljust(SLOT, b'\0')
    struct.pack_into('<H', b, 2, crc16(b[0x20:end]))
    assert titles(b) == [title] * SLOTS
    return bytes(b)
