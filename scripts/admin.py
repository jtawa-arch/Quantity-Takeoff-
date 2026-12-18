"""Administração do porteiro da IA no Supabase. Roda só no computador do administrador.

    python scripts/admin.py codigo --rotulo "Ana Souza" [--dias 7]   # novo código de ativação
    python scripts/admin.py codigos [--todos]                        # códigos ainda não usados
    python scripts/admin.py computadores                             # computadores ativados
    python scripts/admin.py desativar ALVO                           # ALVO: nome ou início do id
    python scripts/admin.py reativar ALVO
    python scripts/admin.py uso [--mes 2026-12]                      # gasto do mês
    python scripts/admin.py config                                   # limites e modelos
    python scripts/admin.py config definir CHAVE VALOR

Chaves de ``config definir``: ia_habilitada (sim/nao), limite_custo_mensal_total,
limite_diario_por_computador, limite_por_minuto, modelo.ETAPA, reserva.ETAPA, esforco.ETAPA e
preco.MODELO ("entrada,cache_escrita,cache_leitura,saida", em US$ por milhão de tokens).

Lê SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY do ambiente ou do arquivo .env na raiz do projeto.
A chave nunca é mostrada. Só usa a biblioteca padrão do Python.
"""
import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import sys
from urllib import error, parse, request

RAIZ = Path(__file__).resolve().parent.parent
ALFABETO = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'   # Crockford: sem I, L, O e U.
ETAPAS = ('legenda', 'validador', 'validador_revisao', 'coerencia')
ESFORCOS = ('low', 'medium', 'high', 'xhigh', 'max')
NUMEROS = {'limite_custo_mensal_total': float, 'limite_diario_por_computador': float, 'limite_por_minuto': int}


class ErroAdmin(Exception):
    """Mensagem para o administrador, sem rastro de pilha."""


# ---- Configuração ------------------------------------------------------------------------------

def ler_env(caminho=RAIZ/'.env', ambiente=os.environ):
    """Valores do .env, com o ambiente por cima. Linhas: NOME=valor, # comenta."""
    valores = {}
    if caminho.exists():
        for linha in caminho.read_text(encoding='utf-8-sig').splitlines():
            linha = linha.strip()
            if linha and not linha.startswith('#') and '=' in linha:
                nome, valor = linha.split('=', 1)
                valores[nome.strip()] = valor.strip().strip('"').strip("'")
    for nome in ('SUPABASE_URL', 'SUPABASE_SERVICE_ROLE_KEY'):
        if ambiente.get(nome):
            valores[nome] = ambiente[nome]
    url, chave = valores.get('SUPABASE_URL', '').rstrip('/'), valores.get('SUPABASE_SERVICE_ROLE_KEY', '')
    url = re.sub(r'/rest/v1/?$', '', url)
    if not re.fullmatch(r'https://[a-z0-9]{20}\.supabase\.co', url):
        raise ErroAdmin('SUPABASE_URL ausente ou fora do formato https://<ref>.supabase.co. Preencha o .env (modelo em .env.example).')
    if not chave:
        raise ErroAdmin('SUPABASE_SERVICE_ROLE_KEY ausente. Copie a secret key (sb_secret_…) do painel para o .env.')
    if chave.startswith('sb_publishable_'):
        raise ErroAdmin('A chave no .env é a pública (sb_publishable_…). O admin precisa da secret key (sb_secret_…).')
    return url, chave


# ---- Cliente REST ------------------------------------------------------------------------------

class Supabase:
    def __init__(self, url, chave, abrir=request.urlopen):
        self.url, self._chave, self._abrir = url, chave, abrir

    def _cabecalhos(self, extra=None):
        h = {'apikey': self._chave, 'Content-Type': 'application/json', 'Accept': 'application/json'}
        if not self._chave.startswith('sb_'):            # Chave antiga (JWT) vai também em Authorization.
            h['Authorization'] = f'Bearer {self._chave}'
        return {**h, **(extra or {})}

    def pedir(self, metodo, caminho, corpo=None, extra=None):
        dados = None if corpo is None else json.dumps(corpo).encode()
        pedido = request.Request(f'{self.url}/rest/v1/{caminho}', data=dados, method=metodo, headers=self._cabecalhos(extra))
        try:
            with self._abrir(pedido, timeout=30) as r:
                texto = r.read().decode('utf-8')
        except error.HTTPError as e:
            detalhe = e.read().decode('utf-8', 'replace')[:300]
            if e.code in (401, 403):
                raise ErroAdmin(f'O Supabase recusou a chave (HTTP {e.code}). Confira a secret key no .env.') from None
            if e.code == 404:
                raise ErroAdmin(f'Não encontrado (HTTP 404): {detalhe}. A migração já foi aplicada (supabase db push)?') from None
            raise ErroAdmin(f'Erro do Supabase (HTTP {e.code}): {detalhe}') from None
        except error.URLError as e:
            raise ErroAdmin(f'Sem conexão com o Supabase: {e.reason}') from None
        return json.loads(texto) if texto else None

    def listar(self, tabela, consulta):
        return self.pedir('GET', f'{tabela}?{parse.urlencode(consulta)}')

    def inserir(self, tabela, linha):
        self.pedir('POST', tabela, linha, {'Prefer': 'return=minimal'})

    def alterar(self, tabela, filtro, valores):
        return self.pedir('PATCH', f'{tabela}?{parse.urlencode(filtro)}', valores, {'Prefer': 'return=representation'})

    def rpc(self, nome, args):
        return self.pedir('POST', f'rpc/{nome}', args)


# ---- Códigos de ativação -----------------------------------------------------------------------

def novo_codigo(aleatorio=secrets.choice):
    bruto = ''.join(aleatorio(ALFABETO) for _ in range(12))
    return f'{bruto[:4]}-{bruto[4:8]}-{bruto[8:]}'


def normalizar(codigo):
    """Igual à função `ativar`: maiúsculas, sem hífens ou espaços, O vira 0, I e L viram 1."""
    return re.sub(r'[\s-]', '', codigo.upper()).replace('O', '0').replace('I', '1').replace('L', '1')


def hash_do_codigo(codigo):
    return hashlib.sha256(normalizar(codigo).encode()).hexdigest()


def criar_codigo(db, rotulo, dias, agora=None):
    rotulo = ' '.join(rotulo.split())
    if not 1 <= len(rotulo) <= 80:
        raise ErroAdmin('O rótulo deve ter de 1 a 80 caracteres (por exemplo, o nome do colaborador).')
    if not 1 <= dias <= 90:
        raise ErroAdmin('A validade deve ser de 1 a 90 dias.')
    codigo = novo_codigo()
    expira = (agora or datetime.now(timezone.utc))+timedelta(days=dias)
    db.inserir('codigos_ativacao', {'codigo_hash': hash_do_codigo(codigo), 'rotulo': rotulo, 'expira_em': expira.isoformat()})
    return codigo, expira


# ---- Computadores ------------------------------------------------------------------------------

def achar_computador(db, alvo):
    alvo = alvo.strip()
    todos = db.listar('computadores', {'select': 'id,nome,rotulo,ativo', 'order': 'criado_em.asc'})
    achados = [c for c in todos if c['nome'].lower() == alvo.lower()] or \
              [c for c in todos if len(alvo) >= 4 and c['id'].startswith(alvo.lower())]
    if not achados:
        raise ErroAdmin(f'Nenhum computador com o nome ou id "{alvo}". Veja a lista com: python scripts/admin.py computadores')
    if len(achados) > 1:
        raise ErroAdmin(f'Há {len(achados)} computadores com "{alvo}". Use o início do id: '+', '.join(c['id'][:8] for c in achados))
    return achados[0]


def mudar_ativo(db, alvo, ativo):
    c = achar_computador(db, alvo)
    db.alterar('computadores', {'id': f"eq.{c['id']}"}, {'ativo': ativo})
    return c


# ---- Config ------------------------------------------------------------------------------------

def _booleano(valor):
    v = valor.strip().lower()
    if v in ('sim', 's', 'true', '1', 'ligada', 'ligar'):
        return True
    if v in ('nao', 'não', 'n', 'false', '0', 'desligada', 'desligar'):
        return False
    raise ErroAdmin('Use sim ou nao.')


def definir(db, chave, valor):
    """Altera um item da config e devolve a config nova."""
    atual = db.listar('config', {'select': '*', 'id': 'eq.1'})
    if not atual:
        raise ErroAdmin('A tabela config está vazia. A migração foi aplicada (supabase db push)?')
    atual = atual[0]
    if chave == 'ia_habilitada':
        mudanca = {'ia_habilitada': _booleano(valor)}
    elif chave in NUMEROS:
        try:
            numero = NUMEROS[chave](valor.replace(',', '.'))
        except ValueError:
            raise ErroAdmin(f'{chave} precisa de um número.') from None
        if numero < 0:
            raise ErroAdmin(f'{chave} não pode ser negativo.')
        mudanca = {chave: numero}
    elif chave.startswith(('modelo.', 'reserva.', 'esforco.')):
        campo, etapa = chave.split('.', 1)
        if etapa not in ETAPAS:
            raise ErroAdmin(f'Etapa desconhecida: {etapa}. Use uma destas: {", ".join(ETAPAS)}.')
        if campo in ('modelo', 'reserva') and not re.fullmatch(r'(gemini|claude)-[a-z0-9.-]{3,60}', valor):
            raise ErroAdmin('Modelo fora do formato, como gemini-3.6-flash ou claude-haiku-5-5.')
        if campo == 'esforco' and valor not in ESFORCOS:
            raise ErroAdmin(f'Esforço deve ser um destes: {", ".join(ESFORCOS)}.')
        modelos = dict(atual['modelos'])
        modelos[etapa] = {**modelos.get(etapa, {}), campo: valor}
        mudanca = {'modelos': modelos}
        if campo in ('modelo', 'reserva') and valor not in atual['precos']:
            print(f'Aviso: {valor} não está na tabela de preços; a reserva usa o maior preço até você definir preco.{valor}.')
    elif chave.startswith('preco.'):
        modelo = chave.split('.', 1)[1]
        try:                                             # Decimais com ponto; separados por vírgula ou espaço.
            numeros = [float(x) for x in re.split(r'[,;/\s]+', valor.strip())]
        except ValueError:
            numeros = []
        if len(numeros) != 4 or any(n < 0 for n in numeros):
            raise ErroAdmin('Preço: quatro números com ponto decimal, "entrada,cache_escrita,cache_leitura,saida", em US$ por milhão de tokens. Ex.: 0.10,0.125,0.01,0.50')
        precos = dict(atual['precos'])
        precos[modelo] = dict(zip(('entrada', 'cache_escrita', 'cache_leitura', 'saida'), numeros))
        mudanca = {'precos': precos}
    else:
        raise ErroAdmin(f'Chave desconhecida: {chave}. Veja as chaves em: python scripts/admin.py --help')
    mudanca['atualizado_em'] = datetime.now(timezone.utc).isoformat()
    return db.alterar('config', {'id': 'eq.1'}, mudanca)[0]


# ---- Saída -------------------------------------------------------------------------------------

def _data(iso):
    if not iso:
        return '-'
    d = datetime.fromisoformat(iso.replace('Z', '+00:00')).astimezone(timezone(timedelta(hours=-3)))
    return d.strftime('%d/%m/%Y %H:%M')


def _tabela(linhas, colunas):
    if not linhas:
        print('(nenhum)')
        return
    larguras = [max(len(t), *(len(str(l[n])) for l in linhas)) for t, n in colunas]
    print('  '.join(t.ljust(w) for (t, _), w in zip(colunas, larguras)))
    for l in linhas:
        print('  '.join(str(l[n]).ljust(w) for (_, n), w in zip(colunas, larguras)))


def _usd(valor):
    return f'US$ {float(valor or 0):.4f}'.replace('.', ',')


def mostrar_config(cfg):
    print(f"IA habilitada: {'sim' if cfg['ia_habilitada'] else 'não'}")
    print(f"Limite mensal (todos os computadores): {_usd(cfg['limite_custo_mensal_total'])}")
    print(f"Limite diário por computador: {_usd(cfg['limite_diario_por_computador'])}")
    print(f"Chamadas por minuto por computador: {cfg['limite_por_minuto']}")
    print('Modelos por etapa:')
    for etapa, m in sorted(cfg['modelos'].items()):
        reserva = f", reserva {m['reserva']}" if m.get('reserva') else ''
        print(f"  {etapa}: {m.get('modelo')}{reserva} (esforço {m.get('esforco', 'medium')})")
    print('Preços (US$ por milhão de tokens: entrada / gravação no cache / leitura do cache / saída):')
    for modelo, p in sorted(cfg['precos'].items()):
        print(f"  {modelo}: {p['entrada']} / {p['cache_escrita']} / {p['cache_leitura']} / {p['saida']}")


# ---- Linha de comando --------------------------------------------------------------------------

def _argumentos(argv):
    p = argparse.ArgumentParser(prog='admin.py', description='Administração do porteiro da IA (Supabase).',
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split('\n\n', 1)[1])
    sub = p.add_subparsers(dest='comando', required=True)
    c = sub.add_parser('codigo', help='gera um código de ativação')
    c.add_argument('--rotulo', required=True, help='nome do colaborador ou do computador')
    c.add_argument('--dias', type=int, default=7, help='validade em dias (padrão: 7)')
    c = sub.add_parser('codigos', help='lista os códigos')
    c.add_argument('--todos', action='store_true', help='inclui os usados e os vencidos')
    sub.add_parser('computadores', help='lista os computadores')
    for nome in ('desativar', 'reativar'):
        sub.add_parser(nome, help=f'{nome} um computador').add_argument('alvo', help='nome do computador ou início do id')
    c = sub.add_parser('uso', help='gasto do mês')
    c.add_argument('--mes', help='AAAA-MM (padrão: mês atual)')
    c = sub.add_parser('config', help='mostra ou altera limites e modelos')
    c.add_argument('acao', nargs='?', choices=['definir'])
    c.add_argument('chave', nargs='?')
    c.add_argument('valor', nargs='?')
    return p.parse_args(argv)


def executar(args, db):
    if args.comando == 'codigo':
        codigo, expira = criar_codigo(db, args.rotulo, args.dias)
        print(f'Código de ativação para {" ".join(args.rotulo.split())}:\n\n    {codigo}\n')
        print(f'Vale uma vez, até {_data(expira.isoformat())} (horário de Brasília).')
        print('Ele não fica guardado em lugar nenhum: copie agora e mande ao colaborador.')
    elif args.comando == 'codigos':
        consulta = {'select': 'rotulo,criado_em,expira_em,usado_em,computador_id', 'order': 'criado_em.desc'}
        if not args.todos:
            consulta.update({'usado_em': 'is.null', 'expira_em': f'gt.{datetime.now(timezone.utc).isoformat()}'})
        linhas = [{'rotulo': l['rotulo'], 'criado': _data(l['criado_em']), 'expira': _data(l['expira_em']),
                   'usado': _data(l['usado_em'])} for l in db.listar('codigos_ativacao', consulta)]
        _tabela(linhas, [('Rótulo', 'rotulo'), ('Criado', 'criado'), ('Expira', 'expira'), ('Usado', 'usado')])
    elif args.comando == 'computadores':
        linhas = [{'id': l['id'][:8], 'nome': l['nome'], 'rotulo': l['rotulo'] or '-', 'ativo': 'sim' if l['ativo'] else 'NÃO',
                   'versao': l['versao_app'] or '-', 'uso': _data(l['ultimo_uso']), 'criado': _data(l['criado_em'])}
                  for l in db.listar('computadores', {'select': '*', 'order': 'criado_em.asc'})]
        _tabela(linhas, [('Id', 'id'), ('Nome', 'nome'), ('Rótulo', 'rotulo'), ('Ativo', 'ativo'), ('Versão', 'versao'),
                         ('Último uso', 'uso'), ('Ativado em', 'criado')])
    elif args.comando in ('desativar', 'reativar'):
        c = mudar_ativo(db, args.alvo, args.comando == 'reativar')
        print(f"{c['nome']} ({c['id'][:8]}) {'reativado' if args.comando == 'reativar' else 'desativado: a IA para de responder a ele na hora'}.")
    elif args.comando == 'uso':
        mes = None
        if args.mes:
            if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', args.mes):
                raise ErroAdmin('Mês no formato AAAA-MM, como 2026-12.')
            mes = f'{args.mes}-01'
        r = db.rpc('uso_do_mes', {'p_mes': mes})
        print(f"Mês iniciado em {_data(r['inicio'])}: {r['chamadas']} chamadas, {_usd(r['total'])}.")
        if r['reservas_abertas']:
            print(f"{r['reservas_abertas']} chamadas sem resposta registrada contam pelo custo máximo reservado.")
        print('\nPor computador:')
        _tabela([{**l, 'rotulo': l['rotulo'] or '-', 'custo': _usd(l['custo'])} for l in r['por_computador']],
                [('Nome', 'nome'), ('Rótulo', 'rotulo'), ('Chamadas', 'chamadas'), ('Custo', 'custo')])
        print('\nPor modelo:')
        _tabela([{**l, 'modelo': l['modelo'] or '-', 'custo': _usd(l['custo'])} for l in r['por_modelo']],
                [('Modelo', 'modelo'), ('Chamadas', 'chamadas'), ('Entrada', 'entrada'), ('Saída', 'saida'),
                 ('Cache grav.', 'cache_escrita'), ('Cache lido', 'cache_leitura'), ('Custo', 'custo')])
    elif args.comando == 'config':
        if args.acao == 'definir':
            if not args.chave or args.valor is None:
                raise ErroAdmin('Use: python scripts/admin.py config definir CHAVE VALOR')
            mostrar_config(definir(db, args.chave, args.valor))
        else:
            cfg = db.listar('config', {'select': '*', 'id': 'eq.1'})
            if not cfg:
                raise ErroAdmin('A tabela config está vazia. A migração foi aplicada (supabase db push)?')
            mostrar_config(cfg[0])


def main(argv=None):
    for saida in (sys.stdout, sys.stderr):              # Acentos certos no terminal do Windows.
        if hasattr(saida, 'reconfigure'):
            saida.reconfigure(encoding='utf-8')
    args = _argumentos(argv)
    try:
        executar(args, Supabase(*ler_env()))
    except ErroAdmin as e:
        print(f'Erro: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
