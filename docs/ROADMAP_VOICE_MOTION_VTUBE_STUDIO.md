# ROADMAP TEKNIS & IMPLEMENTASI PASTI: VOICE, MOTION & VTUBE STUDIO INTEGRATION (PROJECT VILULU)

| Atribut Dokumen | Detail Spesifikasi |
| --- | --- |
| **Proyek** | ViLulu — AI Virtual Host & Live Stream Shopping Agent |
| **Target Direktori** | `D:\MyProjects\ViLulu` |
| **Status Audit Kode** | Desember 2026 (Arsitektur `core/` 7-Lapis Aktif) |
| **Fokus Utama** | Sinkronisasi Suara TTS (F5-TTS), Gerak Bibir & Badan Prosedural, serta Akses Penuh VTube Studio API v1.0 |
| **Target KPI** | End-to-End TTFA `< 2.0 detik` (~1.15s optimal), Frame Tick `40 Hz`, Zero-Drift Audio-LipSync |

---

## 1. DIAGNOSIS AKAR MASALAH (AUDIT KONDISI SAAT INI)

Berdasarkan audit langsung terhadap codebase `D:\MyProjects\ViLulu`, pipeline suara (`AudioRouter` + `F5-TTS`) dan render web (`web/live2d_viewer.html` via `ws://127.0.0.1:8765`) **sudah berjalan**, tetapi integrasi ke aplikasi **VTube Studio (`ws://127.0.0.1:8001`)** belum menggerakkan avatar karena empat ketidaksesuaian teknis berikut:

### 1.1 Ketidaksesuaian Namespace Parameter VTube Studio (`Param*` vs VTS Tracking Inputs)
* **Kondisi saat ini:** `MotionDirector` (`core/avatar/motion_director.py`) menghasilkan 16 parameter dengan ID internal Live2D Cubism milik model Lulu (`assets/live2d/vtuber/v1.0/lulu.cdi3.json`), seperti `ParamMouthOpenY`, `ParamMouthForm`, `ParamAngleX`, dan `ParamBodyAngleX`. `VTSClient.send_parameters()` (`core/avatar/vts_client.py`) langsung mengirim nama-nama tersebut ke `InjectParameterDataRequest`.
* **Mengapa gagal di VTS:** VTube Studio Public API v1.0 **melarang injeksi langsung ke parameter model Live2D (`Param*`)**. Endpoint `InjectParameterDataRequest` hanya menerima **VTS Tracking Input Parameters** (input bawaan seperti `MouthOpen`, `MouthSmile`, `FaceAngleX` atau input kustom yang dibuat plugin via `ParameterCreationRequest`). Paket dengan ID `Param*` ditolak oleh VTS.

### 1.2 Error Penolakan VTS Tersembunyi di `_reader()`
* `VTSClient.send_parameters()` mengirim paket secara *fire-and-forget* tanpa menunggu balasan. Ketika VTS membalas pesan `APIError` (karena ID parameter tidak dikenal), task `_reader()` di `core/avatar/vts_client.py` membuang respons tersebut karena `requestID`-nya tidak terdaftar di `self._pending`. Akibatnya, status kesehatan VTS terlihat `connected`, padahal seluruh injeksi gerakan ditolak.

### 1.3 Ketiadaan Channel Input Kustom untuk Gerak Badan (`BodyAngleX/Y/Z`) & Pipi (`Cheek`)
* Daftar *Default Input Parameters* bawaan VTube Studio tidak menyediakan jalur terpisah untuk rotasi badan (`ParamBodyAngleX/Y/Z`), rona pipi (`ParamCheek`), maupun senyum mata (`ParamEyeLSmile/RSmile`). Tanpa mendaftarkan parameter kustom melalui `ParameterCreationRequest` dan memetakannya di **Model Settings** VTS, bagian badan Lulu akan tetap kaku meskipun mulut dan kepala bergerak.

### 1.4 Kesiapan Aset Rig `lulu.model3.json` & Hotkey VTS
* File `assets/live2d/vtuber/v1.0/lulu.model3.json` saat ini memuat `lulu.moc3`, `lulu.8192/texture_00.png`, `lulu.physics3.json`, dan `lulu.cdi3.json` (total 28 parameter rig), tetapi belum menyertakan file animasi `.motion3.json` maupun ekspresi `.exp3.json`. Oleh karena itu, perintah `trigger_expression` dan `play_animation` (`core/tools/avatar_tools.py`) bergantung pada konfigurasi **Hotkey** di dalam VTube Studio (`Expr_Happy`, `Expr_Surprised`, `Expr_Thinking`, `Expr_Explaining`, `Motion_WaveHand`, `Motion_PointBanner`, `Motion_NodAgree`, `Motion_HeartPose`).

---

## 2. ARSITEKTUR PIPELINE SUARA-KE-GERAKAN (END-TO-END FLOW)

Agar setiap kalimat yang diucapkan Lulu menghasilkan gerakan bibir, kepala, ekspresi wajah, dan ayunan badan yang presisi, sistem menggunakan arsitektur **Dual-Channel Motion Synthesis**:

```text
[Chat / Idle Trigger]
        │
        ▼
[1. LLM Streaming (gemini_web / ollama lfm3:1.7b)]
        ├──► Token Teks Real-Time ──► MotionDirector.feed_text() [Punctuation & Keyword Cues: ?, !, tawa]
        ├──► Native Tool Calls ─────► AvatarToolbox.trigger_expression() / play_animation() [VTS Hotkeys]
        ▼
[2. OutputGuard + AdaptiveTextChunker]
        ▼
[3. TTS Engine (F5-TTS Indo v2 @ 24kHz Mono PCM16)]
        ▼
[4. AudioRouter (core/audio/audio_router.py)]
        ├──► Jalur Audio Fisik ───► VB-Audio Virtual Cable ("CABLE Input") ──► OBS Studio Audio Capture
        └──► _audio_listener() ───► analyze_pcm_frames() [40 ms/frame: RMS dB + F1/F2 Formant + F0 Pitch]
                                            │
                                            ▼
                                   MotionDirector.feed_frames() [Antrean Sekuensial + Lead 100 ms]
                                            │
                                            ▼ (Tick Loop 40 Hz + Critically Damped Springs)
                                     CompositeSink
                                       ├──► WebBridgeSink (ws://127.0.0.1:8765) ──► web/live2d_viewer.html
                                       └──► VTSClient (ws://127.0.0.1:8001) ────► VTube Studio (lulu.moc3)
```

### Bagaimana Kalimat Diolah Menjadi Gerakan?
1. **Lapisan Teks (0 ms Latency Cue):** Sebelum audio selesai disintesis, `MotionDirector.feed_text()` memindai tanda baca dan kata kunci pada aliran token:
   * `?` -> alis naik (`+0.6`), kepala & badan miring bertanya (`tilt +0.5`).
   * `!` -> alis naik (`+0.4`), energi ayunan badan meningkat (`energy +0.6`).
   * `wkwk / haha / hehe / xixi` -> mata melengkung senyum (`smile +0.8`) + pipi merona (`ParamCheek`).
   * `...` -> kepala sedikit menunduk (`pitch -0.5`), alis turun (`-0.3`).
2. **Lapisan Akustik Vokal (Per-Frame 40 ms):** `analyze_pcm_frames()` (`core/avatar/lipsync.py`) mengekstrak tiga sinyal dari setiap irisan 960 sampel PCM:
   * **Loudness (`open: 0..1`):** Menggerakkan bukaan rahang (`ParamMouthOpenY`) dengan *attack* cepat (`0.65`) dan *release* halus (`0.35`), serta menyaring *background hum* `< -32 dB`.
   * **Rasio Formant F2/F1 (`form: -1..1`):** Menggunakan filter *pre-emphasis* `0.95` untuk membedakan vokal bulat (`/o/`, `/u/` -> negatif) dan vokal lebar (`/i/`, `/e/` -> positif) ke `ParamMouthForm`.
   * **Intonasi Nada Dasar (`f0: 80..400 Hz`):** Deviasi nada relatif terhadap EMA mendorong rotasi kepala (`ParamAngleX`) dan ayunan badan (`ParamBodyAngleX`) secara natural saat menekan suku kata penting.
3. **Lapisan Idle & Pernapasan Organik:** Ketika jeda bicara melewati `0.35 detik`, pegas mengembalikan mulut ke posisi tertutup sementara gelombang sinus multi-frekuensi menjaga kedipan/lirikan mata (`ParamEyeBallX/Y`), gerakan kepala halus, dan siklus napas (`ParamBreath`).

---

## 3. SPESIFIKASI MAPPING PARAMETER: MODEL LULU <-> VTUBE STUDIO

Tabel berikut adalah kontrak translasi wajib antara output `MotionDirector` (berbasis `lulu.cdi3.json`) dan input `InjectParameterDataRequest` VTube Studio:

| Parameter Cubism (`lulu.cdi3.json`) | Rentang Model | Target Input VTS (`InjectParameterDataRequest`) | Jenis Input VTS | Rumus Konversi Nilai | Binding Output di VTS Model Settings |
| --- | --- | --- | --- | --- | --- |
| `ParamMouthOpenY` | `0.0 .. 1.0` | `MouthOpen` | Default VTS | `clamp(val, 0.0, 1.0)` | `Mouth Open` (`ParamMouthOpenY`) |
| `ParamMouthForm` | `-1.0 .. 1.0` | `MouthSmile` | Default VTS | `clamp((val + 1.0) * 0.5, 0.0, 1.0)` | `Mouth Form` (`ParamMouthForm`) |
| `ParamAngleX` | `-30 .. 30` | `FaceAngleX` | Default VTS | `clamp(val, -30.0, 30.0)` | `Angle X` (`ParamAngleX`) |
| `ParamAngleY` | `-30 .. 30` | `FaceAngleY` | Default VTS | `clamp(val, -30.0, 30.0)` | `Angle Y` (`ParamAngleY`) |
| `ParamAngleZ` | `-30 .. 30` | `FaceAngleZ` | Default VTS | `clamp(val, -30.0, 30.0)` | `Angle Z` (`ParamAngleZ`) |
| `ParamEyeBallX` | `-1.0 .. 1.0` | `EyeLookX` | Default VTS | `clamp(val, -1.0, 1.0)` | `Eyeball X` (`ParamEyeBallX`) |
| `ParamEyeBallY` | `-1.0 .. 1.0` | `EyeLookY` | Default VTS | `clamp(val, -1.0, 1.0)` | `Eyeball Y` (`ParamEyeBallY`) |
| `ParamBrowLY` | `-1.0 .. 1.0` | `Brows` | Default VTS | `clamp((val + 1.0) * 0.5, 0.0, 1.0)` | `BrowL Y` & `BrowR Y` |
| `ParamBodyAngleX` | `-10 .. 10` | `ViLuluBodyX` | **Custom Plugin** | `clamp(val, -10.0, 10.0)` | `Body X` (`ParamBodyAngleX`) |
| `ParamBodyAngleY` | `-10 .. 10` | `ViLuluBodyY` | **Custom Plugin** | `clamp(val, -10.0, 10.0)` | `Body Y` (`ParamBodyAngleY`) |
| `ParamBodyAngleZ` | `-10 .. 10` | `ViLuluBodyZ` | **Custom Plugin** | `clamp(val, -10.0, 10.0)` | `Body Z` (`ParamBodyAngleZ`) |
| `ParamEyeLSmile` | `0.0 .. 1.0` | `ViLuluEyeSmile` | **Custom Plugin** | `clamp(val, 0.0, 1.0)` | `EyeL Smile` & `EyeR Smile` |
| `ParamCheek` | `0.0 .. 1.0` | `ViLuluCheek` | **Custom Plugin** | `clamp(val, 0.0, 1.0)` | `Cheek` (`ParamCheek`) |
| `ParamBreath` | `0.0 .. 1.0` | `ViLuluBreath` | **Custom Plugin** | `clamp(val, 0.0, 1.0)` | `Breath` (`ParamBreath`) |

> **Catatan Sinkronisasi Kedip Mata:** `lulu.model3.json` memiliki grup `EyeBlink` dengan `Ids: []`. Biarkan VTube Studio menangani kedipan mata otomatis melalui fitur *Auto-Blink* di Model Settings VTS agar tidak terjadi konflik nilai pada `ParamEyeLOpen` dan `ParamEyeROpen`.

---

## 4. ROADMAP EKSEKUSI PASTI (FASE 1 – FASE 5)

### FASE 1 — Upgrade `VTSClient` untuk Translasi Parameter & Registrasi Input Kustom
**Target File:** `core/avatar/vts_client.py`, `core/scripts/config.py`
**Estimasi Waktu:** 1–2 Jam

1. **Tambahkan Registrasi Parameter Kustom saat Handshake (`_authenticate_and_sync_hotkeys`):**
   * Setelah `AuthenticationRequest` sukses, panggil `InputParameterListRequest` untuk memeriksa input yang sudah terdaftar.
   * Daftarkan 6 parameter kustom milik `ViLuluController` melalui `ParameterCreationRequest`:
     * `ViLuluBodyX` (`min: -10, max: 10, defaultValue: 0`)
     * `ViLuluBodyY` (`min: -10, max: 10, defaultValue: 0`)
     * `ViLuluBodyZ` (`min: -10, max: 10, defaultValue: 0`)
     * `ViLuluEyeSmile` (`min: 0, max: 1, defaultValue: 0`)
     * `ViLuluCheek` (`min: 0, max: 1, defaultValue: 0`)
     * `ViLuluBreath` (`min: 0, max: 1, defaultValue: 0.5`)
2. **Tambahkan Layer Translasi di `VTSClient.send_parameters()`:**
   * Konversi dictionary `Param*` dari `MotionDirector` menggunakan fungsi `_map_cubism_to_vts(values)` sesuai tabel pada **Bab 3**.
   * Pastikan hanya nilai numerik valid (`math.isfinite(val)`) yang dikirim dalam satu batch `InjectParameterDataRequest` (`mode: "set"`).
3. **Logging Throttled untuk `APIError` di `_reader()`:**
   * Jika VTS mengembalikan `messageType == "APIError"`, catat peringatan ke `_log.warning` maksimal sekali setiap 5 detik agar kegagalan binding parameter langsung terdeteksi tanpa membanjiri log 40 kali per detik.

**Kriteria Lulus Fase 1:**
* Saat `main.py` dijalankan dengan VTube Studio terbuka, log menampilkan `Authenticated VTube Studio` serta `Registered 6 custom VTS tracking inputs`.
* Tidak ada pesan `APIError` di `data/logs/vilulu.log`.

---

### FASE 2 — Konfigurasi Aplikasi VTube Studio (One-Time Setup)
**Target Lingkungan:** Aplikasi VTube Studio (Windows Desktop) dengan model `D:\MyProjects\ViLulu\assets\live2d\vtuber\v1.0\lulu.model3.json`
**Estimasi Waktu:** 30–45 Menit

1. **Aktifkan Plugin WebSocket API:**
   * Buka VTube Studio -> **Settings** (ikon roda gigi) -> tab **General Settings**.
   * Aktifkan **Start API** pada port `8001` (`ws://127.0.0.1:8001`).
   * Jalankan `python main.py` sekali, lalu klik **Allow** pada pop-up izin plugin `ViLuluController` di layar VTube Studio. Token otomatis tersimpan ke `data/vts_token.txt`.
2. **Matikan Webcam Face Tracking (Mencegah Konflik Input):**
   * Masuk ke tab **Camera / Tracking** di VTube Studio dan pastikan kamera wajah dalam keadaan **OFF**, sehingga satu-satunya sumber pergerakan model Lulu adalah injeksi API dari `ViLuluController`.
3. **Binding Input -> Output di Model Settings Lulu:**
   * Buka **Model Settings** (ikon orang + roda gigi) untuk model `lulu`.
   * Pastikan seluruh 14 parameter pada **Bab 3** terhubung dari kolom **Input** ke kolom **Output** yang sesuai:
     * `MouthOpen` -> `Mouth Open`
     * `MouthSmile` -> `Mouth Form` (set *Input Range* `0..1` ke *Output Range* `-1..1`)
     * `FaceAngleX/Y/Z` -> `Angle X/Y/Z`
     * `EyeLookX/Y` -> `Eyeball X/Y`
     * `Brows` -> `BrowL Y` & `BrowR Y` (set *Input Range* `0..1` ke *Output Range* `-1..1`)
     * `ViLuluBodyX/Y/Z` -> `Body X/Y/Z`
     * `ViLuluEyeSmile` -> `EyeL Smile` & `EyeR Smile`
     * `ViLuluCheek` -> `Cheek`
     * `ViLuluBreath` -> `Breath`
   * Aktifkan **Auto-Blink** pada `EyeL Open` dan `EyeR Open`.
4. **Buat 8 Hotkey Ekspresi & Gestur Standar:**
   * Buka tab **Hotkey Settings** (ikon papan ketik) pada model `lulu` dan buat hotkey dengan nama persis seperti di `core/scripts/config.py`:
     * Ekspresi: `Expr_Happy`, `Expr_Surprised`, `Expr_Thinking`, `Expr_Explaining`
     * Gestur: `Motion_WaveHand`, `Motion_PointBanner`, `Motion_NodAgree`, `Motion_HeartPose`

**Kriteria Lulus Fase 2:**
* Saat mengirim test ucapan via dashboard (`http://127.0.0.1:2090/dashboard`), bibir Lulu di jendela VTube Studio membuka-menutup mengikuti suku kata, kepala mengangguk/miring sesuai tanda baca, dan badan berayun lembut mengikuti ritme suara.

---

### FASE 3 — Integrasi Audio Virtual Cable & Komposisi Siaran OBS Studio
**Target Komponen:** `core/audio/audio_router.py`, VB-Audio Virtual Cable, OBS Studio
**Estimasi Waktu:** 30 Menit

1. **Verifikasi Jalur Audio Zero-Feedback Loop:**
   * Pastikan driver **VB-Audio Virtual Cable** terpasang di Windows.
   * Di `.env`, pastikan `VILULU_AUDIO_PLAYBACK=true`. Saat startup, `AudioRouter` otomatis mengunci output ke perangkat yang mengandung kata kunci `CABLE Input`.
   * **Penting:** Jangan mengaktifkan *Lip-Sync via Microphone* di VTube Studio jika injeksi parameter API (Fase 1 & 2) sudah aktif, agar gerakan mulut tidak saling bertabrakan (*double-driving*).
2. **Capture Visual Transparan ke OBS Studio:**
   * Di VTube Studio -> **Background Settings**, pilih **Color Picker** dan aktifkan opsi **Transparent in capture (Spout2 / Game Capture)**.
   * Di OBS Studio:
     * Tambahkan sumber **Spout2 Capture** (atau **Game Capture** dengan centang *Allow Transparency*) untuk menangkap karakter Lulu tanpa latar belakang.
     * Tambahkan **Browser Source** `http://127.0.0.1:2090/overlay` (1920x1080) di atas layer avatar untuk menampilkan kartu promo (`pin_product_banner`) dan subtitle ucapan Lulu.
     * Tambahkan **Audio Input Capture** yang membaca `CABLE Output (VB-Audio Virtual Cable)` agar suara F5-TTS Lulu masuk ke stream OBS sekaligus terpantau oleh operator.

**Kriteria Lulus Fase 3:**
* Suara Lulu terdengar jernih di OBS tanpa gema/loopback, subtitle overlay muncul bersamaan dengan suara, dan frame rate render bertahan stabil di `60 FPS`.

---

### FASE 4 — Pembersihan Artefak Migrasi & Penyelarasan Test Suite
**Target Direktori:** Root proyek, `core/`, `tests/`, `.gitignore`
**Estimasi Waktu:** 45 Menit

Agar codebase bersih dari sisa migrasi `src/` -> `core/` dan seluruh pengujian otomatis kembali hijau:

1. **Hapus Sisa File & Folder Mati (Dead Code):**
   * Hapus folder kosong `src/`.
   * Hapus runner simulasi lama `main_agent.py` (produksi menggunakan `main.py`).
   * Hapus modul yang sudah digantikan: `core/agent/coordinator.py`, `core/agent/queue_manager.py`, `core/avatar/godot_client.py` (beserta export-nya di `core/avatar/__init__.py`), serta folder eksperimen UI lama `dashboard/` (`app.slint`, `dashboard.py`).
   * Hapus artefak sementara `tmp/auto_enter.ps1` dan keluarkan `data/logs/vilulu.log` dari pelacakan Git (`git rm --cached data/logs/vilulu.log`).
2. **Perbarui Import di Folder `tests/`:**
   * Ubah seluruh import lama `from src.core...`, `from src.audio...`, `from src.llm...`, `from src.rag...`, `from src.moderation...`, `from src.obs...`, `from src.stream_bridge...`, dan `from src.telemetry...` pada 7 file di `tests/` agar mengarah ke paket `core.*`.
3. **Perbarui `core/scripts/check_environment.py`:**
   * Tambahkan pengecekan dukungan provider `gemini_web` selain `ollama` pada langkah `[2]` agar pre-flight check akurat sesuai konfigurasi `.env` aktif (`VILULU_LLM_PROVIDER=gemini_web`).

**Kriteria Lulus Fase 4:**
* `pytest` berjalan tanpa `ModuleNotFoundError`.
* `git status` bersih dari file sementara dan struktur direktori sepenuhnya konsisten dengan arsitektur `core/`.

---

### FASE 5 — Pengujian End-to-End & Kalibrasi Pra-Siaran (Go-Live Checklist)
**Estimasi Waktu:** 1 Jam

| Skenario Uji | Metode Eksekusi | Target Keberhasilan |
| --- | --- | --- |
| **1. Pre-Flight Check** | Jalankan `python core/scripts/check_environment.py` | Semua komponen (`Python`, `LLM`, `Catalog`, `VB-Cable`, `VTS WS :8001`, `OBS WS :4455`, `lulu.moc3`) berstatus `OK`. |
| **2. Kalibrasi Lip-Sync & Formant** | Uji kalimat vokal kontras: *"Halo semuanya, promo kuji One Piece hari ini cuma seratus ribu!"* | Bukaan mulut (`MouthOpen`) mengikuti tiap suku kata tanpa tertahan, `MouthSmile` melebar pada vokal `/i/, /e/` dan membulat pada `/o/, /u/`. |
| **3. Kalibrasi Emosi & Gestur Badan** | Uji kalimat tanya (`"Mau cek stok yang mana nih?"`), seru (`"Mantap banget!"`), dan tawa (`"Wkwkwk seru banget!"`) | Kepala miring saat `?`, badan berayun lebih energik saat `!`, mata & pipi tersenyum saat `wkwk`. |
| **4. Uji Emergency Mute / Barge-In** | Tekan tombol **Mute / Stop** di `http://127.0.0.1:2090/dashboard` saat Lulu sedang berbicara panjang | Audio berhenti `< 100 ms`, `MotionDirector.clear_timeline()` mengosongkan antrean bibir seketika, mulut kembali menutup rapat. |
| **5. Uji Ketahanan (Soak Test)** | Jalankan `--burst-test 30` dan pantau selama 60 menit | TTFA rata-rata `< 2.0 detik`, tidak ada *memory leak*, WebSocket VTS & OBS otomatis pulih jika aplikasi target di-restart. |

---

## 5. RINGKASAN URUTAN PRIORITAS EKSEKUSI

1. **Prioritas #1 (Wajib Pertama):** Terapkan translasi parameter + registrasi 6 input kustom di `core/avatar/vts_client.py` (**Fase 1**).
2. **Prioritas #2:** Lakukan *one-time binding* parameter & hotkey pada model `lulu` di aplikasi VTube Studio (**Fase 2**).
3. **Prioritas #3:** Kunci routing audio VB-Cable dan layer Spout2 + Browser Overlay di OBS Studio (**Fase 3**).
4. **Prioritas #4:** Bersihkan artefak migrasi `src/` & perbaiki import `tests/` (**Fase 4**), lalu jalankan uji menyeluruh (**Fase 5**).
