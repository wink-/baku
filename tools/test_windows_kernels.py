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
        self.assertEqual(len(pins.selected("full")), 57)
        amd = pins.selected("radeon")
        self.assertEqual(len(amd), 38)
        for n in amd:
            if n.startswith("kernel_gfx"):
                self.assertIn(n.replace("kernel_", "kernel_rt_").replace(".fatbin.", ".hipfb."), amd)
        self.assertEqual(set(pins.selected("gfx1032")),
                         {"kernel_gfx1032.fatbin.zst", "kernel_rt_gfx1032.hipfb.zst"})
        with self.assertRaises(ValueError):
            pins.selected("unknown")

    def test_contents(self):
        files = {"hip": b"abc", "rt": b"def"}
        expected = {n: {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
                    for n, b in files.items()}
        with patch.object(pins, "selected", return_value=expected):
            pins.verify(list(files), files.get, "gfx1032")
            for names in [[], ["hip"], ["hip", "rt", "hip"], ["hip", "rt", "extra"]]:
                with self.assertRaises(ValueError):
                    pins.verify(names, files.get, "gfx1032")
            for corrupt in [b"", b"de", b"abc", b"defg", b"deg"]:
                with self.assertRaisesRegex(ValueError, "failed for rt"):
                    pins.verify(list(files), dict(files, rt=corrupt).get, "gfx1032")

    def test_windows_archive_paths(self):
        for bad in ["../x", "a/./b", "a./b", "C:/a", "a\\b", "/foo", "BIN/BA.EXE"]:
            with zipfile.ZipFile(io.BytesIO(), "w") as archive:
                archive.writestr("bin/ba.exe", b"stub")
                archive.writestr(bad, b"extra")
                with self.assertRaisesRegex(ValueError, "Unsafe or duplicate"):
                    pins.verify_archive(archive, "full")

    def test_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "source"
            kernels = Path("scripts/addons_core/cycles/lib")
            (data / kernels).mkdir(parents=True)
            for name in pins.selected("full"):
                (data / kernels / name).touch()
            for name in ["datafiles/fonts", "datafiles/colormanagement", "datafiles/icons"]:
                (data / name).mkdir(parents=True)
            for variant in pins.VARIANTS:
                dest = root / variant
                pins.stage_data(data, dest, variant)
                self.assertEqual({p.name for p in (dest / kernels).iterdir()}, set(pins.selected(variant)))
                self.assertTrue((dest / "datafiles/fonts").is_dir())
                self.assertTrue((dest / "datafiles/colormanagement").is_dir())
                self.assertEqual((dest / "datafiles/icons").exists(), variant == "full")
                with self.assertRaises(FileExistsError):
                    pins.stage_data(data, dest, variant)
            self.assertEqual(len(list((data / kernels).iterdir())), 57)
            with self.assertRaises(ValueError):
                pins.regenerate(next((data / kernels).iterdir()))
            with self.assertRaises(ValueError):
                pins.verify_library(next((data / kernels).iterdir()))


if __name__ == "__main__":
    unittest.main()
