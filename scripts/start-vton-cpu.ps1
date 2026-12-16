param([int]$Port = 8765, [string]$Python = '', [switch]$Install, [switch]$WithWeb, [switch]$Background)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if ($WithWeb) {
    if ($Port -ne 8765) { throw 'The Compose VTON service uses port 8765 internally.' }
    Push-Location -LiteralPath $projectRoot
    try {
        docker compose build web vton-cpu
        if ($LASTEXITCODE -ne 0) { throw 'Cannot build the web and VTON services.' }
        docker compose up -d --wait web vton-cpu proxy
        if ($LASTEXITCODE -ne 0) { throw 'Cannot start the web and VTON services. Check Docker Desktop.' }
        $address = docker compose port proxy 80
        if ($LASTEXITCODE -ne 0) { throw 'Cannot locate the web proxy.' }
        Write-Host "Try-on URL: http://$address/try-on"
    } finally {
        Pop-Location
    }
    return
}
function Get-VtonHealth {
    try { Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 3 } catch { $null }
}
if ($Background) {
    $health = Get-VtonHealth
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
if ($Background) {
    $log = Join-Path $projectRoot ".local/vton-$Port"
    $server = Start-Process -FilePath $vtonPython -WorkingDirectory $projectRoot -WindowStyle Hidden `
        -ArgumentList 'VTON_CPU_T14_2A/web_server.py','--port',$Port -PassThru `
        -RedirectStandardError "$log.err" -RedirectStandardOutput "$log.out"
    $deadline = (Get-Date).AddSeconds(60)
    while (!$server.HasExited -and (Get-Date) -lt $deadline) {
        $health = Get-VtonHealth
        if ($health.ready -and $health.rack_renderer -eq 'articulated') {
            Write-Host "VTON CPU ready on port $Port (PID $($server.Id))."
            return
        }
        Start-Sleep -Milliseconds 500
    }
    throw "VTON CPU did not become ready. Check $log.err"
}
& $vtonPython (Join-Path $projectRoot 'VTON_CPU_T14_2A/web_server.py') --port $Port
