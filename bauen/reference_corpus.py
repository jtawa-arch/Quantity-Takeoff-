"""Acervo de pranchas fornecidas: catalogação, nunca reconhecimento treinado."""

import json
from pathlib import Path


REFERENCE_ROOT = Path(__file__).resolve().parent.parent / 'biblioteca_pranchas'


def sheets():
    source = REFERENCE_ROOT / 'manifesto.json'
    if not source.is_file():
        return []
    return json.loads(source.read_text(encoding='utf8')).get('sheets', [])


def sheet_by_id(sheet_id):
    return next((item for item in sheets() if item['id'] == sheet_id), None)


def source_for(sheet):
    """Apenas nomes de arquivo do manifesto local, nunca paths da requisição."""
    filename = sheet['filename']
    if Path(filename).name != filename or not filename.lower().endswith('.pdf'):
        raise ValueError('Nome de PDF inválido no acervo.')
    return REFERENCE_ROOT / 'arquivos' / filename


def preview_for(sheet):
    filename = sheet['id'] + '.jpg'
    return REFERENCE_ROOT / 'previews' / filename
