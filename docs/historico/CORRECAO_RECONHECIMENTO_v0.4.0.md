# BAUEN Quantitativos — correção do motor de reconhecimento v0.4.0

## O que foi corrigido

Esta versão altera a ROTINA REAL de busca do PDF, não apenas a interface:

1. A busca agora percorre a **página inteira**, não só o trecho mostrado no zoom.
2. Usa OpenCV (similaridade normalizada + conferência de forma e cor) para encontrar ocorrências repetidas mesmo após pequenas diferenças de renderização.
3. Varre rotações de 0°, 90°, 180° e 270°, bem como escalas de 85%, 100%, 115% e 120% do recorte selecionado.
4. PDF é renderizado com limite maior (2800 pixels no lado maior), para preservar traços de símbolos pequenos.
5. Amostras sem resultado **não apagam** o levantamento anterior.
6. Rejeições manuais anteriores são preservadas em buscas subsequentes; marcações manuais no mesmo ponto não são duplicadas.
7. Resultados de confiança alta (>= 90%) entram como confirmados; outros candidatos ficam pendentes e **não entram no quantitativo final** até conferência.
8. A tabela identifica a origem 'Busca automática' e exibe a pontuação encontrada.

## Como testar (PDF)

1. Faça cópia da pasta `data` do seu sistema anterior com o aplicativo fechado (se houver projetos salvos).
2. Extraia esta versão em uma pasta nova. Instale com `INSTALAR.bat` (Python 3.12 de 64 bits e acesso ao pip necessário).
3. Abra `INICIAR_BAUEN_QUANTITATIVOS.bat`.
4. Crie um projeto e importe o PDF original novamente **para usar o novo render de 2800 px**.
5. Escolha uma categoria (ex.: detector) e clique em **Automático**.
6. Deixe desmarcado **Limitar a busca à área visível**. Comece com similaridade **86%**.
7. Clique em Escolher amostra e arraste o retângulo ao redor de *um símbolo inteiro*, sem texto, legenda, linhas próximas ou equipamentos vizinhos.
8. Espere a rotina finalizar e confira pontos na planta e contagem. Ajuste o percentual se necessário.

## Testes executados

- Simulação com 5 símbolos iguais, um diferente em cor e outro incompleto: **5 encontrados corretamente**.
- Simulação com 5 iguais + um girado 90° + um ampliado: **7 encontrados corretamente**.
- Teste de restrição de área escolhida: os símbolos fora dela não são retornados.
- PDF sintético de 420×260 com 5 símbolos completos: **5 encontrados; 4 quando a busca foi restringida à metade esquerda**.
- PDF real enviado junto ao pacote original (`exemplos/OUR-CNT-EX-1005-TER-R00.pdf`): uma amostra vermelha retornou **12 candidatos** — **quantidade não conferida manualmente**, portanto não representa levantamento certificado.
- Verificação de sintaxe de Python e JavaScript: OK.

**Limite dos testes:** o ambiente de montagem estava sem Flask e sem acesso ao servidor de pacotes para instalar essa dependência, portanto não foi possível executar a bateria de testes end-to-end HTTP/navegador. Os testes acima executaram o motor de reconhecimento real. A instalação e o fluxo de interface Windows ainda devem ser validados no seu computador.

## Limitações honestas

Ainda é um sistema de reconhecimento **por amostra**, não uma IA treinada em diferentes projetistas e símbolos. A amostra precisa ser representativa; símbolos parcialmente cobertos por cotas, escalas muito diferentes, giro arbitrário ou múltiplas cores podem ser omitidos. A legenda pode conter pictogramas idênticos e deve ser revisada. PDFs vetoriais ou DXF com blocos bem definidos oferecem oportunidades futuras de leitura estrutural mais confiável.
