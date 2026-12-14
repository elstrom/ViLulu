import json, re, subprocess, sys
import numpy as np
sys.path.insert(0, 'C:/AI/ViLulu')
from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs
FF = 'C:/Users/danra/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'
MOV = 'C:/AI/ViLulu/assets/rekaman_lulu/output/skenario_30detik_20261214_194204.mov'
SR = 24000
KALIMAT = [
 'Halo semuanya, selamat datang di toko kue kami.',
 'Kue kering ini renyah dan manis.',
 'Hari ini ada promo spesial untuk kamu.',
 'Yuk, langsung cek keranjangmu sekarang.',
]
def tandai(t):
    out = ''
    for c in t:
        if c.lower() in 'aeioumbpfv':
            out += '[V:' + c.lower() + ']'
        out += c
    return out
TEKS = [tandai(k) for k in KALIMAT]
def syms_of(t):
    res = []
    i = 0
    while True:
        k = t.find('[V:', i)
        if k < 0:
            break
        res.append(t[k + 3])
        i = k + 4
    return res
raw = subprocess.run([FF, '-v', 'error', '-i', MOV, '-vn', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True).stdout
x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
fl = int(SR * 0.02)
n = len(x) // fl
rms = np.sqrt(np.mean(x[:n * fl].reshape(n, fl) ** 2, axis=1))
act = rms > 0.01
runs, s = [], None
for i, a in enumerate(act):
    if a and s is None:
        s = i
    if not a and s is not None:
        runs.append([s, i])
        s = None
if s is not None:
    runs.append([s, n])
segs = []
for a, b in runs:
    if (b - a) * 0.02 < 0.5:
        continue
    if segs and (a - segs[-1][1]) * 0.02 < 0.5:
        segs[-1][1] = b
    else:
        segs.append([a, b])
out = {'segmen_terdeteksi': len(segs), 'klausa': []}
for i, (a, b) in enumerate(segs[:4]):
    t0, t1 = a * 0.02, b * 0.02
    clip = x[int(t0 * SR):int(t1 * SR)]
    pcm = (clip * 32768).clip(-32768, 32767).astype(np.int16).tobytes()
    syms = syms_of(TEKS[i])
    phones = clause_phones_abs(pcm, syms, SR, text=TEKS[i])
    frames = analyze_pcm_frames(pcm, SR, phones=phones)
    out['klausa'].append({
        'klausa': i + 1, 'mulai_s': round(t0, 2), 'durasi_s': round(t1 - t0, 2),
        'vokal_ke_vts': [{'t0': round(p[0], 3), 't1': round(p[1], 3), 'bentuk': p[2]} for p in (phones or [])],
        'frame_vts': [{'t': f.t, 'open': f.open, 'form': f.form} for f in frames],
    })
with open('C:/AI/ViLulu/assets/rekaman_lulu/output/vts_debug.json', 'w', encoding='utf-8') as fh:
    json.dump(out, fh, ensure_ascii=False, indent=1)
print('segmen', len(segs))
