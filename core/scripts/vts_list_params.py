import asyncio
import json
import websockets
from core.scripts import config


async def call(ws, msg_type, data, rid):
    await ws.send(json.dumps({'apiName': 'VTubeStudioPublicAPI', 'apiVersion': '1.0', 'requestID': rid, 'messageType': msg_type, 'data': data}))
    while True:
        resp = json.loads(await ws.recv())
        if resp.get('requestID') == rid:
            return resp


async def main():
    plugin = {'pluginName': config.VTS_PLUGIN_NAME, 'pluginDeveloper': config.VTS_PLUGIN_DEVELOPER}
    async with websockets.connect(config.VTS_WS_URL) as ws:
        token = ''
        if config.VTS_TOKEN_FILE_PATH.exists():
            token = config.VTS_TOKEN_FILE_PATH.read_text(encoding='utf-8').strip()
        auth = await asyncio.wait_for(call(ws, 'AuthenticationRequest', dict(plugin, authenticationToken=token), 'auth'), 15)
        if not auth.get('data', {}).get('authenticated'):
            print('token tidak valid, minta token baru - klik Allow di VTube Studio')
            tok = await asyncio.wait_for(call(ws, 'AuthenticationTokenRequest', dict(plugin), 'tok'), 120)
            token = tok.get('data', {}).get('authenticationToken', '')
            if not token:
                print('gagal dapat token:', tok)
                return
            config.VTS_TOKEN_FILE_PATH.write_text(token, encoding='utf-8')
            auth = await asyncio.wait_for(call(ws, 'AuthenticationRequest', dict(plugin, authenticationToken=token), 'auth2'), 15)
        print('auth:', auth.get('data'))
        cur = await asyncio.wait_for(call(ws, 'CurrentModelRequest', {}, 'cur'), 15)
        print('model aktif:', cur.get('data'))
        lst = await asyncio.wait_for(call(ws, 'InputParameterListRequest', {}, 'list'), 15)
        l2d = await asyncio.wait_for(call(ws, 'Live2DParameterListRequest', {}, 'l2d'), 15)
        data = {'input': lst.get('data', {}), 'live2d': l2d.get('data', {}), 'model': cur.get('data', {})}
        for key in ('defaultParameters', 'customParameters'):
            print(key + ':')
            for p in data['input'].get(key, []):
                print('  ', p.get('name'), p.get('min'), p.get('max'))
        print('live2d parameters:')
        for p in data['live2d'].get('parameters', []):
            print('  ', p.get('name'), p.get('min'), p.get('max'), p.get('value'))
        with open('data/vts_params_dump.json', 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print('dumped to data/vts_params_dump.json')


asyncio.run(main())
