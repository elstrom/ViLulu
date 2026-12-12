"""Centralized configuration for Project ViLulu.

All project-wide parameters, constants, rules, mappings, endpoints, thresholds,
and persona definitions live exclusively in this single configuration module.
"""

from __future__ import annotations

import os
from pathlib import Path
import yaml
from dotenv import load_dotenv

# Root proyek ViLulu (3 tingkat di atas core/scripts/config.py)
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=True)

ASSETS_DIR: Path = PROJECT_ROOT / "assets"
PERSONA_YAML_PATH: Path = ASSETS_DIR / "persona_lulu.yaml"
_PERSONA_DATA: dict = yaml.safe_load(PERSONA_YAML_PATH.read_text(encoding="utf-8"))

# ---------------------------------------------------------------------------
# Project Identity & Runtime Mode
# ---------------------------------------------------------------------------
APP_NAME: str = "ViLulu"
APP_TITLE: str = "ViLulu — AI Live Stream Shopping Agent"
APP_VERSION: str = "1.0.0"
APP_HOST_TIMEZONE_OFFSET_HOURS: int = 7

# ---------------------------------------------------------------------------
# Filesystem Paths
# ---------------------------------------------------------------------------
DATA_DIR: Path = PROJECT_ROOT / "data"
CATALOG_DIR: Path = DATA_DIR / "catalog"
CATALOG_FILE_PATH: Path = CATALOG_DIR / "products.json"
FAQ_FILE_PATH: Path = CATALOG_DIR / "faq.json"
VECTOR_STORE_DIR: Path = DATA_DIR / "vector_store"
VECTOR_INDEX_FILE_PATH: Path = VECTOR_STORE_DIR / "catalog_index.pkl"
DATASETS_DIR: Path = DATA_DIR / "datasets"
FINETUNE_DATASET_PATH: Path = DATASETS_DIR / "lulu_finetune_dataset.jsonl"
AUDIO_CACHE_DIR: Path = DATA_DIR / "audio_cache"
AUDIO_CACHE_MANIFEST_PATH: Path = AUDIO_CACHE_DIR / "manifest.json"
LOGS_DIR: Path = DATA_DIR / "logs"
MAIN_LOG_FILE_PATH: Path = LOGS_DIR / "vilulu.log"
SESSIONS_LOG_DIR: Path = LOGS_DIR / "sessions"
AUDIT_LOG_FILE_PATH: Path = LOGS_DIR / "moderation_audit.jsonl"
SESSION_LOG_FILE_PATH: Path = LOGS_DIR / "session_interactions.jsonl"
TELEMETRY_LOG_FILE_PATH: Path = LOGS_DIR / "latency_telemetry.jsonl"
ANALYTICS_LOG_FILE_PATH: Path = LOGS_DIR / "analytics_events.jsonl"
CLOUDFLARED_LOG_FILE_PATH: Path = LOGS_DIR / "cloudflared.log"
VTS_TOKEN_FILE_PATH: Path = DATA_DIR / "vts_token.txt"

LIVE2D_ASSETS_DIR: Path = ASSETS_DIR / "live2d"
LIVE2D_MODEL_PATH: str = os.environ.get(
    "VILULU_LIVE2D_MODEL", "assets/live2d/vtuber/v1.0/lulu.model3.json"
)
LIVE2D_BRIDGE_ENABLED: bool = os.environ.get("VILULU_LIVE2D_BRIDGE", "true").lower() == "true"
LIVE2D_BRIDGE_HOST: str = os.environ.get("VILULU_LIVE2D_HOST", "127.0.0.1")
LIVE2D_BRIDGE_PORT: int = int(os.environ.get("VILULU_LIVE2D_PORT", "8765"))
OVERLAY_MEDIA_DIR: Path = ASSETS_DIR / "overlay_media"
SFX_ASSETS_DIR: Path = ASSETS_DIR / "sfx"
BANNER_SFX_FILE_PATH: Path = SFX_ASSETS_DIR / "banner_pop.wav"

WEB_DIR: Path = PROJECT_ROOT / "web"
WEB_OVERLAY_DIR: Path = WEB_DIR / "overlay"
WEB_DASHBOARD_DIR: Path = WEB_DIR / "dashboard"

# ---------------------------------------------------------------------------
# Core Engine & Local MCP Configuration
# ---------------------------------------------------------------------------
ENABLE_OLLAMA: bool = os.environ.get("VILULU_ENABLE_OLLAMA", "false").lower() == "true"
LLM_PROVIDER: str = os.environ.get("VILULU_LLM_PROVIDER", "gemini_web").strip().lower()
WMB_RELAY_BASE_URL: str = os.environ.get("VILULU_WMB_RELAY_URL", "http://127.0.0.1:8099")
WMB_RELAY_TIMEOUT_SECONDS: float = float(os.environ.get("VILULU_WMB_RELAY_TIMEOUT", "90.0"))
WMB_RELAY_TAB_TARGET: str = os.environ.get("VILULU_WMB_RELAY_TAB_TARGET", "").strip()
CLOUDFLARE_TUNNEL_HOST: str = os.environ.get("VILULU_CLOUDFLARE_HOST", "delta.lulabid.com").strip()
CLOUDFLARE_TUNNEL_NAME: str = os.environ.get("VILULU_CLOUDFLARE_TUNNEL", "delta.lulabid.com").strip()
CLOUDFLARE_TUNNEL_TOKEN: str = os.environ.get("VILULU_CLOUDFLARE_TOKEN", "").strip()
CLOUDFLARE_TUNNEL_TIMEOUT_SECONDS: int = int(os.environ.get("VILULU_CLOUDFLARE_TIMEOUT", "15"))
USE_LOCAL_MCP: bool = os.environ.get("VILULU_USE_LOCAL_MCP", "true").lower() == "true"

MCP_SERVERS: dict[str, str] = {}

# ---------------------------------------------------------------------------
# Ollama / LFM3 Core LLM Configuration
# ---------------------------------------------------------------------------
OLLAMA_BASE_URL: str = os.environ.get("VILULU_OLLAMA_BASE_URL", "https://eta.lulabid.com")
OLLAMA_CHAT_ENDPOINT: str = "/api/chat"
OLLAMA_TAGS_ENDPOINT: str = "/api/tags"
OLLAMA_EMBED_ENDPOINT: str = "/api/embeddings"
OLLAMA_MODEL_NAME: str = os.environ.get("VILULU_OLLAMA_MODEL", "gemma2:latest")
OLLAMA_FALLBACK_MODEL_NAME: str = os.environ.get("VILULU_OLLAMA_FALLBACK_MODEL", "lfm3-vl:latest")
OLLAMA_EMBED_MODEL_NAME: str = os.environ.get("VILULU_OLLAMA_EMBED_MODEL", "qwen3-embedding:8b")
OLLAMA_KEEP_ALIVE: str = "30m"
OLLAMA_ENABLE_THINKING: bool = False
OLLAMA_USE_HTTP2: bool = True
OLLAMA_CONNECT_TIMEOUT_SECONDS: float = 3.0
OLLAMA_READ_TIMEOUT_SECONDS: float = 12.0
OLLAMA_FIRST_TOKEN_SOFT_TIMEOUT_SECONDS: float = 1.2
AUDIO_BRIDGE_ENABLED: bool = False
OLLAMA_MAX_CONNECTIONS: int = 16
OLLAMA_MAX_KEEPALIVE_CONNECTIONS: int = 8
OLLAMA_TEMPERATURE: float = 0.7
OLLAMA_TOP_P: float = 0.9
OLLAMA_NUM_CTX: int = 4096
OLLAMA_NUM_PREDICT: int = 240
OLLAMA_MAX_TOOL_ROUNDS: int = 2
OLLAMA_PREWARM_PROMPT: str = "Siap mulai siaran."

# ---------------------------------------------------------------------------
# KV-Cache & Conversation Memory Configuration
# ---------------------------------------------------------------------------
MEMORY_SLIDING_WINDOW_TURNS: int = 10
MEMORY_SUMMARY_MAX_CHARS: int = 500
MEMORY_TARGET_MIN_TOKENS: int = 1500
MEMORY_TARGET_MAX_TOKENS: int = 3500
APPROX_CHARS_PER_TOKEN: int = 4

# ---------------------------------------------------------------------------
# Persona Lulu (Static KV-Cache Prefix)
# ---------------------------------------------------------------------------
PERSONA_NAME: str = str(_PERSONA_DATA["name"])
PERSONA_ROLE: str = str(_PERSONA_DATA["role"])
PERSONA_LULU_SYSTEM_PROMPT: str = str(_PERSONA_DATA["system_prompt"]).strip()

# ---------------------------------------------------------------------------
# Native Function Calling JSON Schema (Ollama / LFM3)
# ---------------------------------------------------------------------------
TOOLS_SCHEMA: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_products",
            "description": "Mencari daftar produk relevan di katalog RAM saat penonton menanyakan kategori, kebutuhan, atau kata kunci umum.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Kata kunci produk, kategori, atau nomor etalase."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_detail",
            "description": "Mengambil spesifikasi lengkap, keunggulan jualan, harga normal, dan promo aktif suatu item.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "ID unik produk seperti PRD-001."}
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "check_stock",
            "description": "Memastikan ketersediaan stok terkini suatu produk terutama saat stok menipis atau flash sale.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "ID unik produk yang dicek stoknya."}
                },
                "required": ["product_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Mencari informasi tren atau komparasi umum di luar katalog produk toko.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Kueri pencarian web."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_anime",
            "description": "Mencari informasi resmi anime, sinopsis, studio, atau karakter dari MyAnimeList (Jikan API) saat penonton bertanya tentang seri anime.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Judul anime atau nama seri yang ingin dicari."}
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "curl_request",
            "description": "Mengirim permintaan HTTP ke endpoint backend e-commerce internal yang diizinkan whitelist.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL target sesuai whitelist."},
                    "method": {"type": "string", "enum": ["GET", "POST"]},
                    "headers": {"type": "object", "description": "Header HTTP opsional."},
                    "payload": {"type": "object", "description": "Body JSON opsional untuk POST."},
                },
                "required": ["url", "method"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "pin_product_banner",
            "description": "Memunculkan pop-up kartu promo produk di OBS Browser Source lengkap dengan timer hitung mundur.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "ID produk yang akan di-pin di layar OBS."},
                    "duration_seconds": {"type": "integer", "description": "Durasi banner tampil dalam detik."},
                },
                "required": ["product_id", "duration_seconds"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "change_obs_scene",
            "description": "Memindahkan tampilan scene OBS Studio secara otomatis.",
            "parameters": {
                "type": "object",
                "properties": {
                    "scene_name": {
                        "type": "string",
                        "enum": ["Main Host", "Product Spotlight", "Flash Sale", "BRB Screen"],
                        "description": "Nama scene OBS tujuan.",
                    }
                },
                "required": ["scene_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "trigger_expression",
            "description": "Mengubah ekspresi wajah Live2D Lulu agar selaras dengan intonasi suara.",
            "parameters": {
                "type": "object",
                "properties": {
                    "emotion": {
                        "type": "string",
                        "enum": ["happy", "surprised", "thinking", "explaining"],
                        "description": "Nama emosi wajah Lulu.",
                    }
                },
                "required": ["emotion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "play_animation",
            "description": "Memicu gestur spesial Live2D Lulu seperti melambaikan tangan atau menunjuk banner.",
            "parameters": {
                "type": "object",
                "properties": {
                    "motion_name": {
                        "type": "string",
                        "enum": ["wave_hand", "point_banner", "nod_agree", "heart_pose"],
                        "description": "Nama gestur animasi Live2D.",
                    }
                },
                "required": ["motion_name"],
            },
        },
    },
]

VISUAL_ASYNC_TOOL_NAMES: tuple[str, ...] = (
    "pin_product_banner",
    "change_obs_scene",
    "trigger_expression",
    "play_animation",
)
DATA_SYNC_TOOL_NAMES: tuple[str, ...] = (
    "search_products",
    "get_product_detail",
    "check_stock",
    "web_search",
    "search_anime",
    "curl_request",
)

# ---------------------------------------------------------------------------
# Latency Budget, Telemetry & KPI Thresholds (Milliseconds)
# ---------------------------------------------------------------------------
KPI_TARGET_TTFA_OPTIMAL_MS: float = 1150.0
KPI_MAX_TTFA_MS: float = 2000.0
KPI_P95_TTFA_MS: float = 2400.0
KPI_STAGE_BUDGET_MS: dict[str, float] = {
    "chat_moderation_ms": 60.0,
    "hybrid_rag_ms": 150.0,
    "llm_first_clause_ms": 700.0,
    "tts_first_chunk_ms": 750.0,
    "audio_lipsync_ms": 200.0,
    "total_ttfa_ms": 1860.0,
}
ALERT_TTFA_YELLOW_MS: float = 1800.0
ALERT_TTFA_RED_MS: float = 2300.0
TELEMETRY_HISTORY_WINDOW_SIZE: int = 200
ANALYTICS_FLUSH_INTERVAL_SECONDS: float = 10.0

# ---------------------------------------------------------------------------
# Priority Queue, Deduplication & Burst Management
# ---------------------------------------------------------------------------
PRIORITY_BUY_INTENT: int = 1
PRIORITY_ENGAGEMENT: int = 2
PRIORITY_IDLE_PITCH: int = 3

BUY_INTENT_KEYWORDS: tuple[str, ...] = (
    "stok", "stock", "ready", "harga", "hrg", "brp", "berapa", "diskon", "promo",
    "voucher", "etalase", "keranjang", "beli", "checkout", "co", "ukuran", "size",
    "warna", "varian", "cod", "ongkir", "garansi", "ori", "original", "bpom",
    "spesifikasi", "spek", "bahan", "pakai", "cara", "awet", "isi", "ml", "gram",
)
ENGAGEMENT_EVENT_TYPES: tuple[str, ...] = ("gift", "follow", "share", "like", "join")

CHAT_QUEUE_MAX_SIZE: int = 300
CHAT_MESSAGE_TTL_SECONDS: float = 25.0
CHAT_DEDUP_WINDOW_SECONDS: float = 4.0
CHAT_DEDUP_SIMILARITY_THRESHOLD: float = 0.72
CHAT_USER_COOLDOWN_SECONDS: float = 3.0
CHAT_WORKER_BATCH_COLLECT_MS: int = 250

# ---------------------------------------------------------------------------
# Idle & Auto-Pitching Configuration
# ---------------------------------------------------------------------------
IDLE_AUTO_PITCH_ENABLED: bool = True
IDLE_TRIGGER_SECONDS: float = 15.0
IDLE_CHECK_INTERVAL_SECONDS: float = 1.0
IDLE_PITCH_COOLDOWN_SECONDS: float = 35.0

# ---------------------------------------------------------------------------
# Moderation Rules (Pre-LLM Input Filter & Post-LLM Output Guard)
# ---------------------------------------------------------------------------
MODERATION_PROFANITY_WORDS: tuple[str, ...] = (
    "anjing", "bangsat", "kontol", "memek", "ngentot", "tolol", "goblok",
    "bego", "asu", "bajingan", "pantek", "jancok", "keparat", "pelacur",
    "fuck", "shit", "bitch", "asshole",
)
MODERATION_COMPETITOR_PHRASES: tuple[str, ...] = (
    "toko sebelah lebih murah", "mending beli di toko lain", "link shopee",
    "cek toko sebelah", "jual murah wa", "order via wa", "dm tele",
)
MODERATION_WHITELIST_DOMAINS: tuple[str, ...] = (
    "eta.lulabid.com",
    "lulabid.com",
    "tiktok.com",
    "youtube.com",
    "twitch.tv",
)
MODERATION_MAX_REPEATED_CHAR_RUN: int = 6
MODERATION_MAX_MESSAGE_LENGTH: int = 320
MODERATION_MIN_MESSAGE_LENGTH: int = 2
MODERATION_FORBIDDEN_OUTPUT_CLAIMS: tuple[str, ...] = tuple(
    _PERSONA_DATA["guardrails"]["forbidden_claims"]
)
OUTPUT_GUARD_PRICE_TOLERANCE_RUPIAH: int = 100
OUTPUT_GUARD_SAFE_FALLBACK_TEXT: str = ""

# ---------------------------------------------------------------------------
# Hybrid RAG & 3-Layer Cache Configuration
# ---------------------------------------------------------------------------
RAG_TOP_K_RESULTS: int = 5
RAG_SERIES_MAX_ITEMS: int = 12
RAG_EXACT_MATCH_BOOST: float = 2.0
RAG_WORD_WEIGHT: float = 0.35
RAG_CHAR_NGRAM_WEIGHT: float = 0.30
RAG_BM25_WEIGHT: float = 0.35
RAG_FIELD_BOOST_NAME: float = 0.25
RAG_FIELD_BOOST_SERIES: float = 0.18
RAG_CHAR_NGRAM_RANGE: tuple[int, int] = (2, 4)
RAG_MIN_SCORE_THRESHOLD: float = 0.12
RAG_CONFIDENT_MATCH_THRESHOLD: float = 0.24
RAG_CATALOG_SYNC_INTERVAL_SECONDS: float = 30.0
RAG_LOW_STOCK_LIVE_CHECK_THRESHOLD: int = 5
RAG_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "db": ("dragon ball",),
    "dbz": ("dragon ball", "dragon ball z"),
    "tenkaichi": ("tenkaichi budokai", "dragon ball"),
    "budokai": ("tenkaichi budokai", "dragon ball"),
    "shippuden": ("naruto", "naruto shippuden"),
    "seiya": ("saint seiya", "pegasus seiya"),
    "gold saint": ("saint seiya", "gold saints"),
    "saga": ("gemini saga", "saint seiya"),
    "ikki": ("phoenix ikki", "saint seiya"),
    "chichi": ("chi chi", "chi-chi"),
    "lo": ("last one",),
    "lastone": ("last one",),
    "figur": ("figure", "masterlise"),
    "action figure": ("figure", "masterlise"),
    "gelas": ("tumbler",),
    "piring": ("round plate", "plate"),
    "tatakan": ("coaster", "rubber coaster"),
    "akrilik": ("acrylic", "acrylic stand"),
    "hadiah": ("prize", "kuji"),
    "et": ("etalase",),
    "brp": ("berapa", "harga"),
    "hrg": ("harga",),
    "spek": ("spesifikasi",),
    "ready": ("tersedia", "stok"),
    "sold": ("habis", "kosong"),
}
FAQ_CACHE_SIMILARITY_THRESHOLD: float = 0.88
FAQ_CACHE_DIRECT_THRESHOLD: float = 0.94

# ---------------------------------------------------------------------------
# External Tools, Whitelist & Circuit Breaker Configuration
# ---------------------------------------------------------------------------
EXTERNAL_WEB_SEARCH_PROVIDER: str = "ddgs"
EXTERNAL_WEB_SEARCH_MAX_RESULTS: int = 3
EXTERNAL_WEB_SEARCH_TIMEOUT_SECONDS: float = 2.0
ANIME_API_BASE_URL: str = "https://graphql.anilist.co"
ANIME_API_TIMEOUT_SECONDS: float = 5.0
ANIME_MAX_RESULTS: int = 2
EXTERNAL_CURL_TIMEOUT_SECONDS: float = 1.5
CHECK_STOCK_API_TIMEOUT_SECONDS: float = 1.0
EXTERNAL_CURL_WHITELIST_DOMAINS: tuple[str, ...] = (
    "eta.lulabid.com",
    "localhost",
    "127.0.0.1",
)
ECOMMERCE_WEBHOOK_CATALOG_URL: str = os.environ.get("VILULU_CATALOG_WEBHOOK_URL", "")
CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = 3
CIRCUIT_BREAKER_RECOVERY_SECONDS: float = 20.0

# ---------------------------------------------------------------------------
# Text Chunker & Streaming TTS Configuration
# ---------------------------------------------------------------------------
CHUNKER_FIRST_CLAUSE_MIN_WORDS: int = 6
CHUNKER_MAX_CLAUSE_WORDS: int = 26
CHUNKER_HARD_DELIMITERS: tuple[str, ...] = (".", "!", "?", "\n")
CHUNKER_SOFT_DELIMITERS: tuple[str, ...] = (",", ";", ":")

# Default Nina (arbotts, GPU). F5-TTS tetap bisa lewat VILULU_TTS_ENGINE=f5_tts.
TTS_ACTIVE_ENGINE: str = os.environ.get("VILULU_TTS_ENGINE", "arbotts_nina")
TTS_FALLBACK_ENGINE: str = ""
TTS_WHOLE_RESPONSE_MODE: bool = os.environ.get("VILULU_TTS_WHOLE_RESPONSE", "true").lower() == "true"
TTS_CHUNK_TIMEOUT_MS: float = 60000.0
TTS_REQUEST_TIMEOUT_MS: float = 60000.0
TTS_PRONUNCIATION_MAP: dict[str, str] = {
    "COD": "C O D",
    "TWS": "T W S",
    "BPOM": "B P O M",
    "SPF": "S P F",
    "ANC": "A N C",
    "USB-C": "U S B C",
    "OBS": "layar siaran",
}
TTS_PHONETIC_MAP: dict[str, str] = {
    "limited edition": "limited edisyen",
    "rubber coaster": "raber koster",
    "live shopping": "laif syoping",
    "action figure": "eksyen figyur",
    "acrylic stand": "akrilik sten",
    "bubble wrap": "babel rep",
    "best seller": "bes seler",
    "free ongkir": "fri ongkir",
    "live stream": "laif strim",
    "round plate": "raun plet",
    "merchandise": "mercendais",
    "collectible": "kolektibel",
    "collection": "koleksyen",
    "flash sale": "flesh sel",
    "art stream": "art strim",
    "masterlise": "masterlais",
    "blind box": "blain boks",
    "check out": "cek aut",
    "pre-order": "pri order",
    "pre order": "pri order",
    "thank you": "tengkyu",
    "exclusive": "eksklusif",
    "character": "karakter",
    "streaming": "striming",
    "unboxing": "anboksing",
    "official": "ofisyel",
    "original": "orijinal",
    "sold out": "sold aut",
    "last one": "las wan",
    "checkout": "cek aut",
    "discount": "diskon",
    "cashback": "kesbek",
    "paylater": "pei leter",
    "shipping": "syiping",
    "wishlist": "wislis",
    "voucher": "focer",
    "tumbler": "tambler",
    "coaster": "koster",
    "acrylic": "akrilik",
    "display": "displei",
    "special": "spesyel",
    "request": "rikues",
    "quality": "kualiti",
    "packing": "peking",
    "welcome": "welkam",
    "figure": "figyur",
    "stream": "strim",
    "follow": "folo",
    "review": "rifyu",
    "random": "rendem",
    "update": "apdet",
    "series": "seris",
    "design": "disain",
    "detail": "ditel",
    "cancel": "kensel",
    "refund": "rifan",
    "bestie": "besti",
    "please": "plis",
    "thanks": "tengs",
    "ready": "redi",
    "merch": "merc",
    "prize": "prais",
    "stock": "stok",
    "share": "syer",
    "gacha": "gaca",
    "cover": "kafer",
    "color": "kaler",
    "style": "stail",
    "sorry": "sori",
    "live": "laif",
    "sale": "sel",
    "like": "laik",
    "gift": "gif",
    "chat": "cet",
    "link": "ling",
    "cart": "kart",
    "size": "sais",
    "cute": "kyut",
    "cool": "kul",
    "nice": "nais",
    "guys": "gais",
    "bye": "bai",
}
_TTS_DATA: dict = _PERSONA_DATA.get("tts") or {}
PIPER_BINARY_PATH: str = os.environ.get("VILULU_PIPER_BIN", "")
PIPER_MODEL_PATH: str = os.environ.get("VILULU_PIPER_MODEL", "")
XTTS_API_URL: str = os.environ.get("VILULU_XTTS_URL", "http://127.0.0.1:8020/tts_stream")
XTTS_SPEAKER_WAV: str = os.environ.get("VILULU_XTTS_SPEAKER", "")
F5_TTS_MODEL_NAME: str = "F5TTS_v1_Base"
MODELS_DIR: Path = ASSETS_DIR / "models" if (ASSETS_DIR / "models").exists() else PROJECT_ROOT / "models"
F5_TTS_CKPT_PATH: Path = MODELS_DIR / "f5_tts_indo_v2.pt"
F5_TTS_VOCAB_PATH: Path = MODELS_DIR / "vocab.txt"
_configured_ref_audio = Path(str(_TTS_DATA.get("ref_audio") or ""))
if not _configured_ref_audio.is_absolute():
    _configured_ref_audio = PROJECT_ROOT / _configured_ref_audio
F5_TTS_REF_AUDIO_PATH: Path = (
    _configured_ref_audio
    if _configured_ref_audio.exists()
    else MODELS_DIR / "new_zeta.wav"
)
F5_TTS_REF_TEXT: str = str(_TTS_DATA.get("ref_text") or "Halo semuanya! Selamat datang di live shopping bareng aku, yuk kepoin hadiah keren hari ini!")
F5_TTS_NFE_STEP: int = int(_TTS_DATA.get("nfe_step") or 24)
F5_TTS_SPEED: float = float(_TTS_DATA.get("speed") or 1.0)
F5_TTS_MAX_WORDS_PER_SEGMENT: int = int(_TTS_DATA.get("max_words_per_segment") or 14)
F5_TTS_SEGMENT_PAUSE_MS: int = int(_TTS_DATA.get("segment_pause_ms") or 100)
F5_TTS_SEGMENT_FADE_MS: int = int(_TTS_DATA.get("segment_fade_ms") or 15)

FISH_SPEECH_DIR: Path = Path(os.environ.get("VILULU_FISH_SPEECH_DIR", r"C:\AI\fish-speech"))
FISH_SPEECH_PYTHON_EXE: Path = FISH_SPEECH_DIR / ".venv" / "Scripts" / "python.exe"
FISH_SPEECH_CHECKPOINT_DIR: Path = FISH_SPEECH_DIR / "checkpoints" / "fish-speech-1.5"
FISH_SPEECH_DECODER_CKPT_PATH: Path = FISH_SPEECH_CHECKPOINT_DIR / "firefly-gan-vq-fsq-8x1024-21hz-generator.pth"
FISH_SPEECH_DECODER_CONFIG: str = "firefly_gan_vq"
FISH_SPEECH_LISTEN_ADDR: str = os.environ.get("VILULU_FISH_SPEECH_LISTEN", "127.0.0.1:8021")
FISH_SPEECH_API_URL: str = os.environ.get("VILULU_FISH_SPEECH_URL", f"http://{FISH_SPEECH_LISTEN_ADDR}/v1/tts")
FISH_SPEECH_HEALTH_URL: str = os.environ.get("VILULU_FISH_SPEECH_HEALTH_URL", f"http://{FISH_SPEECH_LISTEN_ADDR}/v1/health")
FISH_SPEECH_REF_AUDIO_PATH: Path = F5_TTS_REF_AUDIO_PATH
FISH_SPEECH_REF_TEXT: str = F5_TTS_REF_TEXT
FISH_SPEECH_CHUNK_LENGTH: int = 200
FISH_SPEECH_USE_MEMORY_CACHE: str = "on"
FISH_SPEECH_TOP_P: float = 0.7
FISH_SPEECH_REPETITION_PENALTY: float = 1.2
FISH_SPEECH_TEMPERATURE: float = 0.7
FISH_SPEECH_AUTO_START: bool = True
FISH_SPEECH_HALF_PRECISION: bool = True
FISH_SPEECH_STARTUP_TIMEOUT_SECONDS: float = 90.0

# ---------------------------------------------------------------------------
# Audio Output & VB-Audio Virtual Cable Routing
# ---------------------------------------------------------------------------
AUDIO_SAMPLE_RATE: int = 24000
AUDIO_CHANNELS: int = 1
AUDIO_DTYPE: str = "int16"
AUDIO_BLOCKSIZE: int = 1024
AUDIO_PREFERRED_DEVICE_KEYWORDS: tuple[str, ...] = (
    "CABLE Input",
    "VB-Audio",
)
AUDIO_PLAYBACK_ENABLED: bool = os.environ.get("VILULU_AUDIO_PLAYBACK", "false").lower() == "true"
AUDIO_PLAY_BANNER_SFX: bool = True

# ---------------------------------------------------------------------------
# Pre-Rendered Audio Phrase Cache & Latency Humming Bridge (0 ms Latency)
# ---------------------------------------------------------------------------
AUDIO_PHRASE_CACHE: dict[str, str] = {}
AUDIO_BRIDGE_HUM_PATTERNS: tuple[tuple[float, ...], ...] = (
    (293.66, 329.63, 392.00, 329.63),
    (329.63, 392.00, 440.00, 392.00),
    (261.63, 293.66, 329.63, 293.66),
    (392.00, 329.63, 293.66, 329.63),
    (293.66, 349.23, 392.00, 440.00, 392.00),
)
AUDIO_BRIDGE_HUM_NOTE_SECONDS: float = 0.24
AUDIO_BRIDGE_HUM_GAP_SECONDS: float = 0.04
AUDIO_BRIDGE_HUM_AMPLITUDE: float = 0.14
AUDIO_BRIDGE_HUM_VIBRATO_HZ: float = 5.2
AUDIO_BRIDGE_HUM_VIBRATO_DEPTH: float = 0.012

# ---------------------------------------------------------------------------
# VTube Studio & Godot 4 Avatar Configuration
# ---------------------------------------------------------------------------
AVATAR_RENDERER: str = os.environ.get("VILULU_AVATAR_RENDERER", "vtube_studio")
VTS_WS_URL: str = os.environ.get("VILULU_VTS_WS_URL", "ws://127.0.0.1:8001")
VTS_PLUGIN_NAME: str = "ViLuluController"
VTS_PLUGIN_DEVELOPER: str = "ProjectViLulu"
VTS_AUTH_TOKEN: str = os.environ.get("VILULU_VTS_AUTH_TOKEN", "")
VTS_CONNECT_TIMEOUT_SECONDS: float = 2.0
VTS_RECONNECT_INITIAL_SECONDS: float = 1.0
VTS_RECONNECT_MAX_SECONDS: float = 30.0
VTS_RECONNECT_MULTIPLIER: float = 2.0

AVATAR_EXPRESSION_HOTKEYS: dict[str, str] = {
    "happy": "Expr_Happy",
    "surprised": "Expr_Surprised",
    "thinking": "Expr_Thinking",
    "explaining": "Expr_Explaining",
}
AVATAR_MOTION_HOTKEYS: dict[str, str] = {
    "wave_hand": "Motion_WaveHand",
    "point_banner": "Motion_PointBanner",
    "nod_agree": "Motion_NodAgree",
    "heart_pose": "Motion_HeartPose",
}
GODOT_WS_URL: str = os.environ.get("VILULU_GODOT_WS_URL", "ws://127.0.0.1:8095")

# ---------------------------------------------------------------------------
# OBS Studio WebSocket v5 & Browser Source Overlay Configuration
# ---------------------------------------------------------------------------
OBS_WS_URL: str = os.environ.get("VILULU_OBS_WS_URL", "ws://127.0.0.1:4455")
OBS_WS_PASSWORD: str = os.environ.get("VILULU_OBS_WS_PASSWORD", "")

def _obs_password_from_appdata() -> str:
    """Ambil password WebSocket dari konfigurasi OBS sendiri supaya tidak perlu diisi manual."""
    try:
        import json as _json
        cfg = Path(os.path.expandvars(r"%APPDATA%\obs-studio\plugin_config\obs-websocket\config.json"))
        return str(_json.loads(cfg.read_text(encoding="utf-8")).get("server_password") or "")
    except Exception:
        return ""


if not OBS_WS_PASSWORD:
    OBS_WS_PASSWORD = _obs_password_from_appdata()
OBS_CONNECT_TIMEOUT_SECONDS: float = 2.0
OBS_RECONNECT_INITIAL_SECONDS: float = 1.0
OBS_RECONNECT_MAX_SECONDS: float = 30.0
OBS_RECONNECT_MULTIPLIER: float = 2.0
OBS_SCENE_NAMES: tuple[str, ...] = (
    "Main Host",
    "Product Table Cam",
    "Product Spotlight",
    "Flash Sale",
    "BRB Screen",
)
OVERLAY_DEFAULT_PIN_DURATION_SECONDS: int = 20
OVERLAY_MAX_PIN_DURATION_SECONDS: int = 120

# ---------------------------------------------------------------------------
# Stream Chat Bridge Configuration (TikTok, YouTube, Twitch, Mock)
# ---------------------------------------------------------------------------
STREAM_ACTIVE_PLATFORMS: tuple[str, ...] = ("tiktok",)
TIKTOK_UNIQUE_ID: str = os.environ.get("VILULU_TIKTOK_UNIQUE_ID", "")
TIKTOK_POLL_INTERVAL_SECONDS: float = 2.0
TIKTOK_LIKE_BURST_THRESHOLD: int = 15
TIKTOK_RATE_LIMIT_BACKOFF_SECONDS: float = 15.0
YOUTUBE_VIDEO_ID: str = os.environ.get("VILULU_YOUTUBE_VIDEO_ID", "")
YOUTUBE_API_KEY: str = os.environ.get("VILULU_YOUTUBE_API_KEY", "")
YOUTUBE_POLL_INTERVAL_SECONDS: float = 2.5
TWITCH_CHANNEL: str = os.environ.get("VILULU_TWITCH_CHANNEL", "")
TWITCH_OAUTH_TOKEN: str = os.environ.get("VILULU_TWITCH_OAUTH_TOKEN", "")
TWITCH_NICKNAME: str = os.environ.get("VILULU_TWITCH_NICKNAME", "justinfan12345")
TWITCH_IRC_WS_URL: str = "wss://irc-ws.chat.twitch.tv:443"
BRIDGE_RECONNECT_INITIAL_SECONDS: float = 1.0
BRIDGE_RECONNECT_MAX_SECONDS: float = 30.0
BRIDGE_RECONNECT_MULTIPLIER: float = 2.0

# ---------------------------------------------------------------------------
# Mock Stress Test & Benchmark Defaults
# ---------------------------------------------------------------------------
MOCK_STRESS_RATES_PER_MINUTE: tuple[int, ...] = (20, 50, 100)
MOCK_STRESS_DEFAULT_RATE_PER_MINUTE: int = 60
MOCK_STRESS_SAMPLE_MESSAGES: tuple[dict[str, str], ...] = (
    {"user_id": "mock_u1", "username": "Kak Budi", "text": "Etalase 1 masih tersedia gak kak?", "event_type": "chat"},
    {"user_id": "mock_u2", "username": "Sinta_99", "text": "Ada kuji Naruto gak Lulu?", "event_type": "chat"},
    {"user_id": "mock_u3", "username": "Riko", "text": "Bisa bayar di tempat COD gak kak?", "event_type": "chat"},
    {"user_id": "mock_u4", "username": "Rani", "text": "Halo Lulu, hari ini bahas apa aja nih?", "event_type": "chat"},
)

# ---------------------------------------------------------------------------
# Local Web Server (Overlay Browser Source & Operator Dashboard)
# ---------------------------------------------------------------------------
WEB_SERVER_HOST: str = os.environ.get("VILULU_WEB_HOST", "127.0.0.1")
# Default 2090 (8090 dipakai proyek web-mcp-bridge lain). Bridge 8198/8199 tidak diubah.
WEB_SERVER_PORT: int = int(os.environ.get("VILULU_WEB_PORT", "2090"))
WEB_DASHBOARD_PUSH_INTERVAL_SECONDS: float = 0.5
WEB_RECENT_CHAT_LOG_LIMIT: int = 50
WEB_RECENT_AUDIT_LOG_LIMIT: int = 30

