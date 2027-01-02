# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""TEMDD: the C core, translated to the machine code of each target CPU, codes
bit-identically to the Python specification and decodes across machines."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

from tools import qikvrt_codec as C

ROOT = pathlib.Path(__file__).resolve().parents[1]
C90 = ["-std=c90", "-pedantic-errors", "-Wall", "-Wextra", "-Werror", "-O2", "-Iinclude"]
# (toolchain prefix, emulator, extra flags); word size and byte order differ on purpose
TARGETS = [
    ("aarch64-linux-gnu", "qemu-aarch64", []),        # 64-bit little-endian
    ("arm-linux-gnueabihf", "qemu-arm", []),          # 32-bit little-endian
    ("riscv64-linux-gnu", "qemu-riscv64", []),        # 64-bit little-endian, RISC-V
    ("powerpc-linux-gnu", "qemu-ppc", []),            # 32-bit big-endian
    ("s390x-linux-gnu", "qemu-s390x", []),            # 64-bit big-endian
    ("m68k-linux-gnu", "qemu-m68k", ["-m68000"]),     # 32-bit big-endian, 68000
]


class TargetMachines(unittest.TestCase):
    def test_every_available_target_is_bit_identical(self):
        data = (ROOT / "AI").read_bytes()[:4000]
        os.environ["QIKVRT_QKC_PURE"] = "1"
        try:
            reference = C.compress(data, order=4)
        finally:
            del os.environ["QIKVRT_QKC_PURE"]
        self.assertEqual(reference[4], C.MODELLED)
        ran = 0
        for prefix, emulator, flags in TARGETS:
            cc = shutil.which(prefix + "-gcc")
            if not (cc and shutil.which(emulator)):
                continue
            with self.subTest(target=prefix), tempfile.TemporaryDirectory() as d:
                d = pathlib.Path(d)
                subprocess.run([cc, *flags, "-static", *C90, "src/qkc.c", "src/qkc_cli.c", "-o", str(d / "qkc")],
                               cwd=ROOT, check=True, capture_output=True)
                (d / "in").write_bytes(data)
                (d / "ref").write_bytes(reference)
                subprocess.run([emulator, str(d / "qkc"), "compress", str(d / "in"), str(d / "out"), "4"],
                               check=True, timeout=300)
                self.assertEqual((d / "out").read_bytes(), reference)      # same bytes as the specification
                subprocess.run([emulator, str(d / "qkc"), "decompress", str(d / "ref"), str(d / "back")],
                               check=True, timeout=300)
                self.assertEqual((d / "back").read_bytes(), data)          # decodes the specification's output
                ran += 1
        if not ran:
            self.skipTest("no cross toolchain with emulator available")


if __name__ == "__main__":
    unittest.main()
