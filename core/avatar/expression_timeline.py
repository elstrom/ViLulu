'''Jadwal ekspresi yang berjalan di jam yang sama dengan lipsync.

Setiap klausa dikirim bersama start_ts yang juga dipakai lipsync, sehingga
suara, mulut, dan badan memakai acuan waktu yang sama. Tag ekspresi klausa
itu dimasukkan ke antrean dengan waktu mulai tersebut.
'''
from __future__ import annotations

import asyncio
import time

from core.avatar.expression_player import NEUTRAL, PRESETS, to_cubism
from core.telemetry.logger import get_logger

_log = get_logger('avatar.expr')

FPS = 30
SETTLE_S = 0.4
IDLE_BLEND = 0.0


class ExpressionTimeline:
    def __init__(self, director) -> None:
        self._director = director
        self._state = dict(NEUTRAL)
        self._queue: list = []
        self._task = None
        self._active = False

    def push(self, due: float, name, end: float | None = None) -> None:
        '''name None berarti kembali ke netral.'''
        self._queue.append((due, name, end))
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    def clear(self) -> None:
        self._queue.clear()
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = None
        self._director.clear_expression_override()
        self._state = dict(NEUTRAL)
        self._active = False
        _log.info('[EXP] dibersihkan (flush), override dilepas')

    def _next_due(self) -> bool:
        return bool(self._queue) and time.monotonic() >= self._queue[0][0]

    async def _run(self) -> None:
        while self._queue:
            due, name, end = self._queue[0]
            if time.monotonic() < due:
                await asyncio.sleep(1.0 / FPS)
                continue
            self._queue.pop(0)
            if name is None or name == 'neutral':
                await self._settle()
                continue
            late_ms = (time.monotonic() - due) * 1000.0
            if not self._active:
                _log.info('[EXP] override aktif: idle dibobot %.2f, tidak dibekukan penuh', IDLE_BLEND)
                self._active = True
            _log.info('[EXP] tag %s mulai (terlambat %.0f ms, sisa antrean %d)', name, late_ms, len(self._queue))
            try:
                if end is not None:
                    done = await self._hold_until(name, end)
                else:
                    done = await self._play_preset(name)
            except Exception as exc:
                _log.error('[EXP] Error processing tag %r: %s', name, exc, exc_info=True)
                continue
            if done:
                _log.info('[EXP] tag %s selesai, pose ditahan sampai tag berikutnya', name)
            else:
                _log.info('[EXP] tag %s dipotong oleh tag berikutnya', name)

    async def _hold_until(self, name: str, end: float) -> bool:
        while time.monotonic() < end:
            if self._next_due():
                return False
            if not await self._play_preset(name, end):
                return False
            await asyncio.sleep(1.0 / FPS)
        if not self._queue:
            await self._settle()
        return True

    async def _play_preset(self, name: str, end: float | None = None) -> bool:
        if name not in PRESETS:
            _log.warning('[EXP] preset %s tidak ada', name)
            return True
        for dur, kf in PRESETS[name]:
            if self._next_due():
                return False
            start = dict(self._state)
            target = {**start, **kf}
            steps = max(1, int(dur * FPS))
            for i in range(1, steps + 1):
                if self._next_due():
                    return False
                if end is not None and time.monotonic() >= end:
                    return True
                t = i / steps
                e = t * t * (3 - 2 * t)
                self._state = {k: start[k] + (target[k] - start[k]) * e for k in target}
                try:
                    self._director.set_expression_override(to_cubism(self._state))
                except Exception as exc:
                    _log.error('[EXP] Failed to set expression override for %r: %s', name, exc, exc_info=True)
                    return False
                await asyncio.sleep(1.0 / FPS)
        return True

    async def _settle(self) -> None:
        _log.info('[EXP] kembali ke netral (paragraf selesai)')
        start = dict(self._state)
        steps = max(1, int(SETTLE_S * FPS))
        for i in range(1, steps + 1):
            t = i / steps
            e = t * t * (3 - 2 * t)
            self._state = {k: start[k] + (NEUTRAL[k] - start[k]) * e for k in NEUTRAL}
            try:
                self._director.set_expression_override(to_cubism(self._state))
            except Exception as exc:
                _log.error('[EXP] Failed to set expression override during settle: %s', exc, exc_info=True)
                break
            await asyncio.sleep(1.0 / FPS)
        self._director.clear_expression_override()
        self._state = dict(NEUTRAL)
        self._active = False
        _log.info('[EXP] override dilepas, idle kembali penuh')