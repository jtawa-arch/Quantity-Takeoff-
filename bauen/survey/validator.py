"""Etapa 2, por regras: revisa cada candidato sem confiar na nota do Contador.

Cada regra olha um indício próprio: o que já está marcado, o que divide o mesmo lugar, o desenho
conferido outra vez contra todos os símbolos da biblioteca, a etiqueta, a posição na folha e as
quantidades do projeto. O parecer junta o resultado mais grave e o motivo em português.
"""
from collections import Counter, defaultdict
import math

import cv2
import numpy as np

from ..floors import plain
from ..sheet import Grid, open_sheet
from ..signature import Model, _runs, derived
from ..symbol_search import NEAR
from ..tasks import progress
from . import contracts, legend

NOME, VERSAO = contracts.REGRA, 'validador-regras-1'
VALIDO, SUSPEITO, REJEITADO = contracts.RESULTADOS
EMPATE = .03                   # Diferença de nota abaixo da qual dois equipamentos ficam em dúvida.
LADO = 44                      # Quadro, em pontos de imagem, da conferência do desenho.
DUVIDA = .80                   # Confiança máxima de um suspeito: o desenho pode ser igual, mas há algo a conferir.
PERTO = 5.                     # Metros entre o acionador e o avisador dele.
AVISADOR, ACIONADOR, CENTRAL = 'SDAI-004', 'SDAI-003', 'SDAI-005'
_gravidade = {VALIDO: 0, SUSPEITO: 1, REJEITADO: 2}


class _Parecer:
    """Parecer em construção: cada regra pode piorar o resultado, nunca melhorar."""

    def __init__(self, candidato):
        self.candidato, self.confianca = candidato, candidato['confianca']
        self.resultado, self.motivos, self.regras = VALIDO, [], []

    def anota(self, resultado, regra, motivo, confianca=None):
        self.motivos.append((-_gravidade[resultado], motivo))
        self.regras.append(regra)
        if _gravidade[resultado] > _gravidade[self.resultado]:
            self.resultado = resultado
        if confianca is None and resultado == SUSPEITO:
            confianca = DUVIDA
        if confianca is not None:
            self.confianca = min(self.confianca, confianca)

    def registro(self):
        motivos = [m for _, m in sorted(self.motivos, key=lambda m: m[0])] if self.motivos else [self.candidato['motivo']]
        return contracts.registro('parecer', candidato=self.candidato['id'], resultado=self.resultado, regras=self.regras or ['sem-objecao'],
                                  motivo=' '.join(motivos)[:500], confianca=round(float(max(0., min(1., self.confianca))), 4),
                                  origem=NOME, versao_do_agente=VERSAO)


def validar(candidatos, contexto):
    """Um parecer por candidato: válido, suspeito ou rejeitado, sempre com o motivo."""
    pareceres, moldes = [_Parecer(c) for c in candidatos], {}
    folhas = defaultdict(list)
    for p in pareceres:
        folhas[contracts.folha(p.candidato)].append(p)
    for n, (chave, grupo) in enumerate(folhas.items()):
        planta = contexto['plantas'][chave]
        progress(5+90*n/len(folhas), f"Conferindo {planta['nome']}…")
        _ja_marcados(grupo, planta, contexto)
        _quase_iguais(grupo)
        _mesmo_lugar(grupo, planta, contexto)
        _desenho(grupo, planta, contexto, moldes)
        _posicao(grupo, planta)
    _origem_fraca(pareceres, contexto)
    _etiquetas(pareceres, contexto)
    _quantidades(pareceres, contexto)
    return [p.registro() for p in pareceres]


IDENTICO = .98                 # Nota, cobertura e precisão a partir das quais o desenho é o mesmo do símbolo.
FONTES_DO_DESENHO = {'legenda': 'ao símbolo da legenda', 'amostra': 'à amostra de Meus símbolos', 'marcacao': 'ao desenho que você ensinou'}


def identico(candidato):
    """Desenho inteiro e igual ao símbolo ensinado, traço por traço, sem tinta a mais: a IA não o descarta sozinha."""
    m = candidato['medidas']
    return (candidato['metodo'] == 'vetor' and m.get('fonte') in FONTES_DO_DESENHO and not m.get('quase') and not m.get('ausente')
            and min(float(m.get(k) or 0) for k in ('score', 'coverage', 'precision')) >= IDENTICO)


def nome(contexto, equipamento):
    return contexto['nomes'].get(equipamento, 'outro equipamento')


def _ponto(registro, planta):
    return registro['x']*planta['largura'], registro['y']*planta['altura']


def alcance(candidato):
    return max(3.5, NEAR*float(candidato['medidas'].get('size_pt') or 0))


def _ja_marcados(grupo, planta, contexto):
    """O que o usuário já marcou, confirmou ou excluiu no mesmo lugar vale mais do que o achado."""
    for p in grupo:
        if p.candidato['medidas'].get('ausente'):
            p.anota(SUSPEITO, 'nao-encontrado', p.candidato['motivo'], .60)
    # Marcação automática que tem candidato é julgada por ele, não como marcação existente.
    proprias = {p.candidato['marcacao'] for p in grupo}
    marcas = [m for m in contexto['ocorrencias'].get(contracts.folha(planta), []) if m['id'] not in proprias]
    if not marcas:
        return
    q, f = Grid(np.array([_ponto(m, planta) for m in marcas]), 12.).pairs(
        np.array([_ponto(p.candidato, planta) for p in grupo]), np.array([2*alcance(p.candidato) for p in grupo]))
    perto = defaultdict(list)
    for a, b in zip(q.tolist(), f.tolist()):
        p, m = grupo[a], marcas[b]
        distancia = math.dist(_ponto(p.candidato, planta), _ponto(m, planta))
        if distancia <= alcance(p.candidato)*(1 if m['equipamento'] == p.candidato['equipamento'] else 1.4):
            perto[a].append((distancia, m))
    for a, achadas in perto.items():
        p = grupo[a]
        mesma = [m for _, m in achadas if m['equipamento'] == p.candidato['equipamento'] and m['decidida']]
        outra = next((m for _, m in sorted(achadas, key=lambda i: i[0]) if m['equipamento'] != p.candidato['equipamento'] and m['status'] != 'rejected'), None)
        if any(m['status'] != 'rejected' for m in mesma):
            p.anota(REJEITADO, 'ja-marcado', 'Já está no levantamento.')
        elif mesma:
            p.anota(REJEITADO, 'excluido-antes', 'Você já excluiu este ponto da contagem.')
        elif outra and outra['decidida']:
            p.anota(REJEITADO, 'sobreposto', f"Está em cima de {nome(contexto, outra['equipamento'])}, que você já {'confirmou' if outra['status'] == 'confirmed' else 'marcou'}.")
        elif outra:
            p.anota(SUSPEITO, 'sobreposto', f"Há uma marcação pendente de {nome(contexto, outra['equipamento'])} neste mesmo lugar.")


def _quase_iguais(grupo):
    """Desenho completo com traço a mais em volta: as regras não sabem se é o vizinho encostado ou outro símbolo."""
    for p in grupo:
        if p.candidato['medidas'].get('quase'):
            p.anota(SUSPEITO, 'quase-igual', 'Tem o desenho completo do símbolo, mas com traços a mais em volta: '
                                             'confira se é o mesmo equipamento ou outro símbolo encostado.', .60)


def _mesmo_lugar(grupo, planta, contexto):
    """Dois equipamentos no mesmo símbolo: fica o de maior nota; se a diferença é pequena, fica em dúvida."""
    livres = sorted((p for p in grupo if p.resultado != REJEITADO), key=lambda p: (-p.candidato['confianca'], p.candidato['id']))
    if len(livres) < 2:
        return
    lugar = np.array([_ponto(p.candidato, planta) for p in livres])
    raio = np.array([alcance(p.candidato) for p in livres])
    q, f = Grid(lugar, 12.).pairs(lugar, 1.4*raio.max()*np.ones(len(livres)))
    for a, b in sorted((int(a), int(b)) for a, b in zip(q, f) if a < b):
        forte, fraco = livres[a], livres[b]
        if REJEITADO in (forte.resultado, fraco.resultado) or math.dist(lugar[a], lugar[b]) > 1.2*max(raio[a], raio[b]):
            continue
        if forte.candidato['equipamento'] == fraco.candidato['equipamento']:
            fraco.anota(REJEITADO, 'repetido', 'Repete outro achado do mesmo equipamento, no mesmo lugar.')
            continue
        fraco.anota(REJEITADO, 'mesmo-lugar', f"O mesmo símbolo combina mais com {nome(contexto, forte.candidato['equipamento'])} "
                                              f"({forte.candidato['confianca']:.0%} contra {fraco.candidato['confianca']:.0%}).")
        if forte.candidato['confianca']-fraco.candidato['confianca'] < EMPATE:
            forte.anota(SUSPEITO, 'mesmo-lugar', f"O mesmo símbolo também serve para {nome(contexto, fraco.candidato['equipamento'])}: escolha o equipamento.")


def _quadro(folha, centro, lado, giro=0.):
    """Desenho em volta de um ponto, sem giro e sempre do mesmo tamanho, para comparar com outro.

    ``lado``: metade do maior lado do símbolo. Traço comprido que só passa por ali é da arquitetura.
    """
    run = derived(folha, 'runs', _runs)
    _, achados = derived(folha, 'middles', lambda s: Grid(s.middle, 8.)).pairs(np.array([centro], float), lado*1.6)
    tracos = achados[(folha.length[achados] <= 6*lado) & (run[achados] <= max(legend.CURTO, 6*lado))]
    quadro = np.full((LADO, LADO), 255, np.uint8)
    if len(tracos):
        z = folha.points[tracos].astype(float)-centro
        rad = math.radians(giro)
        x, y = z[..., 0]*math.cos(rad)+z[..., 1]*math.sin(rad), -z[..., 0]*math.sin(rad)+z[..., 1]*math.cos(rad)
        pontos = np.round((np.stack([x, y], -1)/lado*.45+.5)*LADO*16).astype(np.int32)
        cv2.polylines(quadro, list(pontos), False, 0, 1, cv2.LINE_8, 4)
    return quadro == 0, cv2.distanceTransform(quadro, cv2.DIST_L2, 5)


def _moldes(simbolo):
    """Quadros do símbolo da biblioteca, um para cada recorte que a busca usa: [(lado, quadro)…]."""
    folha = open_sheet(simbolo['arquivo'][0], simbolo['pagina'], simbolo['arquivo'][1])
    inteiro = Model(folha, simbolo['caixa'])
    if not inteiro.usable:
        return []
    return [(float(m.half.max()), _quadro(folha, m.centre, float(m.half.max()))) for m in (inteiro, *inteiro.simpler())]


def _igual(a, b, folga=1.8):
    """Quanto um desenho cobre o outro, nos dois sentidos: 1 quando são iguais."""
    (tinta_a, longe_a), (tinta_b, longe_b) = a, b
    if not tinta_a.any() or not tinta_b.any():
        return 0.
    return float(min((longe_b[tinta_a] <= folga).mean(), (longe_a[tinta_b] <= folga).mean()))


def _desenho(grupo, planta, contexto, moldes):
    """Confere o desenho outra vez, por imagem, contra o símbolo usado e os dos outros equipamentos."""
    conferir = [p for p in grupo if p.resultado != REJEITADO and p.candidato['metodo'] == 'vetor' and p.candidato['simbolo'] in contexto['simbolos']]
    if not conferir:
        return
    folha = open_sheet(planta['arquivo'][0], planta['pagina'], planta['arquivo'][1])
    for chave, simbolo in contexto['simbolos'].items():
        if chave not in moldes:
            moldes[chave] = _moldes(simbolo)
    for p in conferir:
        m = p.candidato['medidas']
        quadro = _quadro(folha, np.array(_ponto(p.candidato, planta)), m['size_pt']/2, m.get('angle', 0))
        notas = defaultdict(float)
        for chave, simbolo in contexto['simbolos'].items():
            for _, molde in moldes[chave]:
                notas[simbolo['equipamento']] = max(notas[simbolo['equipamento']], _igual(quadro, molde))
        proprio = notas[p.candidato['equipamento']]
        rival, melhor = max(((e, n) for e, n in notas.items() if e != p.candidato['equipamento']), key=lambda i: i[1], default=(None, 0.))
        if melhor >= .9 and melhor > proprio+.08:
            p.anota(SUSPEITO, 'simbolo-incompativel', f'Na segunda conferência, o desenho parece mais {nome(contexto, rival)} ({melhor:.0%}) do que '
                                                      f"{nome(contexto, p.candidato['equipamento'])} ({proprio:.0%}).", .60)


def _posicao(grupo, planta):
    """Fora da área da planta: na margem da folha ou na coluna da legenda e do carimbo."""
    util = (planta.get('leitura') or {}).get('util')
    for p in grupo:
        if util and p.resultado != REJEITADO and not (util['x'] <= p.candidato['x'] <= util['x']+util['width']
                                                     and util['y'] <= p.candidato['y'] <= util['y']+util['height']):
            p.anota(SUSPEITO, 'fora-da-planta', 'Está fora da área da planta, perto da legenda ou da margem da folha.', .70)


def chave_do_simbolo(candidato, contexto):
    """Identifica o desenho entre plantas e execuções: o mesmo item da legenda vale para o projeto todo."""
    simbolo = contexto['simbolos'].get(candidato['simbolo'] or '')
    if not simbolo:
        return candidato['simbolo'] or candidato['metodo']
    return f"{candidato['equipamento']}|{simbolo['fonte']}|{plain(simbolo.get('texto') or simbolo['id'])[:80]}"


def _origem_fraca(pareceres, contexto):
    """Achado só pela etiqueta, ou por um símbolo em outro tamanho e outro tom, precisa de um primeiro aval."""
    aprovados = contexto.get('aprovados', {})
    for p in pareceres:
        c = p.candidato
        if p.resultado == REJEITADO:
            continue
        if c['metodo'] == 'texto':
            p.anota(SUSPEITO, 'sem-simbolo', c['motivo'])
        elif c['medidas'].get('fonte') == 'referencia':
            p.anota(SUSPEITO, 'so-referencia', c['motivo'])
        elif c['medidas'].get('tentativa') and not (c['etiqueta'] and c['equipamento'] in c['etiqueta']['equipamentos']):
            aval = aprovados.get(chave_do_simbolo(c, contexto), {})
            if aval.get('confirmados', 0) >= 3 and aval.get('excluidos', 0) <= .1*aval['confirmados']:
                continue                       # Você já confirmou este mesmo desenho.
            p.anota(SUSPEITO, 'outro-tamanho' if c['medidas']['tentativa'] == 1 else 'outro-tom',
                    'O símbolo da planta tem tamanho' + (' e cor diferentes' if c['medidas']['tentativa'] == 2 else ' diferente')
                    + ' do que está na legenda. Confirme alguns: os próximos iguais passam sozinhos.')


def _etiquetas(pareceres, contexto):
    """A etiqueta ao lado contradiz o símbolo: pela regra do projeto ou pelo costume da própria planta."""
    costume = defaultdict(Counter)
    for p in pareceres:
        c = p.candidato
        if p.resultado != REJEITADO and c['etiqueta'] and c['metodo'] != 'texto':
            costume[c['equipamento']][c['etiqueta']['padrao']] += 1
    dono = {}
    for equipamento, contagem in costume.items():
        padrao, vezes = contagem.most_common(1)[0]
        if vezes >= 3 and vezes >= .8*sum(contagem.values()) and all(outras[padrao] <= .1*vezes for e, outras in costume.items() if e != equipamento):
            dono[padrao] = equipamento
    for p in pareceres:
        c = p.candidato
        if p.resultado == REJEITADO or not c['etiqueta'] or c['metodo'] == 'texto':
            continue
        etiqueta = c['etiqueta']
        if etiqueta['equipamentos']:
            if c['equipamento'] not in etiqueta['equipamentos']:
                p.anota(SUSPEITO, 'etiqueta', f"A etiqueta {etiqueta['codigo']} é de {nome(contexto, etiqueta['equipamentos'][0])}, e o símbolo é de "
                                              f"{nome(contexto, c['equipamento'])}.", .65)
        elif dono.get(etiqueta['padrao'], c['equipamento']) != c['equipamento']:
            p.anota(SUSPEITO, 'etiqueta', f"A etiqueta {etiqueta['codigo']} acompanha {nome(contexto, dono[etiqueta['padrao']])} no resto da planta.", .65)


def _quantidades(pareceres, contexto):
    """Quantidades fora do esperado: mais de uma central no projeto e acionador sem avisador por perto."""
    ativos = [p for p in pareceres if p.resultado != REJEITADO]
    # Marcação automática das plantas em análise já está representada pelo candidato dela.
    marcadas = [m for chave, marcas in contexto['ocorrencias'].items() for m in marcas
                if m['status'] != 'rejected' and (m['decidida'] or chave not in contexto['plantas'])]
    centrais = [p for p in ativos if p.candidato['equipamento'] == CENTRAL]
    total = len(centrais)+sum(m['equipamento'] == CENTRAL for m in marcadas)
    if centrais and total > 1:
        for p in centrais:
            p.anota(SUSPEITO, 'quantidade', f'O projeto tem {total} centrais de alarme; o esperado é uma por bloco.')
    conhecidos = {s['equipamento'] for s in contexto['simbolos'].values()} | {c.candidato['equipamento'] for c in ativos} | {m['equipamento'] for m in marcadas}
    if AVISADOR not in conhecidos:             # Sem o símbolo do avisador não dá para cobrar um ao lado.
        return
    for chave, planta in contexto['plantas'].items():
        metro = planta.get('pontos_por_metro')
        if not metro:
            continue
        def pontos(equipamento):
            return ([(_ponto(p.candidato, planta), p) for p in ativos if contracts.folha(p.candidato) == chave and p.candidato['equipamento'] == equipamento]
                    + [(_ponto(m, planta), None) for m in contexto['ocorrencias'].get(chave, []) if m['decidida'] and m['status'] != 'rejected' and m['equipamento'] == equipamento])
        avisadores = pontos(AVISADOR)
        for lugar, p in pontos(ACIONADOR):
            if p and not any(math.dist(lugar, outro) <= PERTO*metro for outro, _ in avisadores):
                p.anota(SUSPEITO, 'sem-avisador', f'Não há avisador a até {PERTO:.0f} metros deste acionador.')
