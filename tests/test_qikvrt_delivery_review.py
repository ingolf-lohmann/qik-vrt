# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Which review format applies is answered by the repository (Owner, 2 January 2027, 15:47 CET)."""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile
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

    def test_every_marked_review_states_its_delivery_byte_for_byte(self):
        for path in review.reviews():
            found, _unchecked = review.delivery_problems(path)
            self.assertEqual(found, [], path.name)

    def test_the_format_covers_reports_to_the_owner_and_the_delivery_of_artifacts(self):
        joined = " ".join(self.rules["applies_to"] + self.rules["rules"])
        self.assertIn("report of a session", joined)
        self.assertIn("artifacts delivered", joined)
        self.assertEqual(self.rules["sections_in_order"][-1], "Artefakte")


class AWrongTableIsRefused(unittest.TestCase):
    """The three cases an independent review of pull request 1124 found accepted, and the unlisted change."""

    def setUp(self):
        self.root = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *a],
                                        cwd=self.root, check=True, capture_output=True)
        git("init", "-q")
        (self.root / "docs").mkdir()
        (self.root / "seed").write_text("seed")
        git("add", "-A"); git("commit", "-q", "-m", "base")
        self.base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.root, capture_output=True, text=True).stdout.strip()
        (self.root / "a.txt").write_text("alpha")
        (self.root / "b.txt").write_text("beta")
        self.review = self.root / "docs" / "QIKVRT_DELIVERY_REVIEW_T.md"

    def write(self, rows):
        self.review.write_text(f"Basis: {self.base}\n\n## Artefakte\n\n" + "\n".join(rows) + "\n", encoding="utf-8")
        return review.delivery_problems(self.review, self.root, worktree=True)[0]

    def rows(self):
        return review.artifact_rows(self.base, self.root) if False else [
            f"| `{n}` | neu | {len(d)} | `{__import__('hashlib').sha256(d).hexdigest()}` |"
            for n, d in (("a.txt", b"alpha"), ("b.txt", b"beta"))]

    def test_the_true_table_passes(self):
        self.assertEqual(self.write(self.rows()), [])

    def test_a_removed_artifact_is_refused(self):
        self.assertEqual(self.write(self.rows()[:1]), ["b.txt: changed in the pass, not listed"])

    def test_a_false_size_is_refused(self):
        self.assertEqual(self.write([self.rows()[0].replace("| 5 |", "| 6 |"), self.rows()[1]]), ["a.txt: 5 bytes, listed 6"])

    def test_a_hash_of_zeros_is_refused(self):
        row = self.rows()[0]
        forged = row[:row.rindex("`", 0, len(row) - 3) + 1] + "0" * 64 + "` |"
        self.assertEqual(self.write([forged, self.rows()[1]]), ["a.txt: SHA-256 differs from the listed one"])

    def test_a_listed_file_that_the_pass_did_not_touch_is_refused(self):
        extra = "| `seed` | geändert | 4 | `" + __import__("hashlib").sha256(b"seed").hexdigest() + "` |"
        self.assertEqual(self.write(self.rows() + [extra]), ["seed: listed, not changed in the pass"])

    def test_without_a_base_the_pass_cannot_be_measured(self):
        self.review.write_text("## Artefakte\n\n" + "\n".join(self.rows()) + "\n", encoding="utf-8")
        self.assertTrue(any("Basis" in p for p in review.delivery_problems(self.review, self.root, worktree=True)[0]))


if __name__ == "__main__":
    unittest.main()
