from pathlib import Path
import shutil
p = Path('core/avatar/lipsync.py')
s = p.read_text(encoding='utf-8')
if '_fit_peaks' in s:
    print('sudah ada')
    raise SystemExit
old1 = '''    if vow and len(peaks) == len(vow):
'''
new1 = '''    peaks = _fit_peaks(peaks, len(vow), seg)
    if vow and len(peaks) == len(vow):
'''
old2 = 'def clause_phones_abs('
helper = '''def _fit_peaks(peaks, n, seg):
    p = list(peaks)
    if n <= 0:
        return []
    if len(p) > n:
        ranked = sorted(range(len(p)), key=lambda k: float(seg[p[k]]), reverse=True)[:n]
        p = [p[k] for k in sorted(ranked)]
    while len(p) < n:
        edges = [0] + p + [len(seg) - 1]
        gap, k = max((edges[k + 1] - edges[k], k) for k in range(len(edges) - 1))
        if gap < 2:
            break
        p.insert(k, (edges[k] + edges[k + 1]) // 2)
    return p


'''
assert s.count(old1) == 1 and s.count(old2) == 1
shutil.copy(p, 'core/avatar/lipsync.py.bak_sebelum_fit_peak')
s = s.replace(old1, new1).replace(old2, helper + old2)
p.write_text(s, encoding='utf-8')
print('patched')
