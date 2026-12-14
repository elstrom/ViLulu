import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
fn = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/fungsi_otomatis.txt').read_text(encoding='utf-8')
lines = p.read_text(encoding='utf-8').split(chr(10))
out = []
for ln in lines:
    if ln.startswith('def load_skenario'):
        out.extend(fn.rstrip(chr(10)).split(chr(10)))
        out.extend(['', '', ''])
    out.append(ln)
    if ln.strip().startswith('data = json.loads'):
        out.append('    if ' + chr(39) + 'kalimat' + chr(39) + ' in data:')
        out.append('        return bentuk_otomatis(data)')
p.write_text(chr(10).join(out), encoding='utf-8')
print('patched otomatis')
