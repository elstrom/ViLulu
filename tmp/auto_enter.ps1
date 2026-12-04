Add-Type -AssemblyName System.Windows.Forms

function Send-EnterKey {
    [System.Windows.Forms.SendKeys]::SendWait("{ENTER}")
}

Write-Host "=== Auto Enter 05:00 ==="
Write-Host "1. Test tombol Enter (jeda 3 detik)"
Write-Host "2. Mulai otomatis jam 05:00 pagi"
$choice = Read-Host "Pilih opsi (1/2)"

if ($choice -eq "1") {
    Write-Host "Arahkan ke window target. Menekan Enter dalam 3 detik..."
    Start-Sleep -Seconds 3
    Send-EnterKey
    Write-Host "Tombol Enter berhasil ditekan."
}
elseif ($choice -eq "2") {
    $now = Get-Date
    $target = Get-Date -Hour 5 -Minute 0 -Second 0 -Millisecond 0
    if ($now -ge $target) {
        $target = $target.AddDays(1)
    }

    $waitSeconds = [int][Math]::Ceiling(($target - $now).TotalSeconds)
    Write-Host "Menunggu hingga $($target.ToString('yyyy-MM-dd HH:mm:ss')) ($waitSeconds detik lagi)..."
    Write-Host "Jangan tutup window ini. Tekan Ctrl+C untuk batal."

    Start-Sleep -Seconds $waitSeconds
    [System.Windows.Forms.SendKeys]::SendWait(" oke  lanjutkan yang belum selesai dan pastikan benar")
    Start-Sleep -Milliseconds 100
    Send-EnterKey
    Write-Host "Teks dan tombol Enter berhasil dikirim pada $(Get-Date -Format 'HH:mm:ss')."
}
else {
    Write-Host "Pilihan tidak valid."
}

