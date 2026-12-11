@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Testes BAUEN Quantitativos
if not exist logs mkdir logs
call "%~dp0AMBIENTE.bat"
if errorlevel 1 exit /b 1
if not exist "%BQ_READY%" (
 echo Ambiente nao encontrado. Execute INSTALAR.bat primeiro.
 pause
 exit /b 1
)
echo Executando a suite Python completa. Nao altera os levantamentos.
"%BQ_PY%" -m unittest discover -s tests -p "test_*.py" -v >logs\testes.log 2>&1
set "TEST_EXIT=%ERRORLEVEL%"
type logs\testes.log
echo.
if "%TEST_EXIT%"=="0" (
 echo Testes Python concluidos com sucesso.
) else (
 echo Um ou mais testes falharam. Envie logs\testes.log.
)
pause
exit /b %TEST_EXIT%
