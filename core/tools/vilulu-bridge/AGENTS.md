# Aturan kerja proyek ini

## 0. Kalau ragu, tanya

Instruksi yang kurang jelas atau keputusan yang punya beberapa kemungkinan: tanya pemilik
proyek dulu. Jangan memilih sendiri lalu menyesal di belakang.

## 1. Setup harus otomatis

Setiap sistem, integrasi, atau komponen baru yang dipakai proyek ini **wajib bisa dipasang
dengan satu perintah/klik**, bukan deretan langkah manual atau coding oleh pemakai.

- Sediakan skrip pemasang (`install.cmd`, `setup.py`, `make setup`, dsb.) yang mengerjakan
  semuanya: dependensi, konfigurasi awal, autostart, dan menjalankan servisnya.
- Skrip harus idempoten: dijalankan dua kali tidak merusak apa pun, dan aman kalau folder dipindah.
- Jangan pernah menulis di dokumentasi "edit file X lalu jalankan perintah A, B, C" sebagai
  satu-satunya cara. Itu boleh ada sebagai catatan developer, bukan sebagai cara pasang.
- Kalau sebuah langkah memang tidak bisa diotomatiskan (contoh: Chrome mewajibkan
  "Load unpacked" untuk extension yang belum dipublikasikan), skrip harus **membuka halamannya
  sendiri** dan menampilkan instruksi satu baris, bukan menyuruh pengguna mencari sendiri.
- Target: orang lain bisa memakai sistem ini tanpa menyentuh kode.

## 2. Bahasa

- Teks yang dilihat pengguna: Indonesia.
- Teks yang dikirim ke model AI (prompt, hasil tool): Inggris.

## 3. Batasan teknis yang sudah ditetapkan

- Folder ini standalone: tidak mengimpor kode dari proyek lain dan bisa dipindah ke mana saja.
- Port salinan ini: 2199 kontrol bridge, 2198 launcher, 2191 windows-administrator, 2193 demo.
  Port 8090 dipakai web proyek lain; 8099/8098/8091 milik salinan Bridge ViLulu lain di komputer ini.
- Isolasi wajib: nama autostart unik per folder, launcher hanya menyentuh bridge foldernya sendiri,
  dan port tidak boleh sama dengan salinan lain. Salinan lain tidak boleh terganggu oleh instalasi ini.

## 4. Saat mengubah kode (development)

- Extension berubah -> reload di `chrome://extensions` (atau `python server/dev_supervisor.py`).
- `server/servers.json` berubah -> simpan saja, bridge memuat ulang sendiri.
- `server/vilulu_bridge.py` atau `server/vilulu_launcher.pyw` berubah -> `server/bridge.cmd restart`.
