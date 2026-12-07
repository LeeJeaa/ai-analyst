[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "未找到后端虚拟环境：$PythonExe"
}

Set-Location -LiteralPath $RepoRoot

# Prefer process env defaults so we do not need to hardcode secrets in .env.
if ([string]::IsNullOrWhiteSpace($env:POSTGRES_PASSWORD)) {
    $env:POSTGRES_PASSWORD = "postgres123"
}
if ([string]::IsNullOrWhiteSpace($env:NEO4J_PASSWORD)) {
    $env:NEO4J_PASSWORD = "neo4j12345"
}
if ([string]::IsNullOrWhiteSpace($env:POSTGRES_USER)) {
    $env:POSTGRES_USER = "postgres"
}
if ([string]::IsNullOrWhiteSpace($env:POSTGRES_DB)) {
    $env:POSTGRES_DB = "new_energy_analyst"
}
if ([string]::IsNullOrWhiteSpace($env:NEO4J_USER)) {
    $env:NEO4J_USER = "neo4j"
}

& $PythonExe -m uvicorn src.backend.main:app --host 0.0.0.0 --port 8000 --reload
