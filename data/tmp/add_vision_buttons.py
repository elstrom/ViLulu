import io
p='C:/AI/ViLulu/frontend/web/dashboard/index.html'
s=io.open(p,encoding='utf-8').read()
io.open(p+'.bak_vision','w',encoding='utf-8').write(s)
if 'btn-vision-on' not in s:
    a=s.find('<div id="admin-list"')
    if a==-1:
        a=s.find("<div id='admin-list'")
    b=s.find('</form>',a)+len('</form>')
    btns=("<div class='vision-row'>"
          "<button id='btn-vision-on' class='deck-btn deck-btn-primary' type='button' onclick=\"document.getElementById('vision-status').textContent='Vision: ON (belum terhubung)'\">OnV</button>"
          "<button id='btn-vision-off' class='deck-btn deck-btn-secondary' type='button' onclick=\"document.getElementById('vision-status').textContent='Vision: OFF (belum terhubung)'\">OfV</button>"
          "<span id='vision-status' class='micro-note'></span></div>")
    s=s[:b]+btns+s[b:]
    io.open(p,'w',encoding='utf-8').write(s)
    print('ok tombol OnV dan OfV ditambahkan')
else:
    print('sudah ada')
