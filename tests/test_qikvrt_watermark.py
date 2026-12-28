# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Local qualification of the QIK-VRT provenance watermark.
Offline: python3 -B -m unittest tests.test_qikvrt_watermark
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools.qikvrt_watermark import (  # noqa: E402
    SEED_MASK, derive_seed, embed_markdown, seed_of_stamp, verify, watermark,
)

ROOT = "Goldkelch/qik-vrt"


class SeedDerivation(unittest.TestCase):
    def test_seed_is_six_bit_and_reproducible(self):
        s1 = derive_seed(ROOT)
        s2 = derive_seed(ROOT)
        self.assertEqual(s1, s2)
        self.assertTrue(0 <= s1 <= SEED_MASK)
        self.assertEqual(SEED_MASK, 63)

    def test_different_roots_may_differ_but_stay_six_bit(self):
        for r in (ROOT, "ingolf-lohmann/qik-vrt", "x"):
            self.assertTrue(0 <= derive_seed(r) <= SEED_MASK)

    def test_empty_root_is_rejected(self):
        with self.assertRaises(ValueError):
            derive_seed("  ")


class Watermark(unittest.TestCase):
    def setUp(self):
        self.seed = derive_seed(ROOT)

    def test_stamp_is_deterministic_and_binds_content(self):
        a = watermark(b"hello", self.seed)
        self.assertEqual(a, watermark(b"hello", self.seed))
        self.assertNotEqual(a, watermark(b"hello!", self.seed))   # content-bound
        self.assertTrue(a.startswith(f"QIKVRT-WM:v1:s={self.seed:02d}:d="))

    def test_verify_accepts_matching_and_rejects_tampered(self):
        stamp = watermark(b"payload", self.seed)
        self.assertTrue(verify(b"payload", stamp, self.seed))
        self.assertFalse(verify(b"payload-tampered", stamp, self.seed))   # bytes changed
        self.assertFalse(verify(b"payload", stamp, (self.seed + 1) & SEED_MASK))  # wrong origin

    def test_seed_must_be_six_bit(self):
        with self.assertRaises(ValueError):
            watermark(b"x", 64)

    def test_seed_of_stamp_roundtrips(self):
        self.assertEqual(seed_of_stamp(watermark(b"x", self.seed)), self.seed)
        self.assertIsNone(seed_of_stamp("not-a-stamp"))

    def test_markdown_embed_is_a_comment(self):
        line = embed_markdown(b"doc", self.seed)
        self.assertTrue(line.startswith("<!-- QIKVRT-WM:v1:") and line.endswith("-->"))


if __name__ == "__main__":
    unittest.main()
