import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *
def clip(L,x0,y0,x1,y1):
    A=L.load()
    for y in range(L.height):
        for x in range(L.width):
            if not(x0<=x<=x1 and y0<=y<=y1): A[x,y]=0
def save(im,F,out,prev,before,scale=2):
    dst=os.path.join(out,F); os.makedirs(os.path.dirname(dst),exist_ok=True); im.save(dst)
    if prev: preview(before, im.image(), os.path.join(prev, F.replace('/','__')+'.png'),scale)

def bars(fs,out,prev):
    for F,s in [('_pxl/haifuhin.pxl','Distribution'),('_pxl/senrihin.pxl','Spoils of War'),('_pxl/tempcargo.pxl','Temporary Storage')]:
        im=Img(os.path.join(fs,F)); before=im.image()
        # wood grain is horizontal: copy pixels from x+128 (no text there)
        for y in range(0,16):
            for x in range(2,126): im.p.set(x,y,im.p.get(x+128,y))
        L=render_mask(256,16,[s],'dvb',11,(6,0,200,16),align='l')
        draw_outlined(im,L,(255,255,255),outline_rgb=(0,0,0))
        save(im,F,out,prev,before,3)

def kakutei(fs,out,prev):
    F='_pxl/kakutei.pxl'; im=Img(os.path.join(fs,F)); before=im.image()
    clean_rows(im,6,4,41,15,band=(0.15,0.6),mode='mode')
    L=render_mask(48,20,['OK'],'dvb',11,(3,2,42,16))
    draw_outlined(im,L,(255,255,255))
    save(im,F,out,prev,before,4)

def slack20(fs,out,prev):
    F='_pxl/slackimg20.pxl'; im=Img(os.path.join(fs,F)); before=im.image()
    clean_rows(im,4,2,151,21,band=(0.2,0.55))
    L=render_mask(156,24,['Press the button!'],'dvb',12,(0,0,156,24))
    draw_outlined(im,L,(246,232,160),outline_rgb=(24,24,16))
    save(im,F,out,prev,before,3)

NAMES=['First','Middle','Last','Faction','Birthday']
def slack12(fs,out,prev):
    F='_pxl/slackimg12.pxl'; im=Img(os.path.join(fs,F)); before=im.image()
    for k,s in enumerate(NAMES):
        y0=12*k
        clean_rows(im,5,y0+1,39,y0+9,band=(0.0,0.6),seed=k)
        L=render_mask(44,60,[s],'libb',8,(5,y0+1,34,9))
        clip(L,5,y0+1,38,y0+9)
        draw_outlined(im,L,(255,255,255),boost=1.6)
    save(im,F,out,prev,before,4)

def charselect(fs,out,prev):
    F='_pxl/charselect.pxl'; im=Img(os.path.join(fs,F)); before=im.image()
    black=im.p.get(100,280)
    for y in range(234,314):
        for x in range(0,64): im.p.set(x,y,black)
    g=grays(im)
    for k,s in enumerate(NAMES):
        L=render_mask(256,314,[s],'dvb',10,(0,234+16*k,48,16))
        draw_outlined(im,L,(255,255,255),boost=1.6)
    save(im,F,out,prev,before,2)

def run(fs,out,prev=None,log=print):
    for fn in (bars,kakutei,slack20,slack12,charselect,deck04): fn(fs,out,prev)

def deck04(fs,out,prev):
    import collections
    F='_pxl/deck04.pxl'; im=Img(os.path.join(fs,F)); before=im.image()
    bg=im.p.get(0,0); P=im.p
    def edge(x,y): return any(P.get(x+dx,y+dy)==bg for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)) if 0<=x+dx<208 and 0<=y+dy<72)
    fill={};outl={}
    ys=[y for y in range(26) if any(P.get(x,y)!=bg for x in range(160))]
    top,bot=min(ys),max(ys)
    for y in range(26):
        ci=collections.Counter(); ce=collections.Counter()
        for x in range(160):
            v=P.get(x,y)
            if v==bg: continue
            (ce if edge(x,y) else ci)[v]+=1
        fill[y]=(ci or ce).most_common(1)[0][0] if (ci or ce) else None
        outl[y]=(ce or ci).most_common(1)[0][0] if (ce or ci) else None
    for y in range(26):
        for x in range(160,208): P.set(x,y,bg)
    f=ImageFont.truetype(FONTS['dvcb'],10)
    for sz in range(10,40):
        f=ImageFont.truetype(FONTS['dvcb'],sz)
        if f.getbbox('W')[3]-f.getbbox('W')[1]>=bot-top+1: break
    for ch,x0 in (('W',160),('L',184)):
        L=Image.new('L',(208,72),0); d=ImageDraw.Draw(L)
        bb=f.getbbox(ch); w=bb[2]-bb[0]
        d.text((x0+(24-w)/2-bb[0], top-bb[1]), ch, font=f, fill=255)
        A=L.load()
        ins=lambda x,y: 0<=x<208 and 0<=y<72 and A[x,y]>=110
        for y in range(top,bot+1):
            for x in range(x0,x0+24):
                if not ins(x,y): continue
                e=not all(ins(x+dx,y+dy) for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)))
                c=outl[y] if e else fill[y]
                if c is not None: P.set(x,y,c)
    save(im,F,out,prev,before,3)

if __name__=='__main__': run(sys.argv[1],sys.argv[2],sys.argv[3])
