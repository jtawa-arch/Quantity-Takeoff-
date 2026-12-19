"""Servidor BAUEN (Supabase): ativação do computador e chamadas à função `ia`.

O programa roda inteiro neste computador. Só as chamadas de IA passam pelo servidor, que confere
a ativação e os limites e fala com o modelo. Não há login: o acesso é por ativação. O código de
ativação vira um token que fica no Gerenciador de Credenciais do Windows, nunca em arquivo, no
banco ou na tela. Sem conexão, sem ativação ou com o computador desativado, o programa segue sem IA.
"""
from datetime import datetime, timezone
import http.client
import json
import os
import socket
import sys
import urllib.error
import urllib.request

from flask import jsonify

from . import __version__
from .db import connect

# Endereço do projeto Supabase. É público (sem ele o app não acha o servidor); a chave da IA não
# sai do servidor. QTO_SERVIDOR troca o endereço em testes.
ENDERECO = 'https://ezrseogtydtjxfawtvxw.supabase.co'
ALVO = 'BAUEN Quantitativos/servidor-ia'      # Nome da credencial no Gerenciador de Credenciais.
TEMPO_ATIVAR = 30


def endereco():
    return (os.environ.get('QTO_SERVIDOR') or ENDERECO).rstrip('/')


class Recusa(Exception):
    """O servidor não atendeu. ``codigo`` vem da função (nao_ativado, desativado…) ou é sem_conexao."""

    def __init__(self, status, codigo, mensagem, situacao=None):
        super().__init__(mensagem)
        self.status, self.codigo, self.mensagem, self.situacao = status, codigo, mensagem, situacao


# ---- Onde o token fica -----------------------------------------------------------------------

class CofreWindows:
    """Credencial genérica do usuário no Gerenciador de Credenciais (só neste computador)."""

    def __init__(self, alvo=ALVO):
        import ctypes
        from ctypes import wintypes
        self.alvo, self._c = alvo, ctypes

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR),
                        ('Comment', wintypes.LPWSTR), ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
                        ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)), ('Persist', wintypes.DWORD),
                        ('AttributeCount', wintypes.DWORD), ('Attributes', ctypes.c_void_p), ('TargetAlias', wintypes.LPWSTR),
                        ('UserName', wintypes.LPWSTR)]
        self._tipo = CREDENTIAL
        api = ctypes.WinDLL('advapi32', use_last_error=True)
        self._ler, self._gravar, self._apagar, self._soltar = api.CredReadW, api.CredWriteW, api.CredDeleteW, api.CredFree
        self._ler.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
        self._gravar.argtypes = [ctypes.POINTER(CREDENTIAL), wintypes.DWORD]
        self._apagar.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._soltar.argtypes = [ctypes.c_void_p]
        for f in (self._ler, self._gravar, self._apagar):
            f.restype = wintypes.BOOL

    GENERICA, LOCAL, NAO_ACHOU = 1, 2, 1168

    def ler(self):
        c = self._c
        ponteiro = c.POINTER(self._tipo)()
        if not self._ler(self.alvo, self.GENERICA, 0, c.byref(ponteiro)):
            if c.get_last_error() == self.NAO_ACHOU:
                return None
            raise OSError(c.get_last_error(), 'Não foi possível ler a credencial do Windows.')
        try:
            cred = ponteiro.contents
            dados = c.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        finally:
            self._soltar(ponteiro)
        try:
            valor = json.loads(dados.decode('utf-8'))
        except ValueError:
            return None
        return valor if isinstance(valor, dict) and isinstance(valor.get('token'), str) else None

    def gravar(self, valor):
        c = self._c
        dados = json.dumps(valor, ensure_ascii=False).encode('utf-8')
        buffer = (c.c_ubyte*len(dados)).from_buffer_copy(dados)
        cred = self._tipo(Type=self.GENERICA, TargetName=self.alvo, Comment='Acesso deste computador à IA do BAUEN Quantitativos',
                          CredentialBlobSize=len(dados), CredentialBlob=c.cast(buffer, c.POINTER(c.c_ubyte)), Persist=self.LOCAL,
                          UserName=str(valor.get('nome') or 'BAUEN')[:80])
        if not self._gravar(c.byref(cred), 0):
            raise OSError(c.get_last_error(), 'Não foi possível gravar a credencial do Windows.')

    def apagar(self):
        c = self._c
        if not self._apagar(self.alvo, self.GENERICA, 0) and c.get_last_error() != self.NAO_ACHOU:
            raise OSError(c.get_last_error(), 'Não foi possível apagar a credencial do Windows.')


class CofreMemoria:
    """Fora do Windows (e nos testes): o token vale só enquanto o programa está aberto."""

    def __init__(self):
        self.valor = None

    def ler(self):
        return self.valor

    def gravar(self, valor):
        self.valor = dict(valor)

    def apagar(self):
        self.valor = None


_cofre = None


def cofre():
    """Onde fica o token. QTO_COFRE=memoria (testes) não lê nem grava a ativação real deste computador."""
    global _cofre
    if _cofre is None:
        _cofre = CofreWindows() if sys.platform == 'win32' and os.environ.get('QTO_COFRE') != 'memoria' else CofreMemoria()
    return _cofre


def _guardado():
    try:
        return cofre().ler()
    except OSError:
        return None


# ---- Chamadas --------------------------------------------------------------------------------

def _post(funcao, corpo, token=None, segundos=TEMPO_ATIVAR, abrir=None):
    """POST em uma função do servidor. Devolve o JSON da resposta ou levanta Recusa."""
    pedido = urllib.request.Request(f'{endereco()}/functions/v1/{funcao}', method='POST',
                                    data=json.dumps(corpo, ensure_ascii=False).encode('utf-8'),
                                    headers={'Content-Type': 'application/json', 'User-Agent': f'BAUEN-Quantitativos/{__version__}',
                                             **({'Authorization': f'Bearer {token}'} if token else {})})
    try:
        with (abrir or urllib.request.urlopen)(pedido, timeout=max(5., segundos)) as r:
            dados = json.loads(r.read().decode('utf-8'))
        if not isinstance(dados, dict):
            raise ValueError('resposta não é um objeto JSON')
        return dados
    except urllib.error.HTTPError as erro:
        try:
            dados = json.loads(erro.read().decode('utf-8'))
        except (ValueError, OSError):
            dados = {}
        if not isinstance(dados, dict):          # Página de erro do proxy, por exemplo.
            dados = {}
        raise Recusa(erro.code, str(dados.get('erro') or 'indisponivel'),
                     str(dados.get('mensagem') or 'O servidor está fora do ar. Tente de novo em alguns minutos.'), dados.get('situacao')) from erro
    except (OSError, http.client.HTTPException) as erro:   # Sem rede, tempo esgotado, conexão caída, TLS.
        raise Recusa(0, 'sem_conexao', 'Sem conexão com o servidor. O programa continua funcionando sem IA.') from erro
    except ValueError as erro:
        raise Recusa(0, 'indisponivel', 'O servidor respondeu algo inesperado. Tente de novo em alguns minutos.') from erro


def nome_padrao():
    return (os.environ.get('COMPUTERNAME') or socket.gethostname() or 'Computador')[:80]


def ativar(codigo, nome, abrir=None):
    """Troca o código de ativação por um token e guarda o token no cofre."""
    r = _post('ativar', {'codigo': codigo, 'nome': nome, 'versao_app': __version__}, abrir=abrir)
    if not isinstance(r.get('token'), str):
        raise Recusa(0, 'indisponivel', 'O servidor respondeu algo inesperado. Tente de novo em alguns minutos.')
    cofre().gravar({'token': r['token'], 'nome': r.get('nome') or nome, 'id': r.get('computador_id'), 'rotulo': r.get('rotulo')})
    return {'nome': r.get('nome') or nome, 'rotulo': r.get('rotulo')}


def ativado():
    return _guardado() is not None


def ia(corpo, segundos, abrir=None):
    """Uma chamada à função `ia`. Sem ativação, nem tenta."""
    guardado = _guardado()
    if not guardado:
        raise Recusa(401, 'nao_ativado', 'Este computador não está ativado. Ative no botão BQ, no alto à direita, em IA e ativação.')
    return _post('ia', dict(corpo, versao_app=__version__), guardado['token'], segundos, abrir)


def esquecer():
    cofre().apagar()


def estado(consultar=True, abrir=None):
    """Para a tela de ajustes: ativação deste computador e, se pedido, o uso no servidor."""
    guardado = _guardado()
    saida = {'ativado': bool(guardado), 'nome': (guardado or {}).get('nome'), 'rotulo': (guardado or {}).get('rotulo'),
             'nome_padrao': nome_padrao(), 'servidor': endereco(), 'situacao': None, 'aviso': None, 'codigo': None}
    if guardado and consultar:
        try:
            saida['situacao'] = _post('ia', {'etapa': 'status', 'versao_app': __version__}, guardado['token'], 15, abrir).get('situacao')
        except Recusa as erro:
            saida.update(aviso=erro.mensagem, codigo=erro.codigo, situacao=erro.situacao)
    return saida


# ---- Rotas da tela ---------------------------------------------------------------------------

def uso_do_mes(dbpath, agora=None):
    """Levantamentos e chamadas à IA do servidor feitos neste computador no mês (pelo Histórico local)."""
    inicio = (agora or datetime.now().astimezone()).replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc).isoformat()
    levantamentos = chamadas = 0
    with connect(dbpath) as db:
        for (resumo,) in db.execute('SELECT summary_json FROM survey_runs WHERE created>=? AND summary_json IS NOT NULL', (inicio,)):
            try:
                etapas = json.loads(resumo).get('etapas') or {}
            except (ValueError, AttributeError):
                continue
            notas = [n for n in etapas.values() if isinstance(n, dict) and n.get('pedida') == 'servidor']
            levantamentos += bool(notas)
            chamadas += sum(int(n.get('chamadas') or 0) for n in notas)
    return {'levantamentos': levantamentos, 'chamadas': chamadas}


def register(app, Problem, data, dbpath):
    uso_local = lambda: uso_do_mes(dbpath)

    @app.get('/api/v1/ia')
    def ia_estado():
        return jsonify(dict(estado(), uso=uso_local()))

    @app.post('/api/v1/ia/ativar')
    def ia_ativar():
        body = data()
        codigo, nome = body.get('codigo'), body.get('nome')
        if not isinstance(codigo, str) or not codigo.strip():
            raise Problem('Informe o código de ativação recebido do administrador.')
        if not isinstance(nome, str) or not nome.strip():
            raise Problem('Informe um nome para este computador.')
        try:
            ativar(codigo.strip(), ' '.join(nome.split())[:80])
        except Recusa as erro:
            raise Problem(erro.mensagem, 403 if erro.codigo == 'codigo_invalido' else 400 if erro.status == 400 else 503) from erro
        except OSError as erro:
            raise Problem('Não foi possível guardar a ativação no Gerenciador de Credenciais do Windows.', 500) from erro
        return jsonify(dict(estado(), uso=uso_local()))

    @app.delete('/api/v1/ia/ativacao')
    def ia_esquecer():
        try:
            esquecer()
        except OSError as erro:
            raise Problem('Não foi possível apagar a ativação do Gerenciador de Credenciais do Windows.', 500) from erro
        return jsonify(dict(estado(False), uso=uso_local()))
