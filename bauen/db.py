import sqlite3
import json
import uuid
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from . import floors

CATALOG = [
 ('SDAI-001','SDAI','Detector de fumaça','#2563eb'),
 ('SDAI-002','SDAI','Detector de temperatura','#3b82f6'),
 ('SDAI-003','SDAI','Acionador manual','#e65c45'),
 ('SDAI-004','SDAI','Avisador sonoro e visual','#f59e0b'),
 ('SDAI-005','SDAI','Central de alarme','#8b5cf6'),
 ('CFTV-001','CFTV','Câmera','#0891b2'),
 ('SCA-001','SCA','Leitor de acesso','#7c3aed'),
 ('SCA-002','SCA','Catraca','#a855f7'),
 ('BMS-001','BMS','Sensor de automação','#059669'),
 ('BMS-002','BMS','Controlador de automação','#0d9488'),
 ('INC-001','INCÊNDIO','Extintor','#dc2626'),
 ('INC-002','INCÊNDIO','Hidrante','#be123c'),
 ('ILU-001','ILUMINAÇÃO','Luminária de emergência','#d97706')]

# Categoria genérica para marcações textuais TMn. As categorias TEL-001..006
# continuam distintas conforme a altura/tipo de montagem lido por simbologia.
CATALOG.append(('TEL-RJ45','TELECOM','Posição de telecomunicações (montagem a revisar)','#a855f7'))
CATALOG.append(('TEL-007','TELECOM','Ponto wireless no teto','#a855f7'))

def uid(): return uuid.uuid4().hex

def now(): return datetime.now(timezone.utc).isoformat()

@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally: db.close()

def reference_symbols():
    manifest=Path(__file__).resolve().parent/'static'/'reference_library'/'manifesto.json'
    return json.loads(manifest.read_text(encoding='utf-8')).get('symbols',[]) if manifest.is_file() else []

# Colunas criadas depois da primeira versão: entram sem mexer no que já está salvo.
ADDED = {'audit':{'author':"TEXT NOT NULL DEFAULT 'Usuário'",'reason':'TEXT','run_id':'TEXT'},
         'projects':{'archived':'INTEGER NOT NULL DEFAULT 0','version':'INTEGER NOT NULL DEFAULT 1',
                     'settings':"TEXT NOT NULL DEFAULT '{}'"},
         'files':{'removed':'INTEGER NOT NULL DEFAULT 0','version':'INTEGER NOT NULL DEFAULT 1',
                  'pavimento':"TEXT NOT NULL DEFAULT ''",'pavimento_ordem':'REAL NOT NULL DEFAULT 0'},
         'symbol_templates':{'origin':"TEXT NOT NULL DEFAULT 'amostra'"}}

USER = 'Usuário'               # Autor das ações da pessoa; etapas e agentes assinam com o próprio nome.

def layout(db):
    """Tabelas e colunas de um banco."""
    names=[r['name'] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return {name:{r['name'] for r in db.execute('PRAGMA table_info('+name+')')} for name in names}

def outdated(path):
    """Diz se falta alguma tabela ou coluna desta versão. O backup vem antes da atualização."""
    with connect(':memory:') as new:
        schema(new);expected=layout(new)
    with connect(path) as db:current=layout(db)
    return any(columns-current.get(table,set()) for table,columns in expected.items())

def schema(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY,name TEXT NOT NULL,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),
      name TEXT NOT NULL,kind TEXT NOT NULL,sha256 TEXT NOT NULL,path TEXT NOT NULL,converted_path TEXT,
      status TEXT NOT NULL,metadata TEXT NOT NULL,created TEXT NOT NULL,UNIQUE(project_id,sha256));
    CREATE TABLE IF NOT EXISTS catalog(id TEXT PRIMARY KEY,discipline TEXT NOT NULL,name TEXT NOT NULL,color TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS marks(id TEXT PRIMARY KEY,file_id TEXT NOT NULL REFERENCES files(id),
      page INTEGER NOT NULL,x REAL NOT NULL,y REAL NOT NULL,category_id TEXT REFERENCES catalog(id),
      source TEXT NOT NULL,source_key TEXT NOT NULL,block TEXT NOT NULL DEFAULT '',layer TEXT NOT NULL DEFAULT '',
      attrs TEXT NOT NULL DEFAULT '{}',status TEXT NOT NULL DEFAULT 'pending',note TEXT NOT NULL DEFAULT '',
      version INTEGER NOT NULL DEFAULT 1,created TEXT NOT NULL,updated TEXT NOT NULL,UNIQUE(file_id,source_key));
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,project_id TEXT NOT NULL,
      action TEXT NOT NULL,entity_id TEXT NOT NULL,before_json TEXT,after_json TEXT,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS symbol_templates(
      id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
      file_id TEXT NOT NULL REFERENCES files(id),
      page INTEGER NOT NULL,category_id TEXT NOT NULL REFERENCES catalog(id),
      x REAL NOT NULL,y REAL NOT NULL,width REAL NOT NULL,height REAL NOT NULL,
      created TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS templates_project ON symbol_templates(project_id,category_id);
    CREATE TABLE IF NOT EXISTS pilot_labels(id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),
      file_id TEXT NOT NULL REFERENCES files(id),page INTEGER NOT NULL,category_id TEXT NOT NULL REFERENCES catalog(id),
      x REAL NOT NULL,y REAL NOT NULL,width REAL NOT NULL,height REAL NOT NULL,label TEXT NOT NULL,
      crop_path TEXT NOT NULL,created TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS nomenclature_rules(
      id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),
      pattern TEXT NOT NULL, category_id TEXT NOT NULL REFERENCES catalog(id),
      family TEXT NOT NULL,port_mode TEXT NOT NULL,port_value INTEGER NOT NULL DEFAULT 0,
      compatible_categories TEXT NOT NULL DEFAULT '[]', active INTEGER NOT NULL DEFAULT 1,
      created TEXT NOT NULL, UNIQUE(project_id,pattern));
    CREATE INDEX IF NOT EXISTS nomenclature_project ON nomenclature_rules(project_id,active);
    CREATE INDEX IF NOT EXISTS marks_file ON marks(file_id);
    CREATE INDEX IF NOT EXISTS pilot_labels_project ON pilot_labels(project_id,category_id,label);
    CREATE TABLE IF NOT EXISTS exclusion_zones(
      id TEXT PRIMARY KEY,file_id TEXT NOT NULL REFERENCES files(id),page INTEGER NOT NULL,
      name TEXT NOT NULL,x REAL NOT NULL,y REAL NOT NULL,width REAL NOT NULL,height REAL NOT NULL,
      version INTEGER NOT NULL DEFAULT 1,created TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS zones_file ON exclusion_zones(file_id,page);
    CREATE TABLE IF NOT EXISTS quality_ground_truth(
      id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),
      name TEXT NOT NULL,created TEXT NOT NULL,sha256 TEXT NOT NULL UNIQUE,
      truth_json TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS quality_runs(
      id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),
      ground_truth_id TEXT NOT NULL REFERENCES quality_ground_truth(id),
      name TEXT NOT NULL,created TEXT NOT NULL,prediction_sha256 TEXT NOT NULL,
      prediction_json TEXT NOT NULL,result_json TEXT NOT NULL);
    CREATE INDEX IF NOT EXISTS quality_runs_project ON quality_runs(project_id,created);
    CREATE TABLE IF NOT EXISTS survey_runs(
      id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),status TEXT NOT NULL,
      scope_json TEXT NOT NULL,options_json TEXT NOT NULL,state_json TEXT NOT NULL DEFAULT '{}',
      summary_json TEXT,created TEXT NOT NULL,finished TEXT);
    CREATE INDEX IF NOT EXISTS survey_runs_project ON survey_runs(project_id,created);
    CREATE TABLE IF NOT EXISTS survey_changes(
      run_id TEXT NOT NULL REFERENCES survey_runs(id),entity TEXT NOT NULL,entity_id TEXT NOT NULL,
      before_json TEXT,version INTEGER NOT NULL,PRIMARY KEY(run_id,entity,entity_id));
    CREATE TABLE IF NOT EXISTS survey_opinions(
      run_id TEXT NOT NULL REFERENCES survey_runs(id),candidate TEXT NOT NULL,file_id TEXT NOT NULL,
      page INTEGER NOT NULL,category_id TEXT,method TEXT NOT NULL,result TEXT NOT NULL,confidence REAL NOT NULL,
      origin TEXT NOT NULL,action TEXT NOT NULL,outcome TEXT NOT NULL,opinion_json TEXT NOT NULL,
      decision_json TEXT NOT NULL,created TEXT NOT NULL,PRIMARY KEY(run_id,candidate));
    CREATE TABLE IF NOT EXISTS legend_links(
      project_id TEXT NOT NULL REFERENCES projects(id),chave TEXT NOT NULL,texto TEXT NOT NULL,
      category_id TEXT REFERENCES catalog(id),sugestao_json TEXT NOT NULL DEFAULT '{}',
      created TEXT NOT NULL,updated TEXT NOT NULL,PRIMARY KEY(project_id,chave));
    ''')
    # Additive upgrade: existing decisions, primary keys and audit stay intact.
    for table,columns in ADDED.items():
        existing={r['name'] for r in db.execute('PRAGMA table_info('+table+')')}
        for name,definition in columns.items():
            if name not in existing:db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
        if table=='files' and 'pavimento' not in existing:
            for project,id,file,floor in floors.fill(db):
                audit(db,project,'file.floor',id,{'name':file,'pavimento':''},{'name':file,'pavimento':floor,'origem':'código do arquivo'},author='Sistema')
    db.execute('CREATE INDEX IF NOT EXISTS audit_project ON audit(project_id,run_id,id)')

def init(path):
    with connect(path) as db:
        db.execute('PRAGMA journal_mode=WAL');schema(db)
        db.executemany('INSERT OR IGNORE INTO catalog VALUES(?,?,?,?)',CATALOG)
        # Enrich built-in categories from visually identified legend references.
        # Reference samples are NOT annotations of counted devices and are never
        # automatically imported as confirmed marks.
        palette={'SDAI':'#e54848','SCA':'#cc35cd','CFTV':'#0891b2',
                 'TELECOM':'#8b5cf6','INFRAESTRUTURA':'#64748b'}
        for entry in reference_symbols():
            db.execute('INSERT OR IGNORE INTO catalog(id,discipline,name,color) VALUES(?,?,?,?)',
                       (entry['id'],entry['discipline'],entry['name'],palette.get(entry['discipline'],'#64748b')))

def audit(db, project, action, entity, before=None, after=None, author=USER, reason=None, run=None):
    """Evento do Histórico: quem fez, quando e por quê. ``run`` agrupa os de um levantamento automático."""
    db.execute('INSERT INTO audit(project_id,action,entity_id,before_json,after_json,created,author,reason,run_id) VALUES(?,?,?,?,?,?,?,?,?)',
      (project,action,entity,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False),now(),author,reason,run))
