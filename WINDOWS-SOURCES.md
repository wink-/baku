# Windows build sources and notices

This Windows x64 community fork first shipped signed binaries on December 20,
2026. The portable `build.json` records the release version, exact source URL,
upstream commit (`base`), signer fingerprint and AMD kernel list.
The program is distributed under GPL-3.0-or-later, without warranty. See
`LICENSE` and `lib/license/blender/spdx/GPL-3.0-or-later.txt` inside the
portable archive.

## Source for this release

- Use the source URL in `build.json` or the corresponding
  [fork tag](https://github.com/wink-/baku/releases). The source archive includes
  build scripts, local patches and dependency lockfiles. Use a full Git checkout
  of that commit to verify history and build a release.
- The CLI and daemon use the fork's lockfile. See `tools/radeon-upstream.json`
  in that checkout for the exact [upstream Baku](https://github.com/anomalyco/baku) tag and commit.
  See `Cargo.lock`, `third_party/iroh-tickets-1.0.0/README.baku.md` and the license files in `lib/license`.
- Thanks to [a-ldnstntng](https://github.com/a-ldnstntng) for the initial
  [Windows HIP build and kernel packaging](https://github.com/anomalyco/baku/pull/384).
  This fork adds MaterialX staging, HIP RT support, dispatch tracing, kernel verification
  and release packaging.
- [Blender 5.3.0 source](https://github.com/anomalyco/baku-upstream-mirror/releases/download/v5.3.0-usd26.08/blender.tar.zst)
  at `02f0899d78e374b63e7181d9061e1f7ab03419cc` supplies Blender and Cycles.
  Run `tools/build-blender.ps1` to apply `patches/blender-5.3-ba-lib.patch`,
  `patches/windows-hiprt.patch` and `patches/windows-kernels.patch`. These add
  the shim, traversal controls, dispatch logging and runtime kernel checks.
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

Follow `tools/windows.md` and `MAINTENANCE.md` at the recorded commit. Run
`.\tools\radeon.ps1 test -Revision 3 -Out .\dist\check` with the reviewed
native install in `BAKU_LIB_DIR`. Choose an unused revision when rebuilding.
External dependencies and toolchains are required. Testing uses no signing key.

`native.json` records the native build commit, source pins, build options,
compiler and unsigned DLL hashes. The compiled identity in `baku.dll` binds
that manifest's inputs to the library. A later packaging commit can reuse
that install only with matching native inputs and verified Git ancestry.
`build.json` records the package commit and the actual shipped binary hashes.
Use the release and signature checks in `SECURITY.md` to authenticate a download.
