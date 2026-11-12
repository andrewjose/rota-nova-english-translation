import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from gfxlib import *; from spec_panels import PANELS
def run(fs, out, prev=None, log=print):
    for f,items in PANELS.items():
        im=Img(os.path.join(fs,f)); before=im.image()
        for k,it in enumerate(items):
            r,s=it[:2]; fix=it[2] if len(it)>2 else None
            box=refine(im,r)
            if fix: b,sz,ext=label_fixed(im,box,s,seed=k+1,**fix)   # plate keeps its original width
            else: b,sz,ext=label(im,box,s,seed=k+1)
            if ext or sz!=('libb',9): log(f'  {f}: {s!r} size {sz} ext +{ext}')
        dst=os.path.join(out,f); os.makedirs(os.path.dirname(dst),exist_ok=True); im.save(dst)
        if prev: preview(before, im.image(), os.path.join(prev, f.replace('/','__')+'.png'))
if __name__=='__main__': run(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv)>3 else None)
