#requires -Version 7.3
# Build release assets locally from the signed engine. The kit signs its launcher.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Engine,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [Parameter(Mandatory)][string]$BlenderZip,
    [Parameter(Mandatory)][string]$Out,
    [Parameter(Mandatory)][string]$Version
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
$dir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
$pin = & "$PSScriptRoot/radeon-base.ps1" -Version $Version
$name = "baku-$version-windows-x64"
if (Test-Path -LiteralPath $dir) { throw 'Choose a new output directory.' }
if ((Get-FileHash -LiteralPath $Engine).Hash -ne $Sha256) { throw 'Unexpected engine archive.' }
if ((Get-FileHash -LiteralPath $BlenderZip).Hash -ne '3ac567a63d59d9934f7b9213bfb27ba05760e1fb366f8f55c381573ec3eabfa8') {
    throw 'Expected the pinned Blender 5.3.0 Windows x64 archive.'
}
if (git -C $root status --porcelain) { throw 'Commit the release files before packaging.' }
$commit = git -C $root rev-parse HEAD
& python -I "$PSScriptRoot/windows_kernels.py" --archive $Engine --variant full
$stage = Join-Path $dir 'portable'
[IO.Compression.ZipFile]::ExtractToDirectory((Resolve-Path -LiteralPath $Engine).Path, $stage)
foreach ($file in 'bin/ba.exe','bin/ba-daemon.exe','bin/baku.dll','bin/hiprt0200564.dll',
    'bin/OpenImageDenoise_device_hip.dll','lib/license/ufbx-write-LICENSE.txt','LICENSE') {
    if (!(Test-Path -LiteralPath "$stage/$file" -PathType Leaf)) { throw "Missing $file" }
}
# Verify the actual CLI and daemon, not just the checkout used for packaging.
# Only run this packager on a trusted local build, never on a downloaded kit.
& "$PSScriptRoot/sign-hiprt.ps1" -Stage $stage -CheckOnly
& "$PSScriptRoot/test-radeon-candidate.ps1" -Stage $stage -Version $Version -OutDir "$dir/gpu"
$kernels = "$stage/lib/5.3/scripts/addons_core/cycles/lib"
$arches = @(Get-ChildItem -LiteralPath $kernels -Filter 'kernel_gfx*.fatbin.zst' -File | ForEach-Object {
    $_.Name -replace '^kernel_|\.fatbin\.zst$',''
} | Sort-Object)
if ($arches.Count -ne 19 -or 'gfx1032' -notin $arches) { throw 'Unexpected AMD kernel set.' }
foreach ($arch in $arches) {
    if (!(Test-Path -LiteralPath "$kernels/kernel_rt_$arch.hipfb.zst" -PathType Leaf)) { throw "Missing RT kernel for $arch" }
}
$licenses = Join-Path $stage 'lib/license/blender'
[IO.Directory]::CreateDirectory($licenses) | Out-Null
tar.exe -xf $BlenderZip -C $licenses --strip-components 2 'blender-5.3.0-windows-x64/license'
if (!(Test-Path -LiteralPath "$licenses/spdx/GPL-3.0-or-later.txt")) { throw 'Blender notices missing.' }
Copy-Item -LiteralPath "$root/HIPRT.md" -Destination "$stage/README.md"
Copy-Item -LiteralPath "$root/examples/espresso.js","$root/SECURITY.md","$root/WINDOWS-SOURCES.md","$PSScriptRoot/test-windows-hip.ps1","$PSScriptRoot/check-radeon.ps1" -Destination $stage
[ordered]@{
    version = $version
    source = "https://github.com/wink-/baku/tree/$commit"
    base = $pin.commit
    engine = $Sha256.ToLowerInvariant()
    cargoLock = (Get-FileHash -LiteralPath "$root/Cargo.lock").Hash.ToLowerInvariant()
    signerSHA256 = (Get-Content -LiteralPath "$PSScriptRoot/hiprt-signer.sha256" -Raw).Trim()
    amdKernels = $arches
} | ConvertTo-Json | Set-Content -LiteralPath "$stage/build.json"
$portable = Join-Path $dir "$name.zip"
$kit = Join-Path $dir "$name-kit.zip"
[IO.Compression.ZipFile]::CreateFromDirectory($stage, $portable, 'Optimal', $false)
$hash = (Get-FileHash -LiteralPath $portable).Hash.ToLowerInvariant()
& "$PSScriptRoot/pack-hiprt.ps1" -Archive $portable -Sha256 $hash -Out $kit
@("$hash  $name.zip", (Get-Content -LiteralPath "$kit.sha256")) | Set-Content -LiteralPath "$dir/SHA256SUMS" -Encoding ascii
Get-Content -LiteralPath "$dir/SHA256SUMS"
