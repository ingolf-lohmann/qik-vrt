#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""zlib-independent content-provenance regression for the formalization-v2 archive.

Regression finding (2026-12-22): the existing byte-reproducibility test
(tests/test_formalization_v2_release_workflow.py) asserts the rebuilt archive is
byte-identical to the committed one. That holds only within a fixed zlib/DEFLATE
version; across zlib versions the compressed bytes differ while the archive
content is identical (verified: 91 members, uncompressed content identical,
compressed bytes differ; zlib 1.3 here).

This test secures the real invariant — the *content* provenance — independently
of compression: the committed archive's member list and per-member content
digests must match a recorded manifest. It complements, and does not replace,
the byte-level test.
"""
import hashlib
import json
import os
import unittest
import zipfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.join(_HERE, "..")
_ARCHIVE = os.path.join(_REPO, "release", "formalization-v2",
                        "QIKVRT_Formalization_v2.0-alpha.2.zip")
_MANIFEST = os.path.join(_HERE, "data", "formalization_v2_alpha2_content_manifest.json")


class ArchiveContentRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(_MANIFEST, encoding="utf-8") as fh:
            cls.manifest = json.load(fh)

    def test_committed_archive_sha256_matches_manifest(self):
        with open(_ARCHIVE, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(digest, self.manifest["archive_sha256"])

    def test_member_set_matches_manifest(self):
        with zipfile.ZipFile(_ARCHIVE) as z:
            names = set(z.namelist())
        self.assertEqual(names, set(self.manifest["members"]))
        self.assertEqual(len(names), self.manifest["member_count"])

    def test_every_member_content_digest_matches_zlib_independently(self):
        with zipfile.ZipFile(_ARCHIVE) as z:
            for name, expected in self.manifest["members"].items():
                actual = hashlib.sha256(z.read(name)).hexdigest()
                self.assertEqual(actual, expected, "content drift in %s" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
