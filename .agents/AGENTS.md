# ViLulu — aturan kerja untuk agent

## Hemat token (wajib)

- Sebelum bekerja: tulis tujuan dan langkah minimum. Jangan eksplorasi tanpa arah.
- Cari dulu dengan `search_files`/grep, baru baca potongan kecil (`read_file` offset/limit).
- Jangan pernah membaca utuh: log (`data/logs/*`), `session_interactions.jsonl`,
  `latency_telemetry.jsonl`, `.gdrive/manifest.json`, font-index, atau file JS/Python > 400 baris.
- Output perintah dibatasi (`tail -n 20`, `head -n 20`, `wc -l`). Jangan dump.
- Jangan membaca ulang file yang isinya sudah diketahui di sesi itu.
- Kalau butuh ringkasan log, filter dulu: `grep -E "\[ERROR\]|\[CRITICAL\]" | tail`.

## Peta singkat (jangan dijelajahi ulang)

- `main.py` — entry FastAPI + orchestrator (port 8090).
- `core/engine/orchestrator.py` — pipeline 7 lapis.
- `core/llm/` — `gemini_web_client.py` (relay ke Gemini Web), `ollama_client.py`, `mcp_client.py`.
- `core/audio/` — `f5_tts_engine.py` (aktif), `piper_engine.py`, `xtts_engine.py`, `audio_router.py`.
- `core/tools/` — tool native (product, faq, obs, avatar, external) + `vilulu-bridge/` (extension + bridge).
- `core/scripts/config.py` — semua konfigurasi; `.env` di root (load_dotenv override=True).
- `core/scripts/start_all.py` — menyalakan dan memeriksa semua komponen (dipanggil `run_vilulu.bat`).
- Log: `data/logs/vilulu.log`, `data/logs/startup.log`, `core/tools/vilulu-bridge/server/bridge.log`.

## Aturan lain

- Perbaikan WAJIB lewat skrip proyek (`core/scripts/start_all.py`, `config.py`, dsb). Jangan
  memperbaiki dengan langkah manual di aplikasi lain (klik, edit config aplikasi, restart manual).
- Kalau instruksi kurang jelas: tanya langsung di chat, jangan menebak.
- Setup harus otomatis (satu skrip), bukan langkah manual.
- `D:\MyProjects\tools\web-mcp-bridge` adalah proyek lain: jangan disentuh.
