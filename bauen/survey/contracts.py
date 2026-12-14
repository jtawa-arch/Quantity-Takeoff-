"""Contratos das etapas: o que cada uma recebe e entrega, em JSON com tipo e versão.

    contar(planta, biblioteca, opcoes)  → [candidato]
    validar(candidatos, contexto)       → [parecer]
    confirmar(pareceres, politica)      → [decisao]

Regras e agentes usam as mesmas entradas e devolvem os mesmos registros; ``conferir`` barra o que
estiver fora do contrato. Todo registro diz o motivo, a confiança (0 a 1), a origem e a versão de
quem o fez. Um agente recebe também os seus ``Limites`` de tempo e de custo.
"""
import math
import time

VERSAO = 1
METODOS = ('bloco-cad', 'vetor', 'imagem', 'texto')
RESULTADOS = ('valido', 'suspeito', 'rejeitado')
ACOES = ('confirmar', 'revisar', 'rejeitar')
REGRA = 'regra'                # Origem de quem não é agente; agentes usam "agente <nome>".


class ForaDoContrato(ValueError):
    """Entrada ou registro de uma etapa com campo ausente, sobrando ou de outro tipo."""


class LimiteAtingido(Exception):
    """O agente chegou ao tempo ou ao custo máximo desta execução."""


class Limites:
    """Tempo e custo máximos de um agente em uma execução, e o que ele já gastou."""

    def __init__(self, segundos, usd, relogio=time.monotonic):
        self.segundos, self.usd, self._relogio = segundos, usd, relogio
        self._fim, self.gasto, self.chamadas = relogio()+segundos, 0., 0

    def tempo(self):
        """Segundos que restam."""
        return self._fim-self._relogio()

    def confere(self, custo=0.):
        """Antes de cada chamada: ainda há tempo, e o custo máximo dela cabe no que resta."""
        if self.tempo() <= 0:
            raise LimiteAtingido(f'passou do tempo máximo de {self.segundos:g} segundos')
        if self.gasto+custo > self.usd:
            raise LimiteAtingido(f'chegou ao custo máximo de US$ {self.usd:.2f}'.replace('.', ','))

    def registra(self, custo):
        self.gasto += custo
        self.chamadas += 1


def _texto(minimo=1, maximo=500):
    return lambda v: isinstance(v, str) and minimo <= len(v.strip()) <= maximo


def _numero(menor, maior):
    return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and menor <= v <= maior


def _opcional(conferencia):
    return lambda v: v is None or conferencia(v)


def _um_de(valores):
    return lambda v: isinstance(v, str) and v in valores


def _origem(v):
    return v == REGRA or isinstance(v, str) and v.startswith('agente ') and 8 <= len(v) <= 80


def _objeto(v):
    return isinstance(v, dict) and all(isinstance(k, str) for k in v)


def _lista(v):
    return isinstance(v, list)


def _textos(v):
    return isinstance(v, list) and all(isinstance(i, str) and i for i in v)


def _pagina(v):
    return type(v) == int and v >= 0


def _arquivo(v):
    """Caminho do arquivo original e o SHA-256 dele."""
    return isinstance(v, list) and len(v) == 2 and all(isinstance(i, str) and i for i in v)


_autoria = {'motivo': _texto(), 'confianca': _numero(0, 1), 'origem': _origem, 'versao_do_agente': _texto(maximo=80)}
CAMPOS = {
    'candidato': {'id': _texto(maximo=120), 'planta': _texto(maximo=80), 'pagina': _pagina,
                  'pavimento': _texto(0, 60), 'equipamento': _texto(maximo=80), 'x': _numero(0, 1), 'y': _numero(0, 1),
                  'metodo': _um_de(METODOS),
                  'simbolo': _opcional(_texto(maximo=160)),      # Qual símbolo da biblioteca foi achado.
                  'medidas': _objeto,                            # Giro, escala, tamanho e notas da detecção.
                  'etiqueta': _opcional(_objeto),                # Texto ao lado: TM1, DF-03…
                  'marcacao': _opcional(_texto(maximo=80)),      # Ocorrência automática que já existe na planta.
                  **_autoria},
    'parecer': {'candidato': _texto(maximo=120), 'resultado': _um_de(RESULTADOS), 'regras': _textos, **_autoria},
    'decisao': {'candidato': _texto(maximo=120), 'acao': _um_de(ACOES), **_autoria}}
_chaves = {'candidato': 'id', 'parecer': 'candidato', 'decisao': 'candidato'}
ENTRADAS = {
    'planta': {'id': _texto(maximo=80), 'pagina': _pagina, 'nome': _texto(maximo=300), 'pavimento': _texto(0, 60), 'tipo': _um_de(('pdf', 'dxf')),
               'arquivo': _arquivo, 'largura': _numero(0, 1e9), 'altura': _numero(0, 1e9), 'areas': _lista,
               'pontos_por_metro': _opcional(_numero(0, 1e9)),   # Da escala da prancha ou da unidade do CAD.
               'leitura': _opcional(_objeto),                    # PDF: legenda, notas, carimbo e área útil.
               'blocos': _opcional(_objeto),                     # DXF: leitura dos blocos e dos textos.
               'marcacoes': _lista},                             # DXF: uma por bloco inserido.
    'biblioteca': {'simbolos': _lista, 'regras': _lista, 'catalogo': _lista, 'blocos': _objeto},
    'opcoes': {'sensibilidade': _numero(.5, 1), 'cache': _opcional(_texto(maximo=1000))},
    'contexto': {'plantas': _objeto, 'ocorrencias': _objeto, 'simbolos': _objeto, 'nomes': _objeto, 'aprovados': _objeto,
                 'cache': _opcional(_texto(maximo=1000))},
    'politica': {'limiar': _numero(0, 1)}}


def folha(registro):
    """Chave de uma página de planta nos objetos do contexto."""
    return f"{registro['planta']}:{registro['pagina']}" if 'planta' in registro else f"{registro['id']}:{registro['pagina']}"


def entrada(tipo, /, **campos):
    """Uma entrada do contrato, já conferida."""
    _campos('a entrada '+tipo, dict(campos, versao=VERSAO), ENTRADAS[tipo])
    return dict(campos, versao=VERSAO)


def registro(tipo, /, **campos):
    """Um registro do contrato, já conferido."""
    return conferir(tipo, [dict(campos, versao=VERSAO)])[0]


def _campos(nome, item, campos):
    if not isinstance(item, dict) or item.get('versao') != VERSAO:
        raise ForaDoContrato(f'Falta a versão {VERSAO} do contrato n{nome}.')
    if set(item) != {*campos, 'versao'}:
        raise ForaDoContrato(f'Campos errados n{nome}: ' + ', '.join(sorted(set(item) ^ {*campos, 'versao'})) + '.')
    for campo, conferencia in campos.items():
        if not conferencia(item[campo]):
            raise ForaDoContrato(f'Valor inválido em {campo}, n{nome}.')


def conferir(tipo, itens, esperados=None):
    """Devolve a lista recebida se ela cumprir o contrato; senão, ForaDoContrato.

    ``esperados``: os candidatos que precisam ter resposta, uma para cada um.
    """
    chave, vistos = _chaves[tipo], set()
    if not isinstance(itens, list):
        raise ForaDoContrato(f'A etapa devia entregar uma lista de registros do tipo {tipo}.')
    for item in itens:
        _campos('o registro '+tipo, item, CAMPOS[tipo])
        if item[chave] in vistos:
            raise ForaDoContrato(f'Registro {tipo} repetido.')
        vistos.add(item[chave])
    if esperados is not None and vistos != set(esperados):
        raise ForaDoContrato(f'A etapa devia responder a cada candidato: faltam {len(set(esperados)-vistos)} e sobram {len(vistos-set(esperados))}.')
    return itens
