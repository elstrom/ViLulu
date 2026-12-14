import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
lines = p.read_text(encoding='utf-8').split(chr(10))
out = []
for ln in lines:
    if ln.startswith('async def jalankan'):
        out.extend(['TUGAS = []', '', '', 'async def tutup_mulut(director, delay):', '    await asyncio.sleep(delay)', '    director.clear_timeline()', '', ''])
    out.append(ln)
    if 'director.feed_frames(analyze_pcm_frames(pcm, sr)' in ln:
        indent = ln[:len(ln) - len(ln.lstrip())]
        out.append(indent + 'TUGAS.append(asyncio.ensure_future(tutup_mulut(director, len(pcm) / 2 / sr + LATENSI)))')
p.write_text(chr(10).join(out), encoding='utf-8')
print('patched tutup')
