import tempfile,unittest,math
from pathlib import Path
import fitz
from bauen.detail_match import detail_matches
from bauen.symbol_text import associate
from bauen.text_validation import deduplicate_labels

class DetailTests(unittest.TestCase):
    def test_small_symbols_across_tiles(self):
        centers=[(60,80),(350,80),(700,220),(930,320)]
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'sample.pdf'
            with fitz.open() as d:
                p=d.new_page(width=1000,height=400)
                for x,y in centers:
                    p.draw_rect(fitz.Rect(x-3,y-3,x+3,y+3),color=(1,0,1),width=.6)
                    p.draw_line((x-2,y),(x+2,y),color=(1,0,1),width=.6)
                d.save(path)
            box=dict(x=.056,y=.19,width=.008,height=.02)
            matches,report=detail_matches(path,0,box,.82)
            self.assertEqual(len(matches),4)
            self.assertTrue(all(m['requires_manual'] for m in matches))
            self.assertTrue(all(any(math.hypot(m['x']*1000-x,m['y']*400-y)<2 for m in matches) for x,y in centers))
    def test_crowded_association(self):
        labels=[dict(x=.1,y=.1,height_pt=5),dict(x=.115,y=.1,height_pt=5)]
        symbols=[dict(x=.101,y=.1),dict(x=.129,y=.1)]
        self.assertEqual([r['outcome'] for r in associate(labels,symbols,1000,1000)],['matched','matched'])
        self.assertEqual(associate(labels[:1],[dict(x=.101,y=.1),dict(x=.102,y=.1)],1000,1000)[0]['outcome'],'ambiguous')
    def test_close_labels(self):
        base=dict(origin='pdf-text',confidence=100,height_pt=5,code='TM1',x=.1,y=.1)
        self.assertEqual(len(deduplicate_labels([base,dict(base,x=.105)],1000,1000)),2)
