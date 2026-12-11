# BAUEN — Biblioteca inicial de simbologias (referências)

Esta biblioteca foi extraída das legendas de três plantas RAM-HSBC1 (DET, SEG, TEL) e dos códigos visíveis das plantas 1298. Não é um detector neural treinado e **não contém contagens de dispositivos validadas**.

- `manifesto.json`: referência semântica, coordenada e miniatura de cada símbolo extraído da legenda.
- `amostras/`: recortes da legenda, não exemplos confirmados em campo.
- `catalogo.csv`: classificação por disciplina; serve para importar categorias ao BAUEN.
- `inventario.csv`: PDFs analisados, densidade vetorial, rotação e arquivos separados para verificação.
- `GALERIA_SÍMBOLOS.png`: inspeção visual dos símbolos.
- `unmapped_codes`: códigos L01–L08 das plantas 1298; não atribuir nome de equipamento sem legenda ou validação.

## Próxima etapa indispensável

1. Abra algumas plantas, faça marcações dos dispositivos **reais** (positivos) e de elementos parecidos que não são equipamentos (negativos).
2. Revise e corrija cada amostra extraída das legendas.
3. Use pavimentos selecionados como teste sem ajustar o motor por esses mesmos exemplos. Atenção: pavimentos da mesma obra **não** são um teste de generalização entre diferentes projetistas.
4. Só então avalie treinamento de detector visual. Não é correto dizer que o modelo “aprendeu” apenas por ter lido os PDFs.

Arquivos do usuário não são enviados para serviços externos. As amostras são extraídas localmente.
