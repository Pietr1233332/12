$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'

Write-Host '================================================' -ForegroundColor Cyan
Write-Host '  LOCAL CODE STUDIO - konfiguracja srodowiska' -ForegroundColor Cyan
Write-Host '================================================' -ForegroundColor Cyan

$venvPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $venvPython)) {
    $launcher = Get-Command py -ErrorAction SilentlyContinue
    if (-not $launcher) {
        throw 'Nie znaleziono py.exe. Zainstaluj Python 3.11 z Python Launcher.'
    }

    Write-Host 'Proba utworzenia .venv przez Python 3.11...'
    & py -3.11 -m venv .venv
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Python 3.11 niedostepny. Proba domyslnego Pythona...'
        & py -3 -m venv .venv
        if ($LASTEXITCODE -ne 0) {
            throw 'Nie udalo sie utworzyc .venv. Sprawdz: py -0p'
        }
    }
}

Write-Host 'Aktualizacja pip...'
& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'Aktualizacja pip nie powiodla sie.' }

Write-Host 'Instalowanie zaleznosci...'
& $venvPython -m pip install -r (Join-Path $PSScriptRoot 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Instalacja zaleznosci nie powiodla sie.' }

Write-Host ''
Write-Host '[OK] Srodowisko gotowe. Uruchom .\START.bat' -ForegroundColor Green
