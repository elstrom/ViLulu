@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
cd /d "%~dp0"
set PY=%USERPROFILE%\miniconda3\python.exe
if not exist "%PY%" set PY=python
set SKENARIO=%~1
if not "%SKENARIO%"=="" goto jalan
:pilih
set N=0
echo ============================================
echo  REKAM LULU - pilih skenario
echo ============================================
for %%F in (input\*.json) do (
  set /a N+=1
  set "PILIH!N!=%%F"
  echo  !N!. %%~nxF
)
if %N%==0 (
  echo Tidak ada file .json di folder input
  pause
  exit /b 1
)
echo.
set /p NOMOR=Pilih nomor (atau q untuk keluar): 
if /i "!NOMOR!"=="q" exit /b 0
set SKENARIO=
for /l %%I in (1,1,%N%) do if "!NOMOR!"=="%%I" set "SKENARIO=!PILIH%%I!"
if "!SKENARIO!"=="" (
  echo Nomor tidak valid
  goto pilih
)
:jalan
echo.
echo Skenario: %SKENARIO%
echo Pastikan Windows default playback = CABLE Input
echo dan VTube Studio aktif dengan Virtual Camera ON
echo.
"%PY%" runner\rekam_lulu.py "%SKENARIO%" --run || goto gagal
echo.
echo Selesai. Hasil ada di folder output.
pause
exit /b 0
:gagal
echo.
echo Gagal. Baca pesan di atas.
pause
exit /b 1
