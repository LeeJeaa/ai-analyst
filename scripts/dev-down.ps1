[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$ComposeFile = Join-Path $RepoRoot "docker-compose.yml"
$RuntimeDir = Join-Path $RepoRoot ".codex-runtime"
$BackendPidFile = Join-Path $RuntimeDir "backend.pid"
$FrontendPidFile = Join-Path $RuntimeDir "frontend.pid"

function Stop-TrackedProcess([string]$PidFile, [string]$Name) {
    if (-not (Test-Path $PidFile)) {
        return
    }

    $PidText = (Get-Content -LiteralPath $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($PidText -match '^\d+$') {
        try {
            Stop-Process -Id ([int]$PidText) -Force -ErrorAction Stop
            Write-Host "$Name 已停止 (PID=$PidText)" -ForegroundColor Green
        }
        catch {
            Write-Host "$Name 进程已不存在 (PID=$PidText)" -ForegroundColor Yellow
        }
    }

    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

Stop-TrackedProcess $BackendPidFile "后端"
Stop-TrackedProcess $FrontendPidFile "前端"

if (Test-Path $ComposeFile) {
    Push-Location $RepoRoot
    try {
        docker compose -f $ComposeFile down
    }
    finally {
        Pop-Location
    }
}
