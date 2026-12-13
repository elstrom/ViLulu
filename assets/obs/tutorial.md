# Tutorial Impor & Setup Preset OBS Studio — Project ViLulu

Panduan ini merangkum langkah memasukkan Scene Collection, Profile, dan konfigurasi WebSocket v5 dari folder assets\obs\ ke dalam OBS Studio.

## Prasyarat
- File preset digenerate ke assets\obs\ dengan menjalankan `python assets\obs\generate_obs_preset.py` dari root proyek.
- Jika OBS Studio sedang terbuka dalam mode Safe Mode, tutup terlebih dahulu lalu buka OBS mode normal agar plugin dan script/browser source berjalan penuh.
- VB-Audio Virtual Cable terpasang. Di Windows Sound > Control Panel, samakan format "CABLE Input" dan "CABLE Output" ke 48000 Hz (TTS ViLulu 24 kHz mono di-resample oleh Windows shared-mode).

## Langkah 1 — Impor Scene Collection
1. Klik menu Scene Collection di top bar OBS Studio (di antara Profile dan Tools), lalu pilih Import.
2. Klik tombol ... (Browse) pada Collection Path, pilih file assets\obs\ViLulu_SceneCollection.json, lalu klik Import.
3. Buka kembali menu Scene Collection dan pilih ViLulu_LiveShopping_9x16 untuk mengaktifkannya.

Verifikasi: Panel Scenes menampilkan Main Host, Product Table Cam, Product Spotlight, Flash Sale, dan BRB Screen, sedangkan Sources memuat Lulu_TTS_VBCable, Music_Background, Lulu_Cam_Meja, Camera_Offline_Placeholder, Lulu_Avatar_VTubeStudio, Lulu_Avatar_WebFallback.

## Langkah 2 — Impor Profile (1080×1920 9:16, 60 FPS, NVENC)
1. Klik menu Profile di top bar OBS Studio, lalu pilih Import.
2. Arahkan dan pilih folder assets\obs\profile_ViLulu_9x16_NVENC, lalu klik Select Folder.
3. Buka kembali menu Profile dan pilih ViLulu_9x16_NVENC.

Verifikasi: Kanvas pratinjau berubah menjadi orientasi vertikal 1080x1920 (9:16) dan indikator FPS di pojok kanan bawah menunjukkan 60.00.

## Langkah 3 — Verifikasi Audio TTS (VB-Cable)
1. Klik ikon gerigi pada source Lulu_TTS_VBCable > Advanced Audio Properties.
2. Pastikan Monitor Off (bukan Monitor and Output) dan Track 1 aktif. Preset sengaja tidak memasang filter apa pun di source ini.
3. Di panel Audio Mixer, ucapkan TTS dari ViLulu: level harus bergerak tanpa terpotong, tanpa echo, dan tanpa suara dobel.

Catatan: jangan menambahkan Noise Gate/Limiter/Compressor di Lulu_TTS_VBCable. TTS sudah dinormalisasi di sisi Python; filter OBS memotong attack/ekor kata dan membuat suara terdengar pecah.

## Langkah 4 — Verifikasi Kamera & Fallback
1. Buka scene Product Table Cam. Lulu_Cam_Meja memakai bounds "Scale to Outer" 1080x1920 (mode cover) sehingga gambar 16:9 memenuhi kanvas vertikal tanpa gepeng/letterbox.
2. Jika kamera LRCP USB2.0 belum terpasang, teks Camera_Offline_Placeholder terlihat. Setelah kamera dikenali, teks itu tertutup penuh oleh gambar kamera.
3. Jika window VTube Studio belum siap, aktifkan source Lulu_Avatar_WebFallback (posisinya tepat di bawah Lulu_Avatar_VTubeStudio di panel Sources).

## Langkah 5 — Aktifkan OBS WebSocket v5
1. Klik menu Tools di top bar OBS Studio, lalu pilih WebSocket Server Settings.
2. Centang Enable WebSocket server.
3. Pastikan Server Port sama dengan `VILULU_OBS_WS_URL` (default 4455).
4. Jika `VILULU_OBS_WS_PASSWORD` diisi di .env, centang Enable Authentication dan ketik password yang sama. Password tidak pernah ditulis ke file preset.

Verifikasi: Klien OBSClient pada ViLulu (ws://127.0.0.1:4455) dapat melakukan handshake dan mengganti scene otomatis saat menerima perintah change_obs_scene.

## Regenerasi preset (jika generator diubah)

1. Buka terminal di folder proyek: cd /d <folder root proyek>
2. Jalankan: python assets/obs/generate_obs_preset.py
3. Generator menulis ulang ViLulu_SceneCollection.json, profile, dan vilulu_obs_setup.json di assets/obs, jadi file lama akan tertimpa.
4. Jika scene collection lama sudah pernah diimpor, hapus source ViLulu_Promo_Overlay secara manual di OBS. Generator tidak membuat source ini lagi, tapi import ulang tidak menghapusnya.




