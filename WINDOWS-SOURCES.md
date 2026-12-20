# Windows build sources and notices

This Windows x64 community fork first shipped signed binaries on December 20,
2026. The signed portable `build.json` records the release version, exact source URL,
upstream commit (`base`), signer fingerprint and AMD kernel list.
The program is distributed under GPL-3.0-or-later, without warranty. See
`LICENSE` and `lib/license/blender/spdx/GPL-3.0-or-later.txt` inside the
portable archive. The kit contains this same archive as `baku-hiprt.zip`.

Local compact builds record their Git commit and variant in build.json.
Use that checkout and WINDOWS-COMPACT.md to reproduce them. They do not
include a release signature or installer.

## Source for this release

- Select the [fork release](https://github.com/wink-/baku/releases) matching your
  `ba --version` and download its source ZIP for the build scripts, patches,
  launcher and dependency lockfiles. The installer kit includes a Git bundle
  with full history. Run `git clone .\baku.bundle .\baku` in its folder.
- The CLI and daemon use the fork's lockfile. See `tools/radeon-upstream.json`
  in that checkout for the exact [upstream Baku](https://github.com/anomalyco/baku) tag and commit.
  See `Cargo.lock`, `third_party/iroh-tickets-1.0.0/README.baku.md` and the license files in `lib/license`.
- Thanks to [a-ldnstntng](https://github.com/a-ldnstntng) for the initial
  [Windows HIP build and kernel packaging](https://github.com/anomalyco/baku/pull/384).
  This fork adds MaterialX staging, HIP RT support, dispatch tracing, verification,
  a per-user launcher and release packaging.
- [Blender 5.3.0 source](https://github.com/anomalyco/baku-upstream-mirror/releases/download/v5.3.0-usd26.08/blender.tar.zst)
  at `02f0899d78e374b63e7181d9061e1f7ab03419cc` supplies Blender and Cycles.
  Run `tools/build-blender.ps1` to apply `patches/blender-5.3-ba-lib.patch`,
  `patches/windows-hiprt.patch` for worker dispatch and `patches/windows-kernels.patch`
  for device checks. The build embeds `tools/windows-kernels.json` in the DLL
  using `tools/windows_kernels.py` and `tools/windows-kernels.h`.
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

Use `tools/windows.md` and `MAINTENANCE.md` from a full, clean checkout. Build the patched Blender library, select Rust
1.99.1 with the MSVC x64 target and run `tools/release-build.ps1` to produce
a local build. No signing key is needed for a local build.

The public packaging steps require the project key held outside Git and CI.
Use PowerShell 7.3+ and Visual Studio 2022 with the Windows SDK. Set
`$env:BAKU_LIB_DIR` to the native build, and `$blender` to the pinned Blender
Windows ZIP. Use new output directories.

```powershell
$revision = 1  # increment for a follow-up build of the same upstream tag
$pin = .\tools\radeon-base.ps1
$env:RELEASE_VERSION = "$($pin.tag.Substring(1))-hiprt.$revision"
$name = "baku-$env:RELEASE_VERSION-windows-x64"
.\tools\prepare-radeon.ps1 -Out .\dist\engine -Revision $revision
# Review the candidate before using the local signing key.
.\tools\sign-hiprt.ps1 -Stage ".\dist\engine\stage\$name"
.\tools\release-build.ps1 .\dist\engine -Pack
$engine = ".\dist\engine\$name.zip"
$digest = (Get-FileHash $engine).Hash
.\tools\package-windows-amd.ps1 -Version $env:RELEASE_VERSION -Engine $engine -Sha256 $digest -BlenderZip $blender -Out .\dist\release
```

Verify the archives with `tools/verify-windows-amd.py`, test a clean install
and run `check-radeon.ps1` before publishing. The GitHub release workflow
checks the published packages and attests its signature verification result.
The source bundle contains Baku's sources and patches. External dependencies
and toolchains are required to rebuild.