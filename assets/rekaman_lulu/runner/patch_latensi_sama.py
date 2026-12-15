import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
s = p.read_text(encoding='utf-8')
old = 'vokal_otomatis(PHONE_INFO.get(str(peta[i]), (None, ' + chr(39) + chr(39) + '))[1], pcm, sr), start_ts=time.monotonic())'
new = 'vokal_otomatis(PHONE_INFO.get(str(peta[i]), (None, ' + chr(39) + chr(39) + '))[1], pcm, sr), start_ts=time.monotonic() + 0.40)'
assert s.count(old) == 1, 'baris feed tidak ketemu'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('latensi rekaman = 0.40, sama dengan sistem utama')
