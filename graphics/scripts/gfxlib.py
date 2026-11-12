import sys, random; import os as _o; sys.path.insert(0,_o.path.dirname(_o.path.abspath(__file__)))
from pxl import PXL, c15, to_image
from PIL import Image, ImageFont, ImageDraw
FONTS = {
 'dvb':  '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
 'dvcb': '/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf',
 'dvc':  '/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf',
 'inb':  '/usr/share/fonts/opentype/inter/Inter-Bold.otf',
 'ins':  '/usr/share/fonts/opentype/inter/Inter-SemiBold.otf',
 'libb': '/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf',
 'serb': '/usr/share/fonts/truetype/dejavu/DejaVuSerifCondensed-Bold.ttf',
}
FONTS['dv'] = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
if _o.environ.get('DK4_FONT_DIR'):    # fonts installed somewhere else: same file names in one folder
    FONTS = {k: _o.path.join(_o.environ['DK4_FONT_DIR'], _o.path.basename(v)) for k, v in FONTS.items()}
def lum(c): r,g,b=c; return (r*3+g*6+b)/10
class Img:
    def __init__(self, path, bank=0):
        self.path=path; self.p=PXL(open(path,'rb').read()); self.bank=bank
        p=self.p
        self.rgb=[c15(v) for v in p.pal] if p.bpp!=16 else None
        self._near={}
    def idx_rgb(self,i): return self.rgb[i + (16*self.bank if self.p.bpp==4 else 0)]
    def px(self,x,y): return self.idx_rgb(self.p.get(x,y))
    def nearest(self, rgb, allowed=None):
        key=(rgb,allowed)
        if key in self._near: return self._near[key]
        if self.p.bpp==4: cand=range(16)
        else: cand=allowed if allowed is not None else range(len(self.rgb))
        best=min(cand,key=lambda i: sum((a-b)**2 for a,b in zip(self.idx_rgb(i),rgb)))
        self._near[key]=best; return best
    def save(self, out): open(out,'wb').write(self.p.encode())
    def image(self): return to_image(self.p, self.bank)
    # ---- plate cleaning: fill [xa..xb] columns with random clean columns in rows y0..y1
    def fill_columns(self, xa, xb, y0, y1, src_cols, seed=1):
        rnd=random.Random(seed)
        cols={c:[self.p.get(c,y) for y in range(y0,y1+1)] for c in src_cols}
        for x in range(xa, xb+1):
            c=cols[rnd.choice(src_cols)]
            for i,y in enumerate(range(y0,y1+1)): self.p.set(x,y,c[i])
    def copy_rect(self, sx, sy, w, h, dx, dy):
        buf=[[self.p.get(sx+i,sy+j) for i in range(w)] for j in range(h)]
        for j in range(h):
            for i in range(w): self.p.set(dx+i,dy+j,buf[j][i])
    def text(self, x, y, w, h, s, font='dvcb', size=10, color=(16,16,16), align='c', crisp=False,
             shadow=None, allowed=None, valign='c', maxsize=None, yoff=0, stroke=None, spacing=0):
        f=ImageFont.truetype(FONTS.get(font,font), size)
        # measure
        def width(t):
            if spacing==0: return f.getlength(t)
            return sum(f.getlength(ch) for ch in t)+spacing*(len(t)-1)
        tw=width(s)
        asc,desc=f.getmetrics()
        bb=f.getbbox('HXgy')
        if align=='c': ox=x+(w-tw)/2
        elif align=='l': ox=x
        else: ox=x+w-tw
        capt=f.getbbox('H'); caph=capt[3]-capt[1]
        oy=y+(h-caph)/2-capt[1]+yoff
        W,H=self.p.w,self.p.h
        L=Image.new('L',(W,H),0); d=ImageDraw.Draw(L)
        if spacing==0: d.text((ox,oy),s,font=f,fill=255)
        else:
            cx=ox
            for ch in s: d.text((cx,oy),ch,font=f,fill=255); cx+=f.getlength(ch)+spacing
        La=L.load()
        layers=[]
        if shadow:
            sc,(sdx,sdy)=shadow
            layers.append((sc,sdx,sdy))
        layers.append((color,0,0))
        for col,dx,dy in layers:
            for yy in range(max(0,int(y)-2),min(H,int(y+h)+2)):
                for xx in range(max(0,int(x)-2),min(W,int(x+w)+2)):
                    sx,sy=xx-dx,yy-dy
                    if not(0<=sx<W and 0<=sy<H): continue
                    a=La[sx,sy]/255
                    if crisp: a=1.0 if a>=0.5 else 0.0
                    if a<=0.02: continue
                    bg=self.px(xx,yy)
                    rgb=tuple(int(a*c+(1-a)*b) for c,b in zip(col,bg))
                    self.p.set(xx,yy,self.nearest(rgb,allowed))
        return tw
def preview(before, after, out, scale=2):
    W=max(before.width,after.width); H=before.height+after.height+4
    s=Image.new('RGB',(W,H),(255,0,255)); s.paste(before,(0,0)); s.paste(after,(0,before.height+4))
    s.resize((W*scale,H*scale),Image.NEAREST).save(out)

def clean_plate(im, x0, y0, x1, y1, margin=2, frac=0.80, seed=1, pool_from=None):
    """remove text from a textured plate: each row of x0+margin..x1-margin is refilled with
    random picks from that row's 'bright' (non-text) pixels. pool_from: extra (x0,x1) ranges to sample."""
    rnd=random.Random(seed)
    for y in range(y0, y1+1):
        xs=list(range(x0+margin, x1-margin+1)) + [x for a,b in (pool_from or []) for x in range(a,b+1)]
        vals=[(lum(im.px(x,y)), im.p.get(x,y)) for x in xs]
        ls=sorted(v[0] for v in vals); ref=ls[int(len(ls)*0.85)]
        pool=[i for l,i in vals if l>=ref*frac]
        if not pool: pool=[vals[-1][1]]
        for x in range(x0+margin, x1-margin+1): im.p.set(x,y,rnd.choice(pool))

def refine(im, rect, thr=100):
    x0,y0,x1,y1=rect; xs=[];ys=[]
    for y in range(y0,y1+1):
        for x in range(x0,x1+1):
            if lum(im.px(x,y))>thr: xs.append(x); ys.append(y)
    return (min(xs),min(ys),max(xs),max(ys))

def extend_plate(im, box, d, top=2, bot=3, right=3):
    """widen plate rightwards by d px (copies right edge, fills middle with a mid column)."""
    x0,y0,x1,y1=box
    Y=range(y0-top, y1+bot+1)
    R=[[im.p.get(x,y) for y in Y] for x in range(x1-1, x1+right+1)]
    xm=(x0+x1)//2
    M=[im.p.get(xm,y) for y in Y]
    for x in range(x1-1, x1-1+d):
        for i,y in enumerate(Y): im.p.set(x,y,M[i])
    for k,col in enumerate(R):
        for i,y in enumerate(Y): im.p.set(x1-1+d+k,y,col[i])
    return (x0,y0,x1+d,y1)

def measure(s, font, size):
    f=ImageFont.truetype(FONTS.get(font,font), size); return f.getlength(s)

def measure_sp(s, font, size, spacing=0):
    """width as Img.text() lays it out (per-glyph advance + spacing when spacing != 0)"""
    if spacing==0: return measure(s, font, size)
    f=ImageFont.truetype(FONTS.get(font,font), size)
    return sum(f.getlength(ch) for ch in s)+spacing*(len(s)-1)

def label_fixed(im, box, s, fits, color=(24,20,16), pad=3, seed=1, margin=1, **kw):
    """clean plate and draw label WITHOUT widening the plate (the game draws a value right after it).
    fits: [(font,size,spacing), ...] tried in order; the first that fits box width - 2*pad wins."""
    x0,y0,x1,y1=box; avail=x1-x0+1-2*pad
    for font,sz,sp in fits:
        if measure_sp(s,font,sz,sp)<=avail: break
    else: raise ValueError('label %r does not fit %r with %r'%(s,box,fits))
    clean_plate(im, x0,y0,x1,y1, margin=margin, seed=seed)
    im.text(x0+pad, y0+1, avail, y1-y0-1, s, font=font, size=sz, color=color, spacing=sp, **kw)
    return box, (font,sz), 0

def label(im, box, s, cands=(('libb',9),('dvcb',9)), color=(24,20,16), pad=3, maxext=40, seed=1, margin=1, **kw):
    """clean plate and draw label; widen plate if needed. returns (final box, (font,size), extension)"""
    avail=lambda b: b[2]-b[0]+1-2*pad
    ext=0
    for font,sz in cands:
        if measure(s,font,sz)<=avail(box): break
    else:
        font,sz=min(cands,key=lambda c: measure(s,*c)); need=int(measure(s,font,sz)+0.999)-avail(box)
        if need>maxext: raise ValueError('label %r too wide for %r'%(s,box))
        box=extend_plate(im, box, need); ext=need
    x0,y0,x1,y1=box
    clean_plate(im, x0,y0,x1,y1, margin=margin, seed=seed)
    im.text(x0+pad, y0+1, x1-x0+1-2*pad, y1-y0-1, s, font=font, size=sz, color=color, **kw)
    return box, (font,sz), ext

def render_mask(W, H, lines, font, size, box, align='c', spacing_y=None, scale=1):
    """returns L image (W,H) with text lines laid out in box (x,y,w,h), vertically centered."""
    f=ImageFont.truetype(FONTS.get(font,font), size)
    x,y,w,h=box
    capb=f.getbbox('H'); caph=capb[3]-capb[1]
    lh=spacing_y or caph+3
    total=lh*(len(lines)-1)+caph
    L=Image.new('L',(W,H),0); d=ImageDraw.Draw(L)
    top=y+(h-total)/2
    for i,s in enumerate(lines):
        tw=f.getlength(s)
        ox = x+(w-tw)/2 if align=='c' else (x if align=='l' else x+w-tw)
        d.text((round(ox), round(top+i*lh-capb[1])), s, font=f, fill=255)
    return L

def draw_outlined(im, L, fill_rgb, outline_idx=None, fill_allowed=None, thr=0.3, outline_rgb=None, grad=None, boost=1.4):
    """L: alpha mask. fill colour blended over existing pixel; optional 1px outline (8-neighbour)."""
    W,H=im.p.w,im.p.h; A=L.load()
    if outline_idx is not None or outline_rgb is not None:
        for y in range(H):
            for x in range(W):
                if A[x,y]/255>=thr: continue
                if any(0<=x+dx<W and 0<=y+dy<H and A[x+dx,y+dy]/255>=thr for dx in (-1,0,1) for dy in (-1,0,1)):
                    im.p.set(x,y, outline_idx if outline_idx is not None else im.nearest(outline_rgb))
    for y in range(H):
        for x in range(W):
            a=min(1.0,A[x,y]/255*boost)
            if a<=0.05: continue
            col=grad(y) if grad else fill_rgb
            bg=im.px(x,y)
            rgb=tuple(int(a*c+(1-a)*b) for c,b in zip(col,bg))
            im.p.set(x,y, im.nearest(rgb, fill_allowed))

def clean_rows(im, x0, y0, x1, y1, band=(0.0,0.6), src=None, seed=1, mode='random'):
    """refill each row of the rect from a pool of that row's pixels whose luminance rank is within band
    (fractions of sorted order). src: optional (xa,xb) columns to sample instead of the rect itself."""
    rnd=random.Random(seed)
    for y in range(y0,y1+1):
        xs=range(src[0],src[1]+1) if src else range(x0,x1+1)
        vals=sorted(((lum(im.px(x,y)),im.p.get(x,y)) for x in xs))
        a=int(len(vals)*band[0]); b=max(a+1,int(len(vals)*band[1]))
        pool=[i for _,i in vals[a:b]]
        if mode=='mode':
            import collections; v=collections.Counter(pool).most_common(1)[0][0]; pool=[v]
        for x in range(x0,x1+1): im.p.set(x,y,rnd.choice(pool))

def grays(im):
    return tuple(i for i in range(len(im.rgb)) if max(im.rgb[i])-min(im.rgb[i])<=12)

# ---- the game's own 5px ASCII font (arm9 0x02125A60), 11 rows/glyph, codes 0x21-0x7F
import os as _os
_AF=None   # read from YOUR original arm9 by set_ascii_font(); the font itself is not part of this repository
ASCII_FONT_OFF, ASCII_FONT_LEN = 0x125A60, 95*11      # arm9 file offset, 95 glyphs x 11 bytes
ASCII_FONT_SHA1 = '818785bd2d8caf4649b1a3ad79ec0c66b7be9cd8'
def set_ascii_font(arm9):
    global _AF
    import hashlib
    f=bytes(arm9[ASCII_FONT_OFF:ASCII_FONT_OFF+ASCII_FONT_LEN])
    if hashlib.sha1(f).hexdigest()!=ASCII_FONT_SHA1:
        raise SystemExit('graphics: the arm9 ASCII font is not the original (pass the ORIGINAL arm9)')
    _AF=f
    global _ARM9; _ARM9=bytes(arm9)
_ARM9=None
def vwf_font():
    # (font, width table) exactly as the VWF build draws them, derived from the ORIGINAL arm9
    if _ARM9 is None: raise RuntimeError('call gfxlib.set_ascii_font(original_arm9) first')
    sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', '..', 'tools'))
    import vwf, font_descender_patch, typeset_check
    b=bytearray(_ARM9); vwf.apply_vwf(b); font_descender_patch.apply(b)
    return bytes(b[ASCII_FONT_OFF:ASCII_FONT_OFF+ASCII_FONT_LEN]), typeset_check.table_from_arm9(b)
def gglyph(ch):
    if ch==' ': return [0]*11, 3
    if _AF is None: raise RuntimeError('call gfxlib.set_ascii_font(original_arm9) first')
    o=(ord(ch)-0x21)*11; rows=list(_AF[o:o+11])
    w=max([8-((r & -r).bit_length()) for r in rows if r] or [0])  # rightmost set bit -> width
    w=max((7-k for r in rows for k in range(8) if r>>k&1), default=-1)+1
    return rows, w
def gwidth(s, sp=1):
    return sum(gglyph(c)[1] for c in s)+sp*(len(s)-1)
def gdraw(set_px, x, y, s, sp=1):
    """y = top of the 11-row cell; caps occupy rows 2..10"""
    for c in s:
        rows,w=gglyph(c)
        for j,r in enumerate(rows):
            for k in range(8):
                if r>>(7-k)&1: set_px(x+k,y+j)
        x+=w+sp
