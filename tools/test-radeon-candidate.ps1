#requires -Version 7.3
# Test the exact staged binaries locally. Never run on unreviewed downloads.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Stage,
    [Parameter(Mandatory)][string]$Version,
    [switch]$Signed,
    [ValidatePattern('^gfx[0-9a-f]+$')][string]$Arch = 'gfx1032',
    [string]$OutDir = (Join-Path ([IO.Path]::GetTempPath()) ('ba-qa-' + [guid]::NewGuid().ToString('N').Substring(0,8)))
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
$null = & "$PSScriptRoot/radeon-base.ps1" -Version $Version
if (git -C $root status --porcelain) { throw 'Test a clean, committed checkout.' }
$commit = git -C $root rev-parse HEAD
$nativeMode = if ($Signed) { 'signed' } else { 'stage' }
& python -I -B "$PSScriptRoot/windows_native.py" $nativeMode $Stage
$bin = (Resolve-Path -LiteralPath "$Stage/bin").Path
if (Test-Path -LiteralPath $OutDir) { throw 'Use a fresh GPU test directory.' }
$work = (New-Item -ItemType Directory -Path $OutDir).FullName
$prior = @{}
foreach ($name in 'BAKU_DAEMON_BIN','BAKU_RUNTIME_DIR','BAKU_STATE_DIR','BAKU_CONFIG','BAKU_LIB','BAKU_NO_DEFAULT_EXTENSIONS','BAKU_GPU') {
    $prior[$name] = [Environment]::GetEnvironmentVariable($name)
}
try {
    $env:BAKU_NO_DEFAULT_EXTENSIONS = '1'
    $env:BAKU_GPU = '1'
    $env:BAKU_DAEMON_BIN = "$bin\ba-daemon.exe"
    $env:BAKU_LIB = "$bin\baku.dll"
    $env:BAKU_STATE_DIR = "$work\state"
    $env:BAKU_CONFIG = "$work\config.json"
    if ([Text.Encoding]::UTF8.GetByteCount("$work\run") -le 55) { $env:BAKU_RUNTIME_DIR = "$work\run" }
    & "$PSScriptRoot/test-windows-build.ps1" -Bin $bin -Version $Version -Commit $commit
    $discovery = @'
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"release","version":"1"}}}
{"jsonrpc":"2.0","method":"notifications/initialized"}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
'@ | & "$bin/ba.exe" mcp | ForEach-Object { $_ | ConvertFrom-Json }
    $tools = ($discovery | Where-Object id -eq 2).result.tools.name
    if (!($discovery | Where-Object id -eq 1).result.serverInfo -or 'script_run' -notin $tools) {
        throw 'MCP initialization or tool discovery failed.'
    }
    $control = & "$PSScriptRoot/test-windows-hip.ps1" -Ba "$bin/ba.exe" -OutDir "$work/standard"
    $rt = & "$PSScriptRoot/test-windows-hip.ps1" -Ba "$bin/ba.exe" -OutDir "$work/hardware" -RequireRT
    if ($control.device -cne 'HIP' -or $rt.device -cne 'HIP' -or $rt.hiprt -cne $Arch) {
        throw "The release gate requires both modes and $Arch hardware dispatch."
    }
    [ordered]@{version=$Version; commit=$commit; architecture=$rt.hiprt; mcpTools=$tools.Count; standardMs=$control.ms; hardwareMs=$rt.ms
        dllSHA256=(Get-FileHash "$bin/baku.dll").Hash.ToLowerInvariant()
        nativeCommit=(Get-Content "$Stage/native.json" -Raw | ConvertFrom-Json).inputs.commit} |
        ConvertTo-Json | Set-Content -LiteralPath "$work/candidate.json"
    Write-Host "HIP and HIP RT passed for $commit. Results in $work"
} finally {
    foreach ($name in $prior.Keys) { [Environment]::SetEnvironmentVariable($name,$prior[$name]) }
}
