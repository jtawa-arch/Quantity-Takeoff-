import io
import unittest
import fitz
from openpyxl import load_workbook
from tempfile import TemporaryDirectory
from pathlib import Path
from bauen.importers import pdf_import
from bauen.exports import workbook

class NewFeatures(unittest.TestCase):
    def test_pdf_mode(self):
        with TemporaryDirectory() as temp:
            path=Path(temp)/'test.pdf'
            d=fitz.open(); page=d.new_page()
            for n in range(25): page.draw_line((10,n*5+10),(100,n*5+10))
            d.save(path);d.close()
            result,_=pdf_import(path,Path(temp))
            self.assertEqual(result['pages'][0]['content_mode'],'vetorial')
            self.assertGreaterEqual(result['pages'][0]['vector_paths'],20)
    def test_quality_export(self):
        data={'items':[],'occurrences':[dict(status='pending',category_id=None,id='1',file_name='a.pdf',sha256='abc',page=0,discipline='',item='',source='',block='',layer='',x=0,y=0,attrs={},note='',updated='2026')],
          'project':{'name':'Teste'},'exported_at':'2026','quantity_rule':'Conferência', 'files':[]}
        wb=load_workbook(workbook(data,[]))
        self.assertEqual(wb['Qualidade do levantamento']['B3'].value,1)

if __name__=='__main__':unittest.main()
