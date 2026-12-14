import pathlib
NL = chr(10)
p = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = p.read_text(encoding='utf-8')
a = s.index('    if phones is None:')
b = s.index('form_out[i], open_abs[i] = PHONE_SHAPES[sym]', a)
b2 = s.index(NL, b) + 1
s = s[:a] + '    if phones is None:' + NL + '        form_out = form_raw.astype(np.float32)' + NL + s[b2:]
p.write_text(s, encoding='utf-8')
print('klasifikasi otomatis dibatalkan')
