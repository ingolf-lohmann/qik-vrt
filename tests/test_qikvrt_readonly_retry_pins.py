# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Pins of the read-only watchdog retry admission keep their two distinct meanings.

tools/ai_handoff.py admits an automated re-run only for byte-pinned sources. Two kinds exist:
- current-recipe pins (the read-only watchdog, tools/qikvrt_self_host.py) must equal today's
  bytes, so a change of the file moves its pin deliberately in the same pull request;
- historical pins of the native-API recovery mode (qikvrt_ci.yml, qikvrt_self_host_container.py)
  bind the exact sources of 04.11.2026 and equal their frozen fixtures, never today's recipe.
(docs/QIKVRT_WATCHDOG_IDLE_GUARD_REPIN_20261224.md)"""
from __future__ import annotations

import ast
import hashlib
import pathlib
import re
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
HANDOFF = ROOT / "tools/ai_handoff.py"
WATCHDOG = ".github/workflows/qikvrt_reflexive_repository_watchdog.yml"


def _digest(name: str) -> str:
    return hashlib.sha256((ROOT / name).read_bytes()).hexdigest()


def _retry_source() -> str:
    tree = ast.parse(HANDOFF.read_text(encoding="utf-8"))
    function = next(node for node in ast.walk(tree)
                    if isinstance(node, ast.FunctionDef) and node.name == "historical_readonly_watchdog_retry")
    return ast.get_source_segment(HANDOFF.read_text(encoding="utf-8"), function)


class ReadonlyRetryPins(unittest.TestCase):
    def test_current_recipe_pins_equal_today_and_historical_pins_their_frozen_fixtures(self):
        source = _retry_source()
        pins = dict(re.findall(r'"([\w./-]+\.(?:yml|py))": "([0-9a-f]{64})"', source))
        pins[WATCHDOG] = re.search(r'workflow_pin = "([0-9a-f]{64})"', source).group(1)
        expected = {WATCHDOG: WATCHDOG, "tools/qikvrt_self_host.py": "tools/qikvrt_self_host.py",
                    ".github/workflows/qikvrt_ci.yml": "tests/fixtures/qikvrt_ci_native_api_20261104.yml",
                    "tools/qikvrt_self_host_container.py":
                        "tests/fixtures/qikvrt_self_host_container_native_api_20261104.py"}
        self.assertEqual(set(pins), set(expected))
        for name, carrier in expected.items():
            with self.subTest(name):
                self.assertEqual(_digest(carrier), pins[name])

    def test_the_work_unit_records_the_same_watchdog_pin(self):
        text = (ROOT / "state/work_units/REFLEXIVE_REPOSITORY_WATCHDOG_V1.json").read_text(encoding="utf-8")
        self.assertIn(f'"readonly_workflow_sha256": "{_digest(WATCHDOG)}"', text)

    def test_pinned_watchdog_holds_no_write_permission(self):
        data = yaml.safe_load((ROOT / WATCHDOG).read_text(encoding="utf-8"))
        self.assertEqual(data["permissions"], {"actions": "read", "contents": "read",
                                               "pull-requests": "read", "issues": "read"})
        for name, job in data["jobs"].items():
            self.assertNotIn("permissions", job, name)
        self.assertNotIn("secrets.", (ROOT / WATCHDOG).read_text(encoding="utf-8"))

    def test_frozen_carrier_step_reads_authenticated_rest_without_substitute(self):
        # The property the historical pins protect, checked on the frozen bytes they bind.
        ci = yaml.safe_load((ROOT / "tests/fixtures/qikvrt_ci_native_api_20261104.yml").read_text())
        steps = [step for job in ci["jobs"].values() for step in job.get("steps", [])
                 if step.get("name") == "Verify and reuse original PR494 Docker carrier"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["env"], {"GITHUB_TOKEN": "${{ github.token }}"})
        self.assertIn("container-carrier", steps[0]["run"])
        self.assertNotIn("--carrier-archive ", steps[0]["run"])
        container = (ROOT / "tests/fixtures/qikvrt_self_host_container_native_api_20261104.py").read_text()
        self.assertIn('require(bool(token), "ACTIONS_READ_BINDING_REQUIRED")', container)
        self.assertIn('"https://api.github.com/repos/" + REPOSITORY + "/actions/artifacts/"', container)
    def test_event_driven_watchdog_observation_yields_to_more_important_work(self):
        # docs/QIKVRT_GOVERN_ROUTINE_OBSERVERS_20261224.md
        jobs = yaml.safe_load((ROOT / WATCHDOG).read_text(encoding="utf-8"))["jobs"]
        self.assertEqual(jobs["quota"]["uses"], "./.github/workflows/qikvrt_quota_governor.yml")
        self.assertEqual(jobs["quota"]["with"], {"reserve_percent": 60})
        self.assertTrue(jobs["quota"]["if"].startswith(
            "(github.event_name == 'workflow_run' || github.event_name == 'push') &&"))
        observation = jobs["pre-deadlock-observation"]
        self.assertEqual(observation["needs"], "quota")
        self.assertIn("!cancelled()", observation["if"])
        # explicit start, pull request and issue events skip the governor and are always observed
        self.assertIn("needs.quota.result == 'skipped' || needs.quota.outputs.admit == 'true'", observation["if"])


if __name__ == "__main__":
    unittest.main()
