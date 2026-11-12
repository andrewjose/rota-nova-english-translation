"""PXL image codec (index-space), byte-identical round-trip."""
import struct
class PXL:
    def __init__(self, raw):
        self.raw = bytes(raw)
        self.type, self.half, self.h, self.po, self.do = struct.unpack_from('<IIIII', raw, 0)
        self.bpp = self.type & 0xff
        self.rowb = self.half * 2
        self.pal = list(struct.unpack_from('<%dH' % ((self.do - self.po)//2), raw, self.po)) if self.bpp != 16 else []
        n = self.rowb * self.h
        self.pix = bytearray(raw[self.do:self.do + n])
        self.tail = raw[self.do + n:]
        self.head = raw[:self.po]
        self.mid = b''   # gap between palette and pixels (none if do==po+2*npal)
    @property
    def w(self):
        return {4: self.rowb*2, 8: self.rowb, 16: self.rowb//2}[self.bpp]
    def get(self, x, y):
        if self.bpp == 8: return self.pix[y*self.rowb + x]
        if self.bpp == 4:
            b = self.pix[y*self.rowb + x//2]; return (b >> 4) if x & 1 else (b & 15)
        return struct.unpack_from('<H', self.pix, y*self.rowb + 2*x)[0]
    def set(self, x, y, v):
        if self.bpp == 8: self.pix[y*self.rowb + x] = v
        elif self.bpp == 4:
            i = y*self.rowb + x//2; b = self.pix[i]
            self.pix[i] = (b & 0x0f) | (v << 4) if x & 1 else (b & 0xf0) | v
        else: struct.pack_into('<H', self.pix, y*self.rowb + 2*x, v)
    def encode(self):
        out = bytearray(self.head)
        if self.bpp != 16: out += struct.pack('<%dH' % len(self.pal), *self.pal)
        assert len(out) == self.do
        return bytes(out + self.pix + self.tail)
def c15(v): return ((v&31)*255//31, ((v>>5)&31)*255//31, ((v>>10)&31)*255//31)
def to_image(p, bank=0):
    from PIL import Image
    im = Image.new('RGB', (p.w, p.h)); px = im.load()
    for y in range(p.h):
        for x in range(p.w):
            v = p.get(x, y)
            if p.bpp == 16: px[x, y] = c15(v)
            else:
                i = v + (16*bank if p.bpp == 4 else 0)
                px[x, y] = c15(p.pal[i]) if i < len(p.pal) else (255, 0, 255)
    return im
