"""Offline Windows release consistency check. Supply osslsigncode 2.16 and a TSA CA bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

from radeon_sync import pinned

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
FILES = ("bin/ba.exe", "bin/ba-daemon.exe", "bin/baku.dll",
         "bin/bf_intern_ktx_bridge.dll", "bin/usd_ms.dll", "lib/edit/ba_media.dll")
PIN = (TOOLS / "hiprt-signer.sha256").read_text().strip()


def check(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(stream):
    with stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(binary, args):
    cmd = [args.osslsigncode, "verify", "-CAfile", str(TOOLS / "hiprt-signer.pem"),
           "-TSA-CAfile", str(args.tsa), "-require-leaf-hash", "sha256:" + PIN,
           "-in", str(binary)]
    run = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    check(run.returncode == 0 and "Timestamp Server Signature verification: ok" in run.stdout
          and "Signature verification: ok" in run.stdout, run.stdout)
    print(f"Verified Authenticode signer, digest and timestamp: {binary.name}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--out", required=True, type=Path, help="new folder for the verified binaries")
    p.add_argument("--tsa", type=Path, default="/etc/ssl/certs/ca-certificates.crt")
    p.add_argument("--osslsigncode", default="osslsigncode")
    args = p.parse_args()
    tag, upstream = pinned(ROOT)
    check(re.fullmatch(re.escape(tag[1:]) + r"-hiprt\.[1-9][0-9]*", args.version), "Unexpected release version")
    check(subprocess.check_output(["git", "merge-base", "HEAD", upstream], cwd=ROOT, text=True).strip()
          == upstream, "Missing pinned upstream ancestry")
    base = f"baku-{args.version}-windows-x64"
    portable, kit = (args.directory / (base + suffix) for suffix in (".zip", "-kit.zip"))
    sums = (args.directory / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    hashes = {path.name: digest(path.open("rb")) for path in (portable, kit)}
    check(sorted(sums) == sorted(f"{sha}  {name}" for name, sha in hashes.items()), "Asset digest mismatch")
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    args.out.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(kit) as outer, zipfile.ZipFile(portable) as engine:
        for archive in (outer, engine):
            seen = set()
            for item in archive.infolist():
                key = item.filename.replace("\\", "/").casefold()
                check(not key.startswith("/") and ":" not in key and ".." not in key.split("/")
                      and key not in seen and (item.external_attr >> 28) != 10, "Unexpected ZIP entry")
                seen.add(key)
        manifest = json.loads(outer.read("hiprt.json"))
        build = json.loads(engine.read("build.json"))
        check(manifest["commit"] == head and build["source"] == "https://github.com/wink-/baku/tree/" + head,
              "Source commit mismatch")
        check(build["base"] == upstream, "Upstream commit mismatch")
        check(build["version"] == args.version and build["cargoLock"] == digest((ROOT / "Cargo.lock").open("rb")),
              "Version or lockfile mismatch")
        check(build["signerSHA256"] == manifest["signerSHA256"] == PIN, "Unexpected certificate pin")
        check(digest(outer.open("baku-hiprt.zip")) == manifest["archive"] == hashes[portable.name],
              "Kit engine mismatch")
        check(digest(outer.open("baku.bundle")) == manifest["bundle"], "Source bundle mismatch")
        check(digest(outer.open("hiprt-launcher.exe")) == manifest["launcher"], "Launcher mismatch")
        for arch in build["amdKernels"]:
            directory = "lib/5.3/scripts/addons_core/cycles/lib/"
            for leaf in (f"kernel_{arch}.fatbin.zst", f"kernel_rt_{arch}.hipfb.zst"):
                check(engine.getinfo(directory + leaf).file_size > 0, "Empty kernel")
        check(len(set(build["amdKernels"])) == 19, "Incomplete AMD kernel set")
        for entry in (*FILES, "hiprt-launcher.exe"):
            source = outer if entry == "hiprt-launcher.exe" else engine
            path = args.out / Path(entry).name
            with source.open(entry) as src, path.open("xb") as dest:
                shutil.copyfileobj(src, dest)
            verify(path, args)
    print(f"Verified release {args.version} at {head}")


if __name__ == "__main__":
    main()
