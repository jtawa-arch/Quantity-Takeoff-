"""Read monoline CAD lettering from paths. Measurements use the local M as a ruler."""
from collections import defaultdict
from itertools import product, combinations
from math import floor, hypot
import fitz

# Normalized centreline outlines for three common single-stroke CAD numerals.
DIGITS = {
    '1': [(0,.2),(.12,.14),(.25,0),(.25,1)],
    '2': [(0,.24),(0,.18),(.05,.09),(.12,.04),(.2,0),(.37,0),(.48,.04),(.54,.1),(.6,.18),(.6,.29),(.54,.4),(.44,.53),(0,1),(.66,1)],
    '3': [(.08,0),(.61,0),(.3,.39),(.47,.39),(.54,.46),(.61,.49),(.66,.63),(.66,.72),(.61,.87),(.52,.96),(.37,1),(.24,1),(.09,.96),(.05,.91),(0,.8)]
}


def rounded_symbols(arcs, height):
    """Recover square geometry from four distinct corners at any orientation."""
    for a,b in combinations(arcs,2):
        dx,dy=b[0]-a[0],b[1]-a[1]
        side=hypot(dx,dy)
        if not .65*height<side<2*height:
            continue
        for sign in (-1,1):
            ox,oy=-dy*sign,dx*sign
            def corner(x,y):
                return [q for q in arcs if hypot(q[0]-x,q[1]-y)<.09*height]
            c,d=corner(a[0]+ox,a[1]+oy),corner(b[0]+ox,b[1]+oy)
            if len(c)!=1 or len(d)!=1:
                continue
            corners=[a,b,c[0],d[0]]
            sizes=[r.width+r.height for _,_,r in corners]
            if max(sizes)>1.20*min(sizes):
                continue
            left=min(r.x0 for _,_,r in corners)
            right=max(r.x1 for _,_,r in corners)
            top=min(r.y0 for _,_,r in corners)
            bottom=max(r.y1 for _,_,r in corners)
            yield (left+right)/2,(top+bottom)/2,side+sum(sizes)/8


def read_strokes(paths,page):
    grid=defaultdict(list)
    anchors=[]
    for d in paths:
        items=d['items']
        if not items or len(items)>16 or items[0][0] not in ('l','c'):
            continue
        box=fitz.Rect(d['rect'])
        if not .5<=max(box.width,box.height)<=20:
            continue
        ink=d.get('color')
        if not ink or min(ink)>.94:
            continue
        kind=''.join(i[0] for i in items)
        if kind not in ('c','l','llll','lll','l'*13,'l'*14):
            continue
        x,y=(box.x0+box.x1)/2,(box.y0+box.y1)/2
        pts=[items[0][1],*[i[-1] for i in items]]
        record=(kind,pts,x,y,box)
        grid[ink,floor(x/24),floor(y/24)].append(record)
        if kind=='llll':
            anchors.append((record,ink))
    words=[]
    shapes={}
    for (_,m,x,y,_),ink in anchors:
        origin=m[1]
        dx,dy=m[0][0]-origin[0],m[0][1]-origin[1]
        h=hypot(dx,dy)
        if not 2<=h<=12:
            continue
        vx,vy=dx/h,dy/h
        ux,uy=vy,-vx
        if (m[3][0]-origin[0])*ux+(m[3][1]-origin[1])*uy<0:
            ux,uy=-ux,-uy
        def local(pt):
            a,b=(pt[0]-origin[0])/h,(pt[1]-origin[1])/h
            return a*ux+b*uy,a*vx+b*vy
        def near(a,b,tol=.12):
            return hypot(a[0]-b[0],a[1]-b[1])<tol
        if not all(near(local(pt),ref) for pt,ref in zip(m,[(0,1),(0,0),(.38,1),(.76,0),(.76,1)])):
            continue
        region=[r for i,j in product(range(-2,3),repeat=2) for r in grid.get((ink,floor(x/24)+i,floor(y/24)+j),())
                if hypot(r[2]-x,r[3]-y)<4.6*h]
        stem=bar=False
        digits=[]
        arcs=[]
        trailing=False
        for kind,pts,cx,cy,box in region:
            coords=[local(pt) for pt in pts]
            if kind=='c' and .12*h<min(box.width,box.height)<=max(box.width,box.height)<.5*h:
                arcs.append((cx,cy,box))
            if kind=='l':
                a,b=coords
                def line(p,q):
                    return near(a,p) and near(b,q) or near(a,q) and near(b,p)
                stem |= line((-.55,0),(-.55,1))
                bar |= line((-.9,0),(-.23,0))
            lx,ly=local((cx,cy))
            if 2.10<lx<2.85 and .10<ly<.9 and max(box.width,box.height)>.5*h:
                trailing=True
            if 1.0<lx<2.05:
                off=min(q[0] for q in coords)
                if not 1.03<off<1.42:
                    continue
                for digit,template in DIGITS.items():
                    if len(template)==len(coords) and all(near((a-off,b),ref,.13) for (a,b),ref in zip(coords,template)):
                        digits.append(digit)
        if not stem or not bar or len(digits)!=1 or trailing:
            continue
        def normalized(cx,cy):
            pos=fitz.Point(cx,cy)*page.rotation_matrix
            return pos.x/page.rect.width,pos.y/page.rect.height
        px,py=normalized(x,y)
        words.append(dict(text='TM'+digits[0],x=px,y=py,w=3*h,h=h,origin='CAD vetorial'))
        for cx,cy,diameter in rounded_symbols(arcs,h):
            sx,sy=normalized(cx,cy)
            key=(ink,round(cx,2),round(cy,2))
            size=round(diameter)
            shapes[key]=dict(x=sx,y=sy,w=diameter,h=diameter,signature=('Símbolo CAD arredondado',size,size,ink))
    # Nested outlines of one device can differ by a fraction of a point.
    # Prefer the outer boundary; retain nearby devices with distinct centres.
    distinct=[]
    for s in sorted(shapes.values(),key=lambda s:-s['w']):
        if not any(s['signature'][-1]==q['signature'][-1] and
                   hypot((s['x']-q['x'])*page.rect.width,(s['y']-q['y'])*page.rect.height)
                   <=min(.45,s['w']*.075) for q in distinct):
            distinct.append(s)
    return words,distinct
