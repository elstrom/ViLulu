param([switch]$StopOnly)
$py='C:/Users/danra/miniconda3/python.exe'
$root=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$port=2090

function Get-ViLuluPids {
  $pids=@()
  Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | ForEach-Object { $pids += $_.OwningProcess }
  Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" | Where-Object { $_.CommandLine -like '*main.py*' -and $_.CommandLine -like '*--port 2090*' } | ForEach-Object { $pids += $_.ProcessId }
  return ($pids | Where-Object { $_ } | Sort-Object -Unique)
}

function Stop-ViLulu {
  foreach ($p in (Get-ViLuluPids)) {
    taskkill /F /T /PID $p | Out-Null
    Write-Output ('stop pid ' + $p)
  }
  for ($i=0; $i -lt 20; $i++) {
    if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) { break }
    Start-Sleep -Milliseconds 500
  }
}

Stop-ViLulu
if ($StopOnly) { Write-Output 'stop selesai'; exit 0 }

Start-Process -FilePath $py -ArgumentList "$root/main.py --port $port" -WorkingDirectory $root -WindowStyle Hidden -RedirectStandardOutput "$root/data/logs/main_stdout.log" -RedirectStandardError "$root/data/logs/main_stderr.log"
Write-Output 'restart dikirim'
