@echo off
setlocal
cd /d "%~dp0"
title ViLulu - Start All

set "PY="
if exist "D:\Miniconda\python.exe" set "PY=D:\Miniconda\python.exe"
if not defined PY if exist "%USERPROFILE%\miniconda3\python.exe" set "PY=%USERPROFILE%\miniconda3\python.exe"
if not defined PY if exist "C:\laragon\bin\python\python-3.13\python.exe" set "PY=C:\laragon\bin\python\python-3.13\python.exe"
if not defined PY where python >nul 2>&1
if not defined PY if not errorlevel 1 set "PY=python"

if not defined PY (
    echo.
    echo [GAGAL] Python tidak ditemukan. Pasang Python 3.10+ atau tambahkan ke PATH.
    echo.
    pause
    exit /b 1
)

echo Menggunakan Python: %PY%
echo.
"%PY%" core\scripts\start_all.py
set "RC=%ERRORLEVEL%"

echo.
if not "%RC%"=="0" (
    echo [GAGAL] Ada komponen yang tidak siap. Alasannya ada di atas dan di data\logs\startup.log
    pause
    exit /b %RC%
)

echo Semua komponen siap. Log lengkap: data\logs\startup.log
exit /b 0
