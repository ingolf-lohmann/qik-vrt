#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only continuation sampler (K7/K8 measurement)."""
import importlib.util
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOL = os.path.join(_HERE, "..", "tools", "qikvrt_continuation_sampler.py")
_spec = importlib.util.spec_from_file_location("qikvrt_continuation_sampler", _TOOL)
cs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cs)


def _write_series(dir_path, start, step_seconds, count, field="generated_utc",
                  jitter=None):
    """Write `count` records spaced `step_seconds` apart from `start`."""
    for i in range(count):
        offset = step_seconds * i
        if jitter is not None:
            offset += jitter[i]
        dt = start + timedelta(seconds=offset)
        rec = {field: dt.strftime("%Y-%m-%dT%H:%M:%SZ"), "run_id": str(i), "status": "PASS"}
        with open(os.path.join(dir_path, "run-%03d.json" % i), "w", encoding="utf-8") as fh:
            json.dump(rec, fh)


class LoadSeriesTests(unittest.TestCase):
    def test_missing_dir_is_empty_no_series(self):
        times, skipped = cs.load_series("/nonexistent/path/x")
        self.assertEqual(times, [])
        self.assertEqual(cs.assess(times)["verdict"], cs.V_NO_SERIES)

    def test_sorted_and_z_suffix_parsed(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 3600, 4)
            times, skipped = cs.load_series(d)
            self.assertEqual(len(times), 4)
            epochs = [e for e, _ in times]
            self.assertEqual(epochs, sorted(epochs))
            self.assertEqual(skipped, [])

    def test_unparseable_timestamp_is_skipped_not_fatal(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 3600, 3)
            with open(os.path.join(d, "bad.json"), "w", encoding="utf-8") as fh:
                json.dump({"generated_utc": "not-a-date"}, fh)
            times, skipped = cs.load_series(d)
            self.assertEqual(len(times), 3)
            self.assertEqual(skipped, ["bad.json"])

    def test_corrupt_json_is_fail_closed(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "x.json"), "w", encoding="utf-8") as fh:
                fh.write("{ not json")
            with self.assertRaises(json.JSONDecodeError):
                cs.load_series(d)


class AssessTests(unittest.TestCase):
    def test_single_snapshot_is_insufficient(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 3600, 1)
            times, _ = cs.load_series(d)
            r = cs.assess(times)
            self.assertEqual(r["verdict"], cs.V_INSUFFICIENT)

    def test_two_samples_still_insufficient_for_dynamics(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 3600, 2)
            times, _ = cs.load_series(d)
            self.assertEqual(cs.assess(times)["verdict"], cs.V_INSUFFICIENT)

    def test_uniform_series_observable_without_target(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 3600, 10)
            times, _ = cs.load_series(d)
            r = cs.assess(times)
            self.assertEqual(r["verdict"], cs.V_OBSERVABLE)
            self.assertLessEqual(r["interval_cv"], cs.DEFAULT_CV_LIMIT)

    def test_nyquist_satisfied_when_gap_below_half_period(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            # 100s spacing, event period 1000s -> required max gap 500s -> OK
            _write_series(d, start, 100, 12)
            times, _ = cs.load_series(d)
            r = cs.assess(times, event_period=1000.0)
            self.assertEqual(r["verdict"], cs.V_OBSERVABLE)

    def test_nyquist_violated_when_gap_above_half_period(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            # 1000s spacing, event period 1000s -> required max gap 500s -> fail
            _write_series(d, start, 1000, 12)
            times, _ = cs.load_series(d)
            r = cs.assess(times, event_period=1000.0)
            self.assertEqual(r["verdict"], cs.V_UNDERSAMPLED)

    def test_irregular_sampling_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            # Highly irregular gaps -> high CV -> IRREGULAR (no target period)
            jitter = [0, 0, 0, 5000, 5005, 5010, 20000, 20001, 20002, 60000]
            _write_series(d, start, 1, 10, jitter=jitter)
            times, _ = cs.load_series(d)
            r = cs.assess(times)
            self.assertEqual(r["verdict"], cs.V_IRREGULAR)

    def test_event_period_must_be_positive(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 100, 5)
            times, _ = cs.load_series(d)
            with self.assertRaises(ValueError):
                cs.assess(times, event_period=0)


class RunContractTests(unittest.TestCase):
    def test_run_marks_readonly_and_not_autonomy_proof(self):
        with tempfile.TemporaryDirectory() as d:
            start = datetime(2026, 7, 8, 17, 0, 0, tzinfo=timezone.utc)
            _write_series(d, start, 3600, 6)
            report = cs.run(d)
            self.assertTrue(report["read_only"])
            self.assertFalse(report["proves_autonomy"])

    def test_exit_code_bound_to_verdict(self):
        self.assertEqual(cs._EXIT[cs.V_OBSERVABLE], 0)
        self.assertEqual(cs._EXIT[cs.V_UNDERSAMPLED], 2)
        self.assertEqual(cs._EXIT[cs.V_INSUFFICIENT], 2)
        self.assertEqual(cs._EXIT[cs.V_NO_SERIES], 2)

    def test_main_on_real_repo_series_is_readonly_and_exits_cleanly(self):
        # The repository's own self-recorded series must at least load and
        # assess without error; verdict depends on live data.
        repo_dir = os.path.join(_HERE, "..", "evidence", "seed_dashboard", "runs")
        if not os.path.isdir(repo_dir):
            self.skipTest("no repository series present")
        code = cs.main(["--series-dir", repo_dir])
        self.assertIn(code, (0, 2))


if __name__ == "__main__":
    unittest.main(verbosity=2)
