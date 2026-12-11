# Relatório de implementação e validação — v0.6.0

## Alteração central

Na v0.5.0, `app.py` usava `matches = vector if vector else pdf_template_matches(...)`. Isto descartava os resultados de imagem sempre que a leitura vetorial obtinha pelo menos um candidato. `bauen/hybrid_match.py` executa os detectores e faz a fusão por posição.

`bauen/importers.py` agora contém `pdf_template_matches_between` para reconhecimento visual entre páginas/arquivos, com ajuste de resolução em função das dimensões reais. `bauen/app.py` utiliza ambos os métodos no endpoint `/auto-count-pdf` e na aplicação da biblioteca `/templates/run`.

Também foi corrigido o cadastro: uma amostra de equipamento pode ser salva mesmo sem outros candidatos na mesma página. A prévia foi ampliada de 2.800 para até 3.600 pixels na maior dimensão. O cabeçalho e inicialização mostram v0.6.0.

## Testes automatizados executados

Comando: `python -m pytest -q tests/test_hybrid.py tests/test_multiple_symbols.py tests/test_recognition.py tests/test_vector.py tests/test_merge.py tests/test_v031.py tests/test_symbol_library_db.py`

Resultado: **19 passaram**.

- Comparação com PDF controlado de mistura de renderizações: detector vetorial retorna 2; fusão com raster retorna 4 sem duplicar.
- Verificação de que ambos os métodos são executados, mesmo quando o vetorial retorna candidatos.
- Reutilização visual de símbolo entre dois PDFs rasterizados sem caminhos vetoriais; novas marcações ficam pendentes.
- Doze classes de símbolos no mesmo PDF de teste; várias posições em diferentes cores.
- PDF interno rotacionado, marcas próximas, desvios geométricos e exclusões preservadas.
- Qualidade da deduplicação e compatibilidade básica do banco de dados.

## PDFs fornecidos para diagnóstico

- `LORN-AUT-LO-1004_-TERR-R01.pdf`: amostra azul 8 candidatos vetoriais, 2 também detectados por imagem; amostra verde 34 vetoriais, 4 também por imagem. Esses números variam com recorte/sensibilidade. Não são totais homologados.
- `UBT-ELE-F101-TER-EPR-PE-R02.pdf`: leitura de 119.097 caminhos vetoriais; folha importável em PyMuPDF.
- `UBT-ELE-F108-PV1-EPR-PE-R01.pdf`: leitura de 54.653 caminhos vetoriais; folha importável em PyMuPDF.

Não houve gabarito abrangente de equipamentos por sistema para medir precisão, revocação (recall) e falsos positivos em todos os elementos. A ausência desses gabaritos impede afirmar um ganho percentual real entre obras. Para declarar aptidão produtiva, é necessário conferir as detecções de cada disciplina nas plantas e reservar obras inéditas para teste cego.

## Verificações indisponíveis

Não foi possível instalar Flask e Waitress no ambiente de desenvolvimento (sem acesso ao repositório de pacotes). Os testes completos da API Flask, da interface no navegador e dos `.bat` no Windows **não foram executados**. Foram executadas análise de sintaxe de todos os módulos Python e `node --check` no arquivo JavaScript.

## Escopo posterior que exige dados

Não há treinamento de YOLO/IA neural nesta entrega: um treinamento real depende de dezenas/centenas de exemplos rotulados por classe e amostras negativas. O recurso **Piloto IA** existente ajuda a reunir esses exemplos; não representa um modelo treinado em produção.
