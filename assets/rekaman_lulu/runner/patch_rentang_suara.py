import pathlib
lp = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = lp.read_text(encoding='utf-8')
def rep(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)
active = chr(10).join([
'    x = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0',
'    fl = max(1, int(sample_rate * 0.02))',
'    nn = len(x) // fl',
'    act = np.zeros(0, dtype=np.int64)',
'    if nn > 0:',
'        rr = np.sqrt(np.mean(x[:nn * fl].reshape(nn, fl) ** 2, axis=1))',
'        act = np.where(rr > 0.01)[0]',
'    a0 = float(act[0]) * 0.02 if act.size else 0.0',
'    a1 = float(act[-1] + 1) * 0.02 if act.size else dur',
'    span = max(0.04, a1 - a0)',
'    L = max(1, len(low))',
])
rep('    L = max(1, len(low))' + chr(10), active + chr(10))
rep('        t0 = dur * j / L', '        t0 = a0 + span * j / L')
rep('        t1 = dur * pos[q + 1][0] / L if q + 1 < len(pos) else dur', '        t1 = a0 + span * pos[q + 1][0] / L if q + 1 < len(pos) else a1')
lp.write_text(s, encoding='utf-8')
print('rentang suara ok')
