"""Etapa 2 pela IA do servidor BAUEN: a função `ia` olha o recorte de cada candidato e dá o parecer.

Mesmo trabalho do agente Claude (agent.py), com os mesmos recortes e a mesma junção com as regras,
mas a chamada passa pelo servidor: o computador precisa estar ativado e não há chave de IA aqui.
O servidor monta a pergunta, escolhe o modelo (hoje, o Gemini no plano grátis) e devolve só os
pareceres. Vão os recortes em volta dos candidatos e dos símbolos, os textos ao lado e os nomes dos
equipamentos; a prancha inteira, o nome do projeto e o nome dos arquivos não vão.

Os duvidosos (suspeitos, com pouca confiança ou que rejeitaram um desenho idêntico ao do símbolo) vão uma
segunda vez, para a etapa de revisão, que
usa um modelo mais forte. Se a revisão falhar, fica o primeiro parecer.
"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from .. import servidor
from ..tasks import portion, progress
from . import agent, contracts, ia_simulada, validator

NOME, VERSAO = 'agente servidor', 'servidor · validador-2'
ETAPA, REVISAO = 'validador', 'validador_revisao'
LOTE, EM_PARALELO = 20, 2                      # O servidor aceita até 20 candidatos por chamada.
MAX_EQUIPAMENTOS, MAX_REFERENCIAS, MAX_TEXTO = 200, 30, 2000
REVISAR_ABAIXO = .7                            # Confiança abaixo disto vai para a revisão.
FOLGA_REVISAO = 30                             # Segundos que precisam sobrar para tentar a revisão.
VALIDO, SUSPEITO, REJEITADO = contracts.RESULTADOS
Indisponivel = agent.Indisponivel

# O texto completa a frase "Agente de IA (servidor) …".
MOTIVOS = {
    'nao_ativado': 'não está ativado neste computador (ative no botão BQ, no alto à direita, em IA e ativação)',
    'desativado': 'foi desativado para este computador pelo administrador',
    'ia_desligada': 'está desligado pelo administrador',
    'muitas_chamadas': 'recebeu chamadas demais em um minuto',
    'limite_diario': 'atingiu o limite diário de uso deste computador',
    'limite_mensal': 'atingiu o limite mensal de uso',
    'servico_ocupado': 'encontrou a IA gratuita sobrecarregada ou sem cota agora',
    'sem_conexao': 'ficou sem conexão com o servidor',
    'pedido_invalido': 'teve o pedido recusado pelo servidor',
    'pedido_grande': 'teve o pedido recusado pelo servidor (grande demais)',
    'sem_chave': 'ainda não foi configurado no servidor',
}


def situacao():
    """O que falta para funcionar, sem ir à rede: a tela avisa antes de alguém escolher."""
    pronto = servidor.ativado()
    return {'pronto': pronto, 'falta': None if pronto else 'Este computador ainda não está ativado. Ative no botão BQ, no alto à direita, em IA e ativação.'}


def _motivo(recusa):
    return MOTIVOS.get(recusa.codigo, 'encontrou o servidor fora do ar')


def _item(blocos):
    """Blocos no formato do agent.py → um item do pedido: texto e, se houver, o PNG em base64."""
    texto = '\n'.join(b['text'] for b in blocos if b['type'] == 'text')[:MAX_TEXTO]
    imagem = next((b['source']['data'] for b in blocos if b['type'] == 'image'), None)
    return {'texto': texto, **({'imagem': imagem} if imagem else {})}


def _referencias(contexto, livres):
    """Símbolos de referência: o texto de cada um e o desenho logo depois. A lista de equipamentos vai à parte."""
    itens = []
    for bloco in agent._referencias(contexto, livres)[1:]:
        if bloco['type'] == 'text':
            itens.append([bloco])
        elif itens:
            itens[-1].append(bloco)
    return [_item(i) for i in itens[:MAX_REFERENCIAS]]


def _equipamentos(contexto, livres):
    """Códigos e nomes. Se forem muitos, vão primeiro os que aparecem nos candidatos."""
    usados = {c['equipamento'] for c in livres}
    ordem = sorted(contexto['nomes'], key=lambda e: (e not in usados, e))[:MAX_EQUIPAMENTOS]
    return {e: str(contexto['nomes'][e])[:200] or e for e in ordem}


def _pedir(etapa, equipamentos, referencias, lote, segundos):
    corpo = {'etapa': etapa, 'equipamentos': equipamentos, 'referencias': referencias, 'candidatos': [_item(p[1]) for p in lote]}
    return servidor.ia(corpo, min(150., segundos))


def _ler(resposta, lote, equipamentos):
    """Confere a resposta e devolve {marca: parecer}. O servidor já marcou como suspeito o que veio fora do formato."""
    itens = resposta.get('pareceres') if isinstance(resposta, dict) else None
    modelo = str(((resposta or {}).get('uso') or {}).get('modelo') or '')[:60]
    try:
        saida = {int(i['candidato']): {'equipamento': str(i['equipamento']), 'resultado': str(i['resultado']),
                                       'confianca': max(0, min(100, int(i['confianca'])))/100,
                                       'motivo': ' '.join(str(i['motivo']).split())[:300] or 'Sem explicação.', 'modelo': modelo} for i in itens}
    except (ValueError, KeyError, TypeError) as erro:
        raise contracts.ForaDoContrato('A resposta do servidor não é o JSON combinado.') from erro
    if sorted(saida) != list(range(1, len(lote)+1)) or len(itens) != len(lote):
        raise contracts.ForaDoContrato('O servidor não respondeu uma vez para cada candidato.')
    if any(p['resultado'] not in contracts.RESULTADOS or p['equipamento'] != 'nenhum' and p['equipamento'] not in equipamentos for p in saida.values()):
        raise contracts.ForaDoContrato('O servidor respondeu um valor fora da lista.')
    return {marca: saida[n] for n, (marca, *_) in enumerate(lote, 1)}


def _consultar(etapa, perguntas, equipamentos, referencias, limites, guardar, aviso, pedir=_pedir):
    """Manda os lotes, até dois de cada vez. Devolve {marca: parecer}. ``pedir`` é quem responde: o servidor ou a IA simulada."""
    lotes = [perguntas[n:n+LOTE] for n in range(0, len(perguntas), LOTE)]
    respostas, feitas, andamento, fila = {}, 0, {}, list(lotes)
    texto = 'A IA conferiu' if etapa == ETAPA else 'A IA revisou'
    pool = ThreadPoolExecutor(EM_PARALELO, thread_name_prefix='bauen-servidor')
    try:
        while fila or andamento:
            progress(100*feitas/len(perguntas), f'{texto} {feitas} de {len(perguntas)}…')
            while fila and len(andamento) < EM_PARALELO:
                limites.confere()
                lote = fila.pop(0)
                andamento[pool.submit(pedir, etapa, equipamentos, referencias, lote, limites.tempo())] = lote
            prontas, _ = wait(andamento, timeout=.3, return_when=FIRST_COMPLETED)
            if not prontas:
                limites.confere()
            for tarefa in prontas:
                lote = andamento.pop(tarefa)
                resposta = tarefa.result()
                limites.registra(float((resposta.get('uso') or {}).get('custo_usd') or 0))
                if resposta.get('aviso'):
                    aviso.append(str(resposta['aviso'])[:200])
                novas = _ler(resposta, lote, equipamentos)
                for marca, parecer in novas.items():
                    guardar(marca, parecer)
                respostas.update(novas)
                feitas += len(lote)
    except servidor.Recusa as erro:
        raise Indisponivel(_motivo(erro)) from erro
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return respostas


def _duvida(parecer):
    return not parecer.get('revisado') and (parecer['resultado'] == SUSPEITO or parecer['confianca'] < REVISAR_ABAIXO)


def _descartou_identico(parecer, candidatos):
    """A IA rejeitou um desenho igual ao do símbolo: o modelo mais forte olha de novo."""
    return not parecer.get('revisado') and parecer['resultado'] == REJEITADO and any(validator.identico(c) for c in candidatos)


def validar(candidatos, contexto, limites, simulada=False):
    """Mesma entrada e mesma saída do Inspetor por regras, com o olhar da IA no que depende de olhar.

    ``simulada``: a IA simulada responde no lugar do servidor, sem rede e sem ativação (ia_simulada.py)."""
    if candidatos and not simulada and not servidor.ativado():
        raise Indisponivel(MOTIVOS['nao_ativado'])
    with portion(0, 15):
        regras = {p['candidato']: p for p in validator.validar(candidatos, contexto)}
    fato = lambda p: agent.FATOS & set(p['regras']) or p['resultado'] == REJEITADO and 'sobreposto' in p['regras']
    livres = [c for c in candidatos if not fato(regras[c['id']])]
    guardados, vistos, avisos, revisao = agent._Guardados(contexto['cache']), {}, [], None
    if livres:
        progress(16, 'Preparando os recortes para a IA…')
        versao = ia_simulada.VERSAO_VALIDADOR if simulada else VERSAO
        pedir = (lambda etapa, equipamentos, referencias, lote, segundos: ia_simulada.pareceres(lote, regras, equipamentos)) if simulada else _pedir
        perguntas = agent._perguntas(livres, contexto, (versao, ETAPA))
        prontos = {p[0]: g for p in perguntas if (g := guardados.ler(p[0]))}
        novas = [p for p in perguntas if p[0] not in prontos]
        equipamentos, referencias = _equipamentos(contexto, livres), None
        if novas:
            referencias = _referencias(contexto, livres)
            with portion(20, 80):
                prontos.update(_consultar(ETAPA, novas, equipamentos, referencias, limites, guardados.gravar, avisos, pedir))
        duvidas = [p for p in perguntas if _duvida(prontos[p[0]]) or _descartou_identico(prontos[p[0]], p[3])]
        if duvidas and limites.tempo() > FOLGA_REVISAO:
            try:
                with portion(80, 95):
                    revistos = _consultar(REVISAO, duvidas, equipamentos, referencias or _referencias(contexto, livres), limites,
                                          lambda marca, parecer: guardados.gravar(marca, dict(parecer, revisado=True)), avisos, pedir)
                prontos.update({m: dict(p, revisado=True) for m, p in revistos.items()})
                revisao = {'pedidos': len(duvidas), 'feitos': len(revistos)}
            except (Indisponivel, contracts.LimiteAtingido, contracts.ForaDoContrato) as erro:
                revisao = {'pedidos': len(duvidas), 'feitos': 0, 'aviso': f'A revisão não foi feita: {erro}. Ficou o primeiro parecer.'}
        elif duvidas:
            revisao = {'pedidos': len(duvidas), 'feitos': 0, 'aviso': 'A revisão não foi feita: faltou tempo. Ficou o primeiro parecer.'}
        vistos = {c['id']: prontos[p[0]] for p in perguntas for c in p[3]}
    progress(96, 'Juntando a IA e as regras…')
    saida = agent._compor(candidatos, contexto, regras, vistos, *((ia_simulada.NOME, ia_simulada.VERSAO_VALIDADOR) if simulada else (NOME, VERSAO)))
    saida.relatorio = dict(saida.relatorio, modelos=sorted({v.get('modelo') for v in vistos.values() if v.get('modelo')}),
                           revisao=revisao, avisos=sorted(set(avisos))[:5])
    return saida
