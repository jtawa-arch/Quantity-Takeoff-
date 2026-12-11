# Validação 0.8.0 — 30/10/2026

Base: versão 0.7.2 recuperada do projeto. Acervo preservado: 20 PDFs anteriores + 12 ICDA = 32 pranchas, com SHA-256 e revisão no manifesto.

## Testes

- Suíte Python: 42 testes executados, 40 aprovados e 2 ignorados. Os dois testes de Lorena dependem de um PDF externo ausente nesta entrega.
- Testes adicionais: alinhamento dos recortes em rotações 0/90/180/270; limite de pixels; rejeição de coordenadas inválidas; endpoint sem alteração das contagens; círculos simples versus círculos com traços internos; amostra e região da FC07 real.
- Node: sintaxe do aplicativo e testes do ciclo de zoom (respostas atrasadas, alinhamento da imagem, descarte de URLs, uma requisição em andamento e preservação do caminho DXF).
- Todas as 12 ICDA importadas e renderizadas sem criação de marcações.
- Inspeção visual: página FC07 e recorte de legenda gerado pelo novo renderizador, com rotação interna 270°.
- Navegador completo: não executado. A instalação do Chromium falhou neste ambiente; o teste de ciclo usa simulações em Node, sem renderização DOM real.
- Windows: arquivos BAT revisados, execução não testada em Windows.

## Amostra real comparada

FC07, caixa normalizada x=487/3370, y=1058/2384, largura=17/3370 e altura=18/2384. No motor vetorial, a versão 0.7.2 retornou 1 candidato; a 0.8.0 retornou 10. Ambas recuperaram a própria amostra. Os candidatos não são um quantitativo validado. Não foi medido recall nem precisão global, pois não há gabarito rotulado completo.

A regra de caminho único exige revisão manual, inclusive se houver concordância com raster. Não foi treinado modelo neural nem adicionado OCR.

## Medições de importação e detalhe

Uma execução por folha em Python 3.12/Linux; tempos variam conforme o computador. Recorte normalizado x=.12, y=.4, largura=.2, altura=.2, escala solicitada 4 e limitada pelo orçamento de pixels. Medições não incluem instalação, navegador ou reconhecimento completo.

| Prancha | Caminhos | Palavras extraíveis | Importação (s) | Detalhe (s) |
|---|---:|---:|---:|---:|
| 26-012_ICDA_EX_EL_FC01-SUB_R01.pdf | 56373 | 18 | 0.821 | 0.128 |
| 26-012_ICDA_EX_EL_FC02-SUB_R01.pdf | 92953 | 10 | 1.005 | 0.184 |
| 26-012_ICDA_EX_EL_FC03-TER_R01.pdf | 58299 | 17 | 0.924 | 0.132 |
| 26-012_ICDA_EX_EL_FC04-TER_R01.pdf | 67744 | 13 | 0.923 | 0.164 |
| 26-012_ICDA_EX_EL_FC05-1PAV_R01.pdf | 47203 | 12 | 0.649 | 0.097 |
| 26-012_ICDA_EX_EL_FC06-1PAV_R01.pdf | 44432 | 13 | 0.662 | 0.133 |
| 26-012_ICDA_EX_EL_FC07-2PAV_R01.pdf | 71871 | 25 | 0.980 | 0.195 |
| 26-012_ICDA_EX_EL_FC08-TIPO3PAV_R01.pdf | 69997 | 35 | 0.935 | 0.161 |
| 26-012_ICDA_EX_EL_FC08.2-5PAV_R01.pdf | 67645 | 34 | 0.879 | 0.168 |
| 26-012_ICDA_EX_EL_FC09-6PAV_R01.pdf | 54106 | 25 | 0.784 | 0.148 |
| 26-012_ICDA_EX_EL_FC10-TIPO7e8PAV_R01.pdf | 52737 | 128 | 0.791 | 0.164 |
| 26-012_ICDA_EX_EL_FC11-9PAV_R01.pdf | 28795 | 16 | 0.674 | 0.114 |

Não há multiplicação automática de pavimentos tipo nem exclusão automática de legendas. Use a área de busca e confira os resultados.
