# Bancada inicial de precisão

A contagem de candidatos não mede acerto. Esta ferramenta compara posições
detectadas com um gabarito independente, completo e revisado por uma pessoa.
Ela não treina IA nem modifica o banco, as plantas ou os quantitativos.

## Preparar um gabarito real

1. Faça o levantamento manual de uma categoria em uma página inteira. Exclua
   legendas e detalhes; inclua **todos** os dispositivos reais dessa categoria.
   Confira também omissões.
2. Termine as pendências e confirme as marcações corretas. Exporte o JSON.
3. Obtenha o `id` do arquivo em `files` e `category_id` em `occurrences` do JSON.
4. Crie o gabarito. A página do comando começa em **1**; nos JSONs começa em **0**.

```bat
.venv\Scripts\python.exe scripts\avaliar_precisao.py gabarito manual.json --escopo ID_DO_ARQUIVO:1:SDAI-001 --revisor "Dimi" --confirmar-completo --saida gabarito.json
```

Repita `--escopo ID:PAGINA:CATEGORIA` para outras páginas/categorias. A categoria
deve usar o mesmo código no teste posterior. Escopo com zero dispositivos é
válido, desde que tenha sido conferido por inteiro.

O comando exige revisor e declaração de completude. Recusa pendências e, por
padrão, confirmações de origem automática. Se um levantamento misto foi
verificado **individualmente e por inteiro**, pode usar a opção explícita
`--permitir-automaticos-revisados`. Não use a saída do motor como verdade para
avaliar o próprio motor. Separe pranchas usadas para ajustar o motor das usadas
para medir seu resultado final.

O sistema registra a declaração do revisor; não verifica que a revisão humana
aconteceu. Uma ocorrência confirmada não prova que a página está completa.
Guarde o gabarito congelado junto ao original e sua revisão.

## Avaliar uma versão

Em outro projeto, importe **o mesmo PDF** e rode o reconhecimento da categoria.
Exporte o JSON antes de corrigir os resultados, preservando candidatos pendentes
e falsos positivos. Compare:

```bat
.venv\Scripts\python.exe scripts\avaliar_precisao.py avaliar gabarito.json previsoes.json --tolerancia-pt 6 --saida resultado.json
```

IDs de arquivo/projeto podem mudar entre instalações. O SHA-256 do PDF deve
ser idêntico, assim como página, dimensões e código da categoria. Falta de arquivo
ou dimensão diferente causa erro; ausência de candidatos numa categoria anotada
conta como omissão. Categorias/páginas não anotadas ficam fora da avaliação e o
relatório informa quantas previsões foram ignoradas por isso.

O padrão avalia `source=pdf-auto`, incluindo confirmados e pendentes, ignorando
excluídos. Para avaliar também nomenclatura, informe `--origens pdf-auto,pdf-text`.
Para marcação manual, use `--origens manual`. Se excluir falsos positivos antes
da exportação, a métrica avalia o resultado já revisado, não o motor bruto.
Compare versões com os mesmos critérios.

## Interpretar o relatório

| Campo | Significado |
|---|---|
| `candidate_metrics` | Todos os candidatos ativos das origens escolhidas |
| `confirmed_only_metrics` | Apenas os candidatos já confirmados |
| `tp` | Acertos de categoria e posição dentro da tolerância |
| `fp` | Previsões sem correspondência; duplicata também é falso positivo |
| `fn` | Dispositivos do gabarito que não foram encontrados |
| `precision` | TP / (TP + FP) |
| `recall` | TP / (TP + FN) |
| `f1` | 2TP / (2TP + FP + FN) |
| `scopes` | Métricas e IDs dos acertos, falsos positivos e omissões por escopo |

A correspondência usa distância em **pontos PDF**, considerando largura e altura,
e associação um a um com cardinalidade máxima. Um candidato nunca cobre dois
equipamentos; uma duplicata nunca cria dois acertos. O desempate é determinístico,
mas não promete a menor distância total entre todos os pareamentos possíveis.
Reduza a tolerância quando os dispositivos estiverem muito próximos. Não há
detecção automática de áreas de legenda: a anotação da página deve excluí-las
para que candidatos de legenda sejam contabilizados como FP.

Métricas sem denominador são `null`, nunca 100% por falta de exemplos. Os totais
somam TP, FP e FN antes de calcular as taxas. Gabaritos pequenos ou de uma única
disciplina não representam o acervo inteiro.

Há testes sintéticos do cálculo, incluindo duplicatas, ambiguidade, omissões,
escopo vazio e arquivo incompatível. **Nenhum gabarito real certificado por uma pessoa acompanha
esta entrega.** Os 32 PDFs do acervo e recortes do Piloto IA continuam sendo
referências sem rótulos completos.


## Comparação inicial do motor v0.12

`python scripts/comparar_motor.py --saida resultado-novo.json` reproduz um caso
sintético e um recorte ICDA anotado por inspeção visual do assistente. Os escopos
ficam em `benchmarks/`. Sem a planta ICDA na pasta, esse caso é pulado com um aviso. Com
`--motor-root`, o mesmo roteiro roda em uma versão anterior, para comparação. Essa execução usa correspondência um a um em pontos PDF,
mas não declara um gabarito humano completo nem uma taxa de acerto em campo.
Resultados e limites estão em [MOTOR_v0.12.0.md](MOTOR_v0.12.0.md).

## Acesso pela interface na 0.13.1

O fluxo completo está em **Ferramentas → Precisão → Medir com um gabarito**. A interface
chama o mesmo avaliador, guarda gabaritos e snapshots no banco e permite exportar
Excel/JSON, reaproveitar referências entre projetos e localizar erros na planta.
Veja [PRECISAO_NA_INTERFACE.md](PRECISAO_NA_INTERFACE.md).

`python scripts/verificar_consolidacao.py` verifica três páginas **sintéticas**
com quatro orientações cada, usando busca e avaliação por tarefas. Os centros
esperados vêm do gerador antes de chamar o detector. Não é uma medição sobre
pranchas conferidas por uma pessoa. O levantamento real informado pelo usuário
ainda precisa ser identificado para compor a referência de campo.
