import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
s = p.read_text(encoding='utf-8')
edits = [
 ('from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs', 'from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs, vokal_otomatis'),
 ('director.feed_frames(analyze_pcm_frames(pcm, sr, phones=_phones_for(peta[i], pcm, sr)), start_ts=time.monotonic() + LATENSI)', 'director.feed_frames(vokal_otomatis(PHONE_INFO.get(str(peta[i]), (None, ' + chr(39) + chr(39) + '))[1], pcm, sr), start_ts=time.monotonic() + LATENSI)'),
]
for old, new in edits:
    assert s.count(old) == 1, 'rekam: ' + old[:60]
    s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('rekam pakai vokal_otomatis')
