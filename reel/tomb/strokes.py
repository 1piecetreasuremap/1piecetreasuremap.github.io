# uniform glowing strokes like a drawing cut in stone
import glob,os,numpy as np
from concurrent.futures import ProcessPoolExecutor
from PIL import Image
from scipy.ndimage import gaussian_filter as G,median_filter as M,sobel,label,binary_dilation,maximum_filter
W,H=1084,1580
def strokes(f,sig=2.6,minlen=60):
    im=Image.open(f).convert('RGB').resize((W,H),Image.LANCZOS)
    ax0,ax1,ay0,ay1=[int(v) for v in(.112*W,.888*W,.175*H,.709*H)]
    a=np.asarray(im.crop((ax0,ay0,ax1,ay1)),float)/255
    best=None
    for c in range(3):
        x=M(a[...,c],9);l,h=np.percentile(x,[1,99]);x=np.clip((x-l)/(h-l+1e-6),0,1);x=G(x,sig)
        gx,gy=sobel(x,1),sobel(x,0);m=np.hypot(gx,gy)
        if best is None:best=[m,gx,gy]
        else:
            k=m>best[0];best=[np.where(k,m,best[0]),np.where(k,gx,best[1]),np.where(k,gy,best[2])]
    m,gx,gy=best;loc=G(m,45);m=m/(loc*1.6+.12)                       # even out busy and calm areas
    an=(np.round(np.arctan2(gy,gx)/(np.pi/4))%4).astype(int);pk=np.zeros_like(m,bool)
    for k,(dy,dx) in enumerate(((0,1),(1,1),(1,0),(1,-1))):
        pk|=(an==k)&(m>=np.roll(m,(dy,dx),(0,1)))&(m>=np.roll(m,(-dy,-dx),(0,1)))
    q=np.quantile(m[pk],[.5,.82]);w=pk&(m>q[0]);s=pk&(m>q[1])
    lb,n=label(w,np.ones((3,3)));ok=np.zeros(n+1,bool);ok[np.unique(lb[s])]=1;sz=np.bincount(lb.ravel(),minlength=n+1);ok&=sz>minlen;ok[0]=0
    e=ok[lb];e[:14]=e[-14:]=0;e[:,:14]=e[:,-14:]=0
    return np.clip(G(binary_dilation(e,iterations=3).astype(float),2.2)*3-1,0,1),(ax0,ax1,ay0,ay1)
