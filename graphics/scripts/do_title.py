import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *
ITEMS={'_pxl/title/title02.pxl':['Press START','or touch the screen'],
       '_pxl/title/title06.pxl':['Press A or touch the screen','to skip']}
def run(fs,out,prev=None,log=print):
    for F,lines in ITEMS.items():
        im=Img(os.path.join(fs,F)); before=im.image()
        top=max(im.idx_rgb(i) for i in range(16))     # brightest cyan
        for y in range(im.p.h):
            for x in range(im.p.w): im.p.set(x,y,0)
        L=render_mask(im.p.w,im.p.h,lines,'dvb',11,(0,0,im.p.w,im.p.h),spacing_y=14)
        draw_outlined(im,L,top,outline_idx=1,fill_allowed=tuple(range(2,16)))
        dst=os.path.join(out,F); os.makedirs(os.path.dirname(dst),exist_ok=True); im.save(dst)
        if prev: preview(before, im.image(), os.path.join(prev, F.replace('/','__')+'.png'),3)
if __name__=='__main__': run(sys.argv[1],sys.argv[2],sys.argv[3])
