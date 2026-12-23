# Sugestões de melhoria

50 propostas levantadas em 22/12/2026 lendo o código, os testes e a documentação da 0.19.0. Nenhuma estava feita nessa data: cada uma é conferida à medida que o projeto avança.

A mesma lista, com os mesmos números, está na aba **Sugestões** da planilha de controle `BAUEN_Quantitativos_Controle_Melhorias_v0.19.0.xlsx`, que fica fora do repositório. Quando a sugestão complementa um item da aba **Ajustes**, o texto cita o número dele.

**Ao fazer uma sugestão:** troque o status dela aqui e na planilha, e cite o número (S15, por exemplo) no commit e no CHANGELOG.

Prioridade: 14 altas, 25 médias e 11 baixas.

## Critérios

| Campo | Valores |
|---|---|
| Tipo | **Melhoria:** Evolução de algo que o sistema já faz. **Nova opção:** Recurso que o sistema ainda não tem. **Sugestão:** Prática, cuidado técnico ou decisão (servidor, segurança, código, testes, rumo do produto), sem mudar diretamente a tela. |
| Prioridade | **Alta:** Afeta a confiança no número, o risco de perder dados ou de expor projetos, ou o tempo de cada levantamento. Fazer primeiro. **Média:** Ganho claro, mas o sistema atende sem ela por enquanto. **Baixa:** Conforto ou preparação para o futuro. |
| Esforço | **Pequeno:** Ajuste localizado, em poucos arquivos e sem mudança no banco de dados. **Médio:** Mexe em tela, servidor local e banco, com testes novos. **Grande:** Envolve vários módulos ou depende de algo de fora: gabaritos conferidos, fornecedor, outro sistema ou decisão da empresa. |
| Status | **Funcional:** A funcionalidade está descrita como implementada no histórico/documentação da versão 0.19.0. **Para Melhoria:** Existe uma implementação relacionada, mas o requisito original está apenas parcialmente atendido ou ainda precisa evoluir. **Pendente:** Não há evidência de implementação na documentação ou o próprio documento informa que ainda falta. |

## Resumo

| Nº | Sugestão | Área | Tipo | Prioridade | Esforço | Status |
|---|---|---|---|---|---|---|
| S01 | Aprender com as exclusões | Levantamento automático | Melhoria | Alta | Médio | Pendente |
| S02 | Ler legenda escaneada | Levantamento automático | Melhoria | Alta | Médio | Pendente |
| S03 | Precisão medida nas revisões | Levantamento automático | Nova opção | Alta | Médio | Pendente |
| S04 | Trava da confirmação sem revisão | Levantamento automático | Melhoria | Alta | Médio | Pendente |
| S05 | Coerência do conjunto | Levantamento automático | Nova opção | Média | Médio | Pendente |
| S06 | Regras do Inspetor ajustáveis | Levantamento automático | Melhoria | Média | Pequeno | Pendente |
| S07 | Símbolos valendo em todos os projetos | Levantamento automático | Nova opção | Média | Médio | Pendente |
| S08 | Inspetor visual sem internet | Levantamento automático | Nova opção | Média | Grande | Pendente |
| S09 | Revisão em miniaturas | Revisão e interface | Nova opção | Alta | Médio | Pendente |
| S10 | Conferência antes de exportar | Revisão e interface | Melhoria | Média | Pequeno | Pendente |
| S11 | Andamento do projeto | Revisão e interface | Nova opção | Média | Pequeno | Pendente |
| S12 | Primeiro uso guiado | Revisão e interface | Nova opção | Média | Pequeno | Pendente |
| S13 | Aviso de término | Revisão e interface | Nova opção | Baixa | Pequeno | Pendente |
| S14 | Régua na planta | Revisão e interface | Nova opção | Baixa | Pequeno | Pendente |
| S15 | Pavimento tipo com repetições | Quantitativos | Melhoria | Alta | Pequeno | Funcional |
| S16 | Relatório em PDF com as plantas marcadas | Quantitativos | Nova opção | Alta | Médio | Pendente |
| S17 | Exportar no padrão Bauen Control | Quantitativos | Nova opção | Alta | Médio | Pendente |
| S18 | Premissas e observações | Quantitativos | Nova opção | Média | Pequeno | Pendente |
| S19 | Lista de pontos do SDAI | Quantitativos | Nova opção | Média | Médio | Pendente |
| S20 | Materiais por equipamento | Quantitativos | Nova opção | Média | Médio | Pendente |
| S21 | Comparar com a planilha recebida | Quantitativos | Nova opção | Média | Médio | Pendente |
| S22 | Integração com o Orçamentos | Quantitativos | Nova opção | Média | Grande | Pendente |
| S23 | Medição de infraestrutura | Quantitativos | Nova opção | Média | Grande | Pendente |
| S24 | Quantitativo por ambiente | Quantitativos | Nova opção | Baixa | Médio | Pendente |
| S25 | Exportar marcações para DXF | Quantitativos | Nova opção | Baixa | Médio | Pendente |
| S26 | Comparar revisões da planta (R00 × R01) | Importação | Nova opção | Alta | Grande | Pendente |
| S27 | Importar várias plantas de uma vez | Importação | Melhoria | Alta | Pequeno | Funcional |
| S28 | Escolher arquivos pela janela do Windows | Importação | Melhoria | Média | Pequeno | Pendente |
| S29 | Pavimento lido no carimbo | Importação | Melhoria | Média | Pequeno | Pendente |
| S30 | Vários pavimentos no mesmo PDF | Importação | Melhoria | Média | Médio | Pendente |
| S31 | DWG e XREF pela tela | Importação | Melhoria | Média | Médio | Pendente |
| S32 | Sigilo dos projetos na IA | Servidor e segurança | Sugestão | Alta | Pequeno | Pendente |
| S33 | Troca das chaves | Servidor e segurança | Sugestão | Alta | Pequeno | Pendente |
| S34 | Monitoramento do servidor | Servidor e segurança | Nova opção | Média | Médio | Pendente |
| S35 | Quem fez, no Histórico | Servidor e segurança | Melhoria | Média | Pequeno | Pendente |
| S36 | Painel do administrador | Servidor e segurança | Nova opção | Baixa | Médio | Pendente |
| S37 | Backup fora do computador | Dados e suporte | Melhoria | Alta | Pequeno | Pendente |
| S38 | Registro de erros e diagnóstico | Dados e suporte | Melhoria | Média | Pequeno | Pendente |
| S39 | Aviso de versão nova | Dados e suporte | Nova opção | Média | Pequeno | Pendente |
| S40 | Instalador único (.exe) | Dados e suporte | Melhoria | Média | Grande | Pendente |
| S41 | Testes automáticos no GitHub | Código e testes | Sugestão | Alta | Pequeno | Pendente |
| S42 | Precisão conferida a cada versão | Código e testes | Sugestão | Média | Médio | Pendente |
| S43 | Dividir o app.py | Código e testes | Sugestão | Média | Médio | Pendente |
| S44 | Versões das bibliotecas travadas | Código e testes | Sugestão | Média | Pequeno | Pendente |
| S45 | Verificador automático de código | Código e testes | Sugestão | Baixa | Pequeno | Pendente |
| S46 | Pastas e documentos antigos | Código e testes | Sugestão | Baixa | Pequeno | Pendente |
| S47 | Próximas disciplinas | Futuro | Sugestão | Baixa | Grande | Pendente |
| S48 | Vários projetistas no mesmo projeto | Futuro | Sugestão | Baixa | Grande | Pendente |
| S49 | Tempo e produtividade | Futuro | Nova opção | Baixa | Pequeno | Pendente |
| S50 | Conferência pela NBR 17240 | Futuro | Sugestão | Baixa | Grande | Pendente |

## Detalhes

### Levantamento automático

#### S01 · Aprender com as exclusões

Melhoria · prioridade alta · esforço médio

Quando o usuário excluir um achado automático por não ser equipamento, guardar o desenho como exemplo negativo do projeto. Nos levantamentos seguintes, desenhos iguais deixam de ser propostos, ou o Inspetor os rejeita com o motivo "você já excluiu um desenho igual". Hoje a marcação à mão ensina o que é equipamento, mas a exclusão não ensina o que não é. Complementa o item 02.

**Por que ajuda:** O mesmo falso positivo (pilar, luminária, símbolo de outra disciplina) para de voltar a cada planta e a cada levantamento, e a revisão fica mais curta.

#### S02 · Ler legenda escaneada

Melhoria · prioridade alta · esforço médio

Ler legendas escaneadas ou com o texto convertido em traços: usar o OCR local que o sistema já instala (RapidOCR) para recuperar o texto de cada linha e, com o computador ativado, a IA do servidor para ler a imagem da legenda. Hoje essas legendas não são lidas e cada símbolo precisa ser ensinado com Buscar iguais.

**Por que ajuda:** Plantas de terceiros chegam assim com frequência; o levantamento automático passa a funcionar nelas sem preparo manual.

#### S03 · Precisão medida nas revisões

Nova opção · prioridade alta · esforço médio

Medir o acerto do levantamento automático com as próprias revisões do usuário: do que foi confirmado sem revisão ou deixado pendente, quanto foi mantido, excluído ou trocado de equipamento. Mostrar por equipamento, por etapa (regras ou IA) e por versão do sistema. Os dados já estão nos pareceres dos levantamentos e no Histórico.

**Por que ajuda:** Dá uma medida real de precisão em projetos de verdade enquanto os gabaritos completos (item 16) não ficam prontos, e mostra em que equipamentos a IA ainda erra.

#### S04 · Trava da confirmação sem revisão

Melhoria · prioridade alta · esforço médio

O Aprovador só confirma sem revisão os equipamentos cuja precisão medida (gabarito ou S03) passou de um mínimo; os demais vão para revisão com o motivo "precisão ainda não comprovada para este equipamento". É a etapa 7 do plano dos agentes (avaliação e trava da autoconfirmação).

**Por que ajuda:** Evita que um número errado vá direto para o orçamento por confiança demais num equipamento que o sistema ainda reconhece mal.

#### S05 · Coerência do conjunto

Nova opção · prioridade média · esforço médio

No fim do levantamento, conferir o projeto como um todo e listar alertas no resumo: pavimento sem nenhum detector, pavimentos tipo com contagens diferentes, proporção estranha entre avisadores e acionadores, equipamento da legenda sem nenhuma ocorrência. Hoje o Inspetor confere cada achado e só duas regras olham o conjunto (central repetida e acionador sem avisador a até 5 m). Pode usar a IA de revisão, opcional (etapa 8 do plano).

**Por que ajuda:** Pega omissões grandes, como um pavimento esquecido ou uma legenda mal lida, antes de o número sair.

#### S06 · Regras do Inspetor ajustáveis

Melhoria · prioridade média · esforço pequeno

Permitir ajustar por projeto, em Agentes e limites, as regras hoje fixas no código: distância entre acionador e avisador (5 m), número de centrais aceito (uma) e tolerância de tamanho e cor em relação à legenda; e ligar ou desligar cada regra.

**Por que ajuda:** Prédios com várias centrais ou critérios diferentes de cliente deixam de gerar suspeitos falsos.

#### S07 · Símbolos valendo em todos os projetos

Nova opção · prioridade média · esforço médio

Oferecer os desenhos de Meus símbolos de um projeto aos outros projetos do mesmo computador, com confirmação. Numa segunda fase, criar a biblioteca da empresa no servidor: símbolos aprovados pelo administrador e baixados por todos os computadores ativados. Complementa os itens 05 e 33.

**Por que ajuda:** Um símbolo ensinado uma vez passa a valer para a equipe toda, e os projetos novos já começam com mais acertos.

#### S08 · Inspetor visual sem internet

Nova opção · prioridade média · esforço grande

Incluir um modelo de visão local e gratuito (etapa 4 do plano: DINOv2-small em ONNX, que roda no mesmo ONNX Runtime do OCR) para comparar o recorte de cada achado com o símbolo da legenda. Ele entra quando o servidor estiver fora, sem ativação, com a IA grátis sobrecarregada ou em projeto sigiloso (S32).

**Por que ajuda:** Mantém um Inspetor que olha o desenho mesmo sem internet, sem os limites do plano grátis e sem enviar recortes para fora.

### Revisão e interface

#### S09 · Revisão em miniaturas

Nova opção · prioridade alta · esforço médio

Tela de revisão em grade: os recortes de todos os pendentes de um equipamento lado a lado, do menos ao mais confiável, com confirmar ou excluir vários de uma vez pelo teclado. Um clique abre o ponto na planta. Os recortes já são gerados para a IA e para Aprovar legenda.

**Por que ajuda:** Revisar centenas de pontos parecidos fica muito mais rápido do que ir um a um pela planta, e o que destoa salta aos olhos.

#### S10 · Conferência antes de exportar

Melhoria · prioridade média · esforço pequeno

Antes de exportar, mostrar o que ainda falta: pontos pendentes por pavimento, plantas sem levantamento e linhas da legenda sem decisão, com botões para ir até eles ou exportar assim mesmo. Hoje a exportação baixa o arquivo direto.

**Por que ajuda:** Evita mandar para o orçamento um quantitativo incompleto sem perceber.

#### S11 · Andamento do projeto

Nova opção · prioridade média · esforço pequeno

Painel de andamento por planta e pavimento: o que já foi levantado, revisado e confirmado, quanto falta e a data da última alteração.

**Por que ajuda:** Mostra num relance o que falta para fechar o levantamento e ajuda o coordenador a acompanhar a equipe.

#### S12 · Primeiro uso guiado

Nova opção · prioridade média · esforço pequeno

Projeto de exemplo com os arquivos da pasta exemplos e um passo a passo curto na tela: importar, levantar, revisar e exportar. Complementar com vídeos de 2 a 3 minutos ou um guia em PDF feito a partir do README.

**Por que ajuda:** Um projetista novo aprende o fluxo sozinho e erra menos no uso, por exemplo ao medir a precisão num levantamento já corrigido.

#### S13 · Aviso de término

Nova opção · prioridade baixa · esforço pequeno

Avisar quando o levantamento automático ou uma busca longa terminar: notificação do Windows, som opcional e o andamento no título da aba do navegador.

**Por que ajuda:** Dá para fazer outra coisa enquanto o projeto inteiro é levantado, sem ficar olhando o painel.

#### S14 · Régua na planta

Nova opção · prioridade baixa · esforço pequeno

Ferramenta para medir distâncias na planta com a escala lida do carimbo, e calibrar por dois pontos de medida conhecida quando a escala não for lida.

**Por que ajuda:** Ajuda a conferir regras de distância (acionador e avisador) e prepara a medição de infraestrutura (S23).

### Quantitativos

#### S15 · Pavimento tipo com repetições

Melhoria · prioridade alta · esforço pequeno

Informar quantas vezes o pavimento tipo se repete (ex.: tipo × 12) e multiplicar nos totais, na matriz e na exportação, mostrando a quantidade de um pavimento e o total multiplicado. Hoje a planta do tipo conta uma vez só.

**Por que ajuda:** Em prédios, o pavimento tipo costuma ser a maior parte do quantitativo; esquecer a multiplicação é um erro caro e fácil de cometer.

**Como ficou:** o botão ×N ao lado do filtro de Quantidades diz de qual a qual pavimento o tipo vale (do 1º ao 10º) e quantas vezes conta. Na importação, o título da planta e o do carimbo (“PLANTA BAIXA - TIPO 1 DO 7° PAVIMENTO ATÉ 10° PAVIMENTO”) são lidos e o usuário confirma ou corrige; **Ler na planta** faz o mesmo nas plantas já importadas e oferece o nome que a planta dá ao pavimento. O tipo entra na sequência do prédio, no lugar do primeiro pavimento dele, e mostra o intervalo na lista de plantas e no título (×N só quando o intervalo não diz as vezes). No filtro de Quantidades, ele vira os pavimentos que atende (Pavimento 7, 8, 9 e 10), e os botões 7º 8º 9º 10º acima da tabela trocam de um para outro; cada um mostra e exporta só aquele pavimento, contado uma vez. Em Todos os pavimentos, o tipo é uma pasta (Tipo 1) com os pavimentos que atende, cada um com as quantidades da mesma planta; na matriz, cada um tem a sua coluna; na aba Por pavimento do Excel, cada um sai separado, e cada pavimento repetido ganha uma aba no Excel.

#### S16 · Relatório em PDF com as plantas marcadas

Nova opção · prioridade alta · esforço médio

Exportar um PDF com cada planta e os pontos desenhados na cor do equipamento, a legenda das cores, o quadro de quantidades por pavimento e as premissas do levantamento (S18).

**Por que ajuda:** Outra pessoa confere o levantamento sem abrir o sistema, e o PDF serve de anexo à proposta ou ao relatório para o cliente.

#### S17 · Exportar no padrão Bauen Control

Nova opção · prioridade alta · esforço médio

Exportar o quantitativo já no modelo padrão da Bauen Control por sistema (abas COMPARATIVO, MATERIAIS e OBS), o mesmo dos levantamentos feitos à mão, além do Excel atual.

**Por que ajuda:** Acaba com a etapa de copiar e reformatar o Excel do sistema para o modelo da empresa.

#### S18 · Premissas e observações

Nova opção · prioridade média · esforço pequeno

Campo de premissas e observações por projeto (ex.: "não inclui casa de máquinas", "tipo × 12", "plantas R01 de 10/12") que sai no Excel, na aba OBS, e no relatório em PDF.

**Por que ajuda:** Guarda junto do número as condições em que ele foi feito e evita dúvidas na hora do orçamento.

#### S19 · Lista de pontos do SDAI

Nova opção · prioridade média · esforço médio

Exportar a lista de pontos no padrão Bauen: cada dispositivo com etiqueta ou endereço (ex.: DF-012), equipamento, pavimento, laço e posição. Agrupar por laço e central e avisar quando um laço passar da capacidade informada para a central.

**Por que ajuda:** Reaproveita o levantamento na programação da central e no comissionamento, sem redigitar.

#### S20 · Materiais por equipamento

Nova opção · prioridade média · esforço médio

Cadastrar para cada equipamento do catálogo os materiais que o acompanham (base do detector, caixa, placa, suporte), com fabricante e modelo, e gerar a lista de materiais a partir das contagens confirmadas.

**Por que ajuda:** O quantitativo vira lista de compra completa e preenche a aba MATERIAIS sem cálculo à mão.

#### S21 · Comparar com a planilha recebida

Nova opção · prioridade média · esforço médio

Importar a planilha de quantidades recebida do cliente ou do projetista e comparar com a contagem do sistema, por equipamento e pavimento, destacando as diferenças para conferir na planta.

**Por que ajuda:** Mostra rápido onde o projeto de terceiros tem quantidades a mais ou a menos, informação valiosa para a proposta.

#### S22 · Integração com o Orçamentos

Nova opção · prioridade média · esforço grande

Ligar os códigos do catálogo aos itens do BAUEN Orçamentos e enviar o quantitativo confirmado, com conferência de unidades e sem duplicar quando reenviado. Já previsto em "Integração futura" na arquitetura (contrato JSON 1.0).

**Por que ajuda:** Fecha o ciclo planta, quantitativo e orçamento sem redigitar números.

#### S23 · Medição de infraestrutura

Nova opção · prioridade média · esforço grande

Medir eletrodutos, eletrocalhas e cabos: comprimento por layer no DXF e por cor ou tipo de linha no PDF, com a escala da prancha e acréscimo configurável para perdas e descidas (pé-direito). Hoje o sistema conta só dispositivos.

**Por que ajuda:** Completa o levantamento do SDAI; infraestrutura e cabos pesam bastante no orçamento.

#### S24 · Quantitativo por ambiente

Nova opção · prioridade baixa · esforço médio

Associar cada ponto ao ambiente da arquitetura (o nome de sala mais próximo na planta) e permitir ver o quantitativo por ambiente ou setor.

**Por que ajuda:** Ajuda na execução e na conferência de cobertura, como uma sala técnica sem detector.

#### S25 · Exportar marcações para DXF

Nova opção · prioridade baixa · esforço médio

Exportar as marcações para DXF, com um bloco por equipamento em layers separadas, na posição da planta original.

**Por que ajuda:** O projetista abre o levantamento no AutoCAD para conferir ou usar como base do as built.

### Importação

#### S26 · Comparar revisões da planta (R00 × R01)

Nova opção · prioridade alta · esforço grande

Ao importar a nova revisão de uma planta, reconhecer a anterior pelo código do arquivo, levar as decisões onde o desenho não mudou e destacar o que entrou, saiu ou mudou de lugar, com a diferença de quantidades por equipamento e pavimento. Hoje a revisão nova entra como outra planta e o trabalho recomeça.

**Por que ajuda:** Projetos são revisados várias vezes; reconferir tudo a cada revisão é onde mais se perde tempo, e o cliente costuma perguntar justamente o que mudou.

#### S27 · Importar várias plantas de uma vez

Melhoria · prioridade alta · esforço pequeno

Aceitar seleção múltipla ou uma pasta inteira, com o pavimento e a disciplina sugeridos para cada arquivo numa lista única para conferir. Hoje a janela de importação aceita um arquivo por vez. Complementa o item 06 (arrastar e soltar).

**Por que ajuda:** Um projeto de 20 ou 30 pranchas entra em um passo, em vez de 20 ou 30.

**Como ficou:** **Importar plantas** aceita vários arquivos; o botão da pasta, ao lado, traz uma pasta inteira com as subpastas; e dá para arrastar arquivos ou pastas para a janela (o arrastar e soltar do item 06). Uma planta só pergunta o pavimento como antes. Várias chegam numa lista única, com o pavimento e, quando há mais de uma disciplina em uso, a disciplina lidos do nome de cada arquivo, para corrigir; **Outro…** cria um pavimento novo. Uma planta com o mesmo nome de outra do projeto vem desmarcada, e o que não é PDF, DXF ou DWG fica de fora com aviso. As plantas entram uma depois da outra (“Importando 3 de 12”), com **Parar depois desta planta**. No fim, abre a planta do primeiro pavimento, a lista de plantas fica aberta numa tela larga, um resumo diz o que não entrou e por quê, e cada pavimento tipo lido no título é confirmado em seguida. Até 100 plantas por vez.

#### S28 · Escolher arquivos pela janela do Windows

Melhoria · prioridade média · esforço pequeno

Trocar o "cole o caminho" por seletor de arquivo ou arrastar e soltar em Importar projeto (.qto), restaurar backup e Trazer dados anteriores. Hoje o usuário precisa digitar ou colar o caminho do arquivo ou da pasta.

**Por que ajuda:** Evita erro de digitação e dúvida sobre onde está o arquivo; é o jeito que todo usuário já conhece.

#### S29 · Pavimento lido no carimbo

Melhoria · prioridade média · esforço pequeno

Ler o pavimento e a disciplina também no carimbo e no título da prancha (ex.: "PLANTA BAIXA – 2º PAVIMENTO") quando o nome do arquivo não traz o código. O sistema já localiza o carimbo para não contar o que está nele.

**Por que ajuda:** Menos perguntas na importação e menos plantas em "Outro…" quando o arquivo vem com nome livre.

#### S30 · Vários pavimentos no mesmo PDF

Melhoria · prioridade média · esforço médio

Permitir pavimento por página, ou separar as páginas em plantas na própria importação. Hoje o pavimento vale para o arquivo inteiro e é preciso separar as páginas fora do sistema.

**Por que ajuda:** Elimina uma etapa manual comum quando o projeto chega num PDF único com todas as pranchas.

#### S31 · DWG e XREF pela tela

Melhoria · prioridade média · esforço médio

Configurar o conversor de DWG pela tela (localizar o ODA File Converter e testar a conversão), em vez da variável BAUEN_ODA_PATH. Abrir as referências externas (XREF) quando vierem junto, em vez de só avisar.

**Por que ajuda:** Plantas em DWG, as mais comuns entre projetistas, entram direto, sem exportar DXF à mão.

### Servidor e segurança

#### S32 · Sigilo dos projetos na IA

Sugestão · prioridade alta · esforço pequeno

Antes de usar a IA em projetos com contrato de sigilo: criar a marca "Projeto sigiloso", que trava Inspetor e Leitor de legenda em Regras (ou no modelo local do S08) e vai junto no .qto; e avaliar um plano pago de IA em que os dados enviados não sejam usados para treinamento. Hoje a IA é o Gemini no plano grátis, em que o Google pode usar os recortes enviados.

**Por que ajuda:** Protege a Bauen de expor plantas de clientes e deixa a decisão registrada no projeto.

#### S33 · Troca das chaves

Sugestão · prioridade alta · esforço pequeno

Trocar a chave secreta do Supabase e a chave do Gemini, que já circularam fora do cofre durante a configuração, e combinar uma troca periódica (por exemplo, a cada 6 meses ou quando alguém sair da equipe). Complementa o item 30.

**Por que ajuda:** Uma chave exposta permite usar o servidor e a cota de IA em nome da Bauen.

#### S34 · Monitoramento do servidor

Nova opção · prioridade média · esforço médio

Avisar o administrador quando a IA cair para regras muitas vezes (limite do plano grátis, erro 503), quando um computador estiver em versão antiga ou parado e, se o Supabase estiver no plano grátis, antes de o projeto ser pausado por falta de uso. Um resumo semanal por e-mail já resolve.

**Por que ajuda:** Os problemas aparecem antes de o usuário perceber que o levantamento está sendo feito só por regras.

#### S35 · Quem fez, no Histórico

Melhoria · prioridade média · esforço pequeno

Gravar no Histórico o nome de quem fez cada alteração (usuário do Windows ou nome do computador ativado), em vez de só "Usuário". Complementa o item 09.

**Por que ajuda:** Quando o projeto passa entre colegas pelo .qto, fica claro quem revisou ou excluiu cada ponto.

#### S36 · Painel do administrador

Nova opção · prioridade baixa · esforço médio

Página simples para o administrador gerar códigos de ativação, ver computadores, versões, uso e limites, e desativar um computador, no lugar do scripts/admin.py pela linha de comando.

**Por que ajuda:** Outra pessoa da empresa pode administrar sem Python nem terminal.

### Dados e suporte

#### S37 · Backup fora do computador

Melhoria · prioridade alta · esforço pequeno

Copiar periodicamente o backup completo (banco e plantas) para uma pasta escolhida, como o servidor da empresa, o OneDrive ou o Google Drive, com aviso na tela se a cópia falhar ou atrasar. Hoje as cópias automáticas ficam no mesmo disco e têm só o banco. Complementa os itens 29 e 34.

**Por que ajuda:** Se o computador estragar ou for roubado, nenhum levantamento se perde; hoje tudo fica num único disco.

#### S38 · Registro de erros e diagnóstico

Melhoria · prioridade média · esforço pequeno

Gravar os erros em arquivo, na pasta logs e com tamanho limitado, e criar em Ajustes o botão "Copiar diagnóstico", que junta versão, erros recentes e configurações, sem plantas, para enviar ao suporte. Hoje o erro aparece só na janela do terminal.

**Por que ajuda:** Os problemas são resolvidos a distância e não se perdem quando a janela preta é fechada.

#### S39 · Aviso de versão nova

Nova opção · prioridade média · esforço pequeno

Ao abrir, consultar o servidor (bucket atualizacoes) e avisar quando houver versão nova, com as novidades e o link para baixar. Complementa o item 32 e prepara o atualizador automático.

**Por que ajuda:** Todos os computadores ficam na mesma versão, com as correções mais recentes.

#### S40 · Instalador único (.exe)

Melhoria · prioridade média · esforço grande

Instalador único (etapa 9 do plano, com Tauri) que já traz Python e bibliotecas, cria atalho, abre o sistema em janela própria, sem a janela preta do terminal, e se atualiza sozinho. Hoje a instalação exige Python 3.12 instalado e internet na primeira vez. Complementa o item 32.

**Por que ajuda:** Instalação em minutos em qualquer computador e sem o risco de encerrar o sistema ao fechar o terminal.

### Código e testes

#### S41 · Testes automáticos no GitHub

Sugestão · prioridade alta · esforço pequeno

Rodar a cada envio ao GitHub (GitHub Actions) os testes Python, os testes de tela com Playwright e o scripts/verificar_segredos.py, com aviso quando algo quebrar. Hoje os testes rodam só à mão, e os de tela exigem instalar o Playwright antes.

**Por que ajuda:** Uma mudança que quebra outra parte é descoberta na hora, e não pelo usuário no meio de um levantamento.

#### S42 · Precisão conferida a cada versão

Sugestão · prioridade média · esforço médio

Guardar 2 ou 3 plantas reais com gabarito conferido (item 16) e rodar a medição de precisão a cada versão, comparando precisão, recall e F1 com a versão anterior; não publicar se piorar. As plantas de cliente ficam fora do GitHub.

**Por que ajuda:** Garante que melhorar um equipamento não piora outro sem ninguém ver.

#### S43 · Dividir o app.py

Sugestão · prioridade média · esforço médio

Separar o bauen/app.py (cerca de 980 linhas e 73 KB, com boa parte das rotas) em arquivos por assunto, como já foi feito com o levantamento (survey/routes.py): projetos, plantas, marcações, busca, catálogo e exportação.

**Por que ajuda:** Fica mais fácil e seguro mexer numa parte sem quebrar outra, inclusive para a IA que ajuda a programar.

#### S44 · Versões das bibliotecas travadas

Sugestão · prioridade média · esforço pequeno

Travar a versão exata de todas as bibliotecas (arquivo de trava com hashes) e testar as versões novas do Python (3.13 e 3.14). Hoje Pillow, numpy e OpenCV aceitam faixas de versão, e uma versão nova publicada pode quebrar uma instalação nova de um dia para o outro.

**Por que ajuda:** Toda instalação fica igual à que foi testada.

#### S45 · Verificador automático de código

Sugestão · prioridade baixa · esforço pequeno

Adotar um verificador automático (ruff no Python, ESLint no JavaScript) e escrever uma instrução por linha no código novo; hoje muitas linhas juntam várias instruções, o que dificulta ler e revisar as mudanças.

**Por que ajuda:** Pega erros simples antes de rodar e deixa as revisões de código mais claras.

#### S46 · Pastas e documentos antigos

Sugestão · prioridade baixa · esforço pequeno

Alinhar o nome da pasta do projeto à versão (a pasta se chama v0.10.3 e o sistema está na 0.19.0) e mover para docs/historico os ATUALIZACAO_0.13.1 a 0.17.0 e os relatórios VALIDACAO antigos, deixando na raiz só o que o usuário usa.

**Por que ajuda:** Menos confusão sobre qual é a versão atual e qual documento vale.

### Futuro

#### S47 · Próximas disciplinas

Sugestão · prioridade baixa · esforço grande

Planejar a volta das outras disciplinas da Bauen (CFTV, SCA, RCE, AUT) pela estrutura que já existe (bauen/scope.py), uma de cada vez, com catálogo, referências, regras do Inspetor e exportação próprios, começando pela de maior demanda. Complementa o item 10.

**Por que ajuda:** Leva o sistema aos outros orçamentos da empresa aproveitando o motor pronto.

#### S48 · Vários projetistas no mesmo projeto

Sugestão · prioridade baixa · esforço grande

Estudar o trabalho em equipe no mesmo projeto: servidor na rede interna ou sincronização pelo Supabase, com login, permissões e trava por planta. Hoje cada computador tem seus dados e o projeto passa de um para outro pelo arquivo .qto.

**Por que ajuda:** Projetos grandes podem ser divididos entre pessoas sem juntar arquivos à mão.

#### S49 · Tempo e produtividade

Nova opção · prioridade baixa · esforço pequeno

Registrar o tempo gasto em cada projeto (levantamento automático, revisão e exportação) e a quantidade de pontos, para comparar com o levantamento manual.

**Por que ajuda:** Mostra com números o ganho do sistema e ajuda a prever prazos de proposta.

#### S50 · Conferência pela NBR 17240

Sugestão · prioridade baixa · esforço grande

Avaliar checagens opcionais baseadas na NBR 17240, como distância máxima até o acionador mais próximo e área coberta por detector conforme a altura do teto, mostradas como alertas de projeto, sem mudar a contagem.

**Por que ajuda:** A Bauen encontra falhas do projeto de terceiros antes de orçar e pode oferecer isso como diferencial.
