"""Reconcile a single sheet with saved marks. All outputs are previews."""
from collections import defaultdict
from math import floor, hypot

from .nomenclature_codes import code_for
from .zones import inside


class Nearby:
    """Index in PDF points, independent of viewport zoom or page format."""
    radius = 4

    def __init__(self, width, height):
        self.width, self.height = width, height
        self.cells = defaultdict(list)

    def locate(self, x, y):
        return floor(x*self.width/self.radius), floor(y*self.height/self.radius)

    def add(self, item):
        self.cells[self.locate(item['x'], item['y'])].append(item)

    def neighbors(self, item):
        x, y = item['x'], item['y']
        col, row = self.locate(x, y)
        for i in range(col-1, col+2):
            for j in range(row-1, row+2):
                for other in self.cells.get((i, j), ()):
                    if hypot((other['x']-x)*self.width, (other['y']-y)*self.height) <= self.radius:
                        yield other


def disjoint_outlines(first, second):
    if not first or not second:
        return False
    return (first[2] <= second[0] or second[2] <= first[0]
            or first[3] <= second[1] or second[3] <= first[1])


def audit_page(page, groups, marks, rules, masks):
    saved = Nearby(page['width'], page['height'])
    candidates = Nearby(page['width'], page['height'])
    alerts = defaultdict(set)
    eligible_marks = []
    proposed = []

    def flag(reason, item):
        alerts[reason].add((item['x'], item['y']))

    for mark in marks:
        if inside(masks, mark['x'], mark['y']):
            if mark['status'] != 'rejected':
                flag('Marcação dentro de área excluída', mark)
            continue
        if mark['status'] != 'rejected':
            for other in saved.neighbors(mark):
                if other['status'] != 'rejected' and not disjoint_outlines(mark.get('bbox'), other.get('bbox')):
                    flag('Marcações próximas · verificar duplicidade', mark)
                    flag('Marcações próximas · verificar duplicidade', other)
            eligible_marks.append(mark)
        saved.add(mark)

    for group in groups:
        rule = code_for(group['name'], rules)
        for x, y in group['points']:
            association = page.get('associations', {}).get((x, y))
            item = dict(x=x, y=y, rule=rule, bbox=association.get('bbox') if association else None)
            if inside(masks,x,y):
                continue
            nearby = [mark for mark in saved.neighbors(item)
                      if not disjoint_outlines(item['bbox'], mark.get('bbox'))]
            if association and rule:
                label=dict(x=association['label_x'],y=association['label_y'])
                # Previous OCR-only decisions may be stored at the text anchor.
                for mark in saved.neighbors(label):
                    if mark not in nearby and not disjoint_outlines(item['bbox'], mark.get('bbox')):
                        nearby.append(mark)
            active = [m for m in nearby if m['status'] != 'rejected']
            if nearby and not active:
                continue
            if rule:
                candidates.add(item)
                compatible = {rule['category_id'], *rule['compatible_categories']}
                if any(m['category_id'] not in compatible or
                       (m['code'] and m['code'] != rule['code']) for m in active):
                    flag('Código diverge da marcação salva', item)
            if group['evidence'] == 'Associação ambígua':
                flag('Associação ambígua entre símbolo e código', item)
            elif not active:
                if group['evidence'] == 'Código e contorno próximo' and rule:
                    proposed.append(item)
                else:
                    flag('Código sem símbolo associado' if rule else 'Contorno sem classificação', item)

    clean = []
    for item in proposed:
        others = [c for c in candidates.neighbors(item)
                  if c is not item and not disjoint_outlines(item['bbox'], c['bbox'])]
        if others:
            reason = ('Códigos diferentes na mesma região' if any(c['rule']['code'] != item['rule']['code'] for c in others)
                      else 'Possível duplicidade entre candidatos')
            for candidate in [item, *others]:
                flag(reason, candidate)
        else:
            clean.append(item)
    return eligible_marks, clean, [dict(name=name, points=sorted(points)) for name,points in sorted(alerts.items())]


def quantify(marks, candidates, catalog):
    rows = {}
    def row(category):
        if category not in rows:
            name, discipline = catalog.get(category, ('Sem classificação', '—'))
            rows[category] = dict(name=name, discipline=discipline, confirmed=[], pending=[], proposed=[],
                                  proposed_ports=0)
        return rows[category]

    for mark in marks:
        row(mark['category_id'])[mark['status']].append([mark['x'],mark['y']])
    for item in candidates:
        rule = item['rule']
        entry = row(rule['category_id'])
        entry['proposed'].append([item['x'], item['y']])
        if rule['family'] == 'RJ45':
            entry['proposed_ports'] += rule['points_rj45']
    return sorted(rows.values(), key=lambda r:(r['discipline'],r['name']))
