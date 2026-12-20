"""Disciplina de cada planta (SDAI, CFTV…): a pasta dela no painel, lida do código do arquivo.

Em BC-SDAI-PE-1000-2SS-ED1-SGY-R00 a disciplina é o trecho SDAI. Sem trecho conhecido e com uma só
disciplina em uso no aplicativo, a planta é dessa disciplina: hoje tudo o que entra é contado como SDAI.
"""
import re
from pathlib import Path

from .floors import plain
from .scope import ACTIVE

NONE = 'Sem disciplina'
# As disciplinas do catálogo e os trechos do nome do arquivo que indicam cada uma.
KNOWN = {
    'SDAI': ('SDAI', 'SPDI', 'DAI'),
    'CFTV': ('CFTV', 'CCTV'),
    'SCA': ('SCA',),
    'BMS': ('BMS', 'AUT', 'AUTOMACAO'),
    'INCÊNDIO': ('INCENDIO', 'HID', 'SPK'),
    'ILUMINAÇÃO': ('ILUMINACAO', 'ILU', 'LUM'),
    'TELECOM': ('TELECOM', 'TEL', 'TELEFONIA', 'CABEAMENTO'),
    'INFRAESTRUTURA': ('INFRAESTRUTURA', 'INFRA'),
}
_TRECHOS = {trecho: nome for nome, trechos in KNOWN.items() for trecho in trechos}
_NOMES = {plain(nome): nome for nome in KNOWN}


def suggest(filename, active=ACTIVE):
    """Disciplina indicada pelo nome do arquivo; sem indicação, a única em uso, ou ''."""
    for parte in re.split(r'[-_\s.]+', plain(Path(str(filename)).stem)):
        if parte in _TRECHOS:
            return _TRECHOS[parte]
    return active[0] if len(active) == 1 else ''


def valid(name):
    """Nome da disciplina escolhida na tela ('' é sem disciplina), ou ValueError."""
    name = plain(name or '')
    if not name or name == plain(NONE):
        return ''
    if name not in _NOMES:
        raise ValueError('Disciplina desconhecida. Use: '+', '.join(KNOWN)+'.')
    return _NOMES[name]


def options(db, project, active=ACTIVE):
    """Disciplinas para escolher: as em uso no aplicativo e as que o projeto já tem."""
    usadas = [r[0] for r in db.execute(
        "SELECT DISTINCT disciplina FROM files WHERE project_id=? AND removed=0 AND disciplina!='' ORDER BY 1", (project,))]
    return list(dict.fromkeys([*active, *usadas]))


def fill(db):
    """Plantas sem disciplina (de versões anteriores) recebem a do código do arquivo."""
    for row in db.execute("SELECT id,name FROM files WHERE disciplina=''").fetchall():
        achada = suggest(row['name'])
        if achada:
            db.execute('UPDATE files SET disciplina=? WHERE id=?', (achada, row['id']))
