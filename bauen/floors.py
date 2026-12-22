"""Pavimento de cada planta: nome, ordem de exibição, sugestão pelo código do arquivo e repetições.

O nome é livre. Os conhecidos (Subsolo 1, Térreo, Pavimento 3…) têm grafia e ordem próprias, de
baixo para cima. Um nome novo fica depois do pavimento que o usuário indicar.

Um pavimento pode se repetir no prédio (o pavimento tipo, 12 vezes): as plantas dele contam uma vez
na tela do pavimento, e o total do projeto multiplica pelas repetições.
"""
import json
import re
import unicodedata
from pathlib import Path

NONE = 'Sem pavimento'
# Ordem das plantas em qualquer lista: pavimento, sem pavimento no fim, e chegada no projeto.
ORDER = "f.pavimento='',f.pavimento_ordem,f.pavimento,f.created"
# Repetições ficam nas configurações do projeto, {pavimento: vezes}; o .qto e o backup já as levam.
REPEATS, MOST = 'repeticoes', 999

# O código do arquivo (PV1) e o nome escrito à mão (1º pavimento) chegam ao mesmo lugar.
_FORMS = [(re.compile(form), name, order) for form, name, order in (
    (r'(?:PAVIMENTO |PAV )?TER(?:REO)?', 'Térreo', 0),
    (r'(?:SUBSOLO|SUB|SS) ?0*(\d{1,2})|0*(\d{1,2}) ?(?:SUBSOLO|SUB|SS)', 'Subsolo {}', -100),
    (r'SUBSOLO|SUB', 'Subsolo', -50),
    (r'MEZ(?:ANINO)?', 'Mezanino', 50),
    (r'(?:PAVIMENTO|PAVTO|PAV|PV|ANDAR) ?0*(\d{1,3})|0*(\d{1,3}) ?(?:PAVIMENTO|PAVTO|PAV|PV|ANDAR)', 'Pavimento {}', 100),
    (r'(?:PAVIMENTO |PAV )?TIPO?', 'Pavimento tipo', 100000),
    (r'COB(?:ERTURA)?', 'Cobertura', 200000))]


def plain(text):
    """Texto sem acento, sem ordinal e em maiúsculas, para comparar nomes."""
    text = unicodedata.normalize('NFD', re.sub('[ºª°.]', ' ', str(text)))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).upper().split())


def known(text):
    """(nome, ordem) de um pavimento conhecido, ou None."""
    text = plain(text)
    for form, name, order in _FORMS:
        found = form.fullmatch(text)
        if not found:
            continue
        if not form.groups:
            return name, order
        number = int(next(g for g in found.groups() if g))
        if number:
            return name.format(number), order*number
        return known('TER') if order > 0 else known('SUBSOLO')
    return None


def suggest(filename):
    """Pavimento indicado pelo nome do arquivo, ou ''. Em SDAI-EX-1005-TER-R00 é o quarto trecho."""
    parts = [part for part in re.split(r'[-_\s.]+', Path(filename).stem) if part]
    pairs = [' '.join(pair) for pair in zip(parts, parts[1:])]
    for text in parts[3:4]+pairs+parts:
        found = known(text)
        if found:
            return found[0]
    return ''


def in_use(db, project):
    """Pavimentos do projeto, na ordem de exibição: {nome: ordem}."""
    return {row['pavimento']: row['pavimento_ordem'] for row in db.execute(
        "SELECT pavimento,min(pavimento_ordem) pavimento_ordem FROM files WHERE project_id=? AND removed=0 "
        "AND pavimento!='' GROUP BY pavimento ORDER BY 2,1", (project,))}


def place(db, project, name, after=None):
    """Nome e ordem de um pavimento no projeto.

    ``after`` só vale para nome novo: o pavimento que vem antes dele, ou '' para ser o primeiro.
    """
    name = ' '.join(str(name).split())
    if not name or plain(name) == plain(NONE):
        return '', 0
    if len(name) > 60:
        raise ValueError('Pavimento: use até 60 caracteres.')
    if known(name):
        return known(name)
    used = in_use(db, project)
    same = next((other for other in used if plain(other) == plain(name)), None)
    if same and after is None:
        return same, used[same]
    others = {other: order for other, order in used.items() if other != same}
    if after == '':
        return same or name, min(others.values(), default=0)-50
    if after is None:
        base = max(others.values(), default=0)
    else:
        base = (known(after) or (None, None))[1]
        if base is None:
            base = next((order for other, order in others.items() if plain(other) == plain(after)), None)
        if base is None:
            raise ValueError('Escolha um pavimento da lista para definir a posição.')
    # Entre ele e o seguinte; os numerados ficam de 100 em 100, com espaço para nomes novos.
    following = min([order for order in others.values() if order > base]+[base+100])
    return same or name, (base+following)/2


def assign(db, file, name, after=None):
    """Põe a planta em um pavimento. A posição vale para todas as plantas dele."""
    name, order = place(db, file['project_id'], name, after)
    db.execute('UPDATE files SET pavimento=?,pavimento_ordem=? WHERE id=?', (name, order, file['id']))
    if name:
        db.execute('UPDATE files SET pavimento_ordem=? WHERE project_id=? AND pavimento=?', (order, file['project_id'], name))
    return name


def options(db, project):
    """Pavimentos para escolher: os do projeto e os usuais, até um além do maior já usado."""
    used = in_use(db, project)

    def usual(pattern, least):
        numbers = [int(name.split()[-1]) for name in used if re.fullmatch(pattern+r' \d+', name)]
        return [f'{pattern} {n}' for n in range(1, max([least]+[n+1 for n in numbers])+1)]
    names = dict(known(name) for name in usual('Subsolo', 2)+['Térreo', 'Mezanino']+usual('Pavimento', 5)+['Cobertura']) | used
    return sorted(names, key=names.get)


def _saved(db, project):
    row = db.execute('SELECT settings FROM projects WHERE id=?', (project,)).fetchone()
    return json.loads(row['settings'] or '{}') if row else {}


def repeats(db, project):
    """{pavimento: vezes} dos pavimentos que se repetem, com o nome escrito como nas plantas.

    Os que não estão aqui contam uma vez. Grafia diferente (TIPO A, Tipo A) é o mesmo pavimento."""
    saved = _saved(db, project).get(REPEATS)
    if not saved or not isinstance(saved, dict):
        return {}
    used = {plain(name): name for name in in_use(db, project)}
    return {used.get(plain(name), name): n for name, n in saved.items() if name and type(n) is int and 1 < n <= MOST}


def repeat(db, project, name, times):
    """Quantas vezes um pavimento do projeto se repete; 1 volta a contar uma vez. Devolve (nome, antes, depois).

    Vale pelo nome do pavimento: a planta que entra nele passa a contar as mesmas vezes, e a repetição
    fica guardada mesmo que o pavimento fique um tempo sem plantas."""
    if type(times) is not int or not 1 <= times <= MOST:
        raise ValueError(f'Repetições: use um número inteiro de 1 a {MOST}.')
    name = ' '.join(name.split()) if isinstance(name, str) else ''
    same = next((other for other in in_use(db, project) if plain(other) == plain(name)), None) if name else None
    if not same:
        raise ValueError('Escolha um pavimento do projeto. Plantas sem pavimento contam uma vez.')
    before = repeats(db, project).get(same, 1)
    saved = _saved(db, project)
    repeated = {other: n for other, n in (saved.get(REPEATS) if isinstance(saved.get(REPEATS), dict) else {}).items()
                if plain(other) != plain(same)}
    if times > 1:
        repeated[same] = times
    db.execute('UPDATE projects SET settings=? WHERE id=?', (json.dumps(dict(saved, **{REPEATS: repeated})), project))
    return same, before, times


def fill(db):
    """Plantas de versões anteriores recebem o pavimento escrito no código do arquivo."""
    changed = []
    for row in db.execute('SELECT id,project_id,name FROM files').fetchall():
        found = known(suggest(row['name']))
        if found:
            db.execute('UPDATE files SET pavimento=?,pavimento_ordem=? WHERE id=?', (*found, row['id']))
            changed.append((row['project_id'], row['id'], row['name'], found[0]))
    return changed
