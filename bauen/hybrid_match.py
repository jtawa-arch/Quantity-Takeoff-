"""Hybrid PDF matching: independent vector + raster evidence, conservative fusion.

No neural network is claimed: this is deterministic matching for *taught symbols*.
Novel or visually unrelated drafting standards still need labeled examples.
"""
from __future__ import annotations
from .tasks import progress

import math
from pathlib import Path
import cv2

from .importers import pdf_template_matches
from .vector_match import pdf_vector_matches, pdf_match_geometries


def merge_evidence(vector, raster, page_width, page_height, bbox, *, chromatic_sample=False):
    """Fuse detection hypotheses in PDF points, preserving evidence provenance.

    Keep high-confidence vector anchors, attach raster support to matching centers.
    Do not count a match twice. Restrict suppression radius to avoid losing adjacent
    devices (e.g. multiple ceiling fixtures along the same run).
    """
    w=float(bbox['width'])*page_width
    h=float(bbox['height'])*page_height
    # Small symbols require tighter NMS than the old global 5pt tolerance.
    radius=max(2.4, min(6.0, min(w,h)*.44))
    gathered=[]
    for method,records in [('vector',vector or []),('raster',raster or [])]:
        for record in records:
            if not isinstance(record,dict):continue
            px=float(record['x'])*page_width;py=float(record['y'])*page_height
            if not (math.isfinite(px) and math.isfinite(py)):continue
            if not (0 <= px <= page_width and 0 <= py <= page_height):continue
            m=dict(record)
            m['evidence']=[method]
            m['method']=record.get('method',method)
            gathered.append(m)
    gathered.sort(key=lambda r:(r['score'],r['evidence']==['vector']),reverse=True)
    out=[]
    for item in gathered:
        near=next((m for m in out if math.hypot((m['x']-item['x'])*page_width,
                        (m['y']-item['y'])*page_height)<=radius),None)
        if near is None:
            out.append(item)
        else:
            for key in ('engine','context_precision','geometry_error_pt','matched_paths','sample_paths'):
                if key in item and key not in near:near[key]=item[key]
            near['requires_manual']=near.get('requires_manual',False) or item.get('requires_manual',False)
            sources=set(near['evidence'])|set(item['evidence'])
            near['evidence']=sorted(sources)
            if item['score']>near['score']:
                for attr in ('score','raw_similarity','shape','angle','scale'):
                    if attr in item:near[attr]=item[attr]
            if len(sources)>1:
                near['method']='hybrid'
                # The score is NOT a calibrated probability: never claim that it is.
                near['score']=round(max(float(near['score']),float(item['score'])),4)
    # Agreement is not sufficient for gray/black linework: a legend or wall can
    # agree just as strongly. Missing sample-color evidence is conservative.
    for m in out:
        m['sample_chromatic']=bool(chromatic_sample)
        hybrid_exact=len(m['evidence'])==2 and m['score']>=.92
        raster_exact=(m['evidence']==['raster'] and m['score']>=.96 and m.get('shape',0)>=.90)
        m['review_reason']=('monochromatic_sample' if not chromatic_sample else
                            'manual_evidence' if m.get('requires_manual',False) else
                            'insufficient_evidence' if not (hybrid_exact or raster_exact) else None)
        m['review_required']=m['review_reason'] is not None
    return sorted(out,key=lambda a:a['score'],reverse=True)


def _chromatic_symbol(preview_path,box):
    """Only highly distinctive *colored* and very exact raster matches can auto-confirm.

    Black and gray symbols (common in electrical drawings) always need review,
    because architectural elements often share the same linework.
    """
    page=cv2.imread(str(preview_path),cv2.IMREAD_COLOR)
    if page is None:return False
    H,W=page.shape[:2]
    x0=max(0,round(float(box['x'])*W));y0=max(0,round(float(box['y'])*H))
    x1=min(W,round((float(box['x'])+float(box['width']))*W))
    y1=min(H,round((float(box['y'])+float(box['height']))*H))
    sample=page[y0:y1,x0:x1]
    if not sample.size:return False
    low=sample.min(axis=2).astype('int16'); high=sample.max(axis=2).astype('int16')
    chroma=(high-low)>65
    return int(chroma.sum())>=max(8,round(sample.shape[0]*sample.shape[1]*.025))


def filter_vector_conflicts(vectors,rasters,width,height,box):
    progress(88,'Cruzando evidências e eliminando repetições…')
    vector_report=getattr(vectors,'diagnostics',{})
    conflicts=vector_report.get('context_conflicts',[])
    # Raster correlation must not reintroduce a glyph contradicted by complete
    # vector geometry (same outline, different internal marks). Bitmap-only
    # symbols have no such vector contradiction and remain independent.
    conflict_radius=max(1.2,min(3.,min(float(box['width'])*width,float(box['height'])*height)*.18))
    def near(a,b):return math.hypot((a['x']-b['x'])*width,(a['y']-b['y'])*height)<=conflict_radius
    before=len(rasters)
    rasters=[r for r in rasters if not (any(near(r,c) for c in conflicts) and not any(near(r,v) for v in vectors))]
    return rasters,before-len(rasters)


def find_hybrid_matches(pdf_path,page_number,preview_path,box,min_score=.86,region=None,
                        *,use_vector=True,use_raster=True):
    """Run both *independent* engines; a successful vector pass never disables raster.

    An engine failing on unsupported geometry does not erase the other's valid
    candidates. Bad user input still raises ValueError and must be corrected.
    """
    import fitz
    with fitz.open(pdf_path) as pdf:
        page=pdf[page_number]
        width,height=page.rect.width,page.rect.height
    vectors=[];rasters=[];warnings=[]
    progress(15,'Comparando os traços do símbolo…')
    if use_vector:
        try:
            vectors=pdf_vector_matches(pdf_path,page_number,box,region,min_score)
            if vectors is None:vectors=[]
        except (RuntimeError,MemoryError) as exc:
            warnings.append('Vetorial indisponível: '+str(exc)[:150])
    progress(60,'Conferindo a imagem e as rotações…')
    if use_raster:
        try:
            rasters=pdf_template_matches(preview_path,box,min_score,region)
        except ValueError as exc:
            # A small preview sample must not abort successful vector geometry.
            if any(s in str(exc) for s in ('muito pequena','quase vazia','grande demais')):
                warnings.append(str(exc))
            else:raise
        except (cv2.error, MemoryError) as exc:
            warnings.append('Reconhecimento de imagem indisponível: '+str(exc)[:150])
    detail_report={}
    if use_raster:
        preview=cv2.imread(str(preview_path),cv2.IMREAD_COLOR)
        if preview is not None and min(box['width']*preview.shape[1],box['height']*preview.shape[0])<20:
            try:
                from .detail_match import detail_matches
                detailed,detail_report=detail_matches(pdf_path,page_number,box,min_score,region)
                rasters=list(rasters)+detailed
                if detail_report.get('skipped') or detail_report.get('truncated'):
                    warnings.append('Busca detalhada limitada; restrinja a região e repita.')
            except (RuntimeError,MemoryError,cv2.error,ValueError) as exc:
                warnings.append('Busca detalhada indisponível: '+str(exc)[:150])
    vector_report=getattr(vectors,'diagnostics',{})
    rasters,suppressed=filter_vector_conflicts(vectors,rasters,width,height,box)
    chromatic=_chromatic_symbol(preview_path,box)
    fused=merge_evidence(vectors,rasters,width,height,box,chromatic_sample=chromatic)
    if vector_report.get('truncated'):warnings.append('Busca vetorial atingiu o limite de candidatos; restrinja a região e repita.')
    return fused, {'engine_version':'geometry-v3-detail','detail':detail_report,'geometry':vector_report,'raster_context_suppressed':suppressed,'vector':len(vectors),'raster':len(rasters),'merged':len(fused),
                   'both':sum('hybrid'==m['method'] for m in fused),
                   'sample_chromatic':chromatic,
                   'confirmation_policy':'chromatic-evidence-v1', 'warnings':warnings}


def match_saved_symbol(reference_geometry,reference_box,target_geometry,
                       reference_image,target_image,min_score=.86):
    """Run vector and raster on saved models from different PDF files."""
    from .importers import pdf_template_matches_between
    vectors=pdf_match_geometries(reference_geometry,reference_box,target_geometry,
                                min_score=min_score)
    raster=pdf_template_matches_between(reference_image,reference_box,target_image,
                                        min_score=min_score,
                                        source_dimensions=reference_geometry[1:],
                                        target_dimensions=target_geometry[1:])
    # Normalized source rectangles need physical dimensions when target page
    # size differs; otherwise two nearby devices may be merged accidentally.
    physical_box=dict(reference_box,width=reference_box['width']*reference_geometry[1]/target_geometry[1],
                      height=reference_box['height']*reference_geometry[2]/target_geometry[2])
    raster,_=filter_vector_conflicts(vectors,raster,target_geometry[1],target_geometry[2],physical_box)
    fused=merge_evidence(vectors,raster,target_geometry[1],target_geometry[2],physical_box)
    for m in fused:
        m['review_required']=True  # Cross-file matching always needs review.
        m['review_reason']='saved_symbol'
    return fused
