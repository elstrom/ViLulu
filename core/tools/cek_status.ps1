$ErrorActionPreference = 'SilentlyContinue'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
function Sec($t) { Write-Host ''; Write-Host ('=== ' + $t + ' ===') -ForegroundColor Cyan }
function PortState($p) { $c = New-Object Net.Sockets.TcpClient; try { $ar = $c.BeginConnect('127.0.0.1', $p, $null, $null); if ($ar.AsyncWaitHandle.WaitOne(1000) -and $c.Connected) { 'OPEN' } else { 'CLOSED' } } finally { $c.Close() } }
Sec 'PORT'
foreach ($p in 2090,2198,2199,8001,4455,8099) { '{0,-6} {1}' -f $p, (PortState $p) }
Sec 'STATUS KOMPONEN (dashboard)'
try { $s = Invoke-RestMethod -Uri 'http://127.0.0.1:2090/api/system/status' -TimeoutSec 10; foreach ($k in $s.components) { '{0,-20} running={1,-5} {2}' -f $k.name, $k.running, $k.detail } } catch { 'Server ViLulu tidak merespons: ' + $_.Exception.Message }
Sec 'KONFIG RELAY & LLM'
Get-Content ($root + '/.env') | Where-Object { $_ -match 'VILULU_WMB_RELAY_URL|VILULU_LLM_PROVIDER' }
Sec 'LOG RELAY BRIDGE (10 terakhir)'
Get-Content ($root + '/core/tools/vilulu-bridge/server/bridge.log') -Tail 10
Sec 'LOG VILULU ERROR (20 terakhir)'
Get-Content ($root + '/data/logs/vilulu.log') -Tail 400 | Select-String 'ERROR|WARNING|relay chat' | Select-Object -Last 20 | ForEach-Object { $_.Line }
Sec 'TOKEN VTS'
$tk = $root + '/data/vts_token.txt'
if (Test-Path $tk) { 'ada, diubah ' + (Get-Item $tk).LastWriteTime } else { 'TIDAK ADA' }
Sec 'CLOUDFLARE TUNNEL'
$cf = Get-CimInstance Win32_Process -Filter 'Name=''cloudflared.exe''' | ForEach-Object { 'pid ' + $_.ProcessId }
if ($cf) { $cf } else { 'TIDAK JALAN' }
Write-Host ''
Write-Host 'Selesai. Kalau ada yang merah, kirim isi jendela ini.' -ForegroundColor Green