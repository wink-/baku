# Windows x64 Radeon portable builds

Local evaluation builds only. These archives are unsigned. Keep the installed engine in place and unpack each build in its own directory. Use a fresh daemon session when changing builds or traversal settings.

| Variant | Cycles devices | Rust profile |
| --- | --- | --- |
| full (default) | CPU, all 19 HIP and HIP RT pairs, CUDA and OptiX | release |
| radeon | CPU, all 19 HIP and HIP RT pairs | compact |
| gfx1032 | CPU, HIP and HIP RT for gfx1032 (RX 6600 XT) | compact |

Both compact variants retain the HIP RT runtime, CPU and HIP denoisers, all fonts, color management, USD, MaterialX data, KTX, OSL and media support. They omit NVIDIA kernels and denoiser, UI icons and translations, built-in world environments, runtime Cycles source and optional DLLs listed in tools/release-build.ps1. Use full for other backends, runtime compilation, built-in world HDRIs or workflows depending on optional plugins. The compact profile uses ThinLTO and size optimization with speed overrides for authoring, glTF, JSON, images and hashing.

## Try a local build

In PowerShell 7.3 or later run the following from the extracted directory on the target Radeon PC.

```powershell
.\check-radeon.ps1
```

The probe renders a standard HIP control and requires a closest-hit dispatch for its hardware result. Set BAKU_HIPRT=0 before starting a new session to force standard HIP. An explicit GPU request fails when no supported GPU is usable. Automatic selection can still use CPU. The native guard checks the selected architecture against compiled SHA-256 pins. A corrupt RT kernel can be isolated by forcing standard HIP.

## Rebuild from the fork

Use the pinned sources in WINDOWS-SOURCES.md and the native build steps in tools/windows.md. Rebuild baku.dll with tools/build-blender.ps1 even if the old DLL has the same shim ABI. Python 3.10+ runs only on the build host. Start in a clean checkout with BAKU_LIB_DIR pointing at the complete native install and RELEASE_VERSION set to the local revision.

```powershell
.\tools\release-build.ps1 -Out C:\dist -Variant gfx1032
python -I tools/windows_kernels.py --archive "C:\dist\baku-$env:RELEASE_VERSION-windows-x64-gfx1032.zip" --variant gfx1032
python -B tools/test_windows_kernels.py
```

On the RX 6600 XT, run `.\tools\test-radeon-candidate.ps1 -Stage PATH_TO_EXTRACTED_PACKAGE -Version $env:RELEASE_VERSION` against the extracted ZIP. Use `.\tools\test-windows-kernel-guard.ps1 -Stage PATH_TO_EXTRACTED_PACKAGE -OutDir C:\ba-negative` to test a bad RT digest, missing HIP image, explicit GPU refusal and continued CPU and standard HIP operation in a separate copy.

Use the same variant on both steps when staging with -StageOnly and archiving with -Pack. Only the full set is eligible for the existing signed release flow. Kernel hashes cover the compressed stock files. Regenerate with `python -I tools/windows_kernels.py --regenerate PATH_TO_STOCK_ZIP` only after reviewing the pinned Blender ZIP digest. Rebuild the DLL after any change. Verify the entire archive against a trusted digest before use. The guard detects damaged or mismatched kernels during device enumeration and does not authenticate the rest of an installation.
