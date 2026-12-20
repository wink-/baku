# Use VS 2022 for Blender. The standalone C++17 launcher also builds on newer MSVC.
param([switch]$LauncherOnly)
if ($env:VSCMD_ARG_TGT_ARCH -ne 'x64') {
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    $range = if ($LauncherOnly) { '[17.0,)' } else { '[17.0,18.0)' }
    $vs = & $vswhere -latest -products '*' -version $range -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (!$vs) { throw 'Install Visual Studio 2022 C++ x64 Build Tools with CMake and Ninja' }
    $vars = cmd.exe /d /c "call `"$vs\VC\Auxiliary\Build\vcvars64.bat`" >nul && set"
    if ($LASTEXITCODE) { throw 'vcvars64 failed' }
    foreach ($line in $vars) {
        if ($line -match '^([^=]+)=(.*)$') { Set-Item -LiteralPath "env:$($Matches[1])" -Value $Matches[2] }
    }
}
