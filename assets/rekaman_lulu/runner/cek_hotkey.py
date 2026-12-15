import json, pathlib
import websocket

P = {'pluginName': 'Rekam Lulu', 'pluginDeveloper': 'ViLulu'}
tok = open(pathlib.Path(__file__).resolve().parent / 'vts_token.txt', encoding='utf-8').read().strip()
ws = websocket.create_connection('ws://127.0.0.1:8001', timeout=20)

def req(t, data):
    ws.send(json.dumps({'apiName': 'VTubeStudioPublicAPI', 'apiVersion': '1.0', 'requestID': 'x', 'messageType': t, 'data': data}))
    return json.loads(ws.recv())['data']

print('AUTH:', req('AuthenticationRequest', dict(P, authenticationToken=tok)))
d = req('HotkeysInCurrentModelRequest', {'includeAvailableHotkeys': True})
print('MODEL:', d.get('modelName'))
for h in d.get('availableHotkeys', []):
    print(h['name'], '|', h.get('type'))
