# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
import importlib.util
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "qikvrt_dashboard_acceptance", ROOT / "tools/qikvrt_dashboard_acceptance.py"
)
assert SPEC and SPEC.loader
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)


class DashboardAcceptanceTests(unittest.TestCase):
    def _root(self):
        d = pathlib.Path(tempfile.mkdtemp())
        (d / "docs/wertzuwachs").mkdir(parents=True)
        (d / "docs/wertzuwachs/data.json").write_text(
            json.dumps({"kernel_checked": 4, "theorems_in_package": 8, "open_obligations": 2}),
            encoding="utf-8",
        )
        return d

    def test_serving_the_spec_is_accepted(self):
        r = M.classify(self._root(), serves_spec=True, http_status=200)
        self.assertEqual(r["state"], M.ACCEPTED)

    def test_persistent_unavailability_is_not_silent(self):
        # A deep link that never serves the spec must not pass as acceptance,
        # whether or not the liveness detector module is importable.
        r = M.classify(self._root(), serves_spec=False, http_status=404)
        self.assertNotEqual(r["state"], M.ACCEPTED)

    def test_evidence_log_appends_only_on_state_change(self):
        root = self._root()
        acc = {"schema": "qikvrt_dashboard_acceptance_v1", "verdict": M.ACCEPTED, "http_status": 200,
               "checked_at": "t1", "serves_spec": True}
        self.assertTrue(M.write_evidence(root, acc))                 # first record -> append
        self.assertFalse(M.write_evidence(root, dict(acc, checked_at="t2")))  # same state -> no append
        self.assertTrue(M.write_evidence(root, dict(acc, verdict=M.VIOLATION, http_status=404)))  # change -> append
        log = (root / M.LOG_REL).read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(log), 2)
        # LATEST pointer always reflects the most recent check (served to the page).
        latest = json.loads((root / M.LATEST_REL).read_text(encoding="utf-8"))
        self.assertEqual(latest["verdict"], M.VIOLATION)

    def test_metrics_read_from_data_json(self):
        root = self._root()
        acc = {"verdict": M.ACCEPTED, "http_status": 200, "checked_at": "t", "serves_spec": True}
        M.write_evidence(root, acc)
        self.assertEqual(M._metrics(root)["kernel_checked"], 4)


if __name__ == "__main__":
    unittest.main()
