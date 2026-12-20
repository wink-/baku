#requires -Version 7.3
# Install a trusted local kit. Never replace a different ba, change PATH or write
# machine settings. The manifest detects corruption, it is not a signature.
[CmdletBinding()]
param([string]$Kit = $PSScriptRoot)
$ErrorActionPreference = 'Stop'
if (!$IsWindows -or ![Environment]::Is64BitOperatingSystem) { throw 'Use Windows x64.' }

$kitPath = (Resolve-Path -LiteralPath $Kit).Path
$manifest = Get-Content -Raw -LiteralPath "$kitPath/hiprt.json" | ConvertFrom-Json
$archive = Join-Path $kitPath 'baku-hiprt.zip'
$launcher = Join-Path $kitPath 'hiprt-launcher.exe'
$prefix = Join-Path $env:LOCALAPPDATA 'Programs\Baku-HIPRT'
$bin = Join-Path $HOME '.local\bin'
$command = Join-Path $bin 'ba.exe'

function Assert-RegularPath([string]$Path) {
    $item = Get-Item -Force -LiteralPath $Path -ErrorAction SilentlyContinue
    if ($item -and ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Refusing a redirected installation path at $Path"
    }
}

function Assert-PackageFile([string]$Path, [string]$Digest) {
    Assert-RegularPath $Path
    if ($Digest -notmatch '^[a-f0-9]{64}$' -or (Get-FileHash -LiteralPath $Path).Hash -ne $Digest) {
        throw "Unexpected file contents at $Path"
    }
}

function Assert-SameInstall([string]$Root) {
    # Check the whole tree before activating a new installation or reusing one.
    Assert-RegularPath $Root
    $files = Get-ChildItem -LiteralPath $Root -Recurse -Force
    if ($files | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
        throw "Refusing to follow links in $Root"
    }
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    try {
        $entries = @($zip.Entries | Where-Object Name)
        if (@($files | Where-Object { !$_.PSIsContainer }).Count -ne $entries.Count) {
            throw "Installation differs from this kit at $Root"
        }
        foreach ($entry in $entries) {
            $stream = $entry.Open()
            try { $digest = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream)) }
            finally { $stream.Dispose() }
            Assert-PackageFile (Join-Path $Root $entry.FullName) $digest
        }
    } finally { $zip.Dispose() }
}

# Use the same input bytes throughout validation, extraction and copying.
# The published outer ZIP must be verified independently before running this script.
$archiveLock = $launcherLock = $null
try {
    $archiveLock = [IO.File]::OpenRead($archive)
    $launcherLock = [IO.File]::OpenRead($launcher)
    Assert-PackageFile $launcher $manifest.launcher
    Assert-PackageFile $archive $manifest.archive
    $signature = Get-AuthenticodeSignature -LiteralPath $launcher
    if (!$signature.SignerCertificate -or !$signature.TimeStamperCertificate -or
        $signature.Status -notin 'Valid','UnknownError','NotTrusted' -or
        $signature.SignerCertificate.GetCertHashString('SHA256') -ne $manifest.signerSHA256) {
        throw 'Unexpected kit launcher signer or missing timestamp.'
    }
    foreach ($path in (Split-Path $bin -Parent), $bin, $command, (Split-Path $prefix -Parent), $prefix) {
        Assert-RegularPath $path
    }
    $other = Get-Command ba -All -ErrorAction SilentlyContinue | Where-Object { $_.Source -ne $command }
    if ($other) { throw "Found a different ba command. Use the portable archive instead. $($other.Source)" }
    if (Test-Path -LiteralPath $command) { Assert-PackageFile $command $manifest.launcher }
    if (Test-Path -LiteralPath $prefix) {
        Assert-SameInstall $prefix
    } else {
        $stage = "$prefix-stage-$([guid]::NewGuid().ToString('N'))"
        [IO.Compression.ZipFile]::ExtractToDirectory($archive, $stage)
        foreach ($file in 'bin/ba.exe','bin/ba-daemon.exe','bin/baku.dll','bin/hiprt0200564.dll','LICENSE') {
            if (!(Test-Path -LiteralPath "$stage/$file" -PathType Leaf)) { throw "Missing $file in $stage" }
        }
        Assert-SameInstall $stage
        [IO.Directory]::Move($stage, $prefix)
    }
    [IO.Directory]::CreateDirectory($bin) | Out-Null
    if (!(Test-Path -LiteralPath $command)) { [IO.File]::Copy($launcher, $command, $false) }
    Assert-PackageFile $command $manifest.launcher
} finally {
    if ($launcherLock) { $launcherLock.Dispose() }
    if ($archiveLock) { $archiveLock.Dispose() }
}
& $command --version
if ($LASTEXITCODE) { throw 'Baku failed to start.' }
Write-Host "Baku HIP RT installed in $prefix"
Write-Host "Command: $command"
if (!(Get-Command ba -ErrorAction SilentlyContinue)) {
    Write-Host "To use the short command in this shell, run: `$env:Path = '$bin;' + `$env:Path"
}
