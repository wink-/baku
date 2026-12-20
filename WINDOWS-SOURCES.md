# Windows build sources and notices

Baku 0.7.5-hiprt.1 is a community Windows x64 build, modified on December 19,
2026. The packaged `build.json` gives the source commit and AMD kernel list.
The program is distributed under GPL-3.0-or-later, without warranty. See
`LICENSE` and `lib/license/blender/spdx/GPL-3.0-or-later.txt` inside the
portable archive. The kit contains this same archive as `baku-hiprt.zip`.

## Source for this release

- [Baku fork at v0.7.5-hiprt.1](https://github.com/wink-/baku/tree/v0.7.5-hiprt.1)
  includes the build scripts, patches, launcher and dependency lockfiles.
  [Download the source ZIP](https://github.com/wink-/baku/archive/refs/tags/v0.7.5-hiprt.1.zip)
  or clone the Git bundle included in the installer kit.
- The CLI and daemon are unchanged from
  [anomalyco/baku v0.7.5](https://github.com/anomalyco/baku/tree/96647733b5438ff77f45c22152ed730d3c9187bf).
  The upstream Windows ZIP SHA-256 is `5ba52a8a5041d400f8104ee8016b9dfbb62ca7b00f9590cdb21ac80a3394b6b0`.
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

## Building a follow-up release

The information above describes the historical HIP RT 1 release. The dependency
changes on this branch require **rebuilding both Rust binaries**. Reusing the
0.7.5 upstream executables will leave their original dependencies in place.
Start from the current checkout's `tools/windows.md` and use
the same version in both packaging steps. The initial release was built as follows.

Follow [the Windows build guide](https://github.com/wink-/baku/blob/v0.7.5-hiprt.1/tools/windows.md)
to compile the library, CLI and daemon and create an engine ZIP. For the
published engine the upstream Windows CLI and daemon were retained. The
locally built DLLs, `usd` and `materialx` folders were staged under `bin`,
and the installed `5.3` tree under `lib`. The resulting staging tree was
checked and packed with `tools/release-build.ps1 -Pack`.

From a clean full checkout on the release branch, use PowerShell 7.3+
and the VS 2022 x64 C++ tools to package a tested engine. Set `$engine` to its
archive, `$digest` to its recorded SHA-256 and `$blender` to the pinned
`blender-5.3.0-windows-x64.zip`. Use an output folder under `dist`.

```powershell
.\tools\package-windows-amd.ps1 -Version $env:RELEASE_VERSION -Engine $engine -Sha256 $digest -BlenderZip $blender -Out .\dist\release
```

This produces the portable ZIP, installer kit and `SHA256SUMS` locally.
Run the paired probes on the extracted assets before publishing.
