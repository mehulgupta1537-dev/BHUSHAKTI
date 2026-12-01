$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Find-SystemPython {
  if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3 --version 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return @("py", "-3") }
  }
  if (Get-Command python -ErrorAction SilentlyContinue) {
    & python --version 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return @("python") }
  }
  $roots = @((Join-Path $env:LOCALAPPDATA "Programs\Python"), (Join-Path $env:ProgramFiles "Python"))
  foreach ($root in $roots) {
    if (Test-Path $root) {
      $found = Get-ChildItem -LiteralPath $root -Directory -Filter "Python*" -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending |
        ForEach-Object { Join-Path $_.FullName "python.exe" } |
        Where-Object { Test-Path $_ } |
        Select-Object -First 1
      if ($found) { return @($found) }
    }
  }
  return $null
}

$pyCmd = $null
if (-not (Test-Path ".venv\Scripts\python.exe")) {
  $sysPy = Find-SystemPython
  if (-not $sysPy) { throw "Python 3.10 or newer was not found. Install Python from python.org, then run this launcher again." }
  try {
    if ($sysPy.Count -gt 1) { & $sysPy[0] $sysPy[1] -m venv .venv } else { & $sysPy[0] -m venv .venv }
  } catch {
    Write-Warning "Could not create .venv; will use system Python."
  }
}

if (Test-Path ".venv\Scripts\python.exe") {
  try {
    & .\.venv\Scripts\python.exe --version 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { $pyCmd = @(".\.venv\Scripts\python.exe") }
  } catch {
    $pyCmd = $null
  }
}

if (-not $pyCmd) {
  Write-Warning "Local .venv Python unavailable or blocked by policy; falling back to system Python."
  $pyCmd = Find-SystemPython
}
if (-not $pyCmd) { throw "Python 3.10 or newer was not found." }

function Invoke-Py([string[]]$PyArgs) {
  if ($pyCmd.Count -gt 1) { & $pyCmd[0] $pyCmd[1] @PyArgs } else { & $pyCmd[0] @PyArgs }
}

$prevErr = $ErrorActionPreference
$ErrorActionPreference = "Continue"
Invoke-Py @("-c", "import fastapi, uvicorn, httpx, pydantic, numpy, pandas, sklearn, xgboost, joblib") 2>$null | Out-Null
$depsOk = ($LASTEXITCODE -eq 0)
$ErrorActionPreference = $prevErr

if (-not $depsOk) {
  Write-Host "[BHUSHAKTI] Installing project requirements..."
  Invoke-Py @("-m", "pip", "install", "-r", "requirements.txt")
  if ($LASTEXITCODE -ne 0) { throw "Could not install the project requirements." }
}

if (Test-Path ".env") {
  Get-Content ".env" | ForEach-Object {
    if ($_ -match '^\s*([^#][^=]*)=(.*)$') {
      [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), "Process")
    }
  }
}
$bindHost = if ($env:HOST) { $env:HOST } else { "127.0.0.1" }
$port = if ($env:PORT) { $env:PORT } else { "8000" }
Write-Host ""
Write-Host "Starting BHUSHAKTI v3 on http://$bindHost`:$port   (Ctrl+C to stop)"
Invoke-Py @("-m", "uvicorn", "backend.app.main:app", "--host", $bindHost, "--port", $port)
if ($LASTEXITCODE -ne 0) { throw "BHUSHAKTI did not start successfully." }
