@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>&1 && (set "PY=python") || (set "PY=py")
%PY% install_service.py
if errorlevel 1 goto end
echo.
echo  Langkah terakhir (sekali saja, tidak perlu coding):
echo    1) Di halaman yang baru terbuka: aktifkan "Developer mode"
echo    2) Klik "Load unpacked"
echo    3) Pilih folder:  %~dp0..
echo.
start "" chrome.exe "chrome://extensions" 2>nul
:end
echo.
pause
