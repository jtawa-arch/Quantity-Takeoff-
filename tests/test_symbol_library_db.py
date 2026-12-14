"""Testa migração do SQLite, biblioteca com 12 tipos e dados anteriores intactos."""
import tempfile,unittest
from pathlib import Path
from bauen.db import init,connect,now

class SymbolLibraryDatabaseTest(unittest.TestCase):
 def test_upgrade_keeps_existing_mark_and_twelve_templates(self):
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'data.sqlite3';init(path)
   with connect(path) as db:
    db.execute('INSERT INTO projects(id,name,created) VALUES(?,?,?)',('p','Teste',now()))
    db.execute('INSERT INTO files(id,project_id,name,kind,sha256,path,converted_path,status,metadata,created) VALUES(?,?,?,?,?,?,?,?,?,?)',
      ('f','p','planta.pdf','pdf','sha','/tmp/a.pdf',None,'ready','{}',now()))
    db.execute("INSERT INTO marks (id,file_id,page,x,y,category_id,source,source_key,status,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
      ('old','f',0,.2,.3,'SDAI-001','manual','legacy','confirmed',now(),now()))
    for n in range(12):
     id=f'cat-{n}'
     db.execute('INSERT INTO catalog VALUES(?,?,?,?)',(id,'ELÉTRICA',f'Equipamento {n}','#336699'))
     db.execute('INSERT INTO symbol_templates(id,project_id,file_id,page,category_id,x,y,width,height,created) VALUES(?,?,?,?,?,?,?,?,?,?)',
       (f't-{n}','p','f',0,id,.02+.06*n,.05,.02,.02,now()))
   init(path)
   with connect(path) as db:
    self.assertEqual(db.execute('SELECT count(*) FROM symbol_templates').fetchone()[0],12)
    self.assertEqual(db.execute("SELECT status FROM marks WHERE id='old'").fetchone()[0],'confirmed')
if __name__=='__main__':unittest.main()
