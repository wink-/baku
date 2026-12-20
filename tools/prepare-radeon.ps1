#requires -Version 7.3
# From a reviewed local checkout, stage a candidate. No credentials or publishing.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Out,
    [ValidateRange(1,2147483647)][int]$Revision = 1,
    [string]$LibDir = $env:BAKU_LIB_DIR
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
$pin = & "$PSScriptRoot/radeon-base.ps1"
$version = "$($pin.tag.Substring(1))-hiprt.$Revision"
if (git -C $root status --porcelain) { throw 'Commit the candidate before staging.' }
if (git -C $root tag --list "v$version") { throw "v$version exists. Use a fresh revision." }
if (Test-Path -LiteralPath $Out) { throw 'Use a new output folder.' }
if (!$LibDir) { throw 'Provide the reviewed Blender build via -LibDir or BAKU_LIB_DIR.' }
$dir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
$stage = Join-Path $dir "stage/baku-$version-windows-x64"
$priorVersion = $env:BAKU_VERSION
$priorLib = $env:BAKU_LIB_DIR
try {
    python "$PSScriptRoot/audit-windows.py"
    & "$PSScriptRoot/release-build.ps1" -Out $dir -Version $version -LibDir $LibDir -StageOnly
    & "$PSScriptRoot/test-radeon-candidate.ps1" -Stage $stage -Version $version -OutDir "$dir/gpu"
    Write-Host "Candidate $version passed. Inspect the results before signing $stage."
} finally {
    $env:BAKU_VERSION = $priorVersion
    $env:BAKU_LIB_DIR = $priorLib
}
