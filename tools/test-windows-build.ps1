#requires -Version 7.3
# Consistency check for trusted build output. This executes both native programs.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Bin,
    [Parameter(Mandatory)][string]$Version,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{40}$')][string]$Commit
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$cli = (Resolve-Path -LiteralPath "$Bin/ba.exe").Path
$daemon = (Resolve-Path -LiteralPath "$Bin/ba-daemon.exe").Path
$lib = (Resolve-Path -LiteralPath "$Bin/baku.dll").Path
$stamp = & $cli --version
if ($stamp -cnotmatch '^ba (\S+) \(([0-9a-f]{7,40}) ' -or $Matches[1] -cne $Version -or !$Commit.StartsWith($Matches[2])) {
    throw "Rebuild the CLI from the clean release commit. Found $stamp"
}
$short = $Matches[2]
$session = 'build-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$prior = $env:BAKU_DAEMON_BIN
try {
    $env:BAKU_DAEMON_BIN = $daemon
    $build = (& $cli --session $session session.info | ConvertFrom-Json).build
    if ($build.version -cne $Version -or $build.commit -cne $short -or !$build.lib -or
        (Resolve-Path -LiteralPath $build.lib).Path -ne $lib) {
        throw 'Expected the matching daemon and the staged baku.dll.'
    }
    Write-Host "Verified CLI and daemon $Version ($short) with staged baku.dll"
} finally {
    try {
        $PSNativeCommandUseErrorActionPreference = $false
        & $cli --session $session session.shutdown 2>$null | Out-Null
    } catch {
    } finally {
        $env:BAKU_DAEMON_BIN = $prior
    }
}
