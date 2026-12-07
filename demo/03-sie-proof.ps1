<#
.SYNOPSIS
  Terminal "SIE proof" for the video: shows which SIE models the running API loaded and the SIE metering
  recorded on the latest gate decisions. Read-only: no SIE calls, no GitHub calls, no ledger writes, no secrets.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File demo\03-sie-proof.ps1                 # API on 8000
  powershell -ExecutionPolicy Bypass -File demo\03-sie-proof.ps1 -ApiPort 8001   # if you moved the API
#>
param([int]$ApiPort = 8000)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$api = "http://localhost:$ApiPort"
$utf8 = New-Object System.Text.UTF8Encoding($false)
function Get-Json([string]$p) {
  $r = Invoke-WebRequest -Uri "$api$p" -UseBasicParsing -TimeoutSec 15
  return ($utf8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
}
$h = Get-Json '/healthz'
Write-Host ''
Write-Host "GET $api/healthz   (prewarm receipt: one real SIE call per model, tied to this API process)" -ForegroundColor Cyan
Write-Host ("  loaded={0}  warm_ms={1}  models={2}" -f $h.loaded, $h.warm_ms, @($h.prewarm_models).Count)
$h.prewarm_models | ForEach-Object { Write-Host "  - $_" }

Write-Host ''
Write-Host "GET $api/v1/models   (status comes from the prewarm receipt, never hardcoded)" -ForegroundColor Cyan
Get-Json '/v1/models' | Sort-Object group, role | Select-Object @{n = 'model'; e = { $_.id } }, role, sie_call, group, status | Format-Table -AutoSize | Out-String -Width 160 | Write-Host

Write-Host "GET $api/v1/_debug/recent   (SIE request metadata + metering for the newest gate runs; secrets are never included)" -ForegroundColor Cyan
$rows = @((Get-Json '/v1/_debug/recent').requests)
if ($rows.Count -eq 0) {
  Write-Host '  (empty: the API restarted. Run a gate in the Cockpit first, then re-run this.)'
} else {
  $rows | Select-Object -Last 3 | ForEach-Object {
    $calls = @($_.metering.calls)
    $credits = ($calls | ForEach-Object { $_.credits_debited } | Measure-Object -Sum).Sum
    Write-Host ("  {0}  {1,-6}  served_by={2}  latency={3} ms  SIE calls metered={4}  credits_debited={5}" -f $_.id, $_.verdict, $_.served_by, $_.latency, $calls.Count, $credits)
  }
  Write-Host '  served_by is copied from the SIE response metadata; null/empty when SIE did not report it.'
}
Write-Host ''
