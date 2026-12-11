"""Spatially balanced OCR scheduling, independent of contour enumeration order."""
import math
from collections import defaultdict, deque


def prioritized_windows(windows, outlines, scale, width, height, turn=0):
    # Nearby independent outlines get first priority, but reserve a share for
    # text without closed outlines (broken symbols, different shapes).
    groups=defaultdict(list)
    for x,y,w,h in set(windows):
        cx,cy=x+w/2,y+h/2
        if turn:cx,cy=width-cy,cx
        cx/=scale;cy/=scale
        distance=min((math.hypot(cx-a,cy-b) for a,b,_,_ in outlines),default=1000.)
        near=3<=distance<=24
        rank=(abs(distance-10) if near else 0,abs(w/h-2.4),y,x)
        groups[(near,int(cx//55),int(cy//55))].append((rank,(x,y,w,h)))
    queues={key:deque(v for _,v in sorted(items)) for key,items in groups.items()}
    def sweep(near):
        keys=sorted(k for k in queues if k[0]==near)
        while keys:
            for key in keys:yield queues[key].popleft()
            keys=[k for k in keys if queues[k]]
    close,far=iter(sweep(True)),iter(sweep(False))
    while True:
        batch=[]
        for it in (close,close,close,far):
            v=next(it,None)
            if v is not None:batch.append(v)
        if not batch:return
        yield from batch
