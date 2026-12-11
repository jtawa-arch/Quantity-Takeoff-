# Validação do BAUEN Quantitativos 0.17.5

Esta etapa do Plano de Precisão e Validação cobre a medição do motor vetorial,
a centralização dos contornos, a consolidação de formas concêntricas e a
rebusca junto de códigos que ficaram sem associação.

## Prancha HSBC

PDF `RAM-HSBC1-TEL-A-103-02B-PE-R00(1).pdf`, página 1, com o mesmo SHA-256 do
arquivo `benchmarks/hsbc/original.pdf`. Análise de uma prancha sem marcações
salvas nem áreas de exclusão, usando as regras padrão.

| Resultado | 0.17.4 | 0.17.5 |
| --- | ---: | ---: |
| Posições elegíveis para incorporar, TM1 / TM2 / TM3 | 78 / 18 / 5 | 78 / 18 / 5 |
| Pares símbolo + código em revisão | 3 | 4 |
| Códigos sem contorno associado | 2 | 1 |
| Contornos repetidos com classificação pendente | 161 | 159 |
| Tempo mediano do motor vetorial | 2,12 s | 2,07 s |
| Maior tempo entre cinco execuções | 2,59 s | 2,09 s |

As 101 posições elegíveis conservaram o código e o centro. O novo par em
revisão é um TM1 para o qual a rebusca encontrou um contorno vetorial
composto. A frequência do padrão foi insuficiente para incorporá-lo pelas
regras automáticas.

Medição local em Linux x86-64, AMD EPYC 9V74, Python 3.12.16 e PyMuPDF 1.26.6.
Cinco execuções sequenciais por versão, em um processo por versão. O tempo
inclui leitura, associação, reconciliação e validação. A amostra é pequena
para estimar P95. A comparação usa uma única prancha real sem gabarito
independente, portanto mede consistência e divergências observadas.

## Regressão sintética

- 324 posições vetoriais conhecidas, com 108 por código de TM1 a TM3.
  Os testes cobrem 216 contornos internos, textos sem dispositivo,
  traços de fundo e um código fora das regras.
- A contagem reproduz as 324 posições e os 648 pontos RJ45 em três execuções.
  A tolerância na comparação dos centros foi de 0,00001 ponto PDF por eixo.
- Dois símbolos próximos permanecem separados. O teste também simula um
  vizinho já incorporado e verifica se a outra posição continua elegível.
- Quatro rotações com CropBox deslocada verificam a transformação dos
  centros e a coincidência com a imagem de detalhe usada no zoom.
- Uma alteração em marcação durante a análise invalida a incorporação
  da prévia antiga.

A suíte Python aprovou 120 testes e pulou sete dependentes de pranchas externas
ou recursos opcionais. Em Chromium, o fluxo abriu o PDF do HSBC, localizou o
TM1 da rebusca na revisão, navegou entre ocorrências e incorporou as 101 posições.

## Gerar diagnóstico

Na pasta do aplicativo, com o Python do ambiente de instalação:

```text
python scripts/benchmark_agentes.py benchmarks/hsbc/original.pdf --page 1 --runs 5 --trace > diagnostico.json
```

O JSON registra SHA-256, tempos por etapa, coordenadas, contornos descartados
por motivo, candidatos, evidência geométrica, alertas e pares em revisão.
A prévia da API também oferece `diagnostics: true` no corpo da análise.
As coordenadas persistidas permanecem normalizadas à área visível da página.

## Próximos marcos do plano

A leitura dos agentes nesta versão usa vetores e texto do próprio PDF.
A investigação OCR continua acessível em **Agentes da prancha**. A auditoria
independente para imagens rasterizadas, o ensaio em lote de 32 pranchas e a
instalação limpa em Windows ainda fazem parte da validação da série 0.17.
