"""Gera um acervo rastreável de PDFs fornecidos para revisão e testes.

Uso: python scripts/montar_acervo_pranchas.py /caminho/dos/pdfs
Não gera etiquetas positivas, gabaritos nem quantitativos aprovados.
"""

import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import fitz
from PIL import Image


ROOT = Path(__file__).resolve().parent.parent / 'biblioteca_pranchas'

GROUPS = {
    '26-012_ICDA': ('ICDA 26-012', 'Força, controle e SDAI', 'Planta de força e controle'),
    'NCN007': ('NCN007', 'Automação e sistemas prediais', 'Planta de automação'),
    'GAB': ('GAB', 'Sistemas eletrônicos e automação', 'Planta de pavimento'),
    'RAM-HSBC1': ('RAM-HSBC1', 'Segurança eletrônica', 'Planta e detalhes de segurança'),
    'REB': ('REB', 'Automação e telecomunicações', 'Planta de instalações'),
    '1181': ('1181', 'Telecomunicações e infraestrutura', 'Planta de telecomunicações'),
}


def classify(name):
    group = next((key for key in GROUPS if (name.startswith(key + '-') or name.startswith(key + '_'))), None)
    if group is None:
        raise ValueError(f'Arquivo sem classificação validada: {name}')
    project, discipline, kind = GROUPS[group]
    if group == 'RAM-HSBC1' and '-DET-' in name:
        kind = 'Detalhe de segurança eletrônica'
    elif group == 'RAM-HSBC1' and '-TEL-' in name:
        discipline = 'Telecomunicações e cabeamento estruturado'
        kind = 'Planta de telecomunicações'
    elif group == 'RAM-HSBC1' and '-701-' in name:
        kind = 'Diagrama de pontos de segurança'
    elif group == 'NCN007' and '-TIP-' in name:
        kind = 'Planta típica de automação'
    rev_match = re.search(r'[-_](R\d{2})\.pdf$', name, re.IGNORECASE)
    revision = rev_match.group(1).upper() if rev_match else 'não informada no nome'
    return project, discipline, kind, revision


def build(source_dir):
    inputs = sorted(source_dir.glob('*.pdf'))
    if not inputs:
        raise ValueError('Nenhum PDF encontrado no diretório de origem.')
    files_dir = ROOT / 'arquivos'
    thumbs_dir = ROOT / 'previews'
    files_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    manifest_path=ROOT / 'manifesto.json'
    previous=json.loads(manifest_path.read_text(encoding='utf8')).get('sheets',[]) if manifest_path.exists() else []
    sheets = [item for item in previous if item['filename'] not in {p.name for p in inputs}]
    for source in inputs:
        project, discipline, kind, revision = classify(source.name)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        with fitz.open(source) as document:
            if document.needs_pass or not document.page_count:
                raise ValueError(f'PDF vazio ou protegido: {source.name}')
            page = document[0]
            vectors = len(page.get_cdrawings())
            words = len(page.get_text('words'))
            scale = min(1, 880 / max(page.rect.width, page.rect.height))
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
            preview_name = source.stem + '.jpg'
            image.save(thumbs_dir / preview_name, quality=82, optimize=True)
            width, height = round(page.rect.width, 1), round(page.rect.height, 1)
            page_count = document.page_count
            embedded_images = len(page.get_images())
        if source.resolve() != (files_dir / source.name).resolve():
            shutil.copy2(source, files_dir / source.name)
        sheets.append({
            'id': source.stem,
            'filename': source.name,
            'project': project,
            'discipline': discipline,
            'sheet_type': kind,
            'revision': revision,
            'pages': page_count,
            'size_bytes': source.stat().st_size,
            'sha256': digest,
            'width_pt': width,
            'height_pt': height,
            'vector_paths_first_page': vectors,
            'words_first_page': words,
            'embedded_images_first_page': embedded_images,
            'preview': 'previews/' + preview_name,
            'use': 'referencia_para_analise_e_amostragem_supervisionada',
            'text_search_limited': vectors>1000 and words<200,
            'training_labels': False,
            'validated_quantities': False,
        })
        print(f'{source.name}: {vectors} caminhos, {words} palavras, SHA-256 {digest[:12]}…')

    manifest = {
        'schema_version': 1,
        'release': '0.8.0',
        'description': 'Pranchas de referência fornecidas pelo usuário, sem gabaritos de contagem.',
        'warning': 'Nenhuma prancha fornece contagens ou amostras confirmadas automaticamente. Validar legenda, revisão, escala e ocorrências antes de quantificar.',
        'sheets': sheets,
    }
    (ROOT / 'manifesto.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    with (ROOT / 'catalogo.csv').open('w', encoding='utf-8-sig', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=('filename', 'project', 'discipline', 'sheet_type', 'revision', 'pages', 'vector_paths_first_page', 'words_first_page', 'sha256'), extrasaction='ignore')
        writer.writeheader()
        writer.writerows(sheets)
    print(f'Acervo concluído: {len(sheets)} pranchas de {len(set(x["project"] for x in sheets))} conjuntos.')


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Uso: python scripts/montar_acervo_pranchas.py PASTA_COM_PDFS')
    build(Path(sys.argv[1]).resolve())
