"""Check Windows CLI and daemon dependencies against OSV. Python 3.11+."""
import json
from pathlib import Path
import subprocess
import time
import tomllib
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
# Advisory-specific maintenance warnings. New IDs, including on these crates,
# still fail the check. Revisit when upgrading the upstream transport.
WARN = {("chrono", "RUSTSEC-2026-0543"), ("proc-macro-error", "RUSTSEC-2024-0370")}


def packages():
    with (ROOT / "Cargo.lock").open("rb") as lock:
        crates = {(p["name"], p["version"]) for p in tomllib.load(lock)["package"]
                  if p.get("source", "").startswith("registry+") or p["name"] in
                  {"iroh-blobs", "iroh-tickets"}}
    tree = subprocess.check_output([
        "cargo", "tree", "--locked", "--target", "x86_64-pc-windows-msvc",
        "-p", "ba-cli", "-p", "ba-daemon", "-e", "normal,build",
        "--prefix", "none", "--format", "{p}"
    ], cwd=ROOT, encoding="utf-8")
    resolved = {(line.split()[0], line.split()[1].removeprefix("v"))
                for line in tree.splitlines() if line.strip()}
    selected = sorted(resolved & crates)
    if not {"serde_json", "iroh-tickets", "iroh-blobs"} <= {n for n, _ in selected}:
        raise RuntimeError("Incomplete Windows dependency graph")
    return selected


def query(batch):
    data = {"queries": [{"package": {"ecosystem": "crates.io", "name": name},
                         "version": version} for name, version in batch]}
    request = urllib.request.Request("https://api.osv.dev/v1/querybatch",
                                     json.dumps(data).encode(),
                                     {"Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=50) as response:
                results = json.load(response)["results"]
            if len(results) != len(batch) or any(r.get("next_page_token") for r in results):
                raise RuntimeError("Incomplete OSV response")
            return results
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def main():
    deps = packages()
    failures = 0
    for offset in range(0, len(deps), 80):
        batch = deps[offset:offset + 80]
        for (name, version), record in zip(batch, query(batch), strict=True):
            for entry in record.get("vulns", []):
                issue = entry["id"]
                warn = (name, issue) in WARN
                print(f"{'Maintenance' if warn else 'Review'}: {name} {version} https://osv.dev/vulnerability/{issue}")
                failures += int(not warn)
    print(f"Scanned {len(deps)} Windows dependency versions. Blocking matches: {failures}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
