[CmdletBinding()]
param(
    [string]$OutputRoot,
    [string]$BundleName,
    [switch]$CreateArchive,
    [switch]$SkipDockerImageExport
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$OutputRoot = if ($OutputRoot) { $OutputRoot } else { Join-Path $RepoRoot "bundle" }
$BundleName = if ($BundleName) { $BundleName } else { "new-energy-ai-analyst-bundle-" + (Get-Date -Format "yyyyMMdd-HHmmss") }
$BundleRoot = Join-Path $OutputRoot $BundleName
$AppRoot = Join-Path $BundleRoot "app"
$DockerImageArchive = Join-Path $BundleRoot "docker-images.tar"
$ProjectContainers = @(
    "new-energy-ollama",
    "new-energy-postgres",
    "new-energy-neo4j",
    "new-energy-chromadb"
)
$DockerImages = @(
    "ollama/ollama:latest",
    "pgvector/pgvector:pg16",
    "neo4j:5.15-community",
    "chromadb/chroma:0.5.18"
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

function Get-PreferredExistingPath {
    param(
        [Parameter(Mandatory = $true)]
        [string[]]$Candidates
    )

    foreach ($candidate in $Candidates) {
        if ([string]::IsNullOrWhiteSpace($candidate)) {
            continue
        }

        if (Test-Path -LiteralPath $candidate) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    return $null
}

function Get-RunningProjectContainers {
    try {
        return @(
            docker ps --format "{{.Names}}" 2>$null |
                Where-Object { $ProjectContainers -contains $_ }
        )
    }
    catch {
        return @()
    }
}

function Stop-Containers {
    param([string[]]$Names)

    if (-not $Names -or $Names.Count -eq 0) {
        return
    }

    Write-Host ("Stopping containers: " + ($Names -join ", ")) -ForegroundColor Yellow
    docker stop $Names | Out-Null
}

function Start-Containers {
    param([string[]]$Names)

    if (-not $Names -or $Names.Count -eq 0) {
        return
    }

    Write-Host ("Starting containers: " + ($Names -join ", ")) -ForegroundColor Yellow
    docker start $Names | Out-Null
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
Assert-Command "docker"

if (Test-Path -LiteralPath $BundleRoot) {
    throw "Bundle output already exists: $BundleRoot"
}

$runtimeSources = [ordered]@{
    ollama = Get-PreferredExistingPath @(
        "E:\ollama_models",
        (Join-Path $RepoRoot ".docker-data\ollama")
    )
    postgres = Get-PreferredExistingPath @(
        "E:\new-energy-data\postgres",
        (Join-Path $RepoRoot ".docker-data\postgres")
    )
    neo4jData = Get-PreferredExistingPath @(
        "E:\new-energy-data\neo4j\data",
        (Join-Path $RepoRoot ".docker-data\neo4j\data")
    )
    neo4jLogs = Get-PreferredExistingPath @(
        "E:\new-energy-data\neo4j\logs",
        (Join-Path $RepoRoot ".docker-data\neo4j\logs")
    )
    neo4jPlugins = Get-PreferredExistingPath @(
        (Join-Path $RepoRoot ".docker-data\neo4j\plugins")
    )
    chromadb = Get-PreferredExistingPath @(
        "E:\new-energy-data\chromadb",
        (Join-Path $RepoRoot ".docker-data\chromadb")
    )
}

foreach ($entry in $runtimeSources.GetEnumerator()) {
    if ($entry.Key -eq "neo4jPlugins") {
        continue
    }

    if (-not $entry.Value) {
        throw "Missing runtime source for $($entry.Key)"
    }
}

$runningContainers = Get-RunningProjectContainers

Write-Step "Create bundle directories"
New-Item -ItemType Directory -Path $BundleRoot -Force | Out-Null
New-Item -ItemType Directory -Path $AppRoot -Force | Out-Null

Write-Step "Copy repository files"
$repoExcludeDirs = @(
    ".git",
    ".venv",
    ".venv-check",
    ".docker-data",
    ".codex-runtime",
    "bundle",
    "logs",
    "remove",
    "src\frontend\node_modules"
)
$repoExcludeDirNames = @(
    "__pycache__",
    ".pytest_cache"
)
$repoExcludeArgs = @()
foreach ($relativeDir in $repoExcludeDirs) {
    $repoExcludeArgs += "/XD"
    $repoExcludeArgs += (Join-Path $RepoRoot $relativeDir)
}
foreach ($dirName in $repoExcludeDirNames) {
    $repoExcludeArgs += "/XD"
    $repoExcludeArgs += $dirName
}
Invoke-Robocopy -Source $RepoRoot -Destination $AppRoot -ExtraArgs $repoExcludeArgs
Get-ChildItem -LiteralPath $AppRoot -Recurse -Directory -Filter "__pycache__" |
    Remove-Item -Recurse -Force

Write-Step "Sync Docker runtime data"
Invoke-Robocopy -Source $runtimeSources.ollama -Destination (Join-Path $AppRoot ".docker-data\ollama")
Invoke-Robocopy -Source $runtimeSources.postgres -Destination (Join-Path $AppRoot ".docker-data\postgres")
Invoke-Robocopy -Source $runtimeSources.neo4jData -Destination (Join-Path $AppRoot ".docker-data\neo4j\data")
Invoke-Robocopy -Source $runtimeSources.neo4jLogs -Destination (Join-Path $AppRoot ".docker-data\neo4j\logs")

$neo4jPluginsDestination = Join-Path $AppRoot ".docker-data\neo4j\plugins"
if ($runtimeSources.neo4jPlugins) {
    Invoke-Robocopy -Source $runtimeSources.neo4jPlugins -Destination $neo4jPluginsDestination
}
else {
    New-Item -ItemType Directory -Path $neo4jPluginsDestination -Force | Out-Null
}

Invoke-Robocopy -Source $runtimeSources.chromadb -Destination (Join-Path $AppRoot ".docker-data\chromadb")

if ($runningContainers.Count -gt 0) {
    Write-Step "Pause running project containers for a consistent snapshot"
    Stop-Containers -Names $runningContainers
    try {
        Write-Step "Refresh Docker runtime data after shutdown"
        Invoke-Robocopy -Source $runtimeSources.ollama -Destination (Join-Path $AppRoot ".docker-data\ollama")
        Invoke-Robocopy -Source $runtimeSources.postgres -Destination (Join-Path $AppRoot ".docker-data\postgres")
        Invoke-Robocopy -Source $runtimeSources.neo4jData -Destination (Join-Path $AppRoot ".docker-data\neo4j\data")
        Invoke-Robocopy -Source $runtimeSources.neo4jLogs -Destination (Join-Path $AppRoot ".docker-data\neo4j\logs")
        Invoke-Robocopy -Source $runtimeSources.chromadb -Destination (Join-Path $AppRoot ".docker-data\chromadb")
    }
    finally {
        Write-Step "Restart previously running project containers"
        Start-Containers -Names $runningContainers
    }
}

if (-not $SkipDockerImageExport) {
    Write-Step "Export Docker images"
    docker save -o $DockerImageArchive $DockerImages
}

$startScript = @'
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$BundleRoot = $PSScriptRoot
$AppRoot = Join-Path $BundleRoot "app"
$DockerArchive = Join-Path $BundleRoot "docker-images.tar"
$RequiredImages = @(
    "ollama/ollama:latest",
    "pgvector/pgvector:pg16",
    "neo4j:5.15-community",
    "chromadb/chroma:0.5.18"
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

function Test-DockerImage([string]$Image) {
    docker image inspect $Image *> $null
    return ($LASTEXITCODE -eq 0)
}

Assert-Command "docker"

if (-not (Test-Path -LiteralPath $AppRoot)) {
    throw "Missing app directory: $AppRoot"
}

Write-Step "Check Docker status"
docker info | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker is not running. Please start Docker Desktop first."
}

$missingImages = @($RequiredImages | Where-Object { -not (Test-DockerImage $_) })
if ($missingImages.Count -gt 0) {
    if (-not (Test-Path -LiteralPath $DockerArchive)) {
        throw "Missing docker image archive: $DockerArchive"
    }

    Write-Step "Import Docker images"
    docker load -i $DockerArchive
}

Write-Step "Start project"
Set-Location -LiteralPath $AppRoot
& (Join-Path $AppRoot "start-dev.cmd")
if ($LASTEXITCODE -ne 0) {
    throw "Project startup failed with exit code $LASTEXITCODE"
}

Write-Step "Project ready"
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Green
Write-Host "Backend docs: http://localhost:8000/docs" -ForegroundColor Green
Write-Host "Ollama: http://localhost:11434" -ForegroundColor Green
Write-Host "Stop: double-click Stop-Project.cmd" -ForegroundColor Yellow
'@
New-TextFile -Path (Join-Path $BundleRoot "Start-Project.ps1") -Content $startScript
New-CmdFile -Path (Join-Path $BundleRoot "Start-Project.cmd") -Content '@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0Start-Project.ps1"
exit /b %ERRORLEVEL%
'

$stopScript = @'
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$BundleRoot = $PSScriptRoot
$AppRoot = Join-Path $BundleRoot "app"
$StopCmd = Join-Path $AppRoot "stop-dev.cmd"

if (-not (Test-Path -LiteralPath $StopCmd)) {
    throw "Missing stop script: $StopCmd"
}

Set-Location -LiteralPath $AppRoot
& $StopCmd
'@
New-TextFile -Path (Join-Path $BundleRoot "Stop-Project.ps1") -Content $stopScript
New-CmdFile -Path (Join-Path $BundleRoot "Stop-Project.cmd") -Content '@echo off
powershell -ExecutionPolicy Bypass -File "%~dp0Stop-Project.ps1"
exit /b %ERRORLEVEL%
'

$restoreContent = @"
# 项目恢复说明

本离线包包含以下内容：
- `app/`：项目源码、数据集、环境变量文件，以及已同步的 `.docker-data`
- `docker-images.tar`：导出的 Docker 镜像，包含 Ollama、PostgreSQL、Neo4j 和 ChromaDB

推荐给接收方的使用方式：

1. 先启动 Docker Desktop。
2. 直接双击根目录下的 `Start-Project.cmd`。
3. 第一次启动会自动检查并导入 `docker-images.tar`，然后安装 Python 和前端依赖，最后拉起项目。
4. 启动时会自动检查 Ollama 所需模型；缺少主模型或 embedding 模型时，会自动补拉。
5. 以后再次启动时，仍然双击 `Start-Project.cmd` 即可。
6. 如果需要停止服务，双击 `Stop-Project.cmd`。

如果需要手动恢复，也可以按下面步骤执行：

```powershell
Set-Location -LiteralPath .\app
docker load -i ..\docker-images.tar
powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap-dev.ps1 -SkipStart
docker compose up -d
powershell -ExecutionPolicy Bypass -File .\scripts\run-backend.ps1
```

如果还需要启动前端，可以继续执行：

```powershell
Set-Location -LiteralPath .\app\src\frontend
npm install
npm run dev
```

补充说明：
- 这个离线包已经包含项目代码、数据集、Docker 运行数据，以及导出的 Docker 镜像。
- 本地 Python 虚拟环境 `.venv`、虚拟环境检查目录 `.venv-check` 和前端 `node_modules` 没有打进包里，所以目标机器上会重新创建本机可用的依赖环境。
- Ollama 会自动检查 `.env` 中配置的 `OLLAMA_MODEL` 和 `OLLAMA_EMBEDDING_MODEL`；如果没有配置，则默认检查 `qwen2.5:7b` 和 `bge-large:latest`。
- 如果只需要恢复后端与数据库服务，可以不启动前端。
"@
New-TextFile -Path (Join-Path $BundleRoot "RESTORE.md") -Content $restoreContent
New-TextFile -Path (Join-Path $BundleRoot "使用说明.md") -Content $restoreContent

$manifest = [ordered]@{
    bundleName = $BundleName
    createdAt = (Get-Date).ToString("s")
    repoRoot = $RepoRoot
    outputRoot = $BundleRoot
    appRoot = $AppRoot
    dockerImages = $DockerImages
    runtimeSources = $runtimeSources
    runningContainersWhenPackaged = $runningContainers
    dockerImageArchive = if ($SkipDockerImageExport) { $null } else { $DockerImageArchive }
}
$manifestJson = $manifest | ConvertTo-Json -Depth 5
New-TextFile -Path (Join-Path $BundleRoot "PACKAGE-MANIFEST.json") -Content $manifestJson

if ($CreateArchive) {
    Write-Step "Create TAR archive"
    $archivePath = "$BundleRoot.tar"
    if (Test-Path -LiteralPath $archivePath) {
        Remove-Item -LiteralPath $archivePath -Force
    }

    Push-Location $OutputRoot
    try {
        tar -cf $archivePath $BundleName
    }
    finally {
        Pop-Location
    }
}

Write-Step "Bundle complete"
Write-Host "Bundle directory: $BundleRoot" -ForegroundColor Green
if ((-not $SkipDockerImageExport) -and (Test-Path -LiteralPath $DockerImageArchive)) {
    Write-Host "Docker image archive: $DockerImageArchive" -ForegroundColor Green
}

