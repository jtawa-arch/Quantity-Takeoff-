"""Correspondência de geometria PDF vetorial (CAD), usando a amostra na página exibida.

PDFs podem ter /Rotate; PyMuPDF devolve paths em espaço não rotacionado.
O transform page.rotation_matrix alinha bounding boxes/pontos à imagem mostrada ao usuário.
Candidatos precisam ser revisados; uma legenda pode repetir o mesmo símbolo.
"""
from collections import defaultdict
from math import hypot, isfinite, log, floor

import fitz

MAX_VECTOR_PATHS=150000  # Exact hashing guard; tolerant engine can scan larger pages.


def _coloured(draw):
    colour=draw.get('color') or draw.get('fill')
    if colour is None or len(colour)!=3:
        return None
    # Electrical/SDAI drawings often use black and grays for every component.
    # Reject only virtually white (invisible) paint, not monochrome strokes.
    if min(colour) >= .96:
        return None
    return tuple(round(float(value)*100) for value in colour)


def _signature(draw, rotate):
    colour=_coloured(draw)
    if not colour:
        return None
    rect=draw['rect'] * rotate
    if (rect.width<.09 and rect.height<.09) or rect.width>55 or rect.height>55:
        return None
    items=[]
    for item in draw['items']:
        coords=[]
        for v in item[1:]:
            if isinstance(v,fitz.Point):
                p=v*rotate
                coords.append((round((p.x-rect.x0)*4)/4,round((p.y-rect.y0)*4)/4))
            elif isinstance(v,fitz.Rect):
                r=v*rotate
                coords.append(tuple(round(t*4)/4 for t in (r.x0-rect.x0,r.y0-rect.y0,r.x1-rect.x0,r.y1-rect.y0)))
            elif isinstance(v,(int,float,bool)):
                coords.append(v)
        items.append((item[0],tuple(coords)))
    if not items:
        return None
    return (colour,draw['type'],round(rect.width*4)/4,round(rect.height*4)/4,tuple(items))


def pdf_vector_matches(pdf_path, page_number, box, region=None, _drawings=None):
    """Return None if the sample cannot be matched as coloured vector geometry.

    Unlike matching downscaled pixels, this finds repeated subpaths of a coloured
    CAD symbol, then votes for translations that preserve their spatial layout.
    """
    with fitz.open(pdf_path) as pdf:
        if page_number<0 or page_number>=len(pdf):
            raise ValueError('Página fora do arquivo.')
        page=pdf[page_number]
        drawings=page.get_drawings() if _drawings is None else _drawings
        if not drawings or len(drawings)>MAX_VECTOR_PATHS:
            return None
        rotated=page.rotation_matrix
        W,H=page.rect.width,page.rect.height
        x=float(box['x'])*W;y=float(box['y'])*H
        width=float(box['width'])*W;height=float(box['height'])*H
        if min(width,height)<2 or max(width,height)>300:
            return None
        cx=x+width/2;cy=y+height/2
        index=defaultdict(list)
        spatial_paths=defaultdict(list)
        selected=[]
        for draw in drawings:
            key=_signature(draw,rotated)
            if key is None:
                continue
            bounds=draw['rect']*rotated
            pc=((bounds.x0+bounds.x1)/2,(bounds.y0+bounds.y1)/2)
            index[key].append(pc)
            spatial_paths[(floor(pc[0]/16),floor(pc[1]/16))].append((bounds,key,pc))
            # Exclude linework crossing the sample: only include the actual glyph.
            if (x-1.5<=bounds.x0 and y-1.5<=bounds.y0 and
                bounds.x1<=x+width+1.5 and bounds.y1<=y+height+1.5 and
                x<=pc[0]<=x+width and y<=pc[1]<=y+height):
                selected.append((pc,key))
        # Colored symbols: architectural gray paths inside the sample are context.
        coloured=[(p,k) for p,k in selected if max(k[0])-min(k[0])>=20]
        if len(coloured)>=3 or any(len(k[4])>=4 for _,k in coloured): selected=coloured
        if not selected:
            return None
        # Drop excessively common primitives, e.g. grid decorations.
        selected=[(p,k) for p,k in selected if 2<=len(index[k])<=600]
        if not selected:
            return None
        # A compound circle/polygon may be a single PDF path. A lone line is not a symbol.
        compact=len(selected)<3
        if compact and not any(len(k[4])>=4 for _,k in selected):return None
        buckets=defaultdict(list)
        for anchor_id,(origin,key) in enumerate(selected):
            for point in index[key]:
                candidate=(point[0]-origin[0]+cx,point[1]-origin[1]+cy)
                if not (0<=candidate[0]<=W and 0<=candidate[1]<=H):
                    continue
                if region:
                    if not (region['x']*W<=candidate[0]<=(region['x']+region['width'])*W and
                            region['y']*H<=candidate[1]<=(region['y']+region['height'])*H):
                        continue
                bucket=(round(candidate[0]/2),round(candidate[1]/2))
                buckets[bucket].append((anchor_id,candidate))
        # Collect neighbouring 2pt buckets; anti-aliased PDF coordinates can drift slightly.
        scored=[]
        for (bx,by),votes in buckets.items():
            related=[]
            for ix in (bx-1,bx,bx+1):
                for iy in (by-1,by,by+1):
                    related.extend(buckets.get((ix,iy),()))
            distinct={anchor_id for anchor_id,_ in related}
            count=len(distinct)
            fraction=count/len(selected)
            if count < (len(selected) if compact else 3) or fraction < (1.0 if compact else .57):
                continue
            pts=[point for _,point in related]
            mx=sum(q[0] for q in pts)/len(pts)
            my=sum(q[1] for q in pts)/len(pts)
            if compact:
                # A bare circle must not match a circle containing a different glyph.
                tx=mx-width/2;ty=my-height/2
                peers=[]
                for gx in range(floor(tx/16),floor((tx+width)/16)+1):
                    for gy in range(floor(ty/16),floor((ty+height)/16)+1):
                        for bounds,key,pc in spatial_paths.get((gx,gy),()):
                            if key[0] not in {k[0] for _,k in selected}:continue
                            if (tx<=pc[0]<=tx+width and ty<=pc[1]<=ty+height and
                                bounds.x0>=tx-1.5 and bounds.y0>=ty-1.5 and
                                bounds.x1<=tx+width+1.5 and bounds.y1<=ty+height+1.5):peers.append(key)
                if Counter(peers)!=Counter(k for _,k in selected):continue
            scored.append({'x':round(mx/W,7),'y':round(my/H,7),
                           'score':round(min(.99,.66+.33*fraction),4),
                           'raw_similarity':round(fraction,4),'shape':round(fraction,4),
                           'angle':0,'scale':1.0,'method':'vector-compact' if compact else 'vector',
                           'requires_manual':len(selected)==1,'matched_paths':count,'sample_paths':len(selected)})
        scored.sort(key=lambda v:(v['matched_paths'],v['score']),reverse=True)
        accepted=[]
        distance=max(5,min(width,height)*.50)
        for candidate in scored:
            if any(hypot((candidate['x']-prior['x'])*W,(candidate['y']-prior['y'])*H)<distance for prior in accepted):
                continue
            accepted.append(candidate)
            if len(accepted)>=500:
                break
        return accepted

# --- v0.4.2: correspondência tolerante, sempre conferida contra o conjunto ---
# A assinatura estrita permanece como primeiro detector. O segundo detector
# tolera pequenas mudanças de geometria/cor/escala (CAD reexportado, layers etc.).
# Ele não se baseia em cor ou localização apenas: exige um conjunto coerente de
# traços na mesma posição relativa para minimizar resultados espúrios.
from collections import Counter
from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class _Stroke:
    x: float
    y: float
    w: float
    h: float
    color: tuple
    kind: tuple
    shape: tuple


def _stroke(draw, rotate):
    colour = draw.get('color') or draw.get('fill')
    if not colour or len(colour) != 3 or min(colour) >= .96:
        return None
    rect = draw['rect'] * rotate
    if (rect.width < .09 and rect.height < .09) or rect.width > 55 or rect.height > 55:
        return None
    # Preserva as primitivas; não exige as coordenadas exatas do PDF anterior.
    codes = tuple(part[0] for part in draw['items'])
    if not codes or len(codes) > 28:
        return None
    shape = []
    for part in draw['items']:
        points = []
        for v in part[1:]:
            if isinstance(v, fitz.Point):
                p = v * rotate
                points.append(((p.x-rect.x0)/max(.3,rect.width), (p.y-rect.y0)/max(.3,rect.height)))
            elif isinstance(v, fitz.Rect):
                b = v * rotate
                points.extend([((b.x0-rect.x0)/max(.3,rect.width),(b.y0-rect.y0)/max(.3,rect.height)),
                               ((b.x1-rect.x0)/max(.3,rect.width),(b.y1-rect.y0)/max(.3,rect.height))])
        shape.append(tuple(points))
    return _Stroke((rect.x0+rect.x1)/2,(rect.y0+rect.y1)/2,rect.width,rect.height,
                   tuple(float(c) for c in colour),(draw['type'],codes),tuple(shape))


def _stroke_similar(a, b, scale=1., relaxed=True):
    if a.kind != b.kind:
        return False
    if max(abs(x-y) for x,y in zip(a.color,b.color)) > (.12 if relaxed else .04):
        return False
    eps=.70 if relaxed else .28
    if abs(a.w*scale-b.w)>max(eps,a.w*scale*(.14 if relaxed else .05)):
        return False
    if abs(a.h*scale-b.h)>max(eps,a.h*scale*(.14 if relaxed else .05)):
        return False
    # Traços pequenos são pontas e curvas: sua forma importa mais que o centro.
    # Requer a ordem e disposição relativa dos pontos de controle Bézier.
    for s1,s2 in zip(a.shape,b.shape):
        if len(s1)!=len(s2):return False
        if s1 and max(max(abs(u-v) for u,v in zip(p,q)) for p,q in zip(s1,s2)) > (.27 if relaxed else .14):
            return False
    return True


def _selected_strokes(strokes, x, y, width, height):
    cx=x+width/2;cy=y+height/2
    selected=[]
    for s in strokes:
        if (x-1.1 <= s.x-s.w/2 and y-1.1 <= s.y-s.h/2 and
            s.x+s.w/2 <= x+width+1.1 and s.y+s.h/2 <= y+height+1.1 and
            x<=s.x<=x+width and y<=s.y<=y+height):
            selected.append(s)
    chromatic=[s for s in selected if max(s.color)-min(s.color)>=.20]
    use_colour=len(chromatic)>=3 or any(len(s.kind[1])>=4 for s in chromatic)
    return (chromatic if use_colour else selected),cx,cy


def _flexible_matches(strokes, selected, cx, cy, W, H, region=None, min_score=.86):
    if len(selected)<3:
        return []
    # CAD PDFs have tens of thousands of repeated one-line paths. Index by
    # drawing commands AND coarse stroke dimensions, not only by commands.
    # This works with huge electrical floor plans, without truncating pages.
    def szbin(value):
        return floor(log(max(.12,value))*5)
    groups=defaultdict(list)
    for s in strokes:
        groups[(s.kind, szbin(s.w), szbin(s.h))].append(s)
    def candidates(a):
        x,y=szbin(a.w),szbin(a.h)
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                yield from groups.get((a.kind,x+dx,y+dy),())
    # Choose anchors with rarer dimensions (not arbitrary tiny decorations).
    def population(a):
        x,y=szbin(a.w),szbin(a.h)
        return sum(len(groups.get((a.kind,x+dx,y+dy),())) for dx in (-1,0,1) for dy in (-1,0,1))
    anchors=sorted(selected,key=lambda s:(population(s), -max(s.w,s.h)))[:min(16,len(selected))]
    votes=defaultdict(set)
    scale_bins=(1.0,.92,1.08)
    for anchor_idx,a in enumerate(anchors):
        others=candidates(a)
        for b in others:
            if not _stroke_similar(a,b,relaxed=True):
                continue
            # Estimate any CAD symbol scale from informative segments. Leave
            # near-unit strokes at exactly 1x to avoid overfitting tiny arcs.
            possible=[1.0]
            if a.w>2.5 and a.h>2.5:
                ratio=(b.w/a.w+b.h/a.h)/2
                if .84<=ratio<=1.16:
                    possible=[min(scale_bins,key=lambda n:abs(n-ratio))]
            for scale in possible:
                if not _stroke_similar(a,b,scale=scale):continue
                px=b.x-(a.x-cx)*scale
                py=b.y-(a.y-cy)*scale
                if not (0<=px<=W and 0<=py<=H):continue
                if region and not (region['x']*W<=px<=(region['x']+region['width'])*W and
                                   region['y']*H<=py<=(region['y']+region['height'])*H):continue
                cell=(round(px/2.4),round(py/2.4),scale)
                votes[cell].add(anchor_idx)
    if not votes:
        return []
    # Sparse spatial index accelerates geometric cross-check against all sample
    # paths. Matches require multiple distinct strokes, not merely one blue line.
    spatial=defaultdict(list)
    step=3.5
    for s in strokes:spatial[(int(s.x//step),int(s.y//step))].append(s)
    def nearby(x,y,r=2.8):
        n=int(ceil(r/step))
        ix=int(x//step);iy=int(y//step)
        for dx in range(-n,n+1):
            for dy in range(-n,n+1):
                for s in spatial.get((ix+dx,iy+dy),()):
                    if abs(s.x-x)<=r and abs(s.y-y)<=r:
                        yield s
    proposed=[]
    for (ix,iy,scale),v in votes.items():
        if len(v)<2:continue
        neighborhood=set(v)
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                neighborhood.update(votes.get((ix+dx,iy+dy,scale),()))
        if len(neighborhood)<3:continue
        px=ix*2.4;py=iy*2.4
        matched=0
        used=set()
        for a in selected:
            tx=px+(a.x-cx)*scale;ty=py+(a.y-cy)*scale
            options=[s for s in nearby(tx,ty) if id(s) not in used and _stroke_similar(a,s,scale=scale)]
            if options:
                nearest=min(options,key=lambda s:(s.x-tx)**2+(s.y-ty)**2)
                used.add(id(nearest))
                matched+=1
        fraction=matched/len(selected)
        # Some CAD symbol strokes overlap background drawing in other places;
        # retain lower-confidence candidates for human inspection only.
        required=max(.62,min(.80,float(min_score)-.13))
        if matched<max(3,ceil(len(selected)*required)):
            continue
        confidence=min(.97,.57+.38*fraction)
        proposed.append({'x':round(px/W,7),'y':round(py/H,7),
                         'score':round(confidence,4),'raw_similarity':round(fraction,4),
                         'shape':round(fraction,4),'angle':0,'scale':scale,
                         'method':'vector-flex','matched_paths':matched,'sample_paths':len(selected)})
    proposed.sort(key=lambda m:(m['matched_paths'],m['score']),reverse=True)
    out=[]
    min_dist=max(4.0,min(W,H)*.001)
    for m in proposed:
        if any(hypot((m['x']-q['x'])*W,(m['y']-q['y'])*H)<min_dist for q in out):continue
        out.append(m)
        if len(out)>=500:break
    return out


# Preserve the original exact-match branch for existing verified projects.
_pdf_vector_matches_exact = pdf_vector_matches


def pdf_vector_matches(pdf_path, page_number, box, region=None, min_score=.86):
    """Combines exact and tolerant PDF vector matching. Results are candidates.

    Small glyphs can be drawn with subtly different coordinates. The original
    exact hashing remains useful for reliable anchors, while a cross-checked
    tolerant pass improves recall. Neither pass learns or invents counts.
    """
    exact=None
    with fitz.open(pdf_path) as pdf:
        if type(page_number)!=int or not 0<=page_number<len(pdf):raise ValueError('Página fora do arquivo.')
        page=pdf[page_number]
        W,H=page.rect.width,page.rect.height
        try:
            x,y,width,height=(float(box[k])*size for k,size in
                              (('x',W),('y',H),('width',W),('height',H)))
        except (KeyError,TypeError,ValueError) as exc:
            raise ValueError('Área de seleção inválida.') from exc
        if not (all(isfinite(v) for v in (x,y,width,height)) and 0<=x<W and 0<=y<H and width>0 and height>0 and x+width<=W+.02 and y+height<=H+.02):
            raise ValueError('Seleção fora da página.')
        if min(width,height)<2 or max(width,height)>300:
            return exact
        drawings=page.get_drawings()
        from .geometric_match import decode, match
        primitives=decode(drawings,page.rotation_matrix)
        geometric,report=match(primitives,box,primitives,W,H,W,H,min_score,region)
        if geometric is not None:
            return VectorResults(geometric,report)
        if not drawings:
            return exact
        # The strict matcher is useful for small/medium sheets, but re-reading
        # 120k paths doubles memory and stalls the computer unnecessarily.
        if len(drawings)<=MAX_VECTOR_PATHS:
            exact=_pdf_vector_matches_exact(pdf_path,page_number,box,region,_drawings=drawings)
        # Large PDFs are *not* an error. The exact branch may be skipped for
        # memory reasons; keep the tolerant vector engine enabled.
        strokes=[s for draw in drawings if (s:=_stroke(draw,page.rotation_matrix))]
        selected,cx,cy=_selected_strokes(strokes,x,y,width,height)
        flexible=_flexible_matches(strokes,selected,cx,cy,W,H,region,min_score)
        # Monochrome electrical symbols can overlap architectural geometry.
        # Never count their exact matches as confirmed without review.
        mono=bool(selected) and all(max(t.color)-min(t.color)<.055 for t in selected)
    if mono:
        for candidate in exact or []:
            candidate['method']='vector-mono'
    combined=list(exact or [])
    # Keep the proven exact result in case both engines find the same location.
    dist=max(4,min(width,height)*.48)
    for m in flexible:
        if not any(hypot((m['x']-q['x'])*W,(m['y']-q['y'])*H)<dist for q in combined):
            combined.append(m)
    combined.sort(key=lambda m:m['score'],reverse=True)
    return VectorResults(combined if combined else exact or [],report)


def pdf_vector_matches_between(reference_path, reference_page, reference_box,
                               target_path, target_page, min_score=.86, region=None):
    """Transfer a *user-taught* vector symbol within a project.

    Cross-file geometric matching is best-effort; this is not a general object
    detector. Every transferred occurrence should be manually reviewed.
    """
    return pdf_match_geometries(pdf_vector_geometry(reference_path,reference_page),
        reference_box,pdf_vector_geometry(target_path,target_page),min_score,region)


def pdf_vector_geometry(pdf_path, page_number):
    """One vector decode reusable by multiple learned models of a drawing."""
    with fitz.open(pdf_path) as doc:
        if not 0<=page_number<len(doc):
            raise ValueError('Página inexistente.')
        page=doc[page_number]
        from .geometric_match import decode, Geometry
        drawings=page.get_drawings()
        return (Geometry([s for d in drawings if (s:=_stroke(d,page.rotation_matrix))],
                         decode(drawings,page.rotation_matrix)),page.rect.width,page.rect.height)


def pdf_match_geometries(reference_geometry, reference_box, target_geometry,
                         min_score=.86, region=None):
    """Reuse decoded vector sheets for bulk recognition of distinct classes."""
    source,W,H=reference_geometry
    try:
        x=float(reference_box['x'])*W;y=float(reference_box['y'])*H
        w=float(reference_box['width'])*W;h=float(reference_box['height'])*H
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError('Retângulo de amostra inválido.') from exc
    if not (0<=x<W and 0<=y<H and w>0 and h>0 and x+w<=W+.02 and y+h<=H+.02):
        raise ValueError('Amostra fora da página.')
    if min(w,h)<2 or max(w,h)>300:return []
    selected,cx,cy=_selected_strokes(source,x,y,w,h)
    targets,TW,TH=target_geometry
    from .geometric_match import match
    found,report=match(getattr(source,'primitives',[]),reference_box,
        getattr(targets,'primitives',[]),W,H,TW,TH,min_score,region)
    if found is None:found=_flexible_matches(targets,selected,cx,cy,TW,TH,region,min_score)
    for match in found:match['method']='vector-template'
    return VectorResults(found,report)


class VectorResults(list):
    def __init__(self, values, diagnostics):
        super().__init__(values);self.diagnostics=diagnostics
