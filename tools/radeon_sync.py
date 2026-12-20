"""Compare with official Baku releases. Write only via the fork's scheduled workflow."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys

FORK = "wink-/baku"
UPSTREAM = "anomalyco/baku"
MAIN = "codex/windows-amd"
PIN = "tools/radeon-upstream.json"
STABLE = r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
REVIEW = re.compile(r"blender|cycles|hiprt|hip[_./-]|radeon|gpu|kernel|windows|^patches/|"
                    r"^native/|^\.github/|Cargo\.(lock|toml)$|^tools/.*(?:build|release|sign)", re.I)


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, text=True,
                          encoding="utf-8", **kwargs).stdout.strip()


def git(*args, **kwargs):
    return run("git", *args, **kwargs)


def api(path):
    return json.loads(run("gh", "api", path))


def number(tag):
    match = re.fullmatch(STABLE, tag)
    require(match, "Expected a stable vX.Y.Z release")
    return tuple(map(int, match.groups()))


def pinned(root=Path(".")):
    data = json.loads((root / PIN).read_text(encoding="utf-8"))
    number(data["tag"])
    require(re.fullmatch("[a-f0-9]{40}", data["commit"]), "Invalid upstream SHA")
    return data["tag"], data["commit"]


def report(markdown):
    print(markdown)
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            print(markdown, file=f)


def plan(tag, sha, dev=False, archive=None):
    old_tag, old = pinned()
    require(re.fullmatch("[a-f0-9]{40}", sha), "Expected a full commit")
    head = git("rev-parse", "HEAD")
    require(git("merge-base", old, head) == old, "Fork does not contain pinned upstream")
    if not dev:
        require(number(tag) >= number(old_tag), "Upstream went backwards. Review manually.")
        if tag == old_tag:
            require(sha == old, "Upstream tag moved! Do not update the pin automatically.")
            report(f"Already current with {old_tag} at {old}. No branch needed.")
            return None
    require(git("merge-base", old, sha) == old, "Upstream history changed. Review manually.")
    files = git("diff", "--name-only", old, sha).splitlines()
    review = [p for p in files if REVIEW.search(p)]
    count = git("rev-list", "--count", f"{old}..{sha}")
    summary = (f"[{old_tag} to {tag}](https://github.com/{UPSTREAM}/compare/{old}...{sha})"
               f" | {count} commits | {len(files)} changed paths | {len(review)} flagged for review\n\n"
               f"Upstream commit `{sha}`, fork parent `{head}`.")
    if review:
        # Expose only safe path characters in the PR and step summary.
        paths = [re.sub(r"[^A-Za-z0-9._/+-]", "_", p)[:150] for p in review[:30]]
        summary += "\n\nReview rendering, dependencies and build changes first.\n\n"
        summary += "\n".join(f"- `{p}`" for p in paths)
        if len(review) > len(paths):
            summary += "\n- See the full comparison for remaining files."
    report(summary)
    require(dev or not any(p.startswith(".github/workflows/") or p == PIN for p in files),
            "Workflow or pin changes need manual integration. See MAINTENANCE.md.")
    merge = subprocess.run(["git", "merge-tree", "--write-tree", "--name-only", head, sha],
                           capture_output=True, encoding="utf-8")
    if merge.returncode:
        print(merge.stdout[:6000], merge.stderr[:1000])
        raise SystemExit("Merge conflict or history error. See MAINTENANCE.md.")
    tree = merge.stdout.splitlines()[0]
    require(dev or git("diff", "--name-only", head, tree, "--", ".github/workflows", PIN) == "",
            "Candidate modifies protected workflow or pin paths.")
    if dev:
        if archive:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from check_windows_patches import check
            check(archive, tree)
            report("All Windows patches apply to pinned Blender with the proposed development merge.")
        report("Development preview merged in memory. No branch or release was created.")
        return None
    # Use a disposable index. Never check out or run upstream code with write permissions.
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))
        git("read-tree", tree, env=env)
        pin = json.dumps({"tag": tag, "commit": sha}, indent=2) + "\n"
        blob = git("hash-object", "-w", "--stdin", input=pin)
        git("update-index", "--add", "--cacheinfo", f"100644,{blob},{PIN}", env=env)
        tree = git("write-tree", env=env)
    report(f"Clean candidate tree `{tree}` for `{tag}-hiprt.1`.")
    return head, tree, summary


def propose(tag, sha, head, tree, summary):
    branch = f"codex/upstream-{tag}"
    ref = f"refs/heads/{branch}"
    require(os.environ.get("GITHUB_REPOSITORY") == FORK and
            os.environ.get("GITHUB_REF") == f"refs/heads/{MAIN}" and
            os.environ.get("GITHUB_SHA") == head, "Only run --propose from the fork's default workflow")
    prs = api(f"repos/{FORK}/pulls?state=all&base={MAIN}&head=wink-:{branch}")
    if prs:
        report(f"Existing {prs[0]['state']} PR #{prs[0]['number']}. No duplicate or overwrite.")
        return
    require(api(f"repos/{FORK}/commits/{MAIN}")["sha"] == head, "Branch moved. Rerun sync.")
    remote = git("ls-remote", "--heads", "origin", ref)
    if remote:
        candidate = remote.split()[0]
        git("fetch", "--no-tags", "origin", ref)
        require(git("show", "-s", "--format=%T %P", candidate) == f"{tree} {head} {sha}",
                "Existing branch differs. Inspect it manually.")
    else:
        candidate = git("-c", "user.name=github-actions[bot]", "-c",
                        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                        "commit-tree", tree, "-p", head, "-p", sha, "-m", f"Merge Baku {tag} for Windows Radeon testing")
        git("push", "origin", f"{candidate}:{ref}")
    body = (summary + "\n\nCandidate `" + tag + "-hiprt.1`. Keep the upstream parent when merging.\n\n"
            "- [ ] Review upstream and Windows patches, signing scripts and dependency changes.\n"
            "- [ ] Approve the PR checks if prompted. Confirm Windows security and tests pass.\n"
            "- [ ] After review, stage `" + tag + "-hiprt.1` with "
            "`.\\tools\\radeon.ps1 test -Revision 1 -Out .\\dist\\candidate-" + tag + "` "
            "and compare HIP and HIP RT on the RX 6600 XT.\n"
            "- [ ] Follow [the release checklist](https://github.com/wink-/baku/blob/codex/windows-amd/MAINTENANCE.md) "
            "and repeat the GPU checks on the exact release commit before signing.")
    url = run("gh", "pr", "create", "--repo", FORK, "--base", MAIN, "--head", branch, "--draft",
              "--title", f"Sync Baku {tag} for Radeon Windows", "--body-file", "-", input=body)
    report(f"Draft PR {url}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as f:
        print(f"candidate={candidate}", file=f)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--propose", action="store_true")
    mode.add_argument("--dev", action="store_true")
    parser.add_argument("--blender-archive", type=Path, help="Also test the merged dev patch stack")
    args = parser.parse_args()
    require(not args.blender_archive or args.dev, "Use --blender-archive with --dev")
    require(not git("status", "--porcelain", "--untracked-files=no"), "Use a clean checkout")
    if args.dev:
        tag, ref = "dev", "refs/heads/dev"
    else:
        release = api(f"repos/{UPSTREAM}/releases/latest")
        require(not release["draft"] and not release["prerelease"], "Not a stable release")
        tag = release["tag_name"]
        number(tag)
        ref = f"refs/tags/{tag}"
    sha = api(f"repos/{UPSTREAM}/commits/{ref}")["sha"]
    git("fetch", "--no-tags", "--no-write-fetch-head", f"https://github.com/{UPSTREAM}.git", ref)
    result = plan(tag, sha, args.dev, args.blender_archive)
    if result and args.propose:
        propose(tag, sha, *result)
    elif result and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as f:
            print("available=true", file=f)


if __name__ == "__main__":
    main()
