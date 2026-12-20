"""Apply the exact Windows overlay to pristine, digest-pinned Blender sources."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCHES = ("blender-5.3-ba-lib.patch", "windows-hiprt.patch", "windows-kernels.patch")


def check(archive, tree=None):
    script = (ROOT / "tools/build-blender.ps1").read_text()
    expected = re.search(r"Install-Tree \$src '[a-f0-9]{40}' '([a-f0-9]{64})'", script)
    with archive.open("rb") as stream:
        if not expected or hashlib.file_digest(stream, "sha256").hexdigest() != expected[1]:
            raise ValueError("Wrong Blender source archive")
    def source(name):
        if tree is None:
            return (ROOT / name).read_bytes()
        # Read blobs from the proposed merge. Never use a checkout or run its scripts.
        return subprocess.check_output(["git", "show", f"{tree}:{name}"], cwd=ROOT)

    if tree:
        candidate = source("tools/build-blender.ps1").decode("utf-8")
        if expected[0] not in candidate:
            raise ValueError("Merged Blender pin changed. Review the source update first.")
    existing, added, patches = set(), set(), {}

    for patch in PATCHES:
        patches[patch] = source("patches/" + patch).replace(b"\r\n", b"\n")
        diff = patches[patch].decode("utf-8")
        if re.search(r"^(?:new file |old |new )mode (?:120000|160000)", diff, re.M):
            raise ValueError("Expected regular files in the Blender overlay")
        for old, new in re.findall(r"^--- (.+)\n\+\+\+ (.+)$", diff, re.M):
            if old == "/dev/null":
                added.add(new[2:])
            elif old[2:] not in added:
                existing.add(old[2:])
    if not existing or any(not re.fullmatch(r"[A-Za-z0-9_./+-]+", p) or ".." in p or p.startswith(("/", "-"))
                           for p in existing):
        raise ValueError("Unexpected patch paths")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(work.parent))
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
            env.pop(key, None)
        # Only decompress the touched source files. Never execute the extracted tree.
        subprocess.run(["cmake", "-E", "tar", "xf", str(archive.resolve()), *sorted(existing)], cwd=work, check=True)
        for patch in PATCHES:
            subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=patches[patch],
                           cwd=work, env=env, check=True)
            print(f"Applied {patch}")
        for leaf, marker in (("source/creator/ba_shim.cc", "CCL_available_devices(device_type, &refusal)"),
                             ("intern/cycles/device/hiprt/queue.cpp", "BAKU_HIPRT_DISPATCH"),
                             ("intern/cycles/device/device.cpp", "baku_windows_kernels.h")):
            if marker not in (work / leaf).read_text(encoding="utf-8"):
                raise ValueError(f"Missing Windows patch in {leaf}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    check(parser.parse_args().archive)
