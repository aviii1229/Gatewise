param([Parameter(Mandatory=$true)][string]$Installer)
# Use only on a clean, disposable Windows x64 runner.
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:LOCALAPPDATA 'Programs\Gatewise'
if (Test-Path $root) { throw 'Use a clean Windows test account.' }
$setup = Start-Process -FilePath $Installer -ArgumentList '/S' -Wait -PassThru
if ($setup.ExitCode -ne 0) { throw 'Setup failed' }
Set-Location $root
& .\runtime\python.exe check.py
if ($LASTEXITCODE -ne 0) { throw 'Runtime smoke test failed' }
$worker = Start-Process .\runtime\pythonw.exe -ArgumentList 'desktop.py background' -PassThru
try {
    for ($i = 0; $i -lt 45; $i++) {
        try {
            $result = Invoke-RestMethod 'http://127.0.0.1:8765/api/state' -TimeoutSec 2
            if ($result.demo -and $result.people.Count -eq 19) { break }
        } catch { Start-Sleep -Seconds 1 }
    }
    if ($i -eq 45) { throw 'Demo server failed' }
} finally {
    & .\runtime\python.exe desktop.py stop
    if (!$worker.WaitForExit(30000)) { throw 'Shutdown failed' }
}
