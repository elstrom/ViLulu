$ff = 'C:/Users/danra/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-8.0.1-full_build/bin/ffmpeg.exe'
$dir = 'C:/AI/ViLulu/assets/vts_live'
New-Item -ItemType Directory -Force -Path $dir | Out-Null
while ($true) {
  $tmp = "$dir/frame_tmp.jpg"
  & $ff -hide_banner -loglevel error -y -f dshow -i 'video=VTubeStudioCam' -frames:v 1 -vf scale=640:-1 -q:v 5 $tmp
  if (Test-Path $tmp) { Move-Item -Force $tmp "$dir/frame.jpg" }
  Start-Sleep -Milliseconds 400
}