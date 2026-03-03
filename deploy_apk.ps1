# deploy_apk.ps1  –  Instala o APK do Carcara no celular via ADB
$adb = "C:\Users\dudul\adb\adb.exe"

Write-Host ""
Write-Host "  CARCARA - DEPLOY APK" -ForegroundColor Cyan
Write-Host "  ------------------------------------" -ForegroundColor DarkGray
Write-Host ""

# 1. Verifica se o ADB existe
if (-not (Test-Path $adb)) {
    Write-Host "ERRO: ADB nao encontrado em $adb" -ForegroundColor Red
    Write-Host "Execute install_adb.ps1 primeiro." -ForegroundColor Yellow
    exit 1
}

# 2. Inicia servidor ADB
Write-Host "Iniciando servidor ADB..." -ForegroundColor Yellow
& $adb start-server | Out-Null

# 3. Lista dispositivos
Write-Host ""
Write-Host "Dispositivos conectados:" -ForegroundColor Yellow
$devices = & $adb devices
Write-Host $devices -ForegroundColor Gray

# Verifica se ha dispositivo
$lines = $devices -split "`n" | Where-Object { $_ -match "device$" }
if ($lines.Count -eq 0) {
    Write-Host ""
    Write-Host "NENHUM CELULAR DETECTADO!" -ForegroundColor Red
    Write-Host ""
    Write-Host "Para conectar o celular:" -ForegroundColor Yellow
    Write-Host "  1. Ative o 'Modo Desenvolvedor' no celular:" -ForegroundColor Gray
    Write-Host "     Configuracoes -> Sobre -> Toque 7x em 'Numero da versao'" -ForegroundColor Gray
    Write-Host "  2. Ative 'Depuracao USB':" -ForegroundColor Gray
    Write-Host "     Configuracoes -> Opcoes do Desenvolvedor -> Depuracao USB" -ForegroundColor Gray
    Write-Host "  3. Conecte o cabo USB e aceite a autorizacao no celular" -ForegroundColor Gray
    Write-Host "  4. Execute este script novamente" -ForegroundColor Gray
    Write-Host ""

    # Aguarda e tenta de novo
    Write-Host "Aguardando celular (30 segundos)..." -ForegroundColor Yellow
    & $adb wait-for-device
    $devices2 = (& $adb devices) -split "`n" | Where-Object { $_ -match "device$" }
    if ($devices2.Count -eq 0) {
        Write-Host "Celular nao conectado. Tente novamente." -ForegroundColor Red
        exit 1
    }
    Write-Host "Celular detectado!" -ForegroundColor Green
}

# 4. Procura o APK
$apkSearchPaths = @(
    "$PSScriptRoot\bin\*.apk",
    "$env:USERPROFILE\Downloads\*.apk",
    "C:\Users\dudul\Downloads\*.apk"
)

$apk = $null
foreach ($pattern in $apkSearchPaths) {
    $found = Get-ChildItem $pattern -ErrorAction SilentlyContinue | 
             Sort-Object LastWriteTime -Descending | 
             Select-Object -First 1
    if ($found) {
        $apk = $found.FullName
        break
    }
}

if (-not $apk) {
    Write-Host ""
    Write-Host "APK nao encontrado!" -ForegroundColor Red
    Write-Host "Locais verificados:" -ForegroundColor Yellow
    foreach ($p in $apkSearchPaths) { Write-Host "  $p" -ForegroundColor Gray }
    Write-Host ""
    Write-Host "Compile o APK pelo Google Colab primeiro (colab_build_apk.ipynb)" -ForegroundColor Yellow
    
    # Tenta abrir dialogo de selecao de arquivo
    Write-Host ""
    Write-Host "Selecione o APK manualmente..." -ForegroundColor Yellow
    Add-Type -AssemblyName System.Windows.Forms
    $dlg = New-Object System.Windows.Forms.OpenFileDialog
    $dlg.Filter = "APK files (*.apk)|*.apk"
    $dlg.Title  = "Selecione o APK do Carcara"
    if ($dlg.ShowDialog() -eq 'OK') {
        $apk = $dlg.FileName
    } else {
        exit 1
    }
}

Write-Host ""
Write-Host "APK selecionado:" -ForegroundColor Green
Write-Host "  $apk" -ForegroundColor Yellow
$apkSize = [math]::Round((Get-Item $apk).Length / 1MB, 1)
Write-Host "  Tamanho: $apkSize MB" -ForegroundColor Gray

# 5. Instala o APK
Write-Host ""
Write-Host "Instalando APK no celular..." -ForegroundColor Yellow
$result = & $adb install -r $apk
Write-Host $result

if ($result -match "Success") {
    Write-Host ""
    Write-Host "  ========================================" -ForegroundColor Green
    Write-Host "  APK INSTALADO COM SUCESSO!" -ForegroundColor Green
    Write-Host "  Procure 'Carcara Telemetria' no celular" -ForegroundColor White
    Write-Host "  ========================================" -ForegroundColor Green
    Write-Host ""

    # Abre o app automaticamente
    Write-Host "Abrindo o app no celular..." -ForegroundColor Yellow
    & $adb shell monkey -p org.carcara -c android.intent.category.LAUNCHER 1 | Out-Null
    Write-Host "App aberto!" -ForegroundColor Green
} else {
    Write-Host ""
    Write-Host "Falha na instalacao. Erros acima." -ForegroundColor Red
    Write-Host ""
    Write-Host "Tente instalar manualmente:" -ForegroundColor Yellow
    Write-Host "  1. Copie o APK para o celular" -ForegroundColor Gray
    Write-Host "  2. Abra com um gerenciador de arquivos" -ForegroundColor Gray
    Write-Host "  3. Permita 'Instalar apps desconhecidos'" -ForegroundColor Gray
}
