#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The Owner's teachings keep one wording in entry, article and image record, and stay apart from any reading."""
import hashlib
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENTRIES = [ROOT / "personal/ingolf-lohmann/entries" / name for name in (
    "2027-01-02-owner-teachings-rescue-and-media.json", "2027-01-02-owner-statements-catalyst-and-planck-scale.json")]
PROOF = ROOT / "docs/proofs/catalyst-claim-2027-01-02"


class OwnerHumanTeachings(unittest.TestCase):
    def setUp(self):
        self.entries = [json.loads(path.read_text(encoding="utf-8")) for path in ENTRIES]
        self.statements = [said for entry in self.entries for said in entry["statements"]]

    def test_one_wording_everywhere_and_the_image_is_the_recorded_one(self):
        self.assertEqual(len(self.statements), 4)
        for said in self.statements:
            article = (ROOT / said["article"]).read_text(encoding="utf-8")
            canonical = article.split("## Kanonischer Wortlaut")[1].split("## Lesart")[0]
            quoted = " ".join(line[2:] for line in canonical.splitlines() if line.startswith("> "))
            self.assertEqual(quoted, said["text"])
            image = ROOT / said["image"]["path"]
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), said["image"]["sha256"])
            record = json.loads(image.with_suffix(".provenance.json").read_text(encoding="utf-8"))
            self.assertEqual((record["object"]["sha256"], " ".join(record["image_text"]["quote"])), (said["image"]["sha256"], said["text"]))

    def test_the_recording_is_bound_by_its_bytes_and_not_stored(self):
        for said in self.statements:
            self.assertRegex(said["audio"]["sha256"], r"^[0-9a-f]{64}$")
            self.assertIs(said["audio"]["stored_in_repository"], False)
            self.assertFalse(list(ROOT.glob(f"**/{said['audio']['filename']}")))

    def test_the_reading_is_named_as_not_the_owners_and_every_link_leads_somewhere(self):
        for entry in self.entries:
            self.assertIn("nicht Ingolf Lohmann", entry["session_reading"]["author"])
        for said in self.statements:
            path = ROOT / said["article"]
            text = path.read_text(encoding="utf-8")
            self.assertIn("nicht von Ingolf Lohmann", text.split("## Lesart")[1])
            for target in re.findall(r"\]\(([^)]+)\)", text):
                self.assertTrue((path.parent / target).resolve().is_file(), target)

    def test_the_planck_claim_is_kept_as_said_and_its_status_as_checked(self):
        claim = next(said for said in self.statements if said["id"] == "CLAIM_PLANCK_CATALYST")
        self.assertIn("bewiesen", claim["text"])            # the Owner's word is not softened
        self.assertEqual({k: claim["assessment"][k] for k in ("unconditional_claim", "conditional_theorem", "nature")},
                         {"unconditional_claim": "NOT_PROVEN", "conditional_theorem": "KERNEL_CHECKED", "nature": "EMPIRICALLY_OPEN"})
        self.assertIn("EFFECT_ACK_DONE = false", (PROOF / "README.md").read_text(encoding="utf-8"))

    def test_the_proof_sources_are_pinned_complete_and_checked_by_the_locked_lean(self):
        pins = dict(reversed(line.split("  ", 1)) for line in (PROOF / "SOURCES.sha256").read_text().splitlines())
        self.assertEqual(set(pins), {p.relative_to(PROOF).as_posix() for p in PROOF.rglob("*.lean")})
        for name, digest in pins.items():
            self.assertEqual(hashlib.sha256((PROOF / name).read_bytes()).hexdigest(), digest, name)
        self.assertIsNone(re.search(r"\b(sorry|axiom|admit|unsafe|native_decide|opaque)\b", (PROOF / "CatalystClaim.lean").read_text()))
        workflow = (ROOT / ".github/workflows/qikvrt_catalyst_claim_lean.yml").read_text()
        self.assertIn("sh docs/proofs/catalyst-claim-2027-01-02/verify.sh", workflow)
        self.assertIn("6fe3ce97a58f44e2b3567d455b994eacec5bfe9ae7774f2a573444480ba813fe", workflow)
        self.assertNotIn("secrets.", workflow)


if __name__ == "__main__":
    unittest.main()
