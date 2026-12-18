import json, io, shutil
p='C:/AI/ViLulu/data/avatar/presets.json'
shutil.copy(p, p+'.bak_wink')
d=json.load(io.open(p,encoding='utf-8'))
for seg in d['presets']['narsis']:
    t=seg[1]
    if 'wink' in t: t['winr']=t.pop('wink')
    if 'wink_l' in t: t['winl']=t.pop('wink_l')
io.open(p,'w',encoding='utf-8').write(json.dumps(d,ensure_ascii=False,indent=2))
print('ok narsis wink -> winr/winl')
