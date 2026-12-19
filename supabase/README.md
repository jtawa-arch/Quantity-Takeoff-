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
| Função `ia` | [functions/ia/](functions/ia/index.ts) | Confere o token e os limites, chama a IA (Gemini grátis; o Claude continua possível) e registra o uso |
| Script `admin` | [../scripts/admin.py](../scripts/admin.py) | Gera códigos, lista e desativa computadores, mostra o uso do mês e altera limites e modelos |

### Função `ia`

Pedido: `POST https://ezrseogtydtjxfawtvxw.supabase.co/functions/v1/ia`, com `Authorization: Bearer <token do computador>`.

| `etapa` | O que faz |
|---|---|
| `status` | Devolve o computador, o gasto do dia e do mês e os limites. Não chama a IA |
| `validador` | Parecer sobre até 20 candidatos por chamada, com o modelo da etapa na tabela `config` (de início, `gemini-3.5-flash-lite`, com `gemini-3.6-flash` de reserva) |
| `validador_revisao` | Igual ao `validador`, com o modelo de revisão (de início, `gemini-3.6-flash`, com `gemini-3.5-flash-lite` de reserva), para os suspeitos e os de confiança baixa |
| `legenda` | Leitor de legenda: diz qual equipamento do catálogo é cada linha da legenda que as regras do app não ligaram (até 30 por chamada; `gemini-3.5-flash-lite`, com `gemini-3.6-flash` de reserva; trocado com `admin.py config definir` porque o 3.6-flash passava de 60 s) |
| `coerencia` | Responde 501 por enquanto. Entra na etapa 8 |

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
`situacao` atualizada. Se uma resposta da IA vier fora do formato, os candidatos afetados voltam como `suspeito`.

Corpo da `legenda` (uma chamada por planta, só com as linhas que as regras não reconheceram):

```json
{ "etapa": "legenda", "versao_app": "0.19.0",
  "equipamentos": { "SDAI-001": "Detector de fumaça" },
  "itens": [ { "texto": "DET. ÓPTICO ENDEREÇÁVEL", "imagem": "<PNG em base64 do símbolo>" } ] }
```

A resposta traz `itens` (`item`, `equipamento` = código da lista ou `nenhum`, `confianca` de 0 a 100 e `motivo`).
O que vier fora do formato volta como `nenhum`. O app só usa as ligações com confiança de 80 ou mais.

Erros têm `erro` e `mensagem` em português, prontos para a tela:

| HTTP | `erro` | Quando |
|---|---|---|
| 401 | `nao_ativado` | Sem token ou com token desconhecido |
| 403 | `desativado` | O admin desativou este computador. O app segue sem IA |
| 429 | `limite_diario`, `limite_mensal`, `muitas_chamadas` | Algum limite foi atingido |
| 503 | `ia_desligada`, `sem_chave` | IA desligada na `config`, ou falta a chave do fornecedor nos secrets |
| 502 | `falha_servico`, `servico_ocupado` | A IA não respondeu, ou a cota grátis acabou por agora. Os candidatos ficam pendentes |

### IA grátis: Gemini

A IA usa o plano grátis do Gemini (Google AI Studio), sem cobrança. Cada etapa tem um modelo principal e um
reserva (campo `reserva` em `config.modelos`). No plano grátis os modelos ficam sobrecarregados (503) ou sem cota
(429) com frequência, e a cota diária é contada por modelo: nesses casos a função tenta o reserva na mesma chamada.
O reserva só é usado se não for mais caro que o principal. Três cuidados:

- **Não ative o faturamento** no projeto do Google. Sem faturamento, o Google não tem como cobrar: quando a cota
  grátis acaba, a função responde `servico_ocupado` e os candidatos ficam pendentes até a cota voltar.
- **No plano grátis, o Google pode usar o que é enviado para melhorar os produtos dele.** Vão os recortes pequenos
  em volta dos candidatos e da legenda, os textos próximos e os nomes dos equipamentos. A prancha inteira, o nome do
  projeto e os nomes dos arquivos não vão.
- As cotas grátis mudam sem aviso. Se um modelo deixar de ser grátis, troque-o com o admin
  (`config definir modelo.validador ...`).

Para voltar ao Claude, pago, cadastre o secret `ANTHROPIC_API_KEY` e troque o modelo da etapa para um `claude-…`.

### Limites de custo

Antes de cada chamada, a função reserva o pior custo possível: toda a entrada a preço de gravação no cache e toda a
saída. Os limites somam as reservas em aberto. Assim, chamadas simultâneas de vários computadores não passam do limite.
Quando a resposta chega, a reserva vira o custo real. Com o Gemini grátis, o preço na tabela é zero; ficam valendo as chamadas por minuto. Se a conexão cair sem resposta, a reserva fica valendo como custo,
porque não dá para saber se houve cobrança. Os limites zeram à meia-noite e no dia 1º, no horário de Brasília.

Valores iniciais da migração: US$ 20 por mês somando todos os computadores, US$ 2 por dia por computador e 30
chamadas por minuto por computador. Em uso desde 19/12/2026: **US$ 0 por mês e US$ 0 por dia**, para nenhum usuário
gerar custo, e 30 chamadas por minuto. Com o limite em zero, só passam modelos com preço zero na tabela; um modelo
pago, ou fora da tabela (que conta pelo maior preço), é recusado antes de chamar a IA, e o app faz a etapa por regras.
Não ponha as chamadas por minuto em zero: isso recusa toda chamada. Num servidor montado do zero, repita:
`admin.py config definir limite_diario_por_computador 0` e `admin.py config definir limite_custo_mensal_total 0`.

## Publicar (uma vez, e depois a cada mudança)

Pré-requisitos já prontos nesta máquina: Supabase CLI instalado e com login feito.

1. **Chave grátis do Gemini.** Em aistudio.google.com, entre com uma conta Google, abra **Get API key** e crie uma
   chave em um projeto **sem faturamento**. Cadastre a chave digitando no seu terminal, nunca no chat:
   ```
   supabase secrets set GEMINI_API_KEY=sua-chave --project-ref ezrseogtydtjxfawtvxw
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
python scripts/admin.py config definir modelo.validador gemini-3.5-flash-lite
python scripts/admin.py config definir ia_habilitada nao        # desliga a IA para todos
```

## Testes

```
node --test supabase/functions/tests/porteiro.test.ts        # funções, com banco e modelos simulados
python -m unittest tests.test_admin                          # script admin, com o Supabase simulado
npm install --no-save @electric-sql/pglite && node supabase/tests/migracao.test.mjs   # SQL num Postgres em memória
```

Nenhum desses testes usa a rede nem gasta nada. A função `ia` ainda não foi testada com o Gemini de verdade.
Esse teste é o primeiro passo depois de publicar.
