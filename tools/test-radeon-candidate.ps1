#requires -Version 7.3
# Test the exact staged binaries locally. Never run on unreviewed downloads.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Stage,
    [Parameter(Mandatory)][string]$Version,
    [string]$OutDir = (Join-Path ([IO.Path]::GetTempPath()) ('ba-qa-' + [guid]::NewGuid().ToString('N').Substring(0,8)))
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
$null = & "$PSScriptRoot/radeon-base.ps1" -Version $Version
if (git -C $root status --porcelain) { throw 'Test a clean, committed checkout.' }
$commit = git -C $root rev-parse HEAD
$bin = (Resolve-Path -LiteralPath "$Stage/bin").Path
if (Test-Path -LiteralPath $OutDir) { throw 'Use a fresh GPU test directory.' }
$work = (New-Item -ItemType Directory -Path $OutDir).FullName
$prior = @{}
foreach ($name in 'BAKU_DAEMON_BIN','BAKU_RUNTIME_DIR','BAKU_STATE_DIR','BAKU_CONFIG','BAKU_LIB') {
    $prior[$name] = [Environment]::GetEnvironmentVariable($name)
}
try {
    $env:BAKU_DAEMON_BIN = "$bin\ba-daemon.exe"
    $env:BAKU_LIB = "$bin\baku.dll"
    $env:BAKU_STATE_DIR = "$work\state"
    $env:BAKU_CONFIG = "$work\config.json"
    if ([Text.Encoding]::UTF8.GetByteCount("$work\run") -le 55) { $env:BAKU_RUNTIME_DIR = "$work\run" }
    & "$PSScriptRoot/test-windows-build.ps1" -Bin $bin -Version $Version -Commit $commit
    $control = & "$PSScriptRoot/test-windows-hip.ps1" -Ba "$bin/ba.exe" -OutDir "$work/standard"
    $rt = & "$PSScriptRoot/test-windows-hip.ps1" -Ba "$bin/ba.exe" -OutDir "$work/hardware" -RequireRT
    if ($control.device -cne 'HIP' -or $rt.device -cne 'HIP' -or $rt.hiprt -cne 'gfx1032') {
        throw 'The release gate requires both modes and RX 6600 XT (gfx1032) hardware dispatch.'
    }
    [ordered]@{version=$Version; commit=$commit; architecture=$rt.hiprt; standardMs=$control.ms; hardwareMs=$rt.ms} |
        ConvertTo-Json | Set-Content -LiteralPath "$work/candidate.json"
    Write-Host "HIP and HIP RT passed for $commit. Results in $work"
} finally {
    foreach ($name in $prior.Keys) { [Environment]::SetEnvironmentVariable($name,$prior[$name]) }
}
