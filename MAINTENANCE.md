# Maintaining Baku for Windows Radeon

Follow [stable Baku releases](https://github.com/anomalyco/baku/releases) until the official Windows package meets the hardware checks below. The protected branch is `codex/windows-amd`. [The upstream pin](tools/radeon-upstream.json) records the official tag and exact commit included in this branch. The published ZIP may lag the branch during hardware testing.

## Automation

| When | Workflow | What the maintainer sees |
| --- | --- | --- |
| Daily at 11:17 UTC | [Track upstream Baku](https://github.com/wink-/baku/actions/workflows/sync-radeon.yml) compares the latest stable tag and SHA with the pin. | Current releases make no changes. A clean new version gets a `codex/upstream-vX.Y.Z` branch and one draft PR. |
| New draft | A separate read-only job calls Windows checks on the exact candidate commit. | Review the comparison and flagged renderer, build and dependency files in the PR. |
| PRs to the protected branch, matching pushes, Tuesdays at 08:27 UTC and manual runs | [Windows AMD checks](.github/workflows/windows-amd.yml) run offline sync tests, an OSV audit, PowerShell parsing, MSVC launcher compilation, `cargo check` for the CLI and daemon, MCP, protocol and farm ticket tests. | Wait for **Windows security and tests**. Hosted checks do not link Blender or test the GPU. |
| A Radeon release is published | [Verify published Radeon release](.github/workflows/verify-windows.yml) checks immutable assets, source and upstream commits, version, lockfile, nested archive, kernels, signatures and timestamps. | Inspect the verification run and attestation. It records checks on locally built binaries. |

The daily check follows the latest stable release and may skip intermediate tags. Use **Run workflow** on the protected branch for an immediate check. `preview` compares stable releases without writing. `dev` previews the development branch without moving the pin. `propose` performs the scheduled check now.

```powershell
gh workflow run sync-radeon.yml -R wink-/baku --ref codex/windows-amd -f mode=preview
gh workflow run sync-radeon.yml -R wink-/baku --ref codex/windows-amd -f mode=dev
```

For local previews use a clean full clone, Git 2.38+, GitHub CLI and Python 3.11+. Run `python -I tools/radeon_sync.py` or add `--dev`. The preview fetches objects and uses `git merge-tree` without switching branches. Run `python -B tools/test_radeon_sync.py` for offline tests.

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
git fetch origin codex/windows-amd
git switch -c "codex/upstream-$tag" origin/codex/windows-amd
git fetch --no-tags https://github.com/anomalyco/baku.git "refs/tags/$tag"
if ((git rev-parse 'FETCH_HEAD^0') -cne $sha) { throw 'Investigate the tag' }
git merge --no-ff --no-commit $sha
# Resolve conflicts and inspect .github/workflows. Stage only reviewed changes.
# Update tools/radeon-upstream.json with the verified tag and commit and stage it.
git diff --cached --check
git commit -m "Merge Baku $tag for Windows Radeon testing"
.\tools\radeon-base.ps1
git push -u origin HEAD
gh pr create --repo wink-/baku --base codex/windows-amd --head "codex/upstream-$tag" --draft --fill
```

## Prepare a local candidate

The version is `X.Y.Z-hiprt.N`. Start at revision 1 on a new upstream tag. Increase it for each fork update on the same base. For example, the next revision after `v0.7.5-hiprt.2` on that base is 3.

Use a clean, complete checkout, PowerShell 7.3+, MSVC 2022 x64, Rust 1.99.1, Windows SDK and a reviewed native build in `BAKU_LIB_DIR`. See [the source notes](WINDOWS-SOURCES.md). Choose a new output folder. This step stages an unsigned build.

```powershell
git fetch origin --tags
$env:RUSTUP_TOOLCHAIN = '1.99.1'
$revision = 1  # choose an unused revision
$pin = .\tools\radeon-base.ps1
$version = "$($pin.tag.Substring(1))-hiprt.$revision"
$out = ".\dist\candidate-$version"
.\tools\prepare-radeon.ps1 -Out $out -Revision $revision
```

Inspect `gpu/candidate.json`, both `hip.png` files and `gpu/hardware/dispatch.log` under the output directory. The gate verifies the CLI, daemon and loaded library, renders a nonblank standard HIP control without RT and requires `BAKU_HIPRT_DISPATCH gfx1032` in a second render on the reference RX 6600 XT. Compare the espresso scene with the last release. Test save, reopen and MCP discovery. To compare performance, use the same driver, scene, dimensions and samples, warm up the renderer and reverse run order. The short GPU probes verify dispatch only.

## Sign and publish manually

1. Confirm CI passed on the protected commit. Rebuild on that commit and inspect GPU evidence. Follow [the packaging steps](WINDOWS-SOURCES.md). Engine signing repeats the tests before accessing the key. The packager tests the signed engine again before creating the ZIP and signing the kit launcher.
2. Verify both ZIPs using `python tools/verify-windows-amd.py .\dist\release --version $version --out .\dist\verified --osslsigncode <path-to-osslsigncode> --tsa <path-to-CA-bundle>` with a fresh output directory, osslsigncode 2.16 and trusted timestamp roots. Check license notices, offline Git bundle, a clean install and repeat install in a disposable profile. Run `check-radeon.ps1` from both packages. Keep the previous installation available.
3. Prepare notes with both commit IDs, changes, tested hardware, limitations and the [self-signed publisher warning](SECURITY.md). Create an annotated tag on the tested commit. Push only that tag, create a draft release and upload the portable ZIP, installer kit ZIP and `SHA256SUMS`. Compare all three GitHub sizes and SHA-256 digests with local files. Confirm immutable releases are enabled.
4. Publish the reviewed draft. Run `gh release verify "v$version" -R wink-/baku` and `gh release verify-asset "v$version" <file> -R wink-/baku` for each asset. Check public download links and the verification workflow. Investigate failures before recommending the build. Retry transient failures on the same tag. For bad bytes, direct users to the previous verified release and ship a corrected higher revision. Never retag a published build.

### Permissions and keys

GitHub combines PR creation and approval in [one repository setting](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository). Keep default permissions read-only. Only the proposal job in the sync workflow gets contents and PR write access. It runs the protected branch's script and never checks out the proposed code. There is no automatic approval or merge. Restrict actions and pin allowed actions by full commit SHA.

The signing key stays in the maintainer's Windows certificate store. Keep it out of Git, runners and release archives. For rotation review the new public certificate, SHA-256 pin and publisher text together. Update the security notes and verification workflow, then test signatures and timestamps. Never ask users to install a trusted root.

## Retiring the fork

Watch [Windows AMD issue #172](https://github.com/anomalyco/baku/issues/172) and [PR #384](https://github.com/anomalyco/baku/pull/384). Share reproducible results upstream after review using public examples and redacted logs. Test the official Windows ZIP on a clean machine with standard HIP, actual hardware traversal, full kernel packaging and comparable performance on the same scenes. Check saved projects, Psychoscript and MCP. Once those pass, publish migration instructions and stop the sync schedule. Keep past verification instructions and downloads accessible.
