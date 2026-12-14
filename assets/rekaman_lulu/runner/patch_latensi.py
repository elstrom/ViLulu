import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
lines = p.read_text(encoding='utf-8').split(chr(10))
out = []
for ln in lines:
    if ln.startswith('TTS_SR = '):
        out.append(ln)
        out.append("LATENSI = float(TTS_CFG.get('latensi_audio_ms', 0)) / 1000.0")
        continue
    if 'start_ts=time.monotonic())' in ln:
        ln = ln.replace('start_ts=time.monotonic())', 'start_ts=time.monotonic() + LATENSI)')
    out.append(ln)
p.write_text(chr(10).join(out), encoding='utf-8')
print('patched latensi')
