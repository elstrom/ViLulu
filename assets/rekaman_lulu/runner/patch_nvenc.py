import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
lines = p.read_text(encoding='utf-8').split(chr(10))
out = []
for ln in lines:
    if 'chromakey=' in ln:
        continue
    if "'prores_ks'" in ln:
        ln = ln.replace("'prores_ks', '-profile:v', '4444', '-pix_fmt', 'yuva444p10le',", "'hevc_nvenc', '-preset', 'p5', '-cq', '18', '-pix_fmt', 'yuv420p',")
    out.append(ln)
p.write_text(chr(10).join(out), encoding='utf-8')
print('patched')
