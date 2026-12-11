# Validação da versão consolidada 0.13.1 — 27/11/2026

## Testes executados

- Suíte Python com o acervo instalado: 111 testes, 109 aprovados e 2 ignorados
  pela ausência do PDF Lorena já ausente nas versões anteriores.
- Sem o complemento de acervo: 111 testes, 104 aprovados e 7 ignorados (cinco
  dependem do acervo opcional, além dos dois Lorena).
- JavaScript: `test_modules.mjs`, `test_viewport.js` e `test_markers.js` aprovados.
  O teste de módulos usa DOM simulado e inclui abertura da bancada e do formulário
  de gabarito. Não representa teste visual em navegador.
- Quatorze testes novos de qualidade verificam snapshots imutáveis, acertos/FP/FN,
  duplicatas, omissões, escopo vazio, dados inválidos, independência entre projetos,
  classificação de resultado revisado, importação, integridade, Excel/JSON,
  fórmulas no Excel, auditoria, originais removidos, projeto arquivado,
  tarefa/cancelamento, migração e persistência no backup/restauração.

## Objetivos da 0.12 funcionando com a execução da 0.13

`scripts/verificar_consolidacao.py` gera três páginas sintéticas e define quatro
posições por página antes de chamar o motor. As orientações são 0°, 90°, 180° e
270°; o agrupamento/direção dos caminhos PDF varia e há símbolos distratores.
A referência é criada por dados do gerador, com autoria explicitamente sintética,
em um projeto. O motor roda por tarefas em outro projeto com o mesmo PDF.

| Caso sintético | Esperados | Acertos | Falsos positivos | Omissões |
|---|---:|---:|---:|---:|
| Página 1 | 4 | 4 | 0 | 0 |
| Página 2 | 4 | 4 | 0 | 0 |
| Página 3 | 4 | 4 | 0 | 0 |
| Total | 12 | 12 | 0 | 0 |

O resultado está em `benchmarks/consolidacao_v0.13.1.json`. São testes de software,
sem alegação de taxa de precisão no acervo real. O cálculo de métricas também foi
verificado com erros propositais: 2 TP, 2 FP, 1 FN, precisão 50% e recall 66,7%,
para assegurar que a bancada não produz somente casos perfeitos.

## Regressão no HSBC

Leitura local real por tarefa, prévia sem gravação, aplicação e exportação
preservaram os valores da 0.12.1 e 0.13.0:

- 92 rótulos candidatos: 86 com símbolo, 5 somente texto e 1 ambíguo.
- 67 TM1, 20 TM2 e 5 TM3 na prévia.
- 91 posições pendentes e 121 RJ45 pendentes após aplicar, sem confirmação automática.
- 43 contornos sem código informados, sem convertê-los em equipamentos.
- O detalhe do zoom carregou em 0,226 s durante o OCR nesta execução.

Resultados detalhados e etapas: `docs/VALIDACAO_v0.13.1_HSBC.json`.
Os números do HSBC são contagens de candidatos e regressão de comportamento.
O caso ainda não tem um gabarito humano completo para medir precisão/recall.

## Referência humana e limites

O usuário respondeu que tem um levantamento conferido e vai indicá-lo. Até o
fechamento desta versão, a identificação do arquivo e os escopos completos ainda
não foram fornecidos. As ferramentas para registrar e avaliar essa referência
estão implementadas; a medição de campo aguarda esse material. Um total isolado
não permite separar falsos positivos e omissões: são necessárias as posições.

Não houve novo ajuste de limiares, substituição do OCR ou treinamento de IA.
O algoritmo geométrico com rotação já fazia parte da base anterior e foi preservado.
A 0.13.1 reúne o fluxo de medição e a manutenção/desempenho da 0.13.

Não foram executados testes visuais no navegador, BAT nativo Windows ou Python
3.14 nesta sessão. A verificação foi feita em Python 3.12, por API e testes
isolados de módulos. As funções e dependências da instalação anterior foram
preservadas; a migração aditiva cria um backup antes de acrescentar as tabelas.
