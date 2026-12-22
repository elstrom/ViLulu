@echo off
cd /d "%~dp0"

REM Determine Python executable - try common locations
set "PY="
if exist "D:/Miniconda/python.exe" set "PY=D:/Miniconda/python.exe"
if not defined PY if exist "%USERPROFILE%/miniconda3/python.exe" set "PY=%USERPROFILE%/miniconda3/python.exe"
if not defined PY if exist "C:/laragon/bin/python/python-3.13/python.exe" set "PY=C:/laragon/bin/python/python-3.13/python.exe"
if not defined PY if exist "%LOCALAPPDATA%/Programs/Python/Python313/python.exe" set "PY=%LOCALAPPDATA%/Programs/Python/Python313/python.exe"
if not defined PY if exist "%LOCALAPPDATA%/Programs/Python/Python312/python.exe" set "PY=%LOCALAPPDATA%/Programs/Python/Python312/python.exe"
if not defined PY if exist "%LOCALAPPDATA%/Programs/Python/Python311/python.exe" set "PY=%LOCALAPPDATA%/Programs/Python/Python311/python.exe"
if not defined PY if exist "%LOCALAPPDATA%/Programs/Python/Python310/python.exe" set "PY=%LOCALAPPDATA%/Programs/Python/Python310/python.exe"
if not defined PY if exist "%LOCALAPPDATA%/Programs/Python/Python39/python.exe" set "PY=%LOCALAPPDATA%/Programs/Python/Python39/python.exe"
if not defined PY for /f "delims=" %%a in ('where python.exe 2^>nul') do set "PY=%%a"
if not defined PY (
    echo [ERROR] Python not found. Please install Python 3.10+ and ensure it's in PATH.
    pause
    exit /b 1
)

REM Kill any existing ViLulu processes on ports 2090, 8765, 2199
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":2090 :8765 :2199"') do (
    taskkill /F /PID %%p >nul 2>&1
)

REM Start the main ViLulu server (main.py) which launches all subsystems including VTS, OBS, Dashboard
echo [INFO] Starting ViLulu main server...
start "ViLulu Main Server" "%PY%" main.py --port 2090 --mode live_streaming

REM Give it a moment to start
timeout /t 3 >nul

REM Then start the Slint Control Hub dashboard
echo [INFO] Starting Slint Control Hub...
if exist "D:/Miniconda/pythonw.exe" (
    start "" "D:/Miniconda/pythonw.exe" frontend/dashboard/dashboard.py
) else if exist "%USERPROFILE%/miniconda3/pythonw.exe" (
    start "" "%USERPROFILE%/miniconda3/pythonw.exe" frontend/dashboard/dashboard.py
) else if exist "C:/laragon/bin/python/python-3.13/pythonw.exe" (
    start "" "C:/laragon/bin/python/python-3.13/pythonw.exe" frontend/dashboard/dashboard.py
) else (
    start "" pythonw frontend/dashboard/dashboard.py
)

echo.
echo ViLulu started. Check dashboard at http://127.0.0.1:2090/dashboard
echo VTS WebSocket: ws://127.0.0.1:8001 (ensure VTube Studio is running with ViLuluController plugin)
echo OBS WebSocket: ws://127.0.0.1:4455
echo.
pause