import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from flscodec import FLS, lz10_dec, lz10_enc, replace_blob
from gfxlib import FONTS
from pxl import c15
from PIL import Image, ImageFont, ImageDraw
# (file, entry, line1, line2)  names follow the project glossary (Kurau=Klau, teitoku=Admiral)
SUBS = [
 ('FLS/M20.fls', 27, 'What is it, Klau?', 'Something to show me?'),
 ('FLS/M22.fls', 1, "Hey, don't!", "That's way too reckless!"),
 ('FLS/M22.fls', 2, "It's fine, it's fine.", 'Just leave it to me!'),
 ('FLS/M24.fls', 3, "All right, a ship's coming!!", 'Report to the captain!!'),
 ('FLS/M24.fls', 4, 'Admiral! A foreign merchant ship!', 'Your orders?'),
]
W,H=256,32
# Only image x 0..a-1 of a strip is shown (entry field a: M20=168, M22=176, M24=216; the game centres that
# window on screen, e.g. M20 at screen x=44). The JP lines all end before x=a. Line 1 starts where the JP line 1 started, line 2 ends where the JP line 2 ended,
# both clamped inside [MARGIN, a-1-MARGIN] including its 1 px outline.
MARGIN=2
def extents(raw):
    """(x0,x1) of the ink in the top and bottom half of an original strip"""
    px=[(raw[j//2]>>(4*(j&1)))&15 for j in range(W*H)]
    res=[]
    for ys in (range(0,16),range(16,32)):
        xs=[x for y in ys for x in range(W) if px[y*W+x]]
        res.append((min(xs),max(xs)) if xs else None)
    return res
def render(l1,l2,vis=W,orig=None,log=print):
    f=ImageFont.truetype(FONTS['libb'],12)
    L=Image.new('L',(W,H),0); d=ImageDraw.Draw(L)
    for i,s in enumerate((l1,l2)):
        bb=f.getbbox(s); tw=bb[2]-bb[0]
        lo=MARGIN+1; hi=vis-1-MARGIN-1-tw          # ink must stay in [lo, vis-1-MARGIN-1]
        if hi<lo: log(f'  WARN {s!r}: {tw}px does not fit a {vis}px window')
        if orig and orig[i]: x=orig[i][0]+1 if i==0 else orig[i][1]-1-tw   # JP stagger: line 1 from the left, line 2 to the right
        else: x=lo if i==0 else hi
        x=max(lo,min(hi,x))
        d.text((round(x)-bb[0],1+15*i),s,font=f,fill=255)
    A=L.load(); px=bytearray(W*H)
    ins=lambda x,y: 0<=x<W and 0<=y<H and A[x,y]>=128
    for y in range(H):
        for x in range(W):
            if ins(x,y): px[y*W+x]=1
            elif any(ins(x+dx,y+dy) for dx in (-1,0,1) for dy in (-1,0,1)): px[y*W+x]=2
    xs=[i%W for i in range(W*H) if px[i]]
    assert max(xs)<=vis-1-MARGIN and min(xs)>=MARGIN, (l1,l2,min(xs),max(xs),vis)
    raw=bytes((px[2*i]&15)|(px[2*i+1]<<4) for i in range(W*H//2))
    return raw
def preview_img(raw):
    cols={0:(40,60,90),1:(255,255,255),2:(0,0,0)}
    im=Image.new('RGB',(W,H)); p=im.load()
    for i,b in enumerate(raw):
        for k,n in enumerate((b&15,b>>4)):
            j=2*i+k; p[j%W,j//W]=cols.get(n,(255,0,255))
    return im
def run(fs,out,prev=None,log=print):
    files={}
    pv=[]
    for F,idx,l1,l2 in SUBS:
        src=files.get(F) or open(os.path.join(fs,F),'rb').read()
        fl=FLS(src); e=fl.ents[idx]
        assert e[0]==0 and e[2]==H
        old=lz10_dec(fl.blobs[idx][1]); assert len(old)==W*H//2
        raw=render(l1,l2,e[1],extents(old),log); comp=lz10_enc(raw)
        assert lz10_dec(comp)==raw
        files[F]=replace_blob(src, idx, 'img', comp)
        chk=FLS(files[F]); assert lz10_dec(chk.blobs[idx][1])==raw
        log(f'  {F}#{idx}: {len(fl.blobs[idx][1])} -> {len(comp)} bytes, file {len(src)} -> {len(files[F])}')
        pv.append(preview_img(old)); pv.append(preview_img(raw))
    for F,data in files.items():
        dst=os.path.join(out,F); os.makedirs(os.path.dirname(dst),exist_ok=True); open(dst,'wb').write(data)
    if prev:
        s=Image.new('RGB',(W,len(pv)*(H+3)),(255,0,255))
        for i,im in enumerate(pv): s.paste(im,(0,i*(H+3)))
        s.resize((W*2,s.height*2),Image.NEAREST).save(os.path.join(prev,'FLS_subtitles.png'))
if __name__=='__main__': run(sys.argv[1],sys.argv[2],sys.argv[3])
