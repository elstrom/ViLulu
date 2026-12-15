@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"

set PORT=8765
set URL=http://127.0.0.1:%PORT%
set PY=%USERPROFILE%\miniconda3\python.exe
if not exist "%PY%" set PY=python
set LOG_DIR=output\logs
set LOG_FILE=%LOG_DIR%\uvicorn.log
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"

title Lulu Motion ^& Timeline Studio

echo ============================================
echo  BUKA LULU MOTION ^& TIMELINE STUDIO
echo ============================================
echo.

echo Menghentikan server lama di port %PORT% (jika ada)...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":%PORT%" ^| findstr "LISTENING"') do taskkill /F /PID %%a >nul 2>&1

echo Menjalankan server (log: %LOG_FILE%)...
start "Lulu Studio Server" /min cmd /c ""%PY%" -m uvicorn studio.server:app --host 127.0.0.1 --port %PORT% >> "%LOG_FILE%" 2>&1"
timeout /t 2 /nobreak >nul

netstat -aon | findstr ":%PORT%" | findstr "LISTENING" >nul
if errorlevel 1 goto gagal

where msedge >nul 2>&1
if errorlevel 1 goto fallback
start "" msedge --app=%URL%
goto selesai

:fallback
echo Edge tidak ditemukan, membuka browser default...
start "" %URL%

:selesai
echo.
echo Studio berjalan di %URL%
echo Tutup jendela "Lulu Studio Server" untuk menghentikan server.
echo.
pause
exit /b 0

:gagal
echo.
echo Server gagal berjalan di port %PORT%.
echo Detail error sudah dicatat di: %LOG_FILE%
if exist "%LOG_FILE%" powershell -NoProfile -Command "Get-Content -Path '%LOG_FILE%' -Tail 20"
pause
exit /b 1
