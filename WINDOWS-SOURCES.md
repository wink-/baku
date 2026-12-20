# Windows build sources and notices

Baku 0.7.5-hiprt.2 is a community Windows x64 build, modified on December 20,
2026. The packaged `build.json` gives the source commit and AMD kernel list.
The program is distributed under GPL-3.0-or-later, without warranty. See
`LICENSE` and `lib/license/blender/spdx/GPL-3.0-or-later.txt` inside the
portable archive. The kit contains this same archive as `baku-hiprt.zip`.

## Source for this release

- [Baku fork at v0.7.5-hiprt.2](https://github.com/wink-/baku/tree/v0.7.5-hiprt.2)
  includes the build scripts, patches, launcher and dependency lockfiles.
  [Download the source ZIP](https://github.com/wink-/baku/archive/refs/tags/v0.7.5-hiprt.2.zip)
  or clone the Git bundle included in the installer kit.
- The CLI and daemon are rebuilt from this fork with the updated lockfile based on
  [anomalyco/baku v0.7.5](https://github.com/anomalyco/baku/tree/96647733b5438ff77f45c22152ed730d3c9187bf).
  See `Cargo.lock`, `third_party/iroh-tickets-1.0.0/README.baku.md` and the license files in `lib/license`.
- Thanks to [a-ldnstntng](https://github.com/a-ldnstntng) for the initial
  [Windows HIP build and kernel packaging](https://github.com/anomalyco/baku/pull/384).
  This fork adds MaterialX staging, HIP RT support, dispatch tracing, verification,
  a per-user launcher and release packaging.
- [Blender 5.3.0 source](https://github.com/anomalyco/baku-upstream-mirror/releases/download/v5.3.0-usd26.08/blender.tar.zst)
  at `02f0899d78e374b63e7181d9061e1f7ab03419cc` supplies Blender and Cycles.
  Apply `patches/blender-5.3-ba-lib.patch` and `patches/windows-hiprt.patch` via
  `tools/build-blender.ps1`. The latter adds the HIP RT preference override and
  the first successful closest-hit dispatch log.
- The [pinned upstream mirror](https://github.com/anomalyco/baku-upstream-mirror/releases/tag/v5.3.0-usd26.08)
  supplies the Windows library tree, Blender portable kernels and
  [OpenUSD 26.08 source](https://github.com/anomalyco/baku-upstream-mirror/releases/download/v5.3.0-usd26.08/usd-v26.08.tar.gz).
  The build checks the input hashes and builds OpenUSD without Python.
  Blender's dependency build recipes and source URLs are in
  `build_files/build_environment/cmake/versions.cmake` in the Blender tree.
- [HIP RT source](https://github.com/GPUOpen-LibrariesAndSDKs/HIPRT/tree/606b4886efa)
  is from AMD. See the Hiprt entry in `lib/license/blender/license.md`.
  The archive includes Blender's third-party license directory, Cycles notices
  under `lib/5.3/scripts/addons_core/cycles/license` and the ufbx-write notice
  under `lib/license`. Individual dependencies retain their respective licenses.

## Building the Windows release

Use the [Windows build guide](https://github.com/wink-/baku/blob/v0.7.5-hiprt.2/tools/windows.md)
from a full clean checkout. Build the patched Blender library, select Rust
1.99.1 with the MSVC x64 target and run `tools/release-build.ps1` to produce
a local build. No signing key is needed for a local build.

The public packaging steps require the project key held outside Git and CI.
Use PowerShell 7.3+ and Visual Studio 2022 with the Windows SDK. Set
`$env:BAKU_LIB_DIR` to the native build, and `$blender` to the pinned Blender
Windows ZIP. Use new output directories.

```powershell
$env:RELEASE_VERSION = '0.7.5-hiprt.2'
python tools/audit-windows.py
.\tools\release-build.ps1 .\dist\engine -StageOnly
.\tools\sign-hiprt.ps1 -Stage .\dist\engine\stage\baku-0.7.5-hiprt.2-windows-x64
.\tools\release-build.ps1 .\dist\engine -Pack
$engine = '.\dist\engine\baku-0.7.5-hiprt.2-windows-x64.zip'
$digest = (Get-FileHash $engine).Hash
.\tools\package-windows-amd.ps1 -Version $env:RELEASE_VERSION -Engine $engine -Sha256 $digest -BlenderZip $blender -Out .\dist\release
```

Verify the archives with `tools/verify-windows-amd.py`, test a clean install
and run `check-radeon.ps1` before publishing. The GitHub release workflow
checks the published packages and attests its signature verification result.
The source bundle contains Baku's sources and patches. External dependencies
and toolchains are required to rebuild.