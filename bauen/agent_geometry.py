"""Closed outlines and coordinates used by the PDF sheet agents."""
from collections import Counter, defaultdict
from math import floor, hypot

import fitz

from .zones import inside


def outlines(items):
    curves = []
    for item in items:
        kind = item[0]
        if kind == 're':
            yield 'Retângulo', fitz.Rect(item[1])
        elif kind == 'qu':
            yield 'Quadrilátero', fitz.Quad(item[1]).rect
        if kind != 'c' or (curves and hypot(*(a - b for a, b in zip(curves[-1][-1], item[1]))) >= .3):
            curves.clear()
        if kind != 'c':
            continue
        curves.append(item)
        if len(curves) == 4:
            if hypot(*(a - b for a, b in zip(curves[0][1], item[-1]))) < .3:
                # Four Bézier curves form the outline. Endpoints alone can miss extrema.
                xs, ys = zip(*(p for curve in curves for p in curve[1:]))
                bounds = fitz.Rect(min(xs), min(ys), max(xs), max(ys))
                yield 'Curva fechada', bounds
                curves.clear()
            else:
                curves.pop(0)


class SheetSpace:
    """Visible CropBox in display orientation, with persisted x/y normalized to 0..1."""

    def __init__(self, page):
        self.width = page.rect.width
        self.height = page.rect.height
        self.rotation = page.rotation_matrix
        self.cropbox = tuple(page.cropbox)

    def position(self, box):
        rect = fitz.Rect(box) * self.rotation
        return dict(x=(rect.x0 + rect.x1) / (2 * self.width),
                    y=(rect.y0 + rect.y1) / (2 * self.height),
                    w=rect.width, h=rect.height)

    def contains(self, point, masks):
        return (0 <= point['x'] <= 1 and 0 <= point['y'] <= 1
                and not inside(masks, point['x'], point['y']))

    def describe(self):
        return dict(space='cropbox-rotated-normalized', width_pt=self.width,
                    height_pt=self.height, cropbox_pt=self.cropbox,
                    rotation_matrix=tuple(self.rotation))


def vector_outlines(paths, space, masks):
    shapes = []
    ignored = Counter()
    for path in paths:
        color = path.get('color') or path.get('fill') or ()
        if color and min(color) > .93:
            ignored['traçado_claro'] += 1
            continue
        found = False
        for family, bounds in outlines(path['items']):
            found = True
            point = space.position(bounds)
            if not 3 <= min(point['w'], point['h']) <= max(point['w'], point['h']) <= 30:
                ignored['contorno_fora_da_faixa'] += 1
            elif not space.contains(point, masks):
                ignored['contorno_fora_da_area'] += 1
            else:
                size = sorted((round(point['w']), round(point['h'])))
                signature = (family, *size, tuple(round(v, 1) for v in color))
                primary = len(path['items']) == (4 if family == 'Curva fechada' else 1) and family != 'Quadrilátero'
                source = 'Contorno vetorial' if primary else 'Rebusca vetorial'
                shapes.append(dict(point, signature=signature, origin=source))
        if not found:
            ignored['traçado_sem_contorno_reconhecido'] += 1
    return shapes, ignored


def distinct_outlines(shapes, width, height):
    """Keep the outer outline of coincident same-ink shapes without chaining neighbours."""
    # This radius caps centring tolerance in PDF points, independent of page scale.
    cell_size = .5
    cells = defaultdict(list)
    retained = set()
    order = sorted(range(len(shapes)), key=lambda i: -shapes[i]['w'] * shapes[i]['h'])
    for index in order:
        shape = shapes[index]
        x, y = shape['x'] * width, shape['y'] * height
        col, row = floor(x / cell_size), floor(y / cell_size)
        family, _, _, color = shape['signature']
        radius = min(cell_size, min(shape['w'], shape['h']) * .075)
        neighbours = (other for a in range(col - 1, col + 2)
                      for b in range(row - 1, row + 2)
                      for other in cells.get((a, b, family, color), ()))
        if any(hypot(x - other['x'] * width, y - other['y'] * height) <= radius
               and shape['w'] <= other['w'] + .2 and shape['h'] <= other['h'] + .2
               for other in neighbours):
            continue
        retained.add(index)
        cells[col, row, family, color].append(shape)
    return [shape for index, shape in enumerate(shapes) if index in retained]
