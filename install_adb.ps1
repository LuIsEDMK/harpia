# install_adb.ps1  –  Baixa o Android Platform Tools (ADB) para Windows
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$adbDir = "C:\Users\dudul\adb"
$zipFile = "C:\Users\dudul\platform-tools.zip"
$url = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
$ptDir = "C:\Users\dudul\platform-tools"

Write-Host "Baixando Android Platform Tools..." -ForegroundColor Yellow
Invoke-WebRequest -Uri $url -OutFile $zipFile -UseBasicParsing

Write-Host "Extraindo..." -ForegroundColor Yellow
Expand-Archive -Path $zipFile -DestinationPath "C:\Users\dudul" -Force

if (Test-Path $ptDir) {
    if (Test-Path $adbDir) { Remove-Item $adbDir -Recurse -Force }
    Rename-Item -Path $ptDir -NewName "adb" -Force
}

Write-Host "ADB instalado em: $adbDir" -ForegroundColor Green
& "$adbDir\adb.exe" version
