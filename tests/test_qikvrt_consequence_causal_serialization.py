# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""The Owner's signed QIK-VRT consequence is kept verbatim, grounded at the codec,
and its own epistemic distinction (universality proof / software / hardware
equivalence not independently verified) is preserved, not softened."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "personal/ingolf-lohmann/entries/2027-01-02-consequence-causal-serialization.json"


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace(">", " ").replace("-", " ")).strip()


class ConsequenceCausalSerialization(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(RECORD.read_text(encoding="utf-8"))
        self.article = (ROOT / self.r["article"]).read_text(encoding="utf-8")
        self.canonical = self.article.split("## Kanonischer Wortlaut")[1].split("## Lesart")[0]

    def test_one_wording_in_record_and_article(self):
        self.assertIn(_norm(self.r["text"]), _norm(self.canonical))

    def test_thesis_and_signature_are_kept_verbatim(self):
        self.assertIn(_norm(self.r["thesis"]), _norm(self.canonical))
        self.assertIn("Quod erat demonstrandum", self.canonical)
        self.assertIn("Ingolf Lohmann — QIK-VRT, 2. Januar 2027.", self.canonical)

    def test_owner_three_way_distinction_is_present(self):
        self.assertEqual(len(self.r["epistemic_distinction_by_owner"]), 3)
        for part in ("Universalität", "Softwareimplementierung", "Hardwareäquivalenz"):
            self.assertTrue(any(part in d for d in self.r["epistemic_distinction_by_owner"]))

    def test_hardware_equivalence_is_not_claimed_as_verified(self):
        # The Owner said he did not independently verify it; the record and the
        # reading must not upgrade that to a demonstration.
        self.assertIs(self.r["hardware_equivalence_independently_verified"], False)
        self.assertEqual(self.r["evidence_status"]["hardwareabbildbarkeit"], "NOT_INDEPENDENTLY_VERIFIED")
        self.assertIn("NOT_INDEPENDENTLY_VERIFIED", self.article.split("## Lesart")[1])

    def test_the_reading_is_named_as_not_the_owners(self):
        lesart = self.article.split("## Lesart")[1]
        self.assertIn("nicht von Ingolf Lohmann", lesart)
        self.assertIn("nicht Ingolf Lohmann", self.r["session_reading"]["author"])

    def test_grounds_exist_and_links_resolve(self):
        for rel in self.r["grounds"]:
            self.assertTrue((ROOT / rel).is_file(), f"ground missing: {rel}")
        apath = ROOT / self.r["article"]
        for target in re.findall(r"\]\(([^)]+)\)", self.article):
            self.assertTrue((apath.parent / target).resolve().is_file(), target)


if __name__ == "__main__":
    unittest.main()
