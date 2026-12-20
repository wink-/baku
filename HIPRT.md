# Baku with Radeon hardware ray tracing on Windows

This community fork runs headless Blender 5.3 and Psychoscript from any project.
It needs Windows x64 and a compatible Radeon driver for HIP rendering. The
packaged engine includes its kernels, CLI, daemon and libraries. No separate
Blender installation, HIP SDK, compiler, WSL or Homestead checkout is needed
to run it.

## Choose one download

Get the ZIP and `SHA256SUMS` from the [Windows release](https://github.com/wink-/baku/releases/latest).
Before extracting, compare `Get-FileHash -Algorithm SHA256 .\baku-*.zip` with
the digest for the exact file. Read [the security notes](SECURITY.md) for
the limits of this check. The community certificate is self-signed. The release page's
automatic source archives contain source code only.

| Package | How to use it |
| --- | --- |
| Windows x64 portable ZIP | Extract to a writable folder and run `.\bin\ba.exe` there. No installer required. |
| Windows x64 kit ZIP | Extract and [install the per-user command](#install-the-offline-kit-on-another-pc) with PowerShell 7.3+. Includes the same engine and the Baku source bundle. |

The portable build works alongside another installation. If Windows policy
prevents running unsigned PowerShell scripts, use the portable binary.
For source links, attribution and rebuild instructions see
[WINDOWS-SOURCES.md](WINDOWS-SOURCES.md).

## Use the installed command

```powershell
$exe = if (Test-Path .\bin\ba.exe) { (Resolve-Path .\bin\ba.exe).Path } else { "$HOME\.local\bin\ba.exe" }
& $exe --version
& $exe describe render.frame
```

The CLI reports the upstream version, a `-hiprt.N` revision and a short source commit.
The user launcher at `$HOME\.local\bin\ba.exe` runs the engine in
`$env:LOCALAPPDATA\Programs\Baku-HIPRT` with the caller's directory and
standard streams. Point an MCP client's command at that launcher and use
`["mcp"]` as the arguments. A client with `ba` on PATH can use `ba mcp`.

## Make an editable scene

Run this in PowerShell 7 from the portable directory, source checkout or extracted kit.
It creates a new folder, builds two glazed espresso cups, renders a 960 × 640
Cycles image and saves the scene. All geometry is generated locally. The
script refuses to overwrite either output.

```powershell
$exe = if (Test-Path .\bin\ba.exe) { (Resolve-Path .\bin\ba.exe).Path } else { "$HOME\.local\bin\ba.exe" }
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

## Check the GPU

For both probes and a concise driver report, use `pwsh -File .\check-radeon.ps1` from the portable folder or extracted kit after installation. It writes `radeon.json` in a fresh temporary folder. Review the summary before sharing it.


The launcher defaults `BAKU_HIPRT` to `1` for its child process. Cycles still
checks device capabilities. A portable invocation of `bin\ba.exe` uses Cycles
preferences unless you set the variable yourself. For a comparison, set
`$env:BAKU_HIPRT = '0'` before starting a fresh session. Select
`engine:'CYCLES', device:'GPU'` in the render call.

Both traversal modes return `HIP`. For proof, set `$env:BAKU_HIPRT_TRACE = '1'`
before starting a new worker. Check `logs\<session>.renderer-*.log` in the
runtime directory for `BAKU_HIPRT_DISPATCH`. The paired test below checks a
real closest-hit launch and then verifies that the control omits it. It
restores the previous variables on exit. On the RX 6600 XT the RT probe
recorded `BAKU_HIPRT_DISPATCH gfx1032 76800`.

```powershell
$probe = if (Test-Path .\tools\test-windows-hip.ps1) { '.\tools\test-windows-hip.ps1' } else { '.\test-windows-hip.ps1' }
$exe = if (Test-Path .\bin\ba.exe) { (Resolve-Path .\bin\ba.exe).Path } else { "$HOME\.local\bin\ba.exe" }
$check = Join-Path $env:TEMP ('hip-' + [guid]::NewGuid().ToString('N').Substring(0,8))
& $probe -Ba $exe -OutDir "$check\rt" -RequireRT
& $probe -Ba $exe -OutDir "$check\standard"
Get-Content "$check\rt\dispatch.log"
```

If standard HIP works and the RT probe fails, set `$env:BAKU_HIPRT = '0'`
and start a new session. If both fail, check the Radeon driver, the kernel
files in `lib\5.3\scripts\addons_core\cycles\lib` and the runtime path length.
The included kernel list in `build.json` describes packaging. Only the RX 6600 XT
was tested directly, on driver 26.12.1.

## Install the offline kit on another PC

The kit uses the community signing key. Compare its SHA-256 with the
corresponding entry in `SHA256SUMS`. The bundled manifest checks file integrity.
Extract the outer ZIP into a new directory. From that directory run

```powershell
pwsh -NoProfile -File .\install-hiprt.ps1
```

The installer requires PowerShell 7.3 or later. It checks the launcher and
engine, refuses unrelated installations and leaves PATH unchanged. If your
user bin directory is absent from PATH, add `%USERPROFILE%\.local\bin` to
your user Path in Windows and reopen the terminal. For the current shell
alone, run `$env:Path = "$HOME\.local\bin;$env:Path"`.

For a portable setup, extract the inner `baku-hiprt.zip` to a fresh local
folder, keep the entire tree together and run `.\bin\ba.exe` there. Set
`$env:BAKU_HIPRT = '1'` to request hardware traversal. The raw engine ZIP
from the build works the same way.

`ba update` targets upstream releases. To replace this fork, shut down your
sessions, move the launcher and engine folder aside, then install a new kit.
To uninstall, remove just those two installed paths after confirming they
belong to this fork. Keep your projects and the shared `$HOME\.baku` runtime.

## Restore the source offline

The kit contains a Git bundle with the fork history, the base tag and the
launcher source. From the extracted kit, with Git installed, run

```powershell
git clone .\baku.bundle .\baku-source
git -C .\baku-source rev-parse HEAD
(Get-Content -Raw .\hiprt.json | ConvertFrom-Json).commit
```

The last two lines should agree. The clone uses the local bundle as its
origin. For future upstream fetches, add a separate remote with
`git -C .\baku-source remote add upstream https://github.com/anomalyco/baku.git`.
The checkout's `tools/windows.md` covers the build prerequisites, external
dependencies and packaging. The bundle contains Baku's sources and patches.
Building Blender still requires its separate sources and toolchain.
