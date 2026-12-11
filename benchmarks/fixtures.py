"""Synthetic engineering fixture; expected placements are defined before detection."""
import math
import fitz

BLUE=(0,.1,.9)


def glyph(page, x, y, angle=0, scale=1, grouped=False, reverse=False, mirror=False, extra=False):
    # Asymmetric device: rectangle, internal L, diagonal arm. Mirror is distinct.
    lines=[((-8,-6),(8,-6)),((8,-6),(8,6)),((8,6),(-8,6)),((-8,6),(-8,-6)),
           ((-4,-3),(-4,3)),((-4,3),(3,3)),((3,3),(6,0))]
    c=math.cos(math.radians(angle));s=math.sin(math.radians(angle))
    def point(p):
        a,b=p;a=-a if mirror else a
        return (x+scale*(a*c-b*s),y+scale*(a*s+b*c))
    shape=page.new_shape()
    for a,b in lines:
        if reverse:a,b=b,a
        shape.draw_line(point(a),point(b))
        if not grouped:shape.finish(color=BLUE,width=.6,closePath=False)
    if grouped:shape.finish(color=BLUE,width=.6,closePath=False)
    shape.commit()
    if extra:page.draw_line(point((0,-4)),point((0,1)),color=BLUE,width=.6)


def fixture(path):
    placements=[(45,50,0,1),(100,50,90,1),(155,50,180,1),(210,50,270,1),
                (270,50,37,1),(45,130,13,1.18),(105,130,225,.86),(165,130,0,1)]
    with fitz.open() as doc:
        page=doc.new_page(width=360,height=250)
        for i,(x,y,a,s) in enumerate(placements):glyph(page,x,y,a,s,grouped=i%2==1,reverse=i%3==0)
        glyph(page,250,130,mirror=True);glyph(page,310,130,extra=True)
        # Partial symbol, same color; background long line crossing a true one.
        page.draw_rect(fitz.Rect(35,194,51,206),color=BLUE,width=.6)
        page.draw_line((4,50),(345,50),color=(.8,.8,.8),width=.2)
        doc.save(path)
    return placements

