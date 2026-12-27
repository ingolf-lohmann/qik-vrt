#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Qualify the opt-in ZIP_STORED packaging: zlib-independent, content-reproducible.

The historical ZIP_DEFLATED packaging is byte-reproducible only within a fixed
zlib version. The opt-in `--store` mode uses ZIP_STORED (no compression), so the
archive bytes depend only on content/names/order/timestamp — not on the DEFLATE
implementation. This secures byte-reproducibility across environments for new
releases ("judge by content, not by the compressed cover") without touching any
frozen, already-accepted release.
"""
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.join(_HERE, "..")
_SCRIPT = os.path.join(_REPO, "formalization", "QIKVRT_Formalization_v2.0",
                       "scripts", "package_release.py")


def _build(out, store):
    cmd = [sys.executable, "-B", _SCRIPT, "--repository-root", _REPO, "--output", out]
    if store:
        cmd.append("--store")
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with open(out, "rb") as fh:
        return fh.read()


class StorePackagingTests(unittest.TestCase):
    def test_store_mode_is_byte_reproducible(self):
        with tempfile.TemporaryDirectory() as d:
            a = _build(os.path.join(d, "a.zip"), store=True)
            b = _build(os.path.join(d, "b.zip"), store=True)
            self.assertEqual(a, b)

    def test_store_mode_uses_no_compression(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.zip")
            _build(p, store=True)
            with zipfile.ZipFile(p) as z:
                types = {i.compress_type for i in z.infolist()}
            # ZIP_STORED == 0; no entry may use DEFLATE (8)
            self.assertEqual(types, {zipfile.ZIP_STORED})
            self.assertNotIn(zipfile.ZIP_DEFLATED, types)

    def test_default_mode_still_deflated(self):
        # Guard: the opt-in must not change the historical default packaging.
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "def.zip")
            _build(p, store=False)
            with zipfile.ZipFile(p) as z:
                types = {i.compress_type for i in z.infolist()}
            self.assertIn(zipfile.ZIP_DEFLATED, types)

    def test_store_differs_from_default_but_same_content(self):
        with tempfile.TemporaryDirectory() as d:
            sp, dp = os.path.join(d, "s.zip"), os.path.join(d, "d.zip")
            _build(sp, store=True)
            _build(dp, store=False)
            with open(sp, "rb") as fh:
                sbytes = fh.read()
            with open(dp, "rb") as fh:
                dbytes = fh.read()
            self.assertNotEqual(sbytes, dbytes)  # different container encoding
            with zipfile.ZipFile(sp) as zs, zipfile.ZipFile(dp) as zd:
                self.assertEqual(zs.namelist(), zd.namelist())
                for n in zs.namelist():
                    self.assertEqual(zs.read(n), zd.read(n))  # identical content


if __name__ == "__main__":
    unittest.main(verbosity=2)
