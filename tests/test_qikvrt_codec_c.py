# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""TEMDD: the ANSI C (C90) core codes bit-identically to the Python specification."""
import os
import pathlib
import random
import shutil
import subprocess
import tempfile
import unittest
import zlib

from tools import qikvrt_codec as C

ROOT = pathlib.Path(__file__).resolve().parents[1]
CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("gcc")
C90 = ["-std=c90", "-pedantic", "-Wall", "-Wextra", "-Werror"]


def modelled(data, order=C.DEFAULT_ORDER):
    return (C.MAGIC + bytes([C.MODELLED]) + C._varint(order) + C._varint(C.DEFAULT_LIMIT)
            + C._varint(len(data)) + zlib.crc32(data).to_bytes(4, "big")
            + C._encode(data, order, C.DEFAULT_LIMIT))


@unittest.skipUnless(CC, "no C compiler")
class AnsiCCore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.exe = pathlib.Path(cls.dir.name) / "qkc"
        subprocess.run([CC, *C90, "-O2", "-Iinclude", "src/qkc.c", "src/qkc_cli.c", "-o", str(cls.exe)],
                       cwd=ROOT, check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def run_qkc(self, *args):
        return subprocess.run([str(self.exe), *args], capture_output=True, text=True)

    def roundtrip(self, data, order=C.DEFAULT_ORDER):
        d = pathlib.Path(self.dir.name)
        (d / "in").write_bytes(data)
        self.assertEqual(self.run_qkc("compress", str(d / "in"), str(d / "c"), str(order)).returncode, 0)
        blob = (d / "c").read_bytes()
        self.assertEqual(C.decompress(blob), data)                    # Python reads C
        self.assertEqual(self.run_qkc("decompress", str(d / "c"), str(d / "out")).returncode, 0)
        self.assertEqual((d / "out").read_bytes(), data)             # C reads C
        return blob

    def test_tables_header_is_generated_from_the_exact_tables(self):
        self.assertEqual((ROOT / "include/qikvrt/qkc_tables.h").read_text(), C.c_tables())

    def test_modelled_output_is_bit_identical_to_python(self):
        rng = random.Random(5)
        text = (ROOT / "AI").read_bytes()[:6000]
        for data, order in ((text, 4), (text[:2000], 0), (text[:2000], 2), (b"a" * 3000, 4),
                            (bytes(rng.choice(b"abcd") for _ in range(3000)), 3)):
            with self.subTest(n=len(data), order=order):
                blob = self.roundtrip(data, order)
                self.assertEqual(blob[4], C.MODELLED)
                self.assertEqual(blob, modelled(data, order))

    def test_edge_cases_and_bounded_expansion(self):
        for data in (b"", b"\x00", bytes(range(256)), os.urandom(2000)):
            with self.subTest(n=len(data)):
                blob = self.roundtrip(data)
                self.assertLessEqual(len(blob), len(data) + C.HEADER_MAX)

    def test_python_output_is_read_and_corruption_detected(self):
        d = pathlib.Path(self.dir.name)
        data = (ROOT / "AI").read_bytes()[:3000]
        blob = bytearray(modelled(data))
        (d / "p").write_bytes(bytes(blob))
        self.assertEqual(self.run_qkc("decompress", str(d / "p"), str(d / "o")).returncode, 0)
        self.assertEqual((d / "o").read_bytes(), data)
        blob[len(blob) // 2] ^= 0x10
        (d / "bad").write_bytes(bytes(blob))
        self.assertNotEqual(self.run_qkc("decompress", str(d / "bad"), str(d / "o2")).returncode, 0)


@unittest.skipUnless(CC, "no C compiler")
class EvolutionaryCrossTest(unittest.TestCase):
    """Specification and C core test each other on random streams."""

    def test_native_and_python_agree_on_random_streams(self):
        import ctypes
        with tempfile.TemporaryDirectory() as d:
            lib = pathlib.Path(d) / "libqkc.so"
            subprocess.run([CC, *C90, "-O2", "-fPIC", "-shared", "-Iinclude", "src/qkc.c", "-o", str(lib)],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            ctypes.CDLL(str(lib))
            rng = random.Random(25122026)
            for trial in range(12):
                n = rng.randrange(0, 2500)
                alphabet = bytes(rng.sample(range(256), rng.randrange(1, 257)))
                data = bytes(rng.choice(alphabet) for _ in range(n))
                order = rng.randrange(0, 7)
                with self.subTest(trial=trial, n=n, order=order):
                    os.environ["QIKVRT_QKC_PURE"] = "1"
                    pure = C._encode(data, order, C.DEFAULT_LIMIT)
                    del os.environ["QIKVRT_QKC_PURE"]
                    os.environ["QIKVRT_QKC_LIB"] = str(lib)
                    try:
                        native = C._encode(data, order, C.DEFAULT_LIMIT)
                        back = C._decode(native, len(data), order, C.DEFAULT_LIMIT)
                    finally:
                        del os.environ["QIKVRT_QKC_LIB"]
                    self.assertEqual(native, pure)
                    self.assertEqual(back, data)


if __name__ == "__main__":
    unittest.main()
