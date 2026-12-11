import io
import math
import tempfile
import unittest
from collections import Counter
from pathlib import Path

import fitz
from PIL import Image

from bauen.graphics import render_detail
from bauen.reading_agents import analyze, read_page


RULES = [dict(pattern='TM#', category_id='TEL-RJ45', family='RJ45', port_mode='suffix')]
INK = (1, 0, 1)


def synthetic_sheet(path):
    """Known centres and independent negatives, generated without real annotations."""
    expected = []
    with fitz.open() as doc:
        page = doc.new_page(width=900, height=760)
        for number in range(108):
            for variant in range(3):
                code = f'TM{variant + 1}'
                x = 60 + (number % 12) * 65
                y = 55 + (number // 12) * 70 + 19 * variant
                half = 3 + number % 2
                expected.append((code, x, y))
                shape = page.new_shape()
                if variant == 0:
                    shape.draw_rect(fitz.Rect(x - half, y - half, x + half, y + half))
                elif variant == 1:
                    # Outer and inner closed outlines emitted in one drawing command.
                    for radius in (half + 2, half):
                        shape.draw_rect(fitz.Rect(x - radius, y - radius, x + radius, y + radius))
                else:
                    for radius in (half + 2, half):
                        shape.draw_circle((x, y), radius)
                shape.finish(color=INK, width=.6, closePath=False)
                shape.commit()
                if variant < 2:
                    page.insert_text((x + 7, y + 2), code, fontsize=6)
                else:
                    page.insert_text((x - 6, y + 11), code, fontsize=6)
        page.insert_text((800, 15), 'TM2', fontsize=6)
        page.insert_text((800, 30), 'TM23', fontsize=6)
        page.draw_line((790, 14), (885, 14), color=INK)
        page.draw_rect(fitz.Rect(750, 35, 762, 47), color=(.4, .4, .4))
        doc.save(path)
    return expected


class AgentGeometryTest(unittest.TestCase):
    def test_synthetic_counts_and_repeatable_centres(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'synthetic.pdf'
            expected = synthetic_sheet(path)
            outcomes = [analyze(path, 0, [], RULES, [], {}, diagnostics=True) for _ in range(3)]

        found = outcomes[0]['validated']
        self.assertEqual(Counter(row['rule']['code'] for row in found),
                         Counter(code for code, _, _ in expected))
        for second in outcomes[1:]:
            self.assertEqual(found, second['validated'])
        remaining = {(row['rule']['code'], round(row['x'] * 900, 5), round(row['y'] * 760, 5)) for row in found}
        self.assertEqual(remaining, set(expected))
        self.assertEqual(len(outcomes[0]['quantities'][0]['proposed']), len(expected))
        self.assertEqual(outcomes[0]['quantities'][0]['proposed_ports'], 648)
        labels_only = next(g for g in outcomes[0]['groups'] if g['evidence'] == 'Somente código')
        self.assertEqual(labels_only['name'], 'TM2')
        self.assertEqual(len(labels_only['points']), 1)
        self.assertEqual(outcomes[0]['diagnostics']['coverage']['consolidated_outlines'], 216)
        self.assertFalse(outcomes[0]['diagnostics']['coverage']['raster_processed'])

    def test_cropped_rotated_centres_agree_with_rendered_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'centres.pdf'
            with fitz.open() as doc:
                for rotation in (0, 90, 180, 270):
                    page = doc.new_page(width=300, height=220)
                    for x in (70, 77):
                        page.draw_circle((x, 65), 3, color=INK)
                    page.set_cropbox(fitz.Rect(17, 29, 241, 189))
                    page.set_rotation(rotation)
                doc.save(path)
            expected = [[(53, 36), (60, 36)], [(124, 53), (124, 60)],
                        [(171, 124), (164, 124)], [(36, 171), (36, 164)]]
            for index, centres in enumerate(expected):
                page = read_page(path, index, [])
                shapes = page['shapes']
                width, height = page['width'], page['height']
                self.assertEqual(len(shapes), 2)
                for mark, (x, y) in zip(shapes, centres):
                    self.assertLess(math.hypot(mark['x'] * width - x, mark['y'] * height - y), .1)
                    region = dict(x=mark['x'] - .03, y=mark['y'] - .03, width=.06, height=.06)
                    png, (left, top, w, h), _ = render_detail(path, index, region, 8)
                    with Image.open(io.BytesIO(png)) as image:
                        pixels = image.convert('RGB')
                        cx, cy = int((mark['x'] - left) / w * image.width), int((mark['y'] - top) / h * image.height)
                        self.assertGreater(pixels.getpixel((cx, cy))[1], 240)
                        for offset in ((24, 0), (-24, 0), (0, 24), (0, -24)):
                            self.assertLess(pixels.getpixel((cx + offset[0], cy + offset[1]))[1], 140)
