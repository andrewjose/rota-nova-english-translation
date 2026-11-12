"""FLS movie container: header u32[4] = (0x180?, tableOff, count, dataStart); table of 24-byte entries:
   u16 type(1=frame,0=subtitle strip), u16 a, u16 b, u16 c, u32 palOff, u32 palSize, u32 imgOff, u32 imgSize
   (offsets relative to dataStart; blobs are LZ10 streams or raw, each placed at 0x80 alignment)."""
import struct
class FLS:
    def __init__(self, raw):
        self.raw=bytes(raw)
        self.h=list(struct.unpack_from('<4I',raw,0))
        _,self.toff,self.n,self.ds=self.h
        self.ents=[list(struct.unpack_from('<4H4I',raw,self.toff+24*i)) for i in range(self.n)]
        self.blobs=[]
        for e in self.ents:
            po,ps,io,is_=e[4:8]
            self.blobs.append([raw[self.ds+po:self.ds+po+ps], raw[self.ds+io:self.ds+io+is_]])
    def layout_matches(self):
        """check original file = sequential 0x80-aligned blobs"""
        p=0
        for e in self.ents:
            for off,sz in ((e[4],e[5]),(e[6],e[7])):
                if off!=p: return False
                p=(off+sz+0x80)&~0x7f
        return self.ds+p>=len(self.raw)-0x80
    @staticmethod
    def _pad(n): return b'\0'*(((n+0x80)&~0x7f)-n)
    def encode(self):
        out=bytearray(self.raw[:self.ds])
        data=bytearray(); ents=[]
        for e,(pal,img) in zip(self.ents,self.blobs):
            e=list(e)
            e[4]=len(data); e[5]=len(pal); data+=pal; data+=self._pad(len(data))
            e[6]=len(data); e[7]=len(img); data+=img; data+=self._pad(len(data))
            ents.append(e)
        for i,e in enumerate(ents): struct.pack_into('<4H4I',out,self.toff+24*i,*e)
        # trailing: keep original file tail convention (file ends at last blob end rounded to 0x80)
        return bytes(out+data)

def lz10_dec(b):
    assert b[0]==0x10
    size=b[1]|b[2]<<8|b[3]<<16; o=4; out=bytearray()
    while len(out)<size:
        flags=b[o]; o+=1
        for i in range(8):
            if len(out)>=size: break
            if flags&(0x80>>i):
                x=b[o]<<8|b[o+1]; o+=2
                n=(x>>12)+3; d=(x&0xfff)+1
                for _ in range(n): out.append(out[-d])
            else: out.append(b[o]); o+=1
    return bytes(out)

def lz10_enc(data):
    """greedy LZ10 (GBA/DS BIOS LZ77, type 0x10), window 4096, match 3..18; VRAM-safe (disp>=2)."""
    n=len(data); out=bytearray([0x10, n&255, (n>>8)&255, (n>>16)&255]); i=0
    from collections import defaultdict
    heads=defaultdict(list)
    while i<n:
        flagpos=len(out); out.append(0); flags=0
        for bit in range(8):
            if i>=n: break
            best=0; bd=0
            if i+2<n:
                key=data[i:i+3]
                for j in reversed(heads.get(key,[])):
                    d=i-j
                    if d>4096: break
                    if d<2: continue
                    l=3
                    while l<18 and i+l<n and data[j+l]==data[i+l]: l+=1
                    if l>best: best=l; bd=d
                    if l==18: break
            if best>=3:
                flags|=0x80>>bit; v=((best-3)<<12)|(bd-1); out+=bytes([v>>8, v&255])
                for k in range(best):
                    if i+k+2<n: heads[data[i+k:i+k+3]].append(i+k)
                i+=best
            else:
                out.append(data[i])
                if i+2<n: heads[data[i:i+3]].append(i)
                i+=1
        out[flagpos]=flags
    while len(out)%4: out.append(0)
    return bytes(out)

def replace_blob(raw, ent_index, which, blob):
    """which: 'pal' or 'img'. writes in place if it fits the original slot, else appends at EOF (0x80 aligned)."""
    F=FLS(raw); out=bytearray(raw)
    e=F.ents[ent_index]; oi,si=(4,5) if which=='pal' else (6,7)
    off=e[oi]
    allo=sorted({x[4] for x in F.ents}|{x[6] for x in F.ents})
    nxt=[a for a in allo if a>off]
    limit=(nxt[0] if nxt else len(raw)-F.ds)
    if not nxt:   # last blob in the file: rewrite in place and let the file grow (0x80 aligned)
        n0=len(out); out=out[:F.ds+off]+bytearray(blob); out+=b'\0'*((-len(out))%0x80)
        if len(out)<n0: out+=b'\0'*(n0-len(out))   # never shrink the file
    elif len(blob)<=limit-off:
        out[F.ds+off:F.ds+off+len(blob)]=blob
        for k in range(F.ds+off+len(blob), F.ds+off+e[si]): out[k]=0
    else:
        out+=b'\0'*((-len(out))%0x80); off=len(out)-F.ds; out+=blob; out+=b'\0'*((-len(out))%0x80)
    e=list(e); e[oi]=off; e[si]=len(blob)
    struct.pack_into('<4H4I',out,F.toff+24*ent_index,*e)
    return bytes(out)
