# Project Standards & Agent Rules

## 1. Always-On UI/UX Guardrails (Anti-Slop)
Aturan keras untuk setiap perubahan komponen, halaman, atau stylesheet:
- **Gunakan Design Tokens:** Dilarang hardcode warna hex/rgb baru jika variabel tema sudah tersedia di stylesheet proyek.
- **Hindari Pola Generik AI:**
  - Dilarang memakai font default generik (`Inter`, `Roboto`) jika proyek sudah mendefinisikan font sendiri.
  - Dilarang membuat kartu bertumpuk (*nested cards*) tanpa batas fungsional yang jelas.
  - Dilarang memakai gradasi ungu/biru generik atau *box-shadow* berlebihan.
- **Hierarki & Responsivitas:**
  - Setiap tampilan wajib punya 1 aksi utama (*primary action*) dengan kontras visual paling kuat.
  - Layout harus bebas *horizontal overflow* di viewport mobile (`360px`–`430px`) maupun desktop.

## 2. Routing ke Skill Impeccable (`.agents/skills/impeccable/`)
Jangan menebak standar desain dari memori. Baca file spesifik berikut sebelum mengeksekusi tugas terkait:
- **Tugas UI/Frontend baru atau redesign:** Wajib baca `.agents/skills/impeccable/SKILL.md` dan cek panduan relevan di `.agents/skills/impeccable/reference/` sebelum menulis kode.
- **Audit & Polish akhir:** Gunakan pedoman dari `.agents/skills/impeccable/agents/impeccable_finish_reviewer.toml`.
- **Animasi & Transisi:** Gunakan pedoman dari `.agents/skills/impeccable/agents/impeccable_motion_reviewer.toml`.
- **Edit UI presisi/manual:** Ikuti batasan di `.agents/skills/impeccable/agents/impeccable_manual_edit_applier.toml`.
- **Pembuatan aset visual:** Ikuti pedoman `.agents/skills/impeccable/agents/impeccable_asset_producer.toml`.
- **Dokumentasi UI/fitur:** Ikuti pedoman `.agents/skills/impeccable/agents/impeccable_documenter.toml`.
- **Otomasi/Helper:** Cek `.agents/skills/impeccable/scripts/` jika tugas membutuhkan utilitas skrip bawaan.

## 3. Alur Kerja UI (Pisah Fase Build & Review)
1. **Build:** Fokus dulu pada struktur semantik, logika data, dan layout dasar yang rapi.
2. **Review & Polish:** Setelah fungsi berjalan, lakukan evaluasi ulang memakai standar `impeccable_finish_reviewer.toml` (dan `impeccable_motion_reviewer.toml` jika ada interaksi/animasi) untuk merapikan *spacing*, tipografi, kontras, serta *state* (`hover`, `focus`, `disabled`, `loading`, `empty`).

## 4. Standar Dokumentasi (Hallmark)
Setiap kali membuat atau mengubah file `.md`:
- Pastikan struktur heading, daftar, dan blok kode konsisten.
- Jalankan `npm run docs:fix && npm run docs:lint` di terminal (jika `hallmark` terpasang di `package.json`).

## 5. Hard Gates (Syarat Tugas Selesai)
Tugas **dilarang** dinyatakan selesai sebelum memenuhi syarat berikut:
- Tidak ada error kompilasi/build pada proyek.
- Perubahan UI sudah mematuhi bagian 1 & 2 tanpa merusak logika bisnis yang ada.
- Semua perubahan file `.md` lulus `docs:lint` dengan exit code `0`.