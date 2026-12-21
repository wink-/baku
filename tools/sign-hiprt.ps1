#requires -Version 7.3
# Sign only the release outputs built by this fork. No trust-store changes.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Stage,
    [string]$Version = $env:RELEASE_VERSION,
    [ValidatePattern('^gfx[0-9a-f]+$')][string]$Arch = 'gfx1032',
    # Only when the caller already verified this exact stage (e.g. radeon.ps1).
    [switch]$SkipProbe,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$pin = (Get-Content -LiteralPath "$PSScriptRoot/hiprt-signer.sha256" -Raw).Trim()
if ($pin -notmatch '^[0-9a-f]{64}$') { throw 'Missing signer fingerprint.' }
if (!$CheckOnly) {
    if (!$Version) { throw 'Provide -Version or set RELEASE_VERSION before signing.' }
    if (!$SkipProbe) {
        $probeDir = Join-Path ([IO.Path]::GetTempPath()) ('ba-qa-' + [guid]::NewGuid().ToString('N').Substring(0,8))
        & "$PSScriptRoot/test-radeon-candidate.ps1" -Stage $Stage -Version $Version -Arch $Arch -OutDir $probeDir
        Remove-Item -LiteralPath $probeDir -Recurse -Force -ErrorAction SilentlyContinue
    }
    $certs = @(Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Where-Object {
        $_.HasPrivateKey -and $_.GetCertHashString('SHA256') -eq $pin -and
        $_.NotBefore -le (Get-Date) -and $_.NotAfter -gt (Get-Date)
    })
    if ($certs.Count -ne 1) { throw 'The designated signing certificate is unavailable.' }
    $sdk = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Windows Kits\10\bin'
    $tool = Get-ChildItem "$sdk\*\x64\signtool.exe" -File | Sort-Object FullName -Descending | Select-Object -First 1
    if (!$tool) { throw 'Install the Windows SDK signing tools.' }
}
$paths = @('bin/ba.exe','bin/ba-daemon.exe','bin/baku.dll','bin/usd_ms.dll',
           'bin/bf_intern_ktx_bridge.dll','lib/edit/ba_media.dll') | ForEach-Object { Join-Path $Stage $_ }
foreach ($path in $paths) {
    $file = Get-Item -LiteralPath $path
    if ($file.PSIsContainer -or $file.LinkType) { throw "Unexpected file at $path" }
    $sig = Get-AuthenticodeSignature -LiteralPath $file.FullName
    if (!$CheckOnly -and $sig.Status -eq 'NotSigned') {
        # /sha1 selects a certificate from the Windows store by thumbprint.
        # The binary and its RFC 3161 timestamp both use SHA-256.
        & $tool.FullName sign /sha1 $certs[0].Thumbprint /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $file.FullName
        $sig = Get-AuthenticodeSignature -LiteralPath $file.FullName
    }
    # Windows reports UnknownError for a self-signed leaf outside the trust store.
    # Independently verify the complete signatures with osslsigncode in CI.
    if ($sig.Status -notin 'Valid','UnknownError','NotTrusted' -or !$sig.SignerCertificate -or
        $sig.SignerCertificate.GetCertHashString('SHA256') -ne $pin -or !$sig.TimeStamperCertificate) {
        throw "Wrong or absent signer, invalid digest, or missing timestamp on $path"
    }
    Write-Host "Matched project signer and timestamp on $($file.Name)"
}
