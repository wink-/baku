# Windows Radeon security notes

The Windows HIP RT build is a community fork. Run it as a standard user.
For local projects, use a private working directory and a short private
runtime path. Use separate session names for unrelated projects. Review
scripts, extensions, scene files and asset sources before opening them.
A script's `--root` limits its filesystem operations. Native media loaders,
GPU drivers and the account running Baku remain part of the trust boundary.
Keep unknown projects away from credentials and private files. Use a disposable,
isolated environment for unfamiliar content. Keep remote work, farm jobs
and MCP clients restricted to trusted parties.

## Download checks

Compare the exact ZIP's SHA-256 to a trusted record before extracting or
running any bundled scripts. A colocated checksum catches corruption.
Someone who can change both the ZIP and its checksum can replace both.
The HIP RT 1 launcher and modified library are unsigned. Windows signatures
on the upstream CLI and daemon cover those files only. Extract into a fresh
directory. Keep application files separate from imported project content.
Never disable Windows protections to run a download.

## Status of v0.7.5-hiprt.1

The Windows dependency graph for this tag includes versions covered by
[RustSec advisories for serde_json](https://rustsec.org/advisories/RUSTSEC-2026-0650.html)
and [heapless](https://rustsec.org/advisories/RUSTSEC-2026-0574.html).
A dependency match alone does not establish that a particular operation
in Baku reaches affected code. Use trusted local inputs. Changes to source
and lockfiles only reach installed users after a rebuilt release.

## Reporting

Keep private project files, credentials and sensitive reproduction details
out of public issues. If the repository's Security tab offers private
reporting, use it. Otherwise request a private contact in a public issue
without including the details. Ordinary GPU compatibility reports can
include the card model, driver, Windows version and redacted probe result.
