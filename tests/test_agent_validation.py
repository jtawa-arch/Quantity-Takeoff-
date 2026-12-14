import hashlib
import json
import tempfile
import unittest
from collections import Counter
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from bauen import db
from bauen.exports import payload, workbook
from bauen.reading_agents import register
from bauen.scope import Scope


class ValidationFlow(unittest.TestCase):
    def test_sheet_preview_commit_replay_export(self):
        path=Path(__file__).resolve().parents[1]/'benchmarks/hsbc/original.pdf'
        body={'page':0}
        routes={}
        def post(route):
            def capture(fn):
                routes[route]=fn
                return fn
            return capture
        class Problem(Exception):
            pass
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)/'test.db'
            db.init(base)
            with db.connect(base) as con:
                con.execute("INSERT INTO projects(id,name,created) VALUES('p','Projeto','now')")
                con.execute("INSERT INTO files(id,project_id,name,kind,sha256,path,status,metadata,created) VALUES('f','p','HSBC','pdf',?,?,'ready',?,'now')",
                            (hashlib.sha256(path.read_bytes()).hexdigest(),str(path),json.dumps({'pages':[{}]})))
            scope=Scope(('TELECOM',))
            app=SimpleNamespace(config={'DB_PATH':base,'SCOPE':scope},post=post,extensions={'analysis_compute':lambda *a,**kw:nullcontext()})
            register(app,Problem,lambda:body,lambda con,id:con.execute('SELECT * FROM files WHERE id=?',(id,)).fetchone(),
                     lambda con,id:[dict(pattern='TM#',family='RJ45',category_id='TEL-RJ45',port_mode='suffix')])
            run=next(iter(routes.values()))
            preview=run('f')
            validated=preview['validated']
            self.assertEqual(Counter(r['rule']['code'] for r in validated), {'TM1':78,'TM2':18,'TM3':5})
            self.assertEqual([r['rule']['code'] for r in preview['review']
                              if r['outline_source']=='Rebusca vetorial'], ['TM1'])
            self.assertTrue(preview['review'])
            self.assertTrue(all(r['repetitions']>=3 for r in validated))
            body['apply_key']=preview['validation_key']
            self.assertEqual(run('f')['added'],len(validated))
            with self.assertRaises(Problem):
                run('f')
            del body['apply_key']
            self.assertFalse(run('f')['validated'])
            # Mimic an older import that kept a mark on its label. Applying the
            # fix must change only its centre; a second run must be a no-op.
            shifted=validated[0]
            with db.connect(base) as con:
                con.execute('UPDATE marks SET x=?,y=? WHERE x=? AND y=?',
                            (shifted['label_x'],shifted['label_y'],shifted['x'],shifted['y']))
            repair=run('f')
            self.assertFalse(repair['validated'])
            self.assertEqual(len(repair['alignments']),1)
            body['apply_key']=repair['validation_key']
            @contextmanager
            def changed_during_analysis(*args, **kwargs):
                yield
                with db.connect(base) as con:
                    con.execute('UPDATE marks SET version=version+1 WHERE id=?', (repair['alignments'][0]['id'],))
            app.extensions['analysis_compute'] = changed_during_analysis
            with self.assertRaises(Problem):
                run('f')
            app.extensions['analysis_compute'] = lambda *args, **kwargs: nullcontext()
            del body['apply_key']
            repair = run('f')
            self.assertEqual(len(repair['alignments']), 1)
            body['apply_key'] = repair['validation_key']
            self.assertEqual(run('f'),{'added':0,'aligned':1})
            del body['apply_key']
            self.assertFalse(run('f')['alignments'])

            with db.connect(base) as con:
                added=[dict(status=r['status'],score=json.loads(r['attrs'])['score']) for r in con.execute('SELECT status,attrs FROM marks')]
                self.assertEqual({r['status'] for r in added},{'pending'})
                self.assertTrue(all(.91<=r['score']<=.99 for r in added))
                data=payload(con,con.execute('SELECT * FROM projects').fetchone(),scope)
                self.assertEqual((data['telecom_nomenclature']['confirmed_positions'],data['telecom_nomenclature']['pending_positions']),(0,len(validated)))
                con.execute("UPDATE marks SET status='confirmed'")
                data=payload(con,con.execute('SELECT * FROM projects').fetchone(),scope)
                self.assertGreater(len(workbook(data,[]).getvalue()),1000)
                self.assertEqual(data['telecom_nomenclature']['confirmed_positions'],len(validated))
                self.assertEqual(data['telecom_nomenclature']['confirmed_points_rj45'],sum(r['rule']['points_rj45'] for r in validated))
