import sqlite3
import json
import uuid
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
from . import disciplines, floors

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

# Referências: imagens de símbolos de legendas antigas, que vêm com o programa e vão para o banco na
# instalação. Não ficam na página: o sistema usa como último recurso e como exemplo para a IA.
REFERENCIAS = Path(__file__).resolve().parent/'referencias'

def reference_symbols():
    manifest=REFERENCIAS/'manifesto.json'
    return json.loads(manifest.read_text(encoding='utf-8')).get('symbols',[]) if manifest.is_file() else []

# Equipamentos do catálogo que viraram um só: {antigo: o que fica}. O módulo relé tem a mesma função
# do módulo de comando de sirenes; os dois são o Módulo de comando.
JUNTADOS = {'SDAI-009': 'SDAI-008'}
RENOMEADOS = {'SDAI-008': ('Módulo de comando de sirenes', 'Módulo de comando')}
TABELAS_COM_EQUIPAMENTO = ('marks','symbol_templates','pilot_labels','nomenclature_rules','legend_links','survey_opinions')

def passar_equipamento(db, antigo, novo):
    """Tudo o que é do equipamento ``antigo`` passa para ``novo``, e o antigo sai do catálogo. Devolve os projetos tocados."""
    projetos={r[0] for r in db.execute('SELECT DISTINCT f.project_id FROM marks m JOIN files f ON f.id=m.file_id WHERE m.category_id=?',(antigo,))}
    for tabela in ('symbol_templates','pilot_labels','nomenclature_rules','legend_links'):
        projetos|={r[0] for r in db.execute(f'SELECT DISTINCT project_id FROM {tabela} WHERE category_id=?',(antigo,))}
    for tabela in TABELAS_COM_EQUIPAMENTO:
        db.execute(f'UPDATE {tabela} SET category_id=? WHERE category_id=?',(novo,antigo))
    for r in db.execute('SELECT id,compatible_categories FROM nomenclature_rules').fetchall():
        lista=json.loads(r['compatible_categories'] or '[]')
        if antigo in lista:
            db.execute('UPDATE nomenclature_rules SET compatible_categories=? WHERE id=?',(json.dumps(list(dict.fromkeys(novo if c==antigo else c for c in lista))),r['id']))
    db.execute('DELETE FROM catalog WHERE id=?',(antigo,))
    return projetos

def juntar(db):
    """Passa tudo dos equipamentos juntados para o que fica e tira o antigo do catálogo. Vai para o Histórico."""
    for antigo,novo in JUNTADOS.items():
        if not db.execute('SELECT 1 FROM catalog WHERE id=?',(antigo,)).fetchone():continue
        projetos=passar_equipamento(db,antigo,novo)
        for projeto in sorted(projetos):
            audit(db,projeto,'catalog.merge',antigo,{'equipamento':antigo},{'equipamento':novo},author='Sistema',
                  reason='Módulo relé e Módulo de comando de sirenes têm a mesma função: agora são o Módulo de comando.')
    for id,(antes,depois) in RENOMEADOS.items():
        db.execute('UPDATE catalog SET name=? WHERE id=? AND name=?',(depois,id,antes))
    padronizar(db)

def padronizar(db):
    """Equipamento cadastrado todo em maiúsculas passa ao padrão do catálogo (Acionador de emergência PNE)."""
    from .survey.names import padrao
    for r in db.execute("SELECT id,name FROM catalog WHERE id LIKE 'CUSTOM-%'").fetchall():
        nome=padrao(r['name'])
        if nome!=r['name']:
            db.execute('UPDATE catalog SET name=? WHERE id=?',(nome,r['id']))

def referencias(db):
    """Grava no banco as Referências que vêm com o programa e ainda não estão lá."""
    for entry in reference_symbols():
        imagem=REFERENCIAS/entry['image']
        if entry['id'] in JUNTADOS or not imagem.is_file():continue
        db.execute('INSERT OR IGNORE INTO reference_symbols(id,discipline,name,png,info) VALUES(?,?,?,?,?)',
                   (entry['id'],entry['discipline'],entry['name'],imagem.read_bytes(),
                    json.dumps({k:v for k,v in entry.items() if k not in ('id','discipline','name','image')},ensure_ascii=False)))
        db.execute('UPDATE reference_symbols SET name=? WHERE id=? AND name<>?',(entry['name'],entry['id'],entry['name']))

# Colunas criadas depois da primeira versão: entram sem mexer no que já está salvo.
ADDED = {'audit':{'author':"TEXT NOT NULL DEFAULT 'Usuário'",'reason':'TEXT','run_id':'TEXT'},
         'projects':{'archived':'INTEGER NOT NULL DEFAULT 0','version':'INTEGER NOT NULL DEFAULT 1',
                     'settings':"TEXT NOT NULL DEFAULT '{}'"},
         'files':{'removed':'INTEGER NOT NULL DEFAULT 0','version':'INTEGER NOT NULL DEFAULT 1',
                  'pavimento':"TEXT NOT NULL DEFAULT ''",'pavimento_ordem':'REAL NOT NULL DEFAULT 0',
                  'disciplina':"TEXT NOT NULL DEFAULT ''"},
         'symbol_templates':{'origin':"TEXT NOT NULL DEFAULT 'amostra'",'mark_id':'TEXT'}}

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
    CREATE TABLE IF NOT EXISTS reference_symbols(id TEXT PRIMARY KEY,discipline TEXT NOT NULL,name TEXT NOT NULL,
      png BLOB NOT NULL,info TEXT NOT NULL DEFAULT '{}');
    ''')
    # Additive upgrade: existing decisions, primary keys and audit stay intact.
    for table,columns in ADDED.items():
        existing={r['name'] for r in db.execute('PRAGMA table_info('+table+')')}
        for name,definition in columns.items():
            if name not in existing:db.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')
        if table=='files' and 'pavimento' not in existing:
            for project,id,file,floor in floors.fill(db):
                audit(db,project,'file.floor',id,{'name':file,'pavimento':''},{'name':file,'pavimento':floor,'origem':'código do arquivo'},author='Sistema')
        if table=='files' and 'disciplina' not in existing:disciplines.fill(db)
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
            if entry['id'] in JUNTADOS:continue
            db.execute('INSERT OR IGNORE INTO catalog(id,discipline,name,color) VALUES(?,?,?,?)',
                       (entry['id'],entry['discipline'],entry['name'],palette.get(entry['discipline'],'#64748b')))
        juntar(db)
        referencias(db)

def audit(db, project, action, entity, before=None, after=None, author=USER, reason=None, run=None):
    """Evento do Histórico: quem fez, quando e por quê. ``run`` agrupa os de um levantamento automático."""
    db.execute('INSERT INTO audit(project_id,action,entity_id,before_json,after_json,created,author,reason,run_id) VALUES(?,?,?,?,?,?,?,?,?)',
      (project,action,entity,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False),now(),author,reason,run))
