"""Pavimento tipo lido na planta: o título diz se a planta é de pavimento tipo e, às vezes, de qual a
qual pavimento ela vale.

Contam títulos como 'PLANTA DO PAVIMENTO TIPO', 'PAVIMENTO TIPO 1 – 1º AO 10º PAVIMENTO',
'PLANTA BAIXA - TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO', 'PAV. TIPO (2º AO 15º)', 'PLANTA DO 2º AO
10º PAVIMENTO (TIPO)', 'PAVIMENTO TIPO (10X)' e 'PAVIMENTO TIPO PAR (2º, 4º E 6º)'; o intervalo
também vale logo abaixo do título, em outro texto. O título do desenho e o do carimbo (canto de
baixo, à direita da folha) valem igual; a leitura diz onde encontrou. Ficam de fora os que só falam
do tipo: a projeção dele na planta do térreo, 'ver planta do pavimento tipo', o andar com planta
própria ('PLANTA DO 2º PAVIMENTO TIPO BAIXO') e a legenda ('condulete tipo E'). A leitura é uma
sugestão: o usuário confirma ou corrige.
"""
import re
from dataclasses import dataclass

import ezdxf
import fitz

from .floors import plain

HIGHEST = 200    # andares: número maior é outra coisa (escala, código da prancha)
LONGEST = 120    # caracteres do trecho mostrado ao usuário
TEXTS = 50000    # textos lidos de um desenho
CORNER = (.5, .6)  # o carimbo começa depois da metade da largura e de 60% da altura da folha

# Tudo depois de plain(): maiúsculas, sem acento, sem º/ª/°/ponto, um espaço entre as palavras.
_FLOOR = r'(?:PAVIMENTOS?|PAVTOS?|PAV|ANDAR(?:ES)?)'
# Só o plural conta andares: '10 PAVIMENTOS' são dez, '7 PAVIMENTO' (o 7º, sem o º) é um só.
_FLOORS = r'(?:PAVIMENTOS|PAVTOS|ANDARES)'
# Entre as palavras do título: espaço, hífen ou dois-pontos ('PLANTA BAIXA - TIPO 1', 'PAVIMENTO: TIPO').
_SEP = r'(?: ?[-–—:] ?| )'
_TITLE = re.compile(rf'\b(?:{_FLOOR}|PLANTA(?: BAIXA)?)(?: D[OE]S?)?{_SEP}TIPO\b')
# 'DO 7 AO 10', '7 A 10', 'DO 7 PAVIMENTO ATE O 10'.
_RANGE = rf'\b0*(\d{{1,3}}) ?(?:{_FLOOR} )?(?:AO|A|ATE) ?(?:O )?0*(\d{{1,3}})\b'
_SPAN_FIRST = re.compile(rf'{_RANGE} {_FLOOR}\W{{0,3}}TIPO\b')
_LEADING = re.compile(r'^(?:\d{1,2} )?TIPO\b')
_SPAN = re.compile(_RANGE)
# Vírgula de lista tem espaço depois; '1,27' é decimal (área, pé-direito).
_LIST = re.compile(r'\b\d{1,3}(?: ?[,;] \d{1,3})+(?: E \d{1,3})?\b|\b\d{1,3} E \d{1,3}\b')
_TIMES = re.compile(rf'\b(\d{{1,3}}) ?X\b|\bX ?(\d{{1,3}})\b|\b(\d{{1,3}}) (?:VEZES|{_FLOORS})\b')
_AFTER_FLOOR = re.compile(rf'\W{{0,3}}{_FLOOR}\b')
# Só fala do tipo: a projeção dele, uma remissão a outra planta.
_MENTION = re.compile(r'\b(?:PROJ|PROJECAO|PROJECOES|VER|VIDE|CONFORME|IDEM|SEMELHANTE|IGUAL|LIMITE|CONTORNO)\b')
# 'PLANTA DO 2 PAVIMENTO TIPO': um andar com planta própria.
_ONE_FLOOR = re.compile(r'(?:^|\b(?:DO|NO|O|PLANTA) )\d{1,3} ?$')
# Escala, folha e carimbo não fazem parte do título.
_STOP = re.compile(r'\b(?:ESC|ESCALA|FOLHA|PRANCHA|REV|DATA|DESENHO|CLIENTE|OBRA)\b')
_NAME = re.compile(rf' ?(?:0*(\d{{1,2}})|([A-D]))\b(?![:/])(?! ?(?:{_FLOOR} )?(?:AO|A|ATE|[,;]|E) ?(?:O )?\d)')
_VARIANTS = {'PAR': 'par', 'IMPAR': 'ímpar', 'BAIXO': 'baixo', 'ALTO': 'alto', 'INFERIOR': 'inferior', 'SUPERIOR': 'superior'}
_VARIANT = re.compile(r' (' + '|'.join(_VARIANTS) + r')\b')


@dataclass
class Item:
    """Um texto da planta, como está escrito, e onde fica: página (ou folha do CAD), caixa e se está no
    carimbo."""
    text: str
    page: int
    box: tuple
    lines: int = 1
    corner: bool = False

    @property
    def height(self):
        return max(1e-6, (self.box[3]-self.box[1])/self.lines)


def _window(text):
    """O começo do texto depois do título, até a escala ou o carimbo."""
    text = text[:70]
    stop = _STOP.search(text)
    return text[:stop.start()] if stop else text


def _count(text, floor_word=False, list_floor_word=False):
    """(de, até, vezes) do intervalo, da lista de andares ou do 'N vezes' do texto, ou None.

    ``floor_word`` pede a palavra pavimento logo depois, para o título que começa por 'TIPO';
    ``list_floor_word`` pede só para a lista, que num texto vizinho pode ser outra coisa."""
    found = _SPAN.search(text)
    if found and 1 <= int(found[1]) < int(found[2]) <= HIGHEST and (not floor_word or _AFTER_FLOOR.match(text, found.end())):
        de, ate = int(found[1]), int(found[2])
        return de, ate, ate-de+1
    found = _LIST.search(text)
    if found and (not (floor_word or list_floor_word) or _AFTER_FLOOR.match(text, found.end())):
        numbers = sorted({int(n) for n in re.findall(r'\d+', found[0])})
        if len(numbers) > 1 and 1 <= numbers[0] and numbers[-1] <= HIGHEST:
            together = numbers == list(range(numbers[0], numbers[-1]+1))
            return (numbers[0], numbers[-1], len(numbers)) if together else (None, None, len(numbers))
    found = _TIMES.search(text)
    if found and (not floor_word or found[3]):
        times = int(next(g for g in found.groups() if g))
        if 1 < times <= HIGHEST:
            return None, None, times
    return None


def _named(rest):
    """Nome do pavimento pelo que vem depois de 'TIPO': Pavimento tipo, Pavimento tipo 2, Pavimento tipo baixo."""
    parts = ['Pavimento tipo']
    found = _NAME.match(rest)
    if found and (found[2] or int(found[1])):
        parts.append(found[2] or str(int(found[1])))
        rest = rest[found.end():]
    variant = _VARIANT.match(rest)
    if variant:
        parts.append(_VARIANTS[variant[1]])
    return ' '.join(parts)


def _mentioned(text, start, end):
    return bool(_MENTION.search(text[max(0, start-25):start]) or _MENTION.search(text[end:end+15]))


def _title(text):
    """(nome, contagem, é título de planta) do pavimento tipo de um texto já em plain(), ou None."""
    found = _SPAN_FIRST.search(text)
    if found and not _mentioned(text, *found.span()) and 1 <= int(found[1]) < int(found[2]) <= HIGHEST:
        de, ate = int(found[1]), int(found[2])
        return _named(text[found.end():]), (de, ate, ate-de+1), 'PLANTA' in text[:found.start()]
    for found in _TITLE.finditer(text):
        start, end = found.span()
        if _mentioned(text, start, end) or _ONE_FLOOR.search(text[:start]):
            continue
        rest = text[end:]
        return _named(rest), _count(_window(rest)), 'PLANTA' in text[:end]
    found = _LEADING.search(text)
    if found:
        rest = text[found.end():]
        count = _count(_window(rest), floor_word=True)
        if count:
            return _named(rest), count, False
    return None


def _close(one, other):
    """Os dois textos estão um logo acima ou abaixo do outro, na mesma página."""
    if one.page != other.page:
        return False
    height = max(one.height, other.height)
    gap = max(0, max(one.box[1], other.box[1])-min(one.box[3], other.box[3]))
    overlap = min(one.box[2], other.box[2])-max(one.box[0], other.box[0])
    return gap <= 2.5*height and overlap > -3*height


def _subtitle(item, items):
    """A contagem que está num texto curto logo junto do título, e esse texto; ou (None, None)."""
    near = sorted((other for other in items if other is not item and _close(item, other)),
                  key=lambda other: abs(other.box[1]-item.box[1]))
    for other in near:
        text = plain(other.text)
        if len(text.split()) <= 8 and not _TITLE.search(text) and not _MENTION.search(text):
            count = _count(_window(text), list_floor_word=True)
            if count:
                return count, other
    return None, None


def find(items):
    """O pavimento tipo que os textos da planta dizem, ou None.

    {'pavimento': nome sugerido, 'intervalo': {'de','ate'} ou None, 'repeticoes': vezes ou None,
    'trecho': o que está escrito, 'onde': ['titulo', 'carimbo'], os lugares em que está escrito}.
    Com mais de um título, vale o que diz mais: intervalo, depois vezes, depois título de planta e,
    por fim, a letra maior."""
    best, read = None, []
    for item in items:
        found = _title(plain(item.text))
        if not found:
            continue
        name, count, planta = found
        written = item.text
        if not count:
            count, other = _subtitle(item, items)
            if other:
                written = f'{item.text} {other.text}'
        read.append(((name, count), item.corner))
        score = ((3 if count and count[0] else 2 if count else 0)+planta, item.height)
        if best is None or score > best[0]:
            best = (score, name, count, written)
    if best is None:
        return None
    _, name, count, written = best
    corners = {corner for said, corner in read if said == (name, count)}
    de, ate, times = count or (None, None, None)
    return {'pavimento': name, 'intervalo': {'de': de, 'ate': ate} if de else None, 'repeticoes': times,
            'trecho': ' '.join(written.split())[:LONGEST],
            'onde': [place for place, corner in (('titulo', False), ('carimbo', True)) if corner in corners]}


def from_pdf(path):
    """O pavimento tipo dos textos de um PDF, bloco a bloco, com a folha como ela aparece: numa página
    girada, o texto deitado no arquivo fica de pé, e o carimbo, no canto de baixo à direita."""
    items = []
    with fitz.open(path) as doc:
        for number, page in enumerate(doc):
            turn, width, height = page.rotation_matrix, page.rect.width, page.rect.height
            for x0, y0, x1, y1, text, _, kind in page.get_text('blocks'):
                if kind == 0 and text.strip():
                    box = fitz.Rect(x0, y0, x1, y1)*turn
                    corner = box.x0 >= width*CORNER[0] and box.y0 >= height*CORNER[1]
                    items.append(Item(text, number, tuple(box), text.strip().count('\n')+1, corner))
    return find(items)


def from_dxf(doc):
    """O pavimento tipo dos textos de um desenho: Model Space e folhas, com os atributos de cada bloco juntos."""
    items = []
    for number, layout in enumerate(doc.layouts):
        for entity in layout.query('TEXT MTEXT INSERT'):
            if len(items) >= TEXTS:
                break
            kind = entity.dxftype()
            if kind == 'INSERT':
                attribs = [a for a in entity.attribs if a.dxf.text.strip()]
                if not attribs:
                    continue
                text, height = ' '.join(a.dxf.text for a in attribs), max(a.dxf.get('height', 1) for a in attribs)
            elif kind == 'MTEXT':
                text, height = entity.plain_text(), entity.dxf.get('char_height', 1)
            else:
                text, height = entity.dxf.text, entity.dxf.get('height', 1)
            if not text.strip():
                continue
            lines = text.strip().count('\n')+1
            width = max(len(line) for line in text.split('\n'))*height*.6
            x, y = entity.dxf.insert.x, entity.dxf.insert.y
            # Caixa com y para baixo, como no PDF: o texto desce a partir do ponto de inserção.
            items.append(Item(text, number, (x, -y-height, x+width, -y+height*(lines-1)), lines))
    _corner(items)
    return find(items)


def _corner(items):
    """Marca o carimbo de um desenho, que não tem folha: o canto de baixo à direita da área que os textos
    de cada folha (layout) ocupam."""
    for page in {item.page for item in items}:
        mine = [item for item in items if item.page == page]
        left, top = min(item.box[0] for item in mine), min(item.box[1] for item in mine)
        right, bottom = max(item.box[2] for item in mine), max(item.box[3] for item in mine)
        for item in mine:
            item.corner = item.box[0] >= left+(right-left)*CORNER[0] and item.box[1] >= top+(bottom-top)*CORNER[1]


def safe(read_texts, source):
    """``read_texts(source)``, ou None se não der para ler: a leitura é só sugestão e não impede nada."""
    try:
        return read_texts(source)
    except Exception:  # noqa: BLE001 - qualquer falha de leitura vira "sem sugestão"
        return None


def read(row):
    """O pavimento tipo de uma planta já no projeto (linha de files), ou None."""
    if row['kind'] == 'pdf':
        return safe(from_pdf, row['path'])
    path = row['converted_path'] or (row['path'] if row['kind'] == 'dxf' else None)
    return safe(lambda path: from_dxf(ezdxf.readfile(path)), path) if path else None
