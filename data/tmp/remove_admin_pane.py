import io
p='C:/AI/ViLulu/frontend/web/dashboard/index.html'
s=io.open(p,encoding='utf-8').read()
io.open(p+'.bak_pane_admin','w',encoding='utf-8').write(s)
a=s.find('<!-- Pane Admin: Instruksi satu arah -->')
b=s.find('<!-- Pane 2: FAQ -->')
if a!=-1 and b!=-1 and a<b:
    s=s[:a]+s[b:]
    io.open(p,'w',encoding='utf-8').write(s)
    print('ok pane Instruksi Admin dihapus')
else:
    print('penanda tidak ditemukan', a, b)
