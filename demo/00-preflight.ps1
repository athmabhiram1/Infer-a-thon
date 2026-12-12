<#
.SYNOPSIS
  Read-only pre-recording checks for BatonGate. Prints a PASS/WARN/FAIL table. Exit code 1 if any FAIL.

.DESCRIPTION
  Never prints secrets: SIE_API_KEY and GITHUB_TOKEN are reported only as "set, N chars" / "set" / "unset".
  Starts and stops nothing. Makes one harmless GET to https://api.github.com/rate_limit
  (that endpoint does not count against the GitHub quota) and no SIE calls.

.PARAMETER ApiPort  Host port of the API container (default 8000; alt: -ApiPort 8001).
.PARAMETER WebPort  Port of the Next.js web app (default 3000; alt: -WebPort 3200).
.PARAMETER EnvFile  .env to inspect. Default: <repo root>\.env. Only its presence and the length of
                    SIE_API_KEY are used. Contents are never printed.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1                      # defaults: API 8000, web 3000
  powershell -ExecutionPolicy Bypass -File demo\00-preflight.ps1 -ApiPort 8001 -WebPort 3200   # only if you moved them
#>
param(
  [int]$ApiPort = 8000,
  [int]$WebPort = 3000,
  [string]$EnvFile = ''
)
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $EnvFile) { $EnvFile = Join-Path $repo '.env' }
if (Test-Path $EnvFile) { $EnvFile = (Resolve-Path $EnvFile).Path }   # .NET calls below ignore PowerShell's current directory
$api = "http://localhost:$ApiPort"
$web = "http://localhost:$WebPort"
$utf8 = New-Object System.Text.UTF8Encoding($false)
$rows = New-Object System.Collections.ArrayList

function Add-Row([string]$check, [string]$status, [string]$detail) {
  [void]$rows.Add([pscustomobject]@{ Check = $check; Status = $status; Detail = $detail })
}
function Get-Json([string]$url, [int]$timeout = 10) {
  $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec $timeout
  return ($utf8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
}
# Reads KEY=value from a dotenv file and returns only the value length (or -1 if absent). Value is never kept in output.
function Get-EnvLen([string]$file, [string]$name) {
  if (-not (Test-Path $file)) { return -1 }
  foreach ($line in [IO.File]::ReadAllLines($file)) {
    $t = $line.TrimStart([char]0xFEFF).Trim()
    if ($t.StartsWith('#') -or -not $t.Contains('=')) { continue }
    $i = $t.IndexOf('=')
    if ($t.Substring(0, $i).Trim() -eq $name) { return $t.Substring($i + 1).Trim().Trim('"').Trim("'").Length }
  }
  return -1
}

# 0. Is :ApiPort really BatonGate, and does it hold a prewarm receipt? Printed first: without a receipt /gate answers RED.
# The receipt lives in API process memory, so a Docker or API restart wipes it.
$health = $null; $answered = $true
try { $raw = Invoke-WebRequest -Uri "$api/healthz" -UseBasicParsing -TimeoutSec 10 } catch { $answered = [bool]$_.Exception.Response; $raw = $null }   # an HTTP error (404 from another app) still means something answered
if ($raw) { try { $health = $utf8.GetString($raw.RawContentStream.ToArray()) | ConvertFrom-Json } catch { } }   # non-JSON answer = some other app
if (-not $answered) {
  Add-Row "API on :$ApiPort" 'FAIL' "nothing answers on $api/healthz. Run demo\01-start.ps1."
  Add-Row 'Prewarm' 'FAIL' 'skipped, no API'
} elseif (-not $health -or $health.status -ne 'ok' -or $null -eq $health.PSObject.Properties['startup_id'] -or $null -eq $health.PSObject.Properties['prewarm_roles']) {
  Add-Row "API on :$ApiPort" 'FAIL' "wrong app on the port: $api/healthz is not BatonGate (another project holds :$ApiPort). Stop it or use -ApiPort."
  Add-Row 'Prewarm' 'FAIL' 'skipped, wrong app on the port'
} else {
  Add-Row "API on :$ApiPort" 'PASS' "BatonGate, startup_id=$($health.startup_id)"
  $pm = @($health.prewarm_models)
  if ($health.loaded -ne $true) { Add-Row 'Prewarm' 'FAIL' "prewarm missing: run 'docker compose up prewarm' (receipt is lost on every Docker/API restart; /gate returns RED until then)" }
  else { Add-Row 'Prewarm' 'PASS' "loaded=true, $($pm.Count) models in the receipt, warm_ms=$($health.warm_ms)" }
}
# 1. Docker engine
$dockerOk = $false
try { & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null; $dockerOk = ($LASTEXITCODE -eq 0) } catch { }
if ($dockerOk) { Add-Row 'Docker engine' 'PASS' 'daemon answers' }
else { Add-Row 'Docker engine' 'FAIL' 'Docker Desktop is not running. Start it, wait for the whale icon to settle, re-run.' }

# 2. API container on this host port is healthy
$container = $null
if ($dockerOk) {
  $line = (& docker ps --filter "publish=$ApiPort" --format '{{.Names}}|{{.Status}}' 2>$null | Select-Object -First 1)
  if ($line) {
    $parts = $line -split '\|', 2
    $container = $parts[0]
    if ($parts[1] -match '\(healthy\)') { Add-Row "Container on :$ApiPort" 'PASS' "$container, $($parts[1])" }
    else { Add-Row "Container on :$ApiPort" 'FAIL' "$container, $($parts[1]) (not healthy yet)" }
  } else { Add-Row "Container on :$ApiPort" 'FAIL' 'no container publishes this port. Run demo\01-start.ps1.' }
} else { Add-Row "Container on :$ApiPort" 'FAIL' 'skipped, Docker is down' }

# 3. .env present and SIE key set (length only)
if (Test-Path $EnvFile) {
  Add-Row '.env file' 'PASS' 'found (only the SIE key length is read from it)'
  $n = Get-EnvLen $EnvFile 'SIE_API_KEY'
  if ($n -gt 0) { Add-Row 'SIE_API_KEY in .env' 'PASS' "set, $n chars" }
  else { Add-Row 'SIE_API_KEY in .env' 'FAIL' 'empty or missing. Put your key in .env (do not show that file on screen).' }
} else {
  Add-Row '.env file' 'FAIL' "not found at $EnvFile. Copy .env.example to .env and set SIE_API_KEY, or pass -EnvFile."
  Add-Row 'SIE_API_KEY in .env' 'FAIL' 'no .env to read'
}
# the key the container really received (length only)
if ($container) {
  $len = (& docker exec $container sh -c 'echo ${#SIE_API_KEY}' 2>$null | Select-Object -First 1)
  if ($len -match '^\d+$' -and [int]$len -gt 0) { Add-Row 'SIE_API_KEY in container' 'PASS' "set, $len chars" }
  else { Add-Row 'SIE_API_KEY in container' 'FAIL' 'container has no SIE key; recreate it with docker compose up -d' }
}

# 5. Web app on WebPort is BatonGate (not another project)
try {
  $r = Invoke-WebRequest -Uri "$web/" -UseBasicParsing -TimeoutSec 15
  $html = $utf8.GetString($r.RawContentStream.ToArray())
  $m = [regex]::Match($html, '<title>([^<]*)</title>')
  $title = $m.Groups[1].Value
  if ($title -match 'BatonGate') { Add-Row "Web app on :$WebPort" 'PASS' "title: $title" }
  else { Add-Row "Web app on :$WebPort" 'FAIL' "this port serves a different app (title: '$title'). Use another -WebPort." }
  try {
    $proxied = Get-Json "$web/api/gate/healthz"
    if ($proxied.status -eq 'ok') { Add-Row 'Web proxy to API' 'PASS' "$web/api/gate/healthz -> ok, loaded=$($proxied.loaded)" }
    else { Add-Row 'Web proxy to API' 'FAIL' 'proxy answered but status is not ok' }
  } catch { Add-Row 'Web proxy to API' 'FAIL' 'web app cannot reach the API (check BATONGATE_API_URL and restart the web app)' }
} catch {
  Add-Row "Web app on :$WebPort" 'FAIL' "nothing answers on $web. Run demo\01-start.ps1 -WebPort $WebPort."
  Add-Row 'Web proxy to API' 'FAIL' 'skipped'
}

# 6. ledger and models
try {
  $v = Get-Json "$api/v1/ledger/verify"
  if ($v.valid -eq $true) { Add-Row '/v1/ledger/verify' 'PASS' "valid, $($v.entries) entries" }
  elseif ($v.valid -eq $false -and $v.entries -eq 0 -and $null -eq $v.broken_at_seq -and ($v.reason -ceq 'ledger is empty' -or $v.reason -ceq 'ledger unreadable or missing')) {
    # src/ledger/worm.py verify_detail: no entries and no broken seq means nothing was written yet. That is not tampering.
    Add-Row '/v1/ledger/verify' 'INFO' "empty ledger: run one gate first (API says: $($v.reason))"
  }
  else { Add-Row '/v1/ledger/verify' 'FAIL' "chain invalid at seq $($v.broken_at_seq): $($v.reason)" }
} catch { Add-Row '/v1/ledger/verify' 'FAIL' 'no answer' }
try {
  $models = @(Get-Json "$api/v1/models")
  $loaded = @($models | Where-Object { $_.status -eq 'loaded' } | ForEach-Object { $_.id } | Sort-Object -Unique)
  if ($loaded.Count -ge 6) { Add-Row '/v1/models loaded' 'PASS' "$($loaded.Count) distinct models loaded (of $($models.Count) configured roles)" }
  elseif ($loaded.Count -gt 0) { Add-Row '/v1/models loaded' 'FAIL' "only $($loaded.Count) loaded" }
  else { Add-Row '/v1/models loaded' 'FAIL' '0 loaded (prewarm missing for this API process)' }
} catch { Add-Row '/v1/models loaded' 'FAIL' 'no answer' }

# 7. GitHub quota (the /rate_limit endpoint is free) and token presence
try {
  $gh = Invoke-RestMethod -Uri 'https://api.github.com/rate_limit' -Headers @{ 'User-Agent' = 'batongate-preflight'; 'Accept' = 'application/vnd.github+json' } -TimeoutSec 15
  $rem = [int]$gh.resources.core.remaining; $lim = [int]$gh.resources.core.limit
  $reset = [DateTimeOffset]::FromUnixTimeSeconds([int64]$gh.resources.core.reset).ToLocalTime().ToString('HH:mm')
  $note = "GitHub core quota $rem/$lim left, resets $reset local (this machine's IP; the API container shares it)"
  if ($rem -le 0) { Add-Row 'GitHub quota' 'FAIL' "$note. PR-link beats will fail with rate_limited. Use pasted diffs or wait." }
  elseif ($rem -lt 12) { Add-Row 'GitHub quota' 'WARN' "$note. Each PR link costs 2. Keep to 2-3 links." }
  else { Add-Row 'GitHub quota' 'PASS' $note }
} catch { Add-Row 'GitHub quota' 'WARN' 'could not reach api.github.com (offline?). PR-link beats need it.' }
$tokenState = 'unset'
if ($env:GITHUB_TOKEN) { $tokenState = 'set (shell env)' }
elseif ((Get-EnvLen $EnvFile 'GITHUB_TOKEN') -gt 0) { $tokenState = 'set (.env)' }
if ($container) {
  $ct = (& docker exec $container sh -c 'echo ${#GITHUB_TOKEN}' 2>$null | Select-Object -First 1)
  if ("$ct" -match '^\d+$' -and [int]$ct -gt 0) { $tokenState = 'set (in container)' }
}
Add-Row 'GITHUB_TOKEN (optional)' 'INFO' "$tokenState. Unset means 60 requests/hour, which is enough for this demo."

# 8. SRE approver configured in the container? (lengths only; nothing is sent to the API, nothing is written to the ledger)
if ($container) {
  $out = (& docker exec $container sh -c 'echo ${#BATONGATE_APPROVER_ID} ${#BATONGATE_APPROVER_TOKEN} ${#BATONGATE_BUILDER_ID}' 2>$null | Select-Object -First 1)
  $p = "$out".Trim() -split ' '
  if ($p.Count -eq 3 -and [int]$p[0] -gt 0 -and [int]$p[1] -gt 0) {
    Add-Row 'SRE approval' 'INFO' 'approver id + token are set in the container: the approve beat is available (lengths only; builder id must differ from approver id).'
  } else {
    Add-Row 'SRE approval' 'INFO' "BATONGATE_APPROVER_ID/TOKEN not set in the container. Skip the approve beat, or enable it: demo\README.md section 'SRE approval'."
  }
}

# ---- print
Write-Host ''
Write-Host ("{0,-28} {1,-6} {2}" -f 'CHECK', 'STATUS', 'DETAIL')
Write-Host ('-' * 100)
foreach ($row in $rows) {
  $color = switch ($row.Status) { 'PASS' { 'Green' } 'FAIL' { 'Red' } 'WARN' { 'Yellow' } default { 'Gray' } }
  Write-Host ("{0,-28} {1,-6} {2}" -f $row.Check, $row.Status, $row.Detail) -ForegroundColor $color
}
$fails = @($rows | Where-Object { $_.Status -eq 'FAIL' }).Count
$warns = @($rows | Where-Object { $_.Status -eq 'WARN' }).Count
Write-Host ('-' * 100)
if ($fails -gt 0) { Write-Host "$fails FAIL, $warns WARN. Fix the FAIL rows before recording." -ForegroundColor Red; exit 1 }
Write-Host "All checks passed ($warns warning(s))." -ForegroundColor Green
exit 0
