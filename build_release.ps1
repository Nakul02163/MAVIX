$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
Write-Host "Using Python: $py"

& $py -m pip install --upgrade -r requirements.txt pyinstaller

if (-not (Test-Path "assets\icon.ico")) {
    throw "Missing assets\icon.ico"
}
if (-not (Test-Path "version_info_minilauncher.txt")) {
    throw "Missing version_info_minilauncher.txt"
}

& $py -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name MiniLauncher `
    --icon=assets\icon.ico `
    --version-file=version_info_minilauncher.txt `
    --add-data "assets;assets" `
    --add-data "static;static" `
    main.py

$batContent = @'
@echo off
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -Path '%~dp0' -Recurse | Unblock-File -ErrorAction SilentlyContinue"
start "" "%~dp0MiniLauncher.exe" %*
'@
Set-Content -Path "dist\MiniLauncher\Launch_MiniLauncher.bat" -Value $batContent -Encoding ASCII

$zipPath = "dist\MiniLauncher-Win64.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Compress-Archive -Path "dist\MiniLauncher\*" -DestinationPath $zipPath -CompressionLevel Optimal

$exeHash = (Get-FileHash "dist\MiniLauncher\MiniLauncher.exe" -Algorithm SHA256).Hash.ToLower()
$zipHash = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLower()
@(
    "$exeHash  MiniLauncher/MiniLauncher.exe"
    "$zipHash  MiniLauncher-Win64.zip"
) | Set-Content -Path "dist\SHA256SUMS.txt" -Encoding UTF8

Write-Host "Built: dist\MiniLauncher\MiniLauncher.exe"
Write-Host "Launcher script: dist\MiniLauncher\Launch_MiniLauncher.bat"
Write-Host "Packaged: $zipPath"
Write-Host "Checksums: dist\SHA256SUMS.txt"
