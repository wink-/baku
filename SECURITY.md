# Baku Windows Radeon security

## Verify the download first

Use the [release page](https://github.com/wink-/baku/releases/latest) for this community fork.
From HIP RT 2 onward our release process uses GitHub immutable releases.
With a recent GitHub CLI, verify the exact ZIP you downloaded before extracting.
For the kit, append `-kit` before `.zip`. For an older build, use the tag from that release.

```powershell
$tag = gh release view --repo wink-/baku --json tagName --jq .tagName
gh release verify $tag --repo wink-/baku
gh release verify-asset $tag ".\baku-$($tag.Substring(1))-windows-x64.zip" --repo wink-/baku
```

If verification fails, stop. A SHA-256 comparison with an independent trusted record
also detects altered files. A checksum hosted beside a download is only as reliable
as the account publishing both.

## What Windows will show

**This fork uses a self-signed community certificate.** It is not a publicly
trusted Windows publisher. Windows may warn that the publisher is unknown.
Do not install the certificate in Trusted Roots or disable Windows protections.
The project's SHA-256 certificate fingerprint is

```text
45B4589B63A59EC5F0C4A79CBAEB09F4222B5212B0EDC3E041691C2DAA03C4C4
```

The project signs and timestamps the rebuilt CLI, daemon, Baku library, USD library,
KTX bridge, media shim and kit launcher. Third-party dependencies retain their
own signatures, where available. The PowerShell scripts are covered by the
release archive verification. The release workflow checks each signed file
against the published certificate and checks the timestamp separately. A
matching signature identifies the project key. It cannot certify that code is safe.

## Running Baku

Use a standard user account, a private writable runtime and a separate working
directory for each project. Review scripts, extensions and project files.
A Psychoscript `--root` limits script file operations. The native loaders, GPU
driver and local account remain part of the trust boundary. Keep remote
jobs, MCP clients and unfamiliar media away from credentials and private projects.

Use HIP RT 2 or later for the updated Windows dependency graph. HIP RT 1 used
earlier Rust dependencies covered by [serde_json](https://rustsec.org/advisories/RUSTSEC-2026-0650.html)
and [heapless](https://rustsec.org/advisories/RUSTSEC-2026-0574.html) advisories.
A version match by itself does not demonstrate exploitability.

## Reporting

Please [report security issues privately](https://github.com/wink-/baku/security/advisories/new).
Include the build, operating system and a redacted description. Never send
private projects or credentials. Use [public issues](https://github.com/wink-/baku/issues)
for ordinary GPU compatibility reports.
