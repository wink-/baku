"""Offline tests for native provenance. Never loads a PE or signs files."""
import copy
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import windows_native as n


def image():
    data = bytearray(1024)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 128)
    data[128:134] = b"PE\x00\x00\x64\x86"
    data[152:154] = b"\x0b\x02"
    return data


class NativeTests(unittest.TestCase):
    def test_unsigned_and_signed_image(self):
        data = image()
        record = n.unsigned_record(data)
        n.check_image(data, record, False)
        offset, directory = n.pe_fields(data)
        struct.pack_into("<I", data, offset, 125)
        struct.pack_into("<II", data, directory, len(data), 16)
        data += b"x" * 16  # Simulate PE layout changes, never signature validity.
        n.check_image(data, record, True)
        with self.assertRaises(ValueError):
            n.check_image(data, record, False)
        with self.assertRaises(ValueError):
            n.check_image(data + b"extra", record, True)
        data[701] ^= 1
        with self.assertRaises(ValueError):
            n.check_image(data, record, True)

    def test_manifest_cannot_relabel_a_dll(self):
        inputs = {"recipe": n.recipe(), "sources": n.source_pins()}
        pins = b"".join(p["sha256"].encode() for p in n.kernels.pins().values())
        compiled = pins + n.identity(inputs) + b"\0"
        n.verify_dll(inputs, compiled)
        for path in n.RECIPE:
            stale = copy.deepcopy(inputs)
            stale["recipe"][path] = "0" * 64
            with self.assertRaises(ValueError):
                n.verify_dll(stale, compiled)
        with self.assertRaises(ValueError):
            n.verify_dll(inputs, pins)

    def test_wrong_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            values = dict(n.REQUIRED, WITH_CYCLES_DEVICE_HIPRT="OFF")
            (folder / "CMakeCache.txt").write_text("\n".join(f"{k}:BOOL={v}" for k, v in values.items()))
            with self.assertRaisesRegex(ValueError, "WITH_CYCLES_DEVICE_HIPRT"):
                n.cmake_inputs(folder)

    def test_stale_recipe_and_wrong_ancestry(self):
        with self.assertRaisesRegex(ValueError, "Native inputs changed"):
            n.verify_inputs({"recipe": {}})
        with patch.object(n, "git", return_value="f" * 40):
            with self.assertRaisesRegex(ValueError, "ancestor"):
                n.verify_inputs({"recipe": n.recipe(), "sources": n.source_pins(), "commit": "0" * 40})


if __name__ == "__main__":
    unittest.main()
