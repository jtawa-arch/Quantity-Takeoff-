"""Extração determinística. Nenhuma ocorrência é automaticamente confirmada."""
import os
import re
import math
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import hashlib
from pathlib import Path
from collections import Counter
import fitz
import numpy as np
import cv2
from PIL import Image
import ezdxf
from ezdxf.math import Matrix44, Vec3
from ezdxf.addons.drawing import Frontend, RenderContext, svg, layout, config

MAX_PAGES = 100
MAX_INSERTS = 30000
PDF_RENDER_MAX = 3600
MAX_TEMPLATE_MATCHES = 500

def converter_status():
    value = os.environ.get('BAUEN_ODA_PATH','')
    path = Path(value).expanduser() if value else None
    return {'configured':bool(path and path.is_absolute() and path.is_file()),
            'validated':False,'method':'ODA File Converter → DXF',
            'message':'A compatibilidade é verificada em cada conversão; instalação não significa conversão validada.'}

def convert_dwg(source, destination):
    if not converter_status()['configured']:
        raise ValueError('Conversor ODA não configurado. Converta para DXF e anexe o resultado ao DWG nesta tela.')
    # Executável definido somente pelo administrador no ambiente local; nunca pelo upload/API.
    exe = str(Path(os.environ['BAUEN_ODA_PATH']).resolve())
    with tempfile.TemporaryDirectory(prefix='bauen-oda-') as folder:
        src=Path(folder)/'in'; out=Path(folder)/'out'; src.mkdir();out.mkdir()
        shutil.copy2(source,src/'source.dwg')
        try:
            r=subprocess.run([exe,str(src),str(out),'ACAD2018','DXF','0','1','*.dwg'],
                capture_output=True,timeout=120,check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('Conversão excedeu 120 segundos. Utilize conversão externa e vincule o DXF.') from exc
        results=list(out.glob('*.dxf'))+list(out.glob('*.DXF'))
        if r.returncode or not results:
            raise ValueError('ODA não produziu um DXF válido. Faça a conversão externa e vincule o DXF.')
        doc=ezdxf.readfile(results[0])
        if doc.audit().has_errors: raise ValueError('DXF convertido contém erros de auditoria. Revise no CAD.')
        shutil.copy2(results[0],destination)
    return {'tool':'ODA File Converter','output':'ACAD2018 DXF','validated':True}

def pdf_import(path, folder):
    pages=[]
    with fitz.open(path) as doc:
        if doc.needs_pass: raise ValueError('PDF protegido por senha. Envie uma cópia desbloqueada.')
        if not 0<len(doc)<=MAX_PAGES: raise ValueError('Limite: 100 páginas por arquivo.')
        for index,page in enumerate(doc):
            # PNG deliberadamente limitado: SVG de plantas grandes congela o navegador ao mover/zoar.
            scale=min(2.0,PDF_RENDER_MAX/max(page.rect.width,page.rect.height))
            image_name=f'page-{index}.png'
            page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(folder/image_name)
            texts=[]
            for word in page.get_text('words'):
                rect=fitz.Rect(word[:4])*page.rotation_matrix
                texts.append({'text':word[4],'x':(rect.x0+rect.x1)/2/page.rect.width,
                  'y':(rect.y0+rect.y1)/2/page.rect.height})
            drawings=page.get_cdrawings()
            vector_paths=len(drawings)
            # Classificação heurística: texto sozinho não comprova conteúdo vetorial.
            mode='vetorial' if vector_paths>=20 else ('misto' if vector_paths>0 else 'imagem/ou texto')
            pages.append({'content_mode':mode,'vector_paths':vector_paths,'index':index,'name':f'Página {index+1}','width':page.rect.width,
              'height':page.rect.height,'image':image_name,'texts':texts,
              'detail_render':True,'text_search_limited':vector_paths>1000 and len(texts)<200})
    limitations=['Pouco texto pesquisável: nomes desenhados como vetores não são lidos pelo filtro textual. Use amostra visual e confira a legenda.'] if any(p['text_search_limited'] for p in pages) else []
    return {'pages':pages,'layers':[],'warnings':limitations+['A busca por amostra percorre a página inteira, permite rotações e pequenas variações de escala. Revise principalmente os resultados com menor confiança e símbolos sobrepostos a linhas.'],
      'extraction':'PDF classificado por presença de caminhos vetoriais; contagem automática por amostra visual.'},[]

def _window_sum(values, height, width):
    integral=np.pad(values.cumsum(0).cumsum(1),((1,0),(1,0)))
    return integral[height:,width:]-integral[:-height,width:]-integral[height:,:-width]+integral[:-height,:-width]

def _correlate_valid(image, template):
    out_shape=(image.shape[0]+template.shape[0]-1,image.shape[1]+template.shape[1]-1)
    product=np.fft.rfftn(image,out_shape,axes=(0,1))*np.fft.rfftn(template[::-1,::-1],out_shape,axes=(0,1))
    full=np.fft.irfftn(product,out_shape,axes=(0,1))
    h,w=template.shape
    return full[h-1:image.shape[0],w-1:image.shape[1]]

def _complete_shape(template_mask, candidate_mask):
    """Impede que parte de um símbolo seja confundida com o símbolo completo."""
    height,width=template_mask.shape
    y_edges=np.linspace(0,height,5,dtype=int);x_edges=np.linspace(0,width,5,dtype=int)
    for y0,y1 in zip(y_edges[:-1],y_edges[1:]):
        for x0,x1 in zip(x_edges[:-1],x_edges[1:]):
            expected=template_mask[y0:y1,x0:x1]
            required=float(expected.sum())
            if required>=4:
                present=float((expected*candidate_mask[y0:y1,x0:x1]).sum())
                if present/required<.70: return False
    return True

def _valid_region(region):
    if region is None: return None
    if not isinstance(region,dict): raise ValueError('Área de busca inválida.')
    try:
        x=float(region['x']); y=float(region['y']); width=float(region['width']); height=float(region['height'])
    except (KeyError,TypeError,ValueError) as exc: raise ValueError('Área de busca inválida.') from exc
    if not all(np.isfinite(v) for v in (x,y,width,height)) or width<=0 or height<=0 or x<0 or y<0 or x+width>1 or y+height>1:
        raise ValueError('A área de busca precisa ficar dentro da página.')
    return {'x':x,'y':y,'width':width,'height':height}

def _ink_gray(bgr):
    # Intensidade dos traços em vez do brilho do papel, independentemente da cor.
    return np.clip((255.0 - cv2.cvtColor(bgr,cv2.COLOR_BGR2GRAY).astype(np.float32))/255.0,0,1)


def _foreground_rgb(bgr,ink):
    """Cor média dos traços mais escuros: separa símbolos coloridos de pretos."""
    selection=ink>.30
    if selection.sum()<10: return None
    return np.median(bgr[selection].astype(np.float32)/255,axis=0)


def _find_candidates(scan_bgr, templ_bgr, threshold, region_rect, max_candidates=900):
    """Executa matching normalizado e valida estrutura e cor para reduzir erros."""
    H,W=scan_bgr.shape[:2];th,tw=templ_bgr.shape[:2]
    if th<8 or tw<8 or H<th or W<tw: return []
    gray=_ink_gray(scan_bgr); tgray=_ink_gray(templ_bgr)
    mask=tgray>.13; mass=int(mask.sum())
    if mass<18 or float(tgray.std())<.025: return []
    # CCOEFF é tolerante ao brilho do fundo; evita o efeito 'nenhum item encontrado'
    # provocado pelo Dice exato em PDFs rasterizados/com anti-alias diferente.
    similarities=cv2.matchTemplate(gray,tgray,cv2.TM_CCOEFF_NORMED)
    similarities=np.nan_to_num(similarities,nan=-1,posinf=-1,neginf=-1)
    # Limiar de candidatura mais permissivo; a decisão usa segunda validação.
    proposal_limit=max(.53,float(threshold)-.22)
    kernel=cv2.getStructuringElement(cv2.MORPH_RECT,(max(3,tw//4*2+1),max(3,th//4*2+1)))
    local_peak=cv2.dilate(similarities,kernel)
    yy,xx=np.where((similarities>=proposal_limit)&(similarities>=local_peak-1e-6))
    if not len(xx):return []
    ranks=similarities[yy,xx];order=np.argsort(ranks)[::-1][:max_candidates]
    template_rgb=_foreground_rgb(templ_bgr,tgray)
    out=[]
    for index in order:
        x=int(xx[index]);y=int(yy[index]);patch=scan_bgr[y:y+th,x:x+tw]
        crop_gray=gray[y:y+th,x:x+tw]
        candidate_mask=crop_gray>.13
        intersection=np.logical_and(mask,candidate_mask).sum()
        shape_dice=2*intersection/max(1,(mass+candidate_mask.sum()))
        # Linhas atravessando símbolos são permitidas, mas não símbolos truncados.
        recall=intersection/max(1,mass)
        if shape_dice<.57 or recall<.72 or not _complete_shape(mask.astype(np.float32),candidate_mask.astype(np.float32)):continue
        color=_foreground_rgb(patch,crop_gray)
        if template_rgb is not None and color is not None:
            # Diferença perceptível (e.g. vermelho vs preto, azul vs vermelho).
            if np.linalg.norm(template_rgb-color)>0.37:continue
        similarity=float(ranks[index]);score=.85*similarity+.15*float(shape_dice)
        if score<float(threshold):continue
        # Somente centros dentro da região; por padrão é a página TODA.
        cx=x+tw/2;cy=y+th/2
        if region_rect is not None:
            rx0,ry0,rx1,ry1=region_rect
            if not rx0<=cx<=rx1 or not ry0<=cy<=ry1:continue
        out.append({'pixel_x':cx,'pixel_y':cy,'score':round(float(score),4),
                    'raw_similarity':round(similarity,4),'shape':round(float(shape_dice),4),
                    'width':tw,'height':th})
    return out


def pdf_template_matches(image_path, box, min_score=.78, region=None):
    """Encontra símbolos semelhantes a uma amostra em uma página inteira.

    Corrige limitações anteriores: busca limitada por zoom, threshold excessivo,
    sem suporte a rotação e pequena variação de escala. Resultados são candidatos
    assistidos e precisam de conferência antes de serem tratados como levantamento.
    """
    if not isinstance(box,dict):raise ValueError('Selecione uma área de amostra na planta.')
    try:
        x,y,width,height=(float(box[k]) for k in ('x','y','width','height'))
    except (KeyError,TypeError,ValueError) as exc:raise ValueError('Área de amostra inválida.') from exc
    if not all(np.isfinite(v) for v in (x,y,width,height)) or x<0 or y<0 or width<=0 or height<=0 or x+width>1 or y+height>1:
        raise ValueError('A amostra precisa ficar dentro da página.')
    min_score=float(min_score)
    if not np.isfinite(min_score) or not .65<=min_score<=.99:raise ValueError('Sensibilidade deve ficar entre 65% e 99%.')
    region=_valid_region(region)
    image=cv2.imread(str(image_path),cv2.IMREAD_COLOR)
    if image is None:raise ValueError('Imagem da página não encontrada ou inválida.')
    H,W=image.shape[:2]
    left=max(0,round(x*W));top=max(0,round(y*H))
    right=min(W,round((x+width)*W));bottom=min(H,round((y+height)*H))
    sample=image[top:bottom,left:right].copy()
    th,tw=sample.shape[:2]
    if th<8 or tw<8:raise ValueError('Amostra muito pequena. Amplie a seleção ao redor do símbolo.')
    if th>330 or tw>330:raise ValueError('Selecione somente um símbolo: a área ficou grande demais.')
    if float((_ink_gray(sample)>.13).sum())<18:raise ValueError('Amostra quase vazia. Inclua os traços do símbolo.')
    region_rect=None
    if region:
        region_rect=(region['x']*W,region['y']*H,(region['x']+region['width'])*W,(region['y']+region['height'])*H)
    # Contém sua própria amostra; não reduz a busca ao zoom na interface.
    # Evita tentar escalas que tornariam o traço ilegível (custo + falsos positivos).
    collected=[]
    for scale in (.85,1.,1.15,1.20):
        scaled=cv2.resize(sample,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA if scale<1 else cv2.INTER_LINEAR)
        for angle in (0,90,180,270):
            templ=scaled if angle==0 else cv2.rotate(scaled,{90:cv2.ROTATE_90_CLOCKWISE,180:cv2.ROTATE_180,270:cv2.ROTATE_90_COUNTERCLOCKWISE}[angle])
            matches=_find_candidates(image,templ,min_score,region_rect)
            for match in matches:
                match['angle']=angle;match['scale']=scale
            collected.extend(matches)
    # Supressão de duplicidades entre rotações, escalas e deslocamentos próximos.
    # Um mesmo símbolo pode casar centenas de vezes; devolvemos uma ocorrência.
    collected.sort(key=lambda item:item['score'],reverse=True)
    accepted=[]
    for match in collected:
        center_x=match['pixel_x'];center_y=match['pixel_y']
        if any(abs(center_x-old['pixel_x'])<max(5,min(match['width'],old['width'])*.55)
               and abs(center_y-old['pixel_y'])<max(5,min(match['height'],old['height'])*.55) for old in accepted):
            continue
        match['x']=round(center_x/W,7);match['y']=round(center_y/H,7)
        accepted.append(match)
        if len(accepted)>=MAX_TEMPLATE_MATCHES:break
    for match in accepted:
        for key in ('pixel_x','pixel_y','width','height'):match.pop(key,None)
    return accepted


def pdf_template_matches_between(reference_image_path, reference_box, target_image_path,
                                 min_score=.86, source_dimensions=None, target_dimensions=None):
    """Reusable visual symbol across PDF pages, even when vector decomposition differs.

    Pixel-per-PDF-point ratio aligns templates on pages rendered at different
    resolutions. Output is in normalized destination coordinates.
    """
    source=cv2.imread(str(reference_image_path),cv2.IMREAD_COLOR)
    target=cv2.imread(str(target_image_path),cv2.IMREAD_COLOR)
    if source is None or target is None:
        return []
    sh,sw=source.shape[:2];H,W=target.shape[:2]
    try:
        x,y,w,h=(float(reference_box[k]) for k in ('x','y','width','height'))
    except (TypeError,KeyError,ValueError) as exc:raise ValueError('Modelo visual inválido.') from exc
    if not all(np.isfinite(v) for v in (x,y,w,h)) or x<0 or y<0 or w<=0 or h<=0 or x+w>1 or y+h>1:
        raise ValueError('Modelo fora da página.')
    x0=max(0,round(x*sw));y0=max(0,round(y*sh))
    x1=min(sw,round((x+w)*sw));y1=min(sh,round((y+h)*sh))
    template=source[y0:y1,x0:x1]
    if min(template.shape[:2])<8:return []
    nominal_scale=1.
    if source_dimensions and target_dimensions:
        # Reference dimensions are (width,height) in PDF points.
        src_ppp=sw/float(source_dimensions[0])
        tgt_ppp=W/float(target_dimensions[0])
        nominal_scale=tgt_ppp/src_ppp
    proposals=[]
    for scale in (.88,1.,1.12):
        effective=nominal_scale*scale
        if not .25<=effective<=4:continue
        scaled=cv2.resize(template,None,fx=effective,fy=effective,
                          interpolation=cv2.INTER_AREA if effective<1 else cv2.INTER_LINEAR)
        for angle in (0,90,180,270):
            crop=scaled if angle==0 else cv2.rotate(scaled,{
                90:cv2.ROTATE_90_CLOCKWISE,180:cv2.ROTATE_180,
                270:cv2.ROTATE_90_COUNTERCLOCKWISE}[angle])
            for match in _find_candidates(target,crop,min_score,None,max_candidates=250):
                match.update(angle=angle,scale=round(effective,4),method='raster-template')
                proposals.append(match)
    proposals.sort(key=lambda r:r['score'],reverse=True)
    out=[]
    for m in proposals:
        if any(abs(m['pixel_x']-z['pixel_x'])<max(3,min(m['width'],z['width'])*.42)
               and abs(m['pixel_y']-z['pixel_y'])<max(3,min(m['height'],z['height'])*.42) for z in out):
            continue
        m['x']=round(m['pixel_x']/W,7);m['y']=round(m['pixel_y']/H,7)
        out.append(m)
        if len(out)>=MAX_TEMPLATE_MATCHES:break
    for m in out:
        for k in ('pixel_x','pixel_y','width','height'):m.pop(k,None)
    return out

def dxf_import(path, folder):
    doc=ezdxf.readfile(path)
    auditor=doc.audit()
    if auditor.has_errors: raise ValueError('O DXF contém erros estruturais. Repare no CAD antes de importar.')
    warnings=[]
    if auditor.has_fixes: warnings.append('O parser aplicou reparos ao DXF em memória. Confira a geometria com o original.')
    msp=doc.modelspace()
    backend=svg.SVGBackend()
    Frontend(RenderContext(doc),backend,config=config.Configuration(background_policy=config.BackgroundPolicy.WHITE)).draw_layout(msp,finalize=True)
    markup=backend.get_string(layout.Page(0,0),settings=layout.Settings(output_coordinate_space=10000))
    root=ET.fromstring(markup)
    vb=[float(v) for v in root.attrib.get('viewBox','0 0 10000 10000').split()]
    if vb[2]<=0 or vb[3]<=0 or not hasattr(backend,'transformation_matrix'):
        raise ValueError('DXF sem geometria visualizável no Model Space.')
    (folder/'page-0.svg').write_text(markup,encoding='utf8')
    matrix=backend.transformation_matrix
    marks=[]; layer_counts=Counter(); nested_containers=0
    def walk(insert, parent, chain, inherited_layer, seen, inherited_attrs):
        nonlocal nested_containers
        name=insert.dxf.name
        if len(chain)>24 or name in seen:
            warnings.append(f'Bloco recursivo/profundo ignorado: {name}.');return
        block=doc.blocks.get(name)
        if block is None:
            warnings.append(f'Definição ausente: {name}.');return
        if block.block.dxf.get('flags',0)&(4|8):
            warnings.append(f'XREF não expandida: {name}. Vincule a referência no CAD.');return
        units=list(insert.multi_insert()) if insert.mcount>1 else [insert]
        children=list(block.query('INSERT'))
        for k,unit in enumerate(units):
            if len(marks)>=MAX_INSERTS: raise ValueError('Limite de 30.000 blocos por arquivo. Divida o projeto.')
            key=chain+[f'{insert.dxf.handle or name}:{k}']
            layer=unit.dxf.layer if unit.dxf.layer!='0' else inherited_layer
            attrs=dict(inherited_attrs); attrs.update({a.dxf.tag:a.dxf.text for a in unit.attribs})
            composed=Matrix44.chain(unit.matrix44(),parent)
            if children:
                nested_containers+=1
                for child in children: walk(child,composed,key,layer,seen|{name},attrs)
            else:
                # INSERT insertion point in WCS of containing block, then apply parent transform.
                local=unit.ocs().to_wcs(unit.dxf.insert)
                point=parent.transform(local); screen=matrix.transform(point)
                layer_counts[layer]+=1
                marks.append({'page':0,'x':screen.x/vb[2],'y':screen.y/vb[3],
                  'source':'cad','source_key':'cad:'+'/'.join(key),'block':name,'layer':layer,
                  'attrs':dict(attrs,**{'_cad_x':point.x,'_cad_y':point.y,'_path':'/'.join(key)})})
    for insert in msp.query('INSERT'): walk(insert,Matrix44(),[],insert.dxf.layer,set(),{})
    if nested_containers: warnings.append(f'{nested_containers} inserções de conjuntos: listados somente os blocos finais. Se o conjunto representar um equipamento único, rejeite seus componentes e marque o conjunto manualmente.')
    if len(list(doc.layouts))>1: warnings.append('Extração restrita ao Model Space. Layouts/Paper Space não entram no levantamento.')
    warnings.append('Todos os blocos são candidatos pendentes, inclusive legendas e blocos de layers ocultos. Classifique e confira antes de confirmar.')
    warnings.append('Blocos dinâmicos/anônimos, objetos proxy e símbolos explodidos exigem conferência manual. Não é realizado reconhecimento por nome.')
    layers=[{'name':l.dxf.name,'color':l.color,'off':l.is_off(),'frozen':l.is_frozen(),'blocks':layer_counts[l.dxf.name]} for l in doc.layers]
    return {'pages':[{'index':0,'name':'Model Space','width':vb[2],'height':vb[3],'svg':'page-0.svg','texts':[]}],
      'layers':layers,'warnings':list(dict.fromkeys(warnings)),'dxf_version':doc.dxfversion,
      'units':int(doc.header.get('$INSUNITS',0)), 'extraction':'INSERT e MINSERT; blocos finais aninhados, atributos e coordenadas WCS.'},marks
