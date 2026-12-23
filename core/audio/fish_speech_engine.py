"""Local Fish Speech 1.5 HTTP TTS adapter with managed server lifecycle."""

from __future__ import annotations

import asyncio
import base64
import os
import subprocess
import time

import httpx

from core.audio.text_sanitizer import sanitize_for_tts
from core.audio.tts_base import TTSEngineBase, decode_audio_bytes_to_pcm
from core.scripts import config
from core.telemetry.logger import get_logger

_log = get_logger("audio.fish_speech")


class FishSpeechEngine(TTSEngineBase):
    """Streaming-compatible HTTP client for local Fish Speech 1.5 voice-cloning server."""

    name = "fish_speech"

    def __init__(self) -> None:
        self._client = httpx.AsyncClient(timeout=config.TTS_CHUNK_TIMEOUT_MS / 1000.0)
        self._server_proc: subprocess.Popen[bytes] | None = None
        self._ref_audio_b64: str | None = None
        self._lock = asyncio.Lock()

    def _get_ref_audio_b64(self) -> str:
        """Load and cache the base64-encoded reference audio clip."""
        if self._ref_audio_b64 is None:
            ref_path = config.FISH_SPEECH_REF_AUDIO_PATH
            if not ref_path.exists():
                raise FileNotFoundError(f"Reference audio Fish Speech tidak ditemukan: {ref_path}")
            self._ref_audio_b64 = base64.b64encode(ref_path.read_bytes()).decode("ascii")
        return self._ref_audio_b64

    async def _is_server_healthy(self) -> bool:
        """Check whether the Fish Speech API server responds on its health endpoint."""
        try:
            resp = await self._client.get(config.FISH_SPEECH_HEALTH_URL, timeout=2.0)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def _spawn_server(self) -> subprocess.Popen[bytes]:
        """Launch the local Fish Speech API server in its dedicated venv."""
        py_exe = config.FISH_SPEECH_PYTHON_EXE
        api_script = config.FISH_SPEECH_DIR / "tools" / "api_server.py"
        if not py_exe.exists():
            raise FileNotFoundError(f"Python venv Fish Speech tidak ditemukan: {py_exe}")
        if not api_script.exists():
            raise FileNotFoundError(f"Script api_server.py Fish Speech tidak ditemukan: {api_script}")
        if not config.FISH_SPEECH_CHECKPOINT_DIR.exists():
            raise FileNotFoundError(f"Checkpoint Fish Speech tidak ditemukan: {config.FISH_SPEECH_CHECKPOINT_DIR}")

        cmd = [
            str(py_exe),
            str(api_script),
            "--listen",
            config.FISH_SPEECH_LISTEN_ADDR,
            "--llama-checkpoint-path",
            str(config.FISH_SPEECH_CHECKPOINT_DIR),
            "--decoder-checkpoint-path",
            str(config.FISH_SPEECH_DECODER_CKPT_PATH),
            "--decoder-config-name",
            config.FISH_SPEECH_DECODER_CONFIG,
        ]
        if config.FISH_SPEECH_HALF_PRECISION:
            cmd.append("--half")

        _log.info("Starting Fish Speech API server on %s...", config.FISH_SPEECH_LISTEN_ADDR)
        log_path = config.LOGS_DIR / "fish_speech.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_file = open(log_path, "ab")
        env = os.environ.copy()
        env["PYTHONPATH"] = str(config.FISH_SPEECH_DIR)
        return subprocess.Popen(
            cmd,
            cwd=str(config.FISH_SPEECH_DIR),
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    async def warm_up(self) -> None:
        """Ensure reference audio exists and start the Fish Speech server if configured."""
        async with self._lock:
            self._get_ref_audio_b64()
            if await self._is_server_healthy():
                _log.info("FishSpeechEngine connected to existing server at %s", config.FISH_SPEECH_LISTEN_ADDR)
                return
            if not config.FISH_SPEECH_AUTO_START:
                raise RuntimeError(
                    f"Fish Speech server tidak berjalan di {config.FISH_SPEECH_HEALTH_URL}"
                )

            if self._server_proc is None or self._server_proc.poll() is not None:
                self._server_proc = self._spawn_server()

            deadline = time.monotonic() + config.FISH_SPEECH_STARTUP_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                if self._server_proc.poll() is not None:
                    raise RuntimeError(
                        f"Fish Speech server berhenti saat startup (exit code {self._server_proc.returncode})"
                    )
                if await self._is_server_healthy():
                    _log.info("FishSpeechEngine server ready at %s", config.FISH_SPEECH_LISTEN_ADDR)
                    return
                await asyncio.sleep(1.0)

            raise TimeoutError(
                f"Fish Speech server timeout setelah {config.FISH_SPEECH_STARTUP_TIMEOUT_SECONDS}s"
            )

    async def synthesize_pcm(self, text: str) -> bytes:
        """Synthesize Indonesian text via Fish Speech /v1/tts into mono int16 PCM."""
        clean = sanitize_for_tts(text)
        if not clean:
            return b""
        if not await self._is_server_healthy():
            await self.warm_up()

        payload = {
            "text": clean,
            "chunk_length": config.FISH_SPEECH_CHUNK_LENGTH,
            "format": "wav",
            "references": [
                {
                    "audio": self._get_ref_audio_b64(),
                    "text": config.FISH_SPEECH_REF_TEXT,
                }
            ],
            "use_memory_cache": config.FISH_SPEECH_USE_MEMORY_CACHE,
            "normalize": True,
            "streaming": False,
            "top_p": config.FISH_SPEECH_TOP_P,
            "repetition_penalty": config.FISH_SPEECH_REPETITION_PENALTY,
            "temperature": config.FISH_SPEECH_TEMPERATURE,
        }
        resp = await self._client.post(config.FISH_SPEECH_API_URL, json=payload)
        resp.raise_for_status()
        return await decode_audio_bytes_to_pcm(resp.content, input_format="wav")

    async def aclose(self) -> None:
        """Close HTTP client and stop managed Fish Speech server subprocess."""
        await self._client.aclose()
        if self._server_proc is not None and self._server_proc.poll() is None:
            self._server_proc.terminate()
            try:
                await asyncio.to_thread(self._server_proc.wait, 5)
            except subprocess.TimeoutExpired:
                self._server_proc.kill()
            _log.info("Fish Speech server stopped")
