[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$FrontendDir = Join-Path $RepoRoot "src\frontend"

if (-not (Test-Path (Join-Path $FrontendDir "package.json"))) {
    throw "未找到前端目录：$FrontendDir"
}

if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "node_modules 不存在，先执行 npm install ..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        npm install
        if ($LASTEXITCODE -ne 0) {
            throw "npm install 执行失败"
        }
    }
    finally {
        Pop-Location
    }
}

Set-Location -LiteralPath $FrontendDir
& npm run dev -- --host 0.0.0.0
