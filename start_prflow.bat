@echo off
cd /d "%~dp0"
echo Clearing any previous server on port 5000...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 5000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
echo Starting PRFlow on http://127.0.0.1:5000 ...
start "" http://127.0.0.1:5000
".\.venv\Scripts\python.exe" -m backend.run
pause
