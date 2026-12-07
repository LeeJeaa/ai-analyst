[CmdletBinding()]
param(
    [switch]$PullModel,
    [switch]$SkipStart
)

$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$RootEnvExample = Join-Path $RepoRoot ".env.example"
$RootEnv = Join-Path $RepoRoot ".env"
$FrontendEnvExample = Join-Path $RepoRoot "src\frontend\.env.example"
$FrontendEnvLocal = Join-Path $RepoRoot "src\frontend\.env.local"
$ProjectVenvDir = Join-Path $RepoRoot ".venv"
$VenvDir = $ProjectVenvDir
if ($RepoRoot.Length -gt 90) {
    $sha1 = [System.Security.Cryptography.SHA1]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($RepoRoot.ToLowerInvariant())
        $hash = [BitConverter]::ToString($sha1.ComputeHash($bytes)).Replace("-", "").Substring(0, 12).ToLowerInvariant()
    }
    finally {
        $sha1.Dispose()
    }

    $VenvDir = Join-Path $env:LOCALAPPDATA "new-energy-ai-analyst\venvs\$hash"
}
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$RequirementsFile = Join-Path $RepoRoot "requirements.txt"
$FrontendDir = Join-Path $RepoRoot "src\frontend"
$DevUpScript = Join-Path $RepoRoot "scripts\dev-up.ps1"

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Missing command: $Name"
    }
}

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,
        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$Arguments
    )

    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $FilePath $($Arguments -join ' ')"
    }
}

function Set-EnvValueIfPlaceholder([string]$Path, [string]$Key, [string]$Value, [string[]]$PlaceholderPatterns) {
    $content = Get-Content -LiteralPath $Path -Raw
    $pattern = "(?m)^" + [regex]::Escape($Key) + "=(.*)$"
    $match = [regex]::Match($content, $pattern)

    if (-not $match.Success) {
        $content = $content.TrimEnd() + [Environment]::NewLine + "$Key=$Value" + [Environment]::NewLine
        Set-Content -LiteralPath $Path -Value $content -Encoding utf8
        return
    }

    $currentValue = $match.Groups[1].Value.Trim()
    $shouldReplace = [string]::IsNullOrWhiteSpace($currentValue)

    if (-not $shouldReplace) {
        foreach ($placeholder in $PlaceholderPatterns) {
            if ($currentValue -match $placeholder) {
                $shouldReplace = $true
                break
            }
        }
    }

    if ($shouldReplace) {
        $replacement = "$Key=$Value"
        $content = $content -replace $pattern, $replacement
        Set-Content -LiteralPath $Path -Value $content -Encoding utf8
    }
}

function Copy-IfMissing([string]$Source, [string]$Target) {
    if (-not (Test-Path $Target)) {
        Copy-Item -LiteralPath $Source -Destination $Target
    }
}

function Test-VenvPip {
    if (-not (Test-Path $VenvPython)) {
        return $false
    }

    & $VenvPython -m pip --version | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Invoke-PythonCommand {
    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$PythonCommand,
        [Parameter(ValueFromRemainingArguments = $true)]
        [string[]]$Arguments
    )

    & $PythonCommand.FilePath @($PythonCommand.Arguments) @Arguments
}

function Test-PythonCommand {
    param(
        [Parameter(Mandatory = $true)]
        [pscustomobject]$PythonCommand
    )

    Invoke-PythonCommand $PythonCommand -c "import sys; print(sys.executable)" | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Get-UsablePythonCommand {
    $candidates = @()

    $pythonCmd = Get-Command "python" -ErrorAction SilentlyContinue
    if ($pythonCmd) {
        $candidates += [pscustomobject]@{
            FilePath = $pythonCmd.Source
            Arguments = @()
            Display = $pythonCmd.Source
        }
    }

    $pyLauncher = Get-Command "py" -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        $candidates += [pscustomobject]@{
            FilePath = $pyLauncher.Source
            Arguments = @("-3")
            Display = "$($pyLauncher.Source) -3"
        }
    }

    foreach ($candidate in $candidates) {
        if (Test-PythonCommand $candidate) {
            return $candidate
        }
    }

    throw "Missing usable Python interpreter. Install Python 3 and make sure either 'python' or 'py -3' can run."
}

function Remove-BrokenVenv {
    $paths = @($ProjectVenvDir, $VenvDir) | Select-Object -Unique
    foreach ($path in $paths) {
        if (-not (Test-Path -LiteralPath $path)) {
            continue
        }

        $resolvedPath = (Resolve-Path -LiteralPath $path).Path
        $resolvedRepo = (Resolve-Path -LiteralPath $RepoRoot).Path
        $resolvedLocalAppData = if ($env:LOCALAPPDATA) { (Resolve-Path -LiteralPath $env:LOCALAPPDATA).Path } else { $null }
        $insideRepo = $resolvedPath.StartsWith($resolvedRepo, [System.StringComparison]::OrdinalIgnoreCase)
        $insideLocalAppData = $resolvedLocalAppData -and $resolvedPath.StartsWith($resolvedLocalAppData, [System.StringComparison]::OrdinalIgnoreCase)
        if (-not ($insideRepo -or $insideLocalAppData)) {
            throw "Refusing to remove virtual environment outside project or LocalAppData: $resolvedPath"
        }

        Write-Host "Existing virtual environment is unusable; rebuilding: $path" -ForegroundColor Yellow
        $item = Get-Item -LiteralPath $path -Force
        if ($item.LinkType -eq "Junction") {
            Remove-Item -LiteralPath $path -Force
        }
        else {
            Remove-Item -LiteralPath $path -Recurse -Force
        }
    }
}

function Ensure-ProjectVenvLink {
    if ($VenvDir -eq $ProjectVenvDir) {
        return
    }

    if (Test-Path -LiteralPath $ProjectVenvDir) {
        return
    }

    New-Item -ItemType Junction -Path $ProjectVenvDir -Target $VenvDir | Out-Null
}

function Repair-VenvPip([pscustomobject]$SourcePython) {
    if (-not (Test-Path $VenvPython)) {
        throw "Python virtual environment was not created: $VenvDir"
    }

    & $VenvPython -m ensurepip --upgrade --default-pip
    if ($LASTEXITCODE -eq 0 -and (Test-VenvPip)) {
        return
    }

    $bundledDir = Invoke-PythonCommand $SourcePython -c "import ensurepip, pathlib; print(pathlib.Path(ensurepip.__file__).parent / '_bundled')"
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($bundledDir)) {
        throw "Unable to locate ensurepip bundled wheels from: $($SourcePython.Display)"
    }

    Invoke-PythonCommand $SourcePython -m pip --python $VenvPython install --no-index --find-links $bundledDir pip setuptools
    if ($LASTEXITCODE -ne 0 -or -not (Test-VenvPip)) {
        throw "Python virtual environment is missing pip and automatic repair failed: $VenvDir"
    }
}

function New-VenvIfMissing {
    if (Test-VenvPip) {
        Ensure-ProjectVenvLink
        return
    }

    $pythonCmd = Get-UsablePythonCommand

    if ((Test-Path -LiteralPath $ProjectVenvDir) -or (Test-Path -LiteralPath $VenvDir)) {
        Remove-BrokenVenv
    }

    Write-Step "Create Python virtual environment"
    Write-Host "Using Python: $($pythonCmd.Display)" -ForegroundColor Green
    if ($VenvDir -ne $ProjectVenvDir) {
        Write-Host "Using short virtual environment path: $VenvDir" -ForegroundColor Green
        New-Item -ItemType Directory -Path (Split-Path -Parent $VenvDir) -Force | Out-Null
    }
    Invoke-PythonCommand $pythonCmd -m venv $VenvDir
    Ensure-ProjectVenvLink
    if (-not (Test-VenvPip)) {
        Repair-VenvPip $pythonCmd
    }
    Ensure-ProjectVenvLink
}

function Install-BackendDependencies {
    Write-Step "Install backend dependencies"
    $previousPipNoIndex = $env:PIP_NO_INDEX
    $env:PIP_NO_INDEX = $null
    try {
        Invoke-Checked $VenvPython -m pip install --upgrade pip
        Invoke-Checked $VenvPython -m pip install -r $RequirementsFile
    }
    finally {
        $env:PIP_NO_INDEX = $previousPipNoIndex
    }
}

function Install-FrontendDependencies {
    Write-Step "Install frontend dependencies"
    Push-Location $FrontendDir
    try {
        npm ci
        if ($LASTEXITCODE -ne 0) {
            Write-Host "npm ci failed, falling back to npm install..." -ForegroundColor Yellow
            npm install
            if ($LASTEXITCODE -ne 0) {
                throw "Frontend dependency install failed"
            }
        }
    }
    finally {
        Pop-Location
    }
}

Assert-Command "npm"
Assert-Command "powershell"

if (-not (Test-Path $RootEnvExample)) {
    throw "Missing file: $RootEnvExample"
}
if (-not (Test-Path $FrontendEnvExample)) {
    throw "Missing file: $FrontendEnvExample"
}
if (-not (Test-Path $RequirementsFile)) {
    throw "Missing file: $RequirementsFile"
}

Write-Step "Prepare environment files"
Copy-IfMissing $RootEnvExample $RootEnv
Copy-IfMissing $FrontendEnvExample $FrontendEnvLocal

# Only replace untouched example placeholders so real user config is preserved.
Set-EnvValueIfPlaceholder $RootEnv "API_KEYS" '["local-user:local-dev-key"]' @("replace-with-user-id", "replace-with-strong-api-key", "^\[\]$")
Set-EnvValueIfPlaceholder $RootEnv "OLLAMA_BASE_URL" "http://127.0.0.1:11434" @("^http://localhost:11434$")
Set-EnvValueIfPlaceholder $RootEnv "POSTGRES_PASSWORD" "postgres123" @("^$", "your_password")
Set-EnvValueIfPlaceholder $RootEnv "NEO4J_PASSWORD" "neo4j12345" @("^$", "your_password")
Set-EnvValueIfPlaceholder $FrontendEnvLocal "DEV_API_KEY" "local-dev-key" @("replace-with-strong-api-key", "^$")
Set-EnvValueIfPlaceholder $FrontendEnvLocal "API_PROXY_TARGET" "http://127.0.0.1:8000" @("^$")
Set-EnvValueIfPlaceholder $FrontendEnvLocal "VITE_API_PREFIX" "/api/v1" @("^$")

New-VenvIfMissing
Install-BackendDependencies
Install-FrontendDependencies

if (-not $SkipStart) {
    Write-Step "Start local services"
    $args = @("-ExecutionPolicy", "Bypass", "-File", $DevUpScript)
    if ($PullModel) {
        $args += "-PullModel"
    }
    & powershell @args
}
else {
    Write-Step "Bootstrap complete"
    Write-Host "Run this next to start everything:" -ForegroundColor Green
    Write-Host "powershell -ExecutionPolicy Bypass -File .\scripts\dev-up.ps1" -ForegroundColor Green
}
