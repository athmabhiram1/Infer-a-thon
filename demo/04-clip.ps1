<#
.SYNOPSIS
  Puts one recording-day item on the clipboard so you can paste it into the page without typing.
  Prints only the item name and a character count. Reads files under demo\ only. No secrets, no network.
.PARAMETER What
  PrGreen | PrRed          the two PR links (fastapi#16802, fastapi#11560)
  CartDiff                 demo\diffs\cart-change.diff
  SreServices | SreSlices  the FIXED manifests (demo\sre\services-fixed.yaml, demo\sre\endpointslices-fixed.yaml)
  Forged                   demo\bundles\run-evidence-FORGED.json
  The approver id and token are not offered here on purpose: type them into the two password boxes
  (they show dots), or paste them from your own password manager.
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File demo\04-clip.ps1 -What PrGreen
#>
param(
  [Parameter(Mandatory = $true)]
  [ValidateSet('PrGreen', 'PrRed', 'CartDiff', 'SreServices', 'SreSlices', 'Forged')]
  [string]$What
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
function Read-Raw([string]$rel) { return [IO.File]::ReadAllText((Join-Path $repo $rel), (New-Object Text.UTF8Encoding($false))) }
$text = switch ($What) {
  'PrGreen' { 'https://github.com/fastapi/fastapi/pull/16802' }
  'PrRed' { 'https://github.com/fastapi/fastapi/pull/11560' }
  'CartDiff' { Read-Raw 'demo\diffs\cart-change.diff' }
  'SreServices' { Read-Raw 'demo\sre\services-fixed.yaml' }
  'SreSlices' { Read-Raw 'demo\sre\endpointslices-fixed.yaml' }
  'Forged' { Read-Raw 'demo\bundles\run-evidence-FORGED.json' }
}
Set-Clipboard -Value $text
Write-Host ("Copied {0} ({1} chars). Paste with Ctrl+V." -f $What, $text.Length) -ForegroundColor Green