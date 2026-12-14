from pathlib import Path
import shutil
p = Path('runner/rekam_lulu.py')
s = p.read_text(encoding='utf-8')
if '_phones_for' in s:
    print('sudah ada')
    raise SystemExit
imp_old = '''from core.avatar.lipsync import analyze_pcm_frames
'''
imp_new = '''from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs
'''
helper_old = '''def buat_suara(teks, out_path):
    engine = load_nina()
    audio, _latency = engine.synthesize(teks, '''
helper_new = '''PHONE_INFO = {}
VOKAL_BIBIR = 'aeioumbpfv'


def _tag_otomatis(teks):
    if '[V:' in teks:
        return teks
    out = ''
    for c in teks:
        if c.lower() in VOKAL_BIBIR:
            out += '[V:' + c.lower() + ']'
        out += c
    return out


def _bersih(teks):
    while '[V:' in teks:
        i0 = teks.index('[V:')
        i1 = teks.index(']', i0)
        teks = teks[:i0] + teks[i1 + 1:]
    return teks


def _syms(teks):
    res = []
    i = 0
    while True:
        k = teks.find('[V:', i)
        if k < 0:
            return res
        res.append(teks[k + 3])
        i = k + 4


def _phones_for(path, pcm, sr):
    info = PHONE_INFO.get(str(path))
    if not info:
        return None
    syms, bersih = info
    return clause_phones_abs(pcm, syms, sr, text=bersih)


def buat_suara(teks, out_path):
    tagged = _tag_otomatis(teks)
    bersih = _bersih(tagged)
    PHONE_INFO[str(out_path)] = (_syms(tagged), bersih)
    engine = load_nina()
    audio, _latency = engine.synthesize(bersih, '''
feed_old = 'director.feed_frames(analyze_pcm_frames(pcm, sr), start_ts'
feed_new = 'director.feed_frames(analyze_pcm_frames(pcm, sr, phones=_phones_for(peta[i], pcm, sr)), start_ts'
for old, new in [(imp_old, imp_new), (helper_old, helper_new), (feed_old, feed_new)]:
    assert s.count(old) == 1, old[:60]
shutil.copy(p, 'runner/rekam_lulu.py.bak_sebelum_tag_otomatis')
s = s.replace(imp_old, imp_new).replace(helper_old, helper_new).replace(feed_old, feed_new)
p.write_text(s, encoding='utf-8')
print('patched')
