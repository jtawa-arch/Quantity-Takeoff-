"""Stable user data, consistent backups and validated imports into an empty base."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import sys
import tempfile
import uuid
import zipfile

from . import __version__


def default_data_dir(env=None, platform=None):
    env=os.environ if env is None else env;platform=sys.platform if platform is None else platform
    if env.get('BAUEN_DATA_DIR'):return Path(env['BAUEN_DATA_DIR']).expanduser().resolve()
    if platform=='win32':
        base=Path(env.get('LOCALAPPDATA') or Path.home()/'AppData'/'Local')
        return base/'BAUEN'/'Quantitativos'
    return Path(env.get('XDG_DATA_HOME') or Path.home()/'.local'/'share')/'bauen-quantitativos'


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def snapshot(source,target):
    with closing(sqlite3.connect(Path(source).resolve().as_uri()+'?mode=ro',uri=True,timeout=30)) as original:
        with closing(sqlite3.connect(target)) as copy:original.backup(copy)
    with closing(sqlite3.connect(target)) as check:
        if check.execute('PRAGMA quick_check').fetchone()[0]!='ok':
            raise ValueError('O banco não passou na verificação de integridade.')


def data_files(root):
    folder=Path(root)/'files'
    if folder.is_symlink():raise ValueError('A pasta files não pode ser um atalho/symlink.')
    if folder.exists():
        for item in sorted(folder.rglob('*')):
            if item.is_symlink():raise ValueError('A pasta de dados contém atalhos/symlinks. Use arquivos locais.')
            if item.is_file():yield item


def create_backup(root):
    """Caller holds the application data gate until DB and files are snapshotted."""
    root=Path(root);folder=root/'backups';folder.mkdir(exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    name=f'BAUEN-backup-{stamp}-{uuid.uuid4().hex[:8]}.zip'
    output=folder/name;partial=folder/(name+'.tmp')
    try:
        with tempfile.TemporaryDirectory(prefix='bauen-backup-') as tmp:
            copy=Path(tmp)/'quantitativos.sqlite3';snapshot(root/'quantitativos.sqlite3',copy)
            entries=[]
            with zipfile.ZipFile(partial,'w',zipfile.ZIP_DEFLATED,compresslevel=4) as archive:
                for path,relative in [(copy,'quantitativos.sqlite3'),
                                      *((p,p.relative_to(root).as_posix()) for p in data_files(root))]:
                    entries.append({'path':relative,'size':path.stat().st_size,'sha256':digest(path)})
                    archive.write(path,relative)
                archive.writestr('backup.json',json.dumps({'format':'bauen-backup-v1',
                    'application_version':__version__,'created_at':datetime.now(timezone.utc).isoformat(),
                    'files':entries},ensure_ascii=False,indent=2))
        os.replace(partial,output)
    finally:partial.unlink(missing_ok=True)
    return {'name':name,'size':output.stat().st_size,'sha256':digest(output)}


AUTO_KEEP=5


def auto_backups(root):
    """Cópias automáticas do banco, da mais nova para a mais antiga."""
    return sorted((Path(root)/'backups'/'auto').glob('quantitativos-*.sqlite3'),reverse=True)


def auto_backup(root,keep=AUTO_KEEP):
    """Cópia do banco ao abrir o programa; ficam as ``keep`` mais recentes.

    Só o banco: os originais das plantas não mudam depois de importados (o SHA-256 confere) e já
    entram no backup completo. Para restaurar, troque ``quantitativos.sqlite3`` por uma destas cópias
    com o programa fechado.
    """
    root=Path(root);source=root/'quantitativos.sqlite3'
    if not source.is_file():return None
    folder=root/'backups'/'auto';folder.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target=folder/f'quantitativos-{stamp}.sqlite3';partial=folder/(target.name+'.tmp')
    try:
        snapshot(source,partial);os.replace(partial,target)
    finally:partial.unlink(missing_ok=True)
    for old in auto_backups(root)[keep:]:old.unlink(missing_ok=True)
    return target


def validate_database(folder):
    path=folder/'quantitativos.sqlite3'
    with closing(sqlite3.connect(path)) as db:
        db.row_factory=sqlite3.Row
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'projects','files','marks','catalog','audit'}<=tables:
            raise ValueError('A pasta não contém uma base BAUEN válida.')
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('A base tem erros de integridade/referências.')
        for row in db.execute('SELECT id,path,converted_path,sha256 FROM files'):
            if not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}',row['id']):raise ValueError('ID de arquivo inválido na base.')
            for field in ('path','converted_path'):
                if not row[field]:continue
                name=row[field].replace('\\','/').split('/')[-1]
                if not name or not (folder/'files'/row['id']/name).is_file():
                    raise ValueError('Falta um original ou DXF convertido. Selecione a pasta data completa.')
                if field=='path' and digest(folder/'files'/row['id']/name)!=row['sha256']:
                    raise ValueError('Um original foi alterado: SHA-256 diferente do registrado na importação.')
        counts={'projects':db.execute('SELECT count(*) FROM projects').fetchone()[0],
                'drawings':db.execute('SELECT count(*) FROM files').fetchone()[0],
                'marks':db.execute('SELECT count(*) FROM marks').fetchone()[0]}
    return counts


@contextmanager
def staged_import(source):
    source=Path(source).expanduser().resolve()
    with tempfile.TemporaryDirectory(prefix='bauen-import-') as tmp:
        stage=Path(tmp)
        if source.is_dir():
            if not (source/'quantitativos.sqlite3').is_file():source=source/'data'
            if not (source/'quantitativos.sqlite3').is_file():raise ValueError('Banco não encontrado nessa pasta.')
            snapshot(source/'quantitativos.sqlite3',stage/'quantitativos.sqlite3')
            (stage/'files').mkdir()
            for item in data_files(source):
                target=stage/item.relative_to(source);target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(item,target)
        elif source.is_file() and source.suffix.lower()=='.zip':
            with zipfile.ZipFile(source) as archive:
                records=archive.infolist();names=[r.filename for r in records]
                if len(names)!=len(set(names)) or len(names)>500000:
                    raise ValueError('Backup com entradas duplicadas ou em excesso.')
                if 'backup.json' not in names:raise ValueError('Use um ZIP de backup gerado pelo BAUEN, não o ZIP do aplicativo.')
                if archive.getinfo('backup.json').file_size>20*1024*1024:raise ValueError('Manifesto de backup excessivo.')
                manifest=json.loads(archive.read('backup.json'))
                if manifest.get('format')!='bauen-backup-v1':raise ValueError('Formato de backup inválido.')
                entries=manifest['files'];expected={e['path']:e for e in entries}
                if len(expected)!=len(entries) or set(names)!={'backup.json',*expected}:
                    raise ValueError('Conteúdo do backup não corresponde ao manifesto.')
                if sum(r.file_size for r in records)>50*1024**3:raise ValueError('Backup excede 50 GB descompactados.')
                for record in records:
                    path=PurePosixPath(record.filename)
                    if (path.as_posix()!=record.filename or path.is_absolute() or any(p in ('..','.') for p in path.parts) or
                        '\\' in record.filename or ':' in record.filename or
                        stat.S_ISLNK(record.external_attr>>16) or
                        not (record.filename in ('backup.json','quantitativos.sqlite3') or
                             record.filename.startswith('files/'))):
                        raise ValueError('Caminho inválido no backup.')
                    if record.filename=='backup.json':continue
                    entry=expected[record.filename]
                    if entry['size']!=record.file_size:raise ValueError('Tamanho divergente no backup.')
                    target=stage/path;target.parent.mkdir(parents=True,exist_ok=True)
                    with archive.open(record) as inp,target.open('wb') as out:shutil.copyfileobj(inp,out)
                    if digest(target)!=entry['sha256']:raise ValueError('Backup corrompido: SHA-256 divergente.')
            (stage/'files').mkdir(exist_ok=True)
        else:raise ValueError('Informe uma pasta data ou um ZIP de backup local.')
        counts=validate_database(stage)
        fingerprints=[(p.relative_to(stage).as_posix(),digest(p)) for p in
                      [stage/'quantitativos.sqlite3',*data_files(stage)]]
        fingerprint=hashlib.sha256(json.dumps(fingerprints,sort_keys=True).encode()).hexdigest()
        yield stage,dict(counts,files=len(fingerprints)-1,fingerprint=fingerprint,source=str(source))


def is_empty(root):
    path=Path(root)/'quantitativos.sqlite3'
    if path.exists():
        with closing(sqlite3.connect(path)) as db:
            if db.execute('SELECT count(*) FROM projects').fetchone()[0]:return False
            if db.execute("SELECT count(*) FROM catalog WHERE id LIKE 'CUSTOM-%'").fetchone()[0]:return False
    return not any(data_files(root))


def install_stage(stage,root):
    """Import only into an empty destination; no merging or overwriting projects."""
    from .db import init
    root=Path(root);stage=Path(stage)
    if not is_empty(root):raise ValueError('A base atual contém projetos. Importe em uma pasta de dados nova; não há mesclagem automática.')
    root.mkdir(parents=True,exist_ok=True)
    init(stage/'quantitativos.sqlite3')
    with closing(sqlite3.connect(stage/'quantitativos.sqlite3')) as db:
        for id,old,converted in db.execute('SELECT id,path,converted_path FROM files').fetchall():
            def relocated(value):return str(root/'files'/id/value.replace('\\','/').split('/')[-1]) if value else None
            db.execute('UPDATE files SET path=?,converted_path=? WHERE id=?',(relocated(old),relocated(converted),id))
        db.commit();db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    # Copy to the destination filesystem before atomic renames (Windows included).
    with tempfile.TemporaryDirectory(prefix='bauen-install-',dir=root.parent) as tmp:
        local=Path(tmp);shutil.copy2(stage/'quantitativos.sqlite3',local/'new.sqlite3')
        shutil.copytree(stage/'files',local/'files')
        original=root/'files';original.mkdir(exist_ok=True)
        if any(original.iterdir()):raise ValueError('A pasta de arquivos atual não está vazia.')
        # No active request may hold a DB connection; caller owns the data gate.
        for suffix in ('-wal','-shm'):(root/('quantitativos.sqlite3'+suffix)).unlink(missing_ok=True)
        original.rmdir();os.replace(local/'files',original)
        try:os.replace(local/'new.sqlite3',root/'quantitativos.sqlite3')
        except Exception:
            os.replace(original,local/'files');original.mkdir();raise
