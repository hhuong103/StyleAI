param([int]$Port = 8765, [string]$Python = '', [switch]$Install)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$vtonPython = Join-Path $projectRoot '.local/vton-cpu/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $vtonPython)) {
    if (-not $Python) {
        $Python = Join-Path $projectRoot 'apps/api/.venv/Scripts/python.exe'
        if (-not (Test-Path -LiteralPath $Python)) { $Python = 'python' }
    }
    & $Python -c 'import sys; assert sys.version_info >= (3, 11), "VTON requires Python 3.11 or newer"'
    if ($LASTEXITCODE -ne 0) { throw 'Pass -Python with a Python 3.12 executable path.' }
    & $Python -m venv (Join-Path $projectRoot '.local/vton-cpu')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create VTON Python environment.' }
    $Install = $true
}
if ($Install) {
    & $vtonPython -m pip install -r (Join-Path $projectRoot 'VTON_CPU_T14_2A/requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Cannot install VTON dependencies.' }
}
& $vtonPython (Join-Path $projectRoot 'VTON_CPU_T14_2A/web_server.py') --port $Port
