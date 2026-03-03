# setup_adb_path.ps1
$adbPath = "C:\Users\dudul\adb"
$current = [Environment]::GetEnvironmentVariable("PATH", "User")
if ($current -notlike "*dudul\adb*") {
    [Environment]::SetEnvironmentVariable("PATH", $current + ";" + $adbPath, "User")
    Write-Host "ADB adicionado ao PATH do usuario." -ForegroundColor Green
} else {
    Write-Host "ADB ja estava no PATH." -ForegroundColor Gray
}
$env:PATH = $env:PATH + ";" + $adbPath

Write-Host ""
Write-Host "Versao do ADB:" -ForegroundColor Yellow
& "$adbPath\adb.exe" version

Write-Host ""
Write-Host "Iniciando servidor ADB..." -ForegroundColor Yellow
& "$adbPath\adb.exe" start-server

Write-Host ""
Write-Host "=== Dispositivos USB conectados ===" -ForegroundColor Cyan
& "$adbPath\adb.exe" devices
