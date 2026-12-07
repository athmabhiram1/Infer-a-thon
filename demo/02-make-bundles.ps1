<#
.SYNOPSIS
  Regenerates demo/bundles/*.json from the LIVE BatonGate API, then verifies each one
  with POST /v1/verify and writes the real outcomes to bundles/EXPECTED.md.

.DESCRIPTION
  Files written (UTF-8, no BOM):
    decision-<id>-GREEN.json   latest GREEN decision bundle (GET /v1/decisions/{id}/bundle)
    decision-<id>-RED.json     latest RED decision bundle
    decision-TAMPERED.json     the GREEN bundle with ONE field changed (verdict GREEN -> RED)
    run-evidence-live.json     GET /v1/evidence/run
    run-evidence-FORGED.json   the forged payload used in tests/test_verify_routes.py
    EXPECTED.md                what the Verify page must show, recorded from real POSTs

  Bundles are valid only against the ledger that issued them (the API verifies against its own
  WORM ledger). Re-run this script after the ledger is reset. Costs no SIE credits and no
  GitHub calls. Prints no secrets (the API never returns any).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File demo\02-make-bundles.ps1            # default API port 8000; add -ApiPort 8001 if you moved it
#>
param(
  [int]$ApiPort = 8000,
  [string]$OutDir = (Join-Path $PSScriptRoot 'bundles')
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$base = "http://localhost:$ApiPort"
$utf8 = New-Object System.Text.UTF8Encoding($false)   # no BOM

function Get-Raw([string]$path) {
  # Read raw bytes and decode as UTF-8 (PowerShell 5 would decode a charset-less JSON body as Latin-1).
  $r = Invoke-WebRequest -Uri "$base$path" -UseBasicParsing -TimeoutSec 30
  return $utf8.GetString($r.RawContentStream.ToArray())
}
function Post-Verify([string]$json) {
  $bytes = $utf8.GetBytes($json)
  try {
    $r = Invoke-WebRequest -Uri "$base/v1/verify" -Method Post -Body $bytes -ContentType 'application/json; charset=utf-8' -UseBasicParsing -TimeoutSec 30
    return ($utf8.GetString($r.RawContentStream.ToArray()) | ConvertFrom-Json)
  } catch {
    throw "POST /v1/verify failed: $($_.Exception.Message)"
  }
}

try { $health = Invoke-RestMethod "$base/healthz" -TimeoutSec 10 } catch { throw "API not reachable at $base. Start it (01-start.ps1) or pass -ApiPort." }

New-Item -ItemType Directory -Force $OutDir | Out-Null
# remove earlier generated decision bundles so stale ids never linger
Get-ChildItem $OutDir -Filter 'decision-*.json' -ErrorAction SilentlyContinue | Remove-Item -Force

# 1) pick the newest GREEN and RED gate decisions
$list = (Get-Raw '/v1/decisions?limit=200') | ConvertFrom-Json
$green = $list.items | Where-Object { $_.verdict -eq 'GREEN' } | Select-Object -First 1
$red = $list.items | Where-Object { $_.verdict -eq 'RED' } | Select-Object -First 1
if (-not $green -or -not $red) { throw 'The ledger needs at least one GREEN and one RED gate decision. Run the Cockpit demo PRs first.' }

$files = [ordered]@{}
$greenName = "decision-$($green.evidence_id)-GREEN.json"
$redName = "decision-$($red.evidence_id)-RED.json"
$greenRaw = Get-Raw "/v1/decisions/$($green.evidence_id)/bundle"
$redRaw = Get-Raw "/v1/decisions/$($red.evidence_id)/bundle"
[IO.File]::WriteAllText((Join-Path $OutDir $greenName), $greenRaw, $utf8)
[IO.File]::WriteAllText((Join-Path $OutDir $redName), $redRaw, $utf8)

# 2) tamper: change exactly one field (top-level verdict GREEN -> RED), leave everything else byte-identical
$rx = New-Object System.Text.RegularExpressions.Regex('"verdict"\s*:\s*"GREEN"')
if (-not $rx.IsMatch($greenRaw)) { throw 'Could not find "verdict": "GREEN" in the GREEN bundle.' }
$tampered = $rx.Replace($greenRaw, '"verdict": "RED"', 1)
[IO.File]::WriteAllText((Join-Path $OutDir 'decision-TAMPERED.json'), $tampered, $utf8)

# 3) run evidence: live, and the forged payload from tests/test_verify_routes.py (FORGED)
$liveEv = Get-Raw '/v1/evidence/run'
[IO.File]::WriteAllText((Join-Path $OutDir 'run-evidence-live.json'), $liveEv, $utf8)
$forged = @'
{
  "run_id": "fake",
  "sie_server": {},
  "models": [],
  "guards": [],
  "metering_sample": null,
  "worm": { "path": "x", "entries": 999, "chain_valid": true, "head_hash": "deadbeef" },
  "demo": [ { "action": "GREEN" }, { "action": "RED" }, { "action": "SRE" } ],
  "warm_ms": 1,
  "verdict": "PASS"
}
'@
[IO.File]::WriteAllText((Join-Path $OutDir 'run-evidence-FORGED.json'), $forged, $utf8)

# 4) really POST each one and record the outcome
$cases = @(
  @{ file = $greenName;                     intent = 'Real GREEN decision bundle (untouched)';            should = 'PASS' },
  @{ file = $redName;                       intent = 'Real RED decision bundle (untouched)';              should = 'PASS' },
  @{ file = 'decision-TAMPERED.json';       intent = 'GREEN bundle with verdict edited to RED';           should = 'FAIL' },
  @{ file = 'run-evidence-live.json';       intent = 'Live run evidence from GET /v1/evidence/run';       should = 'PASS' },
  @{ file = 'run-evidence-FORGED.json';     intent = 'Forged run evidence (fake worm head, 999 entries)'; should = 'FAIL' }
)
$now = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$md = New-Object System.Text.StringBuilder
[void]$md.AppendLine('# Expected results on the Verify page')
[void]$md.AppendLine('')
[void]$md.AppendLine("Generated by 02-make-bundles.ps1 on $now (UTC) against $base. Every outcome below was recorded from a real POST /v1/verify, not written by hand.")
[void]$md.AppendLine('These files stay valid only while the API ledger that issued them persists. If a PASS file shows FAIL on `ledger-entry`, run `02-make-bundles.ps1` again.')
[void]$md.AppendLine('')
[void]$md.AppendLine('| File | What it is | Verify page must show | Failed checks | Warnings | API summary |')
[void]$md.AppendLine('|---|---|---|---|---|---|')
$mismatch = @()
$detail = New-Object System.Text.StringBuilder
foreach ($c in $cases) {
  $raw = [IO.File]::ReadAllText((Join-Path $OutDir $c.file), $utf8)
  $res = Post-Verify $raw
  $actual = if ($res.pass) { 'PASS' } else { 'FAIL' }
  $failed = @($res.checks | Where-Object { $_.status -eq 'fail' } | ForEach-Object { $_.id }) -join ', '
  $warn = @($res.checks | Where-Object { $_.status -eq 'warn' } | ForEach-Object { $_.id }) -join ', '
  if (-not $failed) { $failed = '-' }
  if (-not $warn) { $warn = '-' }
  [void]$md.AppendLine("| ``$($c.file)`` | $($c.intent) | **$actual** ($($res.kind)) | $failed | $warn | $($res.summary) |")
  if ($actual -ne $c.should) { $mismatch += "$($c.file): expected $($c.should), got $actual" }
  [void]$detail.AppendLine("### $($c.file)")
  [void]$detail.AppendLine('')
  [void]$detail.AppendLine('| check | status | detail |')
  [void]$detail.AppendLine('|---|---|---|')
  foreach ($k in $res.checks) { [void]$detail.AppendLine("| $($k.id) | $($k.status) | $(($k.detail -replace '\|','/'))|") }
  [void]$detail.AppendLine('')
  Write-Host ("{0,-62} {1}  {2}" -f $c.file, $actual, $res.summary)
}
[void]$md.AppendLine('')
[void]$md.AppendLine('`warn` on `signature` means the bundle is unsigned (no cosign on this machine). The page flags it and does not fail it. Say so out loud; do not call the bundle "signed".')
[void]$md.AppendLine('')
[void]$md.AppendLine('The FAIL on the tampered bundle names the failed check. In the Verify page the "Tamper with it" button flips GREEN<->RED in the text box, which fails the same way as `decision-TAMPERED.json`.')
[void]$md.AppendLine('')
[void]$md.AppendLine('## Per-check detail (as returned by the API)')
[void]$md.AppendLine('')
[void]$md.Append($detail.ToString())
[IO.File]::WriteAllText((Join-Path $OutDir 'EXPECTED.md'), $md.ToString().Replace("
", "
"), $utf8)   # LF endings like the JSON files

if ($mismatch.Count -gt 0) {
  Write-Host ''
  $mismatch | ForEach-Object { Write-Host "UNEXPECTED: $_" -ForegroundColor Red }
  exit 1
}
Write-Host ''
Write-Host "Wrote $OutDir ($($cases.Count) files + EXPECTED.md). All outcomes matched intent."
exit 0
