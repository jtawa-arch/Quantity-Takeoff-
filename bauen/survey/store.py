"""O que o levantamento lê do projeto, o que ele grava e como cada execução é desfeita.

Uma execução grava tudo de uma vez, no fim, e guarda o estado anterior de cada marcação e amostra
que tocou. O que o usuário marcou, confirmou, excluiu ou alterou nunca é mudado aqui.
"""
from collections import Counter, defaultdict
import json
import math

import numpy as np

from .. import cad_search, floors, zones
from ..db import USER, audit, now, uid
from ..sheet import Grid
from . import contracts, stages, validator

SISTEMA = 'Sistema'
ESTADO = {'confirmar': 'confirmed', 'revisar': 'pending', 'rejeitar': 'rejected'}
MARCADO = {'ja-marcado', 'excluido-antes'}     # O ponto já existe: conta no resumo e não é gravado outra vez.
ATIVOS = ('queued', 'running')
MM = 72/25.4                                   # Pontos do PDF em um milímetro da folha.


def autor(etapa, origem):
    """Quem assina no Histórico: a etapa e o que a executou."""
    return f"{stages.ETAPAS[etapa]} ({'regras' if origem == contracts.REGRA else origem})"


# ---- Leitura ---------------------------------------------------------------------------------

def paginas(db, projeto, escopo):
    """Arquivos prontos do projeto, um registro por página: [(linha do arquivo, página, está no escopo)]."""
    saida = []
    for r in db.execute(f"SELECT * FROM files f WHERE f.project_id=? AND f.removed=0 AND f.status='ready' ORDER BY {floors.ORDER}", (projeto,)):
        arquivo = dict(r, metadata=json.loads(r['metadata']))
        dentro = (escopo['tipo'] == 'projeto' or escopo['tipo'] == 'pavimento' and r['pavimento'] == escopo['pavimento']
                  or escopo['tipo'] == 'planta' and r['id'] == escopo['arquivo'])
        for n in range(len(arquivo['metadata'].get('pages', []))):
            saida.append((arquivo, n, dentro and (escopo['tipo'] != 'planta' or n == escopo['pagina'])))
    return saida


def marcas(db, projeto, scope):
    """Marcações das plantas ativas. ``decidida``: passou pela mão do usuário e não muda sozinha."""
    tocadas = {r[0] for r in db.execute(
        "SELECT DISTINCT entity_id FROM audit WHERE project_id=? AND run_id IS NULL AND author=? AND action IN ('mark.create','mark.update')", (projeto, USER))}
    saida = []
    for r in db.execute(f"""SELECT m.* FROM marks m JOIN files f ON f.id=m.file_id
                            WHERE f.project_id=? AND f.removed=0 AND {scope.marks('m.category_id')} ORDER BY m.id""", (projeto,)):
        m = dict(r, attrs=json.loads(r['attrs']))
        # Estado dado por uma versão anterior do sistema também vale como decisão.
        m['decidida'] = m['source'] == 'manual' or m['id'] in tocadas or m['status'] != 'pending' and 'survey' not in m['attrs']
        saida.append(m)
    return saida


def fila(db, projeto, scope):
    """Ocorrências que esperam revisão, por planta e página, na ordem dos pavimentos."""
    return [dict(r) for r in db.execute(f"""
        SELECT f.id AS arquivo, f.name AS nome, f.pavimento, m.page AS pagina, count(*) AS quantidade
        FROM marks m JOIN files f ON f.id=m.file_id
        WHERE f.project_id=? AND f.removed=0 AND f.status='ready' AND m.status='pending' AND json_extract(m.attrs,'$.survey.acao')='revisar'
          AND {scope.marks('m.category_id')} GROUP BY f.id,m.page ORDER BY {floors.ORDER},m.page""", (projeto,))]


def metros_do_cad(metadata, marcacoes, pagina):
    """Pontos da página por metro, pela unidade do DXF; None quando a unidade falta ou não faz sentido."""
    metro = {1: .0254, 2: .3048, 4: .001, 5: .01, 6: 1.}.get(metadata.get('units'))
    com_lugar = [m for m in marcacoes if '_cad_x' in m['attrs']]
    if not metro or len(com_lugar) < 2:
        return None
    a, b = (f(com_lugar, key=lambda m: m['attrs']['_cad_x']) for f in (min, max))
    largura = (b['attrs']['_cad_x']-a['attrs']['_cad_x'])*metro
    if not largura or b['x'] == a['x']:
        return None
    por_metro = (b['x']-a['x'])*pagina['width']/largura
    return por_metro if 5 <= pagina['width']/por_metro <= 2000 else None


def simbolos_apagados(db, projeto):
    """Símbolos de legenda que o usuário tirou de "Meus símbolos": não voltam."""
    saida = []
    for r in db.execute("SELECT before_json FROM audit WHERE project_id=? AND action='symbol_template.delete' AND run_id IS NULL", (projeto,)):
        antes = json.loads(r['before_json'])
        if antes and antes.get('origin') == 'legenda':
            saida.append(antes)
    return saida


def mesma_caixa(a, b):
    return all(abs(a[k]-b[k]) < 2e-3 for k in ('x', 'y', 'width', 'height'))


def aprovados(marcacoes):
    """Quantas vezes o usuário confirmou ou excluiu achados de cada desenho da biblioteca."""
    saida = defaultdict(lambda: {'confirmados': 0, 'excluidos': 0})
    for m in marcacoes:
        chave = m['attrs'].get('survey', {}).get('chave')
        if chave and m['decidida'] and m['status'] != 'pending':
            saida[chave]['confirmados' if m['status'] == 'confirmed' else 'excluidos'] += 1
    return dict(saida)


# ---- Conciliação -----------------------------------------------------------------------------

def conciliar(candidatos, marcacoes, planta):
    """Liga cada candidato à marcação automática do lugar dele e traz de volta as que não foram achadas.

    No PDF, um achado repetido atualiza a marcação que já existe. Marcação de um levantamento
    anterior que não apareceu desta vez vira um candidato ``ausente``, para o usuário decidir.
    """
    abertas = [m for m in marcacoes if not m['decidida']]
    usadas = {c['marcacao'] for c in candidatos}
    if planta['tipo'] == 'pdf' and candidatos:
        livres = [m for m in abertas if m['category_id']]
        if livres:
            lugar = lambda r: (r['x']*planta['largura'], r['y']*planta['altura'])
            q, f = Grid(np.array([lugar(m) for m in livres]), 12.).pairs(np.array([lugar(c) for c in candidatos]),
                                                                        np.array([validator.alcance(c) for c in candidatos]))
            pares = sorted((math.dist(lugar(candidatos[a]), lugar(livres[b])), a, b) for a, b in zip(q.tolist(), f.tolist())
                           if candidatos[a]['equipamento'] == livres[b]['category_id'])
            for distancia, a, b in pares:
                if distancia <= validator.alcance(candidatos[a]) and candidatos[a]['marcacao'] is None and livres[b]['id'] not in usadas:
                    candidatos[a]['marcacao'] = livres[b]['id']
                    usadas.add(livres[b]['id'])
    for m in abertas:
        antes = m['attrs'].get('survey')
        if antes and m['id'] not in usadas and m['status'] != 'rejected' and m['category_id']:
            candidatos.append(contracts.registro(
                'candidato', id=f"{contracts.folha(planta)}:{m['id']}", planta=planta['id'], pagina=planta['pagina'], pavimento=planta['pavimento'],
                equipamento=m['category_id'], x=m['x'], y=m['y'], metodo=antes.get('metodo', 'vetor'), simbolo=None, etiqueta=None, marcacao=m['id'],
                medidas={'ausente': True, 'size_pt': float(m['attrs'].get('size_pt') or 0)}, confianca=min(1., max(0., float(antes.get('confianca', .6)))),
                motivo='Estava no levantamento anterior e não foi encontrado agora.', origem=contracts.REGRA, versao_do_agente='conciliacao-1'))
    return candidatos


# ---- Gravação --------------------------------------------------------------------------------

def _rotulo(candidato):
    """Etiqueta ao lado do símbolo, no formato que a tela já usa."""
    e = candidato['etiqueta']
    if not e:
        return None
    confere = candidato['equipamento'] in e['equipamentos']
    return {'code': e['codigo'], 'pattern': e['padrao'], 'source': 'cad-attribute' if e.get('atributo') else 'cad-text' if candidato['metodo'] == 'bloco-cad' else 'pdf-text',
            'confidence': 100., 'distance_pt': e['distancia_pt'], 'family': None, 'points_rj45': 0,
            'outcome': 'text_only' if candidato['metodo'] == 'texto' else 'matched' if confere else 'conflict' if e['equipamentos'] else None,
            'category_from_text': e['equipamentos'][0] if e['equipamentos'] else None, 'compatible_categories': e['equipamentos'],
            'review_required': not confere, **({'label_x': e['x'], 'label_y': e['y']} if 'x' in e else {})}


def _atributos(marca, candidato, parecer, decisao, run, chave):
    """Atributos da marcação: os do bloco, as medidas do achado e o parecer do levantamento."""
    proprios = {k: v for k, v in marca['attrs'].items() if k not in cad_search.OWN} if marca and marca['source'] == 'cad' else (
        dict(marca['attrs']) if marca else {})
    medidas = {k: v for k, v in candidato['medidas'].items() if k in ('score', 'method', 'engine', 'angle', 'scale', 'size_pt', 'coverage', 'precision', 'quase')}
    rotulo = _rotulo(candidato)
    if rotulo:
        proprios['nomenclature_validation'] = rotulo
    return proprios | medidas | {'survey': {
        'run': run, 'metodo': candidato['metodo'], 'fonte': candidato['medidas'].get('fonte'), 'resultado': parecer['resultado'], 'acao': decisao['acao'],
        'motivo': decisao['motivo'], 'regras': parecer['regras'], 'confianca': decisao['confianca'], 'origem': parecer['origem'],
        'versao_do_agente': parecer['versao_do_agente'], 'chave': chave[:200]}}


def _parecer_guardado(attrs):
    return {k: v for k, v in (attrs.get('survey') or {}).items() if k != 'run'}


def gravar(db, run, projeto, scope, plantas, registros, simbolos, contexto, conhecidas):
    """Grava as decisões de uma execução. Devolve, por candidato, o que aconteceu com ele.

    ``registros``: [(candidato, parecer, decisao)…]. ``conhecidas``: {marcação: versão} no começo da
    execução. O que o usuário mudou enquanto ela rodava fica como ele deixou.
    """
    atuais = {m['id']: m for m in marcas(db, projeto, scope)}
    novas = defaultdict(list)
    for m in atuais.values():
        if m['id'] not in conhecidas and m['category_id']:
            novas[f"{m['file_id']}:{m['page']}"].append(m)
    ativas = {r['id'] for r in db.execute("SELECT id FROM files WHERE project_id=? AND removed=0 AND status='ready'", (projeto,))}
    mascaras = {chave: zones.load(db, p['id'], p['pagina']) for chave, p in plantas.items()}
    destino, numero = {}, 0
    for candidato, parecer, decisao in registros:
        chave, planta = contracts.folha(candidato), plantas[contracts.folha(candidato)]
        marca = atuais.get(candidato['marcacao']) if candidato['marcacao'] else None
        if candidato['marcacao'] is None and MARCADO & set(parecer['regras']):
            destino[candidato['id']] = 'ja-marcado'
            continue
        perto = any(m['category_id'] == candidato['equipamento'] and math.hypot((m['x']-candidato['x'])*planta['largura'], (m['y']-candidato['y'])*planta['altura'])
                    <= validator.alcance(candidato) for m in novas[chave])
        if (candidato['planta'] not in ativas or zones.inside(mascaras[chave], candidato['x'], candidato['y']) or perto
                or candidato['marcacao'] and (marca is None or marca['decidida'] or marca['version'] != conhecidas.get(marca['id']))):
            destino[candidato['id']] = 'mudou'
            continue
        destino[candidato['id']] = decisao['acao']
        estado = ESTADO[decisao['acao']]
        attrs = _atributos(marca, candidato, parecer, decisao, run, validator.chave_do_simbolo(candidato, contexto))
        assina = dict(author=autor('confirmador', decisao['origem']), run=run,
                      reason=decisao['motivo'] if parecer['origem'] == contracts.REGRA else f"{autor('validador', parecer['origem'])}: {decisao['motivo']}")
        if marca is None:
            numero += 1
            novo = dict(id=uid(), file_id=candidato['planta'], page=candidato['pagina'], x=candidato['x'], y=candidato['y'], category_id=candidato['equipamento'],
                        source='pdf-auto', source_key=f"pdf-auto:{candidato['pagina']}:{candidato['equipamento']}:{run[:12]}:{numero}",
                        attrs=json.dumps(attrs, ensure_ascii=False), status=estado, created=now(), updated=now())
            db.execute(f"INSERT INTO marks({','.join(novo)}) VALUES({','.join('?'*len(novo))})", tuple(novo.values()))
            _guarda(db, run, 'mark', novo['id'], None, 1)
            audit(db, projeto, 'mark.create', novo['id'], after=dict(novo, version=1), **assina)
        elif (marca['status'], marca['category_id'], _parecer_guardado(marca['attrs'])) != (estado, candidato['equipamento'], _parecer_guardado(attrs)):
            antes = _linha(db, 'marks', marca['id'])
            db.execute('UPDATE marks SET category_id=?,status=?,attrs=?,version=version+1,updated=? WHERE id=?',
                       (candidato['equipamento'], estado, json.dumps(attrs, ensure_ascii=False), now(), marca['id']))
            _guarda(db, run, 'mark', marca['id'], antes, marca['version']+1)
            audit(db, projeto, 'mark.update', marca['id'], antes, _linha(db, 'marks', marca['id']), **assina)
    return destino, _guardar_simbolos(db, run, projeto, scope, simbolos, ativas)


def guardar_pareceres(db, run, registros, destino):
    """Todo parecer da execução, inclusive o que não virou marcação: auditoria e avaliação por etapa."""
    agora = now()
    db.executemany('INSERT OR REPLACE INTO survey_opinions(run_id,candidate,file_id,page,category_id,method,result,confidence,origin,action,outcome,'
                   'opinion_json,decision_json,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   [(run, c['id'], c['planta'], c['pagina'], c['equipamento'], c['metodo'], p['resultado'], d['confianca'], p['origem'], d['acao'],
                     destino.get(c['id'], d['acao']), json.dumps(p, ensure_ascii=False), json.dumps(d, ensure_ascii=False), agora)
                    for c, p, d in registros])


def _linha(db, tabela, id):
    r = db.execute(f'SELECT * FROM {tabela} WHERE id=?', (id,)).fetchone()
    return dict(r) if r else None


def _guarda(db, run, entidade, id, antes, versao):
    """Estado anterior, para desfazer. Um levantamento toca cada marcação uma única vez."""
    db.execute('INSERT INTO survey_changes(run_id,entity,entity_id,before_json,version) VALUES(?,?,?,?,?)',
               (run, entidade, id, json.dumps(antes, ensure_ascii=False) if antes else None, versao))


def _guardar_simbolos(db, run, projeto, scope, simbolos, ativas):
    """Símbolos lidos da legenda entram em "Meus símbolos", sem repetir os que já estão lá."""
    existentes, novos = defaultdict(list), 0
    for r in db.execute('SELECT * FROM symbol_templates WHERE project_id=?', (projeto,)):
        existentes[(r['file_id'], r['page'], r['category_id'])].append(dict(r))
    for s in simbolos:
        chave, caixa = (s['planta'], s['pagina'], s['equipamento']), s['caixa']
        if s['planta'] not in ativas or not scope.category(db, s['equipamento']) or any(mesma_caixa(caixa, r) for r in existentes[chave]):
            continue
        novo = dict(id=uid(), project_id=projeto, file_id=s['planta'], page=s['pagina'], category_id=s['equipamento'], x=caixa['x'], y=caixa['y'],
                    width=caixa['width'], height=caixa['height'], created=now(), origin='legenda')
        db.execute(f"INSERT INTO symbol_templates({','.join(novo)}) VALUES({','.join('?'*len(novo))})", tuple(novo.values()))
        existentes[chave].append(novo)
        _guarda(db, run, 'template', novo['id'], None, 1)
        novos += 1
    return novos


# ---- Resumo ----------------------------------------------------------------------------------

def _contagem():
    return {'confirmados': 0, 'revisar': 0, 'rejeitados': 0, 'ja_marcados': 0, 'mudou': 0}


def _diferenca(agora, antes):
    return {e: agora.get(e, 0)-antes.get(e, 0) for e in sorted({*agora, *antes}) if agora.get(e, 0) != antes.get(e, 0)}


def resumo(db, run, projeto, plantas, registros, destino, relatorios):
    """Resultado por planta e por pavimento, com a diferença para o levantamento anterior de cada planta."""
    anteriores = {}
    for r in db.execute("SELECT summary_json FROM survey_runs WHERE project_id=? AND id!=? AND status='completed' ORDER BY created DESC LIMIT 60", (projeto, run)):
        for p in json.loads(r['summary_json'] or '{}').get('plantas', []):
            anteriores.setdefault(f"{p['planta']}:{p['pagina']}", p['achados'])
    campo = {'confirmar': 'confirmados', 'revisar': 'revisar', 'rejeitar': 'rejeitados', 'ja-marcado': 'ja_marcados', 'mudou': 'mudou'}
    folhas = {chave: dict(planta=p['id'], pagina=p['pagina'], nome=p['nome'], pavimento=p['pavimento'], **_contagem(), achados=Counter(),
                          **relatorios.get(chave, {})) for chave, p in plantas.items()}
    regras = Counter()
    for candidato, parecer, _ in registros:
        linha, fim = folhas[contracts.folha(candidato)], destino[candidato['id']]
        linha[campo[fim]] += 1
        if fim != 'rejeitar' and 'excluido-antes' not in parecer['regras']:
            linha['achados'][candidato['equipamento']] += 1
        regras.update(r for r in parecer['regras'] if r != 'sem-objecao' and fim != 'ja-marcado')
    andares = {}
    for chave, linha in folhas.items():
        linha['achados'] = dict(linha['achados'])
        linha['diferenca'] = _diferenca(linha['achados'], anteriores[chave]) if chave in anteriores else None
        andar = andares.setdefault(linha['pavimento'], dict(pavimento=linha['pavimento'], plantas=0, **_contagem(), diferenca=None))
        andar['plantas'] += 1
        for k in _contagem():
            andar[k] += linha[k]
        if linha['diferenca'] is not None:
            soma = Counter(andar['diferenca'] or {})
            soma.update(linha['diferenca'])
            andar['diferenca'] = {e: n for e, n in soma.items() if n}
    return {'plantas': list(folhas.values()), 'pavimentos': list(andares.values()),
            'total': {k: sum(l[k] for l in folhas.values()) for k in _contagem()}, 'regras': dict(regras.most_common())}


# ---- Desfazer --------------------------------------------------------------------------------

def revisadas(db, run):
    """Marcações da execução que mudaram depois dela."""
    return db.execute("""SELECT count(*) FROM survey_changes c JOIN marks m ON m.id=c.entity_id
                         WHERE c.run_id=? AND c.entity='mark' AND m.version!=c.version""", (run,)).fetchone()[0]


def desfazer(db, run, projeto, manter):
    """Volta ao estado anterior à execução. ``manter``: o que mudou depois dela fica como está."""
    feito = Counter()
    for c in db.execute('SELECT * FROM survey_changes WHERE run_id=?', (run,)).fetchall():
        tabela = {'mark': 'marks', 'template': 'symbol_templates'}[c['entity']]
        atual, antes = _linha(db, tabela, c['entity_id']), json.loads(c['before_json']) if c['before_json'] else None
        if atual is None:                      # Já não existe: foi apagada depois.
            continue
        if c['entity'] == 'mark' and atual['version'] != c['version'] and manter:
            feito['mantidas'] += 1
            continue
        motivo = dict(reason='Levantamento automático desfeito.', run=run)
        if antes is None:
            db.execute(f'DELETE FROM {tabela} WHERE id=?', (c['entity_id'],))
            audit(db, projeto, 'mark.delete' if c['entity'] == 'mark' else 'symbol_template.delete', c['entity_id'], before=atual, **motivo)
            feito['apagadas' if c['entity'] == 'mark' else 'simbolos'] += 1
        else:
            db.execute('UPDATE marks SET category_id=?,status=?,attrs=?,note=?,version=version+1,updated=? WHERE id=?',
                       (antes['category_id'], antes['status'], antes['attrs'], antes['note'], now(), c['entity_id']))
            audit(db, projeto, 'mark.update', c['entity_id'], atual, _linha(db, 'marks', c['entity_id']), **motivo)
            feito['restauradas'] += 1
    return {k: feito[k] for k in ('apagadas', 'restauradas', 'mantidas', 'simbolos')}


# ---- Legenda aprovada pelo usuário -----------------------------------------------------------
# Linhas da legenda que as regras não ligaram ao catálogo e que o usuário decidiu, depois de ver a
# proposta do Leitor de legenda com IA (ou sem ela): ligar a um equipamento ou não usar. Valem em
# todos os levantamentos seguintes do projeto, com ou sem IA.

def legenda_decidida(db, projeto, scope):
    """{chave da linha: equipamento, ou None para não usar}. Equipamento fora de uso não vale."""
    return {r['chave']: r['category_id'] for r in db.execute(
        f'SELECT chave,category_id FROM legend_links WHERE project_id=? AND {scope.marks()}', (projeto,))}


def legenda_publica(db, projeto, scope):
    """Decisões como a tela recebe, da mais recente para a mais antiga."""
    return [dict(chave=r['chave'], texto=r['texto'], equipamento=r['category_id'], nome=r['name'], atualizado=r['updated'])
            for r in db.execute(f'''SELECT l.*, c.name FROM legend_links l LEFT JOIN catalog c ON c.id=l.category_id
                                    WHERE l.project_id=? AND {scope.marks('l.category_id')} ORDER BY l.updated DESC, l.texto''', (projeto,))]


CORES_NOVAS = ('#7c3aed', '#0891b2', '#c2410c', '#15803d', '#be185d', '#4d7c0f', '#1d4ed8', '#a16207')


def equipamento_novo(db, projeto, disciplina, nome):
    """Cadastra no catálogo o equipamento que a legenda mostrou e que não estava lá. Devolve o id.

    Se já há um com o mesmo nome (sem acento e maiúsculas), usa ele."""
    igual = next((r['id'] for r in db.execute('SELECT id,name FROM catalog WHERE discipline=?', (disciplina,))
                  if floors.plain(r['name']) == floors.plain(nome)), None)
    if igual:
        return igual
    novos = db.execute("SELECT COUNT(*) FROM catalog WHERE id LIKE 'CUSTOM-%'").fetchone()[0]
    id = 'CUSTOM-'+uid()[:12]
    db.execute('INSERT INTO catalog VALUES(?,?,?,?)', (id, disciplina, nome, CORES_NOVAS[novos % len(CORES_NOVAS)]))
    audit(db, projeto, 'catalog.create', id, None, {'nome': nome, 'disciplina': disciplina},
          reason=f'Equipamento “{nome}” cadastrado pela aprovação da legenda.')
    return id


def decidir_legenda(db, projeto, itens, chave):
    """Grava as decisões. ``itens``: [{texto, equipamento (id, None para não usar ou 'esquecer'), sugestao}].

    ``chave``: a função que dá a chave da linha. Devolve quantas mudaram; cada mudança vai para o Histórico."""
    mudou = 0
    for item in itens:
        texto, equipamento = ' '.join(item['texto'].split()), item['equipamento']
        k = chave(texto)
        antes = db.execute('SELECT * FROM legend_links WHERE project_id=? AND chave=?', (projeto, k)).fetchone()
        if equipamento == 'esquecer':
            if not antes:
                continue
            db.execute('DELETE FROM legend_links WHERE project_id=? AND chave=?', (projeto, k))
            depois, motivo = None, f'Decisão retirada: “{texto}” volta a esperar aprovação.'
        else:
            if antes and antes['category_id'] == equipamento:
                continue
            sugestao = json.dumps(item.get('sugestao') or {}, ensure_ascii=False)
            db.execute('''INSERT INTO legend_links(project_id,chave,texto,category_id,sugestao_json,created,updated) VALUES(?,?,?,?,?,?,?)
                          ON CONFLICT(project_id,chave) DO UPDATE SET texto=excluded.texto,category_id=excluded.category_id,
                          sugestao_json=excluded.sugestao_json,updated=excluded.updated''', (projeto, k, texto, equipamento, sugestao, now(), now()))
            depois = {'texto': texto, 'equipamento': equipamento, 'sugestao': item.get('sugestao') or None}
            motivo = f'Linha da legenda “{texto}” ligada a {equipamento}.' if equipamento else f'Linha da legenda “{texto}” não será usada.'
        audit(db, projeto, 'legend.decide', k[:200], {'texto': antes['texto'], 'equipamento': antes['category_id']} if antes else None, depois, reason=motivo)
        mudou += 1
    return mudou
