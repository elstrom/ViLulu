import io
p='C:/AI/ViLulu/frontend/web/dashboard/index.html'
s=io.open(p,encoding='utf-8').read()
io.open(p+'.bak_move_avatar','w',encoding='utf-8').write(s)
a=s.find("<button id='workbench-tab-expr'")
if a!=-1:
    b=s.find('</button>',a)+len('</button>')
    s=s[:a]+s[b:]
a=s.find("<div id='workbench-expr'")
if a!=-1:
    m="<div id='exLog'></div></div></div>"
    b=s.find(m,a)+len(m)
    s=s[:a]+s[b:]
if "id='exBox'" not in s:
    k=s.find('</iframe></section>')
    box=("<div id='exBox' class='expr-box'><div class='panel-header'><div><h3>Kontrol Ekspresi Avatar</h3></div></div>"
         "<style>.expr-grid{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-bottom:8px}.expr-row{display:flex;justify-content:space-between;align-items:center}</style>"
         "<div id='exGrid' class='expr-grid'></div>"
         "<p id='exStatus'>Nyalakan satu ekspresi. Tekan lagi untuk mematikan.</p>"
         "<div id='exLog'></div></div>")
    s=s[:k]+'</iframe>'+box+'</section>'+s[k+len('</iframe></section>'):]
io.open(p,'w',encoding='utf-8').write(s)
print('ok pindah ke avatar-panel')
