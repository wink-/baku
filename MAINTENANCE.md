# Maintaining Baku for Windows Radeon

Follow [stable Baku releases](https://github.com/anomalyco/baku/releases) until the official Windows package meets the hardware checks below. The protected branch is `main`. [The upstream pin](tools/radeon-upstream.json) records the official tag and exact commit included in this branch. The published ZIP may lag the branch during hardware testing.

## Automation

| When | Workflow | What the maintainer sees |
| --- | --- | --- |
| Daily at 11:17 UTC | [Track upstream Baku](https://github.com/wink-/baku/actions/workflows/sync-radeon.yml) compares the latest stable tag and SHA with the pin. | Current releases make no changes. A clean new version gets a `codex/upstream-vX.Y.Z` branch and one draft PR. |
| Mondays at 11:43 UTC | Preview a merge of `dev` in memory and independently inspect the official stable Windows ZIP. | The summary flags conflicts, missing AMD pairs and possible hardware test candidates. The weekly run never proposes changes. |
| New draft | A separate read-only job calls Windows checks on the exact candidate commit. | Review the comparison and flagged renderer, build and dependency files in the PR. |
| PRs to `main`, pushes to `main` or `codex/upstream-*`, Tuesdays at 08:27 UTC and manual runs | [Windows AMD checks](.github/workflows/windows-amd.yml) run offline sync tests, an OSV audit, PowerShell parsing, native and kernel fixtures, patch application to pinned Blender, `cargo check` for the CLI and daemon, MCP, protocol and farm ticket tests. | Wait for **Windows security and tests**. Hosted checks do not link Blender or test the GPU. |
| A Radeon release is published | [Verify published Radeon release](.github/workflows/verify-windows.yml) checks immutable assets, source and upstream commits, version, lockfile, native DLL provenance, kernels, signatures and timestamps. | The verifier runs in isolated Python mode without writing bytecode. Inspect the verification run and attestation for the locally built binaries. |

The daily check follows the latest stable release and may skip intermediate tags. Use **Run workflow** on the protected branch for an immediate check. `preview` compares stable releases without writing. `dev` previews the development branch without moving the pin. `propose` performs the scheduled check now.

```powershell
gh workflow run sync-radeon.yml -R wink-/baku --ref main -f mode=preview
gh workflow run sync-radeon.yml -R wink-/baku --ref main -f mode=dev
```

For local previews use a clean full clone, Git 2.38+, GitHub CLI and Python 3.11+. Run `.\tools\radeon.ps1 sync` for a stable preview and official package check or add `-Dev` to preview development only. Include `-BlenderArchive $archive` with `-Dev` to check patches from the proposed merge, as the weekly workflow does. It reads the merged patch files as data. It never runs the merged build scripts. The preview fetches objects and uses `git merge-tree` without switching branches. Run `python -B tools/test_radeon_sync.py` for offline tests.

## Review each draft

1. Inspect the full comparison. Check Blender and OpenUSD pins, MaterialX, Cycles devices, the standalone worker, kernel names, driver DLLs, Rust lockfiles and signing scripts. Drop patches only after upstream provides equivalent behavior.
2. GitHub may require **Approve workflows to run** on a [bot-created PR](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow). Review the code first. The separate candidate check can run while PR checks wait.
3. Build the reviewed candidate on Windows. Rebuild native components using [the Windows guide](tools/windows.md) when patches, toolchains, library layout or kernel inputs change. Never run unreviewed code on the signing machine.
4. After CI and hardware tests pass, use **Create a merge commit**. Squashing or rebasing loses the official upstream parent. Run `.\tools\radeon-base.ps1` on the resulting protected branch and repeat release checks on that commit. Close superseded drafts.

### When a sync stops

- A moved tag, downgrade or unrelated history needs investigation. Preserve the old pin until the discrepancy is understood. Report security concerns [privately](https://github.com/wink-/baku/security/advisories/new).
- A merge conflict, workflow change or attempt to modify the pin requires manual integration. Use the exact tag and SHA from the summary. The commands below assume `origin` is `wink-/baku`. Stop on any error and resolve conflicts before committing.
- After a failed PR creation, retry `propose`. An existing branch is reused only if its tree and parents match. A closed PR stays closed. Reopen it to resume.
- For an audit failure, review the advisory and fix the dependency. Revisit the two specific maintenance warnings in [audit-windows.py](tools/audit-windows.py) when updating the upstream transport.
- If schedules stop, check Actions permissions and re-enable the workflow. To pause new drafts, disable only **Track upstream Baku**.

```powershell
$tag = Read-Host 'Official stable tag from the summary'
$sha = Read-Host 'Full upstream commit from the summary'
git fetch origin main
git switch -c "codex/upstream-$tag" origin/main
git fetch --no-tags https://github.com/anomalyco/baku.git "refs/tags/$tag"
if ((git rev-parse 'FETCH_HEAD^0') -cne $sha) { throw 'Investigate the tag' }
git merge --no-ff --no-commit $sha
# Resolve conflicts and inspect .github/workflows. Stage only reviewed changes.
# Update tools/radeon-upstream.json with the verified tag and commit and stage it.
git diff --cached --check
git commit -m "Merge Baku $tag for Windows Radeon testing"
.\tools\radeon-base.ps1
git push -u origin HEAD
gh pr create --repo wink-/baku --base main --head "codex/upstream-$tag" --draft --fill
```

## Test one portable ZIP

Use a clean full checkout on a host with one usable Radeon GPU, Rust 1.99.1, Python 3.11+,
PowerShell 7.3+ and the toolchain in [tools/windows.md](tools/windows.md).
Set `BAKU_LIB_DIR` to the native install produced by `tools/build-blender.ps1`.
Use a short fresh output path and an unused revision. For example, with
the pinned `blender.tar.zst` in `$archive`, run

```powershell
.\tools\radeon.ps1 test -Revision 4 -Out .\dist\check -BlenderArchive $archive
```

The default target is the RX 6600 XT (`gfx1032`). For another RDNA 2+ card,
use the `architecture` reported by [the hardware probe](HIPRT.md#check-the-gpu)
and pass the same value to `test` and `release`, for example `-Arch gfx1100`.
This sets the expected dispatch and the kernel pair for fault testing.
It does not select a GPU or change which kernels ship in the ZIP.

`-Offline` uses cached crates and skips OSV during local tests. Passing
`-BlenderArchive` checks the source digest and applies all three patches
in a temporary folder. CI repeats this check. Rebuild native components
if the recipe or inputs change. A missing or stale native manifest blocks
packaging. Never relabel old libraries.

Inspect `report.json`, `zip-gpu/candidate.json`, both rendered images and
`zip-gpu/hardware/dispatch.log`. Both the stage and extracted ZIP must pass
CLI and daemon identity, MCP discovery, save and reopen, standard HIP with
no RT dispatch and a real closest-hit launch on the expected architecture.
In a disposable copy, the test corrupts the RT kernel and then restores it
before removing the standard kernel. Each fault must block the affected GPU
render and leave CPU rendering available. Standard HIP must also work with
the damaged RT kernel. The short renders test
functionality. Compare longer espresso runs on the same driver and settings
with warm caches and reversed order before making performance claims.

## Sign locally after review

Confirm CI passed on the protected commit. Review changes and test a fresh
native build before using the project key. With osslsigncode 2.16 on PATH
and trusted timestamp roots in `$caBundle`, use a new directory.

```powershell
.\tools\radeon.ps1 release -Revision 4 -Out .\dist\signed -BlenderArchive $archive -Tsa $caBundle
```

The release command repeats the tests, requires OSV and patch checks, signs
six project binaries locally and verifies their signatures, timestamps and
native identity. It also tests the extracted signed ZIP. No local command
tags, pushes, uploads or publishes.

When invoked directly, `sign-hiprt.ps1` runs its own GPU probe and accepts
`-Arch`. Reserve `-SkipProbe` for a caller that has already tested the exact
unchanged stage. The release command uses it after the stage passes and
keeps the results in `gpu/candidate.json`. The extracted signed ZIP still
gets an independent probe in `zip-gpu`.

1. Inspect the notices, source links, `native.json` and `build.json`. Check a fresh extraction on a clean machine. Run `check-radeon.ps1`.
2. For a separately approved release, tag the exact tested commit and prepare a draft containing only the ZIP and `SHA256SUMS` from `assets`. Include hardware evidence, limitations, commit IDs and the [self-signed publisher warning](SECURITY.md). Compare both asset sizes and hashes and confirm immutability.
3. After publication, use `gh release verify` and `gh release verify-asset` on both files. Review the verification workflow. For bad bytes, point users to the previous verified release and ship a higher revision. Never retag a published build.

### Permissions and keys

GitHub combines PR creation and approval in [one repository setting](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository). Keep default permissions read-only. Only the proposal job in the sync workflow gets contents and PR write access. It runs the protected branch's script and never checks out the proposed code. There is no automatic approval or merge. Restrict actions and pin allowed actions by full commit SHA.

The signing key stays in the maintainer's Windows certificate store. Keep it out of Git, runners and release archives. For rotation review the new public certificate, SHA-256 pin and publisher text together. Update the security notes and verification workflow, then test signatures and timestamps. Never ask users to install a trusted root.

## Retiring the fork

Watch [Windows AMD issue #172](https://github.com/anomalyco/baku/issues/172) and [PR #384](https://github.com/anomalyco/baku/pull/384). Share reproducible results upstream after review using public examples and redacted logs. Test the official Windows ZIP on a clean machine with standard HIP, actual hardware traversal, full kernel packaging and comparable performance on the same scenes. Check saved projects, Psychoscript and MCP. Once those pass, publish migration instructions and stop the sync schedule. Keep past verification instructions and downloads accessible.
