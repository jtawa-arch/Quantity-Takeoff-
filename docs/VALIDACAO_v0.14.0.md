# Validação 0.14.0 — candidata

Base preservada: 0.13.1. Busca adicional em recortes do PDF original, com escala inteira de 2 a 6, sobreposição, rotações e variações de tamanho. Candidatos do novo motor exigem revisão. Associação símbolo-texto reserva pares claros antes de avaliar alternativas; conflitos continuam ambíguos. Texto nativo próximo não é fundido pelo antigo raio fixo de 7 pt. Contornos continuam disponíveis sem o motor OCR.

## Evidência executada

Teste isolado de quatro símbolos sintéticos, com imagem reduzida a 0,5 pixel/pt: busca raster anterior rejeitou a amostra de 4 px (zero); busca detalhada encontrou 4 de 4, em 6 recortes, escala 4, sem candidatos extras neste teste. Associação de dois rótulos próximos, ambiguidade e preservação de dois textos nativos próximos passaram. Compilação Python passou. O script de verificação isolada remove somente imports CAD/web indisponíveis e simula o callback de progresso; não é um teste integrado.

## Limitações

Flask, ezdxf, RapidOCR e runtime OCR indisponíveis neste ambiente; suite completa, navegador, Windows e leitura OCR real não validados. O PDF HSBC de referência está preservado em benchmarks/hsbc; o resultado anterior não é gabarito humano. Não foi medida precisão real da 0.14.0. O limite de 180 recortes pode exigir divisão de pranchas muito grandes; busca detalhada pode aumentar tempo. Não há novo modelo de aprendizado de máquina. O script histórico verify_v013_hsbc.py testa igualdade com a versão anterior e deve ser tratado como histórico, não como critério de aceitação da 0.14.0.

## Antes da apresentação

Rodar TESTAR_MOTOR.bat e testar uma cópia de projeto. Abrir HSBC, gerar prévia Símbolo + Texto, comparar TM1/TM2/TM3 com gabarito conferido, confirmar somente posições verificadas e exportar Excel. Manter versão anterior disponível.
