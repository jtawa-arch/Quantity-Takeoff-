"""Extração determinística. Nenhuma ocorrência é automaticamente confirmada."""
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter
import fitz
import ezdxf
from ezdxf.math import Matrix44
from ezdxf.addons.drawing import Frontend, RenderContext, svg, layout, config

MAX_PAGES = 100
MAX_INSERTS = 30000
PDF_RENDER_MAX = 3600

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
    limitations=['Pouco texto pesquisável: nomes desenhados como vetores não são lidos pelo filtro textual. Use a busca por amostra e confira a legenda.'] if any(p['text_search_limited'] for p in pages) else []
    drawn=any(p['vector_paths']>=20 for p in pages)
    return {'pages':pages,'layers':[],'warnings':limitations+['A busca por amostra aceita o símbolo girado e em outro tamanho. Revise primeiro os achados com menor semelhança e os símbolos sobre linhas.'],
      'extraction':'PDF com desenho vetorial: a busca compara os traços dos símbolos.' if drawn else 'PDF sem desenho vetorial, como folha escaneada: a busca compara a imagem.'},[]

def dxf_import(path, folder, opened=None):
    """Importa o DXF. ``opened`` recebe o desenho já aberto, para quem precisa de outra leitura dele."""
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
    if opened: opened(doc)
    if nested_containers: warnings.append(f'{nested_containers} inserções de conjuntos: listados somente os blocos finais. Se o conjunto representar um equipamento único, rejeite seus componentes e marque o conjunto manualmente.')
    if len(list(doc.layouts))>1: warnings.append('Extração restrita ao Model Space. Layouts/Paper Space não entram no levantamento.')
    warnings.append('Todos os blocos são candidatos pendentes, inclusive legendas e blocos de layers ocultos. Classifique e confira antes de confirmar.')
    warnings.append('Objetos proxy e símbolos explodidos exigem conferência manual. Use Buscar iguais para reunir os blocos do mesmo tipo pelo nome e pelos atributos.')
    layers=[{'name':l.dxf.name,'color':l.color,'off':l.is_off(),'frozen':l.is_frozen(),'blocks':layer_counts[l.dxf.name]} for l in doc.layers]
    return {'pages':[{'index':0,'name':'Model Space','width':vb[2],'height':vb[3],'svg':'page-0.svg','texts':[]}],
      'layers':layers,'warnings':list(dict.fromkeys(warnings)),'dxf_version':doc.dxfversion,
      'units':int(doc.header.get('$INSUNITS',0)), 'extraction':'INSERT e MINSERT; blocos finais aninhados, atributos e coordenadas WCS.'},marks
