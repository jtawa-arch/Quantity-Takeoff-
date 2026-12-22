"""IA simulada: responde no lugar do servidor BAUEN, no mesmo formato, sem internet e sem custo.

Serve para testar o fluxo inteiro da IA (lotes, revisão dos duvidosos, propostas da legenda, aprovação,
resumo) sem ativar o computador nem gastar cota. Ela não olha o desenho:

- no Inspetor, repete o parecer das regras para cada candidato;
- no Leitor de legenda, sugere o equipamento do catálogo que tem mais palavras em comum com o texto da linha.

Por isso o levantamento sai igual ao feito por regras, e o que ela propõe na legenda continua esperando a
aprovação do usuário. Tudo o que ela decide fica marcado como "IA simulada".
"""
from . import names

MODELO = 'IA simulada'
NOME = 'agente IA simulada'
VERSAO_VALIDADOR = 'simulada · validador-1'
VERSAO_LEGENDA = 'simulada · legenda-1'
SITUACAO = {'pronto': True, 'falta': None}
_USO = {'modelo': MODELO, 'custo_usd': 0}


def situacao():
    return dict(SITUACAO)


def pareceres(lote, regras, equipamentos):
    """Resposta da etapa do Inspetor, como a função `ia` daria: um parecer por pergunta do lote.

    ``lote``: perguntas do servidor_ia, (marca, blocos, tokens, [candidatos]).
    ``regras``: {id do candidato: parecer das regras}."""
    saida = []
    for n, (_, _, _, candidatos) in enumerate(lote, 1):
        candidato = candidatos[0]
        regra = regras[candidato['id']]
        equipamento = candidato['equipamento'] if regra['resultado'] != 'rejeitado' and candidato['equipamento'] in equipamentos else 'nenhum'
        saida.append({'candidato': n, 'equipamento': equipamento, 'resultado': regra['resultado'],
                      'confianca': round(100*regra['confianca']), 'motivo': f"IA simulada, sem olhar o desenho: {regra['motivo']}"})
    return {'pareceres': saida, 'uso': dict(_USO)}


def _melhor(texto, equipamentos):
    """(equipamento, palavras em comum, palavras do nome) com mais palavras do nome no texto, ou None."""
    meu, melhor = set(names.conceitos(texto)), None
    for codigo, nome in sorted(equipamentos.items()):
        dele = set(names.conceitos(nome))
        comuns = len(meu & dele)
        if dele and comuns and 2*comuns >= len(dele) and (melhor is None or (comuns/len(dele), comuns) > (melhor[1]/melhor[2], melhor[1])):
            melhor = (codigo, comuns, len(dele))
    return melhor


def legenda(itens, equipamentos):
    """Resposta da etapa do Leitor de legenda: um equipamento (ou "nenhum") para cada linha."""
    saida = []
    for n, item in enumerate(itens, 1):
        achado = _melhor(item['texto'], equipamentos)
        if achado:
            codigo, comuns, total = achado
            saida.append({'item': n, 'equipamento': codigo, 'confianca': round(50+45*comuns/total),
                          'motivo': f'IA simulada, sem olhar o símbolo: o texto tem {comuns} de {total} palavras do nome (ou sinônimos).'})
        else:
            saida.append({'item': n, 'equipamento': 'nenhum', 'confianca': 30,
                          'motivo': 'IA simulada, sem olhar o símbolo: nenhum nome do catálogo combina com o texto.'})
    return {'itens': saida, 'uso': dict(_USO)}
