#requires -Version 7.3
# The pin identifies the last upstream release included in this fork.
[CmdletBinding()]
param([string]$Version)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = Split-Path $PSScriptRoot -Parent
$pin = Get-Content -LiteralPath "$PSScriptRoot/radeon-upstream.json" -Raw | ConvertFrom-Json
if ($pin.tag -cnotmatch '^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$' -or
    $pin.commit -cnotmatch '^[a-f0-9]{40}$') { throw 'Invalid Radeon upstream pin.' }
$base = [regex]::Escape($pin.tag.Substring(1))
if ($PSBoundParameters.ContainsKey('Version') -and $Version -cnotmatch "^$base-hiprt\.[1-9][0-9]*$") {
    throw "Use $($pin.tag.Substring(1))-hiprt.N with a positive revision."
}
if ((git -C $root merge-base HEAD $pin.commit) -cne $pin.commit) {
    throw 'The pinned upstream commit must be an ancestor. Use a full checkout and preserve merge parents.'
}
$ref = "refs/tags/$($pin.tag)"
if ((git -C $root for-each-ref --format='%(refname)' $ref) -and
    (git -C $root rev-parse "$ref^0") -cne $pin.commit) { throw 'Local upstream tag differs from the pin.' }
$pin
