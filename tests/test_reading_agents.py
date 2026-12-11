import tempfile
import unittest
from pathlib import Path

import fitz

from bauen.reading_agents import identify, read_page


class ReadingAgentsTest(unittest.TestCase):
    def test_rotated_page_codes_masks_and_shapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'teste.pdf'
            with fitz.open() as doc:
                p = doc.new_page(width=300,height=200)
                p.draw_rect(fitz.Rect(50,40,60,50))
                p.insert_text((62,50),'TM1',fontsize=7)
                p.insert_text((150,100),'TM2',fontsize=7)
                p.draw_circle((110,125),5)
                p.draw_circle((150,125),5)
                p.set_rotation(90)
                doc.save(path)
            rules = [dict(pattern='TM#',family='RJ45',category_id='TEL-RJ45')]
            result = identify(read_page(path,0,[]),rules)
            pairs = {r['name']:r for r in result}
            self.assertEqual(pairs['TM1']['evidence'],'Código e contorno próximo')
            self.assertEqual(pairs['TM2']['evidence'],'Somente código')
            self.assertAlmostEqual(pairs['TM1']['points'][0][0],155/200)
            circles = next(r for r in result if r['name'].startswith('Curva'))
            self.assertEqual(len(circles['points']),2)
            zone = dict(x=.4,y=.45,width=.2,height=.15,page=0)
            filtered = identify(read_page(path,0,[zone]),rules)
            self.assertNotIn('TM2',[r['name'] for r in filtered])

    def test_shared_outline_is_ambiguous(self):
        page = dict(width=100,height=100,shapes=[dict(x=.5,y=.5,signature=('R',5,5,()))],
                    words=[dict(text=code,x=x,y=.5,h=5) for code,x in [('AP',.47),('AP',.53)]])
        result = identify(page,[dict(pattern='AP',family='WIFI',category_id='AP')])
        self.assertEqual(result[0]['evidence'],'Associação ambígua')
        self.assertEqual(len(result[0]['points']),2)
