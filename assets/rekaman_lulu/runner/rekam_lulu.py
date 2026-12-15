#!/usr/bin/env python3
'''Rekam Lulu: tanpa OBS. Gerakan memakai MotionDirector + Keyframe Timeline Studio.

Pemakaian:
  python runner/rekam_lulu.py input/skenario.json --tts   buat suara saja
  python runner/rekam_lulu.py input/skenario.json --run   rekam sungguhan
'''
import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path

import numpy as np
import soundfile as sf
import websocket

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
MAIN = BASE.parent.parent
if str(MAIN) not in sys.path:
    sys.path.insert(0, str(MAIN))
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from core.avatar.lipsync import analyze_pcm_frames, clause_phones_abs, vokal_otomatis
from core.avatar.motion_director import MotionDirector
from studio.interpolator import evaluate_timeline

AUDIO_DIR = BASE / 'input' / 'audio'
WORK_DIR = BASE / 'output' / 'work'
OUTPUT_DIR = BASE / 'output'
TOKEN_FILE = HERE / 'vts_token.txt'
TTS_CFG = json.loads((HERE / 'tts_config.json').read_text(encoding='utf-8'))
SR = 24000
TTS_SR = 22050
LATENSI = float(TTS_CFG.get('latensi_audio_ms', 0)) / 1000.0
FFMPEG = os.environ.get('REKAM_FFMPEG', 'ffmpeg')
KAMERA = 'VTubeStudioCam'
AUDIO_CAPTURE = 'CABLE Output (VB-Audio Virtual Cable)'
CHROMA = TTS_CFG.get('chroma', '0x00FF00')
CHROMA_SIM = str(TTS_CFG.get('chroma_similarity', 0.30))
CHROMA_BLEND = str(TTS_CFG.get('chroma_blend', 0.08))
VTS_URL = 'ws://127.0.0.1:8001'
PLUGIN = {'pluginName': 'Rekam Lulu', 'pluginDeveloper': 'ViLulu'}
CUSTOM_PARAMS = [('ViLuluBodyX', -10, 10), ('ViLuluBodyY', -10, 10), ('ViLuluBodyZ', -10, 10), ('ViLuluEyeSmile', 0, 1), ('ViLuluCheek', 0, 1), ('ViLuluBreath', 0, 1)]


def clamp(v, lo, hi):
    return min(max(float(v), lo), hi)


def fallback_to_vts(values):
    m = {}
    for k, v in values.items():
        if k == 'ParamMouthOpenY':
            m['MouthOpen'] = clamp(v, 0, 1)
        elif k == 'ParamAngleX':
            m['FaceAngleX'] = clamp(v, -30, 30)
        elif k == 'ParamAngleY':
            m['FaceAngleY'] = clamp(v, -30, 30)
        elif k == 'ParamAngleZ':
            m['FaceAngleZ'] = clamp(v, -30, 30)
        elif k == 'ParamEyeBallX':
            m['EyeLeftX'] = clamp(v, -1, 1)
            m['EyeRightX'] = clamp(v, -1, 1)
        elif k == 'ParamEyeBallY':
            m['EyeLeftY'] = clamp(v, -1, 1)
            m['EyeRightY'] = clamp(v, -1, 1)
        elif k == 'ParamBodyAngleX':
            m['ViLuluBodyX'] = clamp(v, -10, 10)
        elif k == 'ParamBodyAngleY':
            m['ViLuluBodyY'] = clamp(v, -10, 10)
        elif k == 'ParamBodyAngleZ':
            m['ViLuluBodyZ'] = clamp(v, -10, 10)
        elif k in ('ParamEyeLSmile', 'ParamEyeRSmile'):
            m['ViLuluEyeSmile'] = clamp(v, 0, 1)
        elif k == 'ParamCheek':
            m['ViLuluCheek'] = clamp(v, 0, 1)
        elif k == 'ParamEyeLOpen':
            m['EyeOpenLeft'] = clamp(v, 0, 1)
        elif k == 'ParamEyeROpen':
            m['EyeOpenRight'] = clamp(v, 0, 1)
        elif k == 'ParamBreath':
            m['ViLuluBreath'] = clamp(v, 0, 1)
    return m


try:
    from core.avatar.vts_client import map_cubism_to_vts as MAP
except Exception:
    MAP = fallback_to_vts


def is_bicara(s):
    return bool(s.get('suara') or s.get('teks'))


def bentuk_otomatis(data):
    print('Menghitung waktu otomatis dari durasi suara...')
    jeda = float(data.get('jeda_detik', 1.0))
    total = float(data['durasi_detik'])
    kerja = WORK_DIR / 'otomatis_tmp'
    kerja.mkdir(parents=True, exist_ok=True)
    segmen = []
    t = 0.5
    for i, k in enumerate(data['kalimat'], 1):
        wav = kerja / ('kal_%02d.wav' % i)
        d = buat_suara(k['teks'], wav)
        selesai = t + d + 0.3
        segmen.append({'mulai': round(t, 2), 'selesai': round(selesai, 2), 'teks': k['teks']})
        print('  kalimat ' + str(i) + ': ' + ('%.1f' % d) + ' dtk, mulai ' + ('%.1f' % t))
        t = selesai + jeda
    if total - t < 1:
        raise ValueError('kalimat terlalu panjang: butuh sekitar ' + ('%.0f' % t) + ' detik, durasi video ' + ('%.0f' % total))
    segmen.append({'mulai': round(t, 2), 'selesai': total, 'gerakan': 'idle_sway'})
    data = dict(data)
    data['segmen'] = segmen
    return data, segmen


def load_skenario(path, cek_audio):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if 'kalimat' in data:
        return bentuk_otomatis(data)
    total = float(data['durasi_detik'])
    segmen = sorted(data.get('segmen', []), key=lambda s: float(s['mulai']))
    akhir = -1.0
    for i, s in enumerate(segmen, 1):
        mulai, selesai = float(s['mulai']), float(s['selesai'])
        if not 0 <= mulai < selesai <= total:
            raise ValueError('segmen ' + str(i) + ': waktu di luar durasi video')
        if s.get('suara') and s.get('teks'):
            raise ValueError('segmen ' + str(i) + ': isi salah satu saja, suara atau teks')
        if is_bicara(s):
            if mulai < akhir:
                raise ValueError('segmen ' + str(i) + ': bicara tumpang tindih dengan segmen sebelumnya')
            akhir = selesai
        if s.get('suara') and cek_audio and not (AUDIO_DIR / s['suara']).exists():
            raise FileNotFoundError('segmen ' + str(i) + ': file suara tidak ada: ' + str(AUDIO_DIR / s['suara']))
    return data, segmen


_nina = None


def load_nina():
    global _nina
    if _nina is None:
        from arbotts.synthesizer import ArboTTS
        _nina = ArboTTS(tier=TTS_CFG.get('tier', 'nina'))
    return _nina


def resample(mono, src, dst):
    if src == dst or len(mono) == 0:
        return mono
    try:
        from math import gcd
        from scipy.signal import resample_poly
        f = gcd(src, dst)
        return resample_poly(mono, dst // f, src // f).astype(np.float32)
    except Exception:
        n = int(round(len(mono) * dst / src))
        idx = np.linspace(0, len(mono) - 1, n)
        return np.interp(idx, np.arange(len(mono)), mono).astype(np.float32)


PHONE_INFO = {}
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


def _klausa_info(path):
    import json
    p = Path(str(path) + ".klausa.json")
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return [{"mulai": 0.0, "selesai": sf.info(str(path)).duration, "teks": ""}]


def buat_suara(teks, out_path):
    import json
    from core.audio.text_chunker import AdaptiveTextChunker
    ch = AdaptiveTextChunker()
    klausa = list(ch.feed(teks))
    sisa = ch.flush()
    if sisa:
        klausa.append(sisa)
    if not klausa:
        klausa = [teks]
    engine = load_nina()
    parts = []
    info = []
    t = 0.0
    for k in klausa:
        bersih = _bersih(_tag_otomatis(k))
        audio, _lat = engine.synthesize(bersih, lang=TTS_CFG.get('lang', 'id'), speaker=TTS_CFG.get('speaker', 'arbo'))
        mono = np.asarray(audio, dtype=np.float32).squeeze()
        if mono.ndim > 1:
            mono = mono.mean(axis=0)
        mono = resample(mono, TTS_SR, SR)
        parts.append(mono)
        d = len(mono) / SR
        info.append({'mulai': round(t, 4), 'selesai': round(t + d, 4), 'teks': k})
        t += d
    mono = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    peak = float(np.abs(mono).max()) if len(mono) else 0.0
    if peak > 1.0:
        mono = mono / peak
    sf.write(str(out_path), mono, SR, subtype='PCM_16')
    Path(str(out_path) + '.klausa.json').write_text(json.dumps(info, ensure_ascii=False), encoding='utf-8')
    return t

def lebar_pcm(path):
    data, sr = sf.read(str(path), dtype='int16', always_2d=True)
    mono = data.mean(axis=1).astype(np.int16)
    return mono.tobytes(), sr


class Vts:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=60)
        self._warned = set()
        token = TOKEN_FILE.read_text(encoding='utf-8').strip() if TOKEN_FILE.exists() else ''
        if not token:
            token = self._req('AuthenticationTokenRequest', PLUGIN)['authenticationToken']
            TOKEN_FILE.write_text(token, encoding='utf-8')
        hasil = self._req('AuthenticationRequest', dict(PLUGIN, authenticationToken=token))
        if not hasil.get('authenticated'):
            raise RuntimeError('VTube Studio menolak. Setujui plugin Rekam Lulu di VTube Studio lalu jalankan ulang.')
        for nama, lo, hi in CUSTOM_PARAMS:
            try:
                self._req('ParameterCreationRequest', {'parameterName': nama, 'explanation': 'ViLulu procedural (Rekam Lulu)', 'min': lo, 'max': hi, 'defaultValue': 0})
            except RuntimeError:
                pass

    def _req(self, tipe, data):
        rid = uuid.uuid4().hex[:8]
        self.ws.send(json.dumps({'apiName': 'VTubeStudioPublicAPI', 'apiVersion': '1.0', 'requestID': rid, 'messageType': tipe, 'data': data}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get('requestID') == rid:
                if msg['messageType'] == 'APIError':
                    raise RuntimeError('VTube Studio: ' + str(msg['data'].get('message')))
                return msg['data']

    def trigger(self, nama):
        hk = self._req('HotkeysInCurrentModelRequest', {'includeAvailableHotkeys': True})
        ids = {h['name']: h['hotkeyID'] for h in hk.get('availableHotkeys', [])}
        if nama not in ids:
            if ('hk:' + nama) not in self._warned:
                print('Info: hotkey ' + nama + ' tidak ada di model. Gerakan dari motion director tetap jalan.')
                self._warned.add('hk:' + nama)
            return
        self._req('HotkeyTriggerRequest', {'hotkeyID': ids[nama]})

    def inject(self, vals):
        if not vals:
            return
        try:
            self._req('InjectParameterDataRequest', {'parameterValues': [{'id': k, 'value': float(v)} for k, v in vals.items()]})
        except RuntimeError as e:
            if 'inject' not in self._warned:
                print('Peringatan parameter VTS: ' + str(e))
                self._warned.add('inject')


class Sink:
    def __init__(self, vts, has_keyframes=False):
        self.vts = vts
        self.has_keyframes = has_keyframes

    async def send_parameters(self, values):
        mapped = MAP(values)
        if self.has_keyframes:
            mapped = {k: v for k, v in mapped.items() if k in ('MouthOpen', 'MouthSmile')}
        self.vts.inject(mapped)


def play_wav(path):
    cmd = "(New-Object Media.SoundPlayer '" + str(path) + "').PlaySync()"
    return subprocess.Popen(['powershell', '-NoProfile', '-Command', cmd])


def cek_cable():
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    wav = WORK_DIR / 'cek_audio.wav'
    nada = (np.sin(2 * np.pi * 1000 * np.arange(int(SR * 0.6)) / SR) * 0.3).astype(np.float32)
    sf.write(str(wav), nada, SR, subtype='PCM_16')
    cmd = [FFMPEG, '-hide_banner', '-f', 'dshow', '-i', 'audio=' + AUDIO_CAPTURE, '-t', '2', '-af', 'volumedetect', '-f', 'null', '-']
    perekam = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    time.sleep(0.5)
    pemutar = play_wav(wav)
    try:
        _, err = perekam.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        perekam.kill()
        err = ''
    pemutar.wait(timeout=10)
    m = re.search(r'mean_volume: (-?[0-9.]+) dB', err or '')
    return bool(m and float(m.group(1)) > -50)


def mulai_perekam(out_path):
    cmd = [FFMPEG, '-y', '-hide_banner', '-loglevel', 'error', '-rtbufsize', '1G',
           '-f', 'dshow', '-framerate', '30',
           '-i', 'video=' + KAMERA + ':audio=' + AUDIO_CAPTURE,
           '-c:v', 'hevc_nvenc', '-preset', 'p5', '-cq', '18', '-pix_fmt', 'yuv420p',
           '-c:a', 'pcm_s16le', str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    time.sleep(2.0)
    if proc.poll() is not None:
        raise RuntimeError('ffmpeg gagal mulai. Cek kamera virtual VTube Studio dan device audio CABLE Output.')
    return proc


def hentikan_perekam(proc):
    try:
        proc.stdin.write(b'q')
        proc.stdin.flush()
    except OSError:
        pass
    proc.wait(timeout=120)


def siapkan_suara(segmen, nama):
    kerja = WORK_DIR / nama
    kerja.mkdir(parents=True, exist_ok=True)
    peta = {}
    for i, s in enumerate(segmen, 1):
        if not is_bicara(s):
            continue
        if s.get('suara'):
            wav = AUDIO_DIR / s['suara']
        elif s.get('audio_file') and (BASE / s['audio_file']).exists():
            wav = BASE / s['audio_file']
            tagged = _tag_otomatis(s['teks'])
            bersih_txt = _bersih(tagged)
            PHONE_INFO[str(wav)] = (_syms(tagged), bersih_txt)
        else:
            wav = kerja / ('seg%02d.wav' % i)
            print('  membuat suara segmen ' + str(i) + '...')
            buat_suara(s['teks'], wav)
        durasi = sf.info(str(wav)).duration
        window = float(s['selesai']) - float(s['mulai'])
        if durasi > window + 0.05:
            raise ValueError('segmen ' + str(i) + ': suara ' + ('%.1f' % durasi) + ' detik, lebih panjang dari window ' + ('%.1f' % window) + ' detik.')
        print('  segmen ' + str(i) + ': suara ' + ('%.1f' % durasi) + ' dtk, window ' + ('%.1f' % window) + ' dtk')
        peta[i] = wav
    return peta


def mainkan(path):
    import winsound
    winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)


TUGAS = []


async def tutup_mulut(director, delay):
    await asyncio.sleep(delay)
    director.clear_timeline()


async def loop_keyframes(keyframes, segmen, durasi, vts, t0):
    while True:
        elapsed = time.monotonic() - t0
        if elapsed > durasi:
            break
        pose = evaluate_timeline(keyframes, elapsed)
        speaking = any(
            is_bicara(s) and float(s['mulai']) <= elapsed <= float(s['selesai'])
            for s in segmen
        )
        if speaking:
            pose.pop('MouthOpen', None)
            pose.pop('MouthSmile', None)
        vts.inject(pose)
        await asyncio.sleep(1.0 / 35.0)


async def jalankan(data, segmen, peta, vts, t0):
    keyframes = data.get('keyframes') or []
    has_kf = len(keyframes) > 0
    director = MotionDirector(Sink(vts, has_keyframes=has_kf))
    director.start()
    kf_task = None
    if has_kf:
        kf_task = asyncio.create_task(loop_keyframes(keyframes, segmen, float(data['durasi_detik']), vts, t0))
    try:
        for i, s in enumerate(segmen, 1):
            await asyncio.sleep(max(0.0, t0 + float(s['mulai']) - time.monotonic()))
            if s.get('gerakan'):
                vts.trigger(s['gerakan'])
            if s.get('teks'):
                director.feed_text(s['teks'])
            if i in peta:
                pcm, sr = lebar_pcm(peta[i])
                for kl in _klausa_info(peta[i]):
                    a = int(kl["mulai"] * sr) * 2
                    b = int(kl["selesai"] * sr) * 2
                    director.feed_frames(vokal_otomatis(kl["teks"], pcm[a:b], sr), start_ts=time.monotonic() + 0.40 + kl["mulai"])
                TUGAS.append(asyncio.ensure_future(tutup_mulut(director, len(pcm) / 2 / sr + LATENSI)))
                mainkan(peta[i])
        await asyncio.sleep(max(0.0, t0 + float(data['durasi_detik']) - time.monotonic()))
    finally:
        if kf_task:
            kf_task.cancel()
            try:
                await kf_task
            except asyncio.CancelledError:
                pass
        await director.stop()
        vts.inject(MAP({'ParamMouthOpenY': 0.0}))


def rekam(data, segmen, peta, nama):
    print('Cek device audio...')
    if cek_cable():
        print('  OK: suara tertangkap di CABLE Output.')
    else:
        print('PERINGATAN: suara tidak tertangkap di CABLE Output.')
        print('Default playback Windows kemungkinan BUKAN CABLE Input. Ganti dulu, lalu jalankan ulang.')
        input('Tekan Enter untuk tetap merekam (suara Lulu tidak akan ikut terekam), atau Ctrl+C untuk batal... ')
    vts = Vts(VTS_URL)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tujuan = OUTPUT_DIR / (nama + '' + time.strftime('%Y%m%d%H%M%S') + '.mov')
    perekam = mulai_perekam(tujuan)
    try:
        t0 = time.monotonic()
        asyncio.run(jalankan(data, segmen, peta, vts, t0))
    finally:
        hentikan_perekam(perekam)
    print('Selesai. Hasil: ' + str(tujuan))


def main():
    ap = argparse.ArgumentParser(description='Rekam Lulu (sistem mandiri, tanpa OBS)')
    ap.add_argument('skenario')
    ap.add_argument('--tts', action='store_true', help='buat suara TTS saja, tanpa merekam')
    ap.add_argument('--run', action='store_true', help='rekam sungguhan')
    args = ap.parse_args()

    data, segmen = load_skenario(args.skenario, cek_audio=args.run)
    nama = re.sub('[^A-Za-z0-9-]+', '', data['nama'])
    kfs = data.get('keyframes') or []
    print('Video: ' + data['nama'] + ' (' + str(data['durasi_detik']) + ' detik, ' + str(len(kfs)) + ' keyframe)')
    for s in segmen:
        if s.get('suara'):
            isi = 'suara ' + s['suara']
        elif s.get('teks'):
            isi = 'teks: ' + s['teks'][:60]
        else:
            isi = 'senyap'
        gerak = (' | gerakan ' + s['gerakan']) if s.get('gerakan') else ''
        print('  ' + str(s['mulai']) + '-' + str(s['selesai']) + ' dtk | ' + isi + gerak)

    if not args.run and not args.tts:
        print('Dry-run: belum membuat suara dan belum merekam. Pakai --tts untuk membuat suara, --run untuk merekam.')
        return

    peta = siapkan_suara(segmen, nama)
    if args.tts:
        print('Suara siap di: ' + str(WORK_DIR / nama))
        return
    rekam(data, segmen, peta, nama)


if __name__ == '__main__':
    main()
