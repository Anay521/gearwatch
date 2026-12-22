# Windows equivalent of the Makefile. Works in Windows PowerShell 5.1 and later.
# Usage: .\scripts\dev.ps1 <setup|db-up|seed|import-sample|psql|web>
param([string]$Command = '')

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $Root '.venv\Scripts\python.exe'

function Show-Usage {
    Write-Host @'
Usage: .\scripts\dev.ps1 <command>

  setup          create .venv, install dependencies, create .env if missing
  db-up          start Postgres in Docker and wait until it is ready
  seed           rebuild the schema, load the catalog + SAMPLE price history
  import-sample  import the SAMPLE retailer feeds as today's prices
  psql           open a SQL shell in the Docker database
  web            serve the prototype at http://localhost:8000
'@
}

# PowerShell 5.1 does not stop when an external program fails, so check every time.
function Assert-Success([string]$Message) {
    if ($LASTEXITCODE -ne 0) { throw $Message }
}

# Returns the command for a Python 3.10+, as an array: program, then any arguments.
function Find-Python {
    # 'Continue' because 5.1 turns redirected stderr into errors, which 'Stop' would throw.
    $ErrorActionPreference = 'Continue'
    foreach ($candidate in @('python'), @('py', '-3')) {
        if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
        $pre = @($candidate | Select-Object -Skip 1)
        & $candidate[0] @pre -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { return $candidate }
    }
    throw 'Python 3.10 or newer was not found. Install it from https://www.python.org/downloads/'
}

function Assert-Docker {
    $ErrorActionPreference = 'Continue'
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker is not installed. Install Docker Desktop (https://www.docker.com/products/docker-desktop/), then open a new terminal.'
    }
    docker info 2>$null | Out-Null
    Assert-Success 'Docker is not running. Start Docker Desktop, wait for it to finish loading, then try again.'
}

function Invoke-Setup {
    if (-not (Test-Path $VenvPython)) {
        $python = @(Find-Python)
        $pre = @($python | Select-Object -Skip 1)
        Write-Host 'Creating .venv'
        & $python[0] @pre -m venv .venv
        Assert-Success 'Could not create .venv.'
    }
    & $VenvPython -m pip install --disable-pip-version-check -r requirements.txt
    Assert-Success 'Could not install the dependencies.'
    if (-not (Test-Path .env)) {
        Copy-Item .env.example .env
        Write-Host 'Created .env from .env.example'
    }
    Write-Host 'Setup complete.'
}

function Wait-Database {
    $ErrorActionPreference = 'Continue'
    Write-Host 'Waiting for Postgres...'
    $deadline = (Get-Date).AddSeconds(60)
    do {
        # -h localhost: the temporary server used on first start only listens on a socket,
        # so checking over TCP avoids reporting ready too early.
        docker compose exec -T db pg_isready -q -h localhost -U gearwatch -d gearwatch 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { Write-Host 'Postgres is ready.'; return }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    throw 'Postgres was not ready after 60 seconds. Check: docker compose logs db'
}

function Invoke-DbUp {
    Assert-Docker
    docker compose up -d db
    Assert-Success 'Could not start Postgres. Is another program using port 5432?'
    Wait-Database
}

# Runs a script block with DATABASE_URL from .env, then restores the old value.
function Invoke-WithDatabaseUrl([scriptblock]$Action) {
    if (-not (Test-Path $VenvPython)) { throw 'No .venv found. Run this first: .\scripts\dev.ps1 setup' }
    $previous = $env:DATABASE_URL
    try {
        # Like the Makefile, .env wins over a variable that is already set.
        if (Test-Path .env) {
            foreach ($line in Get-Content .env) {
                if ($line -match '^\s*DATABASE_URL\s*=\s*(.+?)\s*$') { $env:DATABASE_URL = $Matches[1] }
            }
        }
        & $Action
    }
    finally {
        $env:DATABASE_URL = $previous   # $null removes it, so nothing leaks into the session
    }
}

function Invoke-Seed {
    Invoke-WithDatabaseUrl {
        Write-Host 'Rebuilding every table with SAMPLE data. Existing rows are erased.'
        & $VenvPython db\seed.py
        Assert-Success 'Seeding failed. If it could not connect, run this first: .\scripts\dev.ps1 db-up'
    }
}

function Invoke-ImportSample {
    Invoke-WithDatabaseUrl {
        foreach ($retailer in 'Backcountry', 'CampSaver') {
            $feed = "data\sample_feeds\sample_$($retailer.ToLower()).csv"
            & $VenvPython ingest\import_feed.py --retailer $retailer $feed
            Assert-Success "Importing $feed failed. The database must be running (db-up) and seeded (seed)."
        }
    }
}

function Invoke-Psql {
    Assert-Docker
    docker compose exec db psql -U gearwatch gearwatch
    Assert-Success 'Could not open psql. If the database is not running, run this first: .\scripts\dev.ps1 db-up'
}

function Invoke-Web {
    # The outer @() matters: without it, a one-item array becomes a plain string.
    $python = @(if (Test-Path $VenvPython) { $VenvPython } else { Find-Python })
    $pre = @($python | Select-Object -Skip 1)
    Write-Host 'Serving http://localhost:8000 (Ctrl+C to stop)'
    & $python[0] @pre -m http.server 8000 --bind 127.0.0.1 --directory web
    Assert-Success 'The web server stopped. Is another program using port 8000?'
}

$exitCode = 0
Push-Location $Root
try {
    switch ($Command) {
        'setup' { Invoke-Setup }
        'db-up' { Invoke-DbUp }
        'seed'  { Invoke-Seed }
        'import-sample' { Invoke-ImportSample }
        'psql'  { Invoke-Psql }
        'web'   { Invoke-Web }
        ''      { Show-Usage }
        default {
            Write-Host "Unknown command: $Command`n" -ForegroundColor Red
            Show-Usage
            $exitCode = 1
        }
    }
}
catch {
    Write-Host "Error: $($_.Exception.Message)" -ForegroundColor Red
    $exitCode = 1
}
finally {
    Pop-Location
}
exit $exitCode
