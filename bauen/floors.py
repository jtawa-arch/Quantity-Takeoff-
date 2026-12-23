"""Pavimento de cada planta: nome, ordem de exibição, sugestão pelo código do arquivo e repetições.

O nome é livre. Os conhecidos (Subsolo 1, Térreo, Pavimento 3, Pavimento tipo 2…) têm grafia e ordem
próprias, de baixo para cima. Um nome novo fica depois do pavimento que o usuário indicar.

Um pavimento pode se repetir no prédio (o pavimento tipo, do 1º ao 10º pavimento): as plantas dele
contam uma vez na aba do tipo, e o total do projeto multiplica pelas repetições. Com o intervalo, ele
fica na sequência do prédio, no lugar do primeiro pavimento que representa.
"""
import json
import re
import unicodedata
from pathlib import Path

NONE = 'Sem pavimento'
# Ordem das plantas em qualquer lista: pavimento, sem pavimento no fim, e chegada no projeto.
ORDER = "f.pavimento='',f.pavimento_ordem,f.pavimento,f.created"
# Repetições e intervalos ficam nas configurações do projeto, {pavimento: vezes} e {pavimento: [de, até]};
# o .qto e o backup já os levam.
REPEATS, SPANS, MOST = 'repeticoes', 'intervalos', 999
# Sem intervalo na troca: fica o que estava.
KEEP = object()

# O código do arquivo (PV1) e o nome escrito à mão (1º pavimento) chegam ao mesmo lugar. Com número, a
# ordem é a base mais o passo vezes o número; o número zero é o pavimento de _ZERO.
_FORMS = [(re.compile(form), name, order, step) for form, name, order, step in (
    (r'(?:PAVIMENTO |PAV )?TER(?:REO)?', 'Térreo', 0, 0),
    (r'(?:SUBSOLO|SUB|SS) ?0*(\d{1,2})|0*(\d{1,2}) ?(?:SUBSOLO|SUB|SS)', 'Subsolo {}', 0, -100),
    (r'SUBSOLO|SUB', 'Subsolo', -50, 0),
    (r'MEZ(?:ANINO)?', 'Mezanino', 50, 0),
    (r'(?:PAVIMENTO|PAVTO|PAV|PV|ANDAR) ?0*(\d{1,3})|0*(\d{1,3}) ?(?:PAVIMENTO|PAVTO|PAV|PV|ANDAR)', 'Pavimento {}', 0, 100),
    (r'(?:PAVIMENTO |PAV )?TIPO? ?0*(\d{1,2})', 'Pavimento tipo {}', 100000, 1),
    (r'(?:PAVIMENTO |PAV )?TIPO?', 'Pavimento tipo', 100000, 0),
    (r'COB(?:ERTURA)?', 'Cobertura', 200000, 0))]
_ZERO = {'Subsolo {}': 'SUBSOLO', 'Pavimento {}': 'TER', 'Pavimento tipo {}': 'TIPO'}


def plain(text):
    """Texto sem acento, sem ordinal e em maiúsculas, para comparar nomes."""
    text = unicodedata.normalize('NFD', re.sub('[ºª°.]', ' ', str(text)))
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).upper().split())


def known(text):
    """(nome, ordem) de um pavimento conhecido, ou None."""
    text = plain(text)
    for form, name, order, step in _FORMS:
        found = form.fullmatch(text)
        if not found:
            continue
        if not form.groups:
            return name, order
        number = int(next(g for g in found.groups() if g))
        return (name.format(number), order+step*number) if number else known(_ZERO[name])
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


def _same(names, name):
    """O nome da lista que é o mesmo pavimento, escrito de qualquer jeito."""
    return next((other for other in names if plain(other) == plain(name)), None)


def place(db, project, name, after=None):
    """Nome e ordem de um pavimento no projeto.

    Fica o nome que o projeto já usa, mesmo escrito de outro jeito. O pavimento com intervalo (o tipo,
    do 2º ao 10º) fica no lugar do primeiro pavimento dele. ``after`` só vale para nome livre: o
    pavimento que vem antes dele, ou '' para ser o primeiro.
    """
    name = ' '.join(str(name).split())
    if not name or plain(name) == plain(NONE):
        return '', 0
    if len(name) > 60:
        raise ValueError('Pavimento: use até 60 caracteres.')
    used = in_use(db, project)
    found = known(name)
    same = _same(used, name) or (_same(used, found[0]) if found else None)
    if same and (found or after is None):
        return same, used[same]
    if found or after is None:
        name, order = found or (name, None)
        sequence = _sequence(name, _span(_kept(db, project, SPANS, name)))
        if sequence is not None or found:
            return name, order if sequence is None else sequence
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


def options(db, project, *suggestions):
    """Pavimentos para escolher: os do projeto e os usuais, até um além do maior já usado, e os sugeridos
    pelos arquivos, mesmo fora dos usuais (Pavimento tipo 1, Pavimento 12)."""
    used = in_use(db, project)

    def usual(pattern, least):
        numbers = [int(name.split()[-1]) for name in used if re.fullmatch(pattern+r' \d+', name)]
        return [f'{pattern} {n}' for n in range(1, max([least]+[n+1 for n in numbers])+1)]
    names = dict(known(name) for name in usual('Subsolo', 2)+['Térreo', 'Mezanino']+usual('Pavimento', 5)+['Cobertura']+list(suggestions) if known(name)) | used
    return sorted(names, key=names.get)


def _saved(db, project):
    row = db.execute('SELECT settings FROM projects WHERE id=?', (project,)).fetchone()
    return json.loads(row['settings'] or '{}') if row else {}


def _guarded(db, project, kind):
    """{pavimento: valor} guardado nas configurações, com o nome escrito como nas plantas.

    Grafia diferente (TIPO A, Tipo A) é o mesmo pavimento."""
    saved = _saved(db, project).get(kind)
    if not saved or not isinstance(saved, dict):
        return {}
    used = {plain(name): name for name in in_use(db, project)}
    return {used.get(plain(name), name): value for name, value in saved.items() if name}


def _kept(db, project, kind, name):
    """O valor guardado de um pavimento, pelo nome escrito de qualquer jeito, mesmo sem plantas nele."""
    saved = _saved(db, project).get(kind)
    return next((value for other, value in saved.items() if plain(other) == plain(name)), None) if isinstance(saved, dict) else None


def _span(value):
    """(de, até) de um intervalo de pavimentos, do 1º ao 999º e com o primeiro antes do último, ou None."""
    if isinstance(value, (list, tuple)) and len(value) == 2 and all(type(n) is int for n in value) and 1 <= value[0] < value[1] <= MOST:
        return tuple(value)
    return None


def _sequence(name, span):
    """Ordem de um pavimento com intervalo: a do primeiro pavimento dele. Subsolo fica onde está."""
    if not span or plain(name).startswith('SUB'):
        return None
    return known(f'PAVIMENTO {span[0]}')[1]


def interval(span):
    """O intervalo como sai na API e na exportação: {'de', 'ate'} ou None."""
    return {'de': span[0], 'ate': span[1]} if span else None


def repeats(db, project):
    """{pavimento: vezes} dos pavimentos que se repetem. Os que não estão aqui contam uma vez."""
    return {name: n for name, n in _guarded(db, project, REPEATS).items() if type(n) is int and 1 < n <= MOST}


def spans(db, project):
    """{pavimento: (de, até)} dos pavimentos com intervalo: o tipo vale do 1º ao 10º pavimento."""
    return {name: span for name, span in ((name, _span(value)) for name, value in _guarded(db, project, SPANS).items()) if span}


def serves(db, project, name):
    """Os andares que um pavimento repetido atende um a um: o tipo do 7º ao 10º, contado 4 vezes, atende o
    7, o 8, o 9 e o 10. Sem intervalo, ou com menos vezes que andares, não se sabe quais: lista vazia."""
    span, times = spans(db, project).get(name), repeats(db, project).get(name, 1)
    return list(range(span[0], span[1]+1)) if span and times == span[1]-span[0]+1 else []


def repeat(db, project, name, times, span=KEEP):
    """Quantas vezes um pavimento do projeto se repete e, se quiser, de qual a qual pavimento (o tipo, do 2º
    ao 10º). 1 volta a contar uma vez. Devolve (nome, antes, depois), antes e depois como {repeticoes, intervalo}.

    Vale pelo nome do pavimento: a planta que entra nele passa a contar as mesmas vezes, e a repetição
    fica guardada mesmo que o pavimento fique um tempo sem plantas. Com intervalo, as vezes vão de 2 até
    os pavimentos dele (menos, se não forem seguidos), e o pavimento vai para o lugar do primeiro na
    sequência do prédio. Sem ``span``, o intervalo fica; com None, sai."""
    if type(times) is not int or not 1 <= times <= MOST:
        raise ValueError(f'Repetições: use um número inteiro de 1 a {MOST}.')
    if span is not KEEP and span is not None:
        span = _span((span.get('de'), span.get('ate'))) if isinstance(span, dict) and set(span) == {'de', 'ate'} else None
        if not span:
            raise ValueError(f'Intervalo: do 1º ao {MOST}º pavimento, o primeiro antes do último.')
    name = ' '.join(name.split()) if isinstance(name, str) else ''
    same = _same(in_use(db, project), name) if name else None
    if not same:
        raise ValueError('Escolha um pavimento do projeto. Plantas sem pavimento contam uma vez.')
    current = spans(db, project).get(same)
    if span is KEEP:
        span = current if times > 1 else None
    if span and not 2 <= times <= span[1]-span[0]+1:
        raise ValueError(f'Do {span[0]}º ao {span[1]}º são {span[1]-span[0]+1} pavimentos: conte de 2 a {span[1]-span[0]+1} vezes, ou apague o intervalo.')
    before = {'repeticoes': repeats(db, project).get(same, 1), 'intervalo': interval(current)}
    saved = _saved(db, project)

    def others(kind):
        stored = saved.get(kind)
        return {other: value for other, value in (stored if isinstance(stored, dict) else {}).items() if plain(other) != plain(same)}
    repeated, spanned = others(REPEATS), others(SPANS)
    if times > 1:
        repeated[same] = times
    if span:
        spanned[same] = list(span)
    db.execute('UPDATE projects SET settings=? WHERE id=?', (json.dumps(dict(saved, **{REPEATS: repeated, SPANS: spanned})), project))
    if span != current:
        # Na sequência do prédio pelo intervalo; sem ele, um nome conhecido volta ao seu lugar.
        order = _sequence(same, span) if span else (known(same) or (None, None))[1]
        if order is not None:
            db.execute('UPDATE files SET pavimento_ordem=? WHERE project_id=? AND pavimento=?', (order, project, same))
    return same, before, {'repeticoes': times, 'intervalo': interval(span)}


def rename(db, project, name, new):
    """Troca o nome de um pavimento em todas as plantas dele, como o título da planta diz (Pavimento tipo
    passa a Pavimento tipo 1). As vezes e o intervalo vão junto. Devolve (nome de antes, nome novo).

    Um nome que o projeto já usa em outro pavimento é recusado: juntar dois pavimentos é mover as plantas,
    uma a uma, pelo menu de cada planta."""
    used = in_use(db, project)
    same = _same(used, name) if isinstance(name, str) else None
    if not same:
        raise ValueError('Escolha um pavimento do projeto. Plantas sem pavimento contam uma vez.')
    target = place(db, project, new)[0] if isinstance(new, str) else ''
    if not target:
        raise ValueError('Dê um nome ao pavimento. Para tirar uma planta dele, use o menu da planta.')
    if target == same:
        return same, same
    if target in used:
        raise ValueError(f'O projeto já tem o pavimento {target}. Para juntar os dois, mova as plantas pelo menu de cada uma.')
    saved = _saved(db, project)
    for kind in (REPEATS, SPANS):
        stored = saved.get(kind) if isinstance(saved.get(kind), dict) else {}
        value = next((value for other, value in stored.items() if plain(other) == plain(same)), None)
        stored = {other: value for other, value in stored.items() if plain(other) not in {plain(same), plain(target)}}
        if value is not None:
            stored[target] = value
        saved[kind] = stored
    db.execute('UPDATE projects SET settings=? WHERE id=?', (json.dumps(saved), project))
    # Com intervalo, no lugar do primeiro pavimento dele; sem, o nome conhecido no seu, o livre onde estava.
    order = _sequence(target, _span(saved[SPANS].get(target)))
    if order is None:
        order = (known(target) or (None, used[same]))[1]
    db.execute('UPDATE files SET pavimento=?,pavimento_ordem=? WHERE project_id=? AND pavimento=?', (target, order, project, same))
    return same, target


def fill(db):
    """Plantas de versões anteriores recebem o pavimento escrito no código do arquivo."""
    changed = []
    for row in db.execute('SELECT id,project_id,name FROM files').fetchall():
        found = known(suggest(row['name']))
        if found:
            db.execute('UPDATE files SET pavimento=?,pavimento_ordem=? WHERE id=?', (*found, row['id']))
            changed.append((row['project_id'], row['id'], row['name'], found[0]))
    return changed
