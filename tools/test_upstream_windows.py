"""Exercise the read-only official ZIP probe with synthetic archives."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile

import upstream_windows as upstream
import windows_kernels as kernels


class UpstreamTests(unittest.TestCase):
    def inspect(self, hip=(), rt=(), extra=(), runtime=True, bad_digest=False):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "official.zip"
            with zipfile.ZipFile(f, "w") as z:
                for name in ("bin/ba.exe", "bin/ba-daemon.exe", "bin/baku.dll", *extra):
                    z.writestr(name, b"x")
                if runtime:
                    z.writestr("bin/hiprt0200564.dll", b"x")
                for arch in hip:
                    z.writestr(kernels.DIRECTORY + f"kernel_{arch}.fatbin.zst", b"x")
                for arch in rt:
                    z.writestr(kernels.DIRECTORY + f"kernel_rt_{arch}.hipfb.zst", b"x")
            digest = hashlib.sha256(f.read_bytes()).hexdigest()
            result = upstream.inspect(f, "0" * 64 if bad_digest else digest)
            self.assertFalse(result["hardwareVerified"])
            return result

    def test_coverage(self):
        all_amd = set(kernels.architectures(kernels.pins()))
        self.assertEqual(self.inspect()["hip"], [])
        self.assertEqual(self.inspect(all_amd - {"gfx1032"}, all_amd)["status"], "no reference HIP kernel")
        self.assertEqual(self.inspect(all_amd)["status"], "standard HIP candidate")
        self.assertEqual(self.inspect(all_amd, all_amd, runtime=False)["status"], "standard HIP candidate")
        partial = self.inspect(all_amd, ["gfx1032"])
        self.assertEqual(len(partial["missingPairs"]), 18)
        self.assertEqual(self.inspect(all_amd, all_amd)["status"], "ready for manual hardware checks")

    def test_bad_digest_or_ambiguous_names(self):
        with self.assertRaises(SystemExit):
            self.inspect(bad_digest=True)
        for name in ("bin/BA.exe", "../escape", "C:/x", "bin/foo./x"):
            with self.assertRaises(SystemExit):
                self.inspect(extra=[name])


if __name__ == "__main__":
    unittest.main()
