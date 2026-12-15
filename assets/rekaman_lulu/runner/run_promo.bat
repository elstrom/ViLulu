@echo off
cd /d "%~dp0.."
set PY=%USERPROFILE%\miniconda3\python.exe
if not exist "%PY%" set PY=python
if not exist "output\work" mkdir "output\work"
echo. | "%PY%" runner/rekam_lulu.py input/promo_kue_3menit.json --run > output/work/promo_log.txt 2>&1
echo SELESAI >> output/work/promo_log.txt
