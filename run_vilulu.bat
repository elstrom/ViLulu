@echo off
setlocal
cd /d "%~dp0"

set "PY_EXE=C:\Users\danra\miniconda3\python.exe"
if not exist "%PY_EXE%" (
    set "PY_EXE=python"
)
set "PYTHONPATH=%~dp0core\scripts;%~dp0core;%PYTHONPATH%"

for /f "delims=" %%T in ('cloudflared tunnel token delta.lulabid.com 2^>nul') do set "CF_TOKEN=%%T"
if defined CF_TOKEN (
    start /b "" cloudflared tunnel run --url http://127.0.0.1:8080 --token %CF_TOKEN% >nul 2>&1
)

:LOOP
cls
if exist "data\logs\vilulu.log" type nul > "data\logs\vilulu.log"
echo ===================================================
echo   ViLulu - AI Live Stream Shopping Agent
echo   Dashboard : http://127.0.0.1:8080/dashboard
echo   Public URL: https://delta.lulabid.com/dashboard
echo   Tekan Ctrl+C lalu [R] untuk Restart, [Q] Keluar
echo ===================================================
echo.

"%PY_EXE%" main.py %*
if "%errorlevel%"=="42" goto LOOP

echo.
echo [INFO] ViLulu berhenti.
choice /c RQ /n /m "Tekan [R] untuk Mulai Ulang (Restart) atau [Q] untuk Keluar: "
if errorlevel 2 goto END
if errorlevel 1 goto LOOP

:END
endlocal
