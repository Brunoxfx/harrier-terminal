param(
    [string]$Remote = "",
    [string]$Token = "",
    [int]$Port = 8000,
    [switch]$ListenLan,
    [switch]$Web
)

$ErrorActionPreference = "Stop"
$ProjectRoot = $PSScriptRoot
$Backend = Join-Path $ProjectRoot "backend"
$Python = Join-Path $Backend "venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    $SystemPython = Get-Command python -ErrorAction Stop
    & $SystemPython.Source -m venv (Join-Path $Backend "venv")
}

& $Python -c "import textual, telethon, fastapi" 2>$null
if ($LASTEXITCODE -ne 0) {
    & $Python -m pip install -r (Join-Path $Backend "requirements.txt")
}

$WebProcess = $null
if ($Web) {
    $Npm = Get-Command npm.cmd -ErrorAction Stop
    $Frontend = Join-Path $ProjectRoot "frontend"
    if (-not (Test-Path -LiteralPath (Join-Path $Frontend "node_modules"))) {
        & $Npm.Source install --prefix $Frontend
    }
    $WebProcess = Start-Process -FilePath $Npm.Source -ArgumentList @("run", "dev", "--prefix", $Frontend) -PassThru -WindowStyle Hidden
}

$Arguments = @("-m", "terminal_main", "--port", "$Port")
if ($Remote) { $Arguments += @("--remote", $Remote) }
if ($Token) { $Arguments += @("--token", $Token) }
if ($ListenLan) { $Arguments += "--listen-lan" }

try {
    Push-Location $Backend
    & $Python @Arguments
    exit $LASTEXITCODE
}
finally {
    Pop-Location
    if ($WebProcess -and -not $WebProcess.HasExited) { Stop-Process -Id $WebProcess.Id }
}
