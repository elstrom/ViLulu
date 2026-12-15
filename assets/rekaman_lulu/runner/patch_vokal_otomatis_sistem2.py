import pathlib
p = pathlib.Path('C:/AI/ViLulu/core/engine/orchestrator.py')
s = p.read_text(encoding='utf-8')
edits = [
 ('from core.avatar.lipsync import analyze_pcm_frames', 'from core.avatar.lipsync import analyze_pcm_frames, vokal_otomatis'),
 ('async def _audio_listener(pcm_bytes: bytes, sample_rate: int) -> None:', 'async def _audio_listener(pcm_bytes: bytes, sample_rate: int, text: str | None = None) -> None:'),
 ('frames = analyze_pcm_frames(pcm_bytes, sample_rate)', 'frames = vokal_otomatis(text, pcm_bytes, sample_rate) if text else analyze_pcm_frames(pcm_bytes, sample_rate)'),
 ('if first_stream_task is None:', 'if False:'),
 ('for clause_text, task in pending_tasks:', 'for clause_text, task in pending_tasks:' + chr(10) + ' ' * 16 + 'self.audio_router.next_text = clause_text'),
]
for old, new in edits:
    assert s.count(old) == 1, 'orchestrator: ' + old[:60]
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
    assert t.count(old) == 1, 'router: ' + old[:60]
    t = t.replace(old, new)
r.write_text(t, encoding='utf-8')
print('vokal_otomatis dipasang ke sistem utama')
