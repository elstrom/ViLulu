import subprocess, sys
import numpy as np
sys.path.insert(0, 'C:/AI/ViLulu')
from core.avatar.lipsync import analyze_pcm_frames
FF = 'C:/Users/danra/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'
MOV = 'C:/AI/ViLulu/assets/rekaman_lulu/output/skenario_30detik_20261214_215214.mov'
raw = subprocess.run([FF, '-v', 'error', '-i', MOV, '-vn', '-ac', '1', '-ar', '24000', '-f', 's16le', '-'], capture_output=True).stdout
print('bytes audio', len(raw))
x = np.frombuffer(raw, dtype=np.int16)
fr = analyze_pcm_frames(x[:24000 * 3].tobytes(), 24000)
print('frame', len(fr))
print('bentuk (form/open):', ' '.join('%.1f/%.1f' % (f.form, f.open) for f in fr if f.open > 0))
