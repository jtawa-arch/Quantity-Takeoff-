"""Independent placements, distractors and different PDF path serialization."""
import math
import tempfile
import unittest
from pathlib import Path

import fitz
from bauen.vector_match import pdf_vector_matches, pdf_vector_geometry, pdf_match_geometries
from bauen.hybrid_match import find_hybrid_matches

from benchmarks.fixtures import glyph, fixture, BLUE


class GeometryTests(unittest.TestCase):
    def test_continuous_rotations_scale_grouping_direction_and_negatives(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'shapes.pdf';expected=fixture(path)
            box=dict(x=35/360,y=40/250,width=20/360,height=20/250)
            result=pdf_vector_matches(path,0,box)
            self.assertEqual(len(result),len(expected),result)
            for x,y,_,_ in expected:
                self.assertTrue(any(math.hypot(m['x']*360-x,m['y']*250-y)<.5 for m in result),(x,y,result))
            self.assertTrue(any(abs(m['angle']-37)<.1 for m in result))
            self.assertTrue(any(abs(m['scale']-1.18)<.01 for m in result))
            self.assertTrue(all(m['requires_manual'] for m in result if m['angle']!=0 or m['scale']!=1))
            restricted=pdf_vector_matches(path,0,box,region=dict(x=0,y=.3,width=.5,height=.4))
            self.assertEqual(len(restricted),3)

    def test_saved_model_uses_same_rotated_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)/'source.pdf';target=Path(tmp)/'target.pdf'
            with fitz.open() as d:
                glyph(d.new_page(width=200,height=200),40,40,grouped=True);d.save(src)
            with fitz.open() as d:
                p=d.new_page(width=450,height=300)
                glyph(p,110,80,37,1.1,reverse=True);glyph(p,160,80,90,grouped=False)
                glyph(p,250,80,mirror=True);d.save(target)
            a=pdf_vector_geometry(src,0);b=pdf_vector_geometry(target,0)
            found=pdf_match_geometries(a,dict(x=.14,y=.14,width=.12,height=.12),b)
            self.assertEqual(len(found),2,found)
            self.assertTrue(all(m['method']=='vector-template' for m in found))

    def test_rotation_of_page_and_symbol_are_composed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'rotated.pdf'
            with fitz.open() as d:
                p=d.new_page(width=300,height=200)
                glyph(p,40,50);glyph(p,170,100,37,grouped=True)
                p.set_rotation(270);r=fitz.Rect(30,40,50,60)*p.rotation_matrix
                box=dict(x=r.x0/p.rect.width,y=r.y0/p.rect.height,width=r.width/p.rect.width,height=r.height/p.rect.height)
                point=fitz.Point(170,100)*p.rotation_matrix;d.save(path)
            found=pdf_vector_matches(path,0,box)
            self.assertEqual(len(found),2,found)
            self.assertTrue(any(math.hypot(m['x']*200-point.x,m['y']*300-point.y)<.5 for m in found))

    def test_context_checks_inner_strokes_on_reversed_curves(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'curves.pdf'
            with fitz.open() as d:
                p=d.new_page(width=260,height=150)
                for x in (40,100,160):p.draw_circle((x,50),7,color=BLUE)
                p.draw_line((156,50),(164,50),color=BLUE)
                d.save(path)
            found=pdf_vector_matches(path,0,dict(x=30/260,y=40/150,width=20/260,height=20/150))
            self.assertEqual({round(m['x']*260) for m in found},{40,100})

    def test_hybrid_retains_geometry_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'shapes.pdf';fixture(path);png=Path(tmp)/'preview.png'
            with fitz.open(path) as d:d[0].get_pixmap(matrix=fitz.Matrix(2,2)).save(png)
            found,report=find_hybrid_matches(path,0,png,dict(x=35/360,y=40/250,width=20/360,height=20/250),use_raster=True)
            self.assertEqual(len(found),8)
            self.assertEqual(report['geometry']['engine'],'geometry-v2')
            self.assertGreaterEqual(report['raster_context_suppressed'],1)
            self.assertEqual(report['geometry']['sample_primitives'],7)
            self.assertTrue(any(m.get('context_precision')==1 for m in found))

    def test_closed_paths_and_filled_outlines_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'closed.pdf'
            with fitz.open() as d:
                p=d.new_page(width=300,height=180)
                for x,closed,fill in [(40,True,None),(110,True,None),(180,False,None),(250,True,BLUE)]:
                    sh=p.new_shape();sh.draw_line((x-8,45),(x+8,45));sh.draw_line((x+8,45),(x,60))
                    sh.finish(color=BLUE,fill=fill,closePath=closed);sh.commit()
                d.save(path)
            result=pdf_vector_matches(path,0,dict(x=29/300,y=41/180,width=23/300,height=23/180))
            self.assertEqual({round(m['x']*300) for m in result},{40,110})

    def test_invalid_region_page_and_score_fail_clearly(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'shapes.pdf';fixture(path)
            box=dict(x=35/360,y=40/250,width=20/360,height=20/250)
            for score in (None,True,float('nan'),.1):
                with self.assertRaises(ValueError):pdf_vector_matches(path,0,box,min_score=score)
            with self.assertRaises(ValueError):pdf_vector_matches(path,-1,box)
            with self.assertRaises(ValueError):pdf_vector_matches(path,0,box,region=dict(x=-1,y=0,width=1,height=1))

    def test_real_icda_region_with_independent_visual_annotation(self):
        import json
        root=Path(__file__).resolve().parents[1]
        spec=json.loads((root/'benchmarks/icda_recorte.json').read_text())
        W,H=spec['width_pt'],spec['height_pt']
        def box(values):return dict(zip(('x','y','width','height'),[v/s for v,s in zip(values,(W,H,W,H))]))
        if not (root/spec['file']).is_file():self.skipTest('Acervo opcional não instalado para o caso ICDA')
        found=pdf_vector_matches(root/spec['file'],0,box(spec['sample_pt']),box(spec['region_pt']))
        from bauen.evaluation import match_points
        pairs=match_points([dict(x=x/W,y=y/H) for x,y in spec['expected_centers_pt']],found,W,H,spec['tolerance_pt'])
        self.assertEqual((len(pairs),len(found)),(5,5))
        self.assertEqual(found.diagnostics['ignored_connection_primitives'],1)

    def test_budget_is_reported_without_promoting_partial_search(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'shapes.pdf';fixture(path)
            with patch('bauen.geometric_match.MAX_PROPOSALS',4):
                found=pdf_vector_matches(path,0,dict(x=35/360,y=40/250,width=20/360,height=20/250))
            self.assertTrue(found.diagnostics['truncated'])
            self.assertGreater(len(found),0)
            self.assertTrue(all(m['requires_manual'] for m in found))

    def test_rectangle_command_and_separate_lines_are_equivalent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'rectangles.pdf'
            with fitz.open() as d:
                p=d.new_page(width=300,height=200)
                p.draw_rect(fitz.Rect(32,44,48,56),color=BLUE)
                for a,b in [((36,47),(36,53)),((36,53),(43,53)),((43,53),(46,50))]:p.draw_line(a,b,color=BLUE)
                glyph(p,120,50,reverse=True)
                d.save(path)
            found=pdf_vector_matches(path,0,dict(x=30/300,y=40/200,width=20/300,height=20/200))
            self.assertEqual({round(m['x']*300) for m in found},{40,120})

    def test_invisible_paint_is_not_geometry(self):
        from bauen.geometric_match import decode
        with fitz.open() as d:
            p=d.new_page(width=100,height=100)
            p.draw_circle((30,30),7,color=BLUE,stroke_opacity=0)
            p.draw_circle((70,30),7,color=BLUE,fill=BLUE,stroke_opacity=0,fill_opacity=0)
            self.assertEqual(decode(p.get_drawings(),p.rotation_matrix),[])


if __name__=='__main__':unittest.main()
