"""Script admin do porteiro da IA, com o Supabase simulado: nada sai deste computador."""
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from urllib import error

_caminho = Path(__file__).resolve().parent.parent/'scripts'/'admin.py'
_spec = importlib.util.spec_from_file_location('admin', _caminho)
admin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(admin)

URL = 'https://ezrseogtydtjxfawtvxw.supabase.co'
CHAVE = 'sb_'+'secret_'+'teste'                        # Curta de propósito: não é uma chave de verdade.
CONFIG = {'id': 1, 'ia_habilitada': True, 'limite_custo_mensal_total': 20, 'limite_diario_por_computador': 2,
          'limite_por_minuto': 30, 'modelos': {'validador': {'modelo': 'claude-haiku-5-5', 'esforco': 'medium'}},
          'precos': {'claude-haiku-5-5': {'entrada': .1, 'cache_escrita': .125, 'cache_leitura': .01, 'saida': .5}}}


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class SupabaseFalso:
    """Faz o papel do urlopen: guarda os pedidos e responde pelo caminho."""

    def __init__(self, respostas):
        self.respostas, self.pedidos = respostas, []

    def __call__(self, pedido, timeout=None):
        corpo = json.loads(pedido.data) if pedido.data else None
        self.pedidos.append((pedido.get_method(), pedido.full_url, dict(pedido.header_items()), corpo))
        for (metodo, trecho), valor in self.respostas.items():
            if metodo == pedido.get_method() and trecho in pedido.full_url:
                if isinstance(valor, Exception):
                    raise valor
                return _Resposta(json.dumps(valor(corpo) if callable(valor) else valor).encode() if valor is not None else b'')
        raise AssertionError(f'pedido inesperado: {pedido.get_method()} {pedido.full_url}')


def _db(respostas):
    falso = SupabaseFalso(respostas)
    return admin.Supabase(URL, CHAVE, falso), falso


def _rodar(argv, db):
    saida, erros = io.StringIO(), io.StringIO()
    with redirect_stdout(saida), redirect_stderr(erros):
        try:
            admin.executar(admin._argumentos(argv), db)
            codigo = 0
        except admin.ErroAdmin as e:
            print(e, file=erros)
            codigo = 1
    return codigo, saida.getvalue(), erros.getvalue()


class EnvTests(unittest.TestCase):
    def _env(self, texto, ambiente=None):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta)/'.env'
            caminho.write_text(texto, encoding='utf-8')
            return admin.ler_env(caminho, ambiente or {})

    def test_le_o_env_e_tira_o_rest_v1(self):
        url, chave = self._env(f'# comentário\nSUPABASE_URL={URL}/rest/v1/\nSUPABASE_SERVICE_ROLE_KEY="{CHAVE}"\n')
        self.assertEqual((url, chave), (URL, CHAVE))

    def test_ambiente_vale_mais_que_o_arquivo(self):
        _, chave = self._env(f'SUPABASE_URL={URL}\nSUPABASE_SERVICE_ROLE_KEY=x\n', {'SUPABASE_SERVICE_ROLE_KEY': CHAVE})
        self.assertEqual(chave, CHAVE)

    def test_recusa_chave_publica_url_errada_e_chave_ausente(self):
        with self.assertRaisesRegex(admin.ErroAdmin, 'pública'):
            self._env(f'SUPABASE_URL={URL}\nSUPABASE_SERVICE_ROLE_KEY=sb_publishable_abc\n')
        with self.assertRaisesRegex(admin.ErroAdmin, 'SUPABASE_URL'):
            self._env(f'SUPABASE_URL=https://exemplo.com\nSUPABASE_SERVICE_ROLE_KEY={CHAVE}\n')
        with self.assertRaisesRegex(admin.ErroAdmin, 'SERVICE_ROLE'):
            self._env(f'SUPABASE_URL={URL}\n')


class CodigoTests(unittest.TestCase):
    def test_codigo_no_formato_da_funcao_ativar(self):
        codigo = admin.novo_codigo()
        self.assertRegex(codigo, r'^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$')
        self.assertNotEqual(codigo, admin.novo_codigo())

    def test_normalizacao_igual_a_da_funcao_ativar(self):
        # Os mesmos casos do teste da função (supabase/functions/tests/porteiro.test.ts).
        self.assertEqual(admin.normalizar('abcd-efgh-jk0m'), 'ABCDEFGHJK0M')
        self.assertEqual(admin.normalizar(' ABCD EFGH JKOM '), 'ABCDEFGHJK0M')
        self.assertEqual(admin.normalizar('ABCD-EFGH-JKLM'), 'ABCDEFGHJK1M')
        self.assertEqual(admin.hash_do_codigo('abcd-efgh-jkom'), hashlib.sha256(b'ABCDEFGHJK0M').hexdigest())

    def test_grava_so_o_hash_e_mostra_o_codigo_uma_vez(self):
        db, falso = _db({('POST', 'codigos_ativacao'): None})
        codigo, saida, _ = _rodar(['codigo', '--rotulo', '  Ana   Souza ', '--dias', '3'], db)
        self.assertEqual(codigo, 0)
        mostrado = next(l.strip() for l in saida.splitlines() if l.startswith('    '))
        metodo, url, cabecalhos, corpo = falso.pedidos[0]
        self.assertEqual(corpo['codigo_hash'], admin.hash_do_codigo(mostrado))
        self.assertNotIn(admin.normalizar(mostrado), json.dumps(corpo))
        self.assertEqual(corpo['rotulo'], 'Ana Souza')
        dias = (datetime.fromisoformat(corpo['expira_em'])-datetime.now(timezone.utc)).total_seconds()/86400
        self.assertAlmostEqual(dias, 3, places=2)
        self.assertEqual(cabecalhos['Apikey'], CHAVE)
        self.assertNotIn('Authorization', cabecalhos)          # Chave nova: só no apikey.
        self.assertNotIn(CHAVE, saida)

    def test_validade_e_rotulo(self):
        db, _ = _db({})
        self.assertEqual(_rodar(['codigo', '--rotulo', 'Ana', '--dias', '0'], db)[0], 1)
        self.assertEqual(_rodar(['codigo', '--rotulo', ' ', '--dias', '7'], db)[0], 1)


class ComputadorTests(unittest.TestCase):
    LISTA = [{'id': 'aaaa1111-0000-0000-0000-000000000000', 'nome': 'PC-01', 'rotulo': 'Ana', 'ativo': True},
             {'id': 'bbbb2222-0000-0000-0000-000000000000', 'nome': 'PC-02', 'rotulo': None, 'ativo': True},
             {'id': 'bbbb3333-0000-0000-0000-000000000000', 'nome': 'PC-02', 'rotulo': None, 'ativo': True}]

    def test_desativa_pelo_nome_e_reativa_pelo_id(self):
        db, falso = _db({('GET', 'computadores'): self.LISTA, ('PATCH', 'computadores'): lambda c: [c]})
        self.assertEqual(_rodar(['desativar', 'pc-01'], db)[0], 0)
        metodo, url, _, corpo = falso.pedidos[-1]
        self.assertIn('id=eq.aaaa1111', url)
        self.assertEqual(corpo, {'ativo': False})
        self.assertEqual(_rodar(['reativar', 'bbbb3333'], db)[0], 0)
        self.assertEqual(falso.pedidos[-1][3], {'ativo': True})
        self.assertIn('id=eq.bbbb3333', falso.pedidos[-1][1])

    def test_nome_repetido_ou_inexistente_nao_altera_nada(self):
        db, falso = _db({('GET', 'computadores'): self.LISTA})
        codigo, _, erros = _rodar(['desativar', 'PC-02'], db)
        self.assertEqual(codigo, 1)
        self.assertIn('bbbb2222', erros)
        self.assertEqual(_rodar(['desativar', 'PC-99'], db)[0], 1)
        self.assertTrue(all(p[0] == 'GET' for p in falso.pedidos))


class ConfigTests(unittest.TestCase):
    def _definir(self, chave, valor):
        db, falso = _db({('GET', 'config'): [CONFIG], ('PATCH', 'config'): lambda c: [{**CONFIG, **c}]})
        resultado = _rodar(['config', 'definir', chave, valor], db)
        return resultado, (falso.pedidos[-1][3] if falso.pedidos[-1][0] == 'PATCH' else None)

    def test_limites_numeros_e_booleano(self):
        (codigo, saida, _), mudanca = self._definir('limite_diario_por_computador', '3,5')
        self.assertEqual((codigo, mudanca['limite_diario_por_computador']), (0, 3.5))
        self.assertIn('3,5000', saida)
        self.assertFalse(self._definir('ia_habilitada', 'nao')[1]['ia_habilitada'])
        self.assertEqual(self._definir('limite_por_minuto', '-1')[0][0], 1)

    def test_modelo_e_preco_por_etapa(self):
        (_, saida, _), mudanca = self._definir('modelo.validador', 'claude-sonnet-5-5')
        self.assertEqual(mudanca['modelos']['validador'], {'modelo': 'claude-sonnet-5-5', 'esforco': 'medium'})
        self.assertIn('não está na tabela de preços', saida)
        _, mudanca = self._definir('preco.claude-sonnet-5-5', '2,2.5,0.1,10')
        self.assertEqual(mudanca['precos']['claude-sonnet-5-5'], {'entrada': 2, 'cache_escrita': 2.5, 'cache_leitura': .1, 'saida': 10})
        self.assertEqual(self._definir('modelo.validador', 'gemini-3.8-flash')[1]['modelos']['validador']['modelo'], 'gemini-3.8-flash')
        self.assertEqual(self._definir('reserva.validador', 'gemini-3.5-flash')[1]['modelos']['validador']['reserva'], 'gemini-3.5-flash')
        self.assertEqual(self._definir('modelo.validador', 'gpt-5')[0][0], 1)
        self.assertEqual(self._definir('modelo.inexistente', 'claude-haiku-5-5')[0][0], 1)
        self.assertEqual(self._definir('esforco.validador', 'altíssimo')[0][0], 1)
        self.assertEqual(self._definir('preco.x', '1,2')[0][0], 1)
        self.assertEqual(self._definir('qualquer', '1')[0][0], 1)


class UsoTests(unittest.TestCase):
    def test_resumo_do_mes(self):
        r = {'inicio': '2026-12-01T03:00:00+00:00', 'total': 1.2345, 'chamadas': 12, 'reservas_abertas': 1,
             'por_computador': [{'nome': 'PC-01', 'rotulo': 'Ana', 'chamadas': 12, 'custo': 1.2345}],
             'por_modelo': [{'modelo': 'claude-haiku-5-5', 'chamadas': 12, 'entrada': 1000, 'saida': 300,
                             'cache_escrita': 0, 'cache_leitura': 0, 'custo': 1.2345}]}
        db, falso = _db({('POST', 'rpc/uso_do_mes'): r})
        codigo, saida, _ = _rodar(['uso', '--mes', '2026-12'], db)
        self.assertEqual(codigo, 0)
        self.assertEqual(falso.pedidos[0][3], {'p_mes': '2026-12-01'})
        self.assertIn('12 chamadas, US$ 1,2345', saida)
        self.assertIn('custo máximo reservado', saida)
        self.assertEqual(_rodar(['uso', '--mes', '2026-13'], db)[0], 1)


class ErrosTests(unittest.TestCase):
    def test_chave_recusada_e_sem_conexao_viram_mensagens(self):
        recusa = error.HTTPError(URL, 401, 'Unauthorized', {}, io.BytesIO(b'{}'))
        db, _ = _db({('GET', 'computadores'): recusa})
        codigo, _, erros = _rodar(['computadores'], db)
        self.assertEqual(codigo, 1)
        self.assertIn('recusou a chave', erros)
        db, _ = _db({('GET', 'computadores'): error.URLError('sem rede')})
        self.assertIn('Sem conexão', _rodar(['computadores'], db)[2])


if __name__ == '__main__':
    unittest.main()
