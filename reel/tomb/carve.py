# carve.py: every card picture -> a stone tablet with the same picture engraved in it (stone/<id>.jpg) + its glowing lines (stone/<id>-l.png)
import glob,os,numpy as np
from concurrent.futures import ProcessPoolExecutor
from PIL import Image,ImageDraw
from scipy.ndimage import gaussian_filter as G,median_filter as M
from strokes import strokes
W,H=1084,1580
def ss(x,a,b): t=np.clip((x-a)/(b-a),0,1);return t*t*(3-2*t)
def glyph(d,x,y,s,k,w):
    L=lambda p:d.line([(x+a*s,y+b*s) for a,b in p],fill=255,width=w,joint='curve')
    E=lambda a,b,c,e:d.ellipse([x+a*s,y+b*s,x+c*s,y+e*s],outline=255,width=w)
    if k==0:E(-10,-5,10,5);E(-3,-3,3,3);L([(-4,5),(-7,12)]);L([(3,5),(9,11)])
    if k==1:E(-4,-13,4,-1);L([(-8,1),(8,1)]);L([(0,0),(0,13)])
    if k==2:
        for j in(-6,0,6):L([(-10,j),(-6,j+3),(-2,j),(2,j+3),(6,j),(10,j+3)])
    if k==3:L([(-9,10),(0,-10),(9,10),(-9,10)]);L([(-3,10),(0,2),(3,10)])
    if k==4:E(-6,-9,6,3);L([(-10,9),(0,5),(10,9)])
    if k==5:L([(-8,10),(-8,-3),(-3,-9),(4,-7),(10,-5),(3,-2),(3,6),(-3,10),(-8,10)])
    if k==6:L([(-9,-9),(-9,9)]);L([(-3,-9),(-3,9)]);L([(3,-9),(3,9)]);L([(9,-9),(9,9)])
def one(f):
    pid=os.path.basename(f)[:-4];r=np.random.default_rng(int(pid))
    g=np.asarray(Image.open(f).convert('L').resize((W,H),Image.LANCZOS),float)/255
    ax0,ax1,ay0,ay1=[int(v) for v in(.112*W,.888*W,.175*H,.709*H)]
    a=g[ay0:ay1,ax0:ax1];a=M(a,5);lo,hi=np.percentile(a,[2,98]);a=np.clip((a-lo)/(hi-lo+1e-6),0,1)
    d1=G(a,1.6)-G(a,5);d2=G(a,4)-G(a,14)
    line=np.clip(ss(-d1,.018,.07)+.9*ss(-d2,.03,.11),0,1);line=G(line,1)
    ht=np.zeros((H,W));cut=np.zeros((H,W))
    ht[ay0:ay1,ax0:ax1]=1.1*G(a,7);cut[ay0:ay1,ax0:ax1]=line
    sk=np.zeros((H,W));sk[ay0:ay1,ax0:ax1]=strokes(f,2.6,60)[0]
    im=Image.new('L',(W,H));d=ImageDraw.Draw(im)
    d.rounded_rectangle([26,26,W-26,H-26],40,outline=255,width=9);d.rounded_rectangle([50,50,W-50,H-50],28,outline=255,width=4)
    d.rectangle([ax0-12,ay0-12,ax1+12,ay1+12],outline=255,width=8)
    for i in range(12):glyph(d,118+i*77,150,3.0,int(r.integers(7)),6)
    for row in range(2):
        y=1210+row*150;d.line([(90,y+56),(W-90,y+56)],fill=255,width=4)
        for i in range(12):glyph(d,118+i*77,y,2.8,int(r.integers(7)),6)
    b=G(np.asarray(im,float)/255,1);cut=np.maximum(np.maximum(cut*.55,b),sk);glow=np.maximum(np.maximum(sk,b*.75),0);glow[ay0:ay1,ax0:ax1]=np.maximum(glow[ay0:ay1,ax0:ax1],line*.3)
    n=G(r.normal(size=(H,W)),1.1)*1.3+G(r.normal(size=(H,W)),7)*7+G(r.normal(size=(H,W)),40)*34
    height=ht*7-G(cut,1.8)*7+n*.35
    gy,gx=np.gradient(height);sh=np.clip(-(gx+gy)*.85,-1,1)
    v=.62+.36*sh+n*.05;v*=1-.62*cut;v*=.86+.2*G(ht,3)
    ys,xs=np.mgrid[0:H,0:W];ed=np.minimum.reduce([xs,ys,W-1-xs,H-1-ys]);v*=.6+.4*ss(ed,0,40)
    rgb=np.clip(v[...,None]*np.array([226,184,122]),0,255).astype('uint8')
    Image.fromarray(rgb).save(f'public/stone/{pid}.jpg',quality=93)
    m=(np.clip(glow+.45*G(glow,9),0,1)*255).astype('uint8');Image.fromarray(m).save(f'public/stone/{pid}-l.png')
if __name__=='__main__':
    fs=sorted(glob.glob('public/cards/*.jpg'))
    with ProcessPoolExecutor(os.cpu_count() or 2) as e:list(e.map(one,fs))
