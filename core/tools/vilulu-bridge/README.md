# Bridge ViLulu

Extension Chrome (MV3) + bridge lokal yang menghubungkan situs AI (ChatGPT, Gemini, Claude,
DeepSeek, Grok, Z.ai, Qwen, Kimi) dengan server MCP di komputer ini lewat WebSocket.

Folder ini **berdiri sendiri**: tidak mengimpor apa pun dari proyek lain dan bisa dipindah ke mana saja. Satu-satunya yang di luar folder ini adalah Python 3.9+ dan Chrome/Edge/Brave 116+.

## Struktur

    manifest.json            manifest extension
    background/              service worker (koneksi MCP, auto-discover, kontrol bridge)
    content_scripts/         parser blok mcp_call, prompt builder, widget mengambang, adapters
    popup/                   panel kontrol
    shared/                  konstanta + teks UI (Inggris & Indonesia)
    icons/                   ikon extension
    server/
      vilulu_bridge.py       bridge: stdio MCP  <->  WebSocket
      servers.json           daftar MCP yang dijalankan bridge  <-- edit di sini
      servers.example.json   contoh (ada server demo opsional di port 8093)
      bridge.cmd             menu start/restart/status/stop/reload
      install.cmd            pemasang sekali jalan (dependensi + autostart + start)
      install_service.py     pasang/lepas autostart
      vilulu_launcher.pyw  launcher (port 2198) yang dipakai tombol Start/Stop di popup
      dev_supervisor.py      bantu development: reload extension + restart bridge
      examples/              server MCP demo untuk uji coba

## Pasang (sekali)

1. Klik dua kali `server\install.cmd`.
   Memasang `websockets`, mendaftarkan autostart, dan menyalakan bridge sekarang.
2. Buka `chrome://extensions`, aktifkan **Developer mode**, klik **Load unpacked**,
   pilih folder ini (folder yang berisi `manifest.json`).

## Pakai sehari-hari

- Popup extension: nyalakan/matikan bridge, lihat server, atur izin, atur jeda respons.
- Terminal:

      server\bridge.cmd start | restart | status | stop | reload
      python server\vilulu_launcher.pyw --ctl start | stop | restart | status | quit

- Tambah MCP: edit `server/servers.json`, simpan. Bridge memuat ulang sendiri (hot reload),
  dan extension menemukan server baru otomatis.

## Update saat development

Kode berubah -> Chrome tidak memuat ulang sendiri:

1. `chrome://extensions` -> tombol ⟳ pada kartu Bridge ViLulu, atau
2. `python server\dev_supervisor.py` (memanggil `/reload` di bridge lalu me-restart bridge).

Perubahan `servers.json` tidak perlu reload extension: cukup simpan.
Perubahan `vilulu_bridge.py` perlu `server\bridge.cmd restart`.

## Port

| Port | Dipakai untuk |
|------|----------------|
| 2199 | kontrol bridge (`/health`, `/servers`, `/reload`, `/shutdown`) |
| 2198 | launcher (start/stop/restart dari popup) |
| 2191 | server MCP `windows-administrator` (lihat `servers.json`) |
| 2193 | server demo (hanya kalau ditambahkan dari `servers.example.json`) |

Port ini sengaja berbeda dari salinan Bridge ViLulu lain di komputer ini, supaya dua salinan
bisa dipasang, dijalankan, dan di-update tanpa saling mengganggu.

## Log dan masalah

- `server\bridge.log` — log bridge.
- Bridge mati padahal popup bilang butuh launcher: jalankan `server\install.cmd` sekali.
- Port bentrok: `server\bridge.cmd restart`, atau ganti `port` server di `servers.json`.
- Pindah folder: jalankan `server\install.cmd` lagi lalu reload extension.
- Lepas semuanya: `python server\install_service.py --uninstall`, hapus extension.

## Catatan versi ini

Dibanding upstream, bagian berikut sudah dibuang agar ringkas:
halaman welcome, editor JSON (penggantinya: edit `servers.json`), sistem update otomatis dari
GitHub, dan notifikasi "notes from the author". UI memakai bahasa Indonesia; teks yang dikirim
ke model AI tetap bahasa Inggris.

## Isolasi

Salinan ini tidak bisa mengganggu salinan lain dan sebaliknya:

- Autostart memakai nama unik per folder: `WebMCPBridge-<kode folder>.vbs` dan
  scheduled task `WebMCPBridge-<kode folder>Launcher`. Installer tidak mencabut autostart
  salinan lain.
- Launcher hanya mematikan/menyalakan bridge dari foldernya sendiri.
- Port berbeda (2199/2198/2191), jadi bisa jalan bersamaan dengan salinan lain yang memakai
  port default (8099/8098/8091).
