"""Etiqueta de texto ao lado do símbolo (TM1, DF-012…): confirma ou desempata um achado.

A etiqueta da amostra dá o padrão esperado: TM1 vira TM#. Um achado com etiqueta do
mesmo padrão sobe; com etiqueta de outro equipamento fica Divergente; sem etiqueta
desce um pouco. Nada é confirmado aqui: tudo segue Pendente.
"""
import math
import re

import numpy as np

from .nomenclature_codes import code_for
from .sheet import Grid

MARGIN = .06                   # Quanto a etiqueta certa pode resgatar abaixo da sensibilidade.
BONUS, MISSING, CONFLICT = .03, .05, .10
_tag = re.compile(r'(?=.*[A-ZÀ-ÖÙ-Ý])[A-ZÀ-ÖÙ-Ý0-9][A-ZÀ-ÖÙ-Ý0-9./_-]{0,11}')   # Sem Ø e ×: são medidas.


def reading_score(confidence, with_symbol):
    """Pontuação de um achado que veio do texto: sem símbolo ao lado, nunca passa de 70%."""
    return round(max(0., min(100., float(confidence or 0)))/100*(.98 if with_symbol else .70), 4)


def clean(text):
    return re.sub(r'\s+', '', str(text or '')).upper().strip('.,;:()[]{}<>|-_/')


def pattern(text):
    """TM1 → TM#, DF-012 → DF-#. Vazio quando o texto não serve de etiqueta."""
    value = clean(text)
    return re.sub(r'\d+', '#', value) if _tag.fullmatch(value) else ''


def _gap(word, x, y, half):
    """Distância entre o quadro do texto e o do símbolo; zero quando se tocam."""
    return math.hypot(max(0., abs(word['x']-x)-word['w']/2-half), max(0., abs(word['y']-y)-word['h']/2-half))


def _reach(word):
    return max(5., 1.6*min(word['w'], word['h']))


def beside(words, x, y, half):
    """Etiqueta mais próxima de um símbolo, na mesma unidade do desenho; None quando não há."""
    near = []
    for word in words:
        if abs(word['x']-x) > half+word['w']+40 or abs(word['y']-y) > half+word['h']+40:
            continue
        gap = _gap(word, x, y, half)
        if gap <= _reach(word) and pattern(word['text']):
            # Etiqueta numerada identifica melhor do que uma palavra solta perto do símbolo.
            near.append(('#' not in pattern(word['text']), gap, math.hypot(word['x']-x, word['y']-y), word))
    return min(near, key=lambda n: n[:3])[3] if near else None


def assign(words, places, sample):
    """Uma etiqueta por lugar (x, y, meio lado) e um lugar por etiqueta, das mais próximas para as mais distantes."""
    wanted = pattern(sample['text'])
    tags = [w for w in words if '#' in pattern(w['text']) or pattern(w['text']) == wanted]
    if not tags or not places:
        return {}
    centres = np.array([(w['x'], w['y']) for w in tags], float)
    half = np.array([p[2] for p in places], float)
    size = max(max(w['w'], w['h']) for w in tags)
    q, f = Grid(centres, max(4., size)).pairs(np.array([p[:2] for p in places], float), half+size/2+max(_reach(w) for w in tags))
    pairs = []
    for i, j in zip(q.tolist(), f.tolist()):
        x, y, side = places[i]
        gap = _gap(tags[j], x, y, side)
        if gap <= _reach(tags[j]):
            pairs.append((pattern(tags[j]['text']) != wanted, round(gap, 2), math.hypot(tags[j]['x']-x, tags[j]['y']-y), i, j))
    owner, used = {}, set()
    for _, gap, distance, i, j in sorted(pairs):
        if i not in owner and j not in used:
            owner[i] = (tags[j], distance)
            used.add(j)
    return owner


def judge(matches, places, words, sample, rules, category, min_score, page=None, source='pdf-text'):
    """Aplica a etiqueta aos achados: nota nova, resultado da conferência e os que a etiqueta não salva saem.

    ``page`` é o tamanho da folha, para guardar a posição da etiqueta de 0 a 1.
    """
    wanted = pattern(sample['text'])
    owner, out = assign(words, places, sample), []
    for i, match in enumerate(matches):
        word, distance = owner.get(i, (None, 0))
        rule = code_for(word['text'], rules) if word else None
        accepted = rule and category in (rule['category_id'], *rule['compatible_categories'])
        if word is None:
            outcome, score = None, match['score']-MISSING
        elif pattern(word['text']) == wanted and (rule is None or accepted):
            outcome, score = 'matched', min(1., match['score']+BONUS)
        else:
            outcome, score = 'conflict', match['score']-CONFLICT
        if outcome != 'matched' and match['score'] < min_score:
            continue
        match = dict(match, symbol_score=match['score'], score=round(max(min_score if match['score'] >= min_score else .65, score), 4))
        if word:
            match['label'] = {'code': clean(word['text']), 'pattern': pattern(word['text']), 'expected': wanted, 'outcome': outcome,
                              'source': source, 'confidence': 100., 'distance_pt': round(distance, 2),
                              'family': rule['family'] if rule else None, 'points_rj45': rule['points_rj45'] if rule else 0,
                              'category_from_text': rule['category_id'] if rule else None,
                              'compatible_categories': rule['compatible_categories'] if rule else [],
                              'review_required': outcome != 'matched'}
            if page:
                match['label'].update(label_x=round(word['x']/page[0], 7), label_y=round(word['y']/page[1], 7))
        out.append(match)
    return out
