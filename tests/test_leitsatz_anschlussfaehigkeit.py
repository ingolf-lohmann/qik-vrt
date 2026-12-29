#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The Leitsatz of 28.12.2026 is the Owner's signed wording. It is quoted unchanged, and it is kept apart
from any formalization and from any evidence of its technical realization (Owner, 28.12.2026, 13:45)."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "policy/QIKVRT_SURVIVABILITY_CONNECTABILITY_PRINCIPLE_V1.json"
TEXT = (
    "Darin liegt das Grundprinzip jeder überlebensfähigen digitalen Arbeitswelt:",
    "Nicht jede einzelne Instanz muss ununterbrochen existieren.",
    "Entscheidend ist, dass Wissen, Verantwortung und noch unerfüllte Verpflichtungen ihre überprüfbare Anschlussfähigkeit behalten.",
)
TEXT_SHA256 = "cac8e59501798ed3ffafd4aba961e8c05a8837a5b0e6458ae61f3653b4d55fdf"


class Leitsatz(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(RECORD.read_text(encoding="utf-8"))

    def test_the_signed_wording_is_unchanged(self):
        self.assertEqual(tuple(self.record["text"]), TEXT)
        self.assertEqual(self.record["signature"], ["q.e.d.", "Ingolf Lohmann"])
        self.assertEqual(hashlib.sha256("\n".join(TEXT).encode("utf-8")).hexdigest(), TEXT_SHA256)
        self.assertEqual(self.record["text_sha256"], TEXT_SHA256)
        self.assertEqual((self.record["title"], self.record["date"]),
                         ("QIK-VRT – Leitsatz der überprüfbaren Anschlussfähigkeit", "2026-12-28"))

    def test_it_carries_no_formalization_and_no_evidence(self):
        self.assertEqual(self.record["kind"], "OWNER_SIGNED_LEITSATZ")
        self.assertEqual(set(self.record), {"schema", "kind", "title", "date", "text", "signature", "text_sha256", "text_sha256_of",
                                            "citation", "attribution", "earlier_wording", "illustration", "scope", "protection",
                                            "claim_boundary"})
        raw = RECORD.read_text(encoding="utf-8")
        for word in ("Phi", "sigma", "corollary", "terminate(", "NORMATIVE_KERNEL_INVARIANT"):
            self.assertNotIn(word, raw)

    def test_the_earlier_cautious_wording_stays_where_it_was(self):
        article = (ROOT / self.record["earlier_wording"]["location"].split(",")[0]).read_text(encoding="utf-8")
        self.assertIn(self.record["earlier_wording"]["text"], article.splitlines()[33])
        self.assertNotIn(TEXT[0], article)      # the release article is history and is not rewritten

    def test_the_image_is_the_archived_one_and_its_provenance_names_three_distinct_objects(self):
        picture = self.record["illustration"]
        self.assertEqual(hashlib.sha256((ROOT / picture["path"]).read_bytes()).hexdigest(), picture["sha256"])
        provenance = json.loads((ROOT / picture["provenance"]).read_text(encoding="utf-8"))
        objects = provenance["objects"]
        self.assertEqual(objects["archived"]["sha256"], picture["sha256"])
        self.assertEqual(len({o["sha256"] for o in objects.values()}), 3)
        self.assertEqual(provenance["comparison"]["archived_vs_received_in_session"]["file_bytes"], "DIFFERENT")
        self.assertTrue(provenance["comparison"]["archived_vs_owner_original"].startswith("NOT_COMPARED"))


if __name__ == "__main__":
    unittest.main()
