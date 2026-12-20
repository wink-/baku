#requires -Version 7.3
# Wrap a trusted, already tested Windows HIP RT engine in a self-contained local kit.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [Parameter(Mandatory)][string]$Out
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (!$IsWindows) { throw 'Package the Windows launcher on Windows.' }
$repo = Split-Path $PSScriptRoot -Parent
$outPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
if ((Test-Path -LiteralPath $outPath) -or (Test-Path -LiteralPath "$outPath.sha256")) {
    throw 'Choose a fresh output path.'
}
$source = (Resolve-Path -LiteralPath $Archive).Path
if ((Get-FileHash -LiteralPath $source).Hash -ne $Sha256) { throw 'Engine SHA-256 mismatch.' }
if ((git -C $repo rev-parse --is-shallow-repository) -ne 'false' -or
    (git -C $repo status --porcelain)) { throw 'Use a complete, clean checkout to include source history.' }
$branch = git -C $repo symbolic-ref HEAD
$commit = git -C $repo rev-parse HEAD
$refs = @('HEAD', $branch)
$pin = & "$PSScriptRoot/radeon-base.ps1"
$tag = "refs/tags/$($pin.tag)"
if (git -C $repo for-each-ref --format='%(refname)' $tag) { $refs += $tag }
if (git -C $repo for-each-ref --format='%(refname)' refs/keep/pr-384) { $refs += 'refs/keep/pr-384' }
$parent = Split-Path $outPath -Parent
$work = Join-Path $parent ('build-' + [guid]::NewGuid().ToString('N'))
$kit = Join-Path $work 'kit'
[IO.Directory]::CreateDirectory($kit) | Out-Null
. "$PSScriptRoot/msvc.ps1"
Push-Location -LiteralPath $work
try {
    cl.exe /nologo /std:c++17 /O2 /W4 /WX /EHsc /MT /Brepro /Fe:hiprt-launcher.exe "$PSScriptRoot/hiprt-launcher.cpp" /link /Brepro
    & "$PSScriptRoot/sign-hiprt.ps1" -Launcher "$work/hiprt-launcher.exe"
    Copy-Item -LiteralPath 'hiprt-launcher.exe',"$PSScriptRoot/install-hiprt.ps1","$PSScriptRoot/test-windows-hip.ps1","$PSScriptRoot/check-radeon.ps1",
        "$repo/LICENSE","$repo/SECURITY.md","$repo/WINDOWS-SOURCES.md","$repo/examples/espresso.js" -Destination $kit
    Copy-Item -LiteralPath "$repo/HIPRT.md" -Destination "$kit/README.md"
    Copy-Item -LiteralPath $source -Destination "$kit/baku-hiprt.zip"
    if ((Get-FileHash -LiteralPath "$kit/baku-hiprt.zip").Hash -ne $Sha256) { throw 'Staged engine hash mismatch.' }
    git -C $repo bundle create "$kit/baku.bundle" @refs
    [ordered]@{
        commit = $commit
        branch = $branch
        archive = $Sha256.ToLowerInvariant()
        signerSHA256 = (Get-Content -LiteralPath "$PSScriptRoot/hiprt-signer.sha256" -Raw).Trim()
        launcher = (Get-FileHash -LiteralPath "$kit/hiprt-launcher.exe").Hash.ToLowerInvariant()
        bundle = (Get-FileHash -LiteralPath "$kit/baku.bundle").Hash.ToLowerInvariant()
    } | ConvertTo-Json | Set-Content -LiteralPath "$kit/hiprt.json"
    [IO.Compression.ZipFile]::CreateFromDirectory($kit, "$work/kit.zip", 'NoCompression', $false)
    [IO.File]::Move("$work/kit.zip", $outPath)
    $hash = (Get-FileHash -LiteralPath $outPath).Hash.ToLowerInvariant()
    "$hash  $(Split-Path $outPath -Leaf)" | Set-Content -LiteralPath "$outPath.sha256"
    Write-Output "$hash  $outPath"
} finally {
    Pop-Location
    # This GUID folder contains only files the packager created in this invocation.
    $resolved = (Resolve-Path -LiteralPath $work).Path
    if ((Split-Path $resolved -Parent) -eq $parent -and (Split-Path $resolved -Leaf) -match '^build-[0-9a-f]{32}$') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
