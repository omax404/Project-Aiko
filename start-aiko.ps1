# One-click launcher for Project Aiko v3 (Backend + Live2D/CRT Web UI)
# Usage: .\start-aiko.ps1
param(
    [int]$BackendPort = 8000
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

# Clean up any stale listener on the backend port
$existing = netstat -ano | Select-String ":$BackendPort\s+.*LISTENING" | Select-Object -First 1
if ($existing) {
    $oldPid = ($existing -split '\s+')[-1]
    Write-Host "[Aiko] Stopping stale process PID $oldPid on port $BackendPort..."
    taskkill /PID $oldPid /F | Out-Null
}

Write-Host "[Aiko] Starting v3 backend on http://127.0.0.1:$BackendPort ..."
$backendDir = Join-Path $RepoRoot "backend"
$pythonExe = Join-Path $backendDir ".venv\Scripts\python.exe"
Start-Process -FilePath $pythonExe -ArgumentList "-m", "aiko_hub", "--port", "$BackendPort", "--data-dir", "..\data" -WorkingDirectory $backendDir -NoNewWindow

Write-Host "[Aiko] Starting Live2D / CRT UI on http://127.0.0.1:1422/ ..."
$appDir = Join-Path $RepoRoot "aiko-app"
Push-Location $appDir
try {
    npm run dev
} finally {
    Pop-Location
}
