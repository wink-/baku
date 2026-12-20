"""Offline controls for the Windows package gate. No GPU or Blender required."""
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import windows_kernels as pins


class KernelTests(unittest.TestCase):
    def test_inventory(self):
        rows = pins.pins()
        self.assertEqual(len(rows), 57)
        self.assertEqual(len(pins.architectures(rows)), 19)
        self.assertIn("kernel_rt_gfx1032.hipfb.zst", rows)

    def test_contents(self):
        files = {"hip": b"abc", "rt": b"def"}
        expected = {n: {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                    for n, b in files.items()}
        with patch.object(pins, "pins", return_value=expected):
            pins.verify(list(files), files.get)
            for names in [[], ["hip"], ["hip", "rt", "hip"], ["hip", "rt", "extra"]]:
                with self.assertRaises(ValueError):
                    pins.verify(names, files.get)
            for corrupt in [b"", b"de", b"abc", b"defg", b"deg"]:
                with self.assertRaisesRegex(ValueError, "failed for rt"):
                    pins.verify(list(files), dict(files, rt=corrupt).get)

    def test_windows_archive_paths(self):
        for bad in ["../x", "a/./b", "a./b", "C:/a", "a\\b", "/foo", "BIN/BA.EXE"]:
            with zipfile.ZipFile(io.BytesIO(), "w") as archive:
                archive.writestr("bin/ba.exe", b"stub")
                archive.writestr(bad, b"extra")
                with self.assertRaisesRegex(ValueError, "Unsafe or duplicate"):
                    pins.verify_archive(archive)

    def test_stock_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "stock.zip"
            fake.touch()
            with self.assertRaises(ValueError):
                pins.regenerate(fake)


if __name__ == "__main__":
    unittest.main()
