# API v1 e intercâmbio

Base local: `http://127.0.0.1:8765/api/v1`. Servidor restrito a loopback. Não há autenticação de equipe neste piloto. Mutação exige header `X-Bauen-Client: 1`; o header evita submissões simples de outras origens, mas não substitui autenticação. Não há CORS aberto. JSON para POST/PATCH, exceto arquivos multipart. IDs retornados pelo servidor são UUIDs opacos.

| Método | Rota | Resultado |
|---|---|---|
| GET | `/health` | Versão, modo e estado da configuração ODA |
| GET / POST | `/projects` | Lista / cria com `{name}` |
| GET / POST | `/catalog` | Lista / cria com `{name,color,discipline?}`. Só disciplinas em uso; sem `discipline`, usa a primeira (SDAI). Nome já usado na disciplina: 409 |
| GET | `/projects/:id/files` | Arquivos com pavimento, páginas, layers, avisos e proveniência, na ordem dos pavimentos. Cada um traz `pavimento_repeticoes` e `pavimento_intervalo` do seu pavimento (1 e `null` sem repetição) |
| POST | `/projects/:id/files` | Multipart `file`, `pavimento?`, `depois_de?`, `disciplina?`; importa PDF/DXF/DWG, um por vez. Sem `pavimento` ou `disciplina`, usa o do código do arquivo. Arquivo já no projeto (mesmo SHA-256): 409. Responde `{id,status,candidates,pavimento_tipo}`; ver [Pavimento tipo](#pavimento-tipo-v019) |
| GET | `/projects/:id/floors?file=:nome` | `{options,in_use,suggestion,disciplines,discipline}`: nomes para escolher (com o sugerido, mesmo fora dos usuais), os já usados, o lido do nome do arquivo, as disciplinas em uso e a lida do nome. Com vários `file` (a importação de várias plantas, até 100), `files` traz `{name,suggestion,discipline}` de cada um, na ordem pedida, e `options` inclui todos os sugeridos; `suggestion` e `discipline` são os do primeiro |
| PATCH | `/projects/:id/floors` | `{pavimento,repeticoes,intervalo?,nome?}`: quantas vezes um pavimento do projeto conta no prédio, de 1 a 999 (1 volta a contar uma vez), de qual a qual pavimento ele vale (`{de,ate}` ou `null`) e, com `nome`, o nome novo do pavimento. Responde `{pavimento,repeticoes,intervalo}` |
| GET | `/files/:id/pavimento-tipo` | `{pavimento_tipo}`: o pavimento tipo escrito no título da planta ou no carimbo, lido na hora, ou `null` |
| POST | `/files/:id/converted` | Multipart `file`; associa DXF a DWG aguardando conversão. Responde `{id,candidates,pavimento_tipo}` |
| GET | `/files/:id/pages/:index/drawing` | Representação visual otimizada; índice de página inicia em zero |
| GET / POST | `/files/:id/marks` | Lista / cria ocorrência manual; estado explícito pending ou confirmed |
| GET | `/files/:id/auto-sources?like=:mark_id` | Agrupa blocos/layers CAD e suas quantidades; com `like`, traz a semelhança (`score`) com o bloco dessa ocorrência |
| POST | `/files/:id/auto-count-cad` | Aplica uma prévia CAD válida; elegíveis ficam pendentes e confirmados inválidos são reabertos |
| GET | `/files/:id/pages/:index/detail` | Detalhe PDF por região de zoom |
| GET / PATCH | `/projects/:id/settings` | `{sensitivity,threshold,contador,validador,confirmador,agente_segundos,agente_usd}`: sensibilidade da busca (0,65 a 0,99), limiar de confirmação (0,65 a 1) e quem faz cada etapa do levantamento. O PATCH aceita só os campos que mudam |
| GET / POST | `/projects/:id/surveys` | Levantamentos do projeto / inicia um. Ver [Levantamento automático](#levantamento-automático-v019) |
| GET | `/projects/:id/review-queue` | Onde há ocorrências do levantamento para revisar: `[{arquivo,nome,pavimento,pagina,quantidade}]` |
| GET | `/projects/:id/templates` | Amostras guardadas no projeto; `origin` é `amostra` (do usuário) ou `legenda` (lida pelo sistema) |
| POST | `/projects/:id/templates/run` | Reaplica amostras à página; todos os candidatos ficam pendentes |
| DELETE | `/projects/:id/templates/:template_id` | Remove uma amostra sem apagar contagens |
| POST | `/files/:id/validate-nomenclature` | Prévia de validação textual; apply=true grava |
| GET / POST | `/projects/:id/nomenclature-rules` | Regras de nomenclatura do projeto |
| POST | `/files/:id/restore-marks` | Desfazer/refazer com controle de versão |
| POST | `/projects/:id/save` | Registra salvamento explícito após a fila de edições |
| GET | `/projects/:id/finalize` | Antes de Finalizar: `{nome,arquivo,plantas,confirmadas,pendentes}`; `arquivo` é o nome comum da planilha e do `.bak` |
| POST | `/projects/:id/finalize` | Registra `project.finalize` no Histórico com os totais do momento |
| POST | `/files/:id/auto-count-pdf` | Busca os símbolos iguais a uma amostra; todos ficam pendentes |
| PATCH | `/marks` | Altera lote em transação com controle de versão |
| GET | `/projects/:id/summary` | Contagens por categoria e estado |
| GET | `/projects/:id/quantities` | `{items,floors,out_of_scope}`: as mesmas contagens, as de cada pavimento (uma vez, com `repeticoes`) e quantas marcações de outras disciplinas estão guardadas |
| GET | `/projects/:id/audit` | Últimos 500 eventos, sem endpoint de edição. Cada um traz quem fez (`author`), por quê (`reason`) e a execução (`run_id`). De um levantamento vêm só os eventos `survey.*`; as ocorrências dele estão em `/surveys/:id/events` |
| GET | `/projects/:id/export.xlsx?pavimento=&andar=` | Excel com confirmados, seções por pavimento, pendências, excluídos, critérios, qualidade e histórico; RJ45 quando aplicável |
| GET | `/projects/:id/export.json?pavimento=&andar=` | Contrato versionado para integração futura |

Criar marcação: `{ "page": 0, "x": 0.25, "y": 0.60, "category_id": "SDAI-001" }`.
X/Y são relativos à página visual: canto superior esquerdo = (0,0), inferior direito = (1,1). Unidade de quantidade nesta versão é exclusivamente `un`.

Contagem automática no PDF: `{ "page":0, "category_id":"SDAI-001", "template":{"x":0.10,"y":0.20,"width":0.02,"height":0.03}, "min_score":0.92, "region":{"x":0,"y":0,"width":1,"height":1} }`. A amostra deve conter um símbolo. `region` é opcional e limita a busca a uma parte da página. Sem `min_score`, vale a sensibilidade do projeto. `with_text:true` usa a etiqueta ao lado do símbolo e `save_template:true` guarda a amostra. Todo achado fica `pending`, com `attrs.score` de 0 a 1. Novas amostras complementam as anteriores; não apagam confirmações ou exclusões. O score mede a semelhança do desenho, não a probabilidade de acerto. A busca cobre toda a página quando region não é informado: legendas exigem revisão. Ver [Busca em camadas](#busca-em-camadas-v019).

Contagem automática no DXF: `{ "category_id":"SDAI-001", "sources":[{"block":"DETECTOR","layer":"SDAI"}] }`. São opcionais `sample` (ocorrência usada como amostra), `with_text` e `min_score`. Primeiro envie esse corpo a `POST /files/:id/auto-count-cad/preview`. A resposta contém `counts`, `scores`, `eligible_ids` e `preview_token`; nada é gravado. Para aplicar, envie o mesmo corpo acrescido de `preview_token` a `/auto-count-cad`. A aplicação revalida versões, áreas, original e visibilidade, e recusa prévia ausente/alterada com 409. Os elegíveis ficam pendentes. A resposta informa `pending`, `reopened`, `excluded_preserved` e `counts`.

Piloto IA no PDF: `POST /files/{id}/pilot-labels` com `{ "page":0, "category_id":"SDAI-001", "label":"positive", "box":{"x":0.10,"y":0.20,"width":0.02,"height":0.03} }`. `label` pode ser `positive` ou `negative`; a resposta cria um recorte local auditável. `GET /projects/{id}/pilot` informa cobertura e `GET /projects/{id}/pilot/export.zip` exporta os recortes e o manifesto. O piloto não altera as ocorrências ou quantitativos. Desde a 0.19 não há tela para criar exemplos; os já salvos são exportados em Levantamento automático → Agentes e limites.

Alteração em lote:

```json
{
  "changes": [{"id": "ID_RETORNADO_PELA_API", "version": 1}],
  "updates": {"category_id": "SDAI-001", "status": "confirmed", "note": "Conferido na planta"}
}
```

Campos alteráveis: category_id, status, note. A nota aceita até 2.000 caracteres. Cada edição incrementa a versão. Em conflito HTTP 409, recarregue os registros e revise antes de reenviar. Não repita cegamente requisições de criação quando houver perda de resposta; confira o estado no servidor.

Erros comuns: 400 validação/leitura, 403 header ausente, 404 entidade inexistente, 409 duplicidade/conflito, 413 upload acima de 100 MB. Payload de erro: `{ "error": "mensagem" }`.

## Disciplinas em uso (v0.19)

`bauen/scope.py` define as disciplinas em uso, hoje só `SDAI`. Catálogo, marcas,
amostras, regras de etiqueta, contagens e exportação consideram apenas elas, mais
as ocorrências ainda sem equipamento. Criar ou reclassificar com outra disciplina
retorna 400; alterar uma marcação de disciplina fora de uso retorna 404. Os
registros continuam no banco e no backup, sem alteração. O JSON de exportação
ganha `disciplines` e `out_of_scope_marks`; o restante do contrato não mudou.

## Pavimentos (v0.19)

Cada arquivo tem `pavimento` (texto; vazio quando não definido) e `pavimento_ordem`,
número que define a sequência na tela e na exportação. `PATCH /files/:id` aceita
`{version,pavimento,depois_de?}`. Nomes conhecidos (Subsolo n, Térreo, Mezanino,
Pavimento n, Pavimento tipo, Pavimento tipo n, Cobertura) têm posição própria. Para um nome
novo, `depois_de` diz qual pavimento vem antes; vazio coloca no início. A troca entra no
histórico como `file.floor`.

`quantities.floors` é uma lista de `{pavimento,repeticoes,intervalo,files,items}` na ordem de
exibição, com os pavimentos sem nada contado. Os `items` de um pavimento contam as plantas
dele uma vez; os `items` do projeto (e `/summary`) somam cada pavimento vezes `repeticoes`.

`PATCH /projects/:id/floors` diz quantas vezes um pavimento conta (o pavimento tipo, 10 vezes)
e, com `intervalo`, de qual a qual pavimento ele vale (`{"de":1,"ate":10}`). Com intervalo, as
vezes vão de 2 até os pavimentos dele (menos, se não forem seguidos), e o pavimento passa para
o lugar do primeiro na sequência do prédio (`pavimento_ordem` do Pavimento `de`); subsolo fica
onde está. `intervalo: null` tira o intervalo e o nome conhecido volta à sua posição; sem o
campo, o intervalo fica, e com 1 vez ele sai. Vale pelo nome do pavimento, sem diferença de
maiúsculas ou acentos, e fica nas configurações do projeto (`settings.repeticoes` e
`settings.intervalos`, `{pavimento: [de, até]}`), que o backup e o `.qto` já levam. Pavimento
fora do projeto, plantas sem pavimento, número fora de 1 a 999, intervalo inválido e vezes
fora de 2 até os pavimentos do intervalo respondem 400. A troca entra no histórico como `floor.repeat`, com antes e depois.
As ocorrências não são copiadas: só os totais multiplicam.

Com `nome`, o pavimento muda de nome antes, em todas as plantas dele, e as vezes e o intervalo vão
junto (o título diz `Tipo 1` e o pavimento era `Pavimento tipo`). O nome passa pela mesma grafia
dos nomes conhecidos (`pavimento tipo 01` vira `Pavimento tipo 1`); o mesmo nome escrito de outro
jeito não muda nada. Nome vazio ou já usado por outro pavimento responde 400: para juntar dois
pavimentos, as plantas são movidas uma a uma. A troca toda vale ou nada vale, e entra no
histórico como `floor.rename`, com o nome de antes e o novo.

Nas exportações, `pavimento` limita tudo às plantas daquele pavimento; `?pavimento=`
vazio traz as plantas sem pavimento. Nome inexistente responde 404. O JSON acrescenta
`floor_filter`, `floors` (com `repeticoes` e `intervalo`) e `pavimento` em cada arquivo e
ocorrência. Com um pavimento repetido no que sai, `items` e os pontos RJ45 multiplicam,
`quantity_rule` diz isso, e cada pavimento repetido ganha uma aba própria (`Tipo 1 (1º ao
10º)`, ou `Nome (×N)` sem intervalo) com um pavimento, as repetições e o total. Na aba Por
pavimento, o repetido cujo intervalo tem tantos pavimentos quanto as vezes sai um por um
(`Pavimento 7 (Tipo 1)` até `Pavimento 10 (Tipo 1)`, cada um com as quantidades da planta); o
repetido sem intervalo, ou com menos vezes que pavimentos, fica numa seção só, e a aba ganha
Repetições, Total confirmados e Total pendentes. O JSON continua com um `floors` por pavimento
das plantas.

`andar`, junto com `pavimento`, escolhe um dos andares que o pavimento tipo atende quando o
intervalo tem tantos pavimentos quanto as vezes (`?pavimento=Pavimento tipo 1&andar=8` no tipo
do 7º ao 10º, ×4). Sai só esse andar, com a planta do tipo contada uma vez: a seção e o total
se chamam `Pavimento 8 (Tipo 1)`, não há aba do tipo nem multiplicação, e o arquivo se chama
`BAUEN-quantitativos-pavimento-8-tipo-1`. O JSON traz `floor_number: 8` (`null` sem andar) e,
no pavimento em `floors`, `andar: 8` com `repeticoes: 1` e o `intervalo` do tipo. `andar` sem
`pavimento` ou que não seja um número de até três algarismos responde 400; andar que o
pavimento não atende (fora do intervalo, com menos vezes que andares ou sem intervalo), 404.
A exportação entra no histórico com o andar.

### Pavimento tipo (v0.19)

Na importação (e ao vincular o DXF de um DWG), o título da planta e o do carimbo são lidos:
blocos de texto do PDF; TEXT, MTEXT e atributos de bloco do DXF, em todas as folhas. A resposta
traz `pavimento_tipo`, que fica também em `metadata.pavimento_tipo` do arquivo:

```json
{"pavimento": "Pavimento tipo 1", "intervalo": {"de": 7, "ate": 10}, "repeticoes": 4,
 "trecho": "PLANTA BAIXA - TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO", "onde": ["titulo", "carimbo"]}
```

Valem títulos como `PLANTA DO PAVIMENTO TIPO 1 (1º AO 10º PAVIMENTO)`, `PLANTA BAIXA - TIPO 1 DO
7° PAVIMENTO ATÉ 10° PAVIMENTO` (com hífen, travessão, dois-pontos ou só espaço, e `ATÉ O`),
`PAV. TIPO (2º AO 15º)`, `TIPO 2 (11º AO 20º PAV.)` e `PAVIMENTO TIPO - 4 PAVIMENTOS`. `onde` diz
em que lugar o texto escolhido está: `titulo`, sobre o desenho, e `carimbo`, no canto de baixo à
direita da folha (da metade da largura em diante e dos 60% da altura para baixo, na folha como
ela aparece, também girada). No DXF, que não tem folha, o canto é o da área ocupada pelos textos
de cada layout. Com títulos diferentes, vale o que diz de qual a qual pavimento: o desenho que só
diz `PAVIMENTO TIPO` e o carimbo com `DO 7° AO 10°` dão o intervalo do carimbo.

`intervalo` e `repeticoes` podem vir nulos (título sem contagem); uma lista de pavimentos não
seguidos (`2º, 4º e 6º`) traz só `repeticoes`. `7 PAVIMENTO` no singular é o 7º, não sete
andares. Não é tipo: a projeção do tipo em outra planta, remissões (`ver planta do pavimento
tipo`), o andar com planta própria (`PLANTA DO 2º PAVIMENTO TIPO BAIXO`) e itens de legenda. A
leitura é só sugestão: nada é gravado até o usuário confirmar, pelo `PATCH /files/:id` e pelo
`PATCH /projects/:id/floors`. `GET /files/:id/pavimento-tipo` lê na hora, para valer a leitura
mais nova também nas plantas importadas antes dela ou com uma leitura que não achou nada.

## Contrato de exportação 1.0

- `schema_version`: `1.0`.
- `application` e `application_version`: identificação do gerador.
- `project`: ID, nome, created UTC.
- `exported_at`: horário ISO 8601 UTC.
- `quantity_rule`: critério que restringe o resumo a confirmados.
- `items`: `external_item_id`, `discipline`, `description`, `unit`, `quantity`.
- `occurrences`: IDs, arquivo, hash, página, coordenadas, categoria, origem, blocos/layers/atributos, estados e observações. Inclui pendentes e excluídos para auditoria; o integrador não deve somá-los ao total.
- `files`: origem, hash, tipo, estado e metadados.

Não é enviado ao Orçamentos automaticamente. Uma integração posterior deve mapear códigos, validar schema/unidade, aceitar somente `items` confirmados, identificar revisão de levantamento e impedir importação duplicada. A versão atual não implementa mapeamento à base central nem endpoint externo de importação.

## Gestão e segurança do levantamento (v0.11)

| Método | Rota | Corpo / comportamento |
|---|---|---|
| GET | `/projects?include_archived=1` | Inclui arquivados; padrão retorna só ativos |
| PATCH | `/projects/:id` | `{version,name? ,archived?,confirm_name?}`; arquivar exige nome atual |
| GET | `/projects/:id/files?include_removed=1` | Inclui removidos; padrão retorna só ativos |
| GET | `/files/:id` | Metadados atuais e versão |
| PATCH | `/files/:id` | `{version,name?,removed?,confirm_name?,pavimento?,depois_de?}`; remover exige nome atual |
| GET | `/files/:id/zones` | Todas as áreas persistidas da planta |
| POST | `/files/:id/zones/preview` | `{page,name,box,zone_id?,version?}`; informa impacto e token |
| POST | `/files/:id/zones` | Mesmo corpo da prévia + `preview_token` |
| PATCH | `/files/:id/zones/:zone_id` | Corpo da prévia de edição + `preview_token` |
| DELETE | `/files/:id/zones/:zone_id` | `{version}`; não reabre marcações |
| POST | `/files/:id/auto-count-cad/preview` | `{category_id,sources,sample?,with_text?,min_score?}`; prévia obrigatória |
| GET | `/data-status` | Pasta efetiva, estado vazio, backups recentes e cópias automáticas do banco (`auto_backups`) |
| POST | `/backups` | `{}`; cria snapshot completo consistente |
| GET | `/backups/:name` | Download de backup existente |
| POST | `/data/import-preview` | `{source}`: caminho local da pasta anterior ou ZIP de backup |
| POST | `/data/import` | `{source,preview_token}`; destino obrigatoriamente vazio |
| GET | `/projects/:id/export?como=bak` | Download do projeto em `.qto` (ZIP com `projeto.json` e `files/`); com `como=bak`, o mesmo pacote como backup `.bak`, com data e hora no nome |
| POST | `/projects/import-preview` | `{source}`: caminho local do `.qto` ou do `.bak`; devolve nome, contagens, `existe` e `preview_token` |
| POST | `/projects/import` | `{source,preview_token,modo}`; `modo` = `copia` ou `substituir` quando o projeto já existe (substituir cria backup completo antes) |

`box` usa `{x,y,width,height}` normalizados, e `page` começa em zero. Salvar ou
editar área exige prévia válida e exclui ocorrências ativas cujo centro está
nela, com versão e auditoria por ocorrência. Nenhum tipo de criação/reabertura
pode contar dentro de área bloqueada. Remover área não reabre exclusões antigas.

Planta removida responde 410 nas rotas operacionais. Arquivado aceita leituras,
inclusive exportação/auditoria; mutações operacionais retornam 409. Restauração
ocorre nas rotas de gestão, com versão explícita. A edição em outra aba invalida
as versões de projetos, plantas, áreas e marcações correspondentes.

O JSON schema 1.0 recebe os campos opcionais `exclusion_zones` e `removed_files`.
`files`, `occurrences`, `items` e os totais de telecom consideram só plantas
ativas. Removidos seguem no banco/backup e no histórico, fora das quantidades.

A regra W é listada com `active=false` por padrão. A rota de regras do projeto
pode ativá-la explicitamente; uma regra persistida anteriormente é preservada.
`TM#` continua ativo. AP continua exigindo cadastro no projeto.

O aplicativo serializa as alterações de dados e backups no processo. Nas buscas,
a trava é liberada durante o cálculo e retomada para revalidar e gravar. Leitura da
imagem e detalhe do zoom não esperam o cálculo. Edições concorrentes invalidam as leituras de
texto e a medição de precisão; os achados da busca de símbolos são conciliados com elas ao
gravar. Há limite de 100 MB por upload comum;
a importação de backup usa um caminho local e verifica conteúdo, tamanho total,
caminhos e hashes. Ela não recebe arquivo multipart e não mescla dados. Os
backups são cópias locais; o programa não os envia a serviços externos. A única
saída de dados é o agente de IA do levantamento automático, desligado por padrão.


## Busca em camadas (v0.19)

`auto-count-pdf` responde `{found,pending,matches,existing_retained,suppressed,
linked_to_text,excluded_preserved,min_score,method,sample_saved,diagnostics}`.
`found` são as ocorrências novas; `matches`, tudo o que a busca achou, inclusive o
que já estava marcado. `templates/run` responde `{found,pending,processed,per_type,
skipped}`; `skipped` traz as amostras que não puderam ser comparadas e o motivo.

`diagnostics`:

| Campo | Conteúdo |
|---|---|
| `engine` | `camadas-v1` |
| `layer` | `vector` (traços), `raster` (imagem) ou `both` |
| `vector`, `raster` | Achados de cada camada |
| `signature` | Assinatura da amostra: segmentos, arcos, proporção e resumo da geometria |
| `label` | Com `with_text`: etiqueta da amostra, padrão esperado e contagem de `matched`, `conflict` e `missing` |
| `seconds`, `cached` | Duração e se o resultado veio do cache |
| `truncated`, `warnings` | Busca limitada e avisos para o usuário |
| `excluded_zones` | Achados descartados por área excluída |

Em cada ocorrência nova, `attrs` traz `score`, `engine` (`signature-v1`, `raster-v1`
ou `cad-block-v1`), `method`, `angle`, `scale`, `coverage` (parte da amostra presente
no local) e `precision` (parte do local que pertence à amostra). São medidas do
desenho, não a precisão estatística de um levantamento. Com etiqueta lida,
`nomenclature_validation.outcome` é `matched` ou `conflict`.


## Levantamento automático (v0.19)

| Método | Rota | Resultado |
|---|---|---|
| GET | `/projects/:id/surveys` | `{ativo,anteriores,paginas,pavimentos,etapas,agente}`: o que está rodando, os últimos 12, o que dá para escolher e se o agente está pronto |
| POST | `/projects/:id/surveys` | `{escopo}`; responde **202**. Um por projeto: com outro em andamento, 409 |
| GET | `/surveys/:id` | Estado, andamento de cada etapa, resumo e quantas ocorrências já foram revisadas |
| DELETE | `/surveys/:id` | Cancela. Nada é gravado |
| POST | `/surveys/:id/resume` | Continua, com as mesmas opções, um levantamento cancelado, com falha ou interrompido |
| POST | `/surveys/:id/undo` | `{manter_revisadas:true}`; desfaz a execução inteira e responde `{apagadas,restauradas,mantidas,simbolos}` |
| GET | `/surveys/:id/events?before=` | O que aconteceu com cada ocorrência, em páginas de 200; `before` é o último `id` recebido |

`escopo` é `{"tipo":"planta","arquivo":ID,"pagina":0}`, `{"tipo":"pavimento","pavimento":"Térreo"}`
ou `{"tipo":"projeto"}`. Limiar, sensibilidade e quem faz cada etapa vêm das configurações
do projeto no momento do início e ficam guardados em `opcoes`.

`estado`: `queued`, `running`, `completed`, `cancelled`, `failed`, `interrupted` (o programa
fechou no meio) ou `undone`. Enquanto roda, `andamento` traz `progresso` (0 a 100), `rotulo` e
`etapas`, com estado, progresso, itens e aviso de cada uma. Só o fim grava, em uma transação.

`resumo` traz `total`, `pavimentos` e `plantas`, cada um com `confirmados`, `revisar`,
`rejeitados`, `ja_marcados` (o ponto já tinha sido decidido) e `mudou` (o usuário mexeu nele
durante a execução). `diferenca` compara com o levantamento anterior da mesma planta, por
equipamento. `sem_catalogo` lista o que a legenda tem e o catálogo não; `etapas`, quem
executou cada uma, a duração, o aviso e, com agente, o custo e a comparação com as regras.

### Contrato das etapas

`contar(planta, biblioteca, opcoes) → [candidato]`, `validar(candidatos, contexto) → [parecer]`,
`confirmar(pareceres, politica) → [decisao]`. Tudo é JSON com `versao: 1`; campo ausente,
sobrando ou de outro tipo é recusado. A definição completa está em `bauen/survey/contracts.py`.

| Registro | Campos próprios |
|---|---|
| `candidato` | `id`, `planta`, `pagina`, `pavimento`, `equipamento`, `x`, `y`, `metodo` (`bloco-cad`, `vetor`, `imagem`, `texto`), `simbolo`, `medidas`, `etiqueta`, `marcacao` |
| `parecer` | `candidato`, `resultado` (`valido`, `suspeito`, `rejeitado`), `regras` |
| `decisao` | `candidato`, `acao` (`confirmar`, `revisar`, `rejeitar`) |

Os três têm também `motivo`, `confianca` (0 a 1), `origem` (`regra` ou `agente NOME`) e
`versao_do_agente`. Inspetor e Aprovador respondem uma vez por candidato.
Nos dados, eles usam as chaves `validador` e `confirmador`.

Códigos em `regras`: `ja-marcado`, `excluido-antes`, `sobreposto`, `repetido`, `mesmo-lugar`,
`nao-encontrado`, `simbolo-incompativel`, `fora-da-planta`, `sem-simbolo`, `so-referencia`,
`outro-tamanho`, `outro-tom`, `etiqueta`, `quantidade`, `sem-avisador`, `agente` e
`sem-objecao`.

Na ocorrência, `attrs.survey` guarda `run`, `metodo`, `fonte`, `resultado`, `acao`, `motivo`,
`regras`, `confianca`, `origem`, `versao_do_agente` e `chave`. A exportação JSON leva esses
campos em `occurrences`, sem mudar o restante do contrato 1.0.


## Símbolo + texto v0.12.1

`POST /files/:id/symbol-text/preview` aceita `{page, pattern?, color:"magenta"|"gray", region?}`.
Lê a regra ativa de `pattern`, como `TM#`, cadastrada em `nomenclature-rules` com o
equipamento que ela representa. Sem `pattern`, usa as regras RJ45. Resposta: `preview_token`, `counts`, `by_code`,
`labels`, `unlabeled_symbols`, `warnings` e `diagnostics`. Não grava marcações.
Cada entrada de `by_code` separa posições e RJ45; inclui casos existentes e
ambíguos para que o revisor entenda o escopo, antes da aplicação.

`POST /files/:id/symbol-text/apply` aceita `{preview_token, include_text_only:true}`.
Grava novos pontos como pendentes, pode complementar evidências compatíveis de
pontos anteriores e preserva descartes/categorias incompatíveis. Ambiguidades não
são gravadas. O token em memória é único por prévia, expira em 15 minutos e não
sobrevive à reinicialização. Mudanças de arquivo, regras, marcas ou áreas exigem
nova prévia (409). Reutilização após aplicar exige nova análise.

O JSON de exportação acrescenta `telecom_by_code`: código, posições confirmadas e
pendentes e seus respectivos RJ45. `telecom_nomenclature` conserva o contrato
anterior. A aba Excel Pontos RJ45 traz a mesma discriminação por código.


## Tarefas de análise (v0.13)

`POST /tasks` recebe `{path, body}` e responde **202** com `id`, `status`, `progress`
e `stage`. `path` é relativo à API, com uma destas rotas autorizadas:

- `/files/:id/auto-count-pdf`
- `/projects/:id/templates/run`
- `/files/:id/validate-nomenclature`
- `/files/:id/symbol-text/preview`

O `body` é o corpo normal da rota. Não é permitido enviar tarefas arbitrárias,
importações de arquivo ou aplicação de prévia por esse caminho. Endpoints diretos
continuam compatíveis e síncronos. A interface usa tarefas para as buscas.

`GET /tasks/:id` acompanha a execução: `queued`, `running`, `completed`, `failed`
ou `cancelled`. Com `?after=N`, a resposta traz os achados provisórios da busca em
`partial` (`[[x,y,score],…]`) quando `partial_version` passou de N; comece com 0 e
envie a última versão recebida. Achados provisórios não estão gravados. Ao terminar, `result` contém o JSON da rota original e `http_status`
seu status HTTP. `progress` é monotônico, baseado em etapas; não estima duração.

`DELETE /tasks/:id` exige o header de cliente. Na fila, cancela imediatamente.
Durante cálculo, solicita cancelamento cooperativo no próximo checkpoint. Quando
começa a transação final, ela conclui atomicamente; cancelar depois disso não desfaz
resultados já gravados. Falha por edição concorrente conserva os dados e retorna
`http_status:409`. Uma nova busca exige ação explícita do usuário.

Há um trabalhador de análise por processo e no máximo quatro tarefas ativas,
incluindo a que está rodando (excesso: 429). Resultados terminados expiram em até
30 minutos e são limitados a 16. Tarefas e tokens de prévia ficam em memória;
reiniciar o servidor os elimina. Um ID inexistente responde 404, sem reenviar nada.
O token de símbolo + texto continua expirando em 15 minutos a partir da prévia.

## Bancada integrada de qualidade (v0.13.1)

| Método | Rota | Comportamento |
|---|---|---|
| GET | `/projects/:id/quality` | PDFs ativos, gabaritos locais, contagens e avaliações do projeto |
| POST | `/projects/:id/quality/ground-truth` | Congela `{name,reviewer,complete:true,allow_reviewed_auto:false,scopes:[{file_id,page,category_id}]}` |
| POST | `/projects/:id/quality/import` | Valida e importa `{name,ground_truth}`; arquivo idêntico já guardado retorna 409 |
| GET | `/projects/:id/quality/ground-truth/:reference.json` | JSON congelado, com verificação de integridade |
| POST | `/projects/:id/quality/evaluate` | Calcula e persiste uma avaliação; aceita execução por tarefa |
| GET | `/projects/:id/quality/runs/:run.json` | Gabarito, previsões e relatório reproduzível |
| GET | `/projects/:id/quality/runs/:run.xlsx` | Resumo, resultados por escopo e IDs de FP/omissões |

Avaliar recebe `{name,ground_truth_id,prediction_stage:"raw"|"reviewed",
independent:true,sources:["pdf-auto","pdf-text"],tolerance_pt:6}`. O padrão das
origens inclui as duas, mas `prediction_stage` e a declaração de independência
são obrigatórios. `page` começa em zero. Escopos são páginas e categorias completas.

Sem referência, com página/arquivo incompatível, dimensões distintas ou dados
inválidos: 400/404. O mesmo projeto de origem do gabarito, previsões já revisadas
no modo bruto, alterações concorrentes e falha de integridade retornam 409.
Projetos arquivados continuam protegidos contra mutações. Plantas removidas não
participam das previsões. A avaliação não cria ou altera marcações.

As taxas somam TP/FP/FN antes de calcular precisão, recall e F1. Denominadores
vazios são `null`. Predições fora dos escopos e de origens não selecionadas não
são pontuadas; o relatório identifica os candidatos ignorados. Métricas posicionais
não validam automaticamente quantidade de RJ45 ou a montagem de um dispositivo.

`POST /tasks` aceita também `path:"/projects/:id/quality/evaluate"`. O resultado
é persistido antes de a tarefa concluir. Mesmo que o acompanhamento em memória
expire, a avaliação permanece na lista e no backup. Cancelar durante o cálculo
impede inserir um resultado parcial. As entradas do snapshot não mudam após
editar o projeto. O JSON exportado pode ser reavaliado pela função `evaluate`.
