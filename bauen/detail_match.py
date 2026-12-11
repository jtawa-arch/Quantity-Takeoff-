"""Original-PDF tiled recognition for symbols lost in the reduced preview."""
import math
import cv2
import fitz
import numpy as np
from .importers import _find_candidates
from .tasks import progress


def detail_matches(path, page_number, box, threshold, region=None):
    region=region or dict(x=0,y=0,width=1,height=1)
    with fitz.open(path) as doc:
        page=doc[page_number]; W,H=page.rect.width,page.rect.height
        sw,sh=box['width']*W,box['height']*H
        scale=float(min(6, max(2, math.ceil(26./min(sw,sh)))))
        if min(sw,sh)*scale<8 or max(sw,sh)*scale>330:
            return [], {'skipped':'sample size'}
        dl=page.get_displaylist()
        def render(rect):
            pix=dl.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=rect,alpha=False)
            return cv2.cvtColor(np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width,3),cv2.COLOR_RGB2BGR),pix.x,pix.y
        sample,_,_=render(fitz.Rect(box['x']*W,box['y']*H,(box['x']+box['width'])*W,(box['y']+box['height'])*H))
        x0,y0=region['x']*W,region['y']*H
        x1,y1=x0+region['width']*W,y0+region['height']*H
        step=1400/scale; pad=max(sw,sh)*1.35+2/scale
        nx,ny=math.ceil((x1-x0)/step),math.ceil((y1-y0)/step)
        while nx*ny>180 and step*scale<2400:
            step+=200/scale;nx,ny=math.ceil((x1-x0)/step),math.ceil((y1-y0)/step)
        if nx*ny>180:return [],{'skipped':'tile budget; restrict search region','tiles':nx*ny}
        templates=[]
        for factor in (.9,1.,1.1):
            t=cv2.resize(sample,None,fx=factor,fy=factor,interpolation=cv2.INTER_LINEAR)
            for angle in (0,90,180,270):
                templates.append((factor,angle,np.rot90(t,angle//90).copy()))
        out=[]
        for iy in range(ny):
            for ix in range(nx):
                a,b=x0+ix*step,y0+iy*step;c,d=min(x1,a+step),min(y1,b+step)
                progress(65+int(20*(iy*nx+ix)/(nx*ny)),f'Busca detalhada {iy*nx+ix+1}/{nx*ny}…')
                image,px,py=render(fitz.Rect(max(0,a-pad),max(0,b-pad),min(W,c+pad),min(H,d+pad)))
                for factor,angle,t in templates:
                    for m in _find_candidates(image,t,threshold,None,max_candidates=300):
                        x=(px+m['pixel_x'])/scale;y=(py+m['pixel_y'])/scale
                        if not (a<=x<c and b<=y<d):continue
                        out.append(dict(x=x/W,y=y/H,score=m['score'],raw_similarity=m['raw_similarity'],shape=m['shape'],angle=angle,scale=factor,method='raster-detail',requires_manual=True))
        radius=max(1.2,min(5.,min(sw,sh)*.38));accepted=[]
        for m in sorted(out,key=lambda m:m['score'],reverse=True):
            if not any(math.hypot((m['x']-q['x'])*W,(m['y']-q['y'])*H)<radius for q in accepted):accepted.append(m)
        return accepted[:1500],dict(tiles=nx*ny,scale=scale,candidates=len(accepted),truncated=len(accepted)>1500)
