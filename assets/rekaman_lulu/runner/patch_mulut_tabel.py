import pathlib
NL = chr(10)
lp = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = lp.read_text(encoding='utf-8')
k0 = s.index('PHONE_SHAPES = {')
k1 = s.index(NL + '}', k0) + 2
new_dict = NL.join([
'PHONE_SHAPES = {',
"    'a': (1.0, 1.0),",
"    'e': (0.5, 1.0),",
"    'i': (1.0, 0.3),",
"    'o': (0.0, 1.0),",
"    'u': (-1.0, 1.0),",
"    'm': (0.0, 0.0),",
"    'b': (0.0, 0.0),",
"    'p': (0.0, 0.0),",
"    'f': (0.5, 0.15),",
"    'v': (0.5, 0.15),",
'}',
''])
s = s[:k0] + new_dict + s[k1:]
def rep(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)
rep('if phones is None:', 'open_abs = np.full(n_frames, -1.0, dtype=np.float32)' + NL + '    if phones is None:')
rep('cur, scale[i] = labelled[i]', 'cur, open_abs[i] = labelled[i]')
rep('openness = np.clip(open_raw * scale, 0.0, 1.0)', 'openness = np.where(open_abs >= 0.0, open_abs, open_raw)' + NL + '    openness = np.where(open_raw < 0.05, 0.0, openness)' + NL + '    openness = np.clip(openness, 0.0, 1.0)')
lp.write_text(s, encoding='utf-8')
print('tabel mulut ok')
