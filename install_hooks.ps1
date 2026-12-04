$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

git config core.hooksPath .githooks
Write-Host "Mavix pre-push hook installed (.githooks/pre-push)."
Write-Host "Run 'powershell -File verify.ps1' any time for a local check."
