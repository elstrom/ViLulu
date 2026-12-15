import pathlib
p = pathlib.Path('C:/AI/ViLulu/core/engine/orchestrator.py')
s = p.read_text(encoding='utf-8')
edits = [
 ('from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs', 'from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs, vokal_otomatis'),
 ('async def _audio_listener(pcm_bytes: bytes, sample_rate: int, phones: list | None = None) -> None:', 'async def _audio_listener(pcm_bytes: bytes, sample_rate: int, text: str | None = None) -> None:'),
 ('frames = analyze_pcm_frames(pcm_bytes, sample_rate, phones=phones)', 'frames = vokal_otomatis(text, pcm_bytes, sample_rate) if text else analyze_pcm_frames(pcm_bytes, sample_rate)'),
 ('self.audio_router.next_phones = clause_phones_abs(pcm, clause_phones.get(clause_text, []), text=clause_text)', 'self.audio_router.next_text = clause_text'),
 ('if first_stream_task is None and not clause_phones.get(final_text):', 'if False:'),
]
for old, new in edits:
    assert s.count(old) == 1, 'orchestrator: ' + old[:50]
    s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
r = pathlib.Path('C:/AI/ViLulu/core/audio/audio_router.py')
t = r.read_text(encoding='utf-8')
redits = [
 ("phones = getattr(self, 'next_phones', None)", "text = getattr(self, 'next_text', None)"),
 ('self.next_phones = None', 'self.next_text = None'),
 ('await self._pcm_listener(pcm_bytes, config.AUDIO_SAMPLE_RATE, phones)', 'await self._pcm_listener(pcm_bytes, config.AUDIO_SAMPLE_RATE, text)'),
]
for old, new in redits:
    assert t.count(old) == 1, 'router: ' + old[:50]
    t = t.replace(old, new)
r.write_text(t, encoding='utf-8')
print('vokal_otomatis dipasang ke sistem utama')
