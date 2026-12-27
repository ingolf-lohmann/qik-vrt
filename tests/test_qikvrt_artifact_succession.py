# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Mirror).
"""One shared rule for authorized changes of pinned artifacts."""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import shutil
import tempfile
import unittest

from tools import qikvrt_artifact_succession as succession

ROOT = pathlib.Path(__file__).resolve().parents[1]
RECORD = "evidence/publication/succession/LEGAL_NOTICE_SUCCESSION_20261222.json"


class RepositorySuccessionTests(unittest.TestCase):
    def test_every_recorded_successor_is_current_and_predecessor_reconstructable(self):
        entries = succession.load()
        self.assertEqual(len(entries), 11)
        current = succession.succeeded_paths()
        self.assertEqual(sorted(current), sorted(e["path"] for e in entries))
        for entry in entries:
            self.assertFalse(entry["predecessor_pass_transferred"])
            copy_bytes = (ROOT / entry["predecessor"]["reconstruction_copy"]).read_bytes()
            self.assertEqual(hashlib.sha256(copy_bytes).hexdigest(), entry["predecessor"]["sha256"])
            self.assertEqual(succession.satisfies(entry["path"], entry["predecessor"]["sha256"],
                                                  entry["predecessor"]["bytes"])["state"], "SUCCEEDED")

    def test_historical_pins_stay_unmodified(self):
        # The succession never rewrites the evidence that pinned a predecessor.
        record = json.loads((ROOT / RECORD).read_text())
        self.assertFalse(record["historical_evidence_modified"])
        pinned = (ROOT / "evidence/self_host/SOURCE_RECOVERY_20261005.json").read_text()
        temdd = next(e for e in record["entries"] if e["path"] == "docs/terminal/temdd/index.html")
        self.assertIn(temdd["predecessor"]["sha256"], pinned)


class SuccessionRuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.old, self.new = b"original bytes\n", b"original bytes\n<footer>Impressum</footer>\n"
        (self.root / "docs").mkdir()
        (self.root / "docs/page.html").write_bytes(self.new)
        copy_path = self.root / succession.SUCCESSION_DIR / "predecessors/docs/page.html"
        copy_path.parent.mkdir(parents=True)
        copy_path.write_bytes(self.old)
        blob = lambda b: hashlib.sha1(b"blob %d\0" % len(b) + b).hexdigest()
        self.document = {
            "schema": "qikvrt_artifact_succession_v1", "succession_id": "T",
            "cause_commits": ["a" * 40], "authorization": "owner legal requirement",
            "historical_evidence_modified": False,
            "entries": [{"path": "docs/page.html", "predecessor_pass_transferred": False,
                         "predecessor": {"sha256": hashlib.sha256(self.old).hexdigest(), "bytes": len(self.old),
                                         "git_blob": blob(self.old), "commit": "b" * 40,
                                         "reconstruction_copy": succession.SUCCESSION_DIR + "/predecessors/docs/page.html"},
                         "successor": {"sha256": hashlib.sha256(self.new).hexdigest(), "bytes": len(self.new),
                                       "git_blob": blob(self.new), "commit": "c" * 40}}]}
        self.pin = hashlib.sha256(self.old).hexdigest()

    def write(self, document):
        (self.root / succession.SUCCESSION_DIR / "T.json").write_text(json.dumps(document))

    def test_unchanged_bytes_satisfy_pin_without_any_record(self):
        (self.root / "docs/page.html").write_bytes(self.old)
        self.assertEqual(succession.satisfies("docs/page.html", self.pin, root=self.root)["state"], "UNCHANGED")

    def test_recorded_successor_satisfies_pin(self):
        self.write(self.document)
        self.assertEqual(succession.satisfies("docs/page.html", self.pin, root=self.root)["state"], "SUCCEEDED")

    def test_unrecorded_change_violates_pin(self):
        self.assertIsNone(succession.satisfies("docs/page.html", self.pin, root=self.root))

    def test_further_change_after_succession_violates_pin(self):
        self.write(self.document)
        (self.root / "docs/page.html").write_bytes(self.new + b"silent edit\n")
        self.assertIsNone(succession.satisfies("docs/page.html", self.pin, root=self.root))

    def test_wrong_predecessor_does_not_satisfy_other_pin(self):
        self.write(self.document)
        self.assertIsNone(succession.satisfies("docs/page.html", "f" * 64, root=self.root))

    def rejected(self, change, message):
        document = copy.deepcopy(self.document)
        change(document)
        self.write(document)
        with self.assertRaisesRegex(succession.SuccessionError, message):
            succession.satisfies("docs/page.html", self.pin, root=self.root)

    def test_acceptance_transfer_rejected(self):
        self.rejected(lambda d: d["entries"][0].update(predecessor_pass_transferred=True), "must not be transferred")

    def test_missing_cause_rejected(self):
        self.rejected(lambda d: d.update(cause_commits=[]), "cause commits")

    def test_missing_authorization_rejected(self):
        self.rejected(lambda d: d.update(authorization=""), "authorization")

    def test_modified_history_rejected(self):
        self.rejected(lambda d: d.update(historical_evidence_modified=True), "historical evidence")

    def test_unreconstructable_predecessor_rejected(self):
        (self.root / succession.SUCCESSION_DIR / "predecessors/docs/page.html").write_bytes(b"other")
        self.write(self.document)
        with self.assertRaisesRegex(succession.SuccessionError, "reconstruction copy"):
            succession.satisfies("docs/page.html", self.pin, root=self.root)

    def test_ambiguous_succession_rejected(self):
        self.rejected(lambda d: d["entries"].append(copy.deepcopy(d["entries"][0])), "ambiguous")


if __name__ == "__main__":
    unittest.main()
