"""Read-only check of the official Windows ZIP. Never run downloaded code."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from radeon_sync import UPSTREAM, api, number, require
from windows_kernels import architectures, pins


def inspect(path, digest):
    require(re.fullmatch("[a-f0-9]{64}", digest), "Expected a trusted SHA-256")
    with path.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == digest, "Official ZIP digest mismatch")
        with zipfile.ZipFile(stream) as z:
            seen = set()
            hip, rt = set(), set()
            total = 0
            for item in z.infolist():
                name = item.filename
                key = name.rstrip("/").casefold()
                total += item.file_size
                require(key not in seen and key and item.orig_filename == name and ":" not in name
                        and "\\" not in name and item.external_attr >> 28 != 10 and total <= 4 * 2**30
                        and all(part and not part.endswith((".", " ")) for part in key.split("/")),
                        "Ambiguous, unsafe or oversized official ZIP")
                seen.add(key)
                if item.is_dir() or not item.file_size:
                    continue
                match = re.fullmatch(r"lib/[^/]+/scripts/addons_core/cycles/lib/kernel_(rt_)?(gfx[0-9a-f]+)\.(fatbin|hipfb)\.zst", name)
                if match and bool(match[1]) == (match[3] == "hipfb"):
                    (rt if match[1] else hip).add(match[2])
            def present(n):
                return n in z.namelist() and z.getinfo(n).file_size > 0
            require(all(present("bin/" + leaf) for leaf in ("ba.exe", "ba-daemon.exe", "baku.dll")),
                    "Unexpected upstream package layout")
            runtimes = [n for n in z.namelist() if re.fullmatch(r"bin/hiprt[\w.-]*\.dll", n, re.I) and present(n)]
            required = set(architectures(pins()))
            status = ("no reference HIP kernel" if "gfx1032" not in hip else
                      "standard HIP candidate" if not runtimes or "gfx1032" not in rt else
                      "HIP RT candidate with incomplete coverage" if required - (hip & rt) else
                      "ready for manual hardware checks")
            return dict(sha256=digest, status=status, hip=sorted(hip), hiprt=sorted(rt),
                        missingPairs=sorted(required - (hip & rt)), runtime=runtimes,
                        hipDenoiser=present("bin/OpenImageDenoise_device_hip.dll"),
                        hardwareVerified=False)


def latest(folder):
    release = api(f"repos/{UPSTREAM}/releases/latest")
    tag = release["tag_name"]
    number(tag)
    require(not release["draft"] and not release["prerelease"], "Expected a stable release")
    name = f"baku-{tag[1:]}-windows-x64.zip"
    matches = [f for f in release["assets"] if f["name"] == name]
    require(len(matches) == 1 and 0 < matches[0]["size"] <= 1024**3, "Expected one official Windows ZIP")
    checksum = matches[0].get("digest") or ""
    require(re.fullmatch("sha256:[0-9a-f]{64}", checksum), "Missing official ZIP digest")
    subprocess.run(["gh", "release", "download", tag, "--repo", UPSTREAM, "--pattern", name,
                    "--dir", str(folder)], check=True)
    return {"tag": tag, **inspect(folder / name, checksum[7:])}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--latest", action="store_true")
    group.add_argument("--archive", type=Path)
    p.add_argument("--sha256", help="Required for local ZIPs")
    p.add_argument("--report", type=Path)
    args = p.parse_args()
    if args.latest:
        with tempfile.TemporaryDirectory() as tmp:
            data = latest(Path(tmp))
    else:
        data = inspect(args.archive, (args.sha256 or "").lower())
    result = json.dumps(data, indent=2)
    print(result)
    if args.report:
        args.report.write_text(result + "\n", encoding="utf-8")
    if os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            print(f"### Official Windows {data.get('tag', '')}\n{data['status']}. "
                  f"Found {len(data['hip'])} HIP and {len(data['hiprt'])} RT kernels. "
                  "Hardware and performance still require a reviewed local test.", file=f)


if __name__ == "__main__":
    main()
