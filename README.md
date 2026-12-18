# ViLulu

Asisten suara dengan LLM lokal, TTS, dan avatar VTube Studio. Tampil di OBS lewat VB-Cable.

## Instalasi (Windows)

### Yang perlu disiapkan

| Kebutuhan | Keterangan |
|---|---|
| Python 3.9+ | Centang **Add Python to PATH** saat install dari python.org |
| Chrome, Edge, atau Brave 116+ | Untuk Web MCP Bridge |
| VB-Cable | Driver audio virtual, install dari https://vb-audio.com (butuh hak Administrator dan restart PC) |
| Ollama (opsional) | Jika memakai LLM lokal |

### Langkah

1. Double-click **`core/tools/install.bat`** di folder ini.
2. Skrip akan memasang launcher bridge dan membuka `chrome://extensions`.
3. Di browser:
   - Nyalakan **Developer mode** (pojok kanan atas).
   - Klik **Load unpacked**.
   - Tempel path yang sudah disalin ke clipboard, atau pilih folder `core\tools\web-mcp-bridge-main`.
4. Klik ikon extension **Web MCP Bridge**. Jika tertulis **Puente conectado** dengan titik hijau, bridge siap.
5. Jika tertulis **Puente apagado**, klik **Start**.

> Folder `web-mcp-bridge-main` harus tetap di tempatnya. Jika dipindah, jalankan `install.bat` lagi dan klik refresh (⟳) di `chrome://extensions`.

## Menjalankan ViLulu

Ikuti konfigurasi di `.env`. Untuk tes tanpa Gemini Web, gunakan Ollama:

```
VILULU_LLM_PROVIDER=ollama
```

Lalu restart aplikasi.

## Masalah umum

| Gejala | Solusi |
|---|---|
| `python` tidak dikenali | Install ulang Python dan centang **Add Python to PATH**, atau coba perintah `py`. |
| Extension tidak muncul | Pastikan Developer mode aktif, lalu klik **Load unpacked** dan pilih folder yang berisi `manifest.json`. |
| Popup menampilkan "Puente apagado" | Klik **Start**. Jika tombol abu-abu, jalankan `core\tools\web-mcp-bridge-main\server\install.cmd`. |
| Suara TTS terdengar di speaker, bukan di OBS | VB-Cable belum terpasang atau belum terdeteksi. Cek **Sound settings** Windows, pastikan ada perangkat **CABLE Input**. |
| LLM tidak merespons saat memakai `gemini_web` | Isi `VILULU_WMB_RELAY_TAB_TARGET` atau ganti provider ke `ollama`. |
| Hotkey VTube Studio tidak jalan | Buat hotkey di VTube Studio, lalu sinkronkan cache hotkey. |

## Lisensi

Web MCP Bridge berada di bawah lisensi MIT dan Apache 2.0 (lihat `core\tools\web-mcp-bridge-main\LICENSE`).
