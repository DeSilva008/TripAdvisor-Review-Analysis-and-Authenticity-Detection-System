param(
    [switch]$SetupOnly,
    [switch]$SkipInstall,
    [switch]$SeedSample
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RootDir "backend"
$FrontendDir = Join-Path $RootDir "frontend"
$VenvDir = Join-Path $BackendDir ".venv"
$RunDir = Join-Path $RootDir ".run"
$BackendLog = Join-Path $RunDir "backend.log"
$FrontendLog = Join-Path $RunDir "frontend.log"
$ComposeFile = Join-Path $RootDir "compose.yml"
$EnvFile = Join-Path $BackendDir ".env"
$DbHostPort = "55432"
$DbName = "hotel_reviews"
$DbUser = "hotel_app"
$DbPassword = "hotel_app_dev"
$DockerDatabaseUrl = "postgresql://${DbUser}:${DbPassword}@127.0.0.1:${DbHostPort}/${DbName}"
$DefaultHotelFolder = Join-Path $BackendDir "data\downloaded_docs\Hotel_Review-g297895-d306376"
$DefaultHotelId = "g297895-d306376"
$StartedDb = $false
$BackendProcess = $null
$FrontendProcess = $null

function Write-Step {
    param(
        [string]$Number,
        [string]$Message
    )

    Write-Host ""
    Write-Host "[$Number] $Message"
}

function Require-Command {
    param([string]$Name)

    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "$Name is required but was not found."
    }
}

function Get-PythonCommand {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        return @("py", "-3.11")
    }

    if (Get-Command python -ErrorAction SilentlyContinue) {
        return @("python")
    }

    throw "Python 3.11 is required but was not found."
}

function New-Venv {
    param(
        [string[]]$PythonCommand,
        [string]$TargetDir
    )

    if ($PythonCommand.Length -gt 1) {
        & $PythonCommand[0] $PythonCommand[1] -m venv $TargetDir
        return
    }

    & $PythonCommand[0] -m venv $TargetDir
}

function Require-EnvKey {
    param([string]$Key)

    if (-not (Test-Path $EnvFile)) {
        throw "Missing backend/.env. Create it before running this script."
    }

    $matched = Select-String -Path $EnvFile -Pattern "^${Key}=.+" -Quiet
    if (-not $matched) {
        throw "Missing $Key in $EnvFile"
    }
}

function Wait-ForDb {
    $attempts = 20

    for ($count = 1; $count -le $attempts; $count++) {
        try {
            docker compose -f $ComposeFile exec -T db pg_isready -U $DbUser -d $DbName *> $null
            if ($LASTEXITCODE -eq 0) {
                return
            }
        } catch {
        }

        Start-Sleep -Seconds 1
    }

    Write-Host "Docker Postgres did not become ready in time." -ForegroundColor Red
    docker compose -f $ComposeFile logs db
    throw "Database startup failed."
}

function Wait-ForBackend {
    $attempts = 20

    for ($count = 1; $count -le $attempts; $count++) {
        if ($null -eq $BackendProcess -or $BackendProcess.HasExited) {
            Write-Host "Backend exited during startup. Last log lines:" -ForegroundColor Red
            if (Test-Path $BackendLog) {
                Get-Content $BackendLog -Tail 30
            }
            throw "Backend startup failed."
        }

        try {
            $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 3
            if ($response.StatusCode -eq 200) {
                return
            }
        } catch {
        }

        Start-Sleep -Seconds 1
    }

    Write-Host "Backend did not become healthy in time. Last log lines:" -ForegroundColor Red
    if (Test-Path $BackendLog) {
        Get-Content $BackendLog -Tail 30
    }
    throw "Backend health check failed."
}

function Seed-SampleData {
    if (-not (Test-Path $DefaultHotelFolder)) {
        throw "Sample hotel folder not found: $DefaultHotelFolder"
    }

    $activateScript = Join-Path $VenvDir "Scripts\Activate.ps1"

    Write-Step 6 "Loading bundled sample hotel into Docker Postgres"
    & powershell -NoProfile -ExecutionPolicy Bypass -Command "Set-Location '$BackendDir'; . '$activateScript'; `$env:DATABASE_URL='$DockerDatabaseUrl'; python -m pipeline.load '$DefaultHotelFolder'"

    Write-Step 7 "Generating summaries for bundled sample hotel"
    & powershell -NoProfile -ExecutionPolicy Bypass -Command "Set-Location '$BackendDir'; . '$activateScript'; `$env:DATABASE_URL='$DockerDatabaseUrl'; python -m pipeline.summarize '$DefaultHotelId'"
}

function Cleanup {
    if ($BackendProcess -and -not $BackendProcess.HasExited) {
        Stop-Process -Id $BackendProcess.Id -Force -ErrorAction SilentlyContinue
    }

    if ($FrontendProcess -and -not $FrontendProcess.HasExited) {
        Stop-Process -Id $FrontendProcess.Id -Force -ErrorAction SilentlyContinue
    }

    if ($StartedDb) {
        docker compose -f $ComposeFile stop db *> $null
    }
}

Require-Command docker
Require-Command npm

docker compose version *> $null

Require-EnvKey "OPENROUTER_API_KEY"

$pythonCommand = Get-PythonCommand
$activateScript = Join-Path $VenvDir "Scripts\Activate.ps1"

try {
    Write-Step 1 "Creating or reusing backend virtual environment"
    if (-not (Test-Path $VenvDir)) {
        New-Venv -PythonCommand $pythonCommand -TargetDir $VenvDir
    }

    if (-not $SkipInstall) {
        Write-Step 2 "Installing backend dependencies into backend/.venv"
        & powershell -NoProfile -ExecutionPolicy Bypass -Command "Set-Location '$BackendDir'; . '$activateScript'; python -m pip install --upgrade pip; python -m pip install -r '$BackendDir\requirements.txt'"

        Write-Step 3 "Installing frontend dependencies into frontend/node_modules"
        Push-Location $FrontendDir
        try {
            npm install
        } finally {
            Pop-Location
        }
    } else {
        Write-Step 2 "Skipping dependency installation"
    }

    if ($SetupOnly) {
        Write-Step 4 "Setup finished"
        Write-Host ""
        Write-Host "Nothing was installed globally."
        Write-Host "Python packages are inside backend/.venv and frontend packages are inside frontend/node_modules."
        Write-Host "The Docker database will be created only when you run the full startup command."
        Write-Host ""
        Write-Host "To start both services later without reinstalling:"
        Write-Host "  .\run-local-windows.ps1 -SkipInstall"
        return
    }

    if (-not (Test-Path $RunDir)) {
        New-Item -ItemType Directory -Path $RunDir | Out-Null
    }

    Write-Step 4 "Starting Docker Postgres"
    docker compose -f $ComposeFile up -d db
    $StartedDb = $true

    Write-Step 5 "Waiting for Docker Postgres"
    Wait-ForDb

    if ($SeedSample) {
        Seed-SampleData
    }

    Write-Step 8 "Starting backend API"
    Set-Content -Path $BackendLog -Value $null
    $backendCommand = "Set-Location '$BackendDir'; . '$activateScript'; `$env:DATABASE_URL='$DockerDatabaseUrl'; uvicorn app.api:app --reload --port 8000"
    $BackendProcess = Start-Process -FilePath "powershell" -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $backendCommand) -RedirectStandardOutput $BackendLog -RedirectStandardError $BackendLog -PassThru -WindowStyle Hidden

    Write-Step 9 "Waiting for backend health"
    Wait-ForBackend

    Write-Step 10 "Starting frontend dev server"
    Set-Content -Path $FrontendLog -Value $null
    $frontendCommand = "Set-Location '$FrontendDir'; npm run dev -- --host 127.0.0.1"
    $FrontendProcess = Start-Process -FilePath "powershell" -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $frontendCommand) -RedirectStandardOutput $FrontendLog -RedirectStandardError $FrontendLog -PassThru -WindowStyle Hidden

    Write-Host ""
    Write-Host "Services started."
    Write-Host ""
    Write-Host "Backend:"
    Write-Host "  URL: http://127.0.0.1:8000"
    Write-Host "  PID: $($BackendProcess.Id)"
    Write-Host "  Log: $BackendLog"
    Write-Host ""
    Write-Host "Database:"
    Write-Host "  Container: docker compose service db"
    Write-Host "  URL: $DockerDatabaseUrl"
    Write-Host "  Schema: initialized from backend/sql/schema.sql on first container creation"
    Write-Host ""
    Write-Host "Sample data:"
    Write-Host "  Bundled hotel seeding: $(if ($SeedSample) { 'enabled' } else { 'disabled' })"
    Write-Host "  Hotel ID: $DefaultHotelId"
    Write-Host ""
    Write-Host "Frontend:"
    Write-Host "  URL: http://127.0.0.1:5173"
    Write-Host "  PID: $($FrontendProcess.Id)"
    Write-Host "  Log: $FrontendLog"
    Write-Host ""
    Write-Host "Nothing was installed globally."
    Write-Host "Press Ctrl+C in this terminal to stop both services."

    Wait-Process -Id @($BackendProcess.Id, $FrontendProcess.Id)
} finally {
    Cleanup
}