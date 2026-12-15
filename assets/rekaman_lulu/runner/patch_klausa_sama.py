import pathlib
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
s = p.read_text(encoding='utf-8')
k0 = s.index('def buat_suara(teks, out_path):')
k1 = s.index('def lebar_pcm(path):')
new_buat = NL.join([
'def _klausa_info(path):',
'    import json',
'    p = Path(str(path) + ".klausa.json")',
'    if p.exists():',
'        return json.loads(p.read_text(encoding="utf-8"))',
'    return [{"mulai": 0.0, "selesai": sf.info(str(path)).duration, "teks": ""}]',
'',
'',
'def buat_suara(teks, out_path):',
'    import json',
'    from core.audio.text_chunker import AdaptiveTextChunker',
'    ch = AdaptiveTextChunker()',
'    klausa = list(ch.feed(teks))',
'    sisa = ch.flush()',
'    if sisa:',
'        klausa.append(sisa)',
'    if not klausa:',
'        klausa = [teks]',
'    engine = load_nina()',
'    parts = []',
'    info = []',
'    t = 0.0',
'    for k in klausa:',
'        bersih = _bersih(_tag_otomatis(k))',
"        audio, _lat = engine.synthesize(bersih, lang=TTS_CFG.get('lang', 'id'), speaker=TTS_CFG.get('speaker', 'arbo'))",
'        mono = np.asarray(audio, dtype=np.float32).squeeze()',
'        if mono.ndim > 1:',
'            mono = mono.mean(axis=0)',
'        mono = resample(mono, TTS_SR, SR)',
'        parts.append(mono)',
'        d = len(mono) / SR',
"        info.append({'mulai': round(t, 4), 'selesai': round(t + d, 4), 'teks': k})",
'        t += d',
'    mono = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)',
'    peak = float(np.abs(mono).max()) if len(mono) else 0.0',
'    if peak > 1.0:',
'        mono = mono / peak',
"    sf.write(str(out_path), mono, SR, subtype='PCM_16')",
"    Path(str(out_path) + '.klausa.json').write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')",
'    return t',
'',
'',
])
s = s[:k0] + new_buat + s[k1:]
old = 'director.feed_frames(vokal_otomatis(PHONE_INFO.get(str(peta[i]), (None, ' + chr(39) + chr(39) + '))[1], pcm, sr), start_ts=time.monotonic() + 0.40)'
assert s.count(old) == 1, 'baris feed tidak ketemu'
new_feed = NL.join([
'for kl in _klausa_info(peta[i]):',
'                    a = int(kl["mulai"] * sr) * 2',
'                    b = int(kl["selesai"] * sr) * 2',
'                    director.feed_frames(vokal_otomatis(kl["teks"], pcm[a:b], sr), start_ts=time.monotonic() + 0.40 + kl["mulai"])',
])
s = s.replace(old, new_feed)
p.write_text(s, encoding='utf-8')
print('klausa sama dengan sistem utama')
