# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The runtime copy restores the original or says that it does not (Owner, 02.01.2027, 00:53 MEZ)."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("qikvrt_runtime_copy", ROOT / "tools" / "qikvrt_runtime_copy.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


def git(root: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                          capture_output=True, text=True, check=True).stdout.strip()


class RuntimeCopy(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        base = pathlib.Path(self.folder.name)
        self.source, self.out = base / "source", base / "out"
        self.source.mkdir()
        git(self.source, "init", "--quiet", "--initial-branch=main")
        (self.source / "a.txt").write_text("eins\n", encoding="utf-8")
        git(self.source, "add", "-A"); git(self.source, "commit", "--quiet", "-m", "one")
        git(self.source, "tag", "v1")
        (self.source / "a.txt").write_text("zwei\n", encoding="utf-8")
        git(self.source, "commit", "--quiet", "-am", "two")
        git(self.source, "update-ref", "refs/qikvrt/ledger", git(self.source, "rev-parse", "v1"))
        git(self.source, "branch", "work-of-a-session")                 # not part of the copy
        self.manifest = tool.build(self.source, self.out, "example/repository")

    def test_the_copy_holds_the_head_its_history_the_tags_and_the_ledgers_and_nothing_else(self):
        self.assertEqual(self.manifest["head"]["commit"], git(self.source, "rev-parse", "main"))
        self.assertEqual(set(self.manifest["refs"]), {"refs/heads/main", "refs/tags/v1", "refs/qikvrt/ledger"})
        self.assertTrue(any("Secrets" in line for line in self.manifest["not_contained"]))

    def test_the_original_comes_back_from_bundle_and_manifest_alone(self):
        seen = tool.restore_check(self.out / tool.BUNDLE, self.out / tool.MANIFEST)
        self.assertEqual((seen["restored"], seen["problems"], seen["refs"]), (True, [], 3))
        self.assertEqual(seen["head"], git(self.source, "rev-parse", "main"))

    def test_a_changed_bundle_is_not_accepted(self):
        bundle = self.out / tool.BUNDLE
        raw = bytearray(bundle.read_bytes()); raw[-1] ^= 1
        bundle.write_bytes(bytes(raw))
        seen = tool.restore_check(bundle, self.out / tool.MANIFEST)
        self.assertEqual((seen["restored"], seen["problems"]), (False, ["BUNDLE_IS_NOT_THE_ONE_THE_MANIFEST_BINDS"]))

    def test_a_manifest_that_names_another_head_or_another_ref_is_not_confirmed(self):
        path = self.out / tool.MANIFEST
        manifest = json.loads(path.read_text(encoding="utf-8"))
        manifest["head"]["commit"] = git(self.source, "rev-parse", "v1")
        manifest["refs"]["refs/qikvrt/ledger"] = git(self.source, "rev-parse", "main")
        path.write_text(json.dumps(manifest), encoding="utf-8")
        seen = tool.restore_check(self.out / tool.BUNDLE, path)
        self.assertFalse(seen["restored"])
        self.assertTrue(any(p.startswith("REFS_DIFFER") for p in seen["problems"]))
        self.assertIn("HEAD_IS_NOT_THE_ORIGINAL", seen["problems"])

    def test_the_command_line_reports_and_decides_by_exit_code(self):
        done = subprocess.run(["python3", "-B", str(ROOT / "tools" / "qikvrt_runtime_copy.py"), "restore-check", "--bundle", str(self.out / tool.BUNDLE),
                               "--manifest", str(self.out / tool.MANIFEST)], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["restored"])


if __name__ == "__main__":
    unittest.main()
