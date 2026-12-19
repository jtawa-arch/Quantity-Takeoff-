"""Busca de símbolos iguais no PDF: traços, imagem, folha mista, cache e etiqueta ao lado."""
import json
import math
from pathlib import Path
import random
import tempfile
import unittest
from unittest.mock import patch

import fitz

from bauen import labels
from bauen.evaluation import match_points
from bauen.storage import digest
from bauen.symbol_search import search, search_labelled
from bauen.sheet import open_sheet

from benchmarks.fixtures import glyph, fixture, BLUE

W, H = 360, 250                                    # Folha do exemplo de benchmarks/fixtures.py
SAMPLE = dict(x=35/W, y=40/H, width=20/W, height=20/H)
WHOLE = fitz.Matrix(3, 3)


def entry(path, page=0):
    return path, digest(path), page


def box(page, *corners):
    """Retângulo do desenho na folha como ela aparece, de 0 a 1."""
    r = fitz.Rect(*corners)*page.rotation_matrix
    return dict(x=r.x0/page.rect.width, y=r.y0/page.rect.height, width=r.width/page.rect.width, height=r.height/page.rect.height)


def detector(page, x, y, color=(1, 0, 0)):
    page.draw_circle((x, y), 9, color=color, width=3)
    page.draw_line((x, y+9), (x, y+19), color=color, width=3)


def scanned(source, target, turn=0):
    """A mesma folha como digitalização: só imagem, sem nenhum traço."""
    with fitz.open(source) as doc, fitz.open() as out:
        page = out.new_page(width=doc[0].rect.width, height=doc[0].rect.height)
        page.insert_image(page.rect, stream=doc[0].get_pixmap(matrix=WHOLE, alpha=False).tobytes('png'))
        page.set_rotation(turn)
        out.save(target)


class SearchCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def draw(self, name, width, height, paint, turn=0):
        """Cria um PDF; ``paint`` recebe a página. Devolve o caminho."""
        path = self.folder/name
        with fitz.open() as doc:
            page = doc.new_page(width=width, height=height)
            paint(page)
            page.set_rotation(turn)
            doc.save(path)
        return path

    def near(self, found, width, height, points, tolerance=.6):
        """Confere que os achados são exatamente os pontos esperados."""
        pairs = match_points([dict(x=x/width, y=y/height) for x, y in points], found, width, height, tolerance)
        self.assertEqual((len(pairs), len(found)), (len(points), len(points)), [(round(m['x']*width, 1), round(m['y']*height, 1)) for m in found])


class VectorTests(SearchCase):
    def test_rotation_scale_grouping_and_look_alikes(self):
        path = self.folder/'shapes.pdf'
        expected = fixture(path)
        found = search(entry(path), SAMPLE, entry(path))
        # Espelhado, com traço a mais e incompleto ficam de fora.
        self.near(found, W, H, [(x, y) for x, y, _, _ in expected])
        self.assertEqual((found.report['layer'], found.report['raster']), ('vector', 0))
        self.assertTrue(any(abs(m['angle']-37) < .5 for m in found))
        self.assertTrue(any(abs(m['scale']-1.18) < .02 for m in found))
        self.assertTrue(all(0 <= m['score'] <= 1 and m['method'] == 'vector-signature' for m in found))
        part = search(entry(path), SAMPLE, entry(path), region=dict(x=0, y=.3, width=.5, height=.4))
        self.assertEqual(len(part), 3)

    def test_complete_drawing_with_extra_ink_is_set_apart(self):
        # O desenho inteiro com traço a mais não é achado; vai à parte, para alguém conferir.
        def sirene(page, x, y):
            page.draw_circle((x, y), 7, color=BLUE, width=.6)
            page.draw_polyline([(x-4, y-3), (x+4, y-3), (x+2, y+1), (x-2, y+1), (x-4, y-3)], color=BLUE, width=.6)
            page.draw_line((x-5, y-5), (x-8, y-8), color=BLUE, width=.6)
            page.draw_line((x+5, y-5), (x+8, y-8), color=BLUE, width=.6)

        def paint(page):
            for x, y in ((50, 50), (120, 50), (190, 50), (250, 120)):
                sirene(page, x, y)
            page.draw_rect((113, 57, 127, 71), color=BLUE, width=.6)       # Outro símbolo encostado embaixo.
            page.draw_rect((182, 42, 198, 58), color=BLUE, width=.6)       # Dentro de um quadrado: outro símbolo.
        path = self.draw('stacked.pdf', 300, 200, paint)
        found = search(entry(path), dict(x=40/300, y=40/200, width=20/300, height=20/200), entry(path))
        self.near(found, 300, 200, [(50, 50), (250, 120)])
        self.near(found.report['quase'], 300, 200, [(120, 50), (190, 50)])
        self.assertTrue(all(m['near'] and m['coverage'] >= .97 and m['precision'] < .975 for m in found.report['quase']))

    def test_sample_from_another_drawing(self):
        origin = self.draw('origin.pdf', 200, 200, lambda p: glyph(p, 40, 40, grouped=True))

        def floor(page):
            glyph(page, 110, 80, 37, 1.1, reverse=True)
            glyph(page, 160, 80, 90)
            glyph(page, 250, 80, mirror=True)
        target = self.draw('floor.pdf', 450, 300, floor)
        found = search(entry(origin), dict(x=.14, y=.14, width=.12, height=.12), entry(target))
        self.near(found, 450, 300, [(110, 80), (160, 80)])

    def test_page_rotation_and_symbol_rotation_are_composed(self):
        def paint(page):
            glyph(page, 40, 50)
            glyph(page, 170, 100, 37, grouped=True)
        for turn in (90, 180, 270):
            with self.subTest(turn=turn):
                path = self.draw(f'turn{turn}.pdf', 300, 200, paint, turn)
                with fitz.open(path) as doc:
                    page = doc[0]
                    sample = box(page, 30, 40, 50, 60)
                    size = page.rect.width, page.rect.height
                    places = [tuple(fitz.Point(*c)*page.rotation_matrix) for c in ((40, 50), (170, 100))]
                self.near(search(entry(path), sample, entry(path)), *size, places)

    def test_inner_stroke_closing_fill_and_colour_tell_symbols_apart(self):
        def curves(page):
            for x in (40, 100, 160):
                page.draw_circle((x, 50), 7, color=BLUE)
            page.draw_line((156, 50), (164, 50), color=BLUE)
            page.draw_circle((220, 50), 7, color=(0, 0, 0))
        path = self.draw('curves.pdf', 260, 150, curves)
        self.near(search(entry(path), dict(x=30/260, y=40/150, width=20/260, height=20/150), entry(path)), 260, 150, [(40, 50), (100, 50)])

        def closed(page):
            for x, shut, fill in [(40, True, None), (110, True, None), (180, False, None), (250, True, BLUE)]:
                shape = page.new_shape()
                shape.draw_line((x-8, 45), (x+8, 45))
                shape.draw_line((x+8, 45), (x, 60))
                shape.finish(color=BLUE, fill=fill, closePath=shut)
                shape.commit()
        path = self.draw('closed.pdf', 300, 180, closed)
        found = search(entry(path), dict(x=29/300, y=41/180, width=23/300, height=23/180), entry(path))
        self.assertEqual({round(m['x']*300) for m in found}, {40, 110})

    def test_rectangle_command_equals_separate_lines(self):
        def paint(page):
            page.draw_rect(fitz.Rect(32, 44, 48, 56), color=BLUE)
            for a, b in [((36, 47), (36, 53)), ((36, 53), (43, 53)), ((43, 53), (46, 50))]:
                page.draw_line(a, b, color=BLUE)
            glyph(page, 120, 50, reverse=True)
        path = self.draw('rectangles.pdf', 300, 200, paint)
        self.near(search(entry(path), dict(x=30/300, y=40/200, width=20/300, height=20/200), entry(path)), 300, 200, [(40, 50), (120, 50)])

    def test_each_stroke_belongs_to_one_result(self):
        """Em sensibilidade baixa, o mesmo círculo lido em outro giro não vira outro equipamento."""
        places = [(60, 60), (160, 60), (60, 180), (160, 180), (182, 180)]

        def paint(page):
            for x, y in places:
                detector(page, x, y)
        path = self.draw('stems.pdf', 400, 300, paint)
        for score in (.65, .74, .80):
            for x, y in places[:4]:
                found = search(entry(path), dict(x=(x-12)/400, y=(y-12)/300, width=24/400, height=34/300), entry(path), score)
                self.near(found, 400, 300, [(a, b+5) for a, b in places])

    def test_small_drift_between_copies(self):
        places = [(45, 60), (78, 60), (175, 60), (45, 160), (175, 160)]

        def paint(page):
            for n, (x, y) in enumerate(places):
                shift = 0 if n == 0 else (.12 if n % 2 else -.18)
                color = (0, .10, 1) if n % 2 else (0, .08, .97)
                for a, b in [((x-7, y-6), (x+7+shift, y-6)), ((x+7, y-6), (x+7, y+6+shift)), ((x+7, y+6), (x-7-shift, y+6)),
                             ((x-7, y+6), (x-7, y-6-shift)), ((x-4, y), (x+4, y+shift))]:
                    page.draw_line(a, b, color=color, width=.6)
            for a, b in [((240, 60), (254, 60)), ((254, 60), (254, 72)), ((254, 72), (240, 72)), ((240, 72), (240, 60)), ((243, 66), (251, 66))]:
                page.draw_line(a, b, color=(1, 0, 0), width=.6)
        path = self.draw('drift.pdf', 340, 260, paint)
        self.near(search(entry(path), dict(x=35/340, y=50/260, width=20/340, height=20/260), entry(path)), 340, 260, places)

    def test_twelve_symbols_on_one_rotated_page(self):
        palette = [(.18, .18, .18), (.48, .48, .48), (1, 0, 0), (0, .55, .95), (0, .7, .1), (.9, .45, 0),
                   (.65, 0, .7), (.9, 0, .5), (0, .65, .7), (.65, .3, 0), (.45, .8, .05), (0, .2, .65)]
        origins = [(35+i % 4*238, 30+i//4*205) for i in range(12)]

        def paint(page):
            for i, (color, (left, top)) in enumerate(zip(palette, origins)):
                wide = 14+i*.23
                for n in range(3):
                    x, y = left+n*57, top+n*43
                    for a, b in [((0, 0), (wide, 0)), ((wide, 0), (wide, 12)), ((wide, 12), (0, 12)), ((0, 12), (0, 0)), ((2, 4), (12, 8+i*.23))]:
                        page.draw_line((x+a[0], y+a[1]), (x+b[0], y+b[1]), color=color, width=.7)
        path = self.draw('twelve.pdf', 970, 650, paint, 270)
        with fitz.open(path) as doc:
            samples = [box(doc[0], x-3, y-3, x+19, y+17) for x, y in origins]
        self.assertEqual([len(search(entry(path), sample, entry(path))) for sample in samples], [3]*12)

    def test_invisible_paint_is_not_drawing(self):
        def paint(page):
            page.draw_circle((30, 30), 7, color=BLUE, stroke_opacity=0)
            page.draw_circle((70, 30), 7, color=BLUE, fill=BLUE, stroke_opacity=0, fill_opacity=0)
        path = self.draw('invisible.pdf', 100, 100, paint)
        self.assertEqual(len(open_sheet(path, 0)), 0)

    def test_limit_is_reported(self):
        path = self.folder/'shapes.pdf'
        fixture(path)
        with patch('bauen.signature.MAX_RESULTS', 4):
            found = search(entry(path), SAMPLE, entry(path))
        self.assertTrue(found.report['truncated'])
        self.assertEqual(len(found), 4)

    def test_invalid_parameters_fail_clearly(self):
        path = self.folder/'shapes.pdf'
        fixture(path)
        for score in (None, True, float('nan'), .1):
            with self.assertRaises(ValueError):
                search(entry(path), SAMPLE, entry(path), score)
        for wrong in (dict(x=-1, y=0, width=1, height=1), dict(x=.9, y=.5, width=.5, height=.05), dict(x=0, y=0), None):
            with self.assertRaises(ValueError):
                search(entry(path), wrong, entry(path))
        with self.assertRaises(ValueError):
            search(entry(path), SAMPLE, entry(path, 5))
        with self.assertRaisesRegex(ValueError, 'vazia'):
            search(entry(path), dict(x=.9, y=.9, width=.05, height=.05), entry(path))

    def test_real_sheet_with_independent_visual_annotation(self):
        root = Path(__file__).resolve().parents[1]
        spec = json.loads((root/'benchmarks/icda_recorte.json').read_text())
        width, height = spec['width_pt'], spec['height_pt']
        if not (root/spec['file']).is_file():
            self.skipTest('Acervo opcional não instalado para o caso ICDA')
        area = lambda values: dict(zip(('x', 'y', 'width', 'height'), [v/s for v, s in zip(values, (width, height, width, height))]))
        found = search(entry(root/spec['file']), area(spec['sample_pt']), entry(root/spec['file']), region=area(spec['region_pt']))
        pairs = match_points([dict(x=x/width, y=y/height) for x, y in spec['expected_centers_pt']], found, width, height, spec['tolerance_pt'])
        self.assertEqual((len(pairs), len(found)), (5, 5))


class ImageTests(SearchCase):
    """Folha escaneada ou com figura embutida: só nesses casos a imagem é comparada."""

    def paint(self, page):
        for x, y in [(60, 60), (180, 60), (60, 200)]:
            detector(page, x, y)
        detector(page, 300, 60, (0, 0, 0))
        page.draw_circle((300, 200), 9, color=(1, 0, 0), width=3)

    def test_scanned_page_in_every_direction(self):
        origin = self.draw('vector.pdf', 400, 300, self.paint)
        for turn in (0, 90, 180, 270):
            with self.subTest(turn=turn):
                path = self.folder/f'scan{turn}.pdf'
                scanned(origin, path, turn)
                with fitz.open(path) as doc:
                    page = doc[0]
                    size = page.rect.width, page.rect.height
                    sample = box(page, 48, 48, 72, 82)
                    places = [tuple(fitz.Point(x, y+5)*page.rotation_matrix) for x, y in [(60, 60), (180, 60), (60, 200)]]
                found = search(entry(path), sample, entry(path))
                self.assertEqual(found.report['layer'], 'raster')
                self.near(found, *size, places, 3)        # Outra cor e símbolo incompleto ficam de fora.

    def test_rotated_and_resized_copies(self):
        def paint(page):
            detector(page, 60, 60)
            page.draw_circle((200, 60), 9, color=(1, 0, 0), width=3)
            page.draw_line((209, 60), (219, 60), color=(1, 0, 0), width=3)
            page.draw_circle((60, 200), 9.9, color=(1, 0, 0), width=3)
            page.draw_line((60, 209.9), (60, 220.9), color=(1, 0, 0), width=3)
        path = self.folder/'scan.pdf'
        scanned(self.draw('vector.pdf', 400, 300, paint), path)
        found = search(entry(path), dict(x=48/400, y=48/300, width=24/400, height=34/300), entry(path), .8)
        self.assertEqual(len(found), 3, found)
        self.assertTrue(any(m['angle'] in (90, 270) for m in found))
        self.assertTrue(any(m['scale'] != 1 for m in found))
        part = search(entry(path), dict(x=48/400, y=48/300, width=24/400, height=34/300), entry(path), .8, dict(x=0, y=0, width=.3, height=.5))
        self.assertEqual(len(part), 1)

    def test_thin_strokes_survive_the_reduced_image(self):
        """Traço fino cai em outros pixels a cada cópia: a imagem reduzida não pode perdê-lo."""
        shift = random.Random(4)
        places = [(30+45*(i % 12)+shift.random()*3, 30+40*(i//12)+shift.random()*3) for i in range(96)]

        def paint(page):
            for x, y in places:
                glyph(page, x, y)
        path = self.folder/'scan.pdf'
        scanned(self.draw('vector.pdf', 600, 360, paint), path)
        for n in (0, 17, 40):
            x, y = places[n]
            found = search(entry(path), dict(x=(x-11)/600, y=(y-9)/360, width=22/600, height=18/360), entry(path))
            self.assertGreaterEqual(len(found), 95)
            self.assertLessEqual(len(found), 96)

    def test_drawing_with_embedded_picture(self):
        def paint(page):
            for x, y in [(60, 60), (180, 60)]:
                detector(page, x, y)
            picture = page.get_pixmap(matrix=fitz.Matrix(4, 4), clip=fitz.Rect(30, 30, 90, 90), alpha=False).tobytes('png')
            for x, y in [(300, 60), (300, 200)]:
                page.insert_image(fitz.Rect(x-30, y-30, x+30, y+30), stream=picture)
        path = self.draw('mixed.pdf', 400, 300, paint)
        parts = []
        found = search(entry(path), dict(x=48/400, y=48/300, width=24/400, height=34/300), entry(path), publish=lambda rows: parts.append(len(rows)))
        self.near(found, 400, 300, [(60, 65), (180, 65), (300, 65), (300, 205)], 3)
        self.assertEqual((found.report['layer'], found.report['vector'], found.report['raster']), ('both', 2, 2))
        self.assertEqual((parts[0], parts[-1]), (2, 4))   # Os vetoriais aparecem antes de a imagem terminar.

    def test_vector_sample_in_scanned_drawing_and_back(self):
        vector = self.draw('vector.pdf', 400, 300, self.paint)
        scan = self.folder/'scan.pdf'
        scanned(vector, scan)
        sample = dict(x=48/400, y=48/300, width=24/400, height=34/300)
        for origin, target in ((vector, scan), (scan, vector)):
            with self.subTest(target=target.name):
                self.near(search(entry(origin), sample, entry(target)), 400, 300, [(60, 65), (180, 65), (60, 205)], 3)


class CacheTests(SearchCase):
    def test_result_is_kept_by_drawing_symbol_and_parameters(self):
        path, cache = self.folder/'shapes.pdf', self.folder/'cache'
        fixture(path)
        first = search(entry(path), SAMPLE, entry(path), cache=cache)
        self.assertFalse(first.report['cached'])
        with patch('bauen.symbol_search._layers', side_effect=AssertionError('não deveria buscar de novo')):
            shown = []
            again = search(entry(path), SAMPLE, entry(path), cache=cache, publish=shown.append)
        self.assertTrue(again.report['cached'])
        self.assertEqual((list(again), len(shown[0])), (list(first), len(first)))
        self.assertFalse(search(entry(path), SAMPLE, entry(path), .9, cache=cache).report['cached'])
        self.assertFalse(search(entry(path), SAMPLE, entry(path), region=dict(x=0, y=0, width=1, height=.5), cache=cache).report['cached'])
        with patch('bauen.symbol_search.VERSION', 'outra'):
            self.assertFalse(search(entry(path), SAMPLE, entry(path), cache=cache).report['cached'])

    def test_damaged_cache_is_ignored_and_old_results_are_dropped(self):
        path, cache = self.folder/'shapes.pdf', self.folder/'cache'
        fixture(path)
        search(entry(path), SAMPLE, entry(path), cache=cache)
        next(cache.glob('*.json')).write_text('{')
        self.assertFalse(search(entry(path), SAMPLE, entry(path), cache=cache).report['cached'])
        with patch('bauen.symbol_search.KEEP', 2):
            for score in (.8, .82, .84):
                search(entry(path), SAMPLE, entry(path), score, cache=cache)
        self.assertEqual(len(list(cache.iterdir())), 2)


RULES = [dict(pattern='DF#', category_id='SDAI-001', family='SDAI', port_mode='fixed', port_value=0, compatible_categories=['SDAI-001'], active=True),
         dict(pattern='AM#', category_id='SDAI-003', family='SDAI', port_mode='fixed', port_value=0, compatible_categories=['SDAI-003'], active=True)]


class LabelTests(SearchCase):
    """Símbolo + texto: a etiqueta confirma ou desempata, sem confirmar nada sozinha."""

    def test_patterns(self):
        cases = {'TM1': 'TM#', ' df-012 ': 'DF-#', 'DF-012,': 'DF-#', 'Ø50': '', '12': '', '': '', 'CORREDOR PRINCIPAL DO BLOCO': '', 'P1/L2': 'P#/L#'}
        self.assertEqual({text: labels.pattern(text) for text in cases}, cases)

    def paint(self, page):
        for n, x in enumerate((60, 160, 260)):
            detector(page, x, 60)
            page.insert_text((x+14, 64), f'DF{n+1}', fontsize=9)
        detector(page, 60, 180)
        page.insert_text((74, 184), 'AM1', fontsize=9)
        detector(page, 160, 180)

    def test_label_confirms_contradicts_or_is_missing(self):
        path = self.draw('labels.pdf', 400, 300, self.paint)
        found = search_labelled(entry(path), dict(x=48/400, y=48/300, width=24/400, height=34/300), entry(path), RULES, 'SDAI-001', .8)
        self.near(found, 400, 300, [(60, 65), (160, 65), (260, 65), (60, 185), (160, 185)])
        at = lambda x, y: min(found, key=lambda m: math.hypot(m['x']*400-x, m['y']*300-y))
        self.assertEqual([at(x, 65)['label']['code'] for x in (60, 160, 260)], ['DF1', 'DF2', 'DF3'])
        self.assertTrue(all(at(x, 65)['label']['outcome'] == 'matched' for x in (60, 160, 260)))
        other, alone = at(60, 185), at(160, 185)
        self.assertEqual((other['label']['outcome'], other['label']['category_from_text']), ('conflict', 'SDAI-003'))
        self.assertNotIn('label', alone)
        self.assertLess(other['score'], alone['score'])
        self.assertLess(alone['score'], at(60, 65)['score'])
        self.assertEqual(found.report['label'], dict(code='DF1', expected='DF#', matched=3, conflict=1, missing=1))

    def test_right_label_rescues_a_slightly_different_symbol(self):
        row = lambda score: dict(x=.1, y=.1, score=score)
        word = lambda text, x: dict(text=text, x=x, y=100, w=10, h=8)
        judged = lambda score, text: labels.judge([row(score)], [(100, 100, 8)], [word(text, 116)] if text else [], word('DF1', 116), RULES, 'SDAI-001', .86)
        self.assertEqual([len(judged(.82, text)) for text in ('DF7', 'AM1', '')], [1, 0, 0])
        self.assertEqual(judged(.82, 'DF7')[0]['symbol_score'], .82)

    def test_each_label_belongs_to_one_symbol(self):
        words = [dict(text='DF1', x=114, y=100, w=12, h=8), dict(text='DF2', x=214, y=100, w=12, h=8)]
        places = [(100, 100, 8), (128, 100, 8), (200, 100, 8)]
        owner = labels.assign(words, places, words[0])
        self.assertEqual({i: word['text'] for i, (word, _) in owner.items()}, {0: 'DF1', 2: 'DF2'})

    def test_sample_without_label_falls_back_to_the_symbol(self):
        path = self.draw('labels.pdf', 400, 300, self.paint)
        found = search_labelled(entry(path), dict(x=148/400, y=168/300, width=24/400, height=34/300), entry(path), RULES, 'SDAI-001', .8)
        self.assertEqual(len(found), 5)
        self.assertIsNone(found.report['label'])
        self.assertIn('só o símbolo', found.report['warnings'][0])


if __name__ == '__main__':
    unittest.main()
