# WyzCord - Instalador rapido via PowerShell (https://github.com/guihzzy/WyzCord)
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "  WyzCord Installer (github.com/guihzzy/WyzCord)" -ForegroundColor Magenta
Write-Host "  ----------------------------------------------" -ForegroundColor DarkGray

$work = Join-Path $env:TEMP "WyzCord-Setup"
if (Test-Path $work) { Remove-Item -Recurse -Force $work }
New-Item -ItemType Directory -Force -Path $work | Out-Null

$zip = Join-Path $work "WyzCord.zip"
Write-Host "  [1/3] Baixando ultima versao do GitHub..." -ForegroundColor Cyan
$ProgressPreference = "SilentlyContinue"
Invoke-WebRequest -Uri "https://github.com/guihzzy/WyzCord/archive/refs/heads/main.zip" -OutFile $zip -UseBasicParsing

Write-Host "  [2/3] Extraindo arquivos..." -ForegroundColor Cyan
Expand-Archive -Path $zip -DestinationPath $work -Force
$repoDir = Join-Path $work "WyzCord-main"

$destRepo = Join-Path $env:USERPROFILE "Documents\WyzCord"
if (-not (Test-Path $destRepo)) { New-Item -ItemType Directory -Force -Path $destRepo | Out-Null }
Copy-Item -Recurse -Force "$repoDir\*" $destRepo

Write-Host "  [3/3] Pronto! Arquivos salvos em: $destRepo" -ForegroundColor Green
Write-Host "  Se o wyzcord-installer.exe ja estiver compilado em dist\, abra-o para selecionar Dev / Stable / Canary / PTB." -ForegroundColor Gray
Write-Host "  Ou compile com: cd `"$destRepo\installer-rs`" ; cargo build --release" -ForegroundColor DarkGray
Write-Host ""
