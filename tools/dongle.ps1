# Helper for this specific owner's adapter. No arguments means read-only status.
[CmdletBinding()]
param(
    [ValidateSet('status','test','auth-test','install')]
    [string]$Action = 'status',
    [string]$Image,
    [switch]$OverwriteInactive
)
$ErrorActionPreference = 'Stop'
$gauge = Split-Path $PSScriptRoot -Parent
$python = Join-Path $gauge '.venv\Scripts\python.exe'
$tool = Join-Path $PSScriptRoot 'c3_update.py'
$device = (Get-Content -LiteralPath (Join-Path $gauge 'private\c3-address.txt') -Raw).Trim()
$paramsForUpdate = @($tool, $Action, '--address', $device)
if ($Action -ne 'status') {
    if (!$Image -and $Action -eq 'install') { throw 'Choose the trusted C3 app .bin using -Image.' }
    if (!$Image) { $Image = Join-Path $gauge 'build\c3-ota\tt8s-c3-2.0.bin' }
    $paramsForUpdate += (Resolve-Path -LiteralPath $Image).Path
}
if ($Action -eq 'install') {
    if (!$OverwriteInactive) { throw 'Installing replaces the inactive app. To proceed add -OverwriteInactive.' }
    $paramsForUpdate += '--overwrite-inactive'
}
& $python @paramsForUpdate
if ($LASTEXITCODE -ne 0) { throw 'Dongle command did not complete. Read status before trying another update.' }
