$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Mavix pre-push verification..."

& python "tools\verify_release.py"
if ($LASTEXITCODE -ne 0) {
    Write-Host "VERIFY FAILED: build inputs out of sync."
    exit $LASTEXITCODE
}

$env:QT_QPA_PLATFORM = "offscreen"
$tests = @(
    "test_build_readiness.py",
    "test_ms_auth.py",
    "smoke_test.py",
    "test_ui_offscreen.py",
    "test_new_features.py",
    "test_profiles_mods.py",
    "test_mcvoice_handshake.py"
)

foreach ($test in $tests) {
    if (-not (Test-Path $test)) {
        Write-Host "MISSING TEST: $test"
        exit 1
    }
    Write-Host "Running $test"
    & python $test
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED TEST: $test"
        exit $LASTEXITCODE
    }
}

Write-Host "VERIFY OK: sync checks and all tests passed."
