"""Parser for Daikoukai Jidai IV Rota Nova (DS) event scripts (data/SC0-3.DK4).

Instruction stream = little-endian u16 words. class = hw>>13, sub = (hw>>8)&0x1f.
Lengths mirror the game's seek routine at 0x0202A510 (arm9).
"""
import struct

def u16(b, p): return b[p] | (b[p+1] << 8)

def _cstr_end(b, p):
    q = b.index(b'\0', p)
    return q  # index of terminator

def _even(n): return (n + 1) & ~1

class Ins:
    __slots__ = ('pos', 'raw', 'kind', 'texts', 'jump', 'meta')
    def __init__(s, pos, raw, kind, texts=None, jump=None, meta=None):
        s.pos, s.raw, s.kind = pos, raw, kind
        s.texts = texts or []      # list of (slot, bytes) inline strings
        s.jump = jump              # absolute target (block-relative) for jumps
        s.meta = meta or {}

def decode_one(b, p):
    hw = u16(b, p); cls = hw >> 13; sub = (hw >> 8) & 0x1f
    if cls == 0:
        if sub == 0:
            return Ins(p, b[p:p+4], 'end' if u16(b, p+2) == 0 else 'op0')
        if 1 <= sub <= 4:
            return Ins(p, b[p:p+4], 'jump', jump=p + 4 + u16(b, p+2))
        return Ins(p, b[p:p+2], 'op')
    if cls == 1 and sub in (1, 2):
        # 2-choice (0x21) / 3-choice (0x22): offsets at hw1..hw(n), strings at p+2+2n... base
        n = 2 if sub == 1 else 3
        base = p + 2 + 2 * n
        mask = hw & 0xff
        offs = [u16(b, p + 2 + 2 * i) for i in range(n)]
        texts = []
        for i, o in enumerate(offs):
            if (mask >> (7 - i)) & 1:  # external message id
                continue
            s = base + o; e = _cstr_end(b, s)
            texts.append((i, b[s:e]))
        last = base + offs[-1]
        end = _even(_cstr_end(b, last) + 1)
        return Ins(p, b[p:end], 'choice1', texts=texts, meta={'n': n, 'offs': offs, 'mask': mask, 'base': 2 + 2 * n})
    if cls == 2:
        if sub == 0:
            h1 = u16(b, p+2)
            if h1 == 0xffff:
                e = _cstr_end(b, p+6)
                return Ins(p, b[p:_even(e+1)], 'text', texts=[(0, b[p+6:e])], meta={'spk': b[p+5], 'b4': b[p+4]})
            return Ins(p, b[p:p+6], 'textref', meta={'id': h1})
        if sub == 1:
            mask = hw & 0xff
            offs = [u16(b, p + 2 + 2 * i) for i in range(8)]
            texts = []; best = None; bestoff = 0
            for i, o in enumerate(offs):
                if (mask >> (7 - i)) & 1:
                    continue
                s = p + 0x14 + o; e = _cstr_end(b, s)
                texts.append((i, b[s:e]))
                if bestoff <= o: bestoff, best = o, i
            if best is None: end = p + 20
            else: end = _even(_cstr_end(b, p + 0x14 + bestoff) + 1)
            return Ins(p, b[p:end], 'choice', texts=texts, meta={'offs': offs, 'mask': mask, 'spk': u16(b, p+18)})
        if sub == 5: return Ins(p, b[p:p+6], 'op')
        if sub == 6: return Ins(p, b[p:p+4], 'op')
        if sub == 8:
            n = 4 if (u16(b, p+2) >> 15) & 1 else 8
            return Ins(p, b[p:p+n], 'op')
        return Ins(p, b[p:p+2], 'op')
    if cls == 4:
        if sub == 0: n = 8 if u16(b, p+2) == 0xffff else 4
        elif sub == 1: n = 4
        else: n = 2
        return Ins(p, b[p:p+n], 'op')
    if cls == 5:
        n = (8 if u16(b, p+2) == 0xffff else 4) if sub == 0 else 2
        return Ins(p, b[p:p+n], 'op')
    if cls == 6 and sub == 3:
        return Ins(p, b[p:p+4], 'op')
    return Ins(p, b[p:p+2], 'op')  # class 3, 6, 7 and unhandled subs: 2 bytes

def parse_block(blk):
    """blk = one ILNK entry. Returns (header dict, [Ins], tail bytes)."""
    assert blk[:2] == b'CS', blk[:4]
    size = struct.unpack_from('<I', blk, 4)[0]
    end = 8 + size; p = 8; out = []
    while p < end:
        ins = decode_one(blk, p); out.append(ins); p += len(ins.raw)
    if p != end:
        raise ValueError(f'overrun {p} != {end}')
    return {'magic': blk[:4], 'size': size}, out, blk[end:]

def encode_text_ins(ins, newtexts):
    """Re-encode a text-bearing instruction with replacement strings {slot: bytes}."""
    raw = ins.raw; hw = u16(raw, 0)
    if ins.kind == 'text':
        s = newtexts.get(0, ins.texts[0][1])
        out = raw[:6] + s + b'\0'
        if len(out) & 1: out += b'\0'
        return out
    if ins.kind in ('choice', 'choice1'):
        if ins.kind == 'choice':
            n, hdr = 8, 20
        else:
            n = ins.meta['n']; hdr = 2 + 2 * n
        offs = ins.meta['offs']; mask = ins.meta['mask']
        orig = dict(ins.texts)
        # Slots that shared an offset keep sharing it only while their new text is
        # identical; layout order = (original offset, slot), which reproduces the
        # original bytes exactly when nothing changes.
        final = {i: newtexts.get(i, orig[i]) for i in orig}
        keys = []; slot_key = {}
        for i in sorted(orig, key=lambda i: (offs[i], i)):
            k = (offs[i], final[i])
            if k not in keys: keys.append(k)
            slot_key[i] = k
        body = b''; newoff = {}
        for k in keys:
            newoff[k] = len(body)
            body += k[1] + b'\0'
            if len(body) & 1: body += b'\0'
        h = bytearray(raw[:hdr])
        for i in orig:
            struct.pack_into('<H', h, 2 + 2 * i, newoff[slot_key[i]])
        return bytes(h) + body
    raise ValueError(ins.kind)

def build_block(blk, replacements):
    """replacements: {(ins_index, slot): bytes}. Returns new block bytes."""
    hdr, ins, tail = parse_block(blk)
    # new encodings
    enc = []
    for k, x in enumerate(ins):
        rep = {slot: v for (ii, slot), v in replacements.items() if ii == k}
        if rep and x.kind in ('text', 'choice', 'choice1'):
            enc.append(encode_text_ins(x, rep))
        else:
            enc.append(x.raw)
    # position map old->new (instruction starts and code end)
    newpos = {}; q = 8
    for x, e in zip(ins, enc):
        newpos[x.pos] = q; q += len(e)
    code_end_old = 8 + hdr['size']; newpos[code_end_old] = q
    # fix jumps
    for k, x in enumerate(ins):
        if x.kind == 'jump':
            if x.jump not in newpos:
                raise ValueError(f'jump into middle of instruction at {x.pos}->{x.jump}')
            rel = newpos[x.jump] - (newpos[x.pos] + 4)
            if not 0 <= rel <= 0xffff: raise ValueError('jump out of range')
            e = bytearray(enc[k]); struct.pack_into('<H', e, 2, rel); enc[k] = bytes(e)
    code = b''.join(enc)
    size = len(code)
    out = bytearray(hdr['magic']) + struct.pack('<I', size) + code
    # tail: original pads with zeros to multiple of 4
    pad = (-len(out)) % 4
    if tail == b'\0' * len(tail) and len(tail) == (-(8 + hdr['size'])) % 4:
        out += b'\0' * pad
    else:
        out += tail  # unusual tail: keep verbatim
    return bytes(out)
