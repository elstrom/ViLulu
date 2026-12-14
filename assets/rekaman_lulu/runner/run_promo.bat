@echo off
cd /d "C:/AI/ViLulu/assets/rekaman_lulu"
echo. | "C:/Users/danra/miniconda3/python.exe" runner/rekam_lulu.py input/promo_kue_3menit.json --run > output/work/promo_log.txt 2>&1
echo SELESAI >> output/work/promo_log.txt
