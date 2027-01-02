# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Which review format applies is answered by the repository (Owner, 2 January 2027, 15:47 CET)."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import qikvrt_delivery_review as review  # noqa: E402


class TheFormatIsWired(unittest.TestCase):
    def setUp(self):
        self.rules = review.policy()

    def test_every_marked_review_keeps_the_format(self):
        marked = review.reviews()
        self.assertTrue(marked, "no review carries the marker")
        for path in marked:
            self.assertEqual(review.problems(path.read_text(encoding="utf-8"), self.rules), [], path.name)

    def test_listed_artifacts_exist(self):
        for path in review.reviews():
            body = path.read_text(encoding="utf-8").split("\n## Artefakte", 1)[1]
            for line in body.splitlines():
                row = review.ROW.match(line)
                if row:
                    self.assertTrue((ROOT / row.group(1)).is_file(), row.group(1))

    def test_a_review_without_artifacts_or_with_sections_out_of_order_is_refused(self):
        good = "\n".join(["integriert auf main und zurückgelesen"] +
                         [f"## {name}" for name in self.rules["sections_in_order"]] +
                         ["| `a` | neu | 1 | `" + "0" * 64 + "` |"])
        self.assertEqual(review.problems(good, self.rules), [])
        self.assertIn("no artifact listed", review.problems(good.rsplit("\n", 1)[0], self.rules))
        swapped = good.replace("## DONE", "## X").replace("## DOING", "## DONE").replace("## X", "## DOING")
        self.assertTrue(any("out of order" in p for p in review.problems(swapped, self.rules)))
        self.assertTrue(review.problems(good.replace("integriert auf main und zurückgelesen", ""), self.rules))

    def test_the_format_covers_reports_to_the_owner_and_the_delivery_of_artifacts(self):
        joined = " ".join(self.rules["applies_to"] + self.rules["rules"])
        self.assertIn("report of a session", joined)
        self.assertIn("artifacts delivered", joined)
        self.assertEqual(self.rules["sections_in_order"][-1], "Artefakte")


if __name__ == "__main__":
    unittest.main()
