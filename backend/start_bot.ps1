$ErrorActionPreference = 'Stop'
$backend = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $backend
$python = Join-Path $backend 'venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    $python = Join-Path $backend '..\.venv\Scripts\python.exe'
}
if (-not (Test-Path $python)) {
    throw 'Python environment not found. Run start.sh or create backend\venv first.'
}
$otherBots = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
    Where-Object { $_.CommandLine -match 'media_bot\.main|bot_main' }
if ($otherBots) {
    throw 'Já existe uma instância de bot Telegram em execução. Pare a instância anterior antes de iniciar outra.'
}
& $python -c "import httpx, bs4, telegram" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing/updating Harrier automation dependencies...'
    & $python -m pip install -r (Join-Path $backend 'requirements.txt')
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not install backend dependencies.'
    }
}
& $python -m bot_main
