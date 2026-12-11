# 0.15.0 — candidata para demonstração

Base: 0.14.0. O fluxo Símbolo + Texto ganha segunda passagem de recuperação por moldes gráficos locais: até três leituras OCR de alta confiança por código, quatro rotações, procura próxima a contornos independentes, limiar de similaridade de 0,89 e margem mínima de 0,055 contra outros códigos conhecidos. Não é um modelo treinado externamente nem probabilidade calibrada. A recuperação só funciona quando há ao menos dois códigos de referência; códigos não conhecidos podem ser confundidos. Todas as propostas permanecem pendentes.

OCR agora reserva orçamento por região e orientação e amplia recortes quando necessário; nenhuma região final é abandonada por esgotamento do orçamento global. Limites locais continuam sinalizados. A busca detalhada amplia recortes até 2400 pixels sem reduzir escala. Evidência nativa e OCR têm prioridade sobre recuperação gráfica.

## Evidência executada

- Compilação Python: passou.
- Regressão isolada de quatro símbolos pequenos: 4 encontrados, sem extras no teste; associação e textos próximos: passaram.
- PDF real HSBC TEL: nove candidatos históricos de OCR usados como exemplos (3 de cada TM1, TM2, TM3), outros 83 retidos para comparação. 129 contornos; recuperação de 38 candidatos, 29 concordantes com a leitura histórica em código e posição (tolerância 4 pt), zero divergentes entre os associados, nove sem par histórico. Não é um teste independente de precisão: o histórico não foi conferido por humano; não há como confirmar os nove novos candidatos. Resultado em `RESULTADO_v0.15.0_HSBC.json`.
- Scripts reproduzíveis: `scripts/verificar_nucleo_v014.py`, `scripts/verificar_recuperacao_v015.py` (executar na raiz). Ambos são testes isolados, não exercitam a API ou o OCR real.

## Antes da apresentação

1. Extrair em nova pasta e fazer backup dos dados existentes.
2. Rodar INSTALAR.bat e TESTAR_MOTOR.bat; se falhar, manter versão anterior.
3. Iniciar e importar uma cópia da prancha HSBC em projeto de demonstração. Em Símbolo + Texto, selecionar a cor magenta, excluir legenda, analisar. Revisar os candidatos, especialmente os recuperados, e mostrar a distinção entre posições e portas RJ45.
4. Confirmar apenas posições conferidas e exportar o Excel. Comparar com gabarito humano pela bancada de precisão.

Limitações: Flask e RapidOCR não instalados no ambiente de construção; não foram executados a suíte integrada, OCR real, navegador ou Windows/Python 3.14. A segunda passagem pode acrescentar tempo. Não afirmar taxa de precisão real até comparar com gabarito humano. A versão é candidata, não certificada para produção.
