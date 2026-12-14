#!/usr/bin/env python3
'''Rekam Lulu: sistem mandiri, terpisah dari ViLulu utama.

Pemakaian:
  python runner/rekam_lulu.py input/skenario.json        -> dry-run, cek dan tampilkan rencana
  python runner/rekam_lulu.py input/skenario.json --run  -> rekam sungguhan
'''
import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import websocket  # pip install websocket-client

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
AUDIO_DIR = BASE / 'input' / 'audio'
OUTPUT_DIR = BASE / 'output'
TOKEN_FILE = HERE / 'vts_token.txt'

OBS_URL = os.environ.get('REKAM_OBS_URL', 'ws://127.0.0.1:4455')
OBS_PASSWORD = os.environ.get('VILULU_OBS_WS_PASSWORD', '')
VTS_URL = os.environ.get('REKAM_VTS_URL', 'ws://127.0.0.1:8001')
PLUGIN = {'pluginName': 'Rekam Lulu', 'pluginDeveloper': 'ViLulu'}


def load_skenario(path, cek_audio):
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    total = float(data['durasi_detik'])
    segmen = sorted(data['segmen'], key=lambda s: float(s['mulai']))
    akhir_suara = -1.0
    for i, s in enumerate(segmen, 1):
        mulai, selesai = float(s['mulai']), float(s['selesai'])
        if not 0 <= mulai < selesai <= total:
            raise ValueError('segmen ' + str(i) + ': waktu di luar durasi video')
        if s.get('suara'):
            if mulai < akhir_suara:
                raise ValueError('segmen ' + str(i) + ': suara tumpang tindih dengan suara sebelumnya')
            akhir_suara = selesai
            wav = AUDIO_DIR / s['suara']
            if cek_audio and not wav.exists():
                raise FileNotFoundError('segmen ' + str(i) + ': file suara tidak ada: ' + str(wav))
    return data, segmen


class Obs:
    def __init__(self, url, password):
        self.ws = websocket.create_connection(url, timeout=15)
        hello = json.loads(self.ws.recv())['d']
        ident = {'rpcVersion': 1}
        auth = hello.get('authentication')
        if auth:
            secret = base64.b64encode(hashlib.sha256((password + auth['salt']).encode()).digest()).decode()
            ident['authentication'] = base64.b64encode(hashlib.sha256((secret + auth['challenge']).encode()).digest()).decode()
        self.ws.send(json.dumps({'op': 1, 'd': ident}))
        json.loads(self.ws.recv())

    def call(self, nama, data=None):
        rid = str(uuid.uuid4())
        self.ws.send(json.dumps({'op': 6, 'd': {'requestType': nama, 'requestId': rid, 'requestData': data or {}}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg['op'] == 7 and msg['d']['requestId'] == rid:
                st = msg['d']['requestStatus']
                if not st['result']:
                    raise RuntimeError(nama + ' gagal: ' + str(st.get('comment', st)))
                return msg['d'].get('responseData') or {}


class Vts:
    def __init__(self, url):
        self.ws = websocket.create_connection(url, timeout=120)
        token = TOKEN_FILE.read_text(encoding='utf-8').strip() if TOKEN_FILE.exists() else ''
        if not token:
            token = self._req('AuthenticationTokenRequest', PLUGIN)['authenticationToken']
            TOKEN_FILE.write_text(token, encoding='utf-8')
        hasil = self._req('AuthenticationRequest', dict(PLUGIN, authenticationToken=token))
        if not hasil.get('authenticated'):
            raise RuntimeError('VTube Studio menolak. Setujui plugin Rekam Lulu di VTube Studio lalu jalankan ulang.')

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
            raise RuntimeError('hotkey tidak ditemukan di VTube Studio: ' + nama)
        self._req('HotkeyTriggerRequest', {'hotkeyID': ids[nama]})


def play_wav(path):
    cmd = "(New-Object Media.SoundPlayer '" + str(path) + "').PlaySync()"
    return subprocess.Popen(['powershell', '-NoProfile', '-Command', cmd])


def tunggu_sampai(t0, detik):
    sisa = detik - (time.monotonic() - t0)
    if sisa > 0:
        time.sleep(sisa)


def rekam(data, segmen):
    obs = Obs(OBS_URL, OBS_PASSWORD)
    vts = Vts(VTS_URL)
    obs.call('StartRecord')
    try:
        t0 = time.monotonic()
        for s in segmen:
            tunggu_sampai(t0, float(s['mulai']))
            obs.call('SetCurrentProgramScene', {'sceneName': s['scene']})
            if s.get('gerakan'):
                vts.trigger(s['gerakan'])
            if s.get('suara'):
                play_wav(AUDIO_DIR / s['suara'])
        tunggu_sampai(t0, float(data['durasi_detik']))
    finally:
        file_obs = obs.call('StopRecord')['outputPath']
    nama = re.sub('[^A-Za-z0-9_-]+', '_', data['nama'])
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    tujuan = OUTPUT_DIR / (nama + '_' + time.strftime('%Y%m%d_%H%M%S') + Path(file_obs).suffix)
    shutil.move(file_obs, tujuan)
    print('Selesai. Hasil: ' + str(tujuan))


def main():
    ap = argparse.ArgumentParser(description='Rekam Lulu (sistem mandiri)')
    ap.add_argument('skenario')
    ap.add_argument('--run', action='store_true', help='rekam sungguhan; tanpa flag ini hanya dry-run')
    args = ap.parse_args()

    data, segmen = load_skenario(args.skenario, cek_audio=args.run)
    print('Video: ' + data['nama'] + ' (' + str(data['durasi_detik']) + ' detik)')
    for s in segmen:
        ket = 'suara ' + s['suara'] if s.get('suara') else 'senyap'
        gerak = ' | gerakan ' + s['gerakan'] if s.get('gerakan') else ''
        print('  ' + str(s['mulai']) + '-' + str(s['selesai']) + ' dtk | scene ' + s['scene'] + ' | ' + ket + gerak)
    if not args.run:
        print('Dry-run: belum merekam. Tambahkan --run untuk merekam.')
        return
    rekam(data, segmen)


if __name__ == '__main__':
    main()