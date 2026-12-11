# Validação v0.12.1 — 26/11/2026

Ambiente Linux, Python 3.12.14, RapidOCR 3.10.0 / ONNX Runtime 1.23.2, Chromium
headless/Playwright e servidores Flask/Waitress reais em bases temporárias.

- Suíte Python: **90 executados, 88 passaram e 2 ignorados**, por falta do PDF
  Lorena já referenciado nas versões anteriores.
- Seis testes novos de integração cobrem prévia sem gravação, família inteira,
  posições versus RJ45, exportação por código, repetição sem duplicar, preservação
  de descartes e categoria incompatível, alterações após prévia, original alterado,
  áreas excluídas, ambiguidades e opção de omitir os encontrados só por texto.
- `test_symbol_text_ui.js`: OCR real no caso sintético e no PDF HSBC recebido;
  acesso pelo diálogo, prévia, inspeção no canvas, aplicação pendente, recarregamento
  e exportação. A rota direta para posições TELECOM e retorno à busca por amostra
  também foram exercitados no caso sintético. Nenhum erro de navegador/HTTP.
- `test_management_ui.js`: busca PDF, exclusões, gestão de projetos/plantas,
  backup/restauração, regras W, prévia CAD e tela estreita passaram.
- `test_engine_ui.js`: comparação geométrica da v0.12, estados, persistência e
  exportação passaram com versão atualizada.
- `test_review_ui.js`, `test_markers.js` e `test_viewport.js`: revisão em cinco
  larguras, seleção, teclado, temas, renderização densa e zoom passaram.

Veja [a medição do caso real](CORRECAO_TM_v0.12.1.md) e o PDF marcado. As leituras
são candidatos; não houve gabarito exaustivo humano da prancha. A detecção de
contornos pode confundir desenhos parecidos, e a montagem permanece para revisão.

A instalação nativa dos BAT em Windows e Python 3.14 não foi executada. O pacote
continua usando Python 3.12 de 64 bits; o instalador verifica o leitor novo.
