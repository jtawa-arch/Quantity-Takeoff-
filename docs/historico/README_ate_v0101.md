# BAUEN Quantitativos v0.10.1 — ações contextuais e barra ajustável

Consulte **LEIA_PRIMEIRO_v0.10.1.txt** para atualizar e preservar seus projetos.
As seis ações de gerenciamento aparecem junto à seleção. Arraste a borda esquerda
do painel de resultados para ajustar sua largura; a preferência fica salva no navegador.

---

# BAUEN Quantitativos v0.10.0 — interface minimalista

Consulte **LEIA_PRIMEIRO_v0.10.0.txt** para atualizar e preservar a pasta `data`.
Projetos em painel sob demanda, ferramentas agrupadas, busca de ações por Ctrl+K,
planta ampliada e quantitativos à direita. Ctrl+Z/Y/S e marcações preservados.
A versão aparece no menu de ajustes do canto superior direito.

Os registros abaixo descrevem versões anteriores e seus motores.

---

# Correção v0.9.2

Consulte **LEIA_PRIMEIRO_v0.9.2.txt**: botões da barra lateral corrigidos, inclusive no modo foco e com biblioteca vazia.

---

# Atualização v0.9.1

Consulte **LEIA_PRIMEIRO_v0.9.1.txt**. Ctrl+Z desfaz, Ctrl+Y refaz e Ctrl+S confirma o salvamento. Quantidades e ocorrências ficam no painel lateral direito.

---

# Atualização v0.9.0

Consulte **LEIA_PRIMEIRO_v0.9.0.txt** para instalação, preservação dos projetos e marcação manual.

Interface alinhada à referência BAUEN, visualizador maior, modo foco, contagem manual contínua, desfazer e excluir pontos. A biblioteca e o motor anteriores foram preservados.

---

> **Atualização v0.7.2 (Nomenclaturas):** consulte `LEIA_PRIMEIRO_v0.7.2.md`. Validação opcional de TM1/TM2/W e códigos cadastrados, OCR seletivo para letras vetoriais, conciliação com símbolos, revisão de conflitos e deduplicação. Acervo ampliado para 20 pranchas. O reconhecimento híbrido anterior permanece intacto.

> **Atualização v0.7.1 (Acervo técnico):** consulte `LEIA_PRIMEIRO_v0.7.1.md` para o histórico da versão anterior, que incorporou 17 pranchas.

> **Atualização v0.7.0 (Design):** consulte `LEIA_PRIMEIRO_v0.7.0.md`. A interface foi redesenhada. O motor de reconhecimento e o banco permanecem os mesmos da v0.6.1.

> **Atualização v0.6.1:** consulte `LEIA_PRIMEIRO_v0.6.1.md` para a biblioteca nova. O motor híbrido é o da v0.6.0.

# BAUEN Quantitativos — versão v0.7.2, motor híbrido + validação textual

**Versão do aplicativo:** 0.7.2. **Motor de reconhecimento híbrido:** preservado da v0.6.1, com etapa adicional opcional de nomenclatura. Ferramenta independente de levantamento quantitativo assistido de PDFs e DXF, instalada localmente no Windows. Não altera o BAUEN Orçamentos.

## Instalação e preservação dos seus levantamentos

1. **Faça cópia integral da pasta `data` da versão antiga com o programa fechado**. O banco `quantitativos.sqlite3` sozinho não basta: mantenha também `data/files/` e demais subpastas.
2. Extraia este ZIP em pasta **nova**, por exemplo `C:\BAUEN_Quantitativos_v072`.
3. Para usar os levantamentos existentes, copie a pasta `data` anterior inteira para a pasta nova **antes de abrir o programa**. Nunca mescle duas pastas `data` distintas sem backup.
4. Tenha Python **3.12 (64 bits)** instalado. Execute `INSTALAR.bat` e, ao concluir, `INICIAR_BAUEN_QUANTITATIVOS.bat`.
5. Abra `http://127.0.0.1:8765` e confirme **v0.7.2** no cabeçalho.
6. Para verificar o motor, execute `TESTAR_MOTOR.bat` com a versão fechada ou aberta. Ele não altera seus levantamentos.

O instalador requer internet **na primeira instalação** para obter as bibliotecas Python. O processamento de arquivos roda localmente e não exige API paga. Se a pasta `.venv` vier de versão anterior, não a copie: o instalador cria a configuração adequada. Mantenha um backup separado de `data`.

## O que mudou no motor de reconhecimento

- **Busca híbrida de fato:** em PDF executa os detectores **vetorial e visual**, mesmo quando um deles já encontra candidatos. A v0.5.0 usava o visual apenas se o vetorial não retornasse nada.
- **Fusão de evidências:** reúne resultados próximos em coordenadas da página, evita contar a mesma posição duas vezes e registra `evidence` e `method` no histórico da detecção.
- **Símbolos vetoriais e rasterizados misturados:** consegue reunir detecções de ambas as formas numa única planta.
- **Biblioteca de modelos de vários sistemas:** reutiliza tanto traços vetoriais quanto **imagem** de amostras salvas, incluindo de páginas diferentes do mesmo projeto.
- **Amostras únicas também podem ser ensinadas:** o símbolo é salvo na biblioteca mesmo quando a busca na página não encontra outras ocorrências.
- **Prévia de PDF maior:** até 3.600 px na maior dimensão, para preservar mais detalhes de símbolos pequenos, com o impacto correspondente em consumo de memória e armazenamento.
- **Conferência cautelosa:** correspondências muito exatas e coloridas podem ser confirmadas; os casos cinza, preto, ambíguos ou transferidos de outras páginas permanecem **pendentes**, para impedir que uma sugestão fraca vire um quantitativo final.
- **Diagnóstico da contagem:** após uma pesquisa, a interface informa o número bruto de candidatos vetoriais, visuais e os sustentados pelos dois métodos. A soma desses números não corresponde ao total final, porque há sobreposições.

## Como usar

**Pranchas de referência v0.7.2:** o botão **Pranchas (20)** permite escolher uma das 20 folhas técnicas fornecidas e copiá-la para o projeto atual. O acervo guarda nome, revisão, disciplina, prévia, hash SHA-256 e indicadores de vetorização. Uma importação não treina IA, não cria marcações confirmadas nem certifica quantitativos. Ver `biblioteca_pranchas/manifesto.json` e `LEIA_PRIMEIRO_v0.7.2.md`.

1. Crie um projeto e importe as plantas PDF ou DXF.
2. Em PDF, escolha a categoria do equipamento, clique em **Quantificar automaticamente**, marque uma amostra *justa* ao redor do símbolo. Deixe desmarcada a limitação à área visível para procurar na folha inteira.
3. Veja os candidatos e confira especialmente os **pendentes**. O resumo separa quantidades confirmadas de pendentes. O Excel final não deve tratar pendências como dispositivos validados.
4. Marque **Guardar amostra** e repita o procedimento com as demais categorias e variantes de símbolos.
5. Use **Biblioteca de símbolos** para buscar várias categorias na página. Os novos candidatos da biblioteca ficam pendentes, inclusive se vierem de outros arquivos.
6. Para DXF e DWG convertido, use as informações de blocos, layers e atributos para contagem. DWG requer conversão apropriada para DXF antes da leitura.
7. Corrija símbolos fora da planta, legendas e sobreposições antes de exportar.

Não há limite de oito categorias de equipamentos. A biblioteca admite vários modelos; uma execução em lote aceita até 60 amostras para controlar memória e duração.

## Testes e limitações

**Validação do motor:** 19 verificações automatizadas passaram no ambiente de desenvolvimento. Um PDF controlado contendo **2 símbolos vetoriais e 2 cópias rasterizadas** retornou **2 no mecanismo anterior** e **4 no híbrido**, sem duplicidade. O PDF Lorena, com a amostra azul de referência, retornou 8 candidatos; 2 contaram com evidência dos dois detectores. Para a amostra verde: 34 candidatos, com 4 sobreposições de evidência. Esses valores **não representam quantitativos certificados**.

**UBT:** o PDF do térreo contém 119.097 caminhos e o do 1º pavimento contém 54.653; ambos foram abertos e decodificados pelo leitor vetorial. Isso **não certifica** a contagem dos equipamentos dessas plantas, pois não existe gabarito completo de todas as categorias fornecido com os PDFs.

O navegador, a instalação BAT, o fluxo completo da API e o Windows não foram executados neste ambiente porque as dependências Flask/Waitress não estavam disponíveis e a instalação da rede falhou. A compilação Python e a verificação JavaScript passaram. Use `TESTAR_MOTOR.bat` no computador de destino e reporte a mensagem de erro caso o aplicativo não inicie.

**Não é um detector universal treinado por IA.** Símbolos inéditos com aparência totalmente diferente ainda exigem ensiná-los ou dispor de exemplos anotados para treinamento. O botão **Piloto IA** permite coletar positivos e negativos e exportar um conjunto de treinamento, mas não executa treinamento nem adiciona um modelo neural automaticamente. Não foi possível treinar um modelo confiável somente com os três PDFs disponibilizados, sem rótulos completos e gabaritos. Não há medição automática de cabos, trechos lineares e quantitativos aprovados sem revisão.

O reconhecimento por imagem pode ser mais demorado em folhas A0 densas. Para detalhes pequenos ou de contraste fraco, selecione um símbolo sem textos, tubulações ou itens vizinhos. Amostras de geometrias diferentes para a mesma categoria podem ser ensinadas separadamente.

## Dependências, dados e privacidade

- Requer Python 3.12 e bibliotecas de `requirements.txt` (`Flask`, `waitress`, `PyMuPDF`, `OpenCV`, `ezdxf`, `Pillow`, `numpy`, `openpyxl`).
- Banco local em `data/quantitativos.sqlite3`, arquivos em `data/files`, sem envio automático à nuvem.
- Serviço configurado para loopback (`127.0.0.1`), **não adequado ainda a multiusuário/rede sem autenticação e testes adicionais**.
- API e exportação continuam separados do BAUEN Orçamentos.

Para a arquitetura e histórico: `docs/ARQUITETURA.md` e `RELATORIO_VALIDACAO_v0.6.0.md`.
