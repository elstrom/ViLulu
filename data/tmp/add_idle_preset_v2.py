import json, io, shutil
p='C:/AI/ViLulu/data/avatar/presets.json'
shutil.copy(p, p+'.bak_idle')
d=json.load(io.open(p,encoding='utf-8'))
d['presets']['idle']=[
  [2.5,{'head_x':3.0,'head_y':1.5,'body_x':1.5,'body_y':0.8}],
  [2.5,{'head_x':-3.0,'head_y':-1.5,'body_x':-1.5,'body_y':-0.8}]
]
d['loop']={'idle':True}
io.open(p,'w',encoding='utf-8').write(json.dumps(d,ensure_ascii=False,indent=2))
print('ok idle ditambahkan, loop=idle')
