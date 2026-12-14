import pathlib
NL = chr(10)

def sp(n):
    return ' ' * n

def rep(path, pairs):
    p = pathlib.Path(path)
    s = p.read_text(encoding='utf-8')
    for old, new in pairs:
        assert s.count(old) == 1, old[:70]
        s = s.replace(old, new)
    p.write_text(s, encoding='utf-8')
    print('ok', path)

lp = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
helper = NL.join(['', '', 'def clause_phones_abs(pcm_bytes, syms, sample_rate=24000):', '    if not syms:', '        return None', '    dur = len(pcm_bytes) / 2.0 / sample_rate', '    n = len(syms)', '    return [(i * dur / n, (i + 1) * dur / n, s) for i, s in enumerate(syms)]', ''])
lp.write_text(lp.read_text(encoding='utf-8') + helper, encoding='utf-8')
print('ok lipsync helper')

rep('C:/AI/ViLulu/core/audio/audio_router.py', [
    ('await self._pcm_listener(pcm_bytes, config.AUDIO_SAMPLE_RATE)',
     NL.join(["phones = getattr(self, 'next_phones', None)", sp(12) + 'self.next_phones = None', sp(12) + 'await self._pcm_listener(pcm_bytes, config.AUDIO_SAMPLE_RATE, phones)'])),
])

rep('C:/AI/ViLulu/core/engine/orchestrator.py', [
    ('from core.avatar.lipsync import analyze_pcm_frames', 'from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs'),
    ('async def _audio_listener(pcm_bytes: bytes, sample_rate: int) -> None:', 'async def _audio_listener(pcm_bytes: bytes, sample_rate: int, phones: list | None = None) -> None:'),
    ('frames = analyze_pcm_frames(pcm_bytes, sample_rate)', 'frames = analyze_pcm_frames(pcm_bytes, sample_rate, phones=phones)'),
    ('pending_tasks: list[tuple[str, asyncio.Task[bytes]]] = []', NL.join(['pending_tasks: list[tuple[str, asyncio.Task[bytes]]] = []', sp(8) + 'clause_phones = {}', sp(8) + 'pending_vowels = []'])),
    ('if isinstance(clause, VowelCue):' + NL + sp(20) + 'continue', 'if isinstance(clause, VowelCue):' + NL + sp(20) + 'pending_vowels.append(clause.sym)' + NL + sp(20) + 'continue'),
    ('spoken_clauses.append(final_text)', NL.join(['clause_phones[final_text] = list(pending_vowels)', sp(16) + 'pending_vowels.clear()', sp(16) + 'spoken_clauses.append(final_text)'])),
    ('await self.audio_router.enqueue_pcm(pcm, wait_finished=False)' + NL + sp(12) + 'await self.audio_router.wait_until_idle()', NL.join(['self.audio_router.next_phones = clause_phones_abs(pcm, clause_phones.get(clause_text, []))', sp(20) + 'await self.audio_router.enqueue_pcm(pcm, wait_finished=False)', sp(12) + 'await self.audio_router.wait_until_idle()'])),
])
