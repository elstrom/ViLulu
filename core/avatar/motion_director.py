'''Procedural Live2D motion director: TTS prosody and text cues into spring-smoothed VTS parameters.'''

from __future__ import annotations

import asyncio
import math
import time
from collections import deque
from typing import Protocol

import numpy as np

from core.telemetry.logger import get_logger

_log = get_logger('avatar.motion')

TICK_HZ = 30.0
SYNC_DELAY_S = 0.12
SILENCE_TIMEOUT_S = 0.35
F0_MIN = 80.0
F0_MAX = 400.0
TEXT_DECAY_TAU_S = 1.5


class ParamSink(Protocol):
    async def send_parameters(self, values: dict[str, float]) -> None: ...


class _Spring:
    '''Critically damped spring for one Live2D parameter.'''

    __slots__ = ('x', 'v', 'omega', 'lo', 'hi')

    def __init__(self, omega: float, lo: float, hi: float) -> None:
        self.x = 0.0
        self.v = 0.0
        self.omega = omega
        self.lo = lo
        self.hi = hi

    def step(self, target: float, dt: float) -> float:
        target = min(max(target, self.lo), self.hi)
        accel = self.omega * self.omega * (target - self.x) - 2.0 * self.omega * self.v
        self.v += accel * dt
        self.x += self.v * dt
        self.x = min(max(self.x, self.lo), self.hi)
        return self.x


# name: (omega, lo, hi)
_PARAM_SPECS = {
    'ParamMouthOpenY': (25.0, 0.0, 1.0),
    'ParamAngleX': (6.0, -30.0, 30.0),
    'ParamAngleY': (6.0, -30.0, 30.0),
    'ParamAngleZ': (5.0, -30.0, 30.0),
    'ParamEyeBallX': (8.0, -1.0, 1.0),
    'ParamEyeBallY': (8.0, -1.0, 1.0),
    'ParamEyeSmile': (5.0, 0.0, 1.0),
    'ParamBrowLY': (6.0, -1.0, 1.0),
    'ParamBrowRY': (6.0, -1.0, 1.0),
    'ParamBodyAngleX': (3.0, -10.0, 10.0),
}


def _estimate_f0(x: np.ndarray, sample_rate: int) -> float:
    '''Estimate pitch with autocorrelation; returns 0.0 when the chunk is unvoiced.'''
    x = x - x.mean()
    if x.size < 64 or float(np.max(np.abs(x))) < 1e-3:
        return 0.0
    lag_min = int(sample_rate / F0_MAX)
    lag_max = min(int(sample_rate / F0_MIN), x.size - 1)
    if lag_max <= lag_min:
        return 0.0
    ac = np.correlate(x, x, mode='full')[x.size - 1:]
    if ac[0] <= 0.0:
        return 0.0
    lag = int(np.argmax(ac[lag_min:lag_max])) + lag_min
    if ac[lag] < 0.3 * ac[0]:
        return 0.0
    return sample_rate / lag


def analyze_pcm(pcm_bytes: bytes, sample_rate: int) -> tuple[float, float]:
    '''Return (rms in 0..1, f0 in Hz or 0.0) for mono int16 PCM.'''
    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    if samples.size == 0:
        return 0.0, 0.0
    rms = float(np.sqrt(np.mean(samples * samples)))
    return rms, _estimate_f0(samples, sample_rate)


class MotionDirector:
    '''Blends TTS prosody and text cues into smoothed Live2D parameter targets at a fixed tick rate.'''

    def __init__(self, sink: ParamSink) -> None:
        self._sink = sink
        self._springs = {name: _Spring(*spec) for name, spec in _PARAM_SPECS.items()}
        self._samples: deque[tuple[float, float, float]] = deque(maxlen=512)
        self._cur: tuple[float, float] = (0.0, 0.0)
        self._cur_ts = 0.0
        self._pitch_ema = 0.0
        self._text: dict[str, float] = {'brow': 0.0, 'tilt': 0.0, 'pitch': 0.0, 'smile': 0.0, 'energy': 0.0}
        self._t0 = time.monotonic()
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if not self.running:
            self._task = asyncio.create_task(self._run(), name='motion_director')

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    def feed_pcm(self, pcm_bytes: bytes, sample_rate: int) -> None:
        '''Called when a TTS chunk is enqueued. The sample is shown SYNC_DELAY_S later to match playback latency.'''
        now = time.monotonic()
        rms, f0 = analyze_pcm(pcm_bytes, sample_rate)
        self._samples.append((now + SYNC_DELAY_S, rms, f0))
        if not self.running:
            self.start()

    def feed_text(self, text: str) -> None:
        '''Set text-cue biases from punctuation and simple keywords. No LLM and no tags are needed.'''
        low = (text or '').lower()
        bias = dict.fromkeys(self._text, 0.0)
        if '?' in low:
            bias['brow'] += 0.6
            bias['tilt'] += 0.5
        if '!' in low:
            bias['brow'] += 0.4
            bias['energy'] += 0.6
        if any(w in low for w in ('wkwk', 'haha', 'hehe', 'xixi')):
            bias['smile'] += 0.8
            bias['energy'] += 0.3
        if '...' in low or '…' in low:
            bias['pitch'] -= 0.5
            bias['brow'] -= 0.3
        if any(w in low for w in ('seru', 'keren', 'asik', 'wah', 'mantap', 'gila')):
            bias['smile'] += 0.4
            bias['brow'] += 0.3
        for key in bias:
            self._text[key] = min(1.0, max(-1.0, bias[key]))

    def _current_sample(self, now: float) -> tuple[float, float]:
        while self._samples and self._samples[0][0] <= now:
            ts, rms, f0 = self._samples.popleft()
            self._cur = (rms, f0)
            self._cur_ts = ts
        if now - self._cur_ts > SILENCE_TIMEOUT_S:
            return 0.0, 0.0
        return self._cur

    def _targets(self, rms: float, f0: float, now: float) -> dict[str, float]:
        mouth = min(1.0, rms * 5.0)
        pitch_norm = 0.0
        if f0 > 0.0:
            if self._pitch_ema <= 0.0:
                self._pitch_ema = f0
            self._pitch_ema += 0.02 * (f0 - self._pitch_ema)
            pitch_norm = max(-1.0, min(1.0, (f0 - self._pitch_ema) / self._pitch_ema * 4.0))
        t = now - self._t0
        idle_a = 0.5 * math.sin(2 * math.pi * 0.23 * t) + 0.5 * math.sin(2 * math.pi * 0.11 * t + 1.3)
        idle_b = math.sin(2 * math.pi * 0.17 * t + 0.7)
        tx = self._text
        return {
            'ParamMouthOpenY': mouth,
            'ParamAngleX': 6.0 * pitch_norm + 3.0 * idle_a,
            'ParamAngleY': -6.0 * tx['pitch'] + 2.0 * idle_b,
            'ParamAngleZ': 8.0 * tx['tilt'] + 3.0 * idle_a,
            'ParamEyeBallX': 0.3 * idle_a,
            'ParamEyeBallY': 0.2 * idle_b,
            'ParamEyeSmile': tx['smile'],
            'ParamBrowLY': 0.7 * tx['brow'] + 0.3 * mouth,
            'ParamBrowRY': 0.7 * tx['brow'] + 0.3 * mouth,
            'ParamBodyAngleX': 4.0 * pitch_norm + 2.0 * idle_b,
        }

    def _decay_text(self, dt: float) -> None:
        k = math.exp(-dt / TEXT_DECAY_TAU_S)
        for key in self._text:
            self._text[key] *= k

    async def _run(self) -> None:
        period = 1.0 / TICK_HZ
        last = time.monotonic()
        while True:
            await asyncio.sleep(period)
            now = time.monotonic()
            dt = min(0.1, now - last)
            last = now
            rms, f0 = self._current_sample(now)
            targets = self._targets(rms, f0, now)
            values = {name: spring.step(targets[name], dt) for name, spring in self._springs.items()}
            self._decay_text(dt)
            try:
                await self._sink.send_parameters(values)
            except Exception as exc:  # keep the tick loop alive on transient send errors
                _log.debug('motion send failed: %s', exc)
