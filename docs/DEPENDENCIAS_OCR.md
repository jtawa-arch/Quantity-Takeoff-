# Dependências do leitor local de códigos

- RapidOCR 3.10.0: https://github.com/RapidAI/RapidOCR
- ONNX Runtime 1.23.2: https://github.com/microsoft/onnxruntime
- Instalação/modelos: https://rapidai.github.io/RapidOCRDocs/main/en/install_usage/rapidocr/install/
- Licenças e atribuições dos modelos: https://rapidai.github.io/RapidOCRDocs/main/en/model_license/

Os modelos pré-treinados são instalados pelo wheel RapidOCR, não enviados a um
serviço de leitura. A instalação depende de internet. As licenças e atribuições
dos respectivos pacotes acompanham suas instalações. Nenhuma rede foi treinada
com os PDFs deste projeto. Os scores do OCR não são precisão de levantamento.

O instalador verifica a importação do leitor e a presença do modelo local. Foi
executado em Linux/Python 3.12.14; instalação nativa Windows/Python 3.14 não foi
validada. A rotina anterior Validar textos mantém seu OCR Tesseract separado;
a nova busca Símbolo + texto usa RapidOCR.
