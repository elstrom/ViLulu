@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=%USERPROFILE%/miniconda3/python.exe
if not exist "%PY%" set PY=python
set SKENARIO=%~1
if "%SKENARIO%"=="" set SKENARIO=input/promo_kue_3menit.json
echo ============================================
echo  REKAM LULU - tanpa OBS
echo  Pastikan Windows default playback = CABLE Input
echo  dan VTube Studio aktif dengan Virtual Camera ON
echo ============================================
"%PY%" runner/rekam_lulu.py "%SKENARIO%" --run || goto gagal
echo.
echo Selesai. Hasil ada di folder output.
pause
exit /b 0
:gagal
echo.
echo Gagal. Baca pesan di atas.
pause
exit /b 1
