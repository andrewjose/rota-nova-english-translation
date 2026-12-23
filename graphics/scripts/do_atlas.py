import sys,os,collections; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *; from spec_atlas import MARKER, FRAME, FRAME_DIM
DIRS=((1,-1),(-1,1),(1,0),(-1,0),(0,1),(0,-1))
def inpaint(P, area, mask):
    x0,y0,x1,y1=area
    todo=set(mask)
    while todo:
        new={}
        for (x,y) in todo:
            votes=[]
            for dx,dy in DIRS:
                k=1
                while True:
                    u,v=x+dx*k,y+dy*k
                    if not(x0<=u<=x1 and y0<=v<=y1): break
                    if (u,v) not in todo: votes.append(P.get(u,v)); break
                    k+=1
                    if k>20: break
            if votes: new[(x,y)]=collections.Counter(votes).most_common(1)[0][0]
        if not new:  # isolated: give up with area mode
            m=collections.Counter(P.get(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1) if (x,y) not in todo).most_common(1)[0][0]
            new={q:m for q in todo}
        for (x,y),v in new.items(): P.set(x,y,v)
        todo-=set(new)
WOOD=('Sale','Local','Cargo','Sell','Buy','Storage','Handouts','Spoils')   # wood plates: the grain runs along the row
def wood(P, area, drop, ink):
    """every row of the plate gets one tone, the median of its text-free pixels (v0.3.3; inpainting left speckles)"""
    x0,y0,x1,y1=area; rows=[]
    for y in range(y0,y1+1):
        v=sorted(P.get(x,y) for x in range(x0,x1+1) if (x,y) not in drop and P.get(x,y))
        if len(v)<3: v=sorted(P.get(x,y) for x in range(x0,x1+1) if (x,y) not in ink and P.get(x,y))
        tone=v[len(v)//2] if len(v)>=3 else None
        rows.append((y,tone))
    known=[(y,t) for y,t in rows if t is not None]
    for y,t in rows:                                 # a row fully covered by text: tone of the nearest free row
        if t is None: t=min(known,key=lambda k: (abs(k[0]-y),k[0]))[1]
        for x in range(x0,x1+1): P.set(x,y,t)
def process(im, items, log=print):
    P=im.p
    for area,s,t in items:
        t=15 if t is None else t
        x0,y0,x1,y1=area
        text=[(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1) if P.get(x,y)==t]
        ts=set(text)
        shadow=[(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1)
                if P.get(x,y)==0 and any((x+dx,y+dy) in ts for dx,dy in ((-1,0),(0,-1),(-1,-1),(1,0),(0,1)))]
        use_shadow=len(shadow)>len(text)*0.25
        bb=(min(x for x,_ in text),min(y for _,y in text),max(x for x,_ in text),max(y for _,y in text))
        if s in WOOD:                                # drop = text, its dark shadow and their neighbours
            wood(P, area, {(x+i,y+j) for x,y in text+shadow for i in (-1,0,1) for j in (-1,0,1)}, set(text+shadow))
        else: inpaint(P, area, text+(shadow if use_shadow else []))
        cy=(bb[1]+bb[3])/2
        if s in ('\u2642','\u2640'):
            f=ImageFont.truetype(FONTS['dvb'],12); L=Image.new('L',(P.w,P.h),0); d=ImageDraw.Draw(L)
            b=f.getbbox(s); d.text(((x0+x1+1)/2-(b[0]+b[2])/2, cy-(b[1]+b[3])/2+0.5), s, font=f, fill=255)
            A=L.load(); pts=[(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1) if A[x,y]>=128]
        else:
            import gfxlib
            old=gfxlib._AF
            if s in WOOD: gfxlib._AF=vwf_font()[0]; cy+=1   # same font with descenders (one row higher): Cargo, Buy
            w=gwidth(s)
            if w>x1-x0+1: log(f'  WARN {s!r} {w}px > area {x1-x0+1}px')
            gx=x0+(x1-x0+1-w)//2; gy=int(round(cy-6))   # caps rows 2..10 -> centre row 6
            gy=max(y0-2, min(y1-10, gy))
            pts=[]; gdraw(lambda x,y: pts.append((x,y)), gx, gy, s); gfxlib._AF=old
        ps=set(pts)
        if use_shadow:
            for x,y in pts:
                for dx,dy in ((1,0),(0,1),(1,1)):
                    q=(x+dx,y+dy)
                    if q not in ps and x0<=q[0]<=x1 and y0<=q[1]<=y1: P.set(*q,0)
        for x,y in pts:
            if x0<=x<=x1 and y0<=y<=y1: P.set(x,y,t)
            else: log(f'  WARN {s!r} pixel outside area')
def process_dim(im, items, t=9, aa=(6,), log=print):
    P=im.p
    f=ImageFont.truetype(FONTS['dvb'],8)
    for area,s in items:
        x0,y0,x1,y1=area
        mask=[(x,y) for y in range(y0,y1+1) for x in range(x0,x1+1) if P.get(x,y)==t or P.get(x,y) in aa]
        inpaint(P, area, mask)
        L=Image.new('L',(P.w,P.h),0); d=ImageDraw.Draw(L)
        f=ImageFont.truetype(FONTS['dvb'],8)
        if f.getbbox(s)[2]>x1-x0+1: f=ImageFont.truetype(FONTS['dvcb'],8)
        b=f.getbbox(s); w=b[2]-b[0]; h=b[3]-b[1]
        if w>x1-x0+1: log(f'  WARN dim {s!r} {w}px > {x1-x0+1}px')
        d.text((x0+(x1-x0+1-w)//2-b[0], y0+(y1-y0+1-h)//2-b[1]), s, font=f, fill=255)
        A=L.load()
        for y in range(P.h):
            for x in range(P.w):
                if A[x,y]>=110:
                    if x0<=x<=x1 and y0<=y<=y1: P.set(x,y,t)
                    else: log(f'  WARN dim {s!r} outside area')
# HUD date glyphs 'tsuki' (month, x105-110) and 'nichi' (day, x127-131), rows 116-123, index 9 on index 0.
# The code prints <month digits><tsuki><day digits><nichi>, so tsuki becomes '/' and nichi is blanked: "1 /20".
SLASH=['....#','....#','...#.','...#.','.#...','.#...','#....','#....']
def frame_date(im, log=print):
    P=im.p
    for x0,x1 in ((104,111),(126,132)):
        for y in range(115,125):
            for x in range(x0,x1+1):
                if P.get(x,y)==9: P.set(x,y,0)
    for j,r in enumerate(SLASH):
        for i,c in enumerate(r):
            if c=='#': P.set(106+i,116+j,9)
    log('  __frame: date month/day glyphs -> "/" and blank')
def run(fs,out,prev=None,log=print):
    for name,items in (('_pxl/__marker.pxl',MARKER),('_pxl/__frame.pxl',FRAME)):
        im=Img(os.path.join(fs,name)); before=im.image()
        process(im,items,log)
        if 'frame' in name: process_dim(im,FRAME_DIM,log=log); frame_date(im,log)
        dst=os.path.join(out,name); os.makedirs(os.path.dirname(dst),exist_ok=True); im.save(dst)
        if prev: preview(before, im.image(), os.path.join(prev, name.replace('/','__')+'.png'),3)
if __name__=='__main__': run(sys.argv[1],sys.argv[2],sys.argv[3])
