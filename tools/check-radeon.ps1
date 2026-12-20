#requires -Version 7.3
# Report driver details, kernel coverage, and what actually ran on this host.
[CmdletBinding()]
param([string]$Ba, [string]$OutDir = (Join-Path ([IO.Path]::GetTempPath()) ('ba-' + [guid]::NewGuid().ToString('N').Substring(0,8))))
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (!$Ba) {
    $Ba = if (Test-Path -LiteralPath "$PSScriptRoot/bin/ba.exe") { "$PSScriptRoot/bin/ba.exe" }
          else { "$HOME/.local/bin/ba.exe" }
}
$exe = (Resolve-Path -LiteralPath $Ba).Path
$engine = Split-Path (Split-Path $exe -Parent) -Parent
if ($exe -eq (Join-Path $HOME '.local\bin\ba.exe')) { $engine = "$env:LOCALAPPDATA/Programs/Baku-HIPRT" }
$build = Get-Content -LiteralPath "$engine/build.json" -Raw | ConvertFrom-Json
$kernelDir = "$engine/lib/5.3/scripts/addons_core/cycles/lib"
$missing = @($build.amdKernels | Where-Object {
    !(Test-Path -LiteralPath "$kernelDir/kernel_$_.fatbin.zst") -or !(Test-Path -LiteralPath "$kernelDir/kernel_rt_$_.hipfb.zst")
})
$cards = @(Get-CimInstance Win32_VideoController | Select-Object Name,DriverVersion)
$work = (New-Item -ItemType Directory -Path $OutDir).FullName
$summary = [ordered]@{
    version = $build.version
    cli = (& $exe --version)
    adapters = $cards
    kernelPairs = $build.amdKernels.Count - $missing.Count
    missing = $missing
    standard = $false
    hardware = $false
    architecture = $null
}
foreach ($mode in 'standard','hardware') {
    $rt = $mode -eq 'hardware'
    try {
        $result = & "$PSScriptRoot/test-windows-hip.ps1" -Ba $exe -OutDir "$work/$mode" -RequireRT:$rt
        $summary[$mode] = $result.device -eq 'HIP'
        if ($rt) { $summary.architecture = $result.hiprt }
    } catch {
        Write-Warning "$mode probe failed. $($_.Exception.Message)"
    }
}
$summary | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath "$work/radeon.json"
[pscustomobject]$summary
Write-Host "Report saved to $work/radeon.json"
if (!$summary.standard -or $missing.Count) { throw 'Review the driver, runtime and kernel files.' }
if (!$summary.hardware) { Write-Warning "Use BAKU_HIPRT=0 for standard HIP in a new session." }
