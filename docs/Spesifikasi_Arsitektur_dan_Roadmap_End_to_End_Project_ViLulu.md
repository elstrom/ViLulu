**DOKUMEN SPESIFIKASI ARSITEKTUR, REKAYASA PERFORMA & ROADMAP END-TO-END**

# PROJECT LULU
### AI Live Stream Shopping Agent

*Cetak Biru Sistem Siaran Langsung Otonom Berbasis LFM3 (lfm3:1.7b), Strategi Optimasi Latensi Sub-2 Detik, Manajemen Resource GPU/VRAM, Roadmap Produksi Fase 0–5, serta Struktur Direktori Proyek Modular.*

| Target Latensi End-to-End — (Optimal ~1,15 Detik) | Akurasi Informasi Produk — (Hybrid RAG + Guardrail) | Context Window LFM3 — (KV-Cache Teroptimasi) | Roadmap End-to-End — (Pra-M1 hingga Go-Live) |
| --- | --- | --- | --- |
| **< 2,0 Detik** | **> 95%** | **256K Token** | **6 Fase (8+ Mgg)** |

| Atribut Dokumen | Spesifikasi |
| --- | --- |
| Nama Proyek | ViLulu — AI Virtual Host & Live Stream Shopping Agent |
| Versi Dokumen | Versi 1.0 (Edisi Lengkap End-to-End & Optimasi Performa Produksi) |
| Core LLM Engine | Liquid Foundation Model 3 (lfm3:1.7b) via Ollama Server (https://eta.lulabid.com) |
| Platform Target | TikTok Live, YouTube Live, Twitch (Input Chat Teks Murni — Tanpa STT) |
| Stack Visual & Siaran | Live2D Rigged, VTube Studio (Alt: Godot 4), VB-Audio Cable, OBS Studio + Overlay |
| Tanggal Dokumen | November 2026 |

---

## BAB 1  |  RINGKASAN EKSEKUTIF & CELAH PRODUKSI YANG DISEMPURNAKAN

Project Lulu dirancang untuk membangun entitas AI Virtual Host (AI VTuber / Streamer Shopping) bernama Lulu yang mampu memandu siaran langsung perdagangan elektronik secara mandiri di TikTok Live, YouTube Live, dan Twitch. Lulu memadukan persona yang ramah, energik, dan persuasif (keseimbangan soft-selling, hard-selling, serta hiburan) dengan akurasi data katalog produk secara real-time. Untuk efisiensi daya komputasi dan kelancaran visual, karakter Lulu dibangun menggunakan model Live2D (2D Rigged) yang jauh lebih hemat GPU dibandingkan model 3D, dengan fokus pada sinkronisasi gerak bibir otomatis (lip-sync), fisika rambut, kedip mata natural, serta perubahan ekspresi emosional (happy, surprised, thinking, explaining) sesuai konteks obrolan.

Pada inti kecerdasannya, sistem mengandalkan model open-source lokal Liquid Foundation Model 3 (lfm3:1.7b) yang berjalan di atas Ollama Server pada endpoint https://eta.lulabid.com. Pemilihan model berukuran 1,7 miliar parameter dengan dukungan context window 256K dan kemampuan native function calling memberikan fondasi latensi sangat rendah. Namun, untuk menjamin sistem tidak macet, tidak berhalusinasi harga, dan tetap responsif di bawah 2 detik saat menghadapi keramaian penonton sungguhan, dokumen ini melengkapi perencanaan awal dengan lima komponen kunci berstandar produksi:

- **1. Chat Priority Queue & Deduplikasi Pintar:** Menyaring lonjakan ratusan komentar per menit dengan memberi prioritas tertinggi pada pertanyaan berniat beli (stok, harga, diskon, spesifikasi), menggabungkan pertanyaan serupa, dan membuang pesan basi secara otomatis.
- **2. Idle & Auto-Pitching Engine:** Menjaga siaran tetap hidup saat ruang chat sepi selama lebih dari 15 detik dengan memicu monolog promo terstruktur, rotasi produk unggulan, serta ajakan interaksi secara natural.
- **3. Dynamic OBS Browser Source Overlay:** Lapisan tampilan web transparan yang menerima perintah langsung dari tool pin_product_banner untuk memunculkan kartu produk (foto, harga coret, sisa stok, dan hitung mundur promo) secara mulus di layar siaran.
- **4. Latency Telemetry & Resilience Layer:** Pemantauan waktu eksekusi pada setiap milidetik lintas modul, dilengkapi circuit breaker untuk API eksternal, auto-reconnect WebSocket, dan audio fallback jika terjadi lonjakan beban jaringan.
- **5. Operator Control Panel (Human-in-the-Loop):** Antarmuka ringan bagi admin siaran untuk memantau antrean chat, melakukan tombol henti/mute darurat, menyuntikkan arahan singkat (whisper prompt), atau mengganti produk sorotan secara manual.

---

## BAB 2  |  ARSITEKTUR SISTEM END-TO-END & PIPELINE TANPA STT

Salah satu keputusan arsitektur paling efisien pada Project Lulu adalah meniadakan komponen Speech-to-Text (STT). Karena seluruh masukan penonton di siaran langsung e-commerce berbentuk pesan teks dari ruang chat, sistem dapat langsung memproses teks murni tanpa proses transkripsi audio. Keputusan ini secara langsung memangkas latensi sebesar 400 hingga 900 milidetik, menghilangkan risiko salah dengar aksen atau kebisingan mikrofon, serta membebaskan kapasitas CPU/GPU untuk sintesis suara (TTS) dan rendering siaran.

![Arsitektur Sistem Modular dan Alur Data Streaming Paralel Project Lulu](assets/gambar_2_1_arsitektur_sistem.png)

*Gambar 2.1 — Arsitektur Sistem Modular dan Alur Data Streaming Paralel Project Lulu.*

### 2.1 Alur Kerja 7 Lapis Sistem Real-Time

- **Lapis 1 — Stream Chat Bridge (Ingesti Teks Murni):** Konektor WebSocket/API membaca pesan chat dari TikTok Live, YouTube Live, dan Twitch lalu menyeragamkannya ke satu format pesan terpadu berisi ID pengguna, nama tampilan, isi pesan, stempel waktu, dan jenis event (chat biasa, follow, atau gift).
- **Lapis 2 — Safety Filter & Priority Queue:** Pesan yang masuk langsung melewati filter kata kasar, tautan phishing, dan deteksi spam. Pesan valid diberi skor prioritas lalu dimasukkan ke antrean pintar yang melakukan deduplikasi pertanyaan kembar.
- **Lapis 3 — In-Memory Hybrid RAG (Katalog Produk):** Sebelum meminta jawaban ke LLM, sistem mencari konteks produk terkait dari indeks katalog di RAM (kombinasi pencocokan SKU/nama eksak dan pencarian semantik) untuk memastikan harga, diskon, dan stok yang disuntikkan ke prompt 100% faktual.
- **Lapis 4 — Core LLM Engine (LFM3 1.7B):** Server Ollama di https://eta.lulabid.com menerima prompt terstruktur lalu mengeluarkan respons secara token-by-token (streaming) sembari memutuskan apakah perlu memanggil native function calling (misalnya mem-pin banner produk atau mengubah ekspresi Lulu).
- **Lapis 5 — Async Orchestrator, Output Guard & Text Chunker:** Orkestrator memisahkan perintah tool untuk dieksekusi secara paralel (non-blocking), memeriksa agar teks keluaran aman dari angka harga yang keliru, lalu memecah aliran token menjadi potongan frasa/kalimat pendek untuk langsung dikirim ke TTS.
- **Lapis 6 — Streaming TTS & Virtual Audio Routing:** Potongan kalimat pertama langsung diubah menjadi suara karakter Lulu dan dialirkan melalui jalur khusus VB-Audio Virtual Cable sehingga terisolasi dari suara sistem operasi lainnya.
- **Lapis 7 — Avatar Lip-Sync & Siaran OBS:** VTube Studio membaca sinyal suara dari VB-Audio Cable untuk menggerakkan bibir Lulu secara real-time bersamaan dengan perintah ekspresi WebSocket. OBS Studio menangkap tampilan transparan VTube Studio, menumpuknya dengan overlay promo dinamis, dan menyiarkannya melalui encoder NVENC.

---

## BAB 3  |  REKAYASA PERFORMA, KECEPATAN & OPTIMASI LATENSI (< 2 DETIK)

Pada siaran live shopping, kecepatan respons menentukan kesan hidup tidaknya seorang host. Jika penonton harus menunggu 4 hingga 6 detik setelah bertanya, suasana terasa kaku dan calon pembeli keburu meninggalkan siaran. Oleh sebab itu, KPI latensi kurang dari 2 detik tidak cukup hanya mengandalkan model LLM yang kecil; seluruh jalur data harus direkayasa menggunakan prinsip pipelined streaming, caching berlapis, dan isolasi beban komputasi.

### 3.1 Anggaran Waktu (Latency Budget) Terukur per Tahap

Metrik utama yang dioptimalkan bukan waktu selesainya seluruh paragraf, melainkan Time-to-First-Audio (TTFA), yaitu selisih waktu sejak pesan chat diterima sistem hingga suara pertama dan gerakan bibir Lulu mulai muncul di layar OBS. Tabel berikut memetakan anggaran waktu ketat pada setiap tahapan dengan total target optimal 1.150 ms—menyisakan margin aman sebesar 850 ms di bawah batas KPI 2.000 ms untuk menyerap fluktuasi jaringan.

| Tahap Pipeline | Target Optimal | Batas Maksimum | Mekanisme Pencapaian Kecepatan |
| --- | --- | --- | --- |
| 1. Chat Bridge & Moderasi | 15–30 ms | 60 ms | In-memory regex/Aho-Corasick + struktur antrean lokal tanpa I/O disk. |
| 2. In-Memory Hybrid RAG | 40–80 ms | 150 ms | Indeks katalog & embedding ringan tersimpan di RAM; tanpa query DB eksternal. |
| 3. LFM3 (TTFT + Klausa #1) | 300–400 ms | 700 ms | HTTP keep-alive ke eta.lulabid.com, KV-Cache prefix pinning, streaming aktif. |
| 4. Streaming TTS (Chunk #1) | 350–500 ms | 750 ms | Sentence-level chunking: kalimat pertama (6–10 kata) langsung disintesis. |
| 5. OBS & VTS Tooling | 100–180 ms (Paralel) | 0 ms (Non-Blocking) | Berjalan serentak (asinkron) di background bersama TTS, tidak menambah total waktu. |
| 6. Audio Buffer & Lip-Sync | 90–140 ms | 200 ms | Buffer PCM rendah pada VB-Audio Cable menuju mikrofon virtual VTube Studio. |
| TOTAL END-TO-END (TTFA) | ± 1.150 ms (1,15 dtk) | ≤ 1.860 ms (< 2 dtk) | Margin cadangan 850 ms pada kondisi normal; lolos KPI ketat < 2 detik. |

![Perbandingan Pendekatan Sekuensial vs Arsitektur Streaming Paralel](assets/gambar_3_1_perbandingan_latensi.png)

*Gambar 3.1 — Perbandingan Pendekatan Sekuensial (Gagal KPI) vs Arsitektur Streaming Paralel (Lolos KPI) beserta Timeline Eksekusi.*

> **Mengapa Pendekatan Sekuensial Pasti Gagal Memenuhi KPI < 2 Detik?**
> Jika sistem menunggu LLM selesai menghasilkan seluruh 3 kalimat jawaban (~1.850 ms), lalu baru mengirim seluruh teks tersebut ke TTS (~1.400 ms), kemudian memicu OBS/VTS (~240 ms), total waktu tunggu mencapai ~3.600 ms (3,6 detik). Dengan memecah teks secara real-time dan menjalankan sintesis kalimat pertama secara paralel dengan pembuatan kalimat kedua serta perintah OBS/VTS, waktu tunggu terpangkas hampir 70% menjadi ~1.150 ms.

### 3.2 Teknik Streaming Paralel & Sentence-Level Chunking

- **Pemecahan Kalimat Adaptif (First-Clause Flush):** Begitu LFM3 mengeluarkan tanda baca koma, seru, tanya, atau titik setelah minimal 5–8 kata pertama (misalnya: 'Wah, Kak Budi, stok warna hitamnya masih ready nih!'), orkestrator langsung mengirimkan frasa tersebut ke engine TTS tanpa menunggu kalimat kedua selesai dibuat. Saat Lulu mengucapkan frasa pembuka tersebut selama 2–3 detik, LLM dan TTS memiliki waktu longgar untuk menyelesaikan kalimat kedua dan ketiga di belakang layar tanpa jeda hening.
- **Eksekusi Tool Non-Blocking (Fire-and-Forget Terkendali):** Perintah visual seperti pin_product_banner, change_obs_scene, trigger_expression, dan play_animation tidak perlu menghentikan alur suara. Perintah tersebut ditembakkan melalui koneksi WebSocket persisten yang sudah terbuka sejak awal sesi siaran, sehingga banner produk muncul di layar tepat ketika Lulu mulai menyebut nama produknya.
- **Penjaga Aliran Audio Berkesinambungan (Gapless Playback Queue):** Potongan audio hasil TTS dimasukkan ke antrean pemutaran lokal yang menjahit jeda antar-chunk secara mulus (tanpa bunyi klik atau jeda panjang), sekaligus mencegah dua jawaban saling bertumpuk.

### 3.3 Optimasi Model LFM3 & Manajemen Context Window 256K

Meskipun LFM3 (lfm3:1.7b) mendukung context window sangat besar hingga 256K token, mengirim puluhan ribu token riwayat chat mentah pada setiap permintaan akan memicu fenomena prefill bottleneck yang memperpanjang Time-to-First-Token (TTFT). Oleh karena itu, memori percakapan dikelola secara disiplin melalui empat strategi berikut:

- **1. KV-Cache Prefix Pinning:** Susunan awal prompt (System Prompt Persona Lulu + Skema Definisi Tools JSON) dijaga 100% statis dan tidak pernah berubah karakter sedikit pun di tengah sesi. Dengan demikian, server Ollama di eta.lulabid.com dapat mempertahankan KV-Cache pada prefix tersebut dan hanya perlu memproses ulang token pesan baru.
- **2. Sliding Window + Ringkasan Berkala:** Alih-alih memasukkan ratusan chat lama, sistem hanya menyertakan 8 hingga 12 interaksi terakhir ditambah satu blok ringkasan konteks sesi (produk apa yang baru saja dibahas dan promo aktif saat ini). Total panjang prompt aktif dijaga pada zona emas 1.500–3.500 token agar TTFT konsisten di bawah 400 ms, sementara kapasitas 256K dicadangkan untuk sesi analisis atau injeksi spesifikasi katalog mendalam saat dibutuhkan.
- **3. Koneksi Persisten & Keep-Alive Server:** Klien ke https://eta.lulabid.com menggunakan HTTP/2 connection pooling dengan keep-alive agar bebas dari biaya jabat tangan TLS berulang (hemat 80–150 ms per chat). Di sisi server Ollama, parameter keep-alive model diatur tetap terpasang di VRAM selama jadwal live agar tidak pernah terjadi cold-start reload.
- **4. Pengendalian Panjang Output (Brevity Budget):** Persona Lulu diarahkan menghasilkan jawaban bergaya percakapan lisan yang lincah: maksimal 2 sampai 4 kalimat padat (30–60 kata) per giliran chat. Jawaban singkat meningkatkan ritme interaktif siaran sekaligus memastikan antrean chat bergerak cepat.

### 3.4 Strategi Ultra-Fast RAG & Arsitektur 3 Lapisan Cache

Katalog e-commerce live shopping umumnya berisi puluhan hingga beberapa ratus produk aktif per sesi. Menyimpan seluruh indeks katalog langsung di memori utama (RAM) jauh lebih cepat daripada mengakses database berbasis disk setiap kali ada chat:

- **Hybrid Search di RAM (< 80 ms):** Menggabungkan pencocokan kata kunci eksak (untuk kode barang, nomor etalase, atau nama merek) dengan pencarian vektor ringan (cosine similarity atas embedding kecil). Pendekatan hibrida mencegah kegagalan retrieval saat penonton mengetik singkat atau typo (misal: 'etalase 3 brp kak?').
- **Lapis Cache 1 — Catalog RAM Mirror (Background Sync):** Harga dan stok tidak pernah ditarik secara sinkron ke server e-commerce saat penonton bertanya kecuali diminta secara khusus oleh check_stock. Layanan latar belakang menyinkronkan katalog tiap 30–60 detik (atau lewat webhook saat ada transaksi) sehingga pembacaan data oleh Lulu selalu instan (< 5 ms).
- **Lapis Cache 2 — Pre-Rendered Audio Phrase Cache (Latensi 0 ms):** Frasa berulang yang sering diucapkan host (contoh: ucapan selamat datang, terima kasih atas gift, kalimat jembatan seperti 'Sebentar ya Kak, Lulu cek dulu stok etalasenya!', serta ajakan checkout) dirender menjadi file audio siap pakai sebelum siaran dimulai. Saat sistem butuh waktu ekstra—misalnya saat memanggil web_search—Lulu langsung memutar kalimat jembatan dari cache sehingga tidak pernah ada keheningan canggung.
- **Lapis Cache 3 — Semantic FAQ Cache:** Pertanyaan operasional yang berulang puluhan kali dalam satu jam siaran (misalnya jadwal pengiriman, ketersediaan COD, atau garansi toko) dicocokkan terlebih dahulu ke cache FAQ lokal. Jika kecocokan semantik melampaui ambang batas tinggi (misalnya > 0,92), sistem dapat langsung merespons atau menyuntikkan jawaban terverifikasi tanpa proses RAG penuh.

### 3.5 Manajemen Lonjakan Trafik (Chat Burst & Antrean Pintar)

Ketika jumlah penonton melonjak atau terjadi flash sale, ruang chat dapat dibanjiri 50 hingga 200 pesan per menit. Tanpa pengendalian antrean, Lulu akan terjebak menjawab pertanyaan lama sementara pertanyaan penting tenggelam. Arsitektur antrean menerapkan empat mekanisme kendali otomatis:

- **Klasifikasi 3 Tingkat Prioritas:** Prioritas 1 (Tertinggi) diberikan untuk pertanyaan berniat beli (kata kunci stok, harga, ukuran, promo, etalase, cara beli). Prioritas 2 untuk sapaan, komentar hiburan, dan apresiasi gift/follow. Prioritas 3 untuk skrip Idle Auto-Pitching saat antrean kosong.
- **Agregasi & Deduplikasi Jendela Waktu (3–5 Detik):** Jika 4 penonton menanyakan pertanyaan serupa dalam rentang beberapa detik (misalnya soal stok warna krem), sistem menggabungkannya menjadi satu tugas respons sehingga Lulu bisa menyapa beberapa nama sekaligus dalam satu jawaban efisien.
- **Kedaluwarsa Pesan (Time-to-Live / TTL):** Setiap pesan dalam antrean memiliki masa berlaku 20–30 detik. Jika antrean penuh dan pesan melampaui batas TTL, pesan non-kritis dibuang otomatis agar Lulu selalu menanggapi obrolan terkini.
- **Anti-Spam & Per-User Cooldown:** Membatasi komentar beruntun dari akun yang sama (misalnya maksimal 1 pesan diproses per 15 detik per pengguna) untuk mencegah satu orang memonopoli perhatian host.

### 3.6 Optimasi Resource Hardware (GPU, VRAM, CPU) & Pemilihan TTS

Keunggulan besar arsitektur Project Lulu adalah pemisahan beban inferensi LLM ke server endpoint https://eta.lulabid.com. Dengan demikian, komputer host siaran (workstation Windows dengan GPU konsumer 8 GB – 24 GB VRAM) tidak terbebani memori LLM dan dapat mendedikasikan seluruh performanya untuk kelancaran visual 60 FPS, sintesis suara cepat, dan encoding video.

| Komponen Sistem | Lokasi Eksekusi | Estimasi VRAM Host | Praktik Terbaik Optimasi Resource |
| --- | --- | --- | --- |
| LLM Engine (lfm3:1.7b) | Server Remote (eta.lulabid.com) | 0 MB (Di Host Lokal) | Offloaded sepenuhnya; hemat VRAM lokal & bebas thermal throttling. |
| VTube Studio (Live2D) | GPU Lokal (Ringan) | ± 0,8 – 1,5 GB | Batasi FPS avatar di 60 FPS; matikan efek post-processing berat. |
| OBS Studio + Browser Overlay | GPU NVENC + CPU Ringan | ± 1,0 – 1,8 GB | Gunakan hardware encoder NVENC (Low-Latency / CBR) agar CPU tetap lega. |
| TTS Engine Lokal (Opsional) | GPU Lokal / CPU | ± 0,3 – 2,5 GB | Piper/VITS sangat ringan (~300 MB); XTTS streaming butuh ~2–2,5 GB VRAM. |
| Orchestrator, RAG & Bridge | CPU & RAM Sistem | 0 MB VRAM (~1 GB RAM) | Berjalan murni asinkron (event-driven); pemakaian CPU rendah (< 15%). |

Perbandingan profil performa tiga pilihan engine Text-to-Speech (TTS) yang direkomendasikan untuk tahap implementasi:

| Pilihan Engine TTS | First Audio Byte | Beban VRAM Lokal | Kualitas & Karakter Suara | Rekomendasi Penggunaan |
| --- | --- | --- | --- | --- |
| Edge-TTS (Cloud Ringan) | ± 250–450 ms | 0 MB (Nol beban lokal) | Natural & stabil untuk Bahasa Indonesia | Ideal untuk Fase 1–3 & pengujian cepat; butuh koneksi internet stabil. |
| Piper / VITS Lokal (ONNX) | ± 80–180 ms | < 350 MB (CPU/GPU) | Sangat cepat, intonasi cukup baik | Terbaik jika prioritas mutlak latensi ultra-rendah & 100% offline. |
| Coqui XTTS v2 (Streaming) | ± 400–650 ms | ± 2,0–2,5 GB VRAM | Sangat ekspresif (voice cloning khas Lulu) | Ideal untuk identitas suara unik Lulu di produksi pada GPU ≥ 8 GB VRAM. |

### 3.7 Ketahanan Sistem (Resilience, Circuit Breaker & Fallback)

- **Batas Waktu Ketat (Timeout Budget):** Panggilan API eksternal seperti web_search dan curl_request dibatasi timeout keras (maksimal 1,5–2 detik). Jika melewati batas, Circuit Breaker memutus permintaan dan mengembalikan respons aman agar siaran tidak pernah membeku.
- **Graceful Audio Fallback:** Jika koneksi ke endpoint eta.lulabid.com melambat sementara (> 1,2 detik tanpa token pertama), sistem otomatis memutar satu frasa jembatan dari Audio Phrase Cache sembari menyelesaikan generasi, atau beralih sementara ke skrip promo terjadwal bila terjadi gangguan berkepanjangan.
- **Auto-Reconnect WebSocket Berlapis:** Seluruh koneksi persisten (TikTok/YouTube/Twitch Chat Bridge, VTube Studio WS, OBS WS) menggunakan strategi exponential backoff reconnect otomatis tanpa memerlukan restart aplikasi utama.

---

## BAB 4  |  SPESIFIKASI FITUR JUALAN, MODERASI & ORKESTRASI TOOLS

### 4.1 Prinsip Anti-Halusinasi Katalog Produk

Kesalahan menyebutkan harga promo atau mengklaim stok tersedia padahal kosong dapat merusak kepercayaan pembeli dan menimbulkan komplain langsung di kolom komentar. Project Lulu menerapkan aturan keras (Zero-Hallucination Policy): LFM3 dilarang menebak harga, persentase diskon, atau jumlah stok dari memori internalnya. Seluruh angka komersial wajib berasal dari konteks Hybrid RAG atau hasil pemanggilan tool internal. Selain itu, lapisan Output Guard memverifikasi angka harga dan status stok pada teks keluaran terhadap data katalog lokal sebelum teks dikirim ke TTS.

### 4.2 Daftar Lengkap Native Function Calling (LFM3 Engine)

Tabel berikut merangkum seluruh fungsi bawaan yang didaftarkan melalui skema JSON native tooling Ollama beserta perilaku eksekusinya agar tetap menjaga target performa sub-2 detik:

| Nama Tool | Kategori | Parameter Utama | Fungsi & Pemicu Penggunaan | Profil Eksekusi & Kecepatan |
| --- | --- | --- | --- | --- |
| search_products | Internal RAG | query | Mencari daftar produk relevan saat penonton menanyakan kategori, kebutuhan, atau kata kunci umum. | Sangat Cepat (< 50 ms, RAM) |
| get_product_detail | Internal RAG | product_id | Mengambil spesifikasi lengkap, keunggulan jualan, harga normal, dan promo aktif suatu item. | Sangat Cepat (< 20 ms, RAM) |
| check_stock | Internal / API | product_id | Memastikan ketersediaan stok terkini (terutama saat stok menipis atau flash sale). | Cepat (RAM Mirror / API Timeout 1 dtk) |
| web_search | Eksternal | query | Mencari info tren, komparasi umum, atau pertanyaan di luar katalog via Tavily/Serper/DDG. | Async + Audio Filler (Timeout 2 dtk) |
| curl_request | Eksternal API | url, method, headers, payload | Berinteraksi dengan backend e-commerce internal (cek voucher aktif, update katalog, webhook). | Terkendali Whitelist & Timeout 1,5 dtk |
| pin_product_banner | OBS Overlay | product_id, duration_seconds | Memunculkan pop-up kartu promo produk di layar OBS lengkap dengan timer saat Lulu menjelaskan barang. | Non-Blocking Paralel (WS < 30 ms) |
| change_obs_scene | OBS Studio | scene_name | Memindahkan tampilan siaran secara otomatis (misal dari Main Host View ke Product Spotlight). | Non-Blocking Paralel (WS < 40 ms) |
| trigger_expression | VTube Studio | emotion | Mengubah ekspresi wajah Live2D (happy, surprised, thinking, explaining) selaras dengan intonasi. | Non-Blocking Paralel (WS < 25 ms) |
| play_animation | VTube Studio | motion_name | Memicu gestur spesial seperti melambaikan tangan saat ada penonton baru/gift atau menunjuk banner. | Non-Blocking Paralel (WS < 25 ms) |

### 4.3 Lapisan Moderasi Dua Arah & Mode Idle Auto-Pitching

- **Moderasi Input (Pre-LLM — < 5 ms):** Menyaring kata kasar, ujaran kebencian, promosi kompetitor, tautan mencurigakan, dan spam karakter berulang sebelum menyentuh server LLM. Pesan yang ditolak dicatat di log audit tanpa pernah dibaca keras oleh Lulu.
- **Moderasi Output (Post-LLM — < 10 ms):** Memastikan Lulu tidak melontarkan janji palsu, klaim medis/legal sensitif, atau harga yang meleset dari basis data produk sebelum audio disintesis.
- **Idle & Auto-Pitching Engine:** Apabila tidak ada pesan valid selama lebih dari 15 detik, sistem secara otomatis mengaktifkan jadwal pitching produk unggulan (soft-selling cerita manfaat, pengingat voucher terbatas, hingga ajakan bertanya di kolom chat). Jika tiba-tiba ada chat pembeli masuk saat Lulu sedang dalam mode idle, sistem langsung memberi prioritas penuh untuk menjawab chat tersebut pada pergantian kalimat berikutnya.

---

## BAB 5  |  INTEGRASI OPERASIONAL PIPELINE VISUAL & AUDIO SIARAN

### 5.1 Alur Routing Audio Zero-Feedback Loop

Kualitas lip-sync VTube Studio sangat bergantung pada kebersihan sinyal audio yang masuk. Jika seluruh suara Windows masuk ke jalur yang sama, notifikasi sistem atau musik latar siaran akan membuat mulut Lulu bergerak sendiri saat diam. Oleh karena itu, jalur audio dipisahkan secara ketat:

- **1. Jalur Khusus Suara Lulu (VB-Audio Cable Input → Output):** Modul audio router memutar suara hasil TTS secara eksklusif ke perangkat virtual CABLE Input. Di dalam VTube Studio, perangkat mikrofon diatur membaca CABLE Output sehingga pergerakan mulut 100% hanya bereaksi terhadap suara Lulu.
- **2. Jalur Pemantauan & Siaran OBS:** OBS Studio menangkap CABLE Output sebagai sumber audio terpisah (dengan filter limiter ringan agar volume vokal konsisten), sementara musik latar santai (BGM) dan efek suara banner (ting/pop) ditempatkan di track audio OBS terpisah agar tidak memengaruhi lip-sync.

### 5.2 Integrasi VTube Studio, OBS Studio & Dynamic Banner Overlay

- **Transparansi Avatar Bersih:** VTube Studio dijalankan dengan latar belakang transparan bawaan (Color Picker transparan / Virtual Camera atau Game Capture dengan opsi Allow Transparency aktif). Cara ini lebih rapi daripada Chroma Key hijau karena tidak meninggalkan pinggiran warna di sekitar rambut Live2D.
- **Kontrol Ekspresi & Scene WebSocket:** VTube Studio WebSocket API (default port 8001) dihubungkan menggunakan token autentikasi tersimpan agar perintah ekspresi dan animasi dieksekusi instan. Sementara OBS WebSocket v5 (default port 4455) terhubung dengan sandi lokal untuk mengeksekusi perpindahan scene (Main Host, Product Spotlight, Flash Sale, BRB Screen).
- **Browser Source Overlay (Pop-Up Banner Produk):** Sebuah server web lokal ringan menyajikan halaman HTML/CSS/JS transparan yang dimasukkan ke OBS sebagai Browser Source. Saat LFM3 memanggil pin_product_banner(product_id, duration_seconds), server mendorong data produk terbaru ke halaman overlay sehingga kartu produk muncul dengan animasi halus, menampilkan foto, harga diskon, sisa stok, dan otomatis menghilang setelah durasi habis.

### 5.3 Evaluasi Renderer: VTube Studio vs Godot Engine 4 (godot-live2d)

| Opsi Renderer | Keunggulan Utama | Pertimbangan Teknis | Keputusan Arsitektur |
| --- | --- | --- | --- |
| VTube Studio (Pilihan Utama) | Siap pakai dalam hitungan jam; lip-sync audio bawaan sangat matang; stabil di 60 FPS; dukungan WebSocket API lengkap. | Kustomisasi UI menempel langsung di dalam canvas renderer terbatas (harus lewat OBS Overlay). | Direkomendasikan penuh untuk Fase 1–5 agar cepat go-live dengan risiko teknis minimal. |
| Godot Engine 4 + godot-live2d (Alternatif) | Kontrol total atas kamera, shader, interaksi fisika, serta penyatuan UI overlay promo dan avatar dalam satu aplikasi. | Membutuhkan waktu rekayasa tambahan untuk membangun sistem lip-sync fonem dan kontrol rig manual. | Cocok sebagai upgrade jangka panjang (Pasca Fase 5) jika ingin membangun studio virtual kustom. |

---

## BAB 6  |  ROADMAP PENGEMBANGAN END-TO-END (FASE 0 – FASE 5)

Roadmap inti 8 minggu dari dokumen awal diperluas secara end-to-end dengan menambahkan Fase 0 (persiapan aset dan infrastruktur pra-pengembangan) serta Fase 5 (soft launch, go-live komersial, dan iterasi berkelanjutan). Setiap fase dilengkapi gerbang validasi (Exit Criteria) terukur agar masalah performa terdeteksi sejak dini.

![Linimasa dan Quality Gate Roadmap Pengembangan End-to-End Project Lulu](assets/gambar_6_1_roadmap_pengembangan.png)

*Gambar 6.1 — Linimasa dan Quality Gate Roadmap Pengembangan End-to-End Project Lulu.*

| Fase & Durasi | Fokus Utama | Deliverable Kunci | Exit Criteria (Gerbang Validasi) |
| --- | --- | --- | --- |
| Fase 0<br>(Pra-M1: 3–5 Hari) | Infrastruktur, Aset Live2D & Katalog | Lingkungan workstation, rig Live2D Lulu (4 ekspresi + gestur), katalog terstruktur, uji ping Ollama. | Rig Live2D berjalan 60 FPS; endpoint eta.lulabid.com merespons ping < 300 ms. |
| Fase 1<br>(Minggu 1–2) | Core Engine, Hybrid RAG & Tooling | Klien streaming LFM3, KV-Cache setup, Moderation Filter, Hybrid RAG di RAM, skema seluruh Native Tools. | TTFT + Klausa #1 < 500 ms; akurasi jawaban produk > 95% pada 100 skenario uji. |
| Fase 2<br>(Minggu 3–4) | Audio Streaming, Avatar & OBS Overlay | Streaming TTS + Audio Phrase Cache, routing VB-Cable, VTS WS, OBS WS, dan Browser Source Banner Overlay. | TTFA simulasi teks-ke-suara < 1,5 detik; lip-sync, ekspresi, dan banner sinkron. |
| Fase 3<br>(Minggu 5–6) | Stream Bridge, Queue & Dashboard | Konektor TikTok/YouTube/Twitch, Priority Queue + Deduplikasi, Idle Auto-Pitching, dan Operator Dashboard. | Chat live masuk terproses otomatis tanpa race condition; fitur override/mute instan. |
| Fase 4<br>(Minggu 7–8) | Stress Test, Optimasi & Dry-Run | Uji beban 50–100 chat/menit, profiling latensi, tuning VRAM/NVENC, fine-tuning persona, dry-run 4 jam. | Rata-rata end-to-end latency < 2 detik (P95 < 2,4 dtk); zero crash selama 4 jam nonstop. |
| Fase 5<br>(Minggu 9+) | Soft Launch, Go-Live & Retraining | Siaran publik bertahap, sinkronisasi stok otomatis via API/webhook, pelacakan konversi & evaluasi mingguan. | Stabil pada jam sibuk publik; peningkatan average watch time & rasio klik produk. |

### 6.1 Rincian Eksekusi Operasional per Fase

- **Fase 0 — Persiapan Infrastruktur & Aset (Pra-Minggu 1):** Instalasi dan konfigurasi perangkat lunak inti (Python 3.11+, OBS Studio + OBS WebSocket v5, VTube Studio, VB-Audio Virtual Cable) pada mesin host. Finalisasi model Live2D Lulu termasuk parameter buka-tutup mulut, fisika rambut, kedip otomatis, dan pemetaan tombol pintas untuk ekspresi (happy, surprised, thinking, explaining) serta gestur tangan. Normalisasi data katalog awal (ID produk, SKU, nama, spesifikasi, harga normal, promo, stok, URL gambar) dan verifikasi stabilitas jaringan ke https://eta.lulabid.com.
- **Fase 1 — Core Engine, RAG & Native Function Calling (Minggu 1–2):** Pembangunan konektor asinkron ke Ollama Server dengan mode streaming token dan HTTP keep-alive. Penyusunan System Prompt persona Lulu (gaya bahasa energik, keseimbangan soft/hard-selling, dan aturan singkat 2–4 kalimat). Pembuatan lapisan Moderation Filter untuk kata terlarang dan spam. Pembangunan indeks Hybrid RAG di RAM serta pendaftaran seluruh definisi JSON Function Calling (search_products, get_product_detail, check_stock, web_search, curl_request, serta simulasi tool OBS/VTS). Pengujian otomatis terhadap 100 pertanyaan katalog dan skenario trolling.
- **Fase 2 — Sintesis Audio, Integrasi Avatar & OBS Overlay (Minggu 3–4):** Integrasi modul Text Chunker (pemecah frasa real-time) ke engine TTS pilihan serta pembuatan Audio Phrase Cache untuk kalimat sapaan dan transisi berulang. Pengaturan jalur suara terisolasi melalui VB-Audio Cable menuju VTube Studio untuk lip-sync bersih tanpa feedback. Koneksi penuh WebSocket VTube Studio (ekspresi dan animasi) serta OBS WebSocket (ganti scene). Pembangunan halaman web transparan Browser Source untuk menampilkan pop-up kartu promo dinamis saat pin_product_banner dipicu.
- **Fase 3 — Stream Chat Bridge, Orkestrator & Kontrol Operator (Minggu 5–6):** Implementasi pendengar chat real-time untuk TikTok Live, YouTube Live, dan Twitch ke dalam satu skema event seragam. Pembangunan orkestrator asinkron lengkap dengan Priority Queue (P1/P2/P3), agregasi pertanyaan kembar, TTL pesan basi, serta mode Idle Auto-Pitching saat chat hening lebih dari 15 detik. Penyediaan Operator Dashboard lokal untuk pemantauan live queue, grafik latensi langsung, tombol mute darurat, dan injeksi arahan manual (whisper prompt).
- **Fase 4 — Pengujian Beban, Optimasi Performa & Dry-Run (Minggu 7–8):** Pelaksanaan stress test menggunakan generator chat simulasi berkecepatan 50 hingga 100 pesan per menit guna mengidentifikasi bottleneck pada setiap tahapan pipeline. Optimasi alokasi VRAM dan profil encoding NVENC OBS agar frame rate avatar tetap 60 FPS tanpa dropped frames. Evaluasi gaya bicara Lulu dari log uji coba—bila diperlukan, lakukan penyempurnaan prompt atau LoRA fine-tuning terarah pada lfm3:1.7b menggunakan dataset dialog live streamer e-commerce. Ditutup dengan simulasi siaran privat (dry-run) selama 2 hingga 4 jam penuh untuk membuktikan stabilitas memori dan mekanisme auto-reconnect.
- **Fase 5 — Soft Launch, Go-Live & Iterasi Berkelanjutan (Minggu 9+):** Peluncuran siaran publik terbatas berdurasi 1–2 jam per hari dengan pendampingan operator penuh. Pengaktifan sinkronisasi katalog otomatis ke backend e-commerce agar perubahan stok dan harga flash sale langsung terbaca tanpa menghentikan siaran. Evaluasi mingguan berbasis data telemetri: meninjau produk paling sering ditanyakan, menyempurnakan daftar FAQ cache, memperketat filter moderasi, dan mengoptimalkan skrip pitching berdasarkan metrik konversi aktual.

---

## BAB 7  |  STRUKTUR DIREKTORI PROYEK MODULAR & TANGGUNG JAWAB MODUL

Struktur direktori berikut menerapkan prinsip pemisahan tanggung jawab (separation of concerns) yang ketat. Seluruh konfigurasi persona, aturan moderasi, pemetaan hotkey avatar, dan definisi tool dipisahkan dari logika program sehingga tim operasional dapat mengubah gaya jualan atau katalog produk tanpa menyentuh inti sistem.

```text
project-lulu/
├── .env.example                 # Template kredensial (URL Ollama, token VTS, sandi OBS, API keys)
├── README.md                    # Panduan arsitektur ringkas & prosedur menjalankan sistem
├── pyproject.toml               # Daftar dependensi & standar kualitas proyek
├── docker-compose.yml           # Opsional: layanan pendukung (Vector DB / Redis bila skala besar)
├── main.py                      # Titik masuk tunggal untuk memulai seluruh pipeline asinkron
│
├── config/                      # Seluruh konfigurasi deklaratif (tanpa hardcode di logika inti)
│   ├── settings.py              # Pemetaan variabel lingkungan & batas timeout performa
│   ├── persona_lulu.yaml        # System prompt, tone jualan, aturan singkat 2–4 kalimat
│   ├── tools_schema.json        # Skema JSON resmi Native Function Calling Ollama (LFM3)
│   ├── moderation_rules.yaml    # Daftar kata kasar, pola spam, whitelist URL, cooldown user
│   └── avatar_mapping.yaml      # Pemetaan emosi/animasi ke hotkey VTS & daftar scene OBS
│
├── src/                         # Kode sumber inti berbasis arsitektur pipelined asinkron
│   ├── core/                    # Otak orkestrasi: orchestrator, event_bus, chat_queue,
│   │                            # idle_manager, state_manager, dan circuit_breaker
│   ├── stream_bridge/           # Konektor chat teks murni: base, tiktok_client,
│   │                            # youtube_client, twitch_client, dan mock_client (uji beban)
│   ├── moderation/              # Keamanan dua arah: input_filter (pre-LLM) & output_guard (post-LLM)
│   ├── llm/                     # Core Intelligence: ollama_client (keep-alive & streaming),
│   │                            # prompt_builder (KV-Cache prefix), memory (sliding window), tool_router
│   ├── rag/                     # Pengetahuan produk: ingest, retriever (in-memory hybrid),
│   │                            # catalog_sync (background mirror), faq_cache, schemas
│   ├── tools/                   # Eksekutor tool: product_tools, external_tools,
│   │                            # obs_tools, dan avatar_tools
│   ├── audio/                   # Jalur suara: tts_base, edge_tts_engine, piper_engine,
│   │                            # xtts_engine, text_chunker, phrase_cache, audio_router (VB-Cable)
│   ├── avatar/                  # Kontrol visual: vts_client (utama) & godot_client (alternatif)
│   ├── obs/                     # Kontrol siaran: obs_client (WS v5) & overlay_server (banner WS)
│   └── telemetry/               # Pemantauan: latency_tracker (TTFT/TTFA), analytics, structured logger
│
├── web/                         # Antarmuka ringan berbasis web lokal
│   ├── overlay/                 # OBS Browser Source transparan (pop-up banner pin produk & timer)
│   └── dashboard/               # Panel operator live (monitor antrean, KPI real-time, tombol darurat)
│
├── data/                        # Penyimpanan data lokal (di-ignore Git kecuali file contoh)
│   ├── catalog/                 # Snapshot katalog produk terstruktur (JSON/SQLite)
│   ├── vector_store/            # Indeks lokal RAG siap muat ke RAM
│   ├── datasets/                # Dataset dialog live streamer untuk fine-tuning LFM3
│   ├── audio_cache/             # File audio pra-render untuk frasa sapaan & transisi (0 ms)
│   └── logs/                    # Log sesi siaran & laporan harian metrik latensi/konversi
│
├── assets/                      # Aset statis karakter & media siaran
│   ├── live2d/                  # Paket model rig Live2D Lulu (.moc3, tekstur, fisika)
│   ├── overlay_media/           # Ikon promo, badge diskon, placeholder foto produk
│   └── sfx/                     # Efek suara ringan (ting/pop) saat banner muncul di OBS
│
├── scripts/                     # Utilitas operasional & diagnostik pra-siaran
│   ├── check_environment.py     # Verifikasi 1-klik: Ollama, VB-Cable, VTS WS, dan OBS WS
│   ├── seed_catalog.py          # Memuat & mengindeks katalog produk ke RAG
│   ├── warm_audio_cache.py      # Membangun seluruh file audio frasa cache sebelum live
│   ├── benchmark_latency.py     # Uji beban & pelaporan persentil latensi (P50/P95/P99)
│   └── prepare_finetune.py      # Kurasi log percakapan menjadi dataset fine-tuning
│
├── tests/                       # Pengujian otomatis terstruktur (unit/, integration/, e2e/)
└── docs/                        # Dokumentasi arsitektur, panduan setup OBS/VTS & SOP Live Ops
```

### 7.1 Ringkasan Fungsi dan Alasan Desain per Direktori Utama

| Direktori | Tanggung Jawab Utama | Dampak pada Performa & Kemudahan Perawatan |
| --- | --- | --- |
| config/ | Menyimpan seluruh parameter persona, skema tool, moderasi, dan pemetaan avatar secara terpisah. | Memudahkan pembaruan promo/gaya bicara tanpa risiko merusak kestabilan sistem inti. |
| src/core/ | Orkestrator utama, priority queue, idle manager, event bus, dan circuit breaker. | Memastikan aliran data berjalan non-blocking dan tidak saling mengunci saat chat padat. |
| src/llm/ & src/rag/ | Klien streaming LFM3, manajemen KV-Cache, hybrid search di RAM, serta FAQ & catalog cache. | Menjaga TTFT tetap rendah (< 400 ms) sekaligus menjamin akurasi fakta produk > 95%. |
| src/audio/ | Abstraksi multi-TTS, sentence chunker, pre-rendered phrase cache, dan routing VB-Cable. | Memungkinkan penggantian engine TTS (Edge/Piper/XTTS) tanpa mengubah modul lain. |
| src/avatar/ & src/obs/ | Klien WebSocket VTube Studio (plus opsi Godot 4), OBS WS v5, dan server overlay banner. | Memisahkan kontrol visual sehingga eksekusi ekspresi & banner terjadi paralel dengan audio. |
| web/ (overlay & dashboard) | Halaman transparan Browser Source OBS dan panel kontrol admin operator live. | Memberi visual jualan modern sekaligus kendali manusia instan saat kondisi darurat. |
| scripts/ & tests/ | Diagnostik lingkungan pra-siaran, pemanas cache audio, benchmark latensi, dan suite uji. | Memastikan setiap sesi live dimulai dengan kesiapan 100% dan metrik kecepatan tervalidasi. |

---

## BAB 8  |  METRIK KEBERHASILAN (KPI), PROTOKOL PENGUJIAN & MANAJEMEN RISIKO

### 8.1 Matriks KPI Teknis dan Bisnis

| Metrik KPI | Target Keberhasilan | Metode Pengukuran | Ambang Peringatan (Alert) |
| --- | --- | --- | --- |
| End-to-End Latency (TTFA) | Rata-rata < 2,0 detik (Target Optimal ~1,15 dtk; P95 < 2,4 dtk) | Stempel waktu otomatis pada latency_tracker (Chat Masuk → Byte Audio Pertama). | Peringatan kuning > 1,8 dtk; merah > 2,3 dtk. |
| Akurasi Informasi Produk | > 95% tepat (0% halusinasi harga & stok) | Audit otomatis Output Guard + sampel manual 50 percakapan per sesi. | Setiap deviasi harga memicu alarm & blokir output. |
| Stabilitas Visual & Siaran | 60 FPS stabil; dropped frames < 0,5%; uptime 4 jam+ | Telemetri OBS Studio + monitor penggunaan VRAM & RAM host. | Dropped frames > 1% memicu penurunan efek overlay. |
| Kualitas Interaksi (Engagement) | Peningkatan average watch time & rasio komentar terjawab > 80% (khusus P1) | Analitik platform live (TikTok/YouTube/Twitch) + log analytics lokal. | Rasio P1 terlewat > 20% memicu tuning brevity. |
| Dampak Konversi Penjualan | Peningkatan rasio klik keranjang/banner & transaksi saat produk di-pin | Korelasi stempel waktu pin_product_banner dengan lonjakan klik e-commerce. | Evaluasi skrip pitching mingguan untuk produk pasif. |

### 8.2 Protokol Pengujian Sebelum Go-Live

- **1. Pre-Flight Environment Check (Sebelum Setiap Sesi):** Menjalankan pemeriksaan 1-klik untuk memastikan endpoint https://eta.lulabid.com merespons cepat, model lfm3:1.7b hangat di VRAM, jalur VB-Audio Cable aktif, token VTube Studio valid, koneksi OBS WebSocket terbuka, dan katalog terbaru telah termuat ke RAM.
- **2. Simulasi Lonjakan Trafik (Burst Load Testing):** Menembakkan 20, 50, hingga 100 pesan chat per menit berisi campuran pertanyaan stok, komparasi produk, sapaan, dan spam. Sistem dinyatakan lulus bila P95 latensi tetap di bawah batas aman dan pesan Prioritas 1 tidak tertunda oleh spam.
- **3. Dry-Run End-to-End 4 Jam Nonstop:** Siaran tertutup berdurasi 4 jam penuh untuk menguji ketahanan jangka panjang: memastikan tidak ada memory leak pada Python/Browser Source, koneksi WebSocket pulih otomatis saat simulasi putus jaringan 10 detik, serta sinkronisasi stok berjalan mulus di latar belakang.

### 8.3 Manajemen Risiko & Strategi Mitigasi

| Potensi Risiko Operasional | Dampak | Strategi Mitigasi Proaktif |
| --- | --- | --- |
| Lonjakan latensi jaringan ke eta.lulabid.com | Tinggi | Gunakan HTTP keep-alive, jaga ukuran prompt di 1,5K–3,5K token, dan aktifkan Audio Phrase Cache sebagai jembatan respons instan bila TTFT melewati 1,2 detik. |
| Kualitas suara TTS melambat saat kalimat panjang | Sedang | Terapkan Sentence-Level Chunking (flush tiap 6–10 kata pertama) dan sediakan fallback otomatis dari XTTS ke Edge-TTS/Piper lokal bila waktu sintesis melampaui 900 ms. |
| Perubahan stok mendadak saat flash sale | Tinggi | Sinkronisasi Catalog RAM Mirror tiap 30 detik + webhook real-time; paksa pemanggilan check_stock saat sisa stok di bawah 5 unit. |
| Banjir spam / komentar toksik dari penonton | Sedang | Filter dua lapis (< 5 ms), pembatasan 1 pesan per 15 detik per akun, serta tombol mute & blokir instan di Operator Dashboard. |
| Disconnect mendadak pada TikTok/OBS/VTS WS | Sedang | Implementasi auto-reconnect bertahap (exponential backoff) dan status indikator langsung di panel operator tanpa mematikan siaran OBS. |

> **Langkah Praktis Selanjutnya untuk Memulai Fase 0**
> Tim dapat langsung memulai Fase 0 dengan memverifikasi tiga prasyarat utama secara paralel: (1) uji throughput dan stabilitas endpoint https://eta.lulabid.com untuk model lfm3:1.7b, (2) finalisasi file rig Live2D Lulu beserta 4 hotkey ekspresi di VTube Studio, dan (3) penyiapan 15–30 produk katalog awal dalam format terstruktur sebagai bahan pengujian Hybrid RAG di Minggu 1.
