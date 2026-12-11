"""Exercise the 0.12 benchmark and 0.13 jobs together on three synthetic pages.

Expected positions and rotations are fixed before running detection. This is a
software regression, never a claim about human-checked project accuracy.
"""
import io
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import fitz
from bauen.app import create_app
from bauen import __version__
from benchmarks.fixtures import glyph

H={'X-Bauen-Client':'1'}
POSITIONS=[(70,70,0),(190,100,90),(320,150,180),(450,240,270)]


def verify(output=None):
    if output and Path(output).exists():raise ValueError('A saída já existe; escolha um caminho novo.')
    with tempfile.TemporaryDirectory() as temp:
        app=create_app(Path(temp)/'data');c=app.test_client()
        def post(path,body):
            r=c.post('/api/v1'+path,headers=H,json=body)
            assert r.status_code<400,(r.status_code,r.json)
            return r.json
        def job(path,body):
            pending=post('/tasks',{'path':path,'body':body});deadline=time.monotonic()+60
            while time.monotonic()<deadline:
                result=c.get('/api/v1/tasks/'+pending['id']).json
                if result['status'] not in ('queued','running'):break
                time.sleep(.02)
            assert result['status']=='completed',result
            return result['result']
        reference=post('/projects',{'name':'Referência sintética, três páginas'})['id']
        prediction=post('/projects',{'name':'Teste sintético independente'})['id']
        with fitz.open() as d:
            for page in range(3):
                p=d.new_page(width=600,height=400)
                for i,(x,y,angle) in enumerate(POSITIONS):glyph(p,x,y,angle,grouped=(i+page)%2==0,reverse=(i+page)%3==0)
                glyph(p,500,70,mirror=True);glyph(p,120,300,extra=True)
            pdf=d.tobytes()
        files=[]
        for project in (reference,prediction):
            response=c.post(f'/api/v1/projects/{project}/files',headers=H,data={'file':(io.BytesIO(pdf),'tres-paginas-sinteticas.pdf')})
            assert response.status_code==201,response.json
            files.append(response.json['id'])
        for page in range(3):
            for x,y,_ in POSITIONS:post(f'/files/{files[0]}/marks',dict(page=page,x=x/600,y=y/400,category_id='SDAI-001',status='confirmed'))
        gold=post(f'/projects/{reference}/quality/ground-truth',dict(name='Fixture sintética 0/90/180/270',
            reviewer='Fixture automatizada; não é conferência humana',complete=True,
            scopes=[dict(file_id=files[0],page=p,category_id='SDAI-001') for p in range(3)]))
        detected=[]
        for page in range(3):
            found=job(f'/files/{files[1]}/auto-count-pdf',dict(page=page,category_id='SDAI-001',
                template=dict(x=60/600,y=60/400,width=20/600,height=20/400),min_score=.86))
            assert found['found']==4,found
            detected.append(dict(page=page,found=found['found'],engine=found['diagnostics']['engine_version']))
        result=job(f'/projects/{prediction}/quality/evaluate',dict(name='Consolidação 0.12 + 0.13',
            ground_truth_id=gold['id'],prediction_stage='raw',independent=True,sources=['pdf-auto'],tolerance_pt=2))
        assert (result['candidate_metrics']['tp'],result['candidate_metrics']['fp'],result['candidate_metrics']['fn'])==(12,0,0),result
        assert len(result['scopes'])==3
        report=dict(version=__version__,validation_kind='SYNTHETIC SOFTWARE REGRESSION; NOT HUMAN DRAWING ACCURACY',
            pages=3,expected_per_page=4,expected_angles=[0,90,180,270],runs=detected,
            candidate_metrics=result['candidate_metrics'],scope_metrics=result['scopes'],
            human_reference_status='Aguardando o levantamento conferido que o usuário vai indicar')
        if output:Path(output).write_text(json.dumps(report,ensure_ascii=False,indent=2))
        return report


if __name__=='__main__':
    print(json.dumps(verify(sys.argv[1] if len(sys.argv)>1 else None),ensure_ascii=False,indent=2))
