# PRFlow Windows Single-Server Launcher
# Clears any stale process on port 5000 and serves both React UI and Flask API on http://127.0.0.1:5000

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue | ForEach-Object {
    Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
}

Write-Host "Starting PRFlow on http://127.0.0.1:5000 ..." -ForegroundColor Cyan
Start-Process "http://127.0.0.1:5000"
& "$Root\.venv\Scripts\python.exe" -m backend.run
