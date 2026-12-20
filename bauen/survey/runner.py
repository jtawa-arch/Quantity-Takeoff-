"""Execução do levantamento automático: uma por vez, em segundo plano.

A fila roda no servidor, fora da tela. O banco só fica preso enquanto o projeto é lido, no começo,
e enquanto o resultado é gravado, no fim. Cancelar, falhar ou fechar o programa no meio não muda
nada no levantamento; ao continuar, o que já foi calculado volta do cache.
"""
from collections import Counter, defaultdict
from contextlib import contextmanager, nullcontext
import json
import logging
from pathlib import Path
import threading
import time

from flask import g

from .. import settings, zones
from ..db import USER, audit, connect, now, uid
from ..storage import digest
from ..tasks import Cancelled, portion, progress
from ..sheet import open_sheet
from . import agent, aprender, contracts, counter, legenda_ia, library, names, stages, store

ETAPAS = tuple(stages.ETAPAS)
MAX_PENDENTES = 60                     # Linhas da legenda que esperam aprovação, no resumo.


def _etapas(escolhas):
    return {etapa: {'estado': 'espera', 'progresso': 0, 'itens': None, 'implementacao': escolhas[etapa], 'aviso': None} for etapa in ETAPAS}


class Executor:
    """Fila dos levantamentos. ``original`` dá o caminho do PDF de um arquivo; ``regras`` e ``motor`` vêm do aplicativo."""

    def __init__(self, app, banco, motor, original, regras):
        self.app, self.banco, self.motor, self.original, self.regras = app, banco, motor, original, regras
        self.caminho, self.scope = app.config['DB_PATH'], app.config['SCOPE']
        self.cache = Path(app.config['DATA_DIR'])/'cache'
        self.vivos, self.aviso, self.linha = {}, threading.Condition(), None
        with self._base() as db:               # O programa fechou no meio: nada foi gravado, dá para continuar.
            db.execute("UPDATE survey_runs SET status='interrupted' WHERE status IN ('queued','running')")

    @contextmanager
    def _base(self):
        with self.banco, connect(self.caminho) as db:
            yield db

    # ---- Comandos da tela ----

    def iniciar(self, db, projeto, escopo, opcoes, id=None):
        """Põe na fila um levantamento novo ou, com ``id``, um que ficou pelo caminho."""
        if id is None:
            id = uid()
            db.execute('INSERT INTO survey_runs(id,project_id,status,scope_json,options_json,created) VALUES(?,?,?,?,?,?)',
                       (id, projeto, 'queued', json.dumps(escopo, ensure_ascii=False), json.dumps(opcoes, ensure_ascii=False), now()))
        else:
            db.execute("UPDATE survey_runs SET status='queued',state_json='{}',finished=NULL WHERE id=?", (id,))
        db.commit()
        with self.aviso:
            self.vivos[id] = {'id': id, 'cancelar': False, 'progresso': 0, 'rotulo': 'Na fila…', 'etapa': None, 'etapas': _etapas(opcoes['etapas'])}
            if self.linha is None:
                self.linha = threading.Thread(target=self._trabalhar, name='bauen-levantamento', daemon=True)
                self.linha.start()
            self.aviso.notify()
        return id

    def cancelar(self, id):
        with self.aviso:
            if id not in self.vivos:
                return False
            self.vivos[id].update(cancelar=True, rotulo='Cancelando…')
            return True

    def estado(self, id):
        """Andamento de um levantamento em execução, ou None."""
        with self.aviso:
            vivo = self.vivos.get(id)
            return json.loads(json.dumps({k: v for k, v in vivo.items() if k != 'cancelar'})) if vivo else None

    # ---- Fila ----

    def _trabalhar(self):
        while True:
            with self.aviso:
                self.aviso.wait_for(lambda: self.vivos)
                id = next(iter(self.vivos))
            try:
                with self.app.test_request_context('/'):
                    g.task_progress = lambda valor, rotulo: self._andamento(id, valor, rotulo)
                    self._andamento(id, 0, 'Preparando…')
                    self._levantar(id)
            except Cancelled:
                self._encerrar(id, 'cancelled', 'survey.cancel', 'Cancelado antes de gravar: nada mudou no levantamento.', USER)
            except Exception as erro:
                if not isinstance(erro, ValueError):
                    self.app.logger.exception('Falha no levantamento automático')
                self._encerrar(id, 'failed', 'survey.fail', str(erro) if isinstance(erro, ValueError) else 'Não foi possível concluir o levantamento. Nada mudou.', store.SISTEMA)
            finally:
                with self.aviso:
                    self.vivos.pop(id, None)

    def _encerrar(self, id, estado, acao, motivo, quem):
        try:
            with self._base() as db:
                r = db.execute('SELECT project_id FROM survey_runs WHERE id=?', (id,)).fetchone()
                final = self.estado(id) or {}
                final.update(rotulo=motivo)
                db.execute('UPDATE survey_runs SET status=?,state_json=?,finished=? WHERE id=?', (estado, json.dumps(final, ensure_ascii=False), now(), id))
                audit(db, r['project_id'], acao, id, author=quem, reason=motivo, run=id)
        except Exception:
            self.app.logger.exception('Falha ao encerrar o levantamento')

    def _andamento(self, id, valor, rotulo):
        with self.aviso:
            vivo = self.vivos[id]
            if vivo['cancelar']:
                raise Cancelled()
            vivo['rotulo'] = rotulo
            if vivo['etapa']:
                etapa = vivo['etapas'][vivo['etapa']]
                etapa['progresso'] = max(etapa['progresso'], min(99, int(valor)))
                pesos = {'contador': (0, 70), 'validador': (70, 94), 'confirmador': (94, 100)}[vivo['etapa']]
                vivo['progresso'] = max(vivo['progresso'], int(pesos[0]+(pesos[1]-pesos[0])*etapa['progresso']/100))

    def _etapa(self, id, etapa, **campos):
        """Muda o estado de uma etapa no painel; ao terminar uma, a barra dela vai até o fim."""
        with self.aviso:
            vivo = self.vivos[id]
            vivo['etapas'][etapa].update(campos)
            if campos.get('estado') == 'andamento':
                vivo['etapa'] = etapa
            elif campos.get('estado') == 'feito':
                vivo['etapas'][etapa]['progresso'] = 100

    # ---- O levantamento ----

    def _levantar(self, id):
        with self._base() as db:
            run = dict(db.execute('SELECT * FROM survey_runs WHERE id=?', (id,)).fetchone())
            db.execute("UPDATE survey_runs SET status='running' WHERE id=?", (id,))
            dados = self._reunir(db, run['project_id'], json.loads(run['scope_json']))
        opcoes, notas = json.loads(run['options_json']), {}
        # 1. Contador: biblioteca do projeto, candidatos de cada página e conciliação com o que já existe.
        self._etapa(id, 'contador', estado='andamento')
        biblioteca, plantas, sem_catalogo, avisos, leitor = self._preparar(dados, opcoes)
        if leitor:
            notas['leitor'] = leitor
        candidatos, relatorios = [], {}
        entrada = contracts.entrada('opcoes', sensibilidade=opcoes['sensibilidade'], cache=str(self.cache/'busca'))
        for n, (chave, planta) in enumerate(plantas.items()):
            nome = planta['nome']+' · ' if len(plantas) > 1 else ''
            with portion(20+80*n/len(plantas), 20+80*(n+1)/len(plantas), nome), self.motor:
                achados, nota = stages.executar('contador', opcoes['etapas']['contador'], planta, biblioteca, entrada, limites=self._limites(opcoes))
            relatorio = getattr(achados, 'relatorio', {})
            relatorios[chave] = {'ignorados': relatorio.get('ignorados', {}), 'avisos': relatorio.get('avisos', []), 'sem_equipamento': relatorio.get('sem_equipamento', [])}
            candidatos += store.conciliar(achados, dados['marcas'][chave], planta)
            notas['contador'] = self._soma(notas.get('contador'), nota)
            self._etapa(id, 'contador', itens=len(candidatos))
            time.sleep(.02)                    # Dá a vez a quem espera o motor: uma busca ou uma importação.
        self._etapa(id, 'contador', estado='feito', itens=len(candidatos), aviso=notas['contador']['aviso'])
        # 2. Inspetor: uma passada sobre todas as plantas, porque há regras sobre as quantidades do projeto.
        self._etapa(id, 'validador', estado='andamento')
        progress(2, 'Conferindo cada achado…')
        contexto = self._contexto(dados, plantas, biblioteca)
        esperados, limites = [c['id'] for c in candidatos], self._limites(opcoes)
        # Agente espera a rede: enquanto isso, o motor fica livre para as buscas do usuário.
        with self.motor if opcoes['etapas']['validador'] == stages.REGRAS else nullcontext():
            pareceres, notas['validador'] = stages.executar('validador', opcoes['etapas']['validador'], candidatos, contexto, esperados=esperados, limites=limites)
        pareceres = {p['candidato']: p for p in pareceres}
        self._etapa(id, 'validador', estado='feito', itens=len(pareceres), implementacao=notas['validador']['implementacao'], aviso=notas['validador']['aviso'],
                    resultados={r: sum(p['resultado'] == r for p in pareceres.values()) for r in contracts.RESULTADOS})
        # 3. Aprovador: aplica o limiar do projeto e grava tudo de uma vez.
        self._etapa(id, 'confirmador', estado='andamento')
        progress(10, 'Aplicando o limiar de confiança…')
        decisoes, notas['confirmador'] = stages.executar('confirmador', opcoes['etapas']['confirmador'], [pareceres[c] for c in esperados],
                                                         contracts.entrada('politica', limiar=opcoes['limiar']), esperados=esperados, limites=self._limites(opcoes))
        decisoes = {d['candidato']: d for d in decisoes}
        progress(40, 'Gravando o resultado…')
        registros = [(c, pareceres[c['id']], decisoes[c['id']]) for c in candidatos]
        with self._base() as db:
            db.execute('BEGIN IMMEDIATE')
            self._gravar(db, run, dados, plantas, registros, biblioteca, contexto, relatorios, dict(etapas=notas, sem_catalogo=sem_catalogo[:40], avisos=avisos))

    @staticmethod
    def _limites(opcoes):
        return contracts.Limites(opcoes['agente_segundos'], opcoes['agente_usd'])

    @staticmethod
    def _soma(antes, nota):
        if antes:
            nota = dict(nota, segundos=round(antes['segundos']+nota['segundos'], 2), aviso=antes['aviso'] or nota['aviso'])
        return nota

    def _reunir(self, db, projeto, escopo):
        """Lê do banco tudo o que a execução usa. Depois disso, ele só volta a ser usado na gravação."""
        scope, todas = self.scope, store.paginas(db, projeto, escopo)
        if not any(dentro for *_, dentro in todas):
            raise ValueError('Não há planta pronta neste escopo. Importe uma planta ou escolha outro pavimento.')
        marcas = defaultdict(list)
        for m in store.marcas(db, projeto, scope):
            marcas[f"{m['file_id']}:{m['page']}"].append(m)
        return dict(projeto=projeto, paginas=todas, marcas=marcas, apagados=store.simbolos_apagados(db, projeto),
                    legenda=store.legenda_decidida(db, projeto, scope),
                    regras=[dict(r) for r in self.regras(db, projeto)],
                    catalogo=[dict(r) for r in db.execute(f'SELECT id,name,discipline FROM catalog WHERE id IN ({scope.categories}) ORDER BY name')],
                    areas={f"{a['id']}:{n}": zones.load(db, a['id'], n) for a, n, dentro in todas if dentro},
                    amostras=[dict(r) for r in db.execute(f'SELECT * FROM symbol_templates WHERE project_id=? AND category_id IN ({scope.categories}) ORDER BY created,id', (projeto,))])

    def _arquivo(self, arquivo):
        """[caminho, sha256] do desenho de um arquivo, conferido com o que foi importado."""
        if arquivo['kind'] == 'pdf':
            caminho, sha = self.original(arquivo), arquivo['sha256']
        else:
            caminho = arquivo['converted_path'] or arquivo['path']
            sha = arquivo['metadata'].get('conversion', {}).get('sha256') if arquivo['converted_path'] else arquivo['sha256']
        try:
            if digest(caminho) == sha:
                return [str(caminho), sha]
        except OSError:
            pass
        raise ValueError(f"O original de {arquivo['name']} foi alterado ou não está disponível. Reimporte a planta.")

    def _origem(self, arquivos, arquivo, avisos):
        """Como ``_arquivo``, uma vez por execução; arquivo com problema vira aviso e devolve None."""
        if arquivo['id'] not in arquivos:
            try:
                arquivos[arquivo['id']] = self._arquivo(arquivo)
            except ValueError as erro:
                avisos.append(str(erro))
                arquivos[arquivo['id']] = None
        return arquivos[arquivo['id']]

    def _preparar(self, dados, opcoes=None):
        """Lê a legenda de cada prancha e junta a biblioteca: amostras, legendas e blocos já classificados."""
        catalogo, plantas, simbolos, sem_catalogo, arquivos, avisos, blocos = dados['catalogo'], {}, [], [], {}, [], {}
        leitor = self._leitor(opcoes or {})
        dentro = [(a, n) for a, n, d in dados['paginas'] if d]
        for k, (arquivo, n) in enumerate(dentro):
            chave, pagina, pdf = f"{arquivo['id']}:{n}", arquivo['metadata']['pages'][n], arquivo['kind'] == 'pdf'
            progress(20*k/len(dentro), f"Lendo a legenda de {arquivo['name']}…" if pdf else f"Lendo os blocos de {arquivo['name']}…")
            origem = self._origem(arquivos, arquivo, avisos)
            if not origem:                     # As outras plantas seguem; esta aparece no resumo.
                continue
            base = dict(id=arquivo['id'], pagina=n, nome=arquivo['name'], pavimento=arquivo['pavimento'], tipo='pdf' if pdf else 'dxf', arquivo=origem,
                        areas=dados['areas'][chave], leitura=None, blocos=None, marcacoes=[], largura=pagina['width'], altura=pagina['height'], pontos_por_metro=None)
            with self.motor:
                if pdf:
                    lida = library.leitura(*origem, n, self.cache/'legenda')
                    base.update(leitura=lida, largura=lida['largura'], altura=lida['altura'],
                                pontos_por_metro=store.MM*1000/lida['escala'] if lida['escala'] else None)
                else:
                    marcacoes = [m for m in dados['marcas'][chave] if m['source'] == 'cad']
                    # A classificação de um levantamento anterior é refeita do zero; a de uma busca do usuário vale como indício.
                    base.update(blocos=library.indice_do_cad(*origem, self.cache/'cad'), pontos_por_metro=store.metros_do_cad(arquivo['metadata'], marcacoes, pagina),
                                marcacoes=[dict(m, category_id=None) if 'survey' in m['attrs'] and not m['decidida'] else m for m in marcacoes])
                    base['leitura'] = counter.legenda_do_cad(base, catalogo)
            planta = plantas[chave] = contracts.entrada('planta', **base)
            if pdf:
                decididas = self._decididas(leitor, planta, catalogo, dados['legenda'])
                self._propor(leitor, planta, catalogo, 20*k/len(dentro), decididas)
                lidos, faltam = library.da_legenda(planta, catalogo, decididas)
                simbolos += [s for s in lidos if not any(a['file_id'] == s['planta'] and a['page'] == s['pagina'] and a['category_id'] == s['equipamento']
                                                         and store.mesma_caixa(a, s['caixa']) for a in dados['apagados'])]
                sem_catalogo += faltam
            else:
                blocos = {**planta['leitura']['blocos'], **blocos}
                sem_catalogo += [i['texto'] for i in planta['leitura']['itens'] if not i['equipamento'] and names.parece_sdai(i['texto'])]
        if not plantas:
            raise ValueError(avisos[0])
        simbolos = self._amostras(dados, plantas, arquivos, simbolos, avisos)
        conhecidos = []
        for arquivo in {a['id']: a for a, n, _ in dados['paginas'] if a['kind'] != 'pdf'}.values():
            escolhas = [(m['block'], m['category_id']) for m in dados['marcas'][f"{arquivo['id']}:0"]
                        if m['source'] == 'cad' and m['decidida'] and m['category_id'] and m['status'] == 'confirmed']
            if escolhas and (origem := self._origem(arquivos, arquivo, avisos)):
                with self.motor:
                    conhecidos.append((library.indice_do_cad(*origem, self.cache/'cad'), escolhas))
        biblioteca = contracts.entrada('biblioteca', simbolos=simbolos, regras=dados['regras'], catalogo=catalogo, blocos={**library.blocos_classificados(conhecidos), 'legenda': blocos})
        nota = leitor['nota']
        usado = nota['pedida'] != stages.REGRAS or nota['aprovadas']
        return biblioteca, plantas, list(dict.fromkeys(sem_catalogo)), list(dict.fromkeys(avisos)), nota if usado else None

    def _leitor(self, opcoes):
        """Estado do Leitor de legenda nesta execução. Sem IA, ele só aplica o que o usuário já aprovou."""
        escolha = opcoes.get('leitor', stages.REGRAS)
        escolha = escolha if escolha in stages.LEITORES else stages.REGRAS
        adaptador = stages.LEITORES[escolha]
        nota = {'etapa': 'leitor', 'pedida': escolha, 'implementacao': escolha, 'aviso': None, 'versao': adaptador.versao,
                'chamadas': 0, 'custo_usd': 0., 'segundos': 0., 'aprovadas': [], 'pendentes': [], 'avisos': []}
        return {'adaptador': adaptador if adaptador.funcao else None, 'nota': nota, 'limites': self._limites(opcoes), 'falhou': False}

    @staticmethod
    def _linha(planta, item, catalogo):
        nomes = {c['id']: c['name'] for c in catalogo}
        return {'chave': legenda_ia.chave(item['texto']), 'texto': ' '.join(item['texto'].split())[:160], 'planta': planta['nome'],
                'arquivo': planta['id'], 'pagina': planta['pagina'], 'caixa': item['simbolos'][0], 'nomes': nomes}

    def _decididas(self, leitor, planta, catalogo, decisoes):
        """{índice da linha: equipamento ou None} das linhas que as regras não ligaram e o usuário já decidiu."""
        saida, nota = {}, leitor['nota']
        for n, item in legenda_ia.pendentes(planta, catalogo):
            k = legenda_ia.chave(item['texto'])
            if k not in decisoes:
                continue
            saida[n] = decisoes[k]
            if decisoes[k] and not any(a['chave'] == k for a in nota['aprovadas']):
                linha = self._linha(planta, item, catalogo)
                nota['aprovadas'].append({**{c: linha[c] for c in ('chave', 'texto', 'planta')}, 'equipamento': decisoes[k],
                                          'nome': linha['nomes'].get(decisoes[k], decisoes[k])})
        return saida

    def _propor(self, leitor, planta, catalogo, andamento, decididas):
        """Pede à IA o equipamento das linhas ainda não decididas. As propostas vão para o resumo e só valem
        depois de aprovadas. Se a IA falhar, as próximas plantas não tentam de novo."""
        if not leitor['adaptador'] or leitor['falhou']:
            return
        nota, inicio = leitor['nota'], time.perf_counter()
        progress(andamento, f"A IA está lendo a legenda de {planta['nome']}…")
        try:
            vistos = leitor['adaptador'].funcao(planta, catalogo, leitor['limites'], str(self.cache/'legenda-ia'), nota['avisos'], pular=set(decididas))
        except Cancelled:
            raise
        except Exception as erro:
            if not isinstance(erro, (contracts.LimiteAtingido, contracts.ForaDoContrato, agent.Indisponivel)):
                logging.getLogger(__name__).exception('Falha do Leitor de legenda com IA')
            motivo = str(erro) if isinstance(erro, (contracts.LimiteAtingido, agent.Indisponivel)) else (
                'respondeu fora do formato combinado' if isinstance(erro, contracts.ForaDoContrato) else 'falhou')
            nota.update(aviso=f'{leitor["adaptador"].rotulo} {motivo}. Leitor de legenda feito por regras.', implementacao=stages.REGRAS)
            leitor['falhou'] = True
            vistos = {}
        finally:
            nota.update(chamadas=leitor['limites'].chamadas, custo_usd=round(leitor['limites'].gasto, 4),
                        segundos=round(nota['segundos']+time.perf_counter()-inicio, 2))
        itens = planta['leitura']['itens']
        for n, p in sorted(vistos.items()):
            linha = self._linha(planta, itens[n], catalogo)
            if len(nota['pendentes']) >= MAX_PENDENTES or any(q['chave'] == linha['chave'] for q in nota['pendentes']):
                continue
            nomes = linha.pop('nomes')
            nota['pendentes'].append({**linha, 'equipamento': p['equipamento'], 'nome': nomes.get(p['equipamento'], ''),
                                      'confianca': p['confianca'], 'motivo': p['motivo'][:200], 'sugerida': legenda_ia.sugerido(p)})

    def _cinza(self, origem, pagina, caixa):
        """Desenho guardado que é só arquitetura cinza numa planta de equipamentos coloridos (ver aprender.cinza)."""
        try:
            with self.motor:
                return aprender.cinza(open_sheet(*origem[:1], pagina, origem[1]), caixa)
        except (OSError, ValueError, RuntimeError):
            return False

    def _amostras(self, dados, plantas, arquivos, legenda, avisos):
        """Amostras do usuário primeiro; depois as legendas lidas agora e as guardadas de outras plantas."""
        todos, amostras, guardados = {a['id']: a for a, *_ in dados['paginas']}, [], []
        for a in dados['amostras']:
            arquivo, chave = todos.get(a['file_id']), f"{a['file_id']}:{a['page']}"
            if not arquivo or arquivo['kind'] != 'pdf' or a['origin'] == 'legenda' and chave in plantas:
                continue
            if not self._origem(arquivos, arquivo, avisos):
                continue
            caixa = {k: a[k] for k in ('x', 'y', 'width', 'height')}
            if a['origin'] == aprender.ORIGEM and self._cinza(arquivos[a['file_id']], a['page'], caixa):
                nome = next((c['name'] for c in dados['catalogo'] if c['id'] == a['category_id']), 'um equipamento')
                avisos.append(f'Um desenho aprendido da marcação à mão de {nome} é cinza, da arquitetura (pilar, parede), e ficou fora '
                              'deste levantamento. Apague-o em Meus símbolos.')
                continue
            (guardados if a['origin'] == 'legenda' else amostras).append(
                {'id': f"{a['origin']}:{a['id']}", 'fonte': a['origin'], 'equipamento': a['category_id'], 'planta': a['file_id'], 'pagina': a['page'],
                 'arquivo': arquivos[a['file_id']], 'caixa': {k: a[k] for k in ('x', 'y', 'width', 'height')}, 'texto': ''})
        # Símbolo da legenda que o usuário ensinou como outro equipamento: vale o que ele ensinou.
        livre = lambda s: not any(a['planta'] == s['planta'] and a['pagina'] == s['pagina'] and store.mesma_caixa(a['caixa'], s['caixa']) for a in amostras)
        return amostras+[s for s in legenda if livre(s)]+guardados

    def _contexto(self, dados, plantas, biblioteca):
        """O que o Inspetor enxerga além dos candidatos: marcações do projeto, símbolos e aprovações anteriores."""
        return contracts.entrada(
            'contexto', plantas={k: {c: p[c] for c in p if c not in ('blocos', 'marcacoes')} for k, p in plantas.items()},
            ocorrencias={k: [{'id': m['id'], 'x': m['x'], 'y': m['y'], 'equipamento': m['category_id'], 'status': m['status'], 'decidida': m['decidida']}
                             for m in marcas if m['category_id']] for k, marcas in dados['marcas'].items()},
            simbolos={s['id']: s for s in biblioteca['simbolos']}, nomes={c['id']: c['name'] for c in dados['catalogo']},
            aprovados=store.aprovados(m for marcas in dados['marcas'].values() for m in marcas), cache=str(self.cache/'agente'))

    def _gravar(self, db, run, dados, plantas, registros, biblioteca, contexto, relatorios, geral):
        projeto, id, notas = run['project_id'], run['id'], geral['etapas']
        if db.execute('SELECT archived FROM projects WHERE id=?', (projeto,)).fetchone()[0]:
            raise ValueError('O projeto foi arquivado durante o levantamento. Nada mudou.')
        conhecidas = {m['id']: m['version'] for marcas in dados['marcas'].values() for m in marcas}
        legenda = [s for s in biblioteca['simbolos'] if s['id'].startswith('legenda:') and f"{s['planta']}:{s['pagina']}" in plantas]
        destino, novos = store.gravar(db, id, projeto, self.scope, plantas, registros, legenda, contexto, conhecidas)
        store.guardar_pareceres(db, id, registros, destino)
        resumo = store.resumo(db, id, projeto, plantas, registros, destino, relatorios)
        total = resumo['total']
        resumo.update(geral, escopo=json.loads(run['scope_json']), limiar=json.loads(run['options_json'])['limiar'],
                      biblioteca={'legenda': len(legenda), 'novos': novos, 'amostras': sum(s['fonte'] in library.DO_USUARIO for s in biblioteca['simbolos'])})
        quem = lambda etapa, origem=None: store.autor(etapa, origem or contracts.REGRA)
        ia = next((p['origem'] for _, p, _ in registros if p['origem'] != contracts.REGRA), None)
        audit(db, projeto, 'survey.count', id, after=dict(escopo=resumo['escopo'], plantas=len(plantas), candidatos=len(registros), por_metodo=dict(Counter(c['metodo'] for c, *_ in registros)), simbolos_da_legenda=len(legenda)),
              author=quem('contador'), reason=notas['contador']['aviso'], run=id)
        audit(db, projeto, 'survey.validate', id, after=dict({r: sum(p['resultado'] == r for _, p, _ in registros) for r in contracts.RESULTADOS}, regras=resumo['regras'],
              **{k: notas['validador'][k] for k in ('custo_usd', 'chamadas', 'comparacao') if k in notas['validador']}), author=quem('validador', ia), reason=notas['validador']['aviso'], run=id)
        audit(db, projeto, 'survey.confirm', id, after=dict(total, limiar=resumo['limiar']), author=quem('confirmador'),
              reason=f"Confirma o que é válido e tem {resumo['limiar']:.0%} ou mais de confiança.", run=id)
        self._etapa(id, 'confirmador', estado='feito', itens=len(registros), resultados=total)
        with self.aviso:
            self.vivos[id].update(progresso=100, rotulo='Concluído')
        db.execute("UPDATE survey_runs SET status='completed',summary_json=?,state_json=?,finished=? WHERE id=?",
                   (json.dumps(resumo, ensure_ascii=False), json.dumps(self.estado(id), ensure_ascii=False), now(), id))


def opcoes_do_projeto(linha):
    """Opções de uma execução: o que está ajustado no projeto na hora em que ela começa."""
    ajustes = settings.load(linha)
    return {'sensibilidade': ajustes['sensitivity'], 'limiar': ajustes['threshold'], 'etapas': {etapa: ajustes[etapa] for etapa in ETAPAS},
            'leitor': ajustes['leitor'], 'agente_segundos': ajustes['agente_segundos'], 'agente_usd': ajustes['agente_usd']}
