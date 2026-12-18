# ViLulu — Codebase Structure & AI Agent Indexing Map

> **Tujuan Dokumen**: Indeks terstruktur seluruh skrip, konfigurasi, frontend, ekstensi bridge, dan pengujian di `C:/AI/ViLulu` lengkap dengan ringkasan isi serta **tag & kata kunci** untuk mempermudah pencarian kode (*grep / semantic indexing*) oleh AI coding agent.
>
> **Aturan Pengecualian Indeks**: Folder runtime/cache/arsip seperti `.venv/`, `__pycache__/`, `models/`, `assets/`, `data/backups/`, `data/logs/`, `data/audio_cache/`, `data/vector_store/`, `data/tmp/tts_benchmark/`, serta file `.bak*` / `.broken*` dikecualikan dari indeks aktif.

---

## 1. Pohon Direktori Aktif (`C:/AI/ViLulu`)

```text
C:/AI/ViLulu/
├── main.py                         # Entry point utama async pipeline & FastAPI
├── run_vilulu.bat                  # Launcher Windows (menjalankan Slint launcher)
├── install.bat                     # Installer otomatis env, VB-Cable, & bridge
├── cek_status.bat / cek_status.ps1 # Cek status proses, port, & service
├── requirements.txt                # Daftar dependensi Python utama
├── README.md                       # Panduan instalasi & arsitektur dasar
├── catatan_kerja.md / .json        # Catatan progres debugging & patch harian
├── .agents/                        # Aturan kerja AI agent (AGENTS.md, rules, skills)
├── config/
│   └── phonemes.json               # Peta kosakata fonem & tokenisasi TTS
├── core/
│   ├── __init__.py                 # Alias impor kompatibilitas mundur
│   ├── agent/                      # Bridge WebSocket ke browser Live2D viewer
│   ├── audio/                      # Engine TTS, sanitizer teks, chunker, router VB-Cable
│   ├── avatar/                     # VTube Studio client, lipsync, motion & ekspresi
│   ├── db/                         # Koneksi & skema SQLite (vilulu.db & admin.db)
│   ├── engine/                     # Orchestrator 7-layer, antrean chat, event bus, state
│   ├── llm/                        # Gemini Web relay, SQL tool, prompt builder, memori
│   ├── moderation/                 # Pre-LLM input filter & Post-LLM output guard
│   ├── obs/                        # OBS WebSocket v5 client & overlay broadcast hub
│   ├── rag/                        # Hybrid RAG katalog produk, ingest, sync, FAQ cache
│   ├── scripts/                    # Config terpusat, process manager, benchmark, utilitas
│   ├── stream_bridge/              # Konektor TikTok, YouTube, Twitch, & Mock stream
│   ├── telemetry/                  # Logger terstruktur, latency tracker, session archive
│   └── tools/                      # Native toolboxes, kuji importer, & vilulu-bridge
├── data/
│   ├── instructions/               # Panduan tag & aturan SQL untuk sistem prompt LLM
│   └── tmp/tests/                  # Suite unit/integration/e2e test tambahan
├── docs/                           # Dokumentasi arsitektur, roadmap, indeks kode, laporan
├── frontend/
│   ├── dashboard/                  # Desktop launcher GUI berbasis Slint
│   └── web/                        # FastAPI server, web dashboard operator, Live2D viewer
└── tests/                          # Smoke test state admin & database
```

---

## 2. Indeks Detail per File

### A. Root & Konfigurasi Proyek

* **`main.py`**
  * **Isi**: Entry point tunggal asinkron yang menginisialisasi database, orchestrator, stream bridges, VTS/OBS clients, dan server web FastAPI (`parse_args`, `_watch_ctrl_r`, `run_application`, `main`).
  * **Tags**: `#entrypoint #main #startup #fastapi #uvicorn #cli #hotreload`
  * **Kata Kunci**: `run_application`, `parse_args`, `_watch_ctrl_r`, `ViLuluOrchestrator`, `port 8090`, `Ctrl+R`

* **`run_vilulu.bat`**
  * **Isi**: Skrip batch Windows untuk menjalankan aplikasi desktop launcher `frontend/dashboard/dashboard.py` memakai Python/Miniconda.
  * **Tags**: `#windows #launcher #bat #startup`
  * **Kata Kunci**: `pythonw.exe`, `dashboard.py`, `start_all`

* **`core/tools/install.bat`**
  * **Isi**: Skrip instalasi satu-klik di Windows untuk menyiapkan environment Python, VB-Audio Virtual Cable, dan ekstensi/service Web MCP Bridge.
  * **Tags**: `#installer #setup #windows #vbcable #bridge`
  * **Kata Kunci**: `Setup ViLulu`, `VBCABLE`, `install.cmd`

* **`core/tools/cek_status.ps1`**
  * **Isi**: Utilitas diagnostik cepat untuk mengecek status proses Python, VTube Studio, OBS, tunnel Cloudflare, serta port aktif ViLulu.
  * **Tags**: `#diagnostic #healthcheck #status #powershell`
  * **Kata Kunci**: `cek_status`, `port_open`, `process check`

* **`core/tools/restart_vilulu_satu.ps1`**
  * **Isi**: Skrip restart aman untuk ViLulu Server dengan verifikasi pelepasan port sebelum memulai ulang.
  * **Tags**: `#restart #maintenance #server #powershell`

* **`requirements.txt`**
  * **Isi**: Daftar paket Python yang dibutuhkan oleh backend ViLulu (FastAPI, websockets, duckduckgo-search, beautifulsoup4, dll.).
  * **Tags**: `#dependencies #pip #requirements`
  * **Kata Kunci**: `fastapi`, `python-dotenv`, `beautifulsoup4`, `duckduckgo-search`

* **`config/phonemes.json`**
  * **Isi**: Kamus kosakata fonem dan simbol pelafalan untuk model TTS lokal.
  * **Tags**: `#config #phonemes #tts #vocab`
  * **Kata Kunci**: `vocab`, `phonemes`, `pronunciation`

* **`.agents/AGENTS.md` & `.agents/rules/project-standards.md`**
  * **Isi**: Aturan kerja hemat token untuk AI agent, peta ringkas arsitektur, larangan menyentuh folder eksternal, dan standar UI/UX anti-slop.
  * **Tags**: `#agent-rules #standards #guidelines #ui-rules`
  * **Kata Kunci**: `Hemat token`, `Peta singkat`, `Anti-Slop`, `AGENTS.md`

* **`catatan_kerja.md` & `catatan_kerja.json`**
  * **Isi**: Log catatan teknis harian mengenai bug yang sudah diperbaiki (duplikasi audio dashboard, antrean TTS, bisikan admin, kamera VTS).
  * **Tags**: `#changelog #notes #debugging #history`
  * **Kata Kunci**: `DASHBOARD_LOCAL_AUDIO`, `Update 2026-12-16`, `temuan`

---

### B. `core/engine/` — Orkestrasi, Antrean & State Runtime

* **`core/engine/orchestrator.py`**
  * **Isi**: Inti 7-layer asynchronous streaming pipeline (`ViLuluOrchestrator`, `_split_first_sentence`). Menghubungkan input filter, RAG, LLM relay, tool router, TTS streaming, lipsync, dan VTS/OBS.
  * **Tags**: `#orchestrator #pipeline #core #streaming #async`
  * **Kata Kunci**: `ViLuluOrchestrator`, `_split_first_sentence`, `process_chat`, `whisper`, `tts_queue`, `7-Layer`

* **`core/engine/chat_store.py`**
  * **Isi**: Implementasi antrean chat tunggal persisten berbasis SQLite pada tabel `pending_queue` di `admin.db` (`ChatPriorityQueue`, `_to_task`, `_task_id`).
  * **Tags**: `#queue #sqlite #persistence #chat #pending_queue`
  * **Kata Kunci**: `ChatPriorityQueue`, `pending_queue`, `admin.db`, `enqueue`, `dequeue`

* **`core/engine/chat_queue.py`**
  * **Isi**: Smart 3-tier priority chat queue di RAM dengan klasifikasi niat beli (P1/P2/P3), deduplikasi kemiripan kalimat, TTL kedaluwarsa, dan cooldown per user (`ChatPriorityQueue`, `classify_priority`, `normalize_for_similarity`).
  * **Tags**: `#queue #priority #deduplication #cooldown #ttl`
  * **Kata Kunci**: `classify_priority`, `normalize_for_similarity`, `_HeapEntry`, `P1`, `P2`, `P3`

* **`core/engine/idle_manager.py`**
  * **Isi**: Engine auto-pitching saat live chat sepi agar host tetap interaktif mempromosikan katalog produk secara bergilir (`IdleAutoPitchManager`, `format_rupiah`).
  * **Tags**: `#idle #autopitch #monologue #catalog #sales`
  * **Kata Kunci**: `IdleAutoPitchManager`, `format_rupiah`, `idle_timeout`, `round_robin`

* **`core/engine/state_manager.py`**
  * **Isi**: Manajemen state runtime terpusat untuk status mute, pause, produk yang di-pin (`PinnedBannerState`), statistik sesi, dan sinkronisasi UI/Overlay (`StateManager`).
  * **Tags**: `#state #runtime #pin #mute #pause`
  * **Kata Kunci**: `StateManager`, `PinnedBannerState`, `is_muted`, `is_paused`, `pinned_product`

* **`core/engine/event_bus.py` & `core/engine/events.py`**
  * **Isi**: Pub-sub event bus asinkron (`EventBus`) dan skema dataclass domain event (`ChatEvent`, `QueuedTask`, `ToolCallRequest`, `ToolExecutionResult`).
  * **Tags**: `#eventbus #events #schema #pubsub`
  * **Kata Kunci**: `EventBus`, `ChatEvent`, `QueuedTask`, `ToolCallRequest`, `ToolExecutionResult`

* **`core/engine/circuit_breaker.py`**
  * **Isi**: Circuit breaker dan pembungkus timeout ketat untuk mencegah kegagalan berantai pada layanan eksternal (`CircuitBreaker`, `CircuitOpenError`).
  * **Tags**: `#resilience #circuitbreaker #timeout #fault-tolerance`
  * **Kata Kunci**: `CircuitBreaker`, `CircuitOpenError`, `threshold`, `recovery`

---

### C. `core/llm/` — Klien LLM, SQL Tag Parser, Memori & Prompt

* **`core/llm/gemini_web_client.py`**
  * **Isi**: Reverse-relay client yang mengirim prompt ke Gemini Web (via Web MCP Bridge) dan mem-parsing tag XML streaming seperti `<speak>`, `<tools_guide>`, `<sql>`, `<note>`, dan `<memory>` (`GeminiWebRelayClient`, `RelayStreamEvent`, `_save_notes_and_memory`).
  * **Tags**: `#llm #gemini #relay #xml-tags #streaming #parser`
  * **Kata Kunci**: `GeminiWebRelayClient`, `RelayStreamEvent`, `<speak>`, `<sql>`, `<note>`, `<memory>`, `_speech_pieces`

* **`core/llm/db_tools.py`**
  * **Isi**: Eksekutor query SQL aman yang dipicu tag `<sql>` dari LLM dengan authorizer SQLite per tabel dan logging otomatis (`run_sql`, `_make_authorizer`, `_format_rows`).
  * **Tags**: `#sql #security #authorizer #sqlite #llm-tool`
  * **Kata Kunci**: `run_sql`, `_make_authorizer`, `SELECT`, `INSERT`, `UPDATE`, `DELETE`, `sql_logs`

* **`core/llm/prompt_builder.py`**
  * **Isi**: Penyusun system prompt yang menjaga prefix statis 100% konsisten demi efisiensi KV-Cache LLM (`KVCachePromptBuilder`).
  * **Tags**: `#prompt #kvcache #system-prompt #persona`
  * **Kata Kunci**: `KVCachePromptBuilder`, `build_system_prompt`, `static prefix`, `persona`

* **`core/llm/memory.py`**
  * **Isi**: Memori percakapan sliding-window dan rolling session summary untuk menjaga konteks obrolan live tetap ringkas (`SessionMemory`).
  * **Tags**: `#memory #context #sliding-window #summary`
  * **Kata Kunci**: `SessionMemory`, `rolling_summary`, `history`, `token_budget`

* **`core/llm/tool_router.py`**
  * **Isi**: Router tool asinkron yang memisahkan eksekusi tool visual non-blocking (ekspresi/OBS) dari tool data (`AsyncToolRouter`).
  * **Tags**: `#tools #router #async #dispatch`
  * **Kata Kunci**: `AsyncToolRouter`, `visual_tools`, `data_tools`

* **`core/llm/mcp_client.py`**
  * **Isi**: Klien WebSocket lokal untuk berkomunikasi dengan server `vilulu-bridge` (`LocalMCPBridgeClient`).
  * **Tags**: `#mcp #websocket #bridge #client`
  * **Kata Kunci**: `LocalMCPBridgeClient`, `call_tool`, `bridge`

---

### D. `core/audio/` — Sintesis Suara (TTS), Sanitizer & Audio Routing

* **`core/audio/__init__.py` & `core/audio/tts_base.py`**
  * **Isi**: Factory engine TTS aktif (`create_tts_engine`) serta antarmuka dasar `TTSEngineBase` dan decoder PCM (`decode_audio_bytes_to_pcm`).
  * **Tags**: `#tts #factory #interface #pcm`
  * **Kata Kunci**: `create_tts_engine`, `TTSEngineBase`, `decode_audio_bytes_to_pcm`

* **`core/audio/arbotts_engine.py`**
  * **Isi**: Adapter engine TTS lokal ArboTTS (VITS Bahasa Indonesia, ONNX CPU/CUDA) berlatensi rendah (`ArboTTSEngine`, `_resample`).
  * **Tags**: `#tts #arbotts #vits #onnx #indonesian`
  * **Kata Kunci**: `ArboTTSEngine`, `VITS`, `_enable_cuda_provider`, `_resample`

* **`core/audio/f5_tts_engine.py`**
  * **Isi**: Engine TTS GPU lokal F5-TTS fine-tuned Bahasa Indonesia dengan pemecahan segmen dan edge-fade (`F5TTSEngine`, `_split_text_segments`, `_apply_edge_fade`).
  * **Tags**: `#tts #f5tts #gpu #cuda #voice-clone`
  * **Kata Kunci**: `F5TTSEngine`, `_split_text_segments`, `_apply_edge_fade`

* **`core/audio/piper_engine.py`, `core/audio/xtts_engine.py`, `core/audio/fish_speech_engine.py`**
  * **Isi**: Adapter alternatif engine TTS offline/HTTP: Piper ONNX (`PiperTTSEngine`), Coqui XTTS v2 (`XTTSEngine`), dan Fish Speech 1.5 (`FishSpeechEngine`).
  * **Tags**: `#tts #piper #xtts #fishspeech #adapter`
  * **Kata Kunci**: `PiperTTSEngine`, `XTTSEngine`, `FishSpeechEngine`

* **`core/audio/audio_router.py`**
  * **Isi**: Antrean pemutaran audio PCM gapless yang diarahkan langsung ke perangkat output VB-Audio Virtual Cable (`AudioRouter`, `find_preferred_output_device`).
  * **Tags**: `#audio #vbcable #playback #pcm #sounddevice`
  * **Kata Kunci**: `AudioRouter`, `find_preferred_output_device`, `CABLE Input`, `gapless`

* **`core/audio/phrase_cache.py`**
  * **Isi**: Cache audio pre-rendered 0 ms untuk sapaan/FAQ umum dan generator suara gumaman jembatan latensi (`AudioPhraseCache`, `build_bridge_hum_pcm`).
  * **Tags**: `#cache #tts #zero-latency #hum #audio_cache`
  * **Kata Kunci**: `AudioPhraseCache`, `build_bridge_hum_pcm`, `faq_FAQ-`

* **`core/audio/text_sanitizer.py`**
  * **Isi**: Normalisasi teks Bahasa Indonesia sebelum masuk TTS: konversi angka/harga Rupiah ke ejaan lisan, singkatan, dan peta fonetik (`sanitize_for_tts`, `_format_rupiah_spoken`, `_apply_phonetic_map`).
  * **Tags**: `#sanitizer #tts #rupiah #normalization #indonesian`
  * **Kata Kunci**: `sanitize_for_tts`, `_format_rupiah_spoken`, `_apply_phonetic_map`, `Rp`

* **`core/audio/text_chunker.py`**
  * **Isi**: Pemecah teks streaming adaptif per klausa pertama dan kalimat agar TTFA (Time-To-First-Audio) sangat cepat tanpa memotong angka harga (`AdaptiveTextChunker`).
  * **Tags**: `#chunker #streaming #ttfa #sentence-splitter`
  * **Kata Kunci**: `AdaptiveTextChunker`, `first_clause`, `flush`

---

### E. `core/avatar/` — VTube Studio, Lipsync & Gerakan Live2D

* **`core/avatar/vts_client.py`**
  * **Isi**: Klien WebSocket VTube Studio Public API dengan single reader task, otentikasi token, translasi parameter Cubism -> VTS (`map_cubism_to_vts`), dan injeksi parameter batch (`VTSClient`).
  * **Tags**: `#vts #vtubestudio #websocket #cubism #parameters`
  * **Kata Kunci**: `VTSClient`, `map_cubism_to_vts`, `InjectParameterDataRequest`, `ParamMouthOpenY`, `vts_token.txt`

* **`core/avatar/lipsync.py`**
  * **Isi**: Analisis sinyal audio PCM secara real-time untuk lipsync (RMS amplitudo, estimasi pitch F0, deteksi formant vokal A/I/U/E/O, serta generator auto-tag ekspresi) (`analyze_pcm_frames`, `LipFrame`, `vokal_otomatis`, `tag_otomatis`).
  * **Tags**: `#lipsync #formant #vowel #pcm #mouth #f0`
  * **Kata Kunci**: `analyze_pcm_frames`, `LipFrame`, `_band_form`, `vokal_otomatis`, `tag_otomatis`, `ParamMouthForm`

* **`core/avatar/motion_director.py`**
  * **Isi**: Pengarah gerakan prosedural Live2D (idle sway, breathing, eye blink, head/body follow-through berbasis pitch suara, spring physics, dan sink multiplexer) (`MotionDirector`, `CompositeSink`, `ParamSink`, `_Spring`).
  * **Tags**: `#motion #live2d #procedural #breathing #blink #physics`
  * **Kata Kunci**: `MotionDirector`, `CompositeSink`, `ParamSink`, `_Spring`, `ParamAngleX`, `ParamBodyAngleX`

* **`core/avatar/expression_tags.py`**
  * **Isi**: Parser tag ekspresi (`[EXP:happy]`), parameter langsung (`[PARAM:...]`), dan cue chat sesi di dalam teks output LLM (`ExpressionTagStream`, `ExprCue`, `ParamCue`, `clean_text`).
  * **Tags**: `#expression #tags #parser #cue #llm-output`
  * **Kata Kunci**: `ExpressionTagStream`, `ExprCue`, `ParamCue`, `parse_tag`, `clean_text`

* **`core/avatar/expression_timeline.py` & `core/avatar/expression_player.py`**
  * **Isi**: Penjadwal ekspresi tersinkronisasi dengan jam lipsync (`ExpressionTimeline`) dan pemutar keyframe preset ekspresi (`ExpressionPlayer`, `_excited`, `_explaining`, `to_cubism`).
  * **Tags**: `#expression #timeline #keyframe #preset #override`
  * **Kata Kunci**: `ExpressionTimeline`, `ExpressionPlayer`, `to_cubism`, `happy`, `excited`, `explaining`

---

### F. `core/db/` & `core/rag/` — Database SQLite & Hybrid RAG Katalog

* **`core/db/database.py`**
  * **Isi**: Inisialisasi dan koneksi SQLite master katalog (`data/vilulu.db`) berisi tabel `products`, `faqs`, dan `japan_kuji_releases` (`get_connection`, `init_db`).
  * **Tags**: `#database #sqlite #catalog #products #kuji`
  * **Kata Kunci**: `vilulu.db`, `get_connection`, `init_db`, `products`, `faqs`, `japan_kuji_releases`

* **`core/db/admin_db.py`**
  * **Isi**: Inisialisasi dan helper SQLite operasional (`data/admin.db`) untuk `pending_queue`, `system_state`, memori jangka panjang, catatan stream, riwayat chat admin, dan log SQL (`get_admin_connection`, `init_admin_db`, `get_system_state`, `set_system_state`, `get_gemini_tab_target`).
  * **Tags**: `#database #sqlite #admin_db #state #memory #history`
  * **Kata Kunci**: `admin.db`, `init_admin_db`, `system_state`, `get_gemini_tab_target`, `set_gemini_tab_target`

* **`core/rag/retriever.py`**
  * **Isi**: Hybrid RAG retriever di RAM (< 80 ms) yang menggabungkan pencocokan eksak SKU/etalase dengan kemiripan vektor kosinus (`HybridCatalogRetriever`).
  * **Tags**: `#rag #retriever #search #sku #cosine #catalog`
  * **Kata Kunci**: `HybridCatalogRetriever`, `search`, `SKU`, `etalase`, `vector`

* **`core/rag/ingest.py` & `core/rag/schemas.py`**
  * **Isi**: Loader data katalog & FAQ dari SQLite/JSON menjadi indeks vektor deterministik (`build_hybrid_index`, `load_or_build_index`, `HybridCatalogIndex`) beserta skema Pydantic (`ProductSchema`, `FAQItemSchema`, `SearchHit`).
  * **Tags**: `#rag #ingest #index #schema #pydantic`
  * **Kata Kunci**: `HybridCatalogIndex`, `build_hybrid_index`, `load_or_build_index`, `ProductSchema`, `FAQItemSchema`

* **`core/rag/catalog_sync.py` & `core/rag/faq_cache.py`**
  * **Isi**: Layanan sinkronisasi background RAM mirror katalog (`CatalogSyncService`) dan cache semantik untuk pertanyaan FAQ operasional berulang (`SemanticFAQCache`).
  * **Tags**: `#rag #sync #cache #faq #ram-mirror`
  * **Kata Kunci**: `CatalogSyncService`, `SemanticFAQCache`

---

### G. `core/moderation/`, `core/obs/`, `core/stream_bridge/` & `core/telemetry/`

* **`core/moderation/input_filter.py` & `core/moderation/output_guard.py`**
  * **Isi**: Filter pra-LLM ultra-cepat (< 5 ms) pemblokir spam, URL, dan kata kasar (`InputModerationFilter`), serta penjaga pasca-LLM pencegah halusinasi harga/stok produk (`OutputModerationGuard`, `_parse_indonesian_price`).
  * **Tags**: `#moderation #filter #guardrail #hallucination #price-check`
  * **Kata Kunci**: `InputModerationFilter`, `ModerationDecision`, `OutputModerationGuard`, `extract_mentioned_prices`

* **`core/obs/obs_client.py` & `core/obs/overlay_server.py`**
  * **Isi**: Klien OBS Studio WebSocket v5 dengan otentikasi SHA256 & auto-reconnect (`OBSClient`, `compute_obs_v5_auth`), serta hub WebSocket untuk banner produk & telemetri UI (`OverlayBroadcastHub`).
  * **Tags**: `#obs #websocket #scene #overlay #banner`
  * **Kata Kunci**: `OBSClient`, `compute_obs_v5_auth`, `OverlayBroadcastHub`, `SetCurrentProgramScene`

* **`core/stream_bridge/base.py` & `__init__.py`**
  * **Isi**: Kelas dasar konektor live chat dengan reconnect exponential backoff (`StreamBridgeBase`) dan factory pembangun bridge multi-platform (`create_stream_bridges`).
  * **Tags**: `#stream #bridge #base #reconnect`
  * **Kata Kunci**: `StreamBridgeBase`, `create_stream_bridges`

* **`core/stream_bridge/tiktok_client.py`, `youtube_client.py`, `twitch_client.py`, `mock_client.py`**
  * **Isi**: Adapter pembaca live chat, gift, follow, share, dan like dari TikTok Live (`TikTokChatBridge`), YouTube Live Chat API (`YouTubeChatBridge`), Twitch IRC WS (`TwitchChatBridge`), serta simulator beban chat (`MockChatBridge`).
  * **Tags**: `#tiktok #youtube #twitch #mock #livechat #gift`
  * **Kata Kunci**: `TikTokChatBridge`, `YouTubeChatBridge`, `TwitchChatBridge`, `MockChatBridge`, `TikTokLive`

* **`core/telemetry/logger.py`, `latency_tracker.py`, `session_logger.py`, `analytics.py`**
  * **Isi**: Logging terstruktur auto-flush ke `data/logs/vilulu.log` (`get_logger`, `StepTimer`), pelacak latensi TTFT/TTFA per tahap (`LatencyTracker`), arsip JSON percakapan & event TikTok per sesi (`SessionFileLogger`), dan analitik konversi KPI (`SessionAnalytics`).
  * **Tags**: `#telemetry #logging #latency #ttft #ttfa #analytics #session`
  * **Kata Kunci**: `get_logger`, `StepTimer`, `LatencyTracker`, `SessionFileLogger`, `SessionAnalytics`, `vilulu.log`

---

### H. `core/scripts/` — Konfigurasi Terpusat, Process Supervisor & Utilitas

* **`core/scripts/config.py`**
  * **Isi**: Pusat seluruh konfigurasi ViLulu yang memuat `.env`, mengatur port (8090 web, 8012 VTS, 4455 OBS), path database/model, parameter TTS, dan membaca password OBS otomatis dari AppData (`_obs_password_from_appdata`).
  * **Tags**: `#config #settings #env #ports #paths`
  * **Kata Kunci**: `config.py`, `load_dotenv`, `_obs_password_from_appdata`, `WEB_PORT`, `VTS_PORT`, `OBS_PORT`

* **`core/scripts/start_all.py`**
  * **Isi**: Manajer proses independen untuk menyalakan, memeriksa kesiapan port/HTTP, mengonfigurasi OBS WebSocket, meluncurkan VTube Studio, tunnel, dan menghentikan seluruh komponen ViLulu.
  * **Tags**: `#supervisor #startup #shutdown #process-manager #obs #vts`
  * **Kata Kunci**: `start_all.py`, `port_open`, `wait_for`, `enable_obs_websocket`, `launch_any`, `ps_kill`

* **`core/scripts/check_environment.py`**
  * **Isi**: Diagnostik pre-flight satu klik untuk memverifikasi Python, GPU/CUDA, port TCP/WS, VTS, OBS, dan koneksi bridge (`check_tcp_ws`, `main`).
  * **Tags**: `#preflight #diagnostic #environment #check`
  * **Kata Kunci**: `check_environment.py`, `check_tcp_ws`

* **`core/scripts/benchmark_latency.py`**
  * **Isi**: Benchmark latensi end-to-end & simulasi burst chat untuk mengukur TTFT, TTFA, P50, P95, dan P99 (`run_benchmark`, `main`).
  * **Tags**: `#benchmark #latency #performance #ttft #ttfa`
  * **Kata Kunci**: `benchmark_latency.py`, `run_benchmark`, `P95`, `P99`

* **`core/scripts/test_lipsync.py`, `expression_anim.py`, `expression_tester.py`, `param_gui.py`, `vts_list_params.py`, `vts_capture.ps1`**
  * **Isi**: Kumpulan skrip pengujian dan kalibrasi avatar VTube Studio: tes audio -> gerakan penuh (`test_lipsync.py`), animasi keyframe (`expression_anim.py`), tester transisi ekspresi (`expression_tester.py`), GUI slider parameter VTS (`param_gui.py`), dump daftar parameter VTS (`vts_list_params.py`), dan tangkap layar VTS via FFmpeg (`vts_capture.ps1`).
  * **Tags**: `#vts-tools #calibration #gui #lipsync-test #parameters #ffmpeg`
  * **Kata Kunci**: `test_lipsync.py`, `param_gui.py`, `vts_list_params.py`, `expression_tester.py`, `vts_capture.ps1`

* **`core/scripts/migrate_to_sqlite.py`, `seed_catalog.py`, `warm_audio_cache.py`, `prepare_finetune.py`**
  * **Isi**: Utilitas data & aset: migrasi JSON lama ke `vilulu.db` (`migrate_to_sqlite.py`), build ulang indeks vektor katalog (`seed_catalog.py`), pre-render cache audio frasa (`warm_audio_cache.py`), dan kurasi log sesi menjadi dataset fine-tune JSONL (`prepare_finetune.py`).
  * **Tags**: `#migration #seed #cache-warmup #dataset #finetune`
  * **Kata Kunci**: `migrate_to_sqlite.py`, `seed_catalog.py`, `warm_audio_cache.py`, `prepare_finetune.py`

---

### I. `core/tools/` & `core/agent/` — Toolboxes & Chrome Extension Bridge

* **`core/tools/avatar_tools.py`**
  * **Isi**: Eksekutor non-blocking untuk memicu ekspresi dan gestur animasi avatar Live2D dari pemanggilan tool (`AvatarToolbox`, `AvatarControllerProtocol`).
  * **Tags**: `#tools #avatar #expression #gesture`
  * **Kata Kunci**: `AvatarToolbox`, `AvatarControllerProtocol`

* **`core/tools/external_tools.py`**
  * **Isi**: Eksekutor tool eksternal tahan-gangguan untuk pencarian web (`web_search`) dan info anime (`search_anime`) (`ExternalToolbox`).
  * **Tags**: `#tools #websearch #anime #external`
  * **Kata Kunci**: `ExternalToolbox`, `web_search`, `search_anime`

* **`core/tools/kuji_importer.py`**
  * **Isi**: Scraper & importer daftar hadiah Ichiban Kuji dari `kuji-collection.com` atau nama seri ke katalog ViLulu (`fetch_kuji_prizes`, `build_kuji_catalog_entries`).
  * **Tags**: `#kuji #ichibankuji #importer #scraper #catalog`
  * **Kata Kunci**: `kuji_importer.py`, `fetch_kuji_prizes`, `build_kuji_catalog_entries`, `kuji-collection.com`

* **`core/tools/setup_all.py`**
  * **Isi**: Skrip verifikasi & setup otomatis environment Python, venv, driver VB-Cable, file `.env`, dan Web MCP Bridge (`check_python`, `check_vbcable`, `check_env`, `check_webmcp`).
  * **Tags**: `#setup #installer #automation #vbcable #env`
  * **Kata Kunci**: `setup_all.py`, `check_vbcable`, `check_webmcp`, `setup_venv`

* **`core/agent/live2d_bridge.py`**
  * **Isi**: Server WebSocket bridge yang mengalirkan parameter Live2D dan amplitudo audio ke halaman browser `live2d_viewer.html` (`WebBridgeSink`, `broadcast_event`, `start_bridge_server`).
  * **Tags**: `#live2d #websocket #bridge #viewer #sink`
  * **Kata Kunci**: `WebBridgeSink`, `live2d_bridge.py`, `broadcast_event`, `calculate_rms_amplitude`

* **`core/tools/vilulu-bridge/` (Chrome Extension MV3 + Python Relay Server)**
  * **`server/vilulu_bridge.py` & `server/dev_supervisor.py` & `server/install_service.py`**: Server WebSocket lokal (`port 2199` / `servers.json`) yang menghubungkan ekstensi Chrome ke proses MCP stdio lokal, dilengkapi auto-reload ekstensi saat dev dan installer service Windows.
  * **`background/background.js` & `background/ws_client.js`**: Service worker MV3 dan klien WebSocket ke bridge lokal.
  * **`content_scripts/core_bridge.js`, `mcp_parser.js`, `prompt_builder.js`, `tool_catalog.js`, `utils.js`**: Injeksi UI/prompt ke tab AI web, parser blok pemanggilan tool MCP, dan katalog tool.
  * **`content_scripts/adapters/{base_adapter,gemini,chatgpt,claude,deepseek,grok,kimi,qwen,zai}.js`**: Adapter DOM spesifik tiap platform AI web (termasuk `gemini.js` yang dipakai sebagai otak utama ViLulu).
  * **`popup/popup.{html,css,js}` & `shared/{constants,i18n}.js` & `manifest.json`**: UI popup ekstensi Chrome dan konfigurasi MV3.
  * **Tags**: `#vilulu-bridge #chrome-extension #mv3 #mcp #gemini-adapter #relay-server`
  * **Kata Kunci**: `vilulu_bridge.py`, `core_bridge.js`, `gemini.js`, `mcp_parser.js`, `servers.json`, `control_port`

---

### J. `frontend/` — Web Dashboard Operator, FastAPI Server & Desktop Launcher

* **`frontend/web/server.py`**
  * **Isi**: Server web FastAPI utama (port 8090) yang menyajikan UI dashboard operator, Live2D viewer, WebSocket telemetry/overlay, serta endpoint REST untuk mute, pause, whisper admin, chat admin, pin produk, ganti scene OBS, kontrol ekspresi, CRUD katalog/kuji, pengaturan TTS, dan pemilihan tab Gemini.
  * **Tags**: `#fastapi #backend #api #endpoints #websocket #dashboard-api`
  * **Kata Kunci**: `MuteRequest`, `PauseRequest`, `WhisperRequest`, `PinRequest`, `SceneRequest`, `ExpressionRequest`, `AdminChatRequest`, `KujiImportRequest`, `TTSSettingsRequest`, `GeminiTargetRequest`

* **`frontend/web/dashboard/index.html`, `dashboard.css`, `dashboard.js`, `dashboard_history.js`**
  * **Isi**: Antarmuka web Operator Control Panel (kontrol siaran, bisikan/chat ke Lulu, manajemen katalog & Ichiban Kuji, pengaturan suara TTS & ekspresi VTS, monitor latensi/queue, serta panel riwayat percakapan admin `dashboard_history.js`).
  * **Tags**: `#frontend #dashboard #html #css #javascript #operator-ui #history`
  * **Kata Kunci**: `dashboard.js`, `dashboard_history.js`, `loadAdminHistory`, `btn-mute`, `btn-pause`, `DASHBOARD_LOCAL_AUDIO`

* **`frontend/web/live2d_viewer.html`**
  * **Isi**: Halaman web transparan untuk merender model avatar Live2D langsung di browser (alternatif/pendamping OBS Browser Source) yang menerima parameter dari `live2d_bridge.py`.
  * **Tags**: `#live2d #viewer #html #obs-source #webgl`
  * **Kata Kunci**: `live2d_viewer.html`, `WebBridgeSink`, `Cubism`

* **`frontend/dashboard/dashboard.py` & `frontend/dashboard/app.slint`**
  * **Isi**: Aplikasi desktop launcher GUI berbasis Slint (`MainWindow`, `DashboardController`, `bring_existing_window_to_front`) untuk menyalakan/memantau ViLulu secara native di Windows.
  * **Tags**: `#desktop #gui #slint #launcher #windows`
  * **Kata Kunci**: `app.slint`, `DashboardController`, `MainWindow`, `bring_existing_window_to_front`

---

### K. `data/instructions/`, `docs/` & `tests/` — Instruksi LLM, Dokumentasi & Pengujian

* **`data/instructions/tools_guide.txt`**
  * **Isi**: Panduan skema database dan format tag (`<speak>`, `<sql>`, `<note>`, `<memory>`) yang disuntikkan ke prompt Gemini agar LLM tahu cara membaca/menulis tabel SQLite tanpa membocorkan nama tag ke penonton.
  * **Tags**: `#instructions #prompt-guide #sql-schema #tags`
  * **Kata Kunci**: `PANDUAN DATABASE VILULU`, `<speak>`, `<sql>`, `<note>`, `<memory>`

* **`docs/Spesifikasi_Arsitektur_dan_Roadmap_End_to_End_Project_ViLulu.md` & `.docx`**
  * **Isi**: Cetak biru arsitektur sistem end-to-end, target rekayasa performa latensi, dan roadmap pengembangan Project ViLulu.
  * **Tags**: `#docs #architecture #blueprint #roadmap`
  * **Kata Kunci**: `Spesifikasi Arsitektur`, `Roadmap End-to-End`, `Project Lulu`

* **`docs/ROADMAP_VOICE_MOTION_VTUBE_STUDIO.md`**
  * **Isi**: Spesifikasi teknis dan implementasi integrasi suara (TTS), analisis gerak prosedural, lipsync, dan VTube Studio API.
  * **Tags**: `#docs #roadmap #voice #motion #vtubestudio`
  * **Kata Kunci**: `ROADMAP_VOICE_MOTION_VTUBE_STUDIO`, `VTube Studio`, `Voice`, `Motion`

* **`tests/test_admin_state_smoke.py`**
  * **Isi**: Smoke test pytest untuk memverifikasi persistensi konfigurasi di `admin.db` (`system_state`) saat re-inisialisasi maupun live replacement.
  * **Tags**: `#test #pytest #smoketest #admin_db`
  * **Kata Kunci**: `test_admin_state_smoke.py`, `isolated_db`, `system_state`

* **`data/tmp/tests/` (`conftest.py`, `unit/test_*.py`, `integration/test_orchestrator_and_web.py`, `e2e/test_100_catalog_scenarios.py`)**
  * **Isi**: Suite pengujian komprehensif mencakup unit test queue/idle, text chunker, memori, circuit breaker, OBS auth, moderasi input/output, text sanitizer, session logger, RAG/FAQ, mapping parameter VTS, integrasi orchestrator-web, dan skenario E2E 100 pertanyaan katalog.
  * **Tags**: `#test #pytest #unit-test #integration-test #e2e`
  * **Kata Kunci**: `test_100_catalog_scenarios.py`, `test_orchestrator_and_web.py`, `test_vts_mapping.py`, `test_rag_and_faq.py`, `test_moderation.py`
