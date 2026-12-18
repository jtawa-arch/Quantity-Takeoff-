# Servidor do Quantity Takeoff (Supabase)

O Supabase tem dois papéis aqui: ser o porteiro da IA e guardar os arquivos de atualização. Todo o resto roda no
computador de cada colaborador. Nenhum dado de projeto, planta ou recorte fica guardado no servidor.

Projeto: `ezrseogtydtjxfawtvxw` (`https://ezrseogtydtjxfawtvxw.supabase.co`).

## O que existe

| Peça | Arquivo | Para que serve |
|---|---|---|
| 4 tabelas | [migrations/20261218120000_porteiro_ia.sql](migrations/20261218120000_porteiro_ia.sql) | `computadores`, `codigos_ativacao`, `uso_ia` e `config`. Têm RLS ligado e nenhuma policy, então a chave pública não lê nem grava nada |
| Bucket `atualizacoes` | mesma migração | Público, só leitura. Guarda os instaladores e o `latest.json` (etapa 9) |
| Função `ativar` | [functions/ativar/](functions/ativar/index.ts) | Troca o código de ativação por um token do computador. O token é devolvido uma vez, e o banco guarda só o hash dele |
| Função `ia` | [functions/ia/](functions/ia/index.ts) | Confere o token e os limites, reserva o custo, chama o Claude e registra o gasto real |
| Script `admin` | [../scripts/admin.py](../scripts/admin.py) | Gera códigos, lista e desativa computadores, mostra o uso do mês e altera limites e modelos |

### Função `ia`

Pedido: `POST https://ezrseogtydtjxfawtvxw.supabase.co/functions/v1/ia`, com `Authorization: Bearer <token do computador>`.

| `etapa` | O que faz |
|---|---|
| `status` | Devolve o computador, o gasto do dia e do mês e os limites. Não chama o Claude nem gasta nada |
| `validador` | Parecer sobre até 20 candidatos por chamada, com o modelo da etapa na tabela `config` (de início, Haiku 5.5) |
| `validador_revisao` | Igual ao `validador`, com o modelo de revisão (de início, Sonnet 5.5), para os suspeitos e os de confiança baixa |
| `legenda`, `coerencia` | Respondem 501 por enquanto. Entram nas etapas 6 e 8 |

Corpo do `validador`:

```json
{ "etapa": "validador", "versao_app": "0.19.0",
  "equipamentos": { "SDAI-001": "Detector de fumaça" },
  "referencias": [ { "texto": "Símbolo de referência de SDAI-001", "imagem": "<PNG em base64>" } ],
  "candidatos":  [ { "texto": "Equipamento atribuído: SDAI-001\nEtiqueta ao lado: DF-12", "imagem": "<PNG em base64 ou null>" } ] }
```

O app manda só esses dados. As instruções, o formato da resposta e o modelo ficam no servidor. Assim, quem tiver um
token não consegue usar a função para outra coisa. A resposta traz `pareceres` (`candidato`, `equipamento`,
`resultado` = `valido` | `suspeito` | `rejeitado`, `confianca` de 0 a 100 e `motivo`), o `uso` com tokens e custo e a
`situacao` atualizada. Se uma resposta do Claude vier fora do formato, os candidatos afetados voltam como `suspeito`.

Erros têm `erro` e `mensagem` em português, prontos para a tela:

| HTTP | `erro` | Quando |
|---|---|---|
| 401 | `nao_ativado` | Sem token ou com token desconhecido |
| 403 | `desativado` | O admin desativou este computador. O app segue sem IA |
| 429 | `limite_diario`, `limite_mensal`, `muitas_chamadas` | Algum limite foi atingido |
| 503 | `ia_desligada`, `sem_chave` | IA desligada na `config`, ou falta o secret da Anthropic |
| 502 | `falha_servico`, `servico_ocupado` | O Claude não respondeu. Os candidatos ficam pendentes |

### Limites de custo

Antes de cada chamada, a função reserva o pior custo possível: toda a entrada a preço de gravação no cache e toda a
saída. Os limites somam as reservas em aberto. Assim, chamadas simultâneas de vários computadores não passam do limite.
Quando a resposta chega, a reserva vira o custo real. Se a conexão cair sem resposta, a reserva fica valendo como custo,
porque não dá para saber se houve cobrança. Os limites zeram à meia-noite e no dia 1º, no horário de Brasília.

Valores iniciais (mude com o admin): US$ 20 por mês somando todos os computadores, US$ 2 por dia por computador e 30
chamadas por minuto por computador.

## Publicar (uma vez, e depois a cada mudança)

Pré-requisitos já prontos nesta máquina: Supabase CLI instalado e com login feito.

1. **Chave da Anthropic.** Em console.anthropic.com, crie uma chave só para este app e defina um limite de gasto
   mensal na própria Console, como segunda proteção. Cadastre a chave digitando no seu terminal, nunca no chat:
   ```
   supabase secrets set ANTHROPIC_API_KEY=sua-chave --project-ref ezrseogtydtjxfawtvxw
   ```
2. **Banco** (pede a senha do banco, em Project Settings → Database):
   ```
   supabase db push --remote=ezrseogtydtjxfawtvxw
   ```
3. **Funções:**
   ```
   supabase functions deploy ativar ia --project-ref ezrseogtydtjxfawtvxw --use-api
   ```
4. **`.env` do admin**, na raiz do projeto (o arquivo já está no `.gitignore`):
   ```
   SUPABASE_URL=https://ezrseogtydtjxfawtvxw.supabase.co
   SUPABASE_SERVICE_ROLE_KEY=sb_secret_...   (Project Settings → API Keys → secret key)
   ```

## Uso do admin

```
python scripts/admin.py codigo --rotulo "Ana Souza"          # código de uso único, válido por 7 dias
python scripts/admin.py computadores
python scripts/admin.py desativar PC-ANA                       # a IA para de responder na hora
python scripts/admin.py uso                                    # gasto do mês por computador e por modelo
python scripts/admin.py config
python scripts/admin.py config definir limite_custo_mensal_total 50
python scripts/admin.py config definir modelo.validador claude-haiku-5-5
python scripts/admin.py config definir ia_habilitada nao        # desliga a IA para todos
```

## Testes

```
node --test supabase/functions/tests/porteiro.test.ts        # funções, com banco e Claude simulados
python -m unittest tests.test_admin                          # script admin, com o Supabase simulado
npm install --no-save @electric-sql/pglite && node supabase/tests/migracao.test.mjs   # SQL num Postgres em memória
```

Nenhum desses testes usa a rede nem gasta nada. A função `ia` ainda não foi testada com o Claude de verdade.
Esse teste é o primeiro passo depois de publicar.
