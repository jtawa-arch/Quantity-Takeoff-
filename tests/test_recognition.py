"""Testes determinísticos do motor de amostras em PDF.
Executar: python -m unittest discover -s tests -p test_recognition.py -v
"""
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
from bauen.importers import pdf_template_matches


class RecognitionTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/'symbols.png'
        self.img=Image.new('RGB',(750,450),'white')
        self.symbol=Image.new('RGBA',(40,45),(255,255,255,0))
        d=ImageDraw.Draw(self.symbol)
        d.ellipse((3,3,25,25),outline='#dc0000',width=3)
        d.line((14,25,14,40),fill='#dc0000',width=3)
        self.samples=[(30,30),(210,30),(390,30),(30,240),(210,240)]
        for where in self.samples:
            self.img.paste(self.symbol,where,self.symbol)
        self.img.paste(self.symbol.rotate(90,expand=True),(470,220),self.symbol.rotate(90,expand=True))
        grown=self.symbol.resize((46,52),Image.Resampling.BICUBIC)
        self.img.paste(grown,(580,220),grown)
        d=ImageDraw.Draw(self.img)
        # Mesma geometria com cor diferente + símbolo incompleto.
        d.ellipse((610,30,632,52),outline='black',width=3)
        d.line((621,52,621,67),fill='black',width=3)
        d.ellipse((690,30,712,52),outline='#dc0000',width=3)
        self.img.save(self.path)
        self.box={'x':28/750,'y':28/450,'width':32/750,'height':46/450}

    def tearDown(self):self.tmp.cleanup()

    def test_repeated_and_negative(self):
        found=pdf_template_matches(self.path,self.box,.86)
        self.assertEqual(len(found),7,found)
        self.assertTrue(all(0<=m['x']<=1 and 0<=m['y']<=1 for m in found))
        self.assertTrue(any(m['angle'] in (90,270) for m in found))
        self.assertTrue(any(m['scale']!=1 for m in found))

    def test_restrict_region_only_when_explicit(self):
        found=pdf_template_matches(self.path,self.box,.86,{'x':0,'y':0,'width':.48,'height':.5})
        self.assertEqual(len(found),2,found)

    def test_invalid_sample_rejected(self):
        with self.assertRaises(ValueError):pdf_template_matches(self.path,{'x':1.1,'y':0,'width':.1,'height':.1})
        with self.assertRaises(ValueError):pdf_template_matches(self.path,self.box,.2)

if __name__=='__main__':unittest.main(verbosity=2)
