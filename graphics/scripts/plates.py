import sys; import os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from pxl import PXL,c15
def lum(c): r,g,b=c; return (r*3+g*6+b)/10
def find_plates(p, thr=120, minw=10, minh=10):
    W,H=p.w,p.h
    m=[[lum(c15(p.pal[p.get(x,y)]))>thr for x in range(W)] for y in range(H)]
    seen=[[False]*W for _ in range(H)]; out=[]
    for y in range(H):
        for x in range(W):
            if m[y][x] and not seen[y][x]:
                st=[(x,y)]; seen[y][x]=True; xs=[];ys=[]
                while st:
                    a,b=st.pop(); xs.append(a); ys.append(b)
                    for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                        u,v=a+dx,b+dy
                        if 0<=u<W and 0<=v<H and m[v][u] and not seen[v][u]:
                            seen[v][u]=True; st.append((u,v))
                x0,x1,y0,y1=min(xs),max(xs),min(ys),max(ys)
                if x1-x0+1>=minw and y1-y0+1>=minh and len(xs)>(x1-x0+1)*(y1-y0+1)*0.3:
                    out.append((x0,y0,x1,y1,len(xs)))
    return out
if __name__=='__main__':
    for f in sys.argv[1:]:
        p=PXL(open(f,'rb').read())
        print(f); [print('  ',t) for t in sorted(find_plates(p),key=lambda t:(t[1]//8,t[0]))]
