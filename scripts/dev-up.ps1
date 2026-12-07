[CmdletBinding()]
param(
    [switch]$PullModel
)

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$ComposeFile = Join-Path $RepoRoot "docker-compose.yml"
$RuntimeDir = Join-Path $RepoRoot ".codex-runtime"
$BackendPidFile = Join-Path $RuntimeDir "backend.pid"
$FrontendPidFile = Join-Path $RuntimeDir "frontend.pid"
$BackendScript = Join-Path $RepoRoot "scripts\run-backend.ps1"
$FrontendScript = Join-Path $RepoRoot "scripts\run-frontend.ps1"
$BackendHealthUrl = "http://127.0.0.1:8000/health"
$FrontendUrl = "http://127.0.0.1:5173"
$OllamaTagsUrl = "http://127.0.0.1:11434/api/tags"
$OllamaPullUrl = "http://127.0.0.1:11434/api/pull"
$RootEnvPath = Join-Path $RepoRoot ".env"
$KnownConflictingContainers = @(
    "new-energy-chromadb"
)

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Missing command: $Name"
    }
}

function Stop-TrackedProcess([string]$PidFile) {
    if (-not (Test-Path $PidFile)) {
        return
    }

    $PidText = Get-Content -LiteralPath $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($PidText -match '^\d+$') {
        try {
            Stop-Process -Id ([int]$PidText) -Force -ErrorAction Stop
        }
        catch {
        }
    }

    Remove-Item -LiteralPath $PidFile -Force -ErrorAction SilentlyContinue
}

function Wait-HttpReady(
    [string]$Uri,
    [string]$Label,
    [int]$TimeoutSeconds = 60
) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        try {
            Invoke-WebRequest -UseBasicParsing -Uri $Uri -TimeoutSec 5 | Out-Null
            return
        }
        catch {
            Start-Sleep -Seconds 2
        }
    }

    throw "$Label did not become ready: $Uri"
}

function Stop-KnownConflictingContainers {
    $runningNames = @()
    try {
        $runningNames = @(docker ps --format "{{.Names}}" 2>$null)
    }
    catch {
        return
    }

    foreach ($containerName in $KnownConflictingContainers) {
        if ($runningNames -contains $containerName) {
            Write-Host "Stopping conflicting container $containerName..." -ForegroundColor Yellow
            docker stop $containerName | Out-Null
        }
    }
}

function Get-InstalledOllamaModelNames {
    try {
        $payload = Invoke-RestMethod -Uri $OllamaTagsUrl -TimeoutSec 10
    }
    catch {
        return @()
    }

    if (-not $payload -or -not $payload.models) {
        return @()
    }

    return @($payload.models | ForEach-Object { "$($_.name)".Trim() } | Where-Object { $_ })
}

function Get-EnvFileValue([string]$Key) {
    if (-not (Test-Path -LiteralPath $RootEnvPath)) {
        return $null
    }

    $line = Get-Content -LiteralPath $RootEnvPath |
        Where-Object { $_ -match ("^\s*" + [regex]::Escape($Key) + "=") } |
        Select-Object -First 1

    if (-not $line) {
        return $null
    }

    return (($line -split "=", 2)[1]).Trim()
}

function Get-RequiredOllamaModels {
    $models = New-Object System.Collections.Generic.List[string]
    $candidates = @(
        $env:OLLAMA_MODEL,
        (Get-EnvFileValue "OLLAMA_MODEL"),
        "qwen2.5:7b",
        $env:OLLAMA_EMBEDDING_MODEL,
        (Get-EnvFileValue "OLLAMA_EMBEDDING_MODEL"),
        "bge-large:latest"
    )

    foreach ($candidate in $candidates) {
        if ([string]::IsNullOrWhiteSpace($candidate)) {
            continue
        }

        $normalized = $candidate.Trim()
        if (-not $models.Contains($normalized)) {
            $models.Add($normalized)
        }
    }

    return @($models)
}

function Ensure-OllamaModel([string]$ModelName) {
    Wait-HttpReady -Uri $OllamaTagsUrl -Label "Ollama" -TimeoutSeconds 90

    $installedNames = Get-InstalledOllamaModelNames
    if ($installedNames -contains $ModelName) {
        Write-Host "Ollama model already present: $ModelName" -ForegroundColor Green
        return
    }

    Write-Host "Pulling missing Ollama model $ModelName. This may take a while..." -ForegroundColor Yellow
    $body = @{
        name = $ModelName
        stream = $false
    } | ConvertTo-Json

    Invoke-RestMethod `
        -Method Post `
        -Uri $OllamaPullUrl `
        -ContentType "application/json" `
        -Body $body `
        -TimeoutSec 3600 | Out-Null

    $installedNames = Get-InstalledOllamaModelNames
    if ($installedNames -notcontains $ModelName) {
        throw "Ollama model pull did not complete successfully: $ModelName"
    }
}

Assert-Command "docker"
Assert-Command "powershell"
Assert-Command "npm"

if (-not (Test-Path $ComposeFile)) {
    throw "Missing docker-compose file: $ComposeFile"
}

New-Item -ItemType Directory -Path $RuntimeDir -Force | Out-Null

Write-Step "Check Docker status"
docker info | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker is not running. Please start Docker Desktop first."
}

Write-Step "Stop known conflicting containers"
Stop-KnownConflictingContainers

Write-Step "Start Docker services"
Push-Location $RepoRoot
try {
    docker compose -f $ComposeFile up -d --wait
    if ($LASTEXITCODE -ne 0) {
        Write-Host "docker compose --wait is unavailable. Falling back to plain startup and waiting 10 seconds..." -ForegroundColor Yellow
        docker compose -f $ComposeFile up -d
        if ($LASTEXITCODE -ne 0) {
            throw "docker compose startup failed"
        }
        Start-Sleep -Seconds 10
    }
}
finally {
    Pop-Location
}

if ($PullModel) {
    Write-Step "Check Ollama models"
    $RequiredModels = Get-RequiredOllamaModels
    foreach ($ModelName in $RequiredModels) {
        Ensure-OllamaModel -ModelName $ModelName
    }
}

Write-Step "Clean previous tracked processes"
Stop-TrackedProcess $BackendPidFile
Stop-TrackedProcess $FrontendPidFile

Write-Step "Start backend"
$BackendProcess = Start-Process `
    -FilePath "powershell.exe" `
    -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $BackendScript) `
    -WorkingDirectory $RepoRoot `
    -WindowStyle Hidden `
    -PassThru
$BackendProcess.Id | Set-Content -LiteralPath $BackendPidFile -Encoding ascii
Wait-HttpReady -Uri $BackendHealthUrl -Label "Backend" -TimeoutSeconds 60

Write-Step "Start frontend"
$FrontendProcess = Start-Process `
    -FilePath "powershell.exe" `
    -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $FrontendScript) `
    -WorkingDirectory $RepoRoot `
    -WindowStyle Hidden `
    -PassThru
$FrontendProcess.Id | Set-Content -LiteralPath $FrontendPidFile -Encoding ascii
Wait-HttpReady -Uri $FrontendUrl -Label "Frontend" -TimeoutSeconds 60

Write-Step "Startup complete"
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Green
Write-Host "Backend: http://localhost:8000" -ForegroundColor Green
Write-Host "Docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Ollama: http://localhost:11434" -ForegroundColor Green
if ($PullModel) {
    Write-Host ("Ollama models ready: " + ((Get-RequiredOllamaModels) -join ", ")) -ForegroundColor Green
}
Write-Host ""
Write-Host "Stop all: powershell -ExecutionPolicy Bypass -File .\scripts\dev-down.ps1" -ForegroundColor Yellow
