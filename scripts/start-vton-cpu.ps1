param([int]$Port = 8765, [string]$Python = '', [switch]$Install, [switch]$WithWeb)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if ($WithWeb) {
    if ($Port -ne 8765) { throw 'The web preview uses port 8765.' }
    Push-Location -LiteralPath $projectRoot
    try {
        docker compose build web
        if ($LASTEXITCODE -ne 0) { throw 'Cannot build the current web preview.' }
        docker compose up -d --wait web proxy
        if ($LASTEXITCODE -ne 0) { throw 'Cannot start the web preview. Check Docker Desktop.' }
        $address = docker compose port proxy 80
        if ($LASTEXITCODE -ne 0) { throw 'Cannot locate the web proxy.' }
        Write-Host "Try-on URL: http://$address/try-on"
    } finally {
        Pop-Location
    }
    $health = try { Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 3 } catch { $null }
    if ($health.ready -and $health.rack_renderer -eq 'articulated') {
        Write-Host 'VTON CPU is already running.'
        return
    }
    if ($health) { throw "Another service is using port $Port. Stop it before restarting VTON." }
}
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
