"""Procedural Live2D motion director.

Turns TTS prosody (per-frame lip-sync timeline), text cues and idle noise into
spring-smoothed Live2D parameters. One tick loop drives every output sink
(VTube Studio and the web Live2D viewer) so both avatars stay in sync.
"""

from __future__ import annotations

import asyncio
import math
import random
import time
from collections import deque
from typing import Protocol

from core.avatar.lipsync import F0_MAX, F0_MIN, LipFrame, analyze_pcm_frames
from core.telemetry.logger import get_logger

_log = get_logger('avatar.motion')

TICK_HZ = 40.0
# Small lead so parameter changes land on the audio buffer, not after it.
SYNC_DELAY_S = 0.10
SILENCE_TIMEOUT_S = 0.35
TEXT_DECAY_TAU_S = 1.5
# Gerakan idle body dibekukan selama jawaban LLM masuk, lalu lanjut setelah jeda ini.
IDLE_FREEZE_HOLD_S = 3.0


class ParamSink(Protocol):
    async def send_parameters(self, values: dict[str, float]) -> object: ...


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


# name: (omega, lo, hi). Only parameters that exist in lulu.cdi3.json.
_PARAM_SPECS = {
    'ParamMouthOpenY': (20.0, 0.0, 1.0),
    'ParamMouthForm': (12.0, -1.0, 1.0),
    'ParamAngleX': (6.0, -30.0, 30.0),
    'ParamAngleY': (6.0, -30.0, 30.0),
    'ParamAngleZ': (5.0, -30.0, 30.0),
    'ParamEyeBallX': (8.0, -1.0, 1.0),
    'ParamEyeBallY': (8.0, -1.0, 1.0),
    'ParamEyeLSmile': (5.0, 0.0, 1.0),
    'ParamEyeRSmile': (5.0, 0.0, 1.0),
    'ParamBrowLY': (6.0, -1.0, 1.0),
    'ParamBrowRY': (6.0, -1.0, 1.0),
    'ParamCheek': (4.0, 0.0, 1.0),
    'ParamBodyAngleX': (7.0, -10.0, 10.0),
    'ParamBodyAngleY': (7.0, -10.0, 10.0),
    'ParamBodyAngleZ': (7.0, -10.0, 10.0),
    'ParamBreath': (2.0, 0.0, 1.0),
    'ParamEyeLOpen': (8.0, 0.0, 1.0),
    'ParamEyeROpen': (8.0, 0.0, 1.0),
}


def _estimate_f0(x, sample_rate: int) -> float:
    '''Deprecated shim kept for callers of the old API; use lipsync.analyze_pcm_frames.'''
    import numpy as np

    x = np.asarray(x, dtype=np.float32)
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
    '''Return (mean openness 0..1, mean f0 Hz or 0.0) for one PCM chunk.'''
    frames = analyze_pcm_frames(pcm_bytes, sample_rate)
    if not frames:
        return 0.0, 0.0
    voiced = [f for f in frames if f.f0 > 0.0]
    mean_open = sum(f.open for f in frames) / len(frames)
    mean_f0 = sum(f.f0 for f in voiced) / len(voiced) if voiced else 0.0
    return mean_open, mean_f0


class MotionDirector:
    '''Blends lip-sync frames and text cues into smoothed Live2D parameters at a fixed tick rate.'''

    def __init__(self, sink: ParamSink) -> None:
        self._sink = sink
        self._springs = {name: _Spring(*spec) for name, spec in _PARAM_SPECS.items()}
        # (ts, open, form, energy, f0) absolute monotonic timestamps
        self._timeline: deque[tuple[float, float, float, float, float]] = deque(maxlen=4096)
        self._timeline_end_ts = 0.0
        self._cur: tuple[float, float, float, float, float] = (0.0, 0.0, 0.0, 0.0, 0.0)
        self._cur_ts = 0.0
        self._pitch_ema = 0.0
        self._energy_ema = 0.0
        self._text: dict[str, float] = {'brow': 0.0, 'tilt': 0.0, 'pitch': 0.0, 'smile': 0.0, 'energy': 0.0}
        self._t0 = time.monotonic()
        self._task: asyncio.Task[None] | None = None
        self.last_values: dict[str, float] = {}
        self._expr_override: dict[str, float] = {}
        self._manual_override: dict[str, float] = {}
        self._idle_gain = 1.0
        self._target_idle_gain = 1.0  # target for smooth transition
        self._body_keys: list = []
        self._body_key_active = False
        self._body_prev = (0.0, 0.0, 0.0)
        self._freeze_until = 0.0
        self._freeze_active = False
        self._trace_n = 0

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

    def clear_timeline(self) -> None:
        self._body_keys.clear()
        self._body_key_active = False
        '''Drop any queued lip-sync frames immediately (used on mute/flush).'''
        self._timeline.clear()
        self._timeline_end_ts = 0.0
        self._cur = (0.0, 0.0, 0.0, 0.0, 0.0)
        self._cur_ts = 0.0

    def feed_frames(self, frames: list[LipFrame], start_ts: float | None = None) -> None:
        '''Schedule an analyzed chunk sequentially after any queued audio.'''
        if not frames:
            return
        now = time.monotonic()
        base_start = (start_ts if start_ts is not None else now) + SYNC_DELAY_S
        start = max(base_start, self._timeline_end_ts) if start_ts is None else base_start
        frame_step = (frames[1].t - frames[0].t) if len(frames) > 1 else 0.04
        for frame in frames:
            self._timeline.append((start + frame.t, frame.open, frame.form, frame.energy, frame.f0))
        self._timeline_end_ts = start + frames[-1].t + frame_step
        if not self.running:
            self.start()

    def feed_pcm(self, pcm_bytes: bytes, sample_rate: int, start_ts: float | None = None) -> None:
        '''Analyze a raw PCM chunk and schedule it. Kept as the simple entry point.'''
        self.feed_frames(analyze_pcm_frames(pcm_bytes, sample_rate), start_ts=start_ts)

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

    def _sample_at(self, now: float) -> tuple[float, float, float, float]:
        '''Interpolate the lip-sync timeline at `now`; returns (open, form, energy, f0).'''
        while self._timeline and self._timeline[0][0] <= now:
            self._cur = self._timeline.popleft()
            self._cur_ts = self._cur[0]
        open_v, form_v, energy_v, f0_v = self._cur[1], self._cur[2], self._cur[3], self._cur[4]
        if self._timeline:
            nxt = self._timeline[0]
            span = nxt[0] - self._cur_ts
            if span > 1e-4:
                k = min(1.0, max(0.0, (now - self._cur_ts) / span))
                open_v += (nxt[1] - open_v) * k
                form_v += (nxt[2] - form_v) * k
                energy_v += (nxt[3] - energy_v) * k
                if nxt[4] > 0.0 and f0_v > 0.0:
                    f0_v += (nxt[4] - f0_v) * k
        if now - self._cur_ts > SILENCE_TIMEOUT_S:
            return 0.0, 0.0, 0.0, 0.0
        return open_v, form_v, energy_v, f0_v

    def _targets(self, open_v: float, form_v: float, energy_v: float, f0_v: float, now: float) -> dict[str, float]:
        mouth = min(1.0, max(0.0, open_v))
        self._energy_ema += 0.15 * (energy_v - self._energy_ema)
        energy = self._energy_ema

        pitch_norm = 0.0
        if f0_v > 0.0:
            if self._pitch_ema <= 0.0:
                self._pitch_ema = f0_v
            self._pitch_ema += 0.05 * (f0_v - self._pitch_ema)
            pitch_norm = max(-1.0, min(1.0, (f0_v - self._pitch_ema) / self._pitch_ema * 4.0))

        t = now - self._t0
        idle_a = 0.5 * math.sin(2 * math.pi * 0.23 * t) + 0.5 * math.sin(2 * math.pi * 0.11 * t + 1.3)
        idle_b = math.sin(2 * math.pi * 0.17 * t + 0.7)
        idle_c = math.sin(2 * math.pi * 0.09 * t + 2.1)
        ig = self._idle_gain
        idle_a *= ig
        idle_b *= ig
        idle_c *= ig
        body_a, body_b, body_c = idle_a, idle_b, idle_c
        tx = self._text
        smile = max(0.0, min(1.0, tx['smile'] + 0.15 * energy))
        breath = 0.5 + 0.5 * math.sin(2 * math.pi * 0.21 * t)
        bx, by, bz = self._body_key_value(now)
        if self._freeze_active and now >= self._freeze_until:
            _log.info('[FREEZE] idle body LEPAS, gerak lagi')
            self._freeze_active = False
        return {
            'ParamMouthOpenY': mouth,
            'ParamMouthForm': max(-1.0, min(1.0, form_v * (0.4 + 0.6 * mouth))),
            'ParamAngleX': 7.0 * pitch_norm + 4.0 * idle_a,
            'ParamAngleY': -5.0 * tx['pitch'] + 3.0 * energy + 2.0 * idle_b,
            'ParamAngleZ': 8.0 * tx['tilt'] + 3.0 * idle_a,
            'ParamEyeBallX': 0.35 * idle_a,
            'ParamEyeBallY': 0.25 * idle_b,
            'ParamEyeLSmile': smile,
            'ParamEyeRSmile': smile,
            'ParamBrowLY': 0.7 * tx['brow'] + 0.3 * mouth,
            'ParamBrowRY': 0.7 * tx['brow'] + 0.3 * mouth,
            'ParamCheek': 0.35 * smile,
            'ParamBodyAngleX': 5.0 * pitch_norm + 3.0 * energy + 2.0 * body_b + bx,
            'ParamBodyAngleY': 2.0 * body_c + by,
            'ParamBodyAngleZ': 3.0 * tx['tilt'] + 2.0 * body_a + bz,
            'ParamBreath': breath,
            'ParamEyeLOpen': 1.0,
            'ParamEyeROpen': 1.0,
        }

    def set_expression_override(self, values: dict) -> None:
        self._expr_override = {k: float(v) for k, v in values.items()}
        self._target_idle_gain = 0.0 if (self._expr_override or self._manual_override) else 1.0

    def clear_expression_override(self) -> None:
        self._expr_override = {}
        self._target_idle_gain = 0.0 if self._manual_override else 1.0

    def set_manual_override(self, values: dict) -> None:
        """Manual control (Kontrol Ekspresi Avatar). Wins over LLM tag timeline."""
        self._manual_override = {k: float(v) for k, v in values.items()}
        self._target_idle_gain = 0.0 if (self._expr_override or self._manual_override) else 1.0

    def clear_manual_override(self) -> None:
        self._manual_override = {}
        self._target_idle_gain = 0.0 if self._expr_override else 1.0

    def push_body_segments(self, start_ts: float, duration_s: float) -> None:
        """Pecah durasi klausa jadi segmen sekitar 2 detik, tiap segmen dapat pose baru."""
        if duration_s <= 0.0:
            return
        if start_ts < self._freeze_until:
            start_ts = self._freeze_until
        n = max(1, int(round(duration_s / 2.0)))
        seg = duration_s / n
        for k in range(n):
            self.push_body_key(start_ts + k * seg, seg)

    def push_body_key(self, start_ts: float, duration_s: float) -> None:
        """Keyframe body untuk satu klausa: ayun ke pose acak kecil selama durasi audio klausa itu."""
        if duration_s <= 0.0:
            return
        pose = (random.uniform(-3.0, 3.0), random.uniform(-2.0, 2.0), random.uniform(-2.0, 2.0))
        self._body_keys.append((start_ts, duration_s, pose))
        _log.info("[BODY] keyframe dijadwalkan: durasi=%.2fs mulai=%.3f antrean=%d", duration_s, start_ts, len(self._body_keys))

    def _body_key_value(self, now: float) -> tuple:
        while self._body_keys and now >= self._body_keys[0][0] + self._body_keys[0][1]:
            self._body_prev = self._body_keys.pop(0)[2]
            _log.info("[BODY] keyframe selesai, sisa=%d", len(self._body_keys))
        if not self._body_keys:
            self._body_key_active = False
            self._body_prev = (0.0, 0.0, 0.0)
            return (0.0, 0.0, 0.0)
        start, dur, pose = self._body_keys[0]
        if now < start:
            self._body_key_active = False
            return self._body_prev
        self._body_key_active = True
        t = min(1.0, max(0.0, (now - start) / dur))
        e = t * t * (3 - 2 * t)
        p = self._body_prev
        return tuple(p[i] + (pose[i] - p[i]) * e for i in range(3))

    def hold_idle(self) -> None:
        '''Bekukan idle body selama jawaban LLM masuk.'''
        self._freeze_until = time.monotonic() + IDLE_FREEZE_HOLD_S
        if not self._freeze_active:
            _log.info('[FREEZE] idle body DIBEKUKAN saat LLM masuk (tahan %.1fs)', IDLE_FREEZE_HOLD_S)
            self._freeze_active = True

    def _decay_text(self, dt: float) -> None:
        k = math.exp(-dt / TEXT_DECAY_TAU_S)
        for key in self._text:
            self._text[key] *= k

    async def _run(self) -> None:
        period = 1.0 / TICK_HZ
        last = time.monotonic()
        next_deadline = last + period
        while True:
            await asyncio.sleep(max(0.0, next_deadline - time.monotonic()))
            now = time.monotonic()
            dt = min(0.1, now - last)
            last = now
            next_deadline += period
            if next_deadline < now:  # fell behind: resync instead of bursting
                next_deadline = now + period
            open_v, form_v, energy_v, f0_v = self._sample_at(now)
            targets = self._targets(open_v, form_v, energy_v, f0_v, now)

            # Smoothly transition idle gain: pause idle when LLM freeze or any override is active
            desired_gain = 0.0 if (now < self._freeze_until or self._target_idle_gain == 0.0) else 1.0
            if self._idle_gain != desired_gain:
                gain_dt = min(1.0, 5.0 * dt)  # ~200ms smooth transition
                if desired_gain > self._idle_gain:
                    self._idle_gain = min(desired_gain, self._idle_gain + gain_dt)
                else:
                    self._idle_gain = max(desired_gain, self._idle_gain - gain_dt)

            override_keys = set(self._expr_override) | set(self._manual_override)
            for _k, _v in self._expr_override.items():
                if _k == 'ParamMouthOpenY' and self._timeline:
                    continue  # mouth always automatic while speaking
                lo_, hi_ = _PARAM_SPECS.get(_k, (1.0, -1e9, 1e9))[1:]
                targets[_k] = min(hi_, max(lo_, float(_v)))
            # Manual control (Kontrol Ekspresi Avatar) applied last and wins over LLM timeline
            for _k, _v in self._manual_override.items():
                if _k == 'ParamMouthOpenY' and self._timeline:
                    continue  # mouth stays automatic while speaking
                lo_, hi_ = _PARAM_SPECS.get(_k, (1.0, -1e9, 1e9))[1:]
                targets[_k] = min(hi_, max(lo_, float(_v)))

            if now < self._freeze_until:
                for _k in ("ParamBodyAngleX", "ParamBodyAngleY", "ParamBodyAngleZ"):
                    if _k in override_keys:
                        continue  # body expression override still allowed during freeze
                    targets[_k] = self._springs[_k].x
                    self._springs[_k].v = 0.0
            values = {name: spring.step(targets[name], dt) for name, spring in self._springs.items()}
            self._decay_text(dt)
            self.last_values = values
            self._trace_n += 1
            if self._trace_n % 80 == 0:
                _log.debug('[TRACE] bodyX=%.2f bodyY=%.2f bodyZ=%.2f freeze=%s keyframe=%s idle_gain=%.2f', values.get('ParamBodyAngleX',0.0), values.get('ParamBodyAngleY',0.0), values.get('ParamBodyAngleZ',0.0), self._freeze_active, self._body_key_active, self._idle_gain)
            try:
                await self._sink.send_parameters(values)
            except Exception as exc:  # keep the tick loop alive on transient send errors
                _log.debug('motion send failed: %s', exc)


class CompositeSink:
    '''Fan-out sink: drive several avatar backends from one motion tick.'''

    def __init__(self, *sinks: ParamSink) -> None:
        self._sinks = [s for s in sinks if s is not None]

    async def send_parameters(self, values: dict[str, float]) -> None:
        for sink in self._sinks:
            try:
                await sink.send_parameters(values)
            except Exception as exc:
                _log.debug('sink %s failed: %s', type(sink).__name__, exc)

