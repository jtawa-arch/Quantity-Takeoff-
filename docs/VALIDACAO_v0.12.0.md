# Validação da v0.12.0 — 26/11/2026

Ambiente: Linux, Python 3.12.14, requisitos do aplicativo, Chromium headless com
Playwright e servidores Flask/Waitress reais em bases temporárias.

## Suíte Python

`python -m unittest discover -s tests -p 'test_*.py' -v`

**84 executados: 82 passaram, 2 ignorados** por ausência do PDF Lorena, conforme
os testes anteriores. Os testes de referências ICDA incluídas foram executados.

11 novos testes cobrem rotações contínuas, escala, direção invertida, agrupamento
dos paths, retângulo versus linhas, diâmetros e conexões, traços internos extras,
preenchimento, fechamento implícito, invisibilidade, limites de busca, parâmetros
inválidos, rotação da página, transferência de modelos e o recorte real anotado.
As verificações anteriores de histórico, nomenclatura, fusão, exclusões, CAD,
exportação, backup e restauração continuam passando.

## Navegador

- `test_engine_ui.js`: criação de projeto, upload, escolha da categoria e arraste
  da amostra pela interface; 8 ocorrências, sendo 2 confirmadas e 6 variações
  pendentes; um distrator semelhante suprimido por contexto. Atributos de rotação
  e motor presentes no banco, recarregamento e exportação JSON v0.12.0.
- `test_management_ui.js`: reconhecimento PDF, desenho/prévia de exclusão e
  persistência, renomear/remover/restaurar planta, arquivar/restaurar projeto,
  regra W, backup baixado/restaurado em outra base, prévia/inspeção CAD e tela
  estreita com fonte maior. Sem erros de navegador/HTTP.
- `test_review_ui.js`: ações individuais/em lote, seleção, filtros, paginação,
  localização no canvas, dimensões, teclado, persistência, temas e cinco larguras.
- `test_markers.js`: 1.800 pendentes, prioridade dos selecionados, área visível e
  aviso de densidade.
- `test_viewport.js`: descarte de respostas antigas, alinhamento e limpeza de URLs.

## Evidência e limites

A comparação bruta antes/depois é detalhada em [MOTOR_v0.12.0.md](MOTOR_v0.12.0.md).
O recorte real foi inspecionado pelo assistente e exige revisão de uma pessoa
para uso como gabarito operacional. Não há gabaritos humanos de páginas inteiras
nem teste externo reservado. Os números não estimam precisão em outras plantas.

Não foi executado o BAT em Windows, nem Python 3.14. O instalador permanece com
Python 3.12 de 64 bits. Os requisitos e os originais do acervo foram preservados.
