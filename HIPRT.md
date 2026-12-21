# Baku with Radeon hardware ray tracing on Windows

This community fork runs headless Blender 5.3 and Psychoscript from any project.
It needs Windows x64 and a compatible Radeon driver for HIP rendering. The
packaged engine includes its kernels, CLI, daemon and libraries. No separate
Blender installation, HIP SDK, compiler, WSL or Homestead checkout is needed
to run it.

## Download and run

Get the Windows x64 portable ZIP and `SHA256SUMS` from the [community release](https://github.com/wink-/baku/releases/latest).
Verify the download using [SECURITY.md](SECURITY.md). The publisher certificate is self-signed.
Extract the ZIP into a new private directory. Keep `bin` and `lib` together.
Open PowerShell there and run

```powershell
.\bin\ba.exe --version
.\bin\ba.exe describe render.frame
```

To use MCP, set the command to the absolute path of `bin\ba.exe` and the arguments
to `["mcp"]`. To update, stop existing sessions and extract the new version into
a different folder. Change the command path after testing it. See
[WINDOWS-SOURCES.md](WINDOWS-SOURCES.md) for attribution and rebuild instructions.

## Make an editable scene

Run this in PowerShell 7 from the portable directory.
It creates a new folder, builds two glazed espresso cups, renders a 960 × 640
Cycles image and saves the scene. All geometry is generated locally. The
script refuses to overwrite either output.

```powershell
$exe = (Resolve-Path .\bin\ba.exe).Path
$sample = if (Test-Path .\examples\espresso.js) { '.\examples\espresso.js' } else { '.\espresso.js' }
$id = 'cup-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$work = (New-Item -ItemType Directory -Path (Join-Path $HOME $id)).FullName
Copy-Item -LiteralPath $sample -Destination $work
try {
    & $exe --session $id script "$work\espresso.js" --root $work --timeout_ms 600000
    if ($LASTEXITCODE) { throw 'Baku failed to build the scene.' }
    Get-Item "$work\espresso.blend","$work\espresso.png"
} finally {
    & $exe --session $id session.shutdown | Out-Null
}
```

For your own projects, use an absolute `--root`, a short unique session name
and fresh output paths. Reuse the same session while editing. End it when
finished to free GPU memory. The default runtime is `$HOME\.baku`. Keep
`BAKU_RUNTIME_DIR` short if you override it because Windows limits socket paths.
For the GPU probes, use a private local directory whose absolute path fits in
55 UTF-8 bytes. This leaves room for the session and worker socket names.

## Check the GPU

For both probes and a concise driver report, use `pwsh -File .\check-radeon.ps1`
from the portable folder. It writes `radeon.json` in a fresh temporary folder.
After a successful RT probe, `architecture` identifies the GPU that ran the
intersection kernel. Review the summary before sharing it.

Set `$env:BAKU_HIPRT = '1'` before starting a fresh session to request hardware
traversal. Use `'0'` for standard HIP. Only those two exact values override the
Cycles preference. An unset variable or any other value uses the preference,
which defaults to hardware tracing on capable devices. Select
`engine:'CYCLES', device:'GPU'` in the render call.

Both traversal modes return `HIP`. For proof, set `$env:BAKU_HIPRT_TRACE = '1'`
before starting a new worker. Check `logs\<session>.renderer-*.log` in the
runtime directory for `BAKU_HIPRT_DISPATCH`. The paired test below checks a
real closest-hit launch and then verifies that the control omits it. It
restores the previous variables on exit. On the RX 6600 XT the RT probe
recorded `BAKU_HIPRT_DISPATCH gfx1032 76800`.

```powershell
$probe = if (Test-Path .\tools\test-windows-hip.ps1) { '.\tools\test-windows-hip.ps1' } else { '.\test-windows-hip.ps1' }
$exe = (Resolve-Path .\bin\ba.exe).Path
$check = Join-Path $env:TEMP ('hip-' + [guid]::NewGuid().ToString('N').Substring(0,8))
& $probe -Ba $exe -OutDir "$check\rt" -RequireRT
& $probe -Ba $exe -OutDir "$check\standard"
Get-Content "$check\rt\dispatch.log"
```

If standard HIP works and the RT probe fails, set `$env:BAKU_HIPRT = '0'`
and start a new session. If both fail, check the Radeon driver, the kernel
files in `lib\5.3\scripts\addons_core\cycles\lib` and the runtime path length.
Cycles HIP supports Adrenalin 24.9.1+ via `hipew`, whereas GPU OpenImageDenoise
(`OpenImageDenoise_device_hip.dll`) requires `amdhip64_7.dll` (Adrenalin 26.x /
ROCm 7) and falls back to CPU denoising on older drivers.
The included kernel list in `build.json` describes packaging. Only the RX 6600 XT
was tested directly, on driver 26.12.1.
