#requires -Version 7.3
# Maintainer entry point. Release signs locally. No command pushes or publishes.
[CmdletBinding()]
param(
    [Parameter(Mandatory,Position=0)][ValidateSet('sync','test','release')][string]$Action,
    [switch]$Dev,
    [string]$Out,
    [ValidateRange(1,2147483647)][int]$Revision = 1,
    [string]$LibDir = $env:BAKU_LIB_DIR,
    [string]$BlenderArchive,
    [switch]$Offline,
    [string]$Tsa,
    [string]$Osslsigncode = 'osslsigncode',
    [ValidatePattern('^gfx[0-9a-f]+$')][string]$Arch = 'gfx1032'
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
if ($Action -eq 'sync') {
    if ($Offline) { throw 'Sync needs read access to GitHub.' }
    if ($BlenderArchive) {
        if (!$Dev) { throw 'Use sync -Dev to test the merged patch set.' }
        $BlenderArchive = (Resolve-Path -LiteralPath $BlenderArchive).Path
    }
    Push-Location $root
    try {
        if ($Dev -and $BlenderArchive) {
            . "$PSScriptRoot/msvc.ps1"
            python -I -B tools/radeon_sync.py --dev --blender-archive $BlenderArchive
        } elseif ($Dev) { python -I -B tools/radeon_sync.py --dev }
        else {
            python -I -B tools/radeon_sync.py
            python -I -B tools/upstream_windows.py --latest
        }
    } finally { Pop-Location }
    return
}
if ($Dev) { throw '-Dev is only for a sync preview.' }
$sign = $Action -eq 'release'
if ($sign) {
    if ($Offline -or !$BlenderArchive -or !$Tsa) {
        throw 'Local signing requires the online audit, -BlenderArchive and -Tsa (trusted PEM CA bundle).'
    }
    $Tsa = (Resolve-Path -LiteralPath $Tsa).Path
    $Osslsigncode = (Get-Command $Osslsigncode -CommandType Application -ErrorAction Stop).Source
}
$pin = & "$PSScriptRoot/radeon-base.ps1"
$version = "$($pin.tag.Substring(1))-hiprt.$Revision"
if (git -C $root status --porcelain) { throw 'Commit the candidate before staging.' }
if (git -C $root tag --list "v$version") { throw "v$version exists. Use a fresh revision." }
if (!$Out -or (Test-Path -LiteralPath $Out)) { throw 'Use a new output folder with -Out.' }
if (!$LibDir) { throw 'Supply the reviewed native build via -LibDir or BAKU_LIB_DIR.' }
$dir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
if ([Text.Encoding]::UTF8.GetByteCount("$dir\negative\run") -gt 55) { throw 'Use a short path for Windows worker sockets.' }
$name = "baku-$version-windows-x64"
$stage = "$dir\stage\$name"
$priorVersion, $priorLib, $priorOffline = $env:BAKU_VERSION, $env:BAKU_LIB_DIR, $env:CARGO_NET_OFFLINE
try {
    . "$PSScriptRoot/msvc.ps1"
    if ($Offline) { $env:CARGO_NET_OFFLINE = 'true' }
    else { python -B "$PSScriptRoot/audit-windows.py" }
    if ($BlenderArchive) { python -I -B "$PSScriptRoot/check_windows_patches.py" $BlenderArchive }
    foreach ($suite in 'radeon_sync','upstream_windows','windows_native','windows_kernels') {
        python -B "$PSScriptRoot/test_$suite.py"
    }
    & "$PSScriptRoot/release-build.ps1" -Out $dir -Version $version -LibDir $LibDir -StageOnly
    & "$PSScriptRoot/test-radeon-candidate.ps1" -Stage $stage -Version $version -Arch $Arch -OutDir "$dir/gpu"
    & "$PSScriptRoot/test-windows-kernel-guard.ps1" -Stage $stage -Arch $Arch -OutDir "$dir/negative"
    if ($sign) {
        & "$PSScriptRoot/sign-hiprt.ps1" -Stage $stage -Version $version -SkipProbe
        & "$PSScriptRoot/sign-hiprt.ps1" -Stage $stage -CheckOnly
    }
    & "$PSScriptRoot/release-build.ps1" -Out $dir -Version $version -Pack -Signed:$sign
    $assets = (New-Item -ItemType Directory -Path "$dir\assets").FullName
    Move-Item -LiteralPath "$dir\$name.zip" -Destination $assets
    $zip = "$assets\$name.zip"
    $digest = (Get-FileHash -LiteralPath $zip).Hash.ToLowerInvariant()
    "$digest  $name.zip" | Set-Content -LiteralPath "$assets\SHA256SUMS" -Encoding ascii
    $verify = "$PSScriptRoot/verify-windows-amd.py"
    if ($sign) {
        python -I -B $verify $assets --version $version --out "$dir/verified" --tsa $Tsa --osslsigncode $Osslsigncode
    } else {
        python -I -B $verify $assets --version $version --candidate
    }
    # Exercise the actual local ZIP in a new prefix, with no dependence on the staging tree.
    $unpacked = (New-Item -ItemType Directory -Path "$dir\unpacked").FullName
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $unpacked)
    & "$PSScriptRoot/test-radeon-candidate.ps1" -Stage $unpacked -Version $version -Arch $Arch -Signed:$sign -OutDir "$dir/zip-gpu"
    [ordered]@{zip="$name.zip"; sha256=$digest; bytes=(Get-Item -LiteralPath $zip).Length
        signed=$sign; audit=!$Offline; patches=[bool]$BlenderArchive; kernelRefusal=$true
        gpu=(Get-Content "$dir/zip-gpu/candidate.json" -Raw | ConvertFrom-Json)} |
        ConvertTo-Json -Depth 5 | Set-Content -LiteralPath "$dir/report.json"
    Write-Host "$Action passed. Review $dir\report.json and $assets locally."
} finally {
    $env:BAKU_VERSION, $env:BAKU_LIB_DIR, $env:CARGO_NET_OFFLINE = $priorVersion, $priorLib, $priorOffline
}
