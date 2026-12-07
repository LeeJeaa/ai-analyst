[CmdletBinding()]
param(
    [string]$OutputRoot,
    [string]$BundleName,
    [switch]$SkipData,
    [switch]$NoArchive
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$OutputRoot = if ($OutputRoot) { $OutputRoot } else { Join-Path $RepoRoot "bundle" }
$BundleName = if ($BundleName) { $BundleName } else { "new-energy-ai-analyst-lite-" + (Get-Date -Format "yyyyMMdd-HHmmss") }
$BundleRoot = Join-Path $OutputRoot $BundleName
$AppRoot = Join-Path $BundleRoot "app"

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Missing command: $Name"
    }
}

function Invoke-Robocopy {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Source,
        [Parameter(Mandatory = $true)]
        [string]$Destination,
        [string[]]$ExtraArgs = @()
    )

    New-Item -ItemType Directory -Path $Destination -Force | Out-Null
    $args = @(
        $Source,
        $Destination,
        "/E",
        "/COPY:DAT",
        "/DCOPY:DAT",
        "/R:1",
        "/W:1",
        "/NFL",
        "/NDL",
        "/NP",
        "/NJH",
        "/NJS"
    ) + $ExtraArgs

    & robocopy @args | Out-Null
    if ($LASTEXITCODE -gt 7) {
        throw "robocopy failed for $Source -> $Destination (exit code $LASTEXITCODE)"
    }
}

function New-TextFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,
        [Parameter(Mandatory = $true)]
        [string]$Content
    )

    $parent = Split-Path -Parent $Path
    if ($parent) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Set-Content -LiteralPath $Path -Value $Content -Encoding utf8
}

function New-CmdFile {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Path,
        [Parameter(Mandatory = $true)]
        [string]$Content
    )

    $parent = Split-Path -Parent $Path
    if ($parent) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Set-Content -LiteralPath $Path -Value $Content -Encoding ascii
}

Assert-Command "robocopy"

if (Test-Path -LiteralPath $BundleRoot) {
    throw "Bundle output already exists: $BundleRoot"
}

Write-Step "Copy lightweight project files"
$excludeDirs = @(
    ".git",
    ".venv",
    ".venv-check",
    ".docker-data",
    ".codex-runtime",
    "bundle",
    "logs",
    "remove",
    "src\frontend\node_modules",
    "src\frontend\dist",
    "src\frontend\build"
)
if ($SkipData) {
    $excludeDirs += "data"
}

$excludeDirNames = @("__pycache__", ".pytest_cache", "node_modules")
$excludeFiles = @(
    ".env",
    ".env.local",
    "*.pyc",
    "*.pyo",
    "*.log",
    "*.tmp",
    "*.temp"
)

$excludeArgs = @()
foreach ($relativeDir in $excludeDirs) {
    $excludeArgs += "/XD"
    $excludeArgs += (Join-Path $RepoRoot $relativeDir)
}
foreach ($dirName in $excludeDirNames) {
    $excludeArgs += "/XD"
    $excludeArgs += $dirName
}
foreach ($filePattern in $excludeFiles) {
    $excludeArgs += "/XF"
    $excludeArgs += $filePattern
}

Invoke-Robocopy -Source $RepoRoot -Destination $AppRoot -ExtraArgs $excludeArgs

$startScript = @'
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$BundleRoot = $PSScriptRoot
$AppRoot = Join-Path $BundleRoot "app"
$StartCmd = Join-Path $AppRoot "start-dev.cmd"

if (-not (Test-Path -LiteralPath $StartCmd)) {
    throw "Missing start script: $StartCmd"
}

Set-Location -LiteralPath $AppRoot
& $StartCmd
if ($LASTEXITCODE -ne 0) {
    throw "Project startup failed with exit code $LASTEXITCODE"
}
'@

$stopScript = @'
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$BundleRoot = $PSScriptRoot
$StopCmd = Join-Path $BundleRoot "app\stop-dev.cmd"

if (-not (Test-Path -LiteralPath $StopCmd)) {
    throw "Missing stop script: $StopCmd"
}

Set-Location -LiteralPath (Join-Path $BundleRoot "app")
& $StopCmd
'@

New-TextFile -Path (Join-Path $BundleRoot "Start-Project.ps1") -Content $startScript
New-CmdFile -Path (Join-Path $BundleRoot "Start-Project.cmd") -Content '@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0Start-Project.ps1"
exit /b %ERRORLEVEL%
'
New-TextFile -Path (Join-Path $BundleRoot "Stop-Project.ps1") -Content $stopScript
New-CmdFile -Path (Join-Path $BundleRoot "Stop-Project.cmd") -Content '@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0Stop-Project.ps1"
exit /b %ERRORLEVEL%
'

$readme = @"
# Lite source package

This package does not include Docker images, Docker runtime data, Python .venv, frontend node_modules, or local .env files.

The receiver needs:
- Windows
- Docker Desktop running
- Python 3
- Node.js / npm
- Network access to PyPI, npm registry, Docker Hub, and Ollama model downloads

How to start:
1. Extract to a short path, for example D:\new-energy-ai-analyst
2. Start Docker Desktop
3. Double-click Start-Project.cmd

The first startup will create local environment files, create a Python virtual environment, install dependencies, pull Docker images, start services, and check/pull Ollama models.

Use the full package only when you need offline startup. The full package is much larger than 200MB.
"@
New-TextFile -Path (Join-Path $BundleRoot "README-LITE.md") -Content $readme

if (-not $NoArchive) {
    Write-Step "Create ZIP archive"
    $archivePath = "$BundleRoot.zip"
    if (Test-Path -LiteralPath $archivePath) {
        Remove-Item -LiteralPath $archivePath -Force
    }
    Compress-Archive -LiteralPath $BundleRoot -DestinationPath $archivePath -CompressionLevel Optimal
}

Write-Step "Lite bundle complete"
Write-Host "Bundle directory: $BundleRoot" -ForegroundColor Green
if (-not $NoArchive) {
    Write-Host "Archive: $BundleRoot.zip" -ForegroundColor Green
}
