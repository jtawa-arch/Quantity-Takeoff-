"""Um projeto em um arquivo .qto: exportar para um colega e importar o que ele mandou.

O backup .bak, salvo pelo Ctrl+S e pelo Finalizar, é o mesmo pacote com outra extensão: reabre do mesmo jeito.

O .qto é um ZIP com ``projeto.json`` (as linhas do projeto em cada tabela, o manifesto dos arquivos
e os equipamentos cadastrados que ele usa) e as pastas ``files/<planta>/`` com os originais, os DXF
convertidos e os recortes. Nada sai do computador: o arquivo vai por e-mail, pasta de rede ou pendrive.

Na importação, tudo é conferido antes de tocar no banco: formato, caminhos, tamanho, SHA-256 de cada
arquivo e se cada linha pertence mesmo ao projeto do pacote. Um projeto que já existe neste computador
pode ser substituído (com backup completo antes) ou entrar como cópia, com identificadores novos.
"""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import tempfile
import zipfile

from . import __version__, disciplines, storage
from .db import audit, juntar, now, uid

FORMATO, MANIFESTO = 'bauen-qto-v1', 'projeto.json'
NOVO, SUBSTITUIR, COPIA = 'novo', 'substituir', 'copia'
EXTENSOES = ('.qto', '.bak')            # Projeto para um colega; backup do levantamento.
MAX_MANIFESTO, MAX_TOTAL, MAX_ENTRADAS = 1024**3, 50*1024**3, 200_000
ID = re.compile(r'[0-9a-f]{32}')
# Um identificador dentro de textos e JSON: 32 hexadecimais que não fazem parte de um SHA-256.
ID_NO_TEXTO = re.compile(r'(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])')

_ARQUIVOS = 'SELECT id FROM files WHERE project_id=:p'
_EXECUCOES = 'SELECT id FROM survey_runs WHERE project_id=:p'
# Pais antes dos filhos. Para cada tabela: quais linhas são do projeto e quem é o dono de cada linha.
TABELAS = [
    ('projects', 'id=:p', ('id', 'projeto')),
    ('files', 'project_id=:p', ('project_id', 'projeto')),
    ('marks', f'file_id IN ({_ARQUIVOS})', ('file_id', 'arquivos')),
    ('exclusion_zones', f'file_id IN ({_ARQUIVOS})', ('file_id', 'arquivos')),
    ('symbol_templates', 'project_id=:p', ('project_id', 'projeto')),
    ('pilot_labels', 'project_id=:p', ('project_id', 'projeto')),
    ('nomenclature_rules', 'project_id=:p', ('project_id', 'projeto')),
    ('quality_ground_truth', 'project_id=:p', ('project_id', 'projeto')),
    ('quality_runs', 'project_id=:p', ('project_id', 'projeto')),
    ('survey_runs', 'project_id=:p', ('project_id', 'projeto')),
    ('survey_changes', f'run_id IN ({_EXECUCOES})', ('run_id', 'execucoes')),
    ('survey_opinions', f'run_id IN ({_EXECUCOES})', ('run_id', 'execucoes')),
    ('legend_links', 'project_id=:p', ('project_id', 'projeto')),
    ('audit', 'project_id=:p', ('project_id', 'projeto'))]
NOMES = [t for t, *_ in TABELAS]
# Tabelas cujo id é do projeto: na cópia, ganham id novo; na importação, não podem ser de outro projeto.
COM_ID = ['projects', 'files', 'marks', 'exclusion_zones', 'symbol_templates', 'pilot_labels', 'nomenclature_rules',
          'quality_ground_truth', 'quality_runs', 'survey_runs']
# Referências que precisam apontar para algo do próprio pacote.
REFERENCIAS = {'symbol_templates': ('file_id', 'arquivos'), 'pilot_labels': ('file_id', 'arquivos'),
               'quality_runs': ('ground_truth_id', 'gabaritos')}


class PacoteInvalido(ValueError):
    """O arquivo não é um .qto válido ou não confere com o próprio manifesto."""


# ---- Exportar --------------------------------------------------------------------------------

def _pastas(root, arquivos):
    """Arquivos de cada planta, sem atalhos: (caminho no disco, caminho no pacote)."""
    for fid in arquivos:
        pasta = Path(root)/'files'/fid
        if pasta.is_symlink():
            raise ValueError('A pasta de uma planta é um atalho. Use arquivos locais.')
        for item in sorted(pasta.rglob('*')) if pasta.exists() else []:
            if item.is_symlink():
                raise ValueError('A pasta de uma planta contém atalhos. Use arquivos locais.')
            if item.is_file():
                yield item, item.relative_to(root).as_posix()


def nome_do_arquivo(nome, extensao='.qto', hora=False):
    """Nome do arquivo a partir do nome do projeto, sem caracteres que o Windows recusa.

    Com ``hora``, os backups do mesmo dia não se sobrescrevem: "Projeto 2026-12-28 14h30.bak"."""
    limpo = re.sub(r'[^\w\- ]+', '', nome, flags=re.UNICODE).strip()[:80] or 'projeto'
    return f"{limpo} {datetime.now().strftime('%Y-%m-%d %Hh%M' if hora else '%Y-%m-%d')}{extensao}"


def exportar(dbpath, root, projeto, destino):
    """Grava o .qto do projeto em ``destino`` (um arquivo). Devolve o resumo do que foi incluído."""
    root, destino = Path(root), Path(destino)
    with closing(sqlite3.connect(Path(dbpath).resolve().as_uri()+'?mode=ro', uri=True, timeout=30)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')                     # Uma leitura só: todas as tabelas do mesmo momento.
        linha = db.execute('SELECT id,name FROM projects WHERE id=?', (projeto,)).fetchone()
        if not linha:
            raise ValueError('Projeto não encontrado.')
        tabelas = {t: [dict(r) for r in db.execute(f'SELECT * FROM {t} WHERE {onde} ORDER BY rowid', {'p': projeto})] for t, onde, _ in TABELAS}
        usados = {r.get('category_id') for t in ('marks', 'symbol_templates', 'pilot_labels', 'nomenclature_rules', 'legend_links') for r in tabelas[t]}
        for regra in tabelas['nomenclature_rules']:
            usados.update(json.loads(regra.get('compatible_categories') or '[]'))
        # Todo equipamento usado, não só os cadastrados à mão: o outro computador pode ter outra versão.
        catalogo = [dict(r) for r in db.execute('SELECT * FROM catalog ORDER BY id') if r['id'] in usados]
    arquivos, parcial = [], destino.with_name(destino.name+'.tmp')
    try:
        with zipfile.ZipFile(parcial, 'w', zipfile.ZIP_DEFLATED, compresslevel=4) as pacote:
            for caminho, relativo in _pastas(root, [f['id'] for f in tabelas['files']]):
                arquivos.append({'caminho': relativo, 'tamanho': caminho.stat().st_size, 'sha256': storage.digest(caminho)})
                pacote.write(caminho, relativo)
            pacote.writestr(MANIFESTO, json.dumps({
                'formato': FORMATO, 'versao_do_app': __version__, 'criado_em': datetime.now(timezone.utc).isoformat(),
                'projeto': {'id': linha['id'], 'nome': linha['name']}, 'tabelas': tabelas, 'catalogo': catalogo,
                'arquivos': arquivos}, ensure_ascii=False))
        os.replace(parcial, destino)
    finally:
        parcial.unlink(missing_ok=True)
    return {'nome': linha['name'], 'plantas': len(tabelas['files']), 'marcacoes': len(tabelas['marks']),
            'arquivos': len(arquivos), 'tamanho': destino.stat().st_size}


# ---- Ler e conferir --------------------------------------------------------------------------

def _conferir_manifesto(m):
    """Formato, tipos e dono de cada linha. Barra um pacote que tente mexer em outro projeto."""
    if not isinstance(m, dict) or m.get('formato') != FORMATO:
        raise PacoteInvalido('Este arquivo não é um projeto .qto do BAUEN, ou é de uma versão mais nova do programa.')
    tabelas, projeto = m.get('tabelas'), m.get('projeto')
    if not isinstance(tabelas, dict) or set(tabelas)-set(NOMES) or not isinstance(projeto, dict):
        raise PacoteInvalido('Projeto .qto com conteúdo desconhecido.')
    for t in NOMES:
        tabelas.setdefault(t, [])
        if not isinstance(tabelas[t], list) or not all(isinstance(r, dict) and all(isinstance(k, str) for k in r) for r in tabelas[t]):
            raise PacoteInvalido(f'Tabela {t} inválida no pacote.')
    if len(tabelas['projects']) != 1 or tabelas['projects'][0].get('id') != projeto.get('id') or not ID.fullmatch(str(projeto.get('id'))):
        raise PacoteInvalido('O pacote deve conter exatamente um projeto.')
    for t in COM_ID:
        ids = [r.get('id') for r in tabelas[t]]
        if not all(isinstance(i, str) and ID.fullmatch(i) for i in ids) or len(ids) != len(set(ids)):
            raise PacoteInvalido(f'Identificadores inválidos ou repetidos em {t}.')
    donos = {'projeto': {projeto['id']}, 'arquivos': {r['id'] for r in tabelas['files']},
             'execucoes': {r['id'] for r in tabelas['survey_runs']}, 'gabaritos': {r['id'] for r in tabelas['quality_ground_truth']}}
    for t, _, (coluna, dono) in TABELAS:
        if any(r.get(coluna) not in donos[dono] for r in tabelas[t]):
            raise PacoteInvalido(f'O pacote tem dados de {t} que não são deste projeto.')
    for t, (coluna, dono) in REFERENCIAS.items():
        if any(r.get(coluna) not in donos[dono] for r in tabelas[t]):
            raise PacoteInvalido(f'O pacote tem {t} que aponta para fora do projeto.')
    catalogo = m.setdefault('catalogo', [])
    if not isinstance(catalogo, list) or not all(isinstance(c, dict) and all(isinstance(c.get(k), str) and 0 < len(c[k]) <= 200
                                                                              for k in ('id', 'discipline', 'name', 'color')) for c in catalogo):
        raise PacoteInvalido('Equipamentos cadastrados inválidos no pacote.')
    if not isinstance(m.get('arquivos'), list):
        raise PacoteInvalido('Manifesto de arquivos ausente.')
    return donos['arquivos']


def _caminho_seguro(nome, arquivos):
    caminho = PurePosixPath(nome)
    partes = caminho.parts
    return (caminho.as_posix() == nome and not caminho.is_absolute() and '\\' not in nome and ':' not in nome
            and len(partes) >= 3 and partes[0] == 'files' and partes[1] in arquivos and not any(p in ('.', '..') for p in partes))


@contextmanager
def abrir(fonte):
    """Extrai e confere um .qto numa pasta temporária. Entrega (pasta, manifesto)."""
    fonte = Path(fonte).expanduser().resolve()
    if not fonte.is_file() or fonte.suffix.lower() not in EXTENSOES:
        raise PacoteInvalido('Informe o caminho de um arquivo .qto ou de um backup .bak.')
    with tempfile.TemporaryDirectory(prefix='bauen-qto-') as tmp:
        pasta = Path(tmp)
        try:
            with zipfile.ZipFile(fonte) as pacote:
                registros = pacote.infolist()
                nomes = [r.filename for r in registros]
                if len(nomes) != len(set(nomes)) or len(nomes) > MAX_ENTRADAS or MANIFESTO not in nomes:
                    raise PacoteInvalido('Projeto .qto incompleto ou com entradas repetidas.')
                if pacote.getinfo(MANIFESTO).file_size > MAX_MANIFESTO or sum(r.file_size for r in registros) > MAX_TOTAL:
                    raise PacoteInvalido('Projeto .qto grande demais.')
                manifesto = json.loads(pacote.read(MANIFESTO))
                arquivos = _conferir_manifesto(manifesto)
                esperados = {a.get('caminho'): a for a in manifesto['arquivos'] if isinstance(a, dict)}
                if len(esperados) != len(manifesto['arquivos']) or set(nomes) != {MANIFESTO, *esperados}:
                    raise PacoteInvalido('O conteúdo do .qto não corresponde ao manifesto.')
                for r in registros:
                    if r.filename == MANIFESTO:
                        continue
                    if not _caminho_seguro(r.filename, arquivos) or stat.S_ISLNK(r.external_attr >> 16) or r.is_dir():
                        raise PacoteInvalido('Caminho inválido dentro do .qto.')
                    entrada = esperados[r.filename]
                    if entrada.get('tamanho') != r.file_size:
                        raise PacoteInvalido('Tamanho divergente dentro do .qto.')
                    alvo = pasta/PurePosixPath(r.filename)
                    alvo.parent.mkdir(parents=True, exist_ok=True)
                    with pacote.open(r) as entrada_zip, alvo.open('wb') as saida:
                        shutil.copyfileobj(entrada_zip, saida)
                    if storage.digest(alvo) != entrada.get('sha256'):
                        raise PacoteInvalido('Projeto .qto corrompido: SHA-256 divergente.')
        except (zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as erro:
            raise PacoteInvalido('O arquivo .qto está corrompido.') from erro
        for f in manifesto['tabelas']['files']:
            for campo in ('path', 'converted_path'):
                if f.get(campo) and not (pasta/'files'/f['id']/_base(f[campo])).is_file():
                    raise PacoteInvalido(f"Falta no .qto o arquivo da planta {f.get('name', '')}.")
        yield pasta, manifesto


def _base(caminho):
    return str(caminho).replace('\\', '/').split('/')[-1]


def detalhes(dbpath, manifesto):
    """O que a tela mostra antes de importar, inclusive se o projeto já existe aqui."""
    t, projeto = manifesto['tabelas'], manifesto['projeto']
    with closing(sqlite3.connect(dbpath)) as db:
        local = db.execute('SELECT name FROM projects WHERE id=?', (projeto['id'],)).fetchone()
    return {'id': projeto['id'], 'nome': projeto.get('nome') or t['projects'][0].get('name', ''), 'versao_do_app': manifesto.get('versao_do_app'),
            'criado_em': manifesto.get('criado_em'), 'plantas': len(t['files']), 'marcacoes': len(t['marks']),
            'confirmadas': sum(m.get('status') == 'confirmed' for m in t['marks']), 'levantamentos': len(t['survey_runs']),
            'existe': bool(local), 'nome_local': local[0] if local else None}


# ---- Importar --------------------------------------------------------------------------------

def _trocar_ids(valor, mapa):
    if isinstance(valor, str):
        return ID_NO_TEXTO.sub(lambda m: mapa.get(m.group(0), m.group(0)), valor)
    return valor


def _colunas(db, tabela):
    return [r[1] for r in db.execute(f'PRAGMA table_info({tabela})')]


def importar(dbpath, root, fonte, modo):
    """Importa um .qto. ``modo``: novo, substituir ou copia. O chamador segura a trava dos dados."""
    root = Path(root)
    with abrir(fonte) as (pasta, manifesto):
        info = detalhes(dbpath, manifesto)
        if info['existe'] and modo not in (SUBSTITUIR, COPIA):
            raise ValueError('Este projeto já existe neste computador. Escolha substituir ou criar uma cópia.')
        if not info['existe'] and modo == SUBSTITUIR:
            modo = NOVO
        tabelas, antigo = manifesto['tabelas'], manifesto['projeto']['id']
        mapa = {r['id']: uid() for t in COM_ID for r in tabelas[t]} if modo == COPIA else {}
        if mapa:
            tabelas = {t: [{k: _trocar_ids(v, mapa) for k, v in r.items()} for r in linhas] for t, linhas in tabelas.items()}
            tabelas['projects'][0]['name'] = f"{tabelas['projects'][0]['name']} (cópia)"[:200]
        projeto = tabelas['projects'][0]['id']
        arquivos = {mapa.get(f, f): f for f in (r['id'] for r in manifesto['tabelas']['files'])}   # novo id → pasta no pacote
        provisoria = Path(tempfile.mkdtemp(prefix='.importando-', dir=root/'files'))
        lixeira = Path(tempfile.mkdtemp(prefix='.substituido-', dir=root/'files'))
        movidas, retiradas = [], []
        try:
            for novo, original in arquivos.items():
                origem = pasta/'files'/original
                (provisoria/novo).mkdir()
                for item in sorted(origem.rglob('*')) if origem.exists() else []:
                    if item.is_file():          # Na cópia, nomes com id (recortes do piloto) acompanham o id novo.
                        alvo = provisoria/novo/_trocar_ids(item.relative_to(origem).as_posix(), mapa)
                        alvo.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(item, alvo)
            avisos = []
            with closing(sqlite3.connect(dbpath, timeout=30)) as db:
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('BEGIN IMMEDIATE')
                try:
                    if modo == SUBSTITUIR:
                        if db.execute("SELECT 1 FROM survey_runs WHERE project_id=? AND status IN ('queued','running')", (antigo,)).fetchone():
                            raise ValueError('Há um levantamento automático em andamento neste projeto. Espere terminar ou cancele.')
                        retiradas = [r['id'] for r in db.execute(_ARQUIVOS, {'p': antigo})]
                        for t, onde, _ in reversed(TABELAS):
                            db.execute(f'DELETE FROM {t} WHERE {onde}', {'p': antigo})
                    for t in COM_ID:
                        ids = [r['id'] for r in tabelas[t]]
                        for i in range(0, len(ids), 500):
                            lote = ids[i:i+500]
                            if db.execute(f"SELECT 1 FROM {t} WHERE id IN ({','.join('?'*len(lote))}) LIMIT 1", lote).fetchone():
                                raise ValueError('Parte deste projeto já existe aqui em outro projeto. Importe como cópia.')
                    gabaritos = {r['sha256'] for r in db.execute('SELECT sha256 FROM quality_ground_truth')}
                    repetidos = {r['id'] for r in tabelas['quality_ground_truth'] if r.get('sha256') in gabaritos}
                    if repetidos:
                        tabelas['quality_ground_truth'] = [r for r in tabelas['quality_ground_truth'] if r['id'] not in repetidos]
                        tabelas['quality_runs'] = [r for r in tabelas['quality_runs'] if r.get('ground_truth_id') not in repetidos]
                        avisos.append(f'{len(repetidos)} gabarito(s) já existiam em outro projeto e ficaram de fora.')
                    for c in manifesto['catalogo']:
                        colunas = [k for k in _colunas(db, 'catalog') if k in c]
                        db.execute(f"INSERT OR IGNORE INTO catalog({','.join(colunas)}) VALUES({','.join('?'*len(colunas))})", [c[k] for k in colunas])
                    try:
                        for t in NOMES:
                            existentes = set(_colunas(db, t))-({'id'} if t == 'audit' else set())
                            for r in tabelas[t]:
                                if t == 'files':
                                    r = dict(r, **{campo: str(root/'files'/r['id']/_base(r[campo])) if r.get(campo) else None for campo in ('path', 'converted_path')})
                                colunas = [k for k in r if k in existentes]
                                db.execute(f"INSERT INTO {t}({','.join(colunas)}) VALUES({','.join('?'*len(colunas))})", [r[k] for k in colunas])
                    except sqlite3.IntegrityError as erro:
                        raise PacoteInvalido('O projeto .qto tem dados incompletos ou referências quebradas.') from erro
                    for r in tabelas['files']:  # Planta de versão sem disciplina: a do código do arquivo.
                        if 'disciplina' not in r:
                            db.execute('UPDATE files SET disciplina=? WHERE id=?', (disciplines.suggest(r['name']), r['id']))
                    juntar(db)                 # Projeto de versão antiga: equipamentos juntados passam para o que ficou.
                    audit(db, projeto, 'project.import', projeto, after={'modo': modo, 'origem': Path(fonte).name, 'versao_do_app': manifesto.get('versao_do_app'),
                          'plantas': len(tabelas['files']), 'marcacoes': len(tabelas['marks']), 'avisos': avisos}, author='Sistema',
                          reason='Projeto importado de arquivo .qto.')
                    # Por último, as pastas: se algo falhar até aqui, o banco volta e as pastas antigas ficam.
                    for fid in retiradas:
                        if (root/'files'/fid).exists():
                            os.replace(root/'files'/fid, lixeira/fid)
                    for fid in arquivos:
                        os.replace(provisoria/fid, root/'files'/fid)
                        movidas.append(fid)
                    db.commit()
                except BaseException:
                    db.rollback()
                    for fid in movidas:
                        os.replace(root/'files'/fid, provisoria/fid)
                    for fid in retiradas:
                        if (lixeira/fid).exists() and not (root/'files'/fid).exists():
                            os.replace(lixeira/fid, root/'files'/fid)
                    raise
        finally:
            shutil.rmtree(provisoria, ignore_errors=True)
            shutil.rmtree(lixeira, ignore_errors=True)
    return dict(info, modo=modo, projeto=projeto, avisos=avisos)
