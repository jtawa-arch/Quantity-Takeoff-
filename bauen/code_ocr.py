"""Local short-code OCR: isolate CAD lettering before recognition.

Model weights are shipped by the pinned RapidOCR wheel; no image is sent out.
A positive reading is a hypothesis until a separate symbol is associated.
"""
from .tasks import progress
from .ocr_priority import prioritized_windows
from collections import Counter
from functools import lru_cache
from math import ceil
import threading

import cv2
import fitz
import numpy as np

from .text_validation import code_for, _native_labels, deduplicate_labels, valid_region

LOCK=threading.RLock()
MAX_TILES=80
MAX_READINGS=4800


@lru_cache(maxsize=1)
def engine():
    from rapidocr import RapidOCR
    return RapidOCR(params={'EngineConfig.onnxruntime.intra_op_num_threads':2,
                            'EngineConfig.onnxruntime.inter_op_num_threads':1})


def color_mask(rgb, color='magenta'):
    r,g,b=[rgb[:,:,i].astype('int16') for i in range(3)]
    if color=='magenta':return np.uint8((r>130)&(b>95)&(g<185)&(r>g+30)&(b>g+30))*255
    gray=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
    return np.uint8(gray<175)*255


def windows(mask, scale):
    """Group a text line horizontally; split the icon from a stacked code."""
    grouped=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((1,max(3,round(scale*3.1))),np.uint8))
    contours,_=cv2.findContours(grouped,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    for c in contours:
        x,y,w,h=cv2.boundingRect(c);wp,hp=w/scale,h/scale
        if not (4<wp<45 and 2<hp<24 and .60<w/h<8):continue
        if w/h>=1.5:yield x,y,w,h
        # A symbol touching the text can be a single connected component. Read
        # the two ends separately rather than asking OCR to read the whole icon.
        if .6<w/h<1.7 and hp>=6:
            band=round(h*.43)
            yield x,y,w,band
            yield x,y+h-band,w,band


def find_outlines(mask,scale):
    result=[]
    # Preserve the original contour and also bridge gaps painted by crossing
    # cables. Independent passes avoid losing thin outlines after repair.
    for size in (1,max(3,round(scale*.8)),max(5,round(scale*1.7))):
        ink=mask if size==1 else cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((size,size),np.uint8))
        contours,_=cv2.findContours(ink,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            x,y,w,h=cv2.boundingRect(contour);area=cv2.contourArea(contour)
            if not (3<w/scale<24 and 3<h/scale<24 and .68<w/h<1.48 and area/(w*h)>.80):continue
            rect=cv2.approxPolyDP(contour,.025*cv2.arcLength(contour,True),True)
            if len(rect)<4:continue
            center=((x+w/2)/scale,(y+h/2)/scale)
            if any((center[0]-a)**2+(center[1]-b)**2<4 for a,b,_,_ in result):continue
            result.append((*center,w/scale,h/scale))
    return result


def read_codes(path,page_number,rules,region=None,color='magenta'):
    region=valid_region(region or dict(x=0,y=0,width=1,height=1))
    labels=[];symbols=[];warnings=[];reads=0;seen=set(); limited_tiles=0
    with fitz.open(path) as doc:
        if type(page_number)!=int or not 0<=page_number<len(doc):raise ValueError('Página inválida.')
        page=doc[page_number];W,H=page.rect.width,page.rect.height
        labels=_native_labels(page,rules,region)
        left,top=region['x']*W,region['y']*H
        right,bottom=left+region['width']*W,top+region['height']*H
        step=430.;scale=6.;nx=ceil((right-left)/step);ny=ceil((bottom-top)/step)
        while nx*ny>MAX_TILES and step<700:
            step+=30;nx=ceil((right-left)/step);ny=ceil((bottom-top)/step)
        if nx*ny>MAX_TILES:raise ValueError('Área grande demais para leitura de códigos. Restrinja a área visível.')
        try:ocr=engine()
        except (ImportError,OSError,RuntimeError) as exc:
            warnings.append('Leitor local de códigos indisponível. Execute INSTALAR.bat nesta versão. '+str(exc)[:80])
            ocr=None
        for iy in range(ny):
            for ix in range(nx):
                progress(8+int(78*(iy*nx+ix)/(nx*ny)),f'Lendo região {iy*nx+ix+1} de {nx*ny}…')
                x0=max(left,left+ix*step-22);y0=max(top,top+iy*step-22)
                x1=min(right,left+(ix+1)*step+22);y1=min(bottom,top+(iy+1)*step+22)
                pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=fitz.Rect(x0,y0,x1,y1),alpha=False)
                rgb=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
                mask=color_mask(rgb,color)
                if np.count_nonzero(mask)<40:continue
                # Independent outline evidence (holes in the colored ink), not
                # the TM lettering itself. Squares/rounded rectangles supported.
                tile_outlines=find_outlines(mask,scale)
                for x,y,w,h in tile_outlines:
                    symbols.append(dict(x=(pix.x/scale+x)/W,y=(pix.y/scale+y)/H,
                                        width_pt=w,height_pt=h,method='closed-outline'))
                if ocr is None:continue
                tile_reads=0
                tile_budget=max(30,MAX_READINGS//(2*nx*ny))
                for turn in (0,1):
                    tile_reads=0
                    ink=np.rot90(mask,turn).copy() if turn else mask
                    for x,y,w,h in prioritized_windows(windows(ink,scale),tile_outlines,scale,mask.shape[1],mask.shape[0],turn):
                        if reads%20==0:progress(8+int(78*(iy*nx+ix)/(nx*ny)),f'Região {iy*nx+ix+1}/{nx*ny} · {reads} recortes lidos…')
                        if tile_reads>=tile_budget:
                            limited_tiles+=1;break
                        reads+=1;tile_reads+=1
                        crop=255-ink[max(0,y-1):y+h+1,max(0,x-2):x+w+2]
                        crop=cv2.copyMakeBorder(crop,8,8,8,8,cv2.BORDER_CONSTANT,value=255)
                        for flip in (False,True):
                            image=np.rot90(crop,2).copy() if flip else crop
                            with LOCK:result=ocr(cv2.cvtColor(image,cv2.COLOR_GRAY2BGR),use_det=False,use_cls=False,text_score=.1)
                            txts=getattr(result,'txts',()) or ();scores=getattr(result,'scores',()) or ()
                            if not txts:continue
                            code=code_for(txts[0],rules)
                            if not code or float(scores[0])<.85:continue
                            # inverse 90-degree turn back to the rendered tile
                            px,py=x+w/2,y+h/2
                            if turn:px,py=mask.shape[1]-py,px
                            px,py=(pix.x+px)/scale,(pix.y+py)/scale
                            if not (left<=px<=right and top<=py<=bottom):continue
                            k=(code['code'],round(px/3),round(py/3))
                            if k in seen:break
                            seen.add(k)
                            labels.append(dict(code,x=px/W,y=py/H,width_pt=(w if not turn else h)/scale,
                                height_pt=(h if not turn else w)/scale,origin='local-code-ocr',
                                confidence=round(float(scores[0])*100,2),raw_text=txts[0]))
                            break

    if limited_tiles:warnings.append('Algumas regiões atingiram o limite de OCR; todas as regiões foram visitadas. Restrinja áreas densas para revisar.')
    distinct=[]
    for s in sorted(symbols,key=lambda s:s['width_pt']*s['height_pt']):
        if any(((s['x']-q['x'])*W)**2+((s['y']-q['y'])*H)**2<4 for q in distinct):continue
        distinct.append(s)
    labels=deduplicate_labels(labels,W,H)
    from .code_recovery import recover_codes
    with fitz.open(path) as doc:
        extra,recovery=recover_codes(doc[page_number],labels,distinct,rules,region,color,color_mask,code_for)
    # Recovery must never displace independent OCR/native evidence.
    if recovery.get('outline_limit_reached'):warnings.append('Recuperação gráfica limitada a 600 contornos; restrinja a região.')
    labels=deduplicate_labels(labels+extra,W,H)
    return labels,distinct,warnings,dict(readings=reads,limited_tile_passes=limited_tiles,recovery=recovery,ocr_available=ocr is not None,
        by_code=dict(Counter(v['code'] for v in labels)),outline_candidates=len(distinct)),(W,H)
