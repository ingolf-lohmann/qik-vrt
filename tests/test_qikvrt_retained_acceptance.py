# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""No accepted self-made repair is lost unnoticed (issue #991, found by the codex node)."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import qikvrt_retained_acceptance as retained

TEST = ("import pathlib, unittest\n"
        "class Repaired(unittest.TestCase):\n"
        "    def test_repaired(self):\n"
        "        self.assertIn('return 2', pathlib.Path('tools/x.py').read_text())\n"
        "unittest.main()\n")


class ThisState(unittest.TestCase):
    def setUp(self):
        self.records = retained.load(ROOT)

    def history(self):
        if not retained.complete_history(ROOT):
            # The required test checks out the whole history; there a missing one is a fault, not an excuse.
            self.assertFalse(os.environ.get("GITHUB_JOB") == "test" and os.environ.get("GITHUB_WORKFLOW") == "QIKVRT CI")
            self.skipTest("no complete history here")

    def test_every_accepted_repair_still_holds(self):
        self.assertLessEqual({"D1", "D2", "D3", "D4", "D5", "D6", "F-cc5322e6"}, set(self.records))
        for entry in retained.in_force(self.records):
            with self.subTest(entry["id"]):
                self.assertEqual(retained.regressed(ROOT, entry), "")

    def test_every_acceptance_still_finds_its_fault(self):
        self.history()
        self.assertEqual(retained.blind(ROOT, retained.in_force(self.records)), [])

    def test_no_record_was_removed_or_changed(self):
        self.history()
        self.assertEqual(retained.lost(ROOT), [])


class Ratchet(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = pathlib.Path(directory.name)
        self.git("init", "-q", "-b", "main")
        self.commit({"tools/x.py": "return 1\n", "self_development/acceptance/t.py": TEST})
        self.entry = retained.record(self.root, {"id": "T", "title": "t", "acceptance": [sys.executable, "-B", "self_development/acceptance/t.py"]},
                                     ["tools/x.py"], "p", "r")
        retained.write(self.root, self.entry)
        self.commit({"tools/x.py": "return 2\n"})

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                              check=True, capture_output=True, text=True).stdout

    def commit(self, files):
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")

    def findings(self):
        entries = retained.in_force(retained.load(self.root))
        return [bool(any(retained.regressed(self.root, e) for e in entries)), bool(retained.blind(self.root, entries)), retained.lost(self.root)]

    def test_a_kept_repair_is_quiet_and_leaves_no_worktree(self):
        self.assertEqual(self.findings(), [False, False, []])
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)

    def test_the_fault_comes_back(self):
        self.commit({"tools/x.py": "return 1\n"})
        self.assertEqual(self.findings(), [True, False, []])

    def test_a_test_that_always_passes_is_noticed(self):
        self.commit({"self_development/acceptance/t.py": "pass\n"})
        self.assertEqual(self.findings(), [False, True, []])

    def test_a_removed_or_changed_record_is_noticed(self):
        path = self.root / retained.DIRECTORY / "T.json"
        path.write_text(path.read_text().replace('"t"', '"other"'))
        self.commit({})
        self.assertEqual(self.findings()[2], ["CHANGED self_development/retained/T.json"])
        path.unlink()
        self.commit({})
        self.assertEqual(retained.lost(self.root), ["REMOVED self_development/retained/T.json"])

    def test_the_required_test_actually_runs_this_gate(self):
        # 27.12.2026: the Makefile named this test only in its existence check, and every named
        # test is filtered out of REMAINING_TESTS, so `make test` never ran it (hosted log of run
        # 52142082163). It must be run explicitly, verbosely so each result is in the hosted log.
        recipe = (ROOT / "Makefile").read_text(encoding="utf-8").split("repository-autonomy-test:", 1)[1].split("\n\n", 1)[0]
        self.assertIn("-m unittest -v tests.test_qikvrt_retained_acceptance", recipe)

    def test_red_without_a_named_finding_is_blind(self):
        # audit 27.12.2026: an import error or bare exit on the faulty code is not detection
        self.commit({"self_development/acceptance/t.py":
                     "import pathlib, sys\nif 'return 2' not in pathlib.Path('tools/x.py').read_text():\n"
                     "    import a_module_that_does_not_exist\n"})
        problems = retained.blind(self.root, retained.in_force(retained.load(self.root)))
        self.assertTrue(problems and "without naming a finding" in problems[0], problems)

    def test_findings_are_named_failures_or_crash_verdicts(self):
        out = ("FAIL: test_a (__main__.C.test_a)\nERROR: test_b (mod.sub.C.test_b)\n"
               "ESCAPED ZenodoError: main() lets it pass\n")
        self.assertEqual(retained.finding(out), ["ESCAPED", "test_a", "test_b"])
        self.assertEqual(retained.finding("ERROR: test_x (unittest.loader._FailedTest.test_x)\n"), [])
        self.assertEqual(retained.finding("TIMEOUT"), [])
        self.assertEqual(retained.finding("NOT_REPLAYABLE the called function is not found\n"), [])
        self.assertEqual(retained.finding("Traceback ...\nSystemExit: 1\n"), [])

    def test_cyclic_successors_are_rejected(self):
        # A succeeds B and B succeeds A would put both into `succeeded`, so in_force()
        # would silently drop both obligations; load() must reject the cycle.
        retained.write(self.root, dict(self.entry, id="A", succeeds="B", reason="a"))
        retained.write(self.root, dict(self.entry, id="B", succeeds="A", reason="b"))
        self.commit({})
        with self.assertRaisesRegex(ValueError, "SUCCESSOR_CYCLE"):
            retained.load(self.root)

    def test_the_gate_detects_the_loss_of_its_own_verifier_and_test(self):
        self.assertEqual(retained.unprotected(ROOT), [])
        self.assertEqual(sorted(retained.unprotected(self.root)),
                         ["REMOVED tests/test_qikvrt_retained_acceptance.py",
                          "REMOVED tools/qikvrt_retained_acceptance.py"])

    def test_a_wrong_acceptance_is_succeeded_not_erased(self):
        better = dict(self.entry, id="T2", succeeds="T", reason="t.py read too much", acceptance=["-B", "self_development/acceptance/t2.py"])
        retained.write(self.root, better)
        self.commit({"self_development/acceptance/t2.py": TEST, "self_development/acceptance/t.py": "raise SystemExit(1)\n"})
        self.assertEqual(self.findings(), [False, False, []])
        self.commit({"self_development/acceptance/t2.py": "pass\n"})            # a successor must find the same fault
        self.assertEqual(self.findings(), [False, True, []])
        for wrong in ({"reason": ""}, {"succeeds": "none"}, {"faulty": {"tools/x.py": "0" * 40}}):
            retained.write(self.root, {**better, **wrong})
            with self.assertRaisesRegex(ValueError, "SUCCESSOR_INVALID"):
                retained.load(self.root)


if __name__ == "__main__":
    unittest.main()
