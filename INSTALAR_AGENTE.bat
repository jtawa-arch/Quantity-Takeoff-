@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title BAUEN Quantitativos - Agente de IA (opcional)
set "BQ_NOPAUSE=%~1"
call "%~dp0AMBIENTE.bat"
if errorlevel 1 goto failed
if not exist "%BQ_PY%" goto missing
echo Instalando o pacote do agente de IA. E opcional e nao envia nada por si so.
"%BQ_PY%" -m pip install --disable-pip-version-check -r requirements-agente.txt
if errorlevel 1 goto failed
"%BQ_PY%" -c "import anthropic; print('Pacote pronto: versao', anthropic.__version__)"
if errorlevel 1 goto failed
echo.
echo Falta a credencial do servico. Veja "Agente de IA" no README.md.
echo Depois, feche e abra o BAUEN Quantitativos.
if /i not "%BQ_NOPAUSE%"=="--quiet" pause
exit /b 0
:missing
echo Execute INSTALAR.bat antes.
if /i not "%BQ_NOPAUSE%"=="--quiet" pause
exit /b 1
:failed
echo ERRO: o pacote nao foi instalado. Confira a internet e tente de novo.
if /i not "%BQ_NOPAUSE%"=="--quiet" pause
exit /b 1
