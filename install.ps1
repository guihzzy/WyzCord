# WyzCord - Instalador rapido via PowerShell (https://github.com/guihzzy/WyzCord)
$ErrorActionPreference = "Stop"

Write-Host ""
Write-Host "  WyzCord Installer (github.com/guihzzy/WyzCord)" -ForegroundColor Magenta
Write-Host "  ----------------------------------------------" -ForegroundColor DarkGray

$baseDir = Join-Path $env:LOCALAPPDATA "wyzcord"
$appDir  = Join-Path $baseDir "app"
$instExe = Join-Path $baseDir "wyzcord-installer.exe"
$tmpZip  = Join-Path $env:TEMP "wyzcord-windows.zip"

New-Item -ItemType Directory -Force -Path $appDir | Out-Null
$ProgressPreference = "SilentlyContinue"

$releaseBase = "https://github.com/guihzzy/WyzCord/releases/latest/download"

Write-Host "  [1/3] Baixando WyzCord (binarios)..." -ForegroundColor Cyan
Invoke-WebRequest -Uri "$releaseBase/wyzcord-windows.zip" -OutFile $tmpZip -UseBasicParsing

Write-Host "  [2/3] Extraindo para $appDir..." -ForegroundColor Cyan
Get-Process | Where-Object { $_.ProcessName -like "*Discord*" -or $_.ProcessName -like "*wyzcord*" } | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 1200
Expand-Archive -Path $tmpZip -DestinationPath $appDir -Force
Remove-Item $tmpZip -Force -ErrorAction SilentlyContinue

Write-Host "  [3/3] Baixando e abrindo wyzcord-installer.exe..." -ForegroundColor Cyan
Invoke-WebRequest -Uri "$releaseBase/wyzcord-installer.exe" -OutFile $instExe -UseBasicParsing

Write-Host "  Pronto! Abrindo o WyzCord Installer..." -ForegroundColor Green
Write-Host ""
Start-Process -FilePath $instExe
