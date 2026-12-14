import pathlib
p = pathlib.Path('C:/AI/ViLulu/assets/rekaman_lulu/runner/rekam_lulu.py')
s = p.read_text(encoding='utf-8')
old = '''        if nama not in ids:
            raise RuntimeError('hotkey tidak ditemukan di VTube Studio: ' + nama)
'''
new = '''        if nama not in ids:
            print('Peringatan: hotkey ' + nama + ' tidak ada di VTube Studio, dilewati.')
            return
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new), encoding='utf-8')
print('patched')
