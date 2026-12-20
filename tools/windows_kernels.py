"""Build-time kernel pins. Only the hash-checked stock ZIP can regenerate them."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

STOCK = "3ac567a63d59d9934f7b9213bfb27ba05760e1fb366f8f55c381573ec3eabfa8"
PINS = Path(__file__).with_name("windows-kernels.json")
DIRECTORY = "lib/5.3/scripts/addons_core/cycles/lib/"
PREFIX = "blender-5.3.0-windows-x64/" + DIRECTORY[4:]


def regenerate(stock):
    with stock.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != STOCK:
        raise ValueError("Expected the pinned Blender 5.3.0 Windows x64 ZIP")
    with zipfile.ZipFile(stock) as z:
        rows = {}
        for name in sorted(z.namelist()):
            if not name.startswith(PREFIX + "kernel_") or not name.endswith(".zst"):
                continue
            data = z.read(name)
            rows[name[len(PREFIX):]] = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    if len(rows) != 57:
        raise ValueError("Unexpected Blender kernel inventory")
    PINS.write_text(json.dumps(rows, indent=2) + "\n", encoding="ascii", newline="\n")


def pins():
    rows = json.loads(PINS.read_text(encoding="ascii"))
    arches = architectures(rows)
    if len(rows) != 57 or len(arches) != 19 or "gfx1032" not in arches or any(
            f"kernel_rt_{arch}.hipfb.zst" not in rows for arch in arches):
        raise ValueError("Unexpected Blender kernel inventory")
    return rows


def architectures(rows):
    return sorted(n[7:].split(".")[0] for n in rows if n.startswith("kernel_gfx") and n.endswith(".fatbin.zst"))


def verify(names, read):
    expected = pins()
    if sorted(names) != sorted(expected):
        raise ValueError(f"Expected exact pinned kernel set, missing {sorted(expected.keys() - set(names))}, "
                         f"extra {sorted(set(names) - expected.keys())} or duplicate entries")
    for name, pin in expected.items():
        data = read(name)
        if len(data) != pin["bytes"] or hashlib.sha256(data).hexdigest() != pin["sha256"]:
            raise ValueError(f"Kernel verification failed for {name}")


def verify_archive(z):
    names = []
    seen = set()
    for item in z.infolist():
        path = item.filename.rstrip("/")
        key = path.casefold()
        if (item.orig_filename != item.filename or key in seen or "\\" in path or ":" in path or item.external_attr >> 28 == 10
                or any(not part or part.endswith((".", " ")) for part in path.split("/"))):
            raise ValueError(f"Unsafe or duplicate archive member: {path}")
        seen.add(key)
        if key.startswith(DIRECTORY) and not item.is_dir():
            if not path.startswith(DIRECTORY):
                raise ValueError(f"Unexpected kernel path: {path}")
            names.append(path[len(DIRECTORY):])
    verify(names, lambda n: z.read(DIRECTORY + n))


def verify_directory(directory):
    files = list(directory.iterdir())
    if any(not f.is_file() or f.is_symlink() for f in files):
        raise ValueError("Expected regular kernel files")
    verify([f.name for f in files], lambda n: (directory / n).read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for op in ("regenerate", "header", "check", "archive"):
        group.add_argument("--" + op, type=Path)
    args = parser.parse_args()
    if args.regenerate:
        regenerate(args.regenerate)
    elif args.header:
        # The runtime trusts compiled pins, never a manifest beside the binaries.
        rows = [f'  {{"{n}", {p["bytes"]}, "{p["sha256"]}"}},\n' for n, p in pins().items()]
        data = "".join(rows).encode("ascii")
        if not args.header.exists() or args.header.read_bytes() != data:
            args.header.write_bytes(data)
    elif args.archive:
        with zipfile.ZipFile(args.archive) as z:
            verify_archive(z)
    else:
        verify_directory(args.check)


if __name__ == "__main__":
    main()
