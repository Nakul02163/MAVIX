$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
Write-Host "Using Python: $py"

& $py -m pip install --upgrade -r requirements.txt pyinstaller

$iconPath = Join-Path $PSScriptRoot "assets\icon.ico"
if (-not (Test-Path $iconPath)) {
    throw "Missing $iconPath - commit assets/icon.ico to the repository."
}
# A valid Windows icon must contain several sizes (16/24/32/48/64/128/256).
$iconBytes = [System.IO.File]::ReadAllBytes($iconPath)
if ($iconBytes.Length -lt 6) {
    throw "$iconPath is not a valid ICO file."
}
$iconCount = [BitConverter]::ToUInt16($iconBytes, 4)
if ($iconCount -lt 5) {
    throw "$iconPath has only $iconCount image(s); expected a multi-size icon."
}
Write-Host "Icon OK: $iconPath ($iconCount sizes)"

if (-not (Test-Path "version_info_mavix.txt")) {
    throw "Missing version_info_mavix.txt"
}

& $py -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name Mavix `
    --icon=assets\icon.ico `
    --version-file=version_info_mavix.txt `
    --add-data "assets\icon.ico;assets" `
    --add-data "assets\icon.png;assets" `
    --add-data "static;static" `
    main.py

$exePath = "dist\Mavix\Mavix.exe"
if (-not (Test-Path $exePath)) {
    throw "PyInstaller did not produce $exePath"
}

$batContent = @'
@echo off
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -Path '%~dp0' -Recurse | Unblock-File -ErrorAction SilentlyContinue"
start "" "%~dp0Mavix.exe" %*
'@
Set-Content -Path "dist\Mavix\Launch_Mavix.bat" -Value $batContent -Encoding ASCII

$zipPath = "dist\Mavix-Win64.zip"
if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
Compress-Archive -Path "dist\Mavix\*" -DestinationPath $zipPath -CompressionLevel Optimal

$exeHash = (Get-FileHash $exePath -Algorithm SHA256).Hash.ToLower()
$zipHash = (Get-FileHash $zipPath -Algorithm SHA256).Hash.ToLower()
@(
    "$exeHash  Mavix/Mavix.exe"
    "$zipHash  Mavix-Win64.zip"
) | Set-Content -Path "dist\SHA256SUMS.txt" -Encoding UTF8

Write-Host "Built: dist\Mavix\Mavix.exe"
Write-Host "Launcher script: dist\Mavix\Launch_Mavix.bat"
Write-Host "Packaged: $zipPath"
Write-Host "Checksums: dist\SHA256SUMS.txt"
