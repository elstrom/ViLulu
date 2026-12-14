import pathlib
lp = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = lp.read_text(encoding='utf-8')
def rep(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)
rep('    open_raw[open_raw < 0.05] = 0.0' + chr(10), '')
rep('    openness = np.where(open_abs >= 0.0, open_abs, open_raw)' + chr(10) + '    openness = np.where(open_raw < 0.05, 0.0, openness)', '    openness = np.where(open_abs >= 0.0, open_abs * (open_raw > 0.0), open_raw * (open_raw >= 0.05))')
lp.write_text(s, encoding='utf-8')
print('gerbang i ok')
