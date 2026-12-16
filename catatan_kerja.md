
## Update 2026-12-16
- [selesai] Dashboard tidak lagi memutar audio_pcm lokal (penyebab kalimat ganda): dashboard.js, flag DASHBOARD_LOCAL_AUDIO=false.
- [selesai] Bobot idle saat override EXP diturunkan dari 0.8 ke 0.15 (motion_director.py).
- [selesai] Bisikan admin tidak lagi masuk dua kali (server.py, hapus add_whisper ganda).
- [belum] Bisikan masih menunggu worker selesai bicara (worker_loop cek is_speaking). Butuh barge-in untuk prioritas admin.
- [belum] VTubeStudioCam: sumber kamera ada di frontend/web/server.py:491 (dshow video=VTubeStudioCam). Perlu cek apakah overlay web memakai sumber ini.
- [belum] Log tambahan yang diminta belum dipasang.
- [selesai] VTubeStudioCam: dashboard_history.js sekarang memakai /api/vts_stream.mjpg (kamera asli). Sebelumnya /api/vts_frame.jpg membaca frame.jpg yang tidak punya penulis di kode, jadi basi.
- [belum diverifikasi] Halaman publik vilulu.lulabid.com: sumbernya belum dicek, mungkin masih memakai vts_frame.jpg.
- [belum] Barge-in untuk bisikan admin dan log tambahan belum dikerjakan.
- [selesai] Bisikan admin langsung memotong giliran aktif dan menghapus audio yang masih antre (server.py post_whisper). Prioritas 0 sudah di depan antrean sejak awal.
- [selesai] Log tambahan: [WHISPER-POP] (orchestrator.py) dan [AUDIO-ENQ] (audio_router.py). Cek di log untuk melihat urutan bisikan dan audio.
- [dikembalikan] DASHBOARD_LOCAL_AUDIO = true. Suara web hilang karena flag dimatikan. Tradeoff: jika VB-Cable juga aktif, kalimat terdengar dua kali. Pilih salah satu: suara web saja, atau VB-Cable saja (AUDIO_PLAYBACK_ENABLED di config).
- [selesai] Audio web hanya dikirim ke satu tab dashboard (client terakhir). Penyebab: dua tab terbuka, audio diterima dua kali. Perlu restart ViLulu.
- [dikembalikan] Audio web dikirim ke semua dashboard yang terbuka (publik). Restart ViLulu.
