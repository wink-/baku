#requires -Version 7.3
# Run on a gfx1032 host with no second usable GPU. Use a trusted local build.
# Inject faults only into a new disposable copy. Keep output for inspection.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Stage,
    [Parameter(Mandatory)][string]$OutDir
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$source = (Resolve-Path -LiteralPath $Stage).Path
$dest = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutDir)
if ($dest.StartsWith($source + '\', [StringComparison]::OrdinalIgnoreCase) -or
    (Test-Path -LiteralPath $dest) -or [Text.Encoding]::UTF8.GetByteCount("$dest\run") -gt 55) {
    throw 'Choose a new short test path outside the package.'
}
$work = (New-Item -ItemType Directory -Path $dest).FullName
$copy = "$work\engine"
Copy-Item -LiteralPath $source -Destination $copy -Recurse
$kernels = "$copy\lib\5.3\scripts\addons_core\cycles\lib"
$standard = 'kernel_gfx1032.fatbin.zst'
$rt = 'kernel_rt_gfx1032.hipfb.zst'
$variant = (Get-Content -Raw -LiteralPath "$copy\build.json" | ConvertFrom-Json).variant
$checker = "$PSScriptRoot/windows_kernels.py"
& python -I $checker --check $kernels --variant $variant --library "$copy/bin/baku.dll"
$ba = "$copy\bin\ba.exe"
function Test-Refusal([string]$Leaf) {
    $PSNativeCommandUseErrorActionPreference = $false
    $finding = & python -I $checker --check $kernels --variant $variant 2>&1 | Out-String
    if (!$LASTEXITCODE -or !$finding.Contains($Leaf)) { throw "Staging gate missed $Leaf" }
    $id = 'bad-' + [guid]::NewGuid().ToString('N').Substring(0,8)
    $env:BAKU_HIPRT = if ($Leaf -eq $rt) { '1' } else { '0' }
    try {
        foreach ($device in 'GPU','CPU') {
            $params = @{engine='CYCLES'; device=$device; path="$work\$id-$device.png"; width=128;
                height=128; percentage=100; samples=2; attach='none'} | ConvertTo-Json -Compress
            $raw = & $ba --session $id render.frame --json $params 2>&1 | Out-String
            $code = $LASTEXITCODE
            $raw | Set-Content -LiteralPath "$work\$id-$device.json"
            $result = $raw | ConvertFrom-Json
            if ($device -eq 'GPU') {
                if (!$code -or $result.error.code -ne 'INVALID_STATE' -or !$result.error.message.Contains($Leaf)) {
                    throw "Expected an explicit GPU refusal for $Leaf. $raw"
                }
            } elseif ($code -or $result.device -ne 'CPU' -or $result.stats.is_blank -ne $false) {
                throw "Expected CPU rendering to survive damage to $Leaf. $raw"
            }
        }
    } finally {
        & $ba --session $id session.shutdown | Out-Null
    }
    Write-Host "Rejected $Leaf in the package and daemon. CPU render passed."
}
$prior = @{}
foreach ($key in 'BAKU_RUNTIME_DIR','BAKU_CONFIG','BAKU_STATE_DIR','BAKU_LIB','BAKU_DAEMON_BIN',
        'BAKU_GPU','BAKU_NO_DEFAULT_EXTENSIONS','BAKU_HIPRT') {
    $prior[$key] = [Environment]::GetEnvironmentVariable($key)
}
try {
    $env:BAKU_RUNTIME_DIR = "$work\run"
    $env:BAKU_CONFIG = "$work\config.json"
    $env:BAKU_STATE_DIR = "$work\state"
    $env:BAKU_LIB = "$copy\bin\baku.dll"
    $env:BAKU_DAEMON_BIN = "$copy\bin\ba-daemon.exe"
    $env:BAKU_GPU = '1'
    $env:BAKU_NO_DEFAULT_EXTENSIONS = '1'
    $bytes = [IO.File]::ReadAllBytes("$kernels\$rt")
    $bytes[34] = $bytes[34] -bxor 42
    [IO.File]::WriteAllBytes("$kernels\$rt", $bytes)
    Test-Refusal $rt
    # Explicit standard HIP must remain usable without a valid RT image.
    $null = & "$PSScriptRoot/test-windows-hip.ps1" -Ba $ba -OutDir "$work\standard"
    Copy-Item -LiteralPath "$source\lib\5.3\scripts\addons_core\cycles\lib\$rt" -Destination $kernels -Force
    Move-Item -LiteralPath "$kernels\$standard" -Destination $work
    Test-Refusal $standard
} finally {
    foreach ($key in $prior.Keys) { [Environment]::SetEnvironmentVariable($key, $prior[$key]) }
}
