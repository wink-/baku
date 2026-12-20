"""Bind a Windows native install to the recipe actually compiled into baku.dll.

Run configure after CMake and before Ninja. Seal only fresh unsigned output.
Package verification never manufactures metadata for an existing DLL.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import windows_kernels as kernels

ROOT = Path(__file__).resolve().parents[1]
RECIPE = (
    "patches/blender-5.3-ba-lib.patch", "patches/windows-hiprt.patch",
    "patches/windows-kernels.patch", "tools/build-blender.ps1",
    "tools/build-usd-nopy.ps1", "tools/msvc.ps1", "tools/windows-kernels.h",
    "tools/windows-kernels.json", "tools/windows_kernels.py", "tools/windows_native.py",
)
REQUIRED = {"CMAKE_BUILD_TYPE": "Release", "CMAKE_GENERATOR": "Ninja",
            "WITH_BAKU_LIB": "ON", "WITH_HEADLESS": "ON", "WITH_PYTHON": "OFF",
            "WITH_CYCLES": "ON", "WITH_CYCLES_DEVICE_HIP": "ON",
            "WITH_CYCLES_DEVICE_HIPRT": "ON", "WITH_CYCLES_HIP_BINARIES": "OFF",
            "WITH_CYCLES_DEVICE_CUDA": "ON", "WITH_CYCLES_DEVICE_OPTIX": "ON",
            "WITH_USD": "ON", "WITH_KTX": "ON", "WITH_OPENIMAGEDENOISE": "ON"}
SIGNED_NATIVE = ("baku.dll", "usd_ms.dll", "bf_intern_ktx_bridge.dll")
ID_PREFIX = b"BAKU_WINDOWS_NATIVE_V1:"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")


def recipe():
    # A Linux verifier and a Windows checkout must agree even with autocrlf.
    return {path: sha((ROOT / path).read_bytes().replace(b"\r\n", b"\n")) for path in RECIPE}


def identity(inputs):
    return ID_PREFIX + sha(canonical(inputs)).encode("ascii")


def write_changed(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def source_pins():
    # Surface the pins from the checked-in installers without a second version list.
    ps = (ROOT / "tools/build-blender.ps1").read_text()
    usd = (ROOT / "tools/build-usd-nopy.ps1").read_text()
    def field(pattern, text=ps):
        match = re.search(pattern, text)
        require(match, f"Missing native source pin {pattern}")
        return match[1]
    return {"blender": field(r"Install-Tree \$src '([a-f0-9]{40})'"),
            "libraries": field(r"Install-Tree \$libs '([a-f0-9]{40})'"),
            "optix": field(r"\$optixCommit = '([a-f0-9]{40})'"),
            "usdSHA256": field(r"\$UsdSha256 = '([a-f0-9]{64})'", usd),
            "stockSHA256": kernels.STOCK}


def cmake_inputs(build):
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
    values = dict(re.findall(r"^(\w+):\w+=(.*)$", cache, re.M))
    for key, value in REQUIRED.items():
        require(values.get(key) == value, f"Expected {key}={value} in CMakeCache.txt")
    require(values["BAKU_LIB_PATCH"] == recipe()[RECIPE[0]], "Unexpected Baku shim")
    version = ".".join(values["CMAKE_CACHE_" + v + "_VERSION"] for v in ("MAJOR", "MINOR", "PATCH"))
    compiler = Path(values["CMAKE_CXX_COMPILER"])
    configs = list((build / "CMakeFiles").glob(version + "*/CMakeCXXCompiler.cmake"))
    require(len(configs) == 1, "Expected one CMake compiler configuration")
    info = configs[0].read_text(encoding="utf-8")
    msvc = re.search(r'set\(CMAKE_CXX_COMPILER_VERSION "([0-9.]+)"\)', info)
    require(msvc and 'set(CMAKE_CXX_COMPILER_ID "MSVC")' in info, "Expected MSVC")
    flags = {k: v for k, v in values.items() if k.startswith("WITH_") and v in ("ON", "OFF")}
    flags.update({k: values[k] for k in (*REQUIRED, "CMAKE_CXX_FLAGS_RELEASE", "BAKU_LIB_PATCH")})
    return {"cmake": version, "compiler": "MSVC " + msvc[1], "compilerSHA256": sha(compiler.read_bytes()),
            "options": flags, "usdSHA256": sha((Path(values["LIBDIR"]) / "usd/lib/usd_ms.dll").read_bytes())}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def configure(build, header):
    require(not git("status", "--porcelain", "--", *RECIPE), "Commit the native recipe before building")
    inputs = {"recipe": recipe(), "sources": source_pins(), "commit": git("rev-parse", "HEAD"),
              "upstream": json.loads((ROOT / "tools/radeon-upstream.json").read_text()),
              "configuration": cmake_inputs(build)}
    write_changed(build / "baku-inputs.json", canonical(inputs))
    write_changed(header, b'#define BAKU_NATIVE_ID "' + identity(inputs) + b'"\n')


def verify_inputs(inputs):
    require(inputs["recipe"] == recipe(), "Native inputs changed. Rebuild with tools/build-blender.ps1")
    require(inputs["sources"] == source_pins(), "Native source pins changed")
    revision = inputs["commit"]
    require(re.fullmatch(r"[0-9a-f]{40}", revision), "Invalid native source commit")
    require(git("merge-base", "HEAD", revision) == revision, "Native source is not an ancestor of this checkout")
    require(json.loads(git("show", revision + ":tools/radeon-upstream.json")) == inputs["upstream"],
            "Native upstream pin mismatch")
    require(not git("diff", "--name-only", revision, "HEAD", "--", *RECIPE), "Native recipe changed since build")
    options = inputs["configuration"]["options"]
    require(all(options.get(k) == v for k, v in REQUIRED.items()), "Unexpected native configuration")
    require(options["BAKU_LIB_PATCH"] == inputs["recipe"][RECIPE[0]], "Native shim mismatch")


def pe_fields(data):
    """Offsets of the PE32+ checksum and certificate table for SignTool's three inputs."""
    require(data[:2] == b"MZ", "Expected PE input")
    pe = struct.unpack_from("<I", data, 60)[0]
    opt = pe + 24
    require(data[pe:pe+6] == b"PE\x00\x00\x64\x86" and data[opt:opt+2] == b"\x0b\x02", "Expected AMD64 PE32+")
    return opt + 64, opt + 112 + 4 * 8


def unsigned_record(data):
    checksum, table = pe_fields(data)
    require(data[table:table+8] == bytes(8), "Seal the unsigned native install before signing")
    return {"bytes": len(data), "sha256": sha(data), "checksum": data[checksum:checksum+4].hex()}


def check_image(data, record, signed):
    # Reconstruct the exact pre-sign bytes. This is a provenance check only.
    # Signer, timestamp and signature validation are independent release gates.
    if signed:
        checksum, table = pe_fields(data)
        start, length = struct.unpack_from("<II", data, table)
        size = record["bytes"]
        require(start == (size + 7) // 8 * 8 and start + length == len(data) and length >= 8
                and not any(data[size:start]), "Invalid certificate bounds")
        original = bytearray(data[:size])
        original[checksum:checksum+4] = bytes.fromhex(record["checksum"])
        original[table:table+8] = bytes(8)
        data = original
    require(unsigned_record(data) == record, "Native DLL differs from the build output")


def verify_dll(inputs, image):
    # Require a single read-only linked section. Appending an ID to an older DLL cannot qualify it.
    pe_fields(image)
    pe = struct.unpack_from("<I", image, 60)[0]
    count, optional = struct.unpack_from("<H12xH", image, pe + 6)
    first = pe + 24 + optional
    require(0 < count <= 96 and first + count * 40 <= len(image), "Invalid PE section table")
    sections = [offset for offset in range(first, first + count * 40, 40)
                if image[offset:offset+8] == b".bakuid\0"]
    require(len(sections) == 1, "baku.dll lacks a unique native identity section")
    size, raw_size, at, flags = struct.unpack_from("<I4xII12xI", image, sections[0] + 8)
    marker = identity(inputs) + b"\0"
    require(flags == 0x40000040 and size == len(marker) <= raw_size and at + raw_size <= len(image)
            and image[at:at+size] == marker, "baku.dll lacks the compiled native identity")
    require(all(p["sha256"].encode("ascii") in image for p in kernels.pins().values()), "Stale kernel guard")


def verify(manifest, read, signed=False):
    inputs = manifest["inputs"]
    verify_inputs(inputs)
    for name in SIGNED_NATIVE:
        data = read(name)
        check_image(data, manifest["files"][name], signed)
        if name == "baku.dll":
            verify_dll(inputs, data)
    require(inputs["configuration"]["usdSHA256"] == manifest["files"]["usd_ms.dll"]["sha256"],
            "USD differs from the configured overlay")
    for name, digest in manifest["runtime"].items():
        require(re.fullmatch(r"[\w.-]+\.dll", name, re.I) and sha(read(name)) == digest,
                f"Runtime dependency mismatch: {name}")
    require("hiprt0200564.dll" in manifest["runtime"] and "OpenImageDenoise_device_hip.dll" in manifest["runtime"],
            "Missing AMD dependencies")


def seal(build, install):
    inputs = json.loads((build / "baku-inputs.json").read_bytes())
    require(inputs["configuration"] == cmake_inputs(build), "Configuration changed during build")
    read = lambda name: (install / name).read_bytes()
    manifest = {"inputs": inputs, "files": {n: unsigned_record(read(n)) for n in SIGNED_NATIVE},
                "runtime": {f.name: sha(f.read_bytes()) for f in install.glob("*.dll") if f.name not in SIGNED_NATIVE},
                "link": {n: sha(read(n)) for n in ("baku.lib", "include/ba_shim.h", "include/ba_shim_freestyle.h")}}
    verify(manifest, read)
    write_changed(install / "native.json", canonical(manifest) + b"\n")


def check_directory(root, package=False, signed=False):
    manifest = json.loads((root / "native.json").read_bytes())
    binary = root / "bin" if package else root
    if not package:
        for n in ("baku.lib", "include/ba_shim.h", "include/ba_shim_freestyle.h"):
            require(sha((root / n).read_bytes()) == manifest["link"][n], f"Native link input mismatch: {n}")
    require({p.name for p in binary.glob("*.dll")} == set(SIGNED_NATIVE) | manifest["runtime"].keys(),
            "Native DLL inventory changed")
    verify(manifest, lambda name: (binary / name).read_bytes(), signed)
    kernels.verify_directory(root / (kernels.DIRECTORY if package else kernels.DIRECTORY[4:]))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("configure", "seal", "install", "stage", "signed"))
    p.add_argument("path", type=Path)
    p.add_argument("--build", type=Path)
    args = p.parse_args()
    if args.action in ("configure", "seal"):
        require(args.build, "Supply --build")
        (configure if args.action == "configure" else seal)(args.build, args.path)
    else:
        check_directory(args.path, args.action != "install", args.action == "signed")


if __name__ == "__main__":
    main()
