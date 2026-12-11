@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
title BAUEN Quantitativos
call "%~dp0AMBIENTE.bat"
if errorlevel 1 goto failed
if not exist "%BQ_PY%" goto install
if not exist "%BQ_READY%" goto install
"%BQ_PY%" -c "import pathlib,tempfile,sys; p=pathlib.Path.cwd().resolve(); t=pathlib.Path(tempfile.gettempdir()).resolve(); sys.exit(1 if p==t or t in p.parents or any('.zip' in x.lower() for x in p.parts) else 0)"
if errorlevel 1 goto install
"%BQ_PY%" -c "import flask,waitress,fitz,cv2,onnxruntime,rapidocr; from bauen.app import create_app" >nul 2>&1
if errorlevel 1 goto install
goto start
:install
call "%~dp0INSTALAR.bat" --quiet
if errorlevel 1 goto failed
:start
echo O navegador deve abrir automaticamente: http://127.0.0.1:8765
echo Mantenha esta janela aberta. Ctrl+C encerra o sistema.
"%BQ_PY%" -u run.py %*
set "BQ_EXIT=%ERRORLEVEL%"
echo Sistema encerrado. Codigo: %BQ_EXIT%
pause
exit /b %BQ_EXIT%
:failed
echo Nao foi possivel iniciar. Envie o diagnostico acima.
pause
exit /b 1
