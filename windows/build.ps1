# SPDX-License-Identifier: GPL-3.0-or-later
# Builds dist\proxy\wyzcord-proxy.exe and dist\wyzcord.exe with PyInstaller. First: pip install -r
# requirements.txt -r requirements-windows.txt
# core\ and plugins\ are loaded from files at run time, so PyInstaller can't see what they import:
# every module there is named as a hidden import.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$hidden = @()
foreach ($f in Get-ChildItem core\*.py) {
    $hidden += "--hidden-import"; $hidden += $f.BaseName
}
# every plugin's file is called plugin.py, so name what they import instead
$needed = python windows\plugin_imports.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
foreach ($name in $needed) { $hidden += "--hidden-import"; $hidden += $name }
# windows\wyzcord.py loads these by name (core_module). The rest of core\ would pull in mitmproxy.
$launcherHidden = @()
foreach ($name in "launcher", "discord_installs", "updater", "proxy_args", "discord_window", "paths", "files") {
    $launcherHidden += "--hidden-import"; $launcherHidden += $name
}
$data = @("--add-data", "core;core", "--add-data", "plugins;plugins", "--add-data", "VERSION;.")

# A one-file build unpacks ~30 MB on every start, 4-10 s. --windowed: a console build opens a
# Terminal window.
pyinstaller --noconfirm --onedir --name wyzcord-proxy --windowed `
    --collect-all mitmproxy --paths core @hidden @data --add-data "assets;assets" `
    windows\proxy_main.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
if (Test-Path dist\proxy) { Remove-Item -Recurse -Force dist\proxy }
Move-Item dist\wyzcord-proxy dist\proxy
Remove-Item dist\proxy\_internal\plugins\*\test*.py
# beside the proxy: the setup installs that folder as it is
python tools\ci\licences.py dist\proxy
if ($LASTEXITCODE) { exit $LASTEXITCODE }

# wyzcord.exe compares them at each start
$hooks = @("wyzcord.dll", "wyzcord-inject.exe", "wyzcord-arm64.dll", "wyzcord-inject-arm64.exe" | Where-Object { Test-Path "windows\$_" })
if ($hooks) {
    New-Item -ItemType Directory -Force build | Out-Null
    $hooks | ForEach-Object { "$((Get-FileHash -Algorithm SHA256 "windows\$_").Hash.ToLower())  $_" } |
        Set-Content -Encoding ascii build\hooks.sha256
    $data += "--add-data", "build\hooks.sha256;."
} else { Write-Warning "no hooks in windows\: this wyzcord.exe won't notice files of another version" }

# --windowed: Discord's shortcuts open this
pyinstaller --noconfirm --onefile --name wyzcord --windowed --icon windows\app.ico `
    --paths core @launcherHidden @data `
    windows\wyzcord.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
