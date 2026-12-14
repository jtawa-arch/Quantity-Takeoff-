"""v0.11 regression: quantities, lifecycle, CAD previews, migration and backups."""
import copy
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

import ezdxf
import fitz
from openpyxl import load_workbook
from bauen.app import create_app
from bauen import storage
from bauen.db import connect

H={'X-Bauen-Client':'1'}
FULL={'x':0,'y':0,'width':1,'height':1}
WITH_TELECOM=('SDAI','TELECOM')  # As regras de texto padrão (TM#, W…) são de telecom.


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.app=create_app(self.root/'data',disciplines=WITH_TELECOM);self.c=self.app.test_client()
        self.project=self.c.post('/api/v1/projects',json={'name':'Projeto original'},headers=H).json['id']
        d=fitz.open();p=d.new_page(width=420,height=300)
        for x in (40,160,280):
            p.draw_circle((x+9,59),9,color=(1,0,0),width=3)
            p.draw_line((x+9,68),(x+9,78),color=(1,0,0),width=3)
        p.insert_text((70,190),'TM2',fontsize=12)
        p.insert_text((200,220),'100 W',fontsize=12)
        d.new_page(width=420,height=300)
        self.pdf=d.tobytes();d.close()
        self.file=self.upload(self.pdf,'drawing.pdf')

    def tearDown(self):self.tmp.cleanup()
    def post(self,path,body):return self.c.post('/api/v1'+path,json=body,headers=H)
    def patch(self,path,body):return self.c.patch('/api/v1'+path,json=body,headers=H)
    def get(self,path):return self.c.get('/api/v1'+path)
    def upload(self,data,name):
        r=self.c.post(f'/api/v1/projects/{self.project}/files',data={'file':(io.BytesIO(data),name)},headers=H)
        self.assertEqual(r.status_code,201,r.json);return r.json['id']
    def mark(self,x=.2,y=.3,page=0):
        r=self.post(f'/files/{self.file}/marks',dict(page=page,x=x,y=y,category_id='SDAI-001',status='confirmed'))
        self.assertEqual(r.status_code,201,r.json);return r.json
    def rows(self):return self.get(f'/files/{self.file}/marks').json
    def zone(self,box,page=0):
        body=dict(page=page,box=box,name='Legenda')
        preview=self.post(f'/files/{self.file}/zones/preview',body)
        self.assertEqual(preview.status_code,200,preview.json)
        result=self.post(f'/files/{self.file}/zones',dict(body,preview_token=preview.json['preview_token']))
        self.assertEqual(result.status_code,201,result.json);return result.json


class ZoneTests(Base):
    def test_existing_manual_counts_require_preview_and_are_excluded_with_audit(self):
        m=self.mark();body=dict(page=0,box={'x':.1,'y':.2,'width':.2,'height':.2},name='Legenda')
        self.assertEqual(self.post(f'/files/{self.file}/zones',body).status_code,409)
        preview=self.post(f'/files/{self.file}/zones/preview',body).json
        self.assertEqual((preview['affected'],preview['confirmed'],preview['manual']),(1,1,1))
        self.assertEqual(self.rows()[0]['status'],'confirmed')
        result=self.post(f'/files/{self.file}/zones',dict(body,preview_token=preview['preview_token'])).json
        self.assertEqual(result['excluded_marks'],1);row=self.rows()[0]
        self.assertEqual(row['status'],'rejected');self.assertGreater(row['version'],m['version'])
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').json['items'],[])
        wb=load_workbook(io.BytesIO(self.get(f'/projects/{self.project}/export.xlsx').data))
        self.assertEqual(wb['Quantitativo confirmado'].max_row,1)
        self.assertEqual(self.patch('/marks',{'changes':[{'id':row['id'],'version':row['version']}],'updates':{'status':'confirmed'}}).status_code,409)
        self.assertEqual(self.post(f'/files/{self.file}/restore-marks',{'changes':[{'id':row['id'],'version':row['version'],
                         'expected':{'status':'rejected'},'values':{'status':'confirmed'}}]}).status_code,409)
        blocked=self.post(f'/files/{self.file}/marks',dict(page=0,x=.25,y=.3,category_id='SDAI-003'))
        self.assertEqual(blocked.status_code,409)
        z=result['zone'];delete=self.c.delete(f'/api/v1/files/{self.file}/zones/{z["id"]}',json={'version':z['version']},headers=H)
        self.assertEqual(delete.status_code,200);self.assertEqual(self.rows()[0]['status'],'rejected')
        self.assertEqual(self.patch('/marks',{'changes':[{'id':row['id'],'version':row['version']}],'updates':{'status':'confirmed'}}).status_code,200)
        actions=[r['action'] for r in self.get(f'/projects/{self.project}/audit').json]
        self.assertIn('zone.create',actions);self.assertIn('zone.delete',actions);self.assertIn('mark.update',actions)

    def test_zone_filters_graphic_library_and_text_and_is_page_specific(self):
        self.zone({'x':.62,'y':.1,'width':.14,'height':.2})
        self.mark(x=.68,y=.2,page=1)  # Exclusion on page 0 must not affect page 1.
        template={'x':38/420,'y':48/300,'width':24/420,'height':32/300}
        counted=self.post(f'/files/{self.file}/auto-count-pdf',dict(page=0,category_id='SDAI-001',template=template,min_score=.92,save_template=True))
        self.assertEqual(counted.status_code,200,counted.json)
        self.assertEqual((counted.json['found'],counted.json['pending']),(2,2))
        self.assertEqual(counted.json['diagnostics']['excluded_zones'],1)
        ids=[t['id'] for t in self.get(f'/projects/{self.project}/templates').json]
        library=self.post(f'/projects/{self.project}/templates/run',dict(file_id=self.file,page=0,template_ids=ids))
        self.assertEqual(library.status_code,200,library.json);self.assertEqual(library.json['found'],0)
        self.zone({'x':.14,'y':.55,'width':.12,'height':.15})
        text=self.post(f'/files/{self.file}/validate-nomenclature',dict(page=0,ocr='off',region=FULL,color='gray',apply=True))
        self.assertEqual(text.status_code,200,text.json);self.assertEqual(text.json['total_labels'],0)
        self.assertEqual(text.json['excluded_zones'],1)

    def test_preview_conflicts_validation_and_editing_preserve_prior_exclusions(self):
        m=self.mark();body=dict(page=0,name='Legenda',box={'x':.1,'y':.2,'width':.2,'height':.2})
        preview=self.post(f'/files/{self.file}/zones/preview',body).json
        self.patch('/marks',{'changes':[{'id':m['id'],'version':m['version']}],'updates':{'note':'Mudou'}})
        self.assertEqual(self.post(f'/files/{self.file}/zones',dict(body,preview_token=preview['preview_token'])).status_code,409)
        for box in ({'x':-1,'y':0,'width':.1,'height':.1},{'x':True,'y':0,'width':.1,'height':.1},
                    {'x':0,'y':0,'width':float('nan'),'height':.1}):
            self.assertEqual(self.post(f'/files/{self.file}/zones/preview',dict(body,box=box)).status_code,400)
        z=self.zone(body['box'])['zone']
        edited=dict(body,zone_id=z['id'],version=z['version'],box={'x':.7,'y':.7,'width':.1,'height':.1})
        preview=self.post(f'/files/{self.file}/zones/preview',edited).json
        result=self.patch(f'/files/{self.file}/zones/{z["id"]}',dict(edited,preview_token=preview['preview_token']))
        self.assertEqual(result.status_code,200,result.json);self.assertEqual(self.rows()[0]['status'],'rejected')
        self.assertEqual(self.c.delete(f'/api/v1/files/{self.file}/zones/{z["id"]}',json={'version':z['version']},headers=H).status_code,409)


class LifecycleTests(Base):
    def test_remove_restore_and_rename_preserve_marks_original_and_totals(self):
        original=self.mark();file=self.get(f'/files/{self.file}').json
        renamed=self.patch(f'/files/{self.file}',{'version':file['version'],'name':'Planta renomeada'})
        self.assertEqual(renamed.status_code,200,renamed.json)
        self.assertEqual(self.patch(f'/files/{self.file}',{'version':file['version'],'removed':True,'confirm_name':'Planta renomeada'}).status_code,409)
        file=renamed.json
        self.assertEqual(self.patch(f'/files/{self.file}',{'version':file['version'],'removed':True}).status_code,400)
        removed=self.patch(f'/files/{self.file}',{'version':file['version'],'removed':True,'confirm_name':file['name']})
        self.assertEqual(removed.status_code,200,removed.json)
        self.assertEqual(self.get(f'/projects/{self.project}/files').json,[])
        exported=self.get(f'/projects/{self.project}/export.json').json
        self.assertEqual(exported['items'],[]);self.assertEqual(exported['occurrences'],[])
        self.assertEqual(len(exported['removed_files']),1)
        self.assertEqual(self.get(f'/projects/{self.project}/summary').json,[])
        self.assertEqual(self.get(f'/files/{self.file}/marks').status_code,410)
        self.assertEqual(self.patch('/marks',{'changes':[{'id':original['id'],'version':original['version']}],'updates':{'status':'confirmed'}}).status_code,410)
        self.assertTrue((self.root/'data'/'files'/self.file/'original.pdf').is_file())
        restored=self.patch(f'/files/{self.file}',{'version':removed.json['version'],'removed':False})
        self.assertEqual(restored.status_code,200);self.assertEqual(self.rows()[0]['id'],original['id'])
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').json['items'][0]['quantity'],1)

    def test_project_archive_is_read_only_and_reversible(self):
        m=self.mark();project=self.get('/projects').json[0]
        renamed=self.patch(f'/projects/{self.project}',dict(version=project['version'],name='Revisado')).json
        self.assertEqual(renamed['name'],'Revisado')
        archived=self.patch(f'/projects/{self.project}',dict(version=renamed['version'],archived=True,confirm_name='Revisado'))
        self.assertEqual(archived.status_code,200,archived.json);self.assertEqual(self.get('/projects').json,[])
        self.assertEqual(self.get('/projects?include_archived=1').json[0]['archived'],1)
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').status_code,200)
        self.assertEqual(self.patch('/marks',{'changes':[{'id':m['id'],'version':m['version']}],'updates':{'note':'Blocked'}}).status_code,409)
        self.assertEqual(self.post(f'/projects/{self.project}/save',{}).status_code,409)
        self.assertEqual(self.post(f'/files/{self.file}/marks',dict(page=0,x=.5,y=.5,category_id='SDAI-001')).status_code,409)
        restored=self.patch(f'/projects/{self.project}',dict(version=archived.json['version'],archived=False))
        self.assertEqual(restored.status_code,200);self.assertEqual(self.rows()[0]['status'],'confirmed')

    def test_w_is_disabled_by_default_and_explicit_project_activation_survives_restart(self):
        rules=self.get(f'/projects/{self.project}/nomenclature-rules').json
        self.assertFalse(next(r for r in rules if r['pattern']=='W')['active'])
        base=dict(page=0,ocr='off',region=FULL,color='gray')
        result=self.post(f'/files/{self.file}/validate-nomenclature',base)
        self.assertEqual(result.json['total_labels'],1)
        rule=next(r for r in rules if r['pattern']=='W')
        rule={k:rule[k] for k in ('pattern','category_id','family','port_mode','port_value','compatible_categories')};rule['active']=True
        self.assertEqual(self.post(f'/projects/{self.project}/nomenclature-rules',rule).status_code,201)
        self.assertEqual(self.post(f'/files/{self.file}/validate-nomenclature',base).json['total_labels'],2)
        restarted=create_app(self.root/'data',disciplines=WITH_TELECOM).test_client()
        self.assertTrue(next(r for r in restarted.get(f'/api/v1/projects/{self.project}/nomenclature-rules').json if r['pattern']=='W')['active'])


class CadTests(Base):
    def cad(self):
        d=ezdxf.new();d.layers.new('HIDDEN',dxfattribs={'color':-1})
        b=d.blocks.new('DEVICE');b.add_circle((0,0),2)
        parent=d.blocks.new('GROUP');parent.add_blockref('DEVICE',(0,0),dxfattribs={'layer':'0'})
        d.modelspace().add_lwpolyline([(0,0),(400,0),(400,300),(0,300)],close=True)
        for x in (50,150,250):d.modelspace().add_blockref('DEVICE',(x,150))
        d.modelspace().add_blockref('DEVICE',(50,250),dxfattribs={'layer':'HIDDEN'})
        # An explicitly visible child layer still inherits an invisible parent.
        parent2=d.blocks.new('GROUP2');parent2.add_blockref('DEVICE',(0,0),dxfattribs={'layer':'0'})
        d.modelspace().add_blockref('GROUP2',(150,250),dxfattribs={'layer':'0','invisible':1})
        path=self.root/'test.dxf';d.saveas(path)
        return self.upload(path.read_bytes(),'test.dxf')

    def test_cad_requires_preview_excludes_hidden_ancestors_and_rejects_stale_receipt(self):
        file=self.cad();sources=self.get(f'/files/{file}/auto-sources').json
        body=dict(category_id='SDAI-001',sources=sources)
        self.assertEqual(self.post(f'/files/{file}/auto-count-cad',body).status_code,409)
        preview=self.post(f'/files/{file}/auto-count-cad/preview',body)
        self.assertEqual(preview.status_code,200,preview.json)
        self.assertEqual(preview.json['counts']['hidden'],2)
        self.assertEqual(preview.json['counts']['will_update'],3)
        rows=self.get(f'/files/{file}/marks').json;m=next(m for m in rows if m['id'] in preview.json['eligible_ids'])
        self.patch('/marks',{'changes':[{'id':m['id'],'version':m['version']}],'updates':{'note':'Revisão'}})
        self.assertEqual(self.post(f'/files/{file}/auto-count-cad',dict(body,preview_token=preview.json['preview_token'])).status_code,409)
        preview=self.post(f'/files/{file}/auto-count-cad/preview',body).json
        counted=self.post(f'/files/{file}/auto-count-cad',dict(body,preview_token=preview['preview_token']))
        self.assertEqual(counted.status_code,200,counted.json);self.assertEqual(counted.json['pending'],3)
        rows=self.get(f'/files/{file}/marks').json;found=[m for m in rows if m['category_id']=='SDAI-001']
        self.assertEqual(len(found),3);self.assertTrue(all(m['status']=='pending' and m['attrs']['score']==1 for m in found))
        again=self.post(f'/files/{file}/auto-count-cad/preview',body).json
        self.assertEqual(again['counts']['will_update'],0);self.assertEqual(again['counts']['already_pending'],3)
        self.patch('/marks',{'changes':[{'id':m['id'],'version':m['version']} for m in found],'updates':{'status':'confirmed'}})
        again=self.post(f'/files/{file}/auto-count-cad/preview',body).json
        self.assertEqual((again['counts']['will_update'],again['counts']['already_confirmed']),(0,3))

    def test_previously_confirmed_hidden_blocks_leave_totals_only_after_explicit_review(self):
        file=self.cad();rows=self.get(f'/files/{file}/marks').json
        self.patch('/marks',{'changes':[{'id':r['id'],'version':r['version']} for r in rows],
                           'updates':{'status':'confirmed','category_id':'SDAI-001'}})
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').json['items'][0]['quantity'],5)
        body=dict(category_id='SDAI-001',sources=self.get(f'/files/{file}/auto-sources').json)
        preview=self.post(f'/files/{file}/auto-count-cad/preview',body).json
        self.assertEqual(preview['counts']['will_reopen'],2)
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').json['items'][0]['quantity'],5)
        applied=self.post(f'/files/{file}/auto-count-cad',dict(body,preview_token=preview['preview_token']))
        self.assertEqual(applied.status_code,200,applied.json);self.assertEqual(applied.json['reopened'],2)
        self.assertEqual(self.get(f'/projects/{self.project}/export.json').json['items'][0]['quantity'],3)

    def test_modified_cad_original_cannot_be_confirmed_from_an_old_preview(self):
        file=self.cad();body=dict(category_id='SDAI-001',sources=self.get(f'/files/{file}/auto-sources').json)
        preview=self.post(f'/files/{file}/auto-count-cad/preview',body).json
        path=self.root/'data'/'files'/file/'original.dxf'
        path.write_bytes(path.read_bytes()+b'\n999\nmodified\n')
        result=self.post(f'/files/{file}/auto-count-cad',dict(body,preview_token=preview['preview_token']))
        self.assertEqual(result.status_code,400,result.json)
        self.assertTrue(all(m['status']=='pending' for m in self.get(f'/files/{file}/marks').json))

    def test_cad_search_skips_rejected_zone_and_outside_page_blocks(self):
        file=self.cad();rows=self.get(f'/files/{file}/marks').json
        eligible=self.post(f'/files/{file}/auto-count-cad/preview',dict(category_id='SDAI-001',sources=self.get(f'/files/{file}/auto-sources').json)).json['eligible_ids']
        active=[m for m in rows if m['id'] in eligible]
        self.patch('/marks',{'changes':[{'id':active[0]['id'],'version':active[0]['version']}],'updates':{'status':'rejected'}})
        with connect(self.app.config['DB_PATH']) as db:db.execute('UPDATE marks SET x=1.5 WHERE id=?',(active[1]['id'],))
        old=self.file;self.file=file
        self.zone({'x':active[2]['x']-.01,'y':active[2]['y']-.01,'width':.02,'height':.02})
        self.file=old
        body=dict(category_id='SDAI-001',sources=self.get(f'/files/{file}/auto-sources').json)
        preview=self.post(f'/files/{file}/auto-count-cad/preview',body).json
        self.assertEqual(preview['counts']['will_update'],0)
        self.assertEqual(preview['counts']['outside_page'],1);self.assertEqual(preview['counts']['rejected'],2)
        counted=self.post(f'/files/{file}/auto-count-cad',dict(body,preview_token=preview['preview_token']))
        self.assertEqual(counted.json['pending'],0)


class StorageTests(Base):
    def test_backup_blocks_concurrent_edits_until_database_and_files_are_snapshotted(self):
        mark=self.mark();snapshotted=threading.Event();release=threading.Event();edited=threading.Event();results={}
        original=storage.snapshot
        def paused_snapshot(source,target):
            original(source,target);snapshotted.set()
            if not release.wait(10):raise RuntimeError('Snapshot did not release')
        def backup():results['backup']=self.app.test_client().post('/api/v1/backups',json={},headers=H)
        def edit():
            results['edit']=self.app.test_client().patch('/api/v1/marks',json={'changes':[{'id':mark['id'],'version':mark['version']}],
                         'updates':{'note':'Depois do backup'}},headers=H)
            edited.set()
        with patch('bauen.storage.snapshot',side_effect=paused_snapshot):
            backup_thread=threading.Thread(target=backup);backup_thread.start()
            self.assertTrue(snapshotted.wait(10));edit_thread=threading.Thread(target=edit);edit_thread.start()
            try:self.assertFalse(edited.wait(.05))
            finally:release.set();backup_thread.join(10);edit_thread.join(10)
        self.assertEqual(results['backup'].status_code,201,results['backup'].json)
        self.assertEqual(results['edit'].status_code,200,results['edit'].json)
        path=self.root/'data'/'backups'/results['backup'].json['name']
        with storage.staged_import(path) as (stage,_):
            with connect(stage/'quantitativos.sqlite3') as db:
                self.assertEqual(db.execute('SELECT note FROM marks WHERE id=?',(mark['id'],)).fetchone()[0],'')
        self.assertEqual(self.rows()[0]['note'],'Depois do backup')

    def test_failed_import_rolls_back_files_and_never_merges_custom_catalogs(self):
        target=self.root/'empty';client=create_app(target).test_client()
        body={'source':str(self.root/'data')}
        preview=client.post('/api/v1/data/import-preview',json=body,headers=H).json
        original=storage.os.replace
        def fail_database_replace(source,destination):
            if Path(destination)==target/'quantitativos.sqlite3':raise OSError('Falha simulada ao instalar banco')
            return original(source,destination)
        with patch('bauen.storage.os.replace',side_effect=fail_database_replace):
            result=client.post('/api/v1/data/import',json=dict(body,preview_token=preview['preview_token']),headers=H)
        self.assertEqual(result.status_code,400,result.json)
        self.assertEqual(client.get('/api/v1/projects').json,[]);self.assertEqual(list((target/'files').iterdir()),[])
        client.post('/api/v1/catalog',json={'name':'Meu equipamento','color':'#123456'},headers=H)
        self.assertEqual(client.post('/api/v1/data/import-preview',json=body,headers=H).status_code,409)

    def test_changed_original_in_legacy_directory_is_rejected(self):
        original=self.root/'data'/'files'/self.file/'original.pdf';original.write_bytes(b'alterado')
        target=create_app(self.root/'destination').test_client()
        result=target.post('/api/v1/data/import-preview',json={'source':str(self.root/'data')},headers=H)
        self.assertEqual(result.status_code,400,result.json);self.assertIn('SHA-256',result.json['error'])

    def test_backup_restore_and_migration_rebase_paths_preserve_all_data(self):
        mark=self.mark();self.zone({'x':.7,'y':.7,'width':.1,'height':.1})
        file=self.get(f'/files/{self.file}').json
        self.patch(f'/files/{self.file}',dict(version=file['version'],removed=True,confirm_name=file['name']))
        result=self.post('/backups',{})
        self.assertEqual(result.status_code,201,result.json)
        backup=self.root/'data'/'backups'/result.json['name']
        download=self.get('/backups/'+result.json['name']);self.assertEqual(download.status_code,200)
        with zipfile.ZipFile(io.BytesIO(download.data)) as z:
            self.assertIn(f'files/{self.file}/original.pdf',z.namelist());self.assertIn('backup.json',z.namelist())
        download.close()
        dest=self.root/'restored';client=create_app(dest).test_client()
        body={'source':str(backup)}
        preview=client.post('/api/v1/data/import-preview',json=body,headers=H)
        self.assertEqual(preview.status_code,200,preview.json);self.assertEqual(preview.json['marks'],1)
        applied=client.post('/api/v1/data/import',json=dict(body,preview_token=preview.json['preview_token']),headers=H)
        self.assertEqual(applied.status_code,200,applied.json)
        with connect(dest/'quantitativos.sqlite3') as db:
            restored=db.execute('SELECT * FROM files WHERE id=?',(self.file,)).fetchone()
            self.assertEqual(restored['removed'],1);self.assertEqual(restored['path'],str(dest/'files'/self.file/'original.pdf'))
            self.assertEqual(db.execute('SELECT id FROM marks').fetchone()[0],mark['id'])
            self.assertEqual(db.execute('SELECT count(*) FROM exclusion_zones').fetchone()[0],1)
        self.assertTrue(backup.is_file());self.assertEqual((dest/'files'/self.file/'original.pdf').read_bytes(),self.pdf)
        self.assertEqual(client.post('/api/v1/data/import-preview',json=body,headers=H).status_code,409)

    def test_legacy_schema_upgrade_creates_backup_and_preserves_decisions(self):
        m=self.mark()
        with connect(self.app.config['DB_PATH']) as db:
            for table,columns in (('projects',('archived','version')),('files',('removed','version'))):
                for column in columns:db.execute(f'ALTER TABLE {table} DROP COLUMN {column}')
        app=create_app(self.root/'data');rows=app.test_client().get(f'/api/v1/files/{self.file}/marks').json
        self.assertEqual(rows[0]['id'],m['id']);self.assertEqual(rows[0]['status'],'confirmed')
        backups=list((self.root/'data'/'backups').glob('*.zip'));self.assertEqual(len(backups),1)
        with storage.staged_import(backups[0]) as (_,info):self.assertEqual(info['marks'],1)

    def test_stable_path_override_and_directory_import_with_stale_preview(self):
        self.assertEqual(storage.default_data_dir({'LOCALAPPDATA':'C:/Users/test/AppData/Local'},'win32'),Path('C:/Users/test/AppData/Local/BAUEN/Quantitativos'))
        with patch.dict('os.environ',{'BAUEN_DATA_DIR':str(self.root/'fixed')}):
            self.assertEqual(create_app().config['DATA_DIR'],(self.root/'fixed').resolve())
            self.assertEqual(create_app().config['DATA_DIR'],(self.root/'fixed').resolve())
        target=self.root/'imported';client=create_app(target).test_client();body={'source':str(self.root/'data')}
        preview=client.post('/api/v1/data/import-preview',json=body,headers=H)
        self.assertEqual(preview.status_code,200,preview.json)
        self.mark()
        applied=client.post('/api/v1/data/import',json=dict(body,preview_token=preview.json['preview_token']),headers=H)
        self.assertEqual(applied.status_code,409,applied.json)
        self.assertEqual(client.get('/api/v1/projects').json,[])
        preview=client.post('/api/v1/data/import-preview',json=body,headers=H).json
        applied=client.post('/api/v1/data/import',json=dict(body,preview_token=preview['preview_token']),headers=H)
        self.assertEqual(applied.status_code,200,applied.json)
        self.assertEqual(len(client.get('/api/v1/projects').json),1)

    def test_malformed_backup_and_traversal_never_modify_destination(self):
        target=create_app(self.root/'safe').test_client()
        archive=self.root/'malicious.zip';evil=b'bad'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('../outside',evil)
            z.writestr('backup.json',json.dumps({'format':'bauen-backup-v1','files':[{'path':'../outside','size':3,'sha256':'bad'}]}))
        bad=target.post('/api/v1/data/import-preview',json={'source':str(archive)},headers=H)
        self.assertEqual(bad.status_code,400,bad.json)
        self.assertFalse((self.root/'outside').exists());self.assertEqual(target.get('/api/v1/projects').json,[])
        archive.write_bytes(b'not a zip')
        self.assertEqual(target.post('/api/v1/data/import-preview',json={'source':str(archive)},headers=H).status_code,400)
        result=self.post('/backups',{}).json;real=self.root/'data'/'backups'/result['name']
        corrupt=self.root/'corrupt.zip'
        with zipfile.ZipFile(real) as inp,zipfile.ZipFile(corrupt,'w') as out:
            for name in inp.namelist():out.writestr(name,b'corrupted' if name.endswith('original.pdf') else inp.read(name))
        bad=target.post('/api/v1/data/import-preview',json={'source':str(corrupt)},headers=H)
        self.assertEqual(bad.status_code,400,bad.json)


if __name__=='__main__':unittest.main()
