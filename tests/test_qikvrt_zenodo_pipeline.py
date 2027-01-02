# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The state of the Zenodo and IETF pipeline is derived, not remembered (Owner, 2 January 2027, 15:13 CET)."""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import qikvrt_zenodo_pipeline as pipeline  # noqa: E402


class PipelineStateIsDerived(unittest.TestCase):
    def setUp(self):
        self.built = pipeline.build(ROOT)

    def test_committed_state_equals_the_files(self):
        committed = (ROOT / pipeline.OUTPUT).read_text(encoding="utf-8")
        self.assertEqual(committed, pipeline.render(self.built),
                         "run: python3 -B tools/qikvrt_zenodo_pipeline.py materialize")

    def test_no_package_counts_as_published_without_its_record(self):
        for row in self.built["zenodo_packages"]:
            record = ROOT / row["path"] / pipeline.PUBLISHED_MARK
            self.assertEqual(row["state"] == "PUBLISHED", record.is_file(), row["path"])
            if row["state"] == "READY_FOR_PUBLISHER":
                self.assertTrue(all(row["chain"].values()), row["path"])

    def test_every_internet_draft_has_its_bytes_and_a_validation_of_exactly_them(self):
        for row in self.built["internet_drafts"]:
            self.assertEqual(sorted(row["files"]), ["txt", "xml"], row["internet_draft"])
            self.assertTrue(row["validation_bound_to_these_bytes"], row["internet_draft"])
            if row["state"] == "CANDIDATE_NOT_SUBMITTED":
                self.assertEqual(row["validation"]["idnits"]["errors"], 0, row["internet_draft"])
                self.assertEqual(row["validation"]["xml2rfc"]["exit_code"], 0, row["internet_draft"])
                text = ROOT / row["files"]["txt"]["path"]
                self.assertEqual(hashlib.sha256(text.read_bytes()).hexdigest(),
                                 row["validation"]["xml2rfc"]["text_sha256"], row["internet_draft"])

    def test_published_drafts_are_the_bytes_of_the_ietf_archive(self):
        for row in self.built["internet_drafts"]:
            if row["state"] != "PUBLISHED":
                continue
            self.assertTrue(row["files"]["xml"]["path"].startswith("external/ietf/archive/"))
            self.assertEqual(row["files"]["txt"]["sha256"], row["validation"]["ietf_archive"]["txt_sha256"])

    def test_the_effect_management_protocol_is_a_candidate_and_not_claimed_as_submitted(self):
        row = {r["internet_draft"]: r for r in self.built["internet_drafts"]}[
            "draft-lohmann-qikvrt-effect-management-00"]
        self.assertEqual(row["state"], "CANDIDATE_NOT_SUBMITTED")
        candidate = json.loads((ROOT / "external/ietf/draft-lohmann-qikvrt-effect-management-00.CANDIDATE.json")
                               .read_text(encoding="utf-8"))
        self.assertFalse(candidate["submitted"])
        self.assertEqual(candidate["artifacts"]["xml"]["sha256"], row["files"]["xml"]["sha256"])


if __name__ == "__main__":
    unittest.main()
