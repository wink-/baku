"""Offline Windows release consistency check. Supply osslsigncode 2.16 and a TSA CA bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from radeon_sync import pinned
import windows_native as native
import windows_kernels as kernels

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


NOTICES = ("README.md", "SECURITY.md", "WINDOWS-SOURCES.md", "LICENSE", "check-radeon.ps1",
           "test-windows-hip.ps1", "espresso.js", "lib/license/blender/license.md",
           "lib/license/blender/licenses.json", "lib/license/blender/spdx/GPL-3.0-or-later.txt",
           "lib/license/ufbx-write-LICENSE.txt",
           *(f"lib/license/iroh-{name}-LICENSE-{kind}.txt"
             for name in ("blobs", "tickets") for kind in ("MIT", "APACHE")))


def metadata(version, signed, read):
    tag, upstream = pinned(ROOT)
    check(re.fullmatch(re.escape(tag[1:]) + r"-hiprt\.[1-9][0-9]*", version), "Unexpected release version")
    check(native.git("merge-base", "HEAD", upstream) == upstream, "Missing pinned upstream ancestry")
    return {"version": version, "base": upstream,
            "source": "https://github.com/wink-/baku/tree/" + native.git("rev-parse", "HEAD"),
            "cargoLock": digest((ROOT / "Cargo.lock").open("rb")),
            "signerSHA256": PIN if signed else None,
            "amdKernels": kernels.architectures(kernels.pins()),
            "nativeManifest": native.sha(read("native.json")),
            "binaries": {name: native.sha(read(name)) for name in FILES}}


def inspect(archive, version, signed):
    kernels.verify_archive(archive)
    build = json.loads(archive.read("build.json"))
    check(build == metadata(version, signed, archive.read), "Release identity, manifest or binary digest mismatch")
    manifest = json.loads(archive.read("native.json"))
    dlls = {n[4:] for n in archive.namelist() if n.startswith("bin/") and n.lower().endswith(".dll")}
    check(dlls == set(native.SIGNED_NATIVE) | manifest["runtime"].keys(), "Unexpected native DLL inventory")
    native.verify(manifest, lambda name: archive.read("bin/" + name), signed)
    for entry in NOTICES:
        check(archive.getinfo(entry).file_size > 0, f"Missing release file {entry}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--version", required=True)
    p.add_argument("--out", type=Path, help="new folder for the verified binaries")
    p.add_argument("--tsa", type=Path, default="/etc/ssl/certs/ca-certificates.crt")
    p.add_argument("--osslsigncode", default="osslsigncode")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--record", choices=("stage", "signed"), help="write local stage metadata only")
    mode.add_argument("--candidate", action="store_true", help="require unsigned candidate metadata")
    args = p.parse_args()
    if args.record:
        read = lambda n: (args.directory / n).read_bytes()
        data = metadata(args.version, args.record == "signed", read)
        (args.directory / "build.json").write_bytes(native.canonical(data) + b"\n")
        return
    portable = args.directory / f"baku-{args.version}-windows-x64.zip"
    check(set(args.directory.iterdir()) == {portable, args.directory / "SHA256SUMS"},
          "Expected just the Windows portable ZIP and SHA256SUMS")
    sums = (args.directory / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    check(sums == [f"{digest(portable.open('rb'))}  {portable.name}"], "Asset digest mismatch")
    with zipfile.ZipFile(portable) as engine:
        inspect(engine, args.version, not args.candidate)
        if args.candidate:
            print(f"Verified unsigned local candidate {args.version}")
            return
        check(args.out, "Supply --out for signature verification")
        args.out.mkdir(parents=True, exist_ok=False)
        for entry in FILES:
            path = args.out / Path(entry).name
            with engine.open(entry) as src, path.open("xb") as dest:
                shutil.copyfileobj(src, dest)
            verify(path, args)
    print(f"Verified signed release {args.version} at {native.git('rev-parse', 'HEAD')}")


if __name__ == "__main__":
    main()
