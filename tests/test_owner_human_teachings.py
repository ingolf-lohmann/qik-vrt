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
ENTRY = ROOT / "personal/ingolf-lohmann/entries/2027-01-02-owner-teachings-rescue-and-media.json"


class OwnerHumanTeachings(unittest.TestCase):
    def setUp(self):
        self.entry = json.loads(ENTRY.read_text(encoding="utf-8"))

    def test_one_wording_everywhere_and_the_image_is_the_recorded_one(self):
        self.assertEqual(len(self.entry["statements"]), 2)
        for said in self.entry["statements"]:
            article = (ROOT / said["article"]).read_text(encoding="utf-8")
            canonical = article.split("## Kanonischer Wortlaut")[1].split("## Lesart")[0]
            quoted = " ".join(line[2:] for line in canonical.splitlines() if line.startswith("> "))
            self.assertEqual(quoted, said["text"])
            image = ROOT / said["image"]["path"]
            self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), said["image"]["sha256"])
            record = json.loads(image.with_suffix(".provenance.json").read_text(encoding="utf-8"))
            self.assertEqual((record["object"]["sha256"], " ".join(record["image_text"]["quote"])), (said["image"]["sha256"], said["text"]))

    def test_the_recording_is_bound_by_its_bytes_and_not_stored(self):
        for said in self.entry["statements"]:
            self.assertRegex(said["audio"]["sha256"], r"^[0-9a-f]{64}$")
            self.assertIs(said["audio"]["stored_in_repository"], False)
            self.assertFalse(list(ROOT.glob(f"**/{said['audio']['filename']}")))

    def test_the_reading_is_named_as_not_the_owners_and_every_link_leads_somewhere(self):
        self.assertIn("nicht Ingolf Lohmann", self.entry["session_reading"]["author"])
        for said in self.entry["statements"]:
            path = ROOT / said["article"]
            text = path.read_text(encoding="utf-8")
            self.assertIn("nicht von Ingolf Lohmann", text.split("## Lesart")[1])
            for target in re.findall(r"\]\(([^)]+)\)", text):
                self.assertTrue((path.parent / target).resolve().is_file(), target)


if __name__ == "__main__":
    unittest.main()
