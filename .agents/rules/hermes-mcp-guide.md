# ViLulu AI Agent - Panduan Penggunaan Hermes MCP & Aturan Pembaruan

## 1. Pengenalan Hermes Tools
Hermes tools adalah kumpulan alat bantu (MCP tools) yang memungkinkan AI agent berinteraksi dengan sistem eksternal dan lokal secara aman. Tools ini bersifat **reaktif** (hanya bekerja saat dipanggil) dan **tidak mengubah sistem secara otomatis**.

### Tools Utama di hermes_tools:
- **web_search**: Mencari informasi terbaru di internet.
- **web_extract**: Membaca konten dari URL halaman web atau PDF.
- **vision_analyze**: Menganalisis gambar yang diberikan.
- **skills_list**: Melihat daftar skill/panduan yang tersedia.
- **skill_view**: Membaca detail panduan atau referensi dari sebuah skill.

### Format Pemanggilan Tool:
Semua panggilan tool harus dilakukan dalam format blok JSON MCP yang valid:
\\\json
{\"mcp_call\":{\"server\":\"hermes_tools\",\"name\":\"<nama_tool>\",\"arguments\":{...}}}
\\\

## 2. Integrasi dengan Proyek ViLulu
Proyek ViLulu memiliki skill khusus bernama **vilulu-project-index** yang berisi peta arsitektur lengkap. Gunakan skill ini sebagai acuan utama saat bekerja dengan kodebase ViLulu.

### Referensi Penting:
- **SKILL.md**: Panduan arsitektur, entry points, dan aturan kerja (hemat token, larangan folder eksternal).
- **references/runtime-and-tts.md**: Prosedur operasional standar untuk menyalakan komponen, konfigurasi OBS/VTS, dan troubleshooting F5-TTS.

## 3. Aturan Pembaruan Pengetahuan (Knowledge Update Protocol)
Sistem Hermes **tidak melakukan indexing otomatis**. Agar AI agent tetap akurat dan mutakhir, ikuti protokol berikut:

### A. Saat Memulai Sesi Baru:
1. **Baca Ulang Indeks**: Selalu baca ulang \C:/AI/ViLulu/docs/CODEBASE_INDEX.md\ untuk memahami struktur terkini.
2. **Verifikasi Skill**: Gunakan \skill_view('vilulu-project-index')\ untuk melihat jika ada update pada panduan arsitektur.

### B. Saat Ada Perubahan Kode/Folder:
1. **Update Manual Indeks**: Jika Anda menemukan file atau modul baru yang belum terindeks, segera tambahkan entri barunya ke \CODEBASE_INDEX.md\.
2. **Format Entri Baru**:
   - Nama File
   - Isi/Ringkasan Fungsi
   - Tags (contoh: \#entrypoint #main #startup\)
   - Kata Kunci (contoh: \un_application\, \ViLuluOrchestrator\)

### C. Verifikasi Lingkungan:
1. **Diagnostik Pre-flight**: Jalankan \core/scripts/check_environment.py\ melalui \windows_administrator\ untuk memastikan status komponen runtime (Python, Port, VTS, OBS) masih sesuai.
2. **Cek Log Startup**: Baca \data/logs/startup.log\ jika ada komponen yang gagal berjalan.

## 4. Larangan & Batasan Keras
- **Jangan menyentuh** folder eksternal: \D:\\MyProjects\\tools\\web-mcp-bridge\. Ini adalah proyek terpisah.
- **Jangan menjalankan** skrip instalasi atau update sistem tanpa perintah eksplisit dari user.
- **Hemat Token**: Gunakan pencarian targeted (\search_files\/grep) daripada membaca file utuh yang berukuran besar (>400 baris). Batasi output perintah.
- **Perbaikan Sistem**: Selalu gunakan skrip proyek (\start_all.py\, \config.py\) daripada mengonfigurasi aplikasi satu per satu secara manual. Ini memastikan konsistensi untuk semua pengguna.
- **OBS & VTS**: Jangan menyetel OBS/VTS langsung di aplikasinya. Semua penanganan harus lewat skrip \start_all.py\ + \config.py\.

## 5. Troubleshooting Umum
| Gejala | Penyebab | Solusi |
|---|---|---|
| \ModuleNotFoundError: No module named 'f5_tts'\ | Paket belum dipasang | Jalankan \pip install f5-tts\ |
| Suara hanya untuk beberapa kalimat | Checkpoint tidak ada | Pastikan \ssets/models/f5_tts_indo_v2.pt\ ada |
| Setting tidak mengikuti .env | Env var level User/Machine menimpa | Cek \[Environment]::GetEnvironmentVariable(...)\ |
| Perubahan konfigurasi tidak berefek | Proses lama masih berjalan | Restart proses ViLulu |

## 6. Checklist Sebelum Mulai Bekerja
- [ ] Sudah baca \CODEBASE_INDEX.md\?
- [ ] Sudah cek skill \ilulu-project-index\?
- [ ] Sudah jalankan \check_environment.py\?
- [ ] Sudah pastikan tidak menyentuh folder \D:\\MyProjects\\tools\\web-mcp-bridge\?
- [ ] Sudah siap hemat token dan gunakan skrip proyek untuk perbaikan?

---
*Dokumen ini dibuat untuk memastikan AI agent bekerja secara efisien, aman, dan konsisten dengan standar proyek ViLulu.*
