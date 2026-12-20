"""Build-time kernel pins. Only the hash-checked stock ZIP can regenerate them."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import zipfile

STOCK = "3ac567a63d59d9934f7b9213bfb27ba05760e1fb366f8f55c381573ec3eabfa8"
PINS = Path(__file__).with_name("windows-kernels.json")
DIRECTORY = "lib/5.3/scripts/addons_core/cycles/lib/"
PREFIX = "blender-5.3.0-windows-x64/" + DIRECTORY[4:]
VARIANTS = ("full", "radeon", "gfx1032")


def regenerate(stock):
    if hashlib.sha256(stock.read_bytes()).hexdigest() != STOCK:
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


def selected(variant):
    if variant not in VARIANTS:
        raise ValueError("Unknown Windows variant")
    rows = json.loads(PINS.read_text(encoding="ascii"))
    if variant == "full":
        return rows
    arch = "gfx1032." if variant == "gfx1032" else "gfx"
    return {n: v for n, v in rows.items() if n.startswith(("kernel_" + arch, "kernel_rt_" + arch))}


def verify(names, read, variant):
    expected = selected(variant)
    if sorted(names) != sorted(expected):
        raise ValueError(f"Expected exact {variant} kernel set, missing {sorted(expected.keys() - set(names))}, "
                         f"extra {sorted(set(names) - expected.keys())} or duplicate entries")
    for name, pin in expected.items():
        data = read(name)
        if len(data) != pin["bytes"] or hashlib.sha256(data).hexdigest() != pin["sha256"]:
            raise ValueError(f"Kernel verification failed for {name}")


def verify_archive(z, variant):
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
    verify(names, lambda n: z.read(DIRECTORY + n), variant)


def verify_library(library):
    # Detect a stale native build even when its public shim ABI is unchanged.
    image = library.read_bytes()
    if (b"Missing or corrupt Cycles kernel:" not in image
            or any(p["sha256"].encode("ascii") not in image for p in selected("full").values())):
        raise ValueError("Rebuild baku.dll with the current Windows kernel guard")


def stage_data(source, destination, variant):
    """Copy into a new stage. Never prune files in the input install."""
    omit = {"datafiles/locale", "datafiles/icons", "datafiles/studiolights/world",
            "scripts/addons_core/cycles/source"}
    kernels = "scripts/addons_core/cycles/lib"
    keep = selected(variant)

    def skip(directory, names):
        parent = Path(directory).relative_to(source)
        if parent.as_posix() == kernels:
            return set(names) - keep.keys()
        return [n for n in names if (parent / n).as_posix() in omit]

    shutil.copytree(source, destination, ignore=None if variant == "full" else skip)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for op in ("regenerate", "header", "check", "archive"):
        group.add_argument("--" + op, type=Path)
    group.add_argument("--stage-data", nargs=2, type=Path, metavar=("SOURCE", "DESTINATION"))
    parser.add_argument("--library", type=Path)
    parser.add_argument("--variant", choices=VARIANTS, default="full")
    args = parser.parse_args()
    if args.library:
        verify_library(args.library)
    if args.stage_data:
        stage_data(*args.stage_data, args.variant)
    elif args.regenerate:
        regenerate(args.regenerate)
    elif args.header:
        # The runtime trusts compiled pins, never a manifest beside the binaries.
        rows = [f'  {{"{n}", {p["bytes"]}, "{p["sha256"]}"}},\n' for n, p in selected("full").items()]
        data = "".join(rows).encode("ascii")
        if not args.header.exists() or args.header.read_bytes() != data:
            args.header.write_bytes(data)
    elif args.archive:
        with zipfile.ZipFile(args.archive) as z:
            verify_archive(z, args.variant)
    else:
        files = list(args.check.iterdir())
        if any(not f.is_file() or f.is_symlink() for f in files):
            raise ValueError("Expected regular kernel files")
        verify([f.name for f in files], lambda n: (args.check / n).read_bytes(), args.variant)


if __name__ == "__main__":
    main()
