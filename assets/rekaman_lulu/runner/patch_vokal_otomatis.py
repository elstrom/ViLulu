import pathlib
p = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = p.read_text(encoding='utf-8')
old = '    if phones is None:' + chr(10) + '        form_out = form_raw.astype(np.float32)'
assert s.count(old) == 1, 'anchor tidak unik'
new_lines = [
    '    if phones is None:',
    '        form_out = np.zeros(n_frames, dtype=np.float32)',
    '        for i in range(n_frames):',
    '            if open_raw[i] < 0.05:',
    '                continue',
    '            fv = float(form_raw[i])',
    "            if fv > 0.6:",
    "                sym = 'i'",
    "            elif fv > 0.2:",
    "                sym = 'e'",
    "            elif fv < -0.6:",
    "                sym = 'u'",
    "            elif fv < -0.2:",
    "                sym = 'o'",
    '            else:',
    "                sym = 'a'",
    '            form_out[i], open_abs[i] = PHONE_SHAPES[sym]',
]
s = s.replace(old, chr(10).join(new_lines))
p.write_text(s, encoding='utf-8')
print('vokal otomatis ok')
