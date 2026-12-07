<#
.SYNOPSIS
  Starts the BatonGate demo stack: API container, SIE prewarm, web app. Safe to re-run.

.DESCRIPTION
  1. docker compose up -d --build --wait api   (host port = -ApiPort, via BATONGATE_API_PORT)
  2. python scripts/prewarm.py                 (real SIE call per gate model; skipped if the API already reports loaded=true)
  3. web/: npm install (if node_modules is missing), npm run build, npx next start -p <WebPort> in the background
  Prints the URLs at the end. Never prints .env contents or keys.

  Re-run behaviour: docker compose only recreates the container when the image/config changed. A recreated
  container has a new startup id, so the old prewarm receipt is stale and this script prewarms again.
  If the web app already answers on -WebPort as BatonGate it is left alone (use -RebuildWeb to rebuild, stop the old
  process first). If another project owns the port the script stops with an error and changes nothing.

.PARAMETER ApiPort      Host port for the API (default 8000).
.PARAMETER WebPort      Port for the web app (default 3000; use another if a different project holds 3000).
.PARAMETER SkipWeb      Only start the API + prewarm.
.PARAMETER ForcePrewarm Prewarm even if /healthz already says loaded=true (spends a few SIE credits).
.PARAMETER RebuildWeb   Rebuild web/.next even if a build exists (do not use while the web app is running from it).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File demo\01-start.ps1                      # defaults: API 8000, web 3000
  powershell -ExecutionPolicy Bypass -File demo\01-start.ps1 -ApiPort 8001 -WebPort 3200   # only if 8000 or 3000 is taken
#>
param(
  [int]$ApiPort = 8000,
  [int]$WebPort = 3000,
  [switch]$SkipWeb,
  [switch]$ForcePrewarm,
  [switch]$RebuildWeb
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$api = "http://localhost:$ApiPort"
$web = "http://localhost:$WebPort"
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Step([string]$m) { Write-Host ''; Write-Host "== $m" -ForegroundColor Cyan }
function Fail([string]$m) { Write-Host "ERROR: $m" -ForegroundColor Red; exit 1 }
function Get-Health {
  try {
    $r = Invoke-WebRequest -Uri "$api/healthz" -UseBasicParsing -TimeoutSec 5
    return ($utf8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
  } catch { return $null }
}
# Returns the <title> of whatever answers on a web port, or $null if nothing answers.
function Get-WebTitle([int]$port) {
  try {
    $r = Invoke-WebRequest -Uri "http://localhost:$port/" -UseBasicParsing -TimeoutSec 10
    return [regex]::Match($utf8.GetString($r.RawContentStream.ToArray()), '<title>([^<]*)</title>').Groups[1].Value
  } catch { return $null }
}
function Find-Python {
  $cands = @(
    @{ exe = (Join-Path $repo '.venv\Scripts\python.exe'); pre = @() },
    @{ exe = 'py'; pre = @('-3.12') },
    @{ exe = 'python'; pre = @() }
  )
  foreach ($c in $cands) {
    if (($c.exe -like '*\*') -and -not (Test-Path $c.exe)) { continue }
    if (-not (Get-Command $c.exe -ErrorAction SilentlyContinue) -and -not (Test-Path $c.exe)) { continue }
    & $c.exe @($c.pre + @('-c', 'import sie_sdk, yaml')) 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { return $c }
  }
  return $null
}

Push-Location $repo
try {
  # ---- prerequisites
  Step 'Checking prerequisites'
  & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
  if ($LASTEXITCODE -ne 0) { Fail 'Docker engine is not running. Start Docker Desktop and re-run.' }
  if (-not (Test-Path (Join-Path $repo '.env'))) { Fail ".env not found in $repo. Run: Copy-Item .env.example .env  (then set SIE_API_KEY; do not show that file on screen)." }

  # ---- 1. API
  Step "Starting the API container on :$ApiPort"
  $env:BATONGATE_API_PORT = "$ApiPort"
  & docker compose up -d --build --wait api
  if ($LASTEXITCODE -ne 0) {
    Write-Host "docker compose failed. If the message says 'port is already allocated', pick another -ApiPort (8001, 8002...)." -ForegroundColor Yellow
    Fail 'API container did not start healthy.'
  }
  $h = $null
  for ($i = 0; $i -lt 30 -and -not $h; $i++) { $h = Get-Health; if (-not $h) { Start-Sleep -Seconds 2 } }
  if (-not $h) { Fail "API container is up but $api/healthz does not answer." }
  Write-Host "API healthy: status=$($h.status) loaded=$($h.loaded)" -ForegroundColor Green

  # ---- 2. prewarm
  Step 'Prewarming SIE models (one real call per model; the readiness receipt is tied to this API process)'
  if ($h.loaded -eq $true -and -not $ForcePrewarm) {
    Write-Host "Already loaded (warm_ms=$($h.warm_ms), $(@($h.prewarm_models).Count) models). Skipping. Use -ForcePrewarm to repeat." -ForegroundColor Green
  } else {
    $py = Find-Python
    if (-not $py) { Fail 'No Python with sie-sdk + PyYAML found. Run: py -3.12 -m pip install -r requirements.txt' }
    $env:BATONGATE_HEALTHZ_URL = "$api/healthz"
    & $py.exe @($py.pre + @('scripts/prewarm.py'))
    if ($LASTEXITCODE -ne 0) { Fail 'prewarm failed. A 503 PROVISIONING from SIE on a cold start is retried by the SDK; if it still fails, wait a minute and re-run.' }
    $h = Get-Health
    if (-not $h -or $h.loaded -ne $true) { Fail '/healthz still reports loaded=false after prewarm.' }
    Write-Host "Prewarm OK: loaded=true, warm_ms=$($h.warm_ms)" -ForegroundColor Green
  }

  # ---- 3. web
  if ($SkipWeb) {
    Write-Host ''; Write-Host 'Web app skipped (-SkipWeb).'
  } else {
    Step "Web app on :$WebPort"
    $title = Get-WebTitle $WebPort
    if ($title -and $title -match 'BatonGate' -and -not $RebuildWeb) {
      Write-Host "BatonGate web app already answers on $web. Leaving it running." -ForegroundColor Green
      Write-Host "(Its proxy target was fixed when it was built. If it points at the wrong API port, stop it and re-run with -RebuildWeb.)"
    } elseif ($title -and $title -notmatch 'BatonGate') {
      Fail "Port $WebPort is serving another app (title: '$title'). Re-run with a free -WebPort, e.g. -WebPort 3200."
    } else {
      $webDir = Join-Path $repo 'web'
      if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { Fail 'Node.js/npm not found. Install Node 20+ and re-run.' }
      Push-Location $webDir
      try {
        # next.config.ts reads BATONGATE_API_URL when the app is BUILT (rewrites are baked into the build), so set it for both steps.
        $env:BATONGATE_API_URL = $api
        if (-not (Test-Path (Join-Path $webDir 'node_modules'))) {
          Write-Host 'npm install ...'
          & npm.cmd install --no-audit --no-fund
          if ($LASTEXITCODE -ne 0) { Fail 'npm install failed.' }
        }
        if ($RebuildWeb -or -not (Test-Path (Join-Path $webDir '.next\BUILD_ID'))) {
          Write-Host 'npm run build ... (about a minute)'
          & npm.cmd run build
          if ($LASTEXITCODE -ne 0) { Fail 'npm run build failed.' }
        } else {
          Write-Host 'Existing production build found in web\.next. Pass -RebuildWeb to rebuild (it was built for whatever BATONGATE_API_URL was set then).' -ForegroundColor Yellow
        }
        $out = Join-Path $PSScriptRoot 'web.log'
        $err = Join-Path $PSScriptRoot 'web.err.log'
        $null = Start-Process -FilePath 'npx.cmd' -ArgumentList @('next', 'start', '-p', "$WebPort") -WorkingDirectory $webDir -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
        Write-Host "Started next start on :$WebPort (logs: demo\web.log, demo\web.err.log)"
      } finally { Pop-Location }
      $ok = $false
      for ($i = 0; $i -lt 40 -and -not $ok; $i++) {
        Start-Sleep -Seconds 2
        $t = Get-WebTitle $WebPort
        if ($t -and $t -match 'BatonGate') { $ok = $true }
      }
      if (-not $ok) { Fail "Web app did not answer on $web within 80 s. See demo\web.err.log." }
      Write-Host 'Web app is up.' -ForegroundColor Green
    }
  }

  # ---- done
  Step 'Ready'
  Write-Host "Web UI     $web/"
  Write-Host "Cockpit    $web/cockpit"
  Write-Host "API        $api/healthz"
  Write-Host ''
  Write-Host "Next: powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1 -ApiPort $ApiPort -WebPort $WebPort"
}
finally { Pop-Location }
