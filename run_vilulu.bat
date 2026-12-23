@echo off
setlocal
cd /d "%~dp0"

REM Locate pythonw.exe (windowless) so NO console window is created
set "PYW="
if exist "D:/Miniconda/pythonw.exe" set "PYW=D:/Miniconda/pythonw.exe"
if not defined PYW if exist "%USERPROFILE%/miniconda3/pythonw.exe" set "PYW=%USERPROFILE%/miniconda3/pythonw.exe"
if not defined PYW if exist "%USERPROFILE%/anaconda3/pythonw.exe" set "PYW=%USERPROFILE%/anaconda3/pythonw.exe"
if not defined PYW if exist "C:/laragon/bin/python/python-3.13/pythonw.exe" set "PYW=C:/laragon/bin/python/python-3.13/pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%/Programs/Python/Python313/pythonw.exe" set "PYW=%LOCALAPPDATA%/Programs/Python/Python313/pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%/Programs/Python/Python312/pythonw.exe" set "PYW=%LOCALAPPDATA%/Programs/Python/Python312/pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%/Programs/Python/Python311/pythonw.exe" set "PYW=%LOCALAPPDATA%/Programs/Python/Python311/pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%/Programs/Python/Python310/pythonw.exe" set "PYW=%LOCALAPPDATA%/Programs/Python/Python310/pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%/Programs/Python/Python39/pythonw.exe" set "PYW=%LOCALAPPDATA%/Programs/Python/Python39/pythonw.exe"
if not defined PYW for /f "delims=" %%a in ('where pythonw.exe 2^>nul') do set "PYW=%%a"
if not defined PYW (
    echo [ERROR] pythonw.exe not found. Install Python 3.10+ and ensure it is in PATH.
    pause
    exit /b 1
)

REM Stop stale ViLulu-owned listeners only (2090 web, 8765 live2d bridge, 2199 MCP bridge)
for /f "tokens=5" %%p in ('netstat -ano ^| findstr "LISTENING" ^| findstr ":2090 :8765 :2199"') do (
    taskkill /F /PID %%p >nul 2>&1
)

REM Launch ONLY the Slint Control Hub in background (pythonw, no console).
REM The server (main.py) is NOT started here - it starts only when you click "Start Server" in Slint.
start "" "%PYW%" "frontend\dashboard\dashboard.py"

exit /b 0
