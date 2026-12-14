import pathlib
NL = chr(10)
lp = pathlib.Path('C:/AI/ViLulu/core/avatar/lipsync.py')
s = lp.read_text(encoding='utf-8')
k = s.index('def clause_phones_abs')
new_fn = NL.join([
'def clause_phones_abs(pcm_bytes, syms, sample_rate=24000, text=None):',
'    if not syms:',
'        return None',
'    dur = len(pcm_bytes) / 2.0 / sample_rate',
'    n = len(syms)',
'    even = [(i * dur / n, (i + 1) * dur / n, s) for i, s in enumerate(syms)]',
'    if not text:',
'        return even',
'    while chr(91) + "V:" in text:',
'        i0 = text.index(chr(91) + "V:")',
'        text = text[:i0] + text[i0 + 5:]',
'    low = text.lower()',
'    pos = []',
'    idx = 0',
'    for s_ in syms:',
'        j = -1',
'        if s_ in "aeiou":',
'            for q in range(idx, len(low)):',
'                if low[q] in "aeiou":',
'                    j = q',
'                    break',
'        else:',
'            j = low.find(s_, idx)',
'        if j >= 0:',
'            pos.append((j, s_))',
'            idx = j + 1',
'    if len(pos) < n:',
'        return even',
'    L = max(1, len(low))',
'    out = []',
'    for q, (j, s_) in enumerate(pos):',
'        t0 = dur * j / L',
'        t1 = dur * pos[q + 1][0] / L if q + 1 < len(pos) else dur',
'        out.append((t0, max(t1, t0 + 0.04), s_))',
'    return out',
'',
''])
lp.write_text(s[:k] + new_fn, encoding='utf-8')
print('lipsync cocok ok')
