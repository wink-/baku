# Windows x64

The `main` branch of [wink-/baku](https://github.com/wink-/baku) adds Radeon hardware ray tracing to Windows Baku.
See the [maintenance guide](../MAINTENANCE.md) for the tracked release. [PR 384](https://github.com/anomalyco/baku/pull/384) supplied the initial
HIP build and AMD kernels. This fork adds HIP RT packaging and a way to verify
that Cycles actually launched a hardware intersection kernel.

For the Radeon build, follow the [standalone Windows guide](../HIPRT.md).
It covers the portable ZIP, example scene and GPU probes.

## Build from source

Use 64-bit PowerShell 7.3+, Python 3.11+, Git with Git LFS, Rust 1.99.1 (`x86_64-pc-windows-msvc`),
and VS 2022 Build Tools with Desktop development with C++, Windows SDK and CMake tools
(includes Ninja). The scripts import `vcvars64.bat` automatically. Use a short local
NTFS path for the checkout and Blender build. Run the commands from the root of
this fork. If the build tree is inside another Git repository, set
`GIT_CEILING_DIRECTORIES` to its absolute build root so Git applies the patch
to the extracted Blender sources.

```powershell
$env:BLENDER_SRC_ROOT = "$HOME\bsrc"
$env:GIT_CEILING_DIRECTORIES = $env:BLENDER_SRC_ROOT
$env:BAKU_LIB_DIR = "$HOME\opt\baku\lib"
.\tools\build-blender.ps1 -Jobs 6
$env:Path = "$env:BAKU_LIB_DIR;$env:Path"
$env:BA_STOCK_BLENDER = "$env:BLENDER_SRC_ROOT\blender-portable\blender.exe"
cargo build --locked --release -p ba-cli -p ba-daemon
cargo test --locked --workspace
cargo check --manifest-path tear/Cargo.toml --locked --all-targets
.\target\release\ba.exe --version
.\target\release\ba.exe describe script.run
```

`build-blender.ps1` checks out Blender 5.3.0, its Windows x64 libraries and the OptiX
headers, applies the Baku patch, and runs a Release Ninja install. Use `-ConfigureOnly`
to stop before compilation. Use a clean source tree when the patch changes. To reuse a
checkout, set `BLENDER_DIR`, `BLENDER_LIBDIR` or `BLENDER_BUILD_DIR`. The official Blender
Windows zip supplies CUDA, OptiX and HIP kernels; `PORTABLE_BLENDER_DIR` can point at an
already verified Blender 5.3.0 distribution. Set `BA_STOCK_BLENDER` to its `blender.exe`
for the stock comparison tests. Cycles CPU needs no GPU driver. AMD rendering
uses HIP with the installed Radeon driver. The build supplies precompiled kernels
and runs without a separate Blender install or HIP SDK.

MSVC links `baku.lib`. During development use the PATH above so Cargo's test executables
can load `baku.dll` and its dependencies. The release puts the DLLs next to `ba-daemon.exe`
and the data under `lib\5.3`, relative to the install, so it needs no build-time PATH.

Sessions use native Windows AF_UNIX (Windows 10 1803 or later). Keep `BAKU_RUNTIME_DIR`
(default `%USERPROFILE%\.baku`) on a private local drive. Winsock limits a socket path
to 107 UTF-8 bytes. Use a short runtime directory if the path is too long.

## Verify Radeon hardware ray tracing

Use PowerShell 7 for these probes. The [Cycles worker patch](../patches/windows-hiprt.patch) preserves the device
capability check. [AMD HIP RT](https://gpuopen.com/hiprt/) supports hardware
traversal on RDNA 2 and newer. The tested card was a Radeon RX 6600 XT
(`gfx1032`) with driver 26.12.1. The tests below start separate workers and
render the same 320 × 240 scene. Set `$ba` to the extracted package's
`bin\ba.exe` or the development binary from the build above.

```powershell
$ba = (Resolve-Path '.\target\release\ba.exe').Path
$check = Join-Path $env:TEMP ('hip-check-' + [guid]::NewGuid().ToString('N').Substring(0,8))
.\tools\test-windows-hip.ps1 -Ba $ba -OutDir "$check\rt" -RequireRT
.\tools\test-windows-hip.ps1 -Ba $ba -OutDir "$check\standard"
Get-Content "$check\rt\dispatch.log"
Get-Content "$check\rt\result.json","$check\standard\result.json"
```

Both runs should produce a nonblank `hip.png` and report `device = HIP`.
The RT probe also requires a matching worker log entry. The standard probe
fails if it sees one. On the tested card the RT run recorded
`BAKU_HIPRT_DISPATCH gfx1032 76800`. The number is the initial batch size.
It can be smaller than the image when the queue splits the work.

| Setting before starting a new worker | Effect |
|---|---|
| `BAKU_HIPRT=1` | Request hardware traversal on a capable HIP device. |
| `BAKU_HIPRT=0` | Use ordinary HIP traversal for a control or fallback. |
| `BAKU_HIPRT` unset (or other value) | Respect the worker's Cycles preference (default on). Only exact `0` or `1` overrides it. |
| `BAKU_HIPRT_TRACE=1` | Record the first successful closest-hit launch per RT queue in the worker log. |

If the standard probe passes and RT fails, inspect `bin/hiprt0200564.dll` and
the kernel pair under `lib/5.3/scripts/addons_core/cycles/lib/`. For the 6600 XT
these are `kernel_gfx1032.fatbin.zst` and `kernel_rt_gfx1032.hipfb.zst`.
The release checks verify one matching RT kernel per standard HIP kernel.
If both probes fail with `SUN_LEN`, shorten `BAKU_RUNTIME_DIR` and retry in
fresh output folders.

In the Homestead test on 19 December 2026, four 1600 × 1095 kitchen views
at 32 samples averaged 47.648 s on standard HIP and 43.983 s with HIP RT.
Two runs per mode used the same Windows binary with the order reversed.
The 840 px Draft comparison was effectively tied. For repeatable comparisons
keep the scene, sample count, lighting and denoising settings fixed.

## Package and test

Use a clean full checkout. The native build embeds a fingerprint in `baku.dll`
and writes `native.json` next to it. Rebuild old installs missing this file or
when the native recipe changes. Do not copy the manifest from another build.

```powershell
.\tools\radeon.ps1 test -Out .\dist\check -Revision 4
```

Pick an unused revision. The command tests the stage, injects damaged kernels
into a separate copy, and verifies the extracted portable ZIP. The default
architecture is `gfx1032`. On another RDNA 2+ GPU, pass the architecture from
`dispatch.log` (for example, `-Arch gfx1100`). Compare it with
`gpu.architecture` in `report.json`. Run `bin\ba.exe`
in the extracted directory. See [the release checklist](../MAINTENANCE.md)
for local signing and compatibility checks.
