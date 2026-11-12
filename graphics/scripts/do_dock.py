import sys,os,collections; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *
F='Iseki/dock.pxl'
LABELS=['Flagship','2nd Ship','3rd Ship','4th Ship','5th Ship']
def run(fs,out,prev=None,log=print):
    im=Img(os.path.join(fs,F)); before=im.image()
    # text colour: pixels that differ from the background one period (32px) to the right
    diff=collections.Counter(im.p.get(x,y) for y in range(18,34) for x in range(2,44) if im.p.get(x,y)!=im.p.get(x+64,y))
    col=max(diff, key=lambda i: lum(im.idx_rgb(i)))
    rgb=im.idx_rgb(col)
    for k,s in enumerate(LABELS):
        y0=18+28*k
        im.copy_rect(64, y0, 50, 16, 0, y0)    # erase with background one/two periods to the right
        im.text(4, y0, 80, 15, s, font='libb', size=10, color=rgb, align='l', shadow=((16,12,10),(1,1)))
    dst=os.path.join(out,F); os.makedirs(os.path.dirname(dst),exist_ok=True); im.save(dst)
    if prev: preview(before, im.image(), os.path.join(prev, F.replace('/','__')+'.png'))
if __name__=='__main__': run(sys.argv[1],sys.argv[2],sys.argv[3])
