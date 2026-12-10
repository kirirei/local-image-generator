# Prepares a private Python and virtual environment inside this folder, then opens the
# setup window. Nothing is installed system-wide. Safe to run again.
param([switch]$NoGui)
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
$Runtime = Join-Path $Root '.runtime'
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'

# uv (https://github.com/astral-sh/uv) fetches Python and installs the packages.
$UvVersion = '0.13.13'
$UvSha256 = 'b656d0fee47bfac6d2656743c74131b248aaadcfa7359fa0b0c05b07d8ed576a'
$UvUrl = "https://github.com/astral-sh/uv/releases/download/$UvVersion/uv-x86_64-pc-windows-msvc.zip"
$PythonVersion = '3.12'

function Test-Environment {
    # False if the environment is missing, incomplete, or the folder has been moved.
    if (-not (Test-Path -LiteralPath $VenvPython)) { return $false }
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    & $VenvPython -c "import tkinter; tkinter.Tcl(); import PIL, psutil" 2>$null
    $ok = $LASTEXITCODE -eq 0
    $ErrorActionPreference = $previous
    return $ok
}

function Assert-Success([string]$What) {
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)." }
}

if (-not (Test-Environment)) {
    # Keep every download, cache and temporary file inside this folder.
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Runtime 'python'
    $env:UV_CACHE_DIR = Join-Path $Runtime 'cache'
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
    $env:UV_PYTHON_INSTALL_REGISTRY = '0'
    $env:UV_PYTHON_INSTALL_BIN = '0'
    $env:UV_NO_CONFIG = '1'
    $env:UV_LINK_MODE = 'copy'
    $env:TEMP = $env:TMP = Join-Path $Runtime 'tmp'
    New-Item -ItemType Directory -Force -Path $env:TEMP | Out-Null

    $uv = Join-Path $Runtime 'uv\uv.exe'
    if (-not (Test-Path -LiteralPath $uv)) {
        Write-Host "Downloading uv $UvVersion..."
        $zip = Join-Path $env:TEMP 'uv.zip'
        & curl.exe -L --fail --retry 3 -o $zip $UvUrl
        Assert-Success 'Downloading uv'
        $actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
        if ($actual -ne $UvSha256) { throw "uv checksum mismatch: $actual" }
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $Runtime 'uv') -Force
    }

    Write-Host "Installing a private Python $PythonVersion..."
    & $uv python install $PythonVersion
    Assert-Success 'Installing Python'
    & $uv venv --clear --python $PythonVersion (Join-Path $Root '.venv')
    Assert-Success 'Creating the virtual environment'
    Write-Host 'Installing packages...'
    & $uv pip install --python $VenvPython -r (Join-Path $Root 'requirements.txt')
    Assert-Success 'Installing packages'

    Remove-Item -LiteralPath $env:UV_CACHE_DIR, $env:TEMP -Recurse -Force -ErrorAction SilentlyContinue
    if (-not (Test-Environment)) { throw 'The environment was created but does not work.' }
}

Write-Host 'Python environment is ready.'
if (-not $NoGui) {
    $pythonw = Join-Path $Root '.venv\Scripts\pythonw.exe'
    Start-Process -FilePath $pythonw -ArgumentList "`"$(Join-Path $Root 'app\installer.py')`"" -WorkingDirectory $Root
}
