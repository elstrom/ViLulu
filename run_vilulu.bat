@echo off
cd /d "%~dp0"

if exist "D:/Miniconda/pythonw.exe" (
    start "" "D:/Miniconda/pythonw.exe" frontend/dashboard/dashboard.py
) else if exist "%USERPROFILE%/miniconda3/pythonw.exe" (
    start "" "%USERPROFILE%/miniconda3/pythonw.exe" frontend/dashboard/dashboard.py
) else if exist "C:/laragon/bin/python/python-3.13/pythonw.exe" (
    start "" "C:/laragon/bin/python/python-3.13/pythonw.exe" frontend/dashboard/dashboard.py
) else (
    start "" pythonw frontend/dashboard/dashboard.py
)

exit