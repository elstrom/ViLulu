import pathlib
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = p.read_text(encoding='utf-8')
assert 'def vokal_otomatis' not in s, 'sudah ada'
add = NL.join([
'',
'',
'def tag_otomatis(teks: str) -> str:',
"    out = []",
'    for c in teks:',
"        if c.lower() in 'aeioumbpfv':",
"            out.append('[V:' + c.lower() + ']')",
'        out.append(c)',
"    return ''.join(out)",
'',
'',
'def vokal_otomatis(teks: str, pcm_bytes: bytes, sample_rate: int = 24000) -> list[LipFrame]:',
"    '''Teks dan audio PCM menjadi frame mulut. Tag dibuat dari huruf teks, waktu dari audio.'''",
'    tagged = tag_otomatis(teks)',
'    syms = []',
'    i = 0',
'    while True:',
"        k = tagged.find('[V:', i)",
'        if k < 0:',
'            break',
'        syms.append(tagged[k + 3])',
'        i = k + 4',
'    phones = clause_phones_abs(pcm_bytes, syms, sample_rate, text=teks) if syms else None',
'    return analyze_pcm_frames(pcm_bytes, sample_rate, phones=phones)',
'',
])
p.write_text(s + add, encoding='utf-8')
print('vokal_otomatis ditambahkan')
