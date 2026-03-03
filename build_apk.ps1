# build_apk.ps1
# Compacta o projeto Carcara e abre o Google Colab para compilar o APK
# Execute: .\build_apk.ps1

$ProjectDir = $PSScriptRoot
$ZipDest    = "$ProjectDir\carcara.zip"

Write-Host ""
Write-Host "  CARCARA APK BUILDER" -ForegroundColor Cyan
Write-Host "  -----------------------------------------" -ForegroundColor DarkGray
Write-Host ""

$filesToZip = @(
    "main.py",
    "telemetria.py",
    "hardware.py",
    "buildozer.spec"
)

$missingFiles = $filesToZip | Where-Object { -not (Test-Path "$ProjectDir\$_") }
if ($missingFiles) {
    Write-Host "ERRO: Arquivos faltando: $($missingFiles -join ', ')" -ForegroundColor Red
    exit 1
}

if (Test-Path $ZipDest) { Remove-Item $ZipDest -Force }

Compress-Archive -Path ($filesToZip | ForEach-Object { "$ProjectDir\$_" }) `
                 -DestinationPath $ZipDest -Force

$zipSize = [math]::Round((Get-Item $ZipDest).Length / 1KB, 1)
Write-Host "OK: carcara.zip criado ($zipSize KB)" -ForegroundColor Green

# Copia o notebook para a area de trabalho
$Desktop     = [Environment]::GetFolderPath("Desktop")
$NotebookSrc = "$ProjectDir\colab_build_apk.ipynb"
$NotebookDst = "$Desktop\colab_build_apk.ipynb"

if (Test-Path $NotebookSrc) {
    Copy-Item $NotebookSrc $NotebookDst -Force
    Write-Host "OK: Notebook copiado para a Area de Trabalho" -ForegroundColor Green
}

# Abre o Explorer na pasta do zip
Write-Host ""
Write-Host "Abrindo pasta do projeto..." -ForegroundColor Yellow
Start-Process "explorer.exe" $ProjectDir

# Abre o Google Colab
Write-Host "Abrindo Google Colab no navegador..." -ForegroundColor Yellow
Start-Process "https://colab.research.google.com"

Write-Host ""
Write-Host "  =============================================" -ForegroundColor Cyan
Write-Host "  PROXIMOS PASSOS:" -ForegroundColor White
Write-Host ""
Write-Host "  1. No Colab: File -> Upload notebook" -ForegroundColor Gray
Write-Host "     Selecione: colab_build_apk.ipynb (Area de Trabalho)" -ForegroundColor Gray
Write-Host ""
Write-Host "  2. Execute celulas 1 e 2 (instala dependencias)" -ForegroundColor Gray
Write-Host ""
Write-Host "  3. Celula 3: upload do arquivo:" -ForegroundColor Gray
Write-Host "     $ZipDest" -ForegroundColor Yellow
Write-Host ""
Write-Host "  4. Celula 4: compila o APK (aprox 15 min)" -ForegroundColor Gray
Write-Host ""
Write-Host "  5. Celula 5: baixa o APK gerado" -ForegroundColor Gray
Write-Host "  =============================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "  O APK sera salvo na pasta de Downloads." -ForegroundColor Green
Write-Host ""
