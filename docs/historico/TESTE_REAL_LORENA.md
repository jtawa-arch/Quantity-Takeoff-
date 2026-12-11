# BAUEN Quantitativos 0.4.1 — teste com sua planta Lorena

Arquivo de teste: `LORN-AUT-LO-1004_-TERR-R01.pdf` (Térreo, revisão R01).

## Resultado reproduzível do motor

- O PDF contém **46.182 operações vetoriais**, uma página com rotação interna **270°** e largura visual original de **4.419 pontos**.
- A versão 0.4.0 gerava um PNG reduzido a **2.800 px** para a busca por semelhança. Para um recorte do símbolo azul na região PDF exibida `x=1109..1126, y=1426..1443`, ela encontrou **2 candidatos**.
- Na v0.4.1, o mesmo recorte e a mesma planta retornam **8 candidatos** por correspondência de caminhos vetoriais; a lista de posições está abaixo.
- Repetindo o teste com um símbolo verde na região exibida `x=629..647, y=1130..1149`, o motor retornou 27 candidatos (não auditados individualmente).

## O que conferir ao abrir o sistema

1. Feche a versão anterior que usava a porta `8765` (inclusive janelas antigas do CMD).
2. Extraia o ZIP em pasta nova. Execute `INSTALAR.bat` e `INICIAR_BAUEN_QUANTITATIVOS.bat`. Confirme **v0.4.1** no cabeçalho e terminal.
3. Importe a planta PDF e escolha um equipamento na lateral. Utilize **Quantificar automaticamente**, depois **Escolher amostra**.
4. Amplie um símbolo e arraste uma seleção justa ao redor dos traços azuis (o exemplo foi retirado do símbolo azul perto do centro da planta, no lado direito da região cinza).
5. A interface deve exibir o total de **candidatos encontrados** e marcar a planta. O total de 8 pertence ao recorte exato usado no teste, não a qualquer símbolo azul que for selecionado.
6. Confira os candidatos; apenas os confirmados entram no orçamento. Rejeite símbolos fora da planta, na legenda ou de outros equipamentos.

### Coordenadas dos oito candidatos na página original exibida

`(1118,1435)`, `(1165,1006)`, `(1745,813)`, `(1363,1548)`, `(1363,1808)`, `(1640,1065)`, `(2579,474)`, `(2246,1036)`.

**Limitação:** os testes de geometria passaram, mas a aplicação Flask no navegador e os BAT Windows **não puderam ser executados neste ambiente**, pois Flask/Waitress não estavam disponíveis. Este resultado prova a busca vetorial no PDF informado, não certifica todas as funções da interface. O programa continua local e independente do BAUEN Orçamentos.
