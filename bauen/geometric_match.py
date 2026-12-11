"""Rotation/scale aware PDF primitives with bidirectional local context checks.

PDF path grouping and segment direction are not symbol identity. Lines,
rectangles, quads and cubic curves are decoded to individual primitives. Every
proposal must explain distinct source AND destination primitives. No ML model.
"""
from collections import defaultdict
from dataclasses import dataclass
from math import atan2, cos, sin, hypot, floor, log, pi, isfinite

import fitz
import numpy as np

ENGINE = 'geometry-v2'
MAX_PROPOSALS = 16000
MAX_RESULTS = 500


@dataclass(frozen=True)
class Primitive:
    kind: str
    points: tuple
    color: tuple
    length: float
    x: float
    y: float
    filled: bool = False


def decode(drawings, rotation):
    out=[];seen=set()
    def add(kind, points, color):
        points=tuple((float(p.x),float(p.y)) for p in points)
        length=sum(hypot(b[0]-a[0],b[1]-a[1]) for a,b in zip(points,points[1:]))
        xs,ys=zip(*points)
        if length<.12 or (kind!='l' and max(max(xs)-min(xs),max(ys)-min(ys))>55):return
        # Duplicate PDF paint commands are a single geometric feature.
        key=(kind,tuple(round(v,3) for p in min(points,points[::-1]) for v in p),
             tuple(round(c,3) for c in color),filled)
        if key in seen:return
        seen.add(key)
        out.append(Primitive(kind,points,color,length,(min(xs)+max(xs))/2,(min(ys)+max(ys))/2,filled))
    for d in drawings:
        stroke=d.get('color') if (d.get('stroke_opacity',1) or 0)>0 else None
        fill=d.get('fill') if (d.get('fill_opacity',1) or 0)>0 else None
        filled=fill is not None and min(fill)<.96
        color=fill if filled else stroke
        if color is None or len(color)!=3 or min(color)>=.96:continue
        color=tuple(float(v) for v in color)
        chain_start=None;chain_end=None;continuous=True
        for part in d['items']:
            kind=part[0]
            if kind in ('l','c'):
                first,last=part[1]*rotation,part[-1]*rotation
                if chain_start is None:chain_start=first
                elif chain_end is not None and abs(first-chain_end)>.02:continuous=False
                chain_end=last
            else:continuous=False
            if kind=='l':add('l',[p*rotation for p in part[1:3]],color)
            elif kind=='c':
                p=[p*rotation for p in part[1:5]]
                pts=[p[0]*(1-t)**3+p[1]*(3*t*(1-t)**2)+p[2]*(3*t*t*(1-t))+p[3]*t**3 for t in np.linspace(0,1,9)]
                add('c',pts,color)
            elif kind=='re':
                r=part[1];pts=[r.tl,r.tr,r.br,r.bl,r.tl]
                for a,b in zip(pts,pts[1:]):add('l',[a*rotation,b*rotation],color)
            elif kind=='qu':
                q=part[1];pts=[q.ul,q.ur,q.lr,q.ll,q.ul]
                for a,b in zip(pts,pts[1:]):add('l',[a*rotation,b*rotation],color)
        if d.get('closePath') and continuous and chain_start is not None and abs(chain_end-chain_start)>.02:
            add('l',[chain_end,chain_start],color)
    return out


class Geometry(list):
    """Legacy strokes plus decoded primitives; reusable across saved models."""
    def __init__(self, strokes, primitives):
        super().__init__(strokes);self.primitives=primitives


def select(primitives, box, width, height):
    x,y,w,h=[float(box[k])*s for k,s in zip(('x','y','width','height'),(width,height,width,height))]
    if not all(isfinite(v) for v in (x,y,w,h)) or not (0<=x<width and 0<=y<height and w>0 and h>0 and x+w<=width+.02 and y+h<=height+.02):
        raise ValueError('Seleção fora da página.')
    if min(w,h)<2 or max(w,h)>300:return [],(x+w/2,y+h/2)
    chosen=[p for p in primitives if x<=p.x<=x+w and y<=p.y<=y+h and
            all(x-.35<=a<=x+w+.35 and y-.35<=b<=y+h+.35 for a,b in p.points)]
    colored=[p for p in chosen if max(p.color)-min(p.color)>=.20]
    if len(colored)>=3:chosen=colored
    return chosen,(x+w/2,y+h/2)


class Connections:
    """Ignore straight cable runs split into many PDF commands, not glyph bars."""
    def __init__(self, primitives, span):
        self.primitives=primitives;self.span=span;self.grid=defaultdict(list);self.curves=defaultdict(list);self.memo={}
        for i,p in enumerate(primitives):
            if p.kind=='l':
                for x,y in p.points:self.grid[(floor(x),floor(y))].append(i)
            elif p.kind=='c':
                for x,y in (p.points[0],p.points[-1]):self.curves[(floor(x),floor(y))].append(i)

    def is_wire(self, index):
        if index in self.memo:return self.memo[index]
        p=self.primitives[index]
        if p.kind!='l':return False
        # Preserve internal diameters of round devices even when a cable happens
        # to continue the same line. Both endpoints belong to curved boundaries.
        def arcs(x,y):
            return {n for gx in range(floor(x)-1,floor(x)+2)
                    for gy in range(floor(y)-1,floor(y)+2) for n in self.curves.get((gx,gy),())
                    if min(hypot(x-u,y-v) for u,v in (self.primitives[n].points[0],self.primitives[n].points[-1]))<.35}
        starts=arcs(*p.points[0]);ends=arcs(*p.points[-1])
        if starts and ends:
            arc_queue=list(starts);arc_seen=set(starts)
            while arc_queue and len(arc_seen)<32:
                n=arc_queue.pop()
                if n in ends:
                    self.memo[index]=False;return False
                q=self.primitives[n]
                for endpoint in (q.points[0],q.points[-1]):
                    for k in arcs(*endpoint)-arc_seen:arc_seen.add(k);arc_queue.append(k)
        queue=[index];seen={index};length=0
        while queue:
            i=queue.pop();a=self.primitives[i];length+=a.length
            if length>self.span:
                self.memo[index]=True
                return True
            ax,ay=a.points[0];bx,by=a.points[-1];vx,vy=bx-ax,by-ay
            for x,y in a.points:
                for gx in range(floor(x)-1,floor(x)+2):
                    for gy in range(floor(y)-1,floor(y)+2):
                        for n in self.grid.get((gx,gy),()):
                            if n in seen:continue
                            b=self.primitives[n]
                            if not _color(a.color,b.color):continue
                            if min(hypot(x-u,y-v) for u,v in b.points)>.40:continue
                            ux,uy=b.points[-1][0]-b.points[0][0],b.points[-1][1]-b.points[0][1]
                            if abs(vx*uy-vy*ux)>a.length*b.length*.025:continue
                            seen.add(n);queue.append(n)
        self.memo[index]=False
        return False


def _color(a,b):return max(abs(x-y) for x,y in zip(a,b))<=.12


def match(source, box, target, source_width, source_height, width, height, min_score=.86, region=None):
    try:
        if isinstance(min_score,bool) or not isfinite(float(min_score)) or not .65<=float(min_score)<=.99:raise ValueError()
    except (TypeError,ValueError) as exc:raise ValueError('Sensibilidade deve ficar entre 65% e 99%.') from exc
    if region is not None:
        select([],region,width,height)  # same normalized, finite bounds contract
    selected,center=select(source,box,source_width,source_height)
    span=max(float(box['width'])*source_width,float(box['height'])*source_height)*1.5
    same_sheet=target is source
    colors=set(p.color for p in selected)
    source_local=[p for p in source if any(_color(p.color,c) for c in colors)]
    source_wires=Connections(source_local,span)
    chosen_ids={id(p) for p in selected}
    selected=[p for i,p in enumerate(source_local) if id(p) in chosen_ids and not source_wires.is_wire(i)]
    report={'engine':ENGINE,'sample_primitives':len(selected),'proposals':0,'truncated':False,'context_rejected':0,'context_conflicts':[],
            'ignored_connection_primitives':len(chosen_ids)-len(selected)}
    # An isolated stroke is not sufficiently distinctive for a new detector.
    if len(selected)<3 or len(selected)>160 or sum(p.length for p in selected)<6:
        report['fallback_reason']='sample_not_distinctive';return None,report
    if not target:return [],report
    target=source_local if same_sheet else [p for p in target if any(_color(p.color,c) for c in colors)]
    target_wires=source_wires if same_sheet else Connections(target,span)
    lengths=defaultdict(list)
    for i,p in enumerate(target):lengths[(p.kind,floor(log(p.length)*10))].append(i)
    def peers(p):
        b=floor(log(p.length)*10)
        return [i for d in range(-3,4) for i in lengths.get((p.kind,b+d),())
                if .80<=target[i].length/p.length<=1.25 and p.filled==target[i].filled and _color(p.color,target[i].color)]
    # Prefer rare features and long segments. Bound expensive proposal checks.
    anchors=sorted(((peers(p),p) for p in selected),key=lambda v:(len(v[0]),-v[1].length))[:6]
    grid=defaultdict(list);step=4.
    for i,p in enumerate(target):grid[(floor(p.x/step),floor(p.y/step))].append(i)
    def nearby(x,y,r):
        for ix in range(floor((x-r)/step),floor((x+r)/step)+1):
            for iy in range(floor((y-r)/step),floor((y+r)/step)+1):
                for i in grid.get((ix,iy),()):
                    p=target[i]
                    if abs(p.x-x)<=r and abs(p.y-y)<=r:yield i
    arr=[np.array(p.points) for p in selected]
    dest=[np.array(p.points) for p in target]
    center=np.array(center)
    bounds=np.array([point for p in selected for point in p.points])
    lo=bounds.min(axis=0);hi=bounds.max(axis=0)
    selected_length=sum(p.length for p in selected)
    radius=max(1.2,min(3.,float(min(hi-lo))*.18))
    visited=set();found=[]
    required=max(.82,min(.97,float(min_score)))
    for indices,anchor in anchors:
        a0=np.array(anchor.points[0]);av=np.array(anchor.points[-1])-a0
        if np.linalg.norm(av)<.1:continue
        for i in indices:
            b=target[i];scale=b.length/anchor.length
            for reverse in (False,True):
                bp=dest[i][::-1] if reverse else dest[i]
                bv=bp[-1]-bp[0]
                if np.linalg.norm(bv)<.1:continue
                angle=atan2(bv[1],bv[0])-atan2(av[1],av[0])
                R=np.array([[cos(angle),-sin(angle)],[sin(angle),cos(angle)]])
                C=bp[0]+((center-a0)@R.T)*scale
                if not (0<=C[0]<=width and 0<=C[1]<=height):continue
                if region and not (region['x']*width<=C[0]<=(region['x']+region['width'])*width and region['y']*height<=C[1]<=(region['y']+region['height'])*height):continue
                key=(round(C[0]/.6),round(C[1]/.6),round((angle%(2*pi))*90/pi),round(scale*50))
                if key in visited:continue
                visited.add(key);report['proposals']+=1
                if report['proposals']>MAX_PROPOSALS:
                    report['truncated']=True;break
                # Each sample primitive has a unique target; reversed commands
                # and independent path grouping are explicitly allowed.
                edges=[]
                for j,p in enumerate(selected):
                    transformed=((arr[j]-center)@R.T)*scale+C
                    mid=(transformed.min(axis=0)+transformed.max(axis=0))/2
                    opts=[]
                    tolerance=max(.30,min(.8,p.length*scale*.045))
                    for n in nearby(*mid,tolerance*1.5):
                        q=target[n]
                        if q.kind!=p.kind or q.filled!=p.filled or not _color(p.color,q.color) or abs(q.length-p.length*scale)>max(.6,p.length*scale*.10):continue
                        distance=min(float(np.linalg.norm(dest[n]-transformed,axis=1).max()),float(np.linalg.norm(dest[n][::-1]-transformed,axis=1).max()))
                        if distance<=tolerance:opts.append((distance,n))
                    edges.append(sorted(opts))
                owners={};paired={}
                def assign(j,seen):
                    for _,n in edges[j]:
                        if n in seen:continue
                        seen.add(n)
                        if n not in owners or assign(owners[n],seen):
                            owners[n]=j;paired[j]=n;return True
                    return False
                for j in sorted(range(len(selected)),key=lambda j:len(edges[j])):assign(j,set())
                coverage=sum(selected[j].length for j in paired)/selected_length
                if len(paired)<3 or len(paired)/len(selected)<required or coverage<required:continue
                # Inverse transform local geometry to the sample box. Extra
                # compact features distinguish e.g. empty circle from circle+bar.
                rr=float(np.linalg.norm((hi-lo)*scale)/2)+2
                extra=0.;local=0.
                for n in nearby(*C,rr):
                    q=target[n]
                    if not any(_color(q.color,p.color) for p in selected):continue
                    points=(dest[n]-C)@R/scale+center
                    if np.all(points>=lo-.35) and np.all(points<=hi+.35) and not target_wires.is_wire(n):
                        local+=q.length
                        if n not in owners:extra+=q.length
                precision=1-extra/max(local,1e-9)
                if precision<.975:
                    report['context_rejected']+=1
                    if len(report['context_conflicts'])<500:
                        report['context_conflicts'].append({'x':float(C[0])/width,'y':float(C[1])/height})
                    continue
                error=sum(edges[j][next(k for k,(_,n) in enumerate(edges[j]) if n==paired[j])][0] for j in paired)/len(paired)
                deg=(angle*180/pi)%360
                if min(deg,360-deg)<.2:deg=0.
                exact=precision>.999 and coverage>.999 and abs(scale-1)<.003 and error<.065 and deg==0
                confidence=min(.99,.56+.31*coverage+.12*precision-.035*min(1,error))
                found.append({'x':round(float(C[0])/width,7),'y':round(float(C[1])/height,7),
                    'score':round(confidence,4),'raw_similarity':round(coverage,4),'shape':round(coverage,4),
                    'angle':round(deg,2),'scale':round(scale,4),'method':'vector' if exact else 'vector-flex',
                    'engine':ENGINE,'matched_paths':len(paired),'sample_paths':len(selected),
                    'context_precision':round(precision,4),'geometry_error_pt':round(error,4),
                    'requires_manual':not exact or len(selected)<=4})
            if report['truncated']:break
        if report['truncated']:break
    out=[]
    for m in sorted(found,key=lambda m:(m['score'],-m['geometry_error_pt']),reverse=True):
        if any(hypot((m['x']-q['x'])*width,(m['y']-q['y'])*height)<radius*min(m['scale'],q['scale']) for q in out):continue
        out.append(m)
        if len(out)>=MAX_RESULTS:report['truncated']=True;break
    if report['truncated']:
        for m in out:m['requires_manual']=True
    return out,report
