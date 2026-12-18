"""Gapless PCM audio playback queue routed to VB-Audio Virtual Cable."""

from __future__ import annotations

import asyncio
import queue
import threading
import time
import wave
from typing import Any

import numpy as np
import sounddevice as sd

from core.scripts import config
from core.engine.state_manager import StateManager
from core.telemetry.logger import get_logger

_log = get_logger("audio.router")


def find_preferred_output_device() -> tuple[int | None, str]:
    """Resolve VB-Audio Cable Input device index or fall back to OS default output."""
    try:
        devices = sd.query_devices()
    except Exception as exc:
        _log.warning("Unable to query audio devices: %s", exc)
        return None, "unavailable"

    for idx, dev in enumerate(devices):
        if int(dev.get("max_output_channels", 0)) <= 0:
            continue
        name = str(dev.get("name", ""))
        if any(kw.lower() in name.lower() for kw in config.AUDIO_PREFERRED_DEVICE_KEYWORDS):
            return idx, name

    try:
        default_out = sd.default.device[1]
        if default_out is not None and int(default_out) >= 0:
            return int(default_out), str(devices[int(default_out)]["name"])
    except Exception as exc:
        _log.warning("Unable to query default output device: %s", exc)
    return None, "system_default"


class AudioRouter:
    """Feeds synthesized PCM chunks through a single gapless output queue."""

    def __init__(self, state: StateManager) -> None:
        self._state = state
        self._device_index, self._device_name = find_preferred_output_device()
        self._pcm_queue: queue.Queue[tuple[bytes, asyncio.AbstractEventLoop | None, asyncio.Future[None] | None] | None] = queue.Queue()
        self._running: bool = False
        self._worker_thread: threading.Thread | None = None
        self._pcm_listener: Any = None
        self._on_flush: Any = None
        self._played_until: float = 0.0
        self._last_start_ts: float = 0.0

    def schedule_start(self, duration_s: float) -> float:
        '''Kembalikan jam mulai pemutaran untuk chunk ini, lalu catat durasinya.'''
        now = time.monotonic()
        start = max(now, self._played_until)
        self._played_until = start + duration_s
        _log.info("[AUDIO-SCHED] chunk mulai=%.3f selesai=%.3f dur=%.2fs", start, self._played_until, duration_s)
        return start

    def set_pcm_listener(self, listener: Any) -> None:
        """Register an async callback(pcm_bytes, sample_rate) for browser audio streaming."""
        self._pcm_listener = listener

    def set_on_flush(self, callback: Any) -> None:
        """Register a callback invoked when queued audio is flushed."""
        self._on_flush = callback

    @property
    def device_name(self) -> str:
        return self._device_name

    @property
    def is_vb_cable_active(self) -> bool:
        return any(kw.lower() in self._device_name.lower() for kw in config.AUDIO_PREFERRED_DEVICE_KEYWORDS)

    def start(self) -> None:
        """Start dedicated background audio playback thread."""
        if self._running:
            return
        self._running = True
        self._worker_thread = threading.Thread(target=self._playback_loop, name="audio_router", daemon=True)
        self._worker_thread.start()
        self._state.set_health("audio", "connected" if config.AUDIO_PLAYBACK_ENABLED else "muted_mode")
        _log.info("AudioRouter active on device [%s] %s", self._device_index, self._device_name)

    def _playback_loop(self) -> None:
        stream: sd.RawOutputStream | None = None

        def _open_stream() -> sd.RawOutputStream | None:
            if not config.AUDIO_PLAYBACK_ENABLED:
                return None
            idx, name = find_preferred_output_device()
            self._device_index = idx
            self._device_name = name
            if idx is None:
                return None
            try:
                s = sd.RawOutputStream(
                    samplerate=config.AUDIO_SAMPLE_RATE,
                    blocksize=config.AUDIO_BLOCKSIZE,
                    device=idx,
                    channels=config.AUDIO_CHANNELS,
                    dtype=config.AUDIO_DTYPE,
                )
                s.start()
                _log.info("AudioOutputStream opened on [%s] %s", idx, name)
                return s
            except Exception as exc:
                _log.warning("Could not open sounddevice stream on [%s] (%s)", idx, exc)
                return None

        stream = _open_stream()

        try:
            while self._running:
                item = self._pcm_queue.get()
                if item is None:
                    break
                pcm_bytes, loop, done_fut = item
                try:
                    if pcm_bytes and not self._state.is_muted:
                        if stream is None:
                            stream = _open_stream()
                        if stream is not None:
                            self._state.is_speaking = True
                            try:
                                stream.write(pcm_bytes)
                            except Exception as write_err:
                                _log.error("Audio stream write error: %s. Attempting to reopen stream...", write_err)
                                try:
                                    stream.stop()
                                    stream.close()
                                except Exception:
                                    pass
                                stream = _open_stream()
                                if stream is not None:
                                    stream.write(pcm_bytes)
                except Exception as exc:
                    _log.error("Audio playback cycle error: %s", exc)
                finally:
                    has_more = self._pcm_queue.qsize() > 0
                    self._state.is_speaking = has_more
                    if not has_more:
                        self._state.mark_speech_finished()
                    if loop is not None and done_fut is not None and not done_fut.done():
                        loop.call_soon_threadsafe(done_fut.set_result, None)
        finally:
            self._state.is_speaking = False
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception as exc:
                    _log.debug("Error closing audio stream: %s", exc)

    async def enqueue_pcm(self, pcm_bytes: bytes, wait_finished: bool = False) -> None:
        """Queue PCM audio chunk for gapless sequential output."""
        if not self._running or not pcm_bytes:
            return
        if self._state.is_muted:
            return
        t_start = time.monotonic()
        duration_s = len(pcm_bytes) / float(config.AUDIO_SAMPLE_RATE * 2 * config.AUDIO_CHANNELS)
        loop = asyncio.get_running_loop() if wait_finished else None
        fut = loop.create_future() if loop is not None else None
        self._pcm_queue.put((pcm_bytes, loop, fut))
        self._last_start_ts = self.schedule_start(duration_s)
        _log.info("[AUDIO-ENQ] pcm_bytes=%d est_sec=%.2f antrean=%d text=%s", len(pcm_bytes), duration_s, self._pcm_queue.qsize(), (getattr(self, "next_text", None) or "")[:40])
        if self._pcm_listener is not None:
            text = getattr(self, 'next_text', None)
            self.next_text = None
            await self._pcm_listener(pcm_bytes, config.AUDIO_SAMPLE_RATE, text, self._last_start_ts)
        if fut is not None:
            await fut
        if wait_finished:
            remaining_s = duration_s - (time.monotonic() - t_start)
            if remaining_s > 0:
                await asyncio.sleep(remaining_s)

    async def wait_until_idle(self) -> None:
        # Tunggu sampai semua PCM yang sudah masuk antrian selesai diputar.
        if not self._running:
            return
        loop = asyncio.get_running_loop()
        fut = loop.create_future()
        self._pcm_queue.put((bytes(), loop, fut))
        await fut

    def flush_pending(self) -> int:
        """Drop queued unspoken PCM chunks immediately (Emergency Mute)."""
        dropped = 0
        while not self._pcm_queue.empty():
            try:
                item = self._pcm_queue.get_nowait()
            except queue.Empty:
                break
            if item is None:
                continue
            _, loop, fut = item
            if loop is not None and fut is not None and not fut.done():
                loop.call_soon_threadsafe(fut.set_result, None)
            dropped += 1
        self._state.is_speaking = False
        self._state.mark_speech_finished()
        if self._on_flush is not None:
            try:
                self._on_flush()
            except Exception as exc:
                _log.debug("on_flush callback error: %s", exc)
        return dropped

    async def play_sfx_chime(self) -> None:
        """Play subtle banner notification chime on system monitor output (not VTS)."""
        if not config.AUDIO_PLAY_BANNER_SFX or not config.AUDIO_PLAYBACK_ENABLED:
            return
        if not config.BANNER_SFX_FILE_PATH.exists():
            return

        def _play_wav() -> None:
            try:
                with wave.open(str(config.BANNER_SFX_FILE_PATH), "rb") as wf:
                    sr = wf.getframerate()
                    frames = wf.readframes(wf.getnframes())
                arr = np.frombuffer(frames, dtype=np.int16)
                sd.play(arr, samplerate=sr, blocking=False)
            except Exception as exc:
                _log.debug("SFX chime playback skipped: %s", exc)

        await asyncio.to_thread(_play_wav)

    async def stop(self) -> None:
        """Stop background playback worker cleanly."""
        self._running = False
        self.flush_pending()
        self._pcm_queue.put(None)
        if self._worker_thread is not None:
            await asyncio.to_thread(self._worker_thread.join, 2.0)
            self._worker_thread = None
        self._state.set_health("audio", "disconnected")
