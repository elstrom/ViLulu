@echo off
setlocal EnableExtensions
chcp 65001 >nul
title Setup ViLulu - Web MCP Bridge dan VB-Cable

set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"
set "BRIDGE=%ROOT%\core\tools\web-mcp-bridge-main"
set "VBZIP=%ROOT%\core\tools\VBCABLE_Driver_Pack46.zip"
set "VBTMP=%TEMP%\vbcable_setup"

echo ============================================
echo   ViLulu - Setup
echo ============================================
echo.

if not exist "%BRIDGE%\manifest.json" goto err_bridge
where python >nul 2>nul
if errorlevel 1 goto err_python

echo [1/3] Menyiapkan launcher Web MCP Bridge...
call "%BRIDGE%\server\install.cmd"
if errorlevel 1 goto err_install
echo [OK] Launcher siap.
echo.

echo [2/3] Memeriksa VB-Cable...
powershell -NoProfile -Command "if (Get-CimInstance Win32_SoundDevice | Where-Object { $_.Name -like '*CABLE*' }) { exit 0 } else { exit 1 }"
if not errorlevel 1 goto vb_ok

if not exist "%VBZIP%" goto err_vbzip
echo VB-Cable belum terpasang. Mengekstrak driver...
powershell -NoProfile -Command "Expand-Archive -LiteralPath '%VBZIP%' -DestinationPath '%VBTMP%' -Force"
if errorlevel 1 goto err_vbzip

echo.
echo Installer VB-Cable akan meminta izin Administrator.
echo Klik YES pada jendela UAC, lalu tunggu sampai selesai.
powershell -NoProfile -Command "Start-Process -FilePath '%VBTMP%\VBCABLE_Setup_x64.exe' -Verb RunAs -Wait"

powershell -NoProfile -Command "if (Get-CimInstance Win32_SoundDevice | Where-Object { $_.Name -like '*CABLE*' }) { exit 0 } else { exit 1 }"
if not errorlevel 1 goto vb_ok

echo.
echo [!] VB-Cable terpasang, tetapi belum terdeteksi.
echo     RESTART PC Anda, lalu jalankan SETUP.bat sekali lagi.
echo.
pause
exit /b 1

:vb_ok
echo [OK] VB-Cable siap.
echo.

echo [3/3] Memasang extension di browser...
echo %BRIDGE%| clip
echo Folder extension sudah disalin ke clipboard.
echo.
echo Lakukan langkah berikut di browser yang terbuka:
echo   1. Nyalakan "Developer mode" di pojok kanan atas.
echo   2. Klik "Load unpacked".
echo   3. Tempel path (Ctrl+V) atau pilih folder:
echo      %BRIDGE%
echo.
start "" "chrome://extensions"
echo Jika browser tidak terbuka, ketik chrome://extensions atau edge://extensions di address bar.
echo.
pause
echo.
echo Cek terakhir: klik ikon Web MCP Bridge di browser.
echo Jika tertulis "Puente conectado" dengan titik hijau, setup berhasil.
echo Jika tertulis "Puente apagado", klik Start di popup.
echo.
echo Jika baru pertama kali install VB-Cable, RESTART PC sebelum memakai ViLulu.
echo.
pause
exit /b 0

:err_bridge
echo [X] Folder bridge tidak ditemukan:
echo     %BRIDGE%
pause
exit /b 1

:err_python
echo [X] Python belum terpasang atau belum masuk PATH.
echo Install Python 3.9 atau lebih baru dari python.org, centang "Add Python to PATH", lalu jalankan ulang.
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:err_install
echo [X] Launcher gagal dipasang. Lihat pesan error di atas.
pause
exit /b 1

:err_vbzip
echo [X] Gagal mengekstrak VBCABLE_Driver_Pack46.zip.
echo Pastikan file ada di core\tools.
pause
exit /b 1
