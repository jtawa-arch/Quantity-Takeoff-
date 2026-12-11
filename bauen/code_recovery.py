"""Second-pass local glyph matching around independent outline candidates.

Templates are learned only from high-confidence readings on the current page.
Recovered labels are hypotheses; they never feed back into template training.
"""
import math
from .tasks import progress
from collections import defaultdict
import cv2
import fitz
import numpy as np


def recover_codes(page, labels, symbols, rules, region, color, mask_fn, code_for):
    W,H=page.rect.width,page.rect.height
    scale=6
    dl=page.get_displaylist()
    def crop(x,y,rx,ry):
        p=dl.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=fitz.Rect(max(0,x-rx),max(0,y-ry),min(W,x+rx),min(H,y+ry)),alpha=False)
        return mask_fn(np.frombuffer(p.samples,np.uint8).reshape(p.height,p.width,3),color),p.x,p.y
    models=defaultdict(list)
    for l in sorted(labels,key=lambda v:v.get('confidence',0),reverse=True):
        if l.get('origin') not in ('local-code-ocr','pdf-text') or l.get('confidence',0)<98 or l.get('ambiguous_ocr'):continue
        if len(models[l['code']])>=3:continue
        w,h=l.get('width_pt',0),l.get('height_pt',0)
        if not (3<=min(w,h) and max(w,h)<=35):continue
        ink,_,_=crop(l['x']*W,l['y']*H,w/2,h/2)
        pts=cv2.findNonZero(ink)
        if pts is None:continue
        x,y,w,h=cv2.boundingRect(pts);t=ink[y:y+h,x:x+w]
        if min(t.shape)<10 or np.count_nonzero(t)<30 or np.count_nonzero(t)>t.size*.75:continue
        models[l['code']].append(t)
    # A lone known code cannot discriminate visually similar suffixes.
    if len(models)<2:return [],{'models':sum(map(len,models.values())), 'recovered':0,'reason':'need competing code exemplars'}
    templates={k:[np.rot90(t,i).copy() for t in ts for i in range(4)] for k,ts in models.items()}
    occupied=set()
    for l in labels:
        ranked=sorted((math.hypot((l['x']-s['x'])*W,(l['y']-s['y'])*H),j) for j,s in enumerate(symbols))
        if ranked and ranked[0][0]<=24 and (len(ranked)==1 or ranked[1][0]-ranked[0][0]>=2):occupied.add(ranked[0][1])
    recovered=[]
    limit=600
    for i,s in enumerate(symbols[:limit]):
        if i%10==0:progress(86+int(8*i/max(1,min(limit,len(symbols)))),f'Recuperando códigos por forma: {i}/{min(limit,len(symbols))}…')
        sx,sy=s['x']*W,s['y']*H
        # Only skip a contour if it is the nearest plausible contour to a label.
        if i in occupied:continue
        ink,px,py=crop(sx,sy,25,25)
        ranked=[]
        for code,ts in templates.items():
            best=None
            for t in ts:
                h,w=t.shape
                if h>ink.shape[0] or w>ink.shape[1]:continue
                scores=cv2.matchTemplate(ink,t,cv2.TM_CCOEFF_NORMED)
                # Restrict hypotheses to physically adjacent text, not a neighboring device.
                yy,xx=np.ogrid[:scores.shape[0],:scores.shape[1]]
                dist=((xx+w/2+px)/scale-sx)**2+((yy+h/2+py)/scale-sy)**2
                scores[(dist<3**2)|(dist>20**2)]=-1
                _,score,_,(x,y)=cv2.minMaxLoc(scores)
                if best is None or score>best[0]:best=(score,x,y,w,h)
            if best:ranked.append((best[0],code,*best[1:]))
        ranked.sort(reverse=True)
        if len(ranked)<2 or ranked[0][0]<.89 or ranked[0][0]-ranked[1][0]<.055:continue
        score,code,x,y,w,h=ranked[0];cx=(px+x+w/2)/scale/W;cy=(py+y+h/2)/scale/H
        if not (region['x']<=cx<=region['x']+region['width'] and region['y']<=cy<=region['y']+region['height']):continue
        if any(math.hypot((cx-l['x'])*W,(cy-l['y'])*H)<4 for l in labels+recovered):continue
        info=code_for(code,rules)
        if info:recovered.append(dict(info,x=cx,y=cy,width_pt=w/scale,height_pt=h/scale,origin='local-glyph-template',confidence=round(score*100,2),raw_text=code,template_margin=round(score-ranked[1][0],4)))
    return recovered,{'models':sum(map(len,models.values())), 'recovered':len(recovered),'outline_limit_reached':len(symbols)>limit}
