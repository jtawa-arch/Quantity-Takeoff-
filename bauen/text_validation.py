"""Leitura de nomenclaturas CAD e conciliação conservadora com símbolos.

Operação sempre opt-in. Nenhum texto OCR é uma confirmação automática de
equipamento. Coordenadas espaciais são pontos reais de PDF, nunca uma fração
arbitrária da prancha. Uma posição pode carregar vários pontos RJ-45.
"""
from __future__ import annotations

from .nomenclature_codes import code_for

import csv
import io
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import cv2
import fitz
import numpy as np


DEFAULT_REGION = {'x': 0., 'y': 0., 'width': .80, 'height': .92}
MAX_LABELS = 1200


def default_rules():
    return [
        dict(pattern='TM#', category_id='TEL-RJ45', family='RJ45',
             port_mode='suffix', port_value=0,
             compatible_categories=['TEL-RJ45', *[f'TEL-{n:03d}' for n in range(1, 7)]]),
        dict(pattern='W', category_id='TEL-007', family='WIFI',
             port_mode='fixed', port_value=0, compatible_categories=['TEL-007'], active=False),
        # "AP" não é global: o usuário pode cadastrar uma regra AP no projeto
        # após conferir sua legenda.
    ]


def valid_pattern(pattern):
    if not isinstance(pattern, str):
        raise ValueError('Nomenclatura inválida.')
    value = pattern.strip().upper()
    if not re.fullmatch(r'[A-Z](?:[A-Z0-9./_-]{0,9}#|(?:[A-Z0-9./_-]{0,8}[A-Z0-9])?)', value):
        raise ValueError('Use um código literal (AP, W) ou prefixo com # (TM#, DF-#).')
    return value


def valid_region(region):
    if region is None:
        return dict(DEFAULT_REGION)
    if not isinstance(region, dict):
        raise ValueError('Região da planta inválida.')
    try:
        a = {k: float(region[k]) for k in ('x', 'y', 'width', 'height')}
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError('Região da planta inválida.') from exc
    if not all(math.isfinite(v) for v in a.values()) or a['width'] <= 0 or a['height'] <= 0 or min(a['x'], a['y']) < 0 or a['x'] + a['width'] > 1 or a['y'] + a['height'] > 1:
        raise ValueError('Região da planta fora da página.')
    return a


def _inside(x, y, region):
    return region['x'] <= x <= region['x'] + region['width'] and region['y'] <= y <= region['y'] + region['height']


def _native_labels(page, rules, region):
    out = []
    for word in page.get_text('words'):
        found = code_for(word[4], rules)
        if not found:
            continue
        rect = fitz.Rect(word[:4]) * page.rotation_matrix
        w, h = page.rect.width, page.rect.height
        x, y = (rect.x0 + rect.x1) / (2 * w), (rect.y0 + rect.y1) / (2 * h)
        if _inside(x, y, region):
            out.append({**found, 'x': x, 'y': y, 'width_pt': rect.width,
                        'height_pt': rect.height, 'origin': 'pdf-text', 'confidence': 100.})
    return out


def _ocr_labels(pdf_path, page_number, rules, region, width, height, color='magenta'):
    executable = shutil.which('tesseract')
    if not executable:
        return [], 'Tesseract OCR não instalado: apenas texto extraível do PDF será analisado.'
    out = []
    left=region['x']*width;top=region['y']*height
    right=(region['x']+region['width'])*width
    bottom=(region['y']+region['height'])*height
    # O preview normal de um CAD A0 reduz TM1 a ~3px: renderiza pequenos
    # retângulos do PDF original, preservando os traços vetoriais de letras.
    tile_w=850.;tile_h=720.;scale=2.8
    nx=math.ceil((right-left)/tile_w);ny=math.ceil((bottom-top)/tile_h)
    if nx*ny>32:
        return [], 'Área extensa demais para OCR (mais de 32 regiões). Restrinja a planta.'
    try:
        with fitz.open(pdf_path) as pdf:
            page=pdf[page_number]
            for row in range(ny):
                for col in range(nx):
                    # Pequena sobreposição não perde texto na borda do recorte.
                    x0=max(left,left+col*tile_w-12);y0=max(top,top+row*tile_h-12)
                    x1=min(right,left+(col+1)*tile_w+12)
                    y1=min(bottom,top+(row+1)*tile_h+12)
                    clip=fitz.Rect(x0,y0,x1,y1)
                    pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),clip=clip,alpha=False)
                    image=np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
                    crop=cv2.cvtColor(image,cv2.COLOR_RGB2BGR)
                    if color=='magenta':
                        b,g,r=cv2.split(crop)
                        keep=(r>130)&(b>130)&(g<170)&(r.astype('int16')>g.astype('int16')+18)&(b.astype('int16')>g.astype('int16')+18)
                        ink=np.where(keep,0,255).astype('uint8')
                    else:
                        gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
                        ink=cv2.threshold(gray,175,255,cv2.THRESH_BINARY)[1]
                    if np.count_nonzero(ink==0)<15:continue
                    ok,encoded=cv2.imencode('.png',ink)
                    if not ok:continue
                    try:
                        proc=subprocess.run([executable,'stdin','stdout','-l','eng','--psm','11','tsv'],
                                            input=encoded.tobytes(),capture_output=True,timeout=15,check=False)
                    except (subprocess.TimeoutExpired,OSError):continue
                    if proc.returncode:continue
                    rows=csv.DictReader(io.StringIO(proc.stdout.decode('utf8',errors='replace')),delimiter='\t')
                    for item in rows:
                        found=code_for(item.get('text'),rules)
                        if not found:continue
                        try:
                            conf=float(item['conf']);tx=float(item['left']);ty=float(item['top'])
                            tw=float(item['width']);th=float(item['height'])
                        except (ValueError,KeyError):continue
                        if conf<35 or min(tw,th)<=0:continue
                        x=(x0+(tx+tw/2)/scale)/width
                        y=(y0+(ty+th/2)/scale)/height
                        if _inside(x,y,region):
                            out.append({**found,'x':x,'y':y,'width_pt':tw/scale,
                                        'height_pt':th/scale,'origin':f'ocr-{color}',
                                        'confidence':round(conf,1)})
                        if len(out)>=MAX_LABELS:return out,None
    except (RuntimeError,MemoryError):
        return out,'OCR parcial: erro ao renderizar uma região do PDF.'
    return out,None


def deduplicate_labels(labels, width, height):
    # Sobreposição entre OCR e camada de texto não deve gerar outra posição.
    unique = []
    for label in sorted(labels, key=lambda x:(x['origin'] == 'pdf-text', x['origin'] != 'local-glyph-template', x['confidence']), reverse=True):
        near = next((prior for prior in unique if
                     math.hypot((label['x'] - prior['x']) * width,
                                (label['y'] - prior['y']) * height) < (2.0 if label['origin']==prior['origin']=='pdf-text' else max(2.,min(7., .55*min(label.get('height_pt', 12.),prior.get('height_pt', 12.)))))), None)
        if near is None:
            unique.append(label)
        elif near['code'] != label['code']:
            near['ambiguous_ocr'] = True
            near.setdefault('other_codes', []).append(label['code'])
    return unique[:MAX_LABELS]


def extract_labels(pdf_path, page_number, preview_path, rules, region=None, ocr='auto', color='magenta'):
    region = valid_region(region)
    with fitz.open(pdf_path) as pdf:
        if type(page_number) is not int or not 0 <= page_number < len(pdf):
            raise ValueError('Página PDF inválida.')
        page = pdf[page_number]
        width, height = page.rect.width, page.rect.height
        labels = _native_labels(page, rules, region)
    warnings = []
    if ocr != 'off':
        ocr_labels, warning = _ocr_labels(pdf_path,page_number,rules,region,width,height,color)
        labels.extend(ocr_labels)
        if warning:
            warnings.append(warning)
    return deduplicate_labels(labels, width, height), warnings, (width, height)


def reconcile(labels, marks, width, height, radius_pt=24):
    """Vincula um código no máximo a uma posição; conflitos não viram contagem."""
    available = [m for m in marks if m['source'] != 'pdf-text' and m['status'] != 'rejected']
    previous_text = [m for m in marks if m['source'] == 'pdf-text']
    choices = []
    for label in labels:
        candidates = []
        for mark in available:
            distance = math.hypot((label['x'] - mark['x']) * width,
                                  (label['y'] - mark['y']) * height)
            if distance <= radius_pt:
                candidates.append((distance, mark))
        candidates.sort(key=lambda item: item[0])
        nearest = candidates[0] if candidates else None
        second = candidates[1] if len(candidates) > 1 else None
        duplicate = any(math.hypot((label['x'] - mark['x']) * width,
                                       (label['y'] - mark['y']) * height) <= 9 for mark in previous_text)
        decision = dict(label)
        if label.get('ambiguous_ocr'):
            decision.update(outcome='ambiguous', explanation='OCR detectou códigos divergentes no mesmo local.')
        elif duplicate:
            decision.update(outcome='existing_text', explanation='Já existe marcação textual nesta posição.')
        elif nearest and second and second[0] - nearest[0] < max(5, radius_pt * .25):
            decision.update(outcome='ambiguous', explanation='Mais de um símbolo próximo; associação duvidosa.')
        elif nearest:
            distance, mark = nearest
            decision.update(mark_id=mark['id'], symbol_category_id=mark['category_id'],
                            distance_pt=round(distance, 2))
            if not mark['category_id']:
                decision.update(outcome='ambiguous', explanation='Símbolo próximo sem categoria definida.')
            elif mark['category_id'] in label['compatible_categories'] or mark['category_id'] == label['category_id']:
                decision.update(outcome='matched', explanation='Nomenclatura compatível com a simbologia.')
            else:
                decision.update(outcome='conflict', explanation='Código e categoria do símbolo divergem.')
        else:
            decision.update(outcome='text_only', explanation='Identificação por texto; falta confirmar símbolo/posição.')
        choices.append(decision)
    # Um único símbolo para dois textos distintos é ambiguidade, não dois pontos.
    by_mark = {}
    for item in choices:
        if item.get('mark_id'):
            by_mark.setdefault(item['mark_id'], []).append(item)
    for paired in by_mark.values():
        if len(paired) > 1:
            for item in paired:
                item['outcome'] = 'ambiguous'
                item['explanation'] = 'Vários códigos associados à mesma posição.'
    return choices

