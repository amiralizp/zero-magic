param(
  [switch]$NoBrowser,
  [Parameter(ValueFromRemainingArguments=$true)][string[]]$Rest
)
if ($Rest -contains '--no-browser' -or $Rest -contains '-no-browser') { $NoBrowser = $true }

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$backendPort = 8000
$frontendPort = 5173
$backendUrl = "http://127.0.0.1:$backendPort"
$frontendUrl = "http://127.0.0.1:$frontendPort"
$python = Join-Path $root ".venv\Scripts\python.exe"

function Write-Status($msg) { Write-Host "[Gantry] $msg" }

function Test-PortListening($port) {
  try {
    $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    return $null -ne $conn
  } catch { return $false }
}

function Wait-TcpPort($targetHost, $port, $timeoutSeconds) {
  $deadline = (Get-Date).AddSeconds($timeoutSeconds)
  while ((Get-Date) -lt $deadline) {
    $client = $null
    try {
      $client = New-Object System.Net.Sockets.TcpClient
      $iar = $client.BeginConnect($targetHost, $port, $null, $null)
      if ($iar.AsyncWaitHandle.WaitOne(500, $false) -and $client.Connected) {
        $client.EndConnect($iar) | Out-Null
        return $true
      }
    } catch {
    } finally {
      if ($null -ne $client) { $client.Dispose() }
    }
    Start-Sleep -Milliseconds 500
  }
  return $false
}

function Stop-ProcTree($proc) {
  if ($null -eq $proc) { return }
  try {
    if (!$proc.HasExited) {
      & taskkill /PID $proc.Id /T /F *> $null
    }
  } catch {}
}

if (!(Test-Path $python)) {
  Write-Status ".venv was not found in this folder."
  Write-Status "Create it once with:"
  Write-Host "    python -m venv .venv"
  Write-Host "    .venv\Scripts\python.exe -m pip install -r requirements.txt"
  exit 1
}

if (!(Get-Command npm -ErrorAction SilentlyContinue)) {
  Write-Status "npm was not found. Install Node.js and try again."
  exit 1
}

if (Test-PortListening $backendPort) {
  Write-Status "Port $backendPort is already in use. Stop the process using it and try again."
  exit 1
}
if (Test-PortListening $frontendPort) {
  Write-Status "Port $frontendPort is already in use. Stop the process using it and try again."
  exit 1
}

if (!(Test-Path (Join-Path $root "frontend\node_modules"))) {
  Write-Status "frontend/node_modules missing. Running npm install..."
  Push-Location (Join-Path $root "frontend")
  try {
    & npm install
    if ($LASTEXITCODE -ne 0) { throw "npm install failed" }
  } finally { Pop-Location }
}

# Load .env into process env (no secret output) so alembic/app see DATABASE_URL etc.
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
  Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()
    if (-not $line -or $line.StartsWith('#')) { return }
    $idx = $line.IndexOf('=')
    if ($idx -lt 1) { return }
    $name = $line.Substring(0, $idx).Trim()
    $value = $line.Substring($idx + 1).Trim()
    if (($value.StartsWith('"') -and $value.EndsWith('"')) -or ($value.StartsWith("'") -and $value.EndsWith("'"))) {
      $value = $value.Substring(1, $value.Length - 2)
    }
    if (-not [Environment]::GetEnvironmentVariable($name, 'Process')) {
      [Environment]::SetEnvironmentVariable($name, $value, 'Process')
    }
  }
}

# Local launcher defaults to development unless explicitly set.
if (-not [Environment]::GetEnvironmentVariable('APP_ENV', 'Process')) {
  [Environment]::SetEnvironmentVariable('APP_ENV', 'development', 'Process')
}

if ($env:DATABASE_URL) {
  Write-Status "Applying database migrations (alembic upgrade head)..."
  & $python -m alembic upgrade head
  if ($LASTEXITCODE -ne 0) { throw "alembic upgrade head failed" }
}

$backend = $null
$frontend = $null
try {
  Write-Status "Starting backend on $backendUrl ..."
  $backend = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port',"$backendPort") -WorkingDirectory $root -PassThru -NoNewWindow

  Write-Status "Starting frontend on $frontendUrl ..."
  $frontend = Start-Process -FilePath "cmd.exe" -ArgumentList @('/c','npm','run','dev','--','--host','127.0.0.1','--port',"$frontendPort",'--strictPort') -WorkingDirectory (Join-Path $root "frontend") -PassThru -NoNewWindow

  Write-Status "Waiting for backend..."
  if (!(Wait-TcpPort '127.0.0.1' $backendPort 60)) { throw "Backend did not become ready on 127.0.0.1:$backendPort" }
  Write-Status "Waiting for frontend..."
  if (!(Wait-TcpPort '127.0.0.1' $frontendPort 90)) { throw "Frontend did not become ready on 127.0.0.1:$frontendPort" }

  if (-not $NoBrowser) {
    Start-Process $frontendUrl | Out-Null
  }

  Write-Status "Running at $frontendUrl (Backend: $backendUrl)"
  Write-Status "Press Ctrl+C to stop"

  while ($true) {
    if ($backend.HasExited) { throw "Backend process exited unexpectedly (code $($backend.ExitCode))." }
    if ($frontend.HasExited) { throw "Frontend process exited unexpectedly (code $($frontend.ExitCode))." }
    Start-Sleep -Seconds 1
  }
} catch {
  Write-Status "Error: $($_.Exception.Message)"
  throw
} finally {
  Write-Status "Stopping services..."
  Stop-ProcTree $frontend
  Stop-ProcTree $backend
  Write-Status "Stopped."
}
