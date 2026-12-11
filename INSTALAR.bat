@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title BAUEN Quantitativos - Instalacao
set "BQ_NOPAUSE=%~1"
call "%~dp0AMBIENTE.bat"
if errorlevel 1 goto config_failed
py -3.12 -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8" >nul 2>&1
if not errorlevel 1 (
 set "BAUEN_PY=py -3.12"
 goto python_ok
)
python -c "import sys,struct; assert sys.version_info[:2]==(3,12) and struct.calcsize('P')==8" >nul 2>&1
if not errorlevel 1 (
 set "BAUEN_PY=python"
 goto python_ok
)
echo Python 3.12 de 64 bits nao encontrado.
goto error_exit
:python_ok
%BAUEN_PY% -c "import os,pathlib,tempfile,sys; p=pathlib.Path.cwd().resolve(); t=pathlib.Path(tempfile.gettempdir()).resolve(); sys.exit(1 if p==t or t in p.parents or any('.zip' in x.lower() for x in p.parts) else 0)"
if errorlevel 1 goto extract
if not exist "requirements.txt" goto extract
if not exist "bauen\app.py" goto extract
if not exist logs mkdir logs
if not exist logs goto config_failed
if not exist "%BQ_TMP%" mkdir "%BQ_TMP%"
if not exist "%BQ_TMP%" goto config_failed
set "TEMP=%BQ_TMP%"
set "TMP=%BQ_TMP%"
set "LOG=%CD%\logs\instalacao.log"
if exist "%BQ_READY%" del /q "%BQ_READY%"
echo ================================================================
echo BAUEN QUANTITATIVOS - INSTALACAO - COMPATIBILIDADE PYTHON STORE
echo Ambiente: %BQ_ENV%
echo ================================================================
echo Criando ou verificando ambiente Python...
%BAUEN_PY% -m venv "%BQ_ENV%" >"%LOG%" 2>&1
if errorlevel 1 goto failed
if not exist "%BQ_PY%" (
 >>"%LOG%" echo ERRO: executavel do ambiente virtual nao foi criado no caminho esperado.
 goto failed
)
"%BQ_PY%" -c "import sys; print(sys.executable)" >>"%LOG%" 2>&1
if errorlevel 1 goto failed
echo Instalando bibliotecas, inclusive OCR e ONNX Runtime...
"%BQ_PY%" -m pip install --disable-pip-version-check -r requirements.txt >>"%LOG%" 2>&1
if errorlevel 1 goto failed
"%BQ_PY%" -m pip check >>"%LOG%" 2>&1
if errorlevel 1 goto failed
"%BQ_PY%" -c "from bauen.app import create_app; import waitress,onnxruntime; from bauen.code_ocr import engine; engine(); print('Verificacao OK com OCR local')" >>"%LOG%" 2>&1
if errorlevel 1 goto failed
>"%BQ_READY%" echo OK
if not exist "%BQ_READY%" goto failed
echo.
echo INSTALACAO CONCLUIDA. Abra INICIAR_BAUEN_QUANTITATIVOS.bat.
if /i not "%BQ_NOPAUSE%"=="--quiet" pause
exit /b 0
:extract
echo ERRO: extraia TODO o ZIP antes de executar.
echo Clique com o botao direito no ZIP, Extrair Tudo, escolha C:\BAUEN.
goto error_exit
:config_failed
echo ERRO: nao foi possivel preparar as pastas de instalacao.
goto error_exit
:failed
echo A INSTALACAO NAO FOI CONCLUIDA. Diagnostico:
powershell -NoProfile -Command "Get-Content -LiteralPath $env:LOG -Tail 30" 2>nul
if errorlevel 1 type "%LOG%"
echo Envie o arquivo logs\instalacao.log.
:error_exit
if /i not "%BQ_NOPAUSE%"=="--quiet" pause
exit /b 1
