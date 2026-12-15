@echo off
title Lulu Motion & Timeline Studio
cd /d "%~dp0"
echo Menjalankan Lulu Motion & Timeline Studio...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8765" ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1
start "Lulu Studio Server" /min cmd /c "python -m uvicorn studio.server:app --host 127.0.0.1 --port 8765"
timeout /t 2 /nobreak >nul
start "" msedge --app=http://127.0.0.1:8765
if errorlevel 1 (
    start "" http://127.0.0.1:8765
)
