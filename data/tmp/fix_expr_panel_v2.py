import io
p='C:/AI/ViLulu/frontend/web/dashboard/index.html'
s=io.open(p,encoding='utf-8').read()
io.open(p+'.bak_expr2','w',encoding='utf-8').write(s)
a=s.find("<section class='ex-wrap'")
b=s.rfind('</body>')
if a!=-1 and b!=-1 and a<b:
    s=s[:a]+s[b:]
if 'workbench-tab-expr' not in s:
    k=s.find('Menu Pengaturan')
    i=s.find('</nav>',k)
    btn="<button id='workbench-tab-expr' class='rack-tab' type='button' role='tab' aria-selected='false' aria-controls='workbench-expr'>Ekspresi</button>"
    s=s[:i]+btn+s[i:]
    j=s.find('</aside>')
    pane=("<div id='workbench-expr' class='rack-pane' role='tabpanel' aria-labelledby='workbench-tab-expr'>"
          "<div class='rack-block'><div class='block-header'><h3>Kontrol Ekspresi Avatar</h3></div>"
          "<style>.expr-grid{display:grid;grid-template-columns:1fr 1fr;gap:6px}.expr-row{display:flex;justify-content:space-between;align-items:center}</style>"
          "<div id='exGrid' class='expr-grid'></div>"
          "<p id='exStatus'>Nyalakan satu ekspresi. Tekan lagi untuk mematikan.</p>"
          "<div id='exLog'></div></div></div>")
    s=s[:j]+pane+s[j:]
    script="""<script>
(function(){
console.log('[EXPR] init');
const E=['happy','excited','explaining','surprised','thinking','sad','cute','agree','disagree','narsis'];
const WS=(location.protocol==='https:'?'wss://':'ws://')+location.host+'/ws/live2d';
let ws=null, active=null;
const grid=document.getElementById('exGrid');
function st(m){document.getElementById('exStatus').textContent=m;}
function lg(m){console.log('[EXPR] '+m);document.getElementById('exLog').insertAdjacentHTML('afterbegin','<div>'+new Date().toLocaleTimeString()+' '+m+'</div>');}
function connect(){if(ws&&ws.readyState<=1)return;ws=new WebSocket(WS);ws.onopen=()=>lg('ws open '+WS);ws.onclose=(e)=>{lg('ws close code='+e.code);active=null;refresh();setTimeout(connect,2000);};ws.onerror=()=>lg('ws error');ws.onmessage=(ev)=>console.log('[EXPR] recv',String(ev.data).slice(0,200));}
function send(e){const msg={type:'expression',payload:{emotion:e}};if(!ws||ws.readyState!==1){lg('ws belum siap, kirim '+e+' gagal');return false;}ws.send(JSON.stringify(msg));lg('send '+JSON.stringify(msg));return true;}
function toggle(n){if(active===n){if(send('neutral')){active=null;st('Semua mati.');}}else{if(send(n)){active=n;st('Aktif: '+n);}}refresh();}
function refresh(){grid.querySelectorAll('button').forEach(b=>{const on=b.dataset.exp===active;b.textContent=on?'ON':'OFF';b.disabled=active!==null&&!on;});}
E.forEach(n=>{const r=document.createElement('div');r.className='expr-row';const s=document.createElement('span');s.textContent=n;const b=document.createElement('button');b.dataset.exp=n;b.textContent='OFF';b.onclick=()=>toggle(n);r.appendChild(s);r.appendChild(b);grid.appendChild(r);});
connect();refresh();
})();
</script>
"""
    k2=s.rfind('</body>')
    s=s[:k2]+script+s[k2:]
io.open(p,'w',encoding='utf-8').write(s)
print('ok panel ekspresi dipasang di rack-panel')
