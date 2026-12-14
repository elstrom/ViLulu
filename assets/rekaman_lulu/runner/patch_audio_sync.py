import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
lines = p.read_text(encoding='utf-8').split(chr(10))
fn = ["def mainkan(path):", "    import winsound", "    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)", "", ""]
out = []
for ln in lines:
    if ln.startswith("async def jalankan"):
        out.extend(fn)
    if ln.strip() == "play_wav(peta[i])":
        ln = ln.replace("play_wav(peta[i])", "mainkan(peta[i])")
    out.append(ln)
p.write_text(chr(10).join(out), encoding='utf-8')
print('patched audio sync')
