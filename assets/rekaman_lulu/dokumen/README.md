# Rekam Lulu (sistem terpisah)

Folder ini berisi sistem rekaman mandiri untuk Lulu. Sistem utama ViLulu tidak diubah.

## Prinsip
- Berjalan sebagai proses terpisah. Tidak mengimpor modul core ViLulu dan tidak menyentuh file di assets/obs.
- Mode default adalah dry-run: hanya membaca dan memvalidasi JSON, lalu menampilkan rencana. Rekaman sungguhan hanya jalan dengan flag --run.
- Tidak mengubah scene collection, profil, atau folder rekam OBS. Setelah selesai, file hasil dipindah dari lokasi default OBS ke folder output, memakai path yang dikembalikan OBS saat StopRecord.
- Jangan dijalankan saat siaran utama sedang merekam, supaya tidak bentrok.

## Struktur
- dokumen/README.md : dokumen ini
- input/ : file JSON skenario (gerakan dan suara)
- input/audio/ : file wav untuk suara Lulu per segmen
- output/ : hasil rekaman
- runner/rekam_lulu.py : runner

## Format JSON skenario
Satu file JSON = satu video. Field utama:
- nama : nama video
- durasi_detik : total panjang video
- segmen : daftar kejadian, tiap item berisi
  - mulai dan selesai : waktu dalam detik
  - scene : nama scene OBS, misalnya Main Host
  - gerakan : nama hotkey VTube Studio (opsional)
  - suara : nama file wav di input/audio (opsional, kosong berarti senyap)

Aturan: segmen tanpa suara membuat mulut diam. Dua segmen suara tidak boleh tumpang tindih.

## Cara pakai
1. Taruh file wav suara di input/audio.
2. Taruh file JSON skenario di input.
3. Cek rencana dulu: python runner/rekam_lulu.py input/nama_file.json
4. Rekam sungguhan: python runner/rekam_lulu.py input/nama_file.json --run
5. Hasil ada di output.

## Syarat
- OBS berjalan dengan WebSocket server aktif (default port 4455).
- VTube Studio berjalan dengan API aktif, dan hotkey gerakan sudah dibuat dengan nama yang sama.
- Python 3 dan paket websocket-client terpasang.
- Suara diputar ke device playback default Windows. Set default ke CABLE Input sebelum rekam, lalu kembalikan setelah selesai.