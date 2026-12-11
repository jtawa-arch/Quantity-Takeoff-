@echo off
rem Ambiente fora do AppData: evita redirecionamento da Microsoft Store.
if not defined USERPROFILE exit /b 1
set "BQ_ENV=%USERPROFILE%\BQ16R"
set "BQ_PY=%BQ_ENV%\Scripts\python.exe"
set "BQ_READY=%BQ_ENV%\bq-ready-0162.txt"
set "BQ_TMP=%USERPROFILE%\BQT16R"
exit /b 0
