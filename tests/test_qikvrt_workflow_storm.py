# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""A displaced or skipped run did nothing and must not start work (docs/QIKVRT_WORKFLOW_STORM_20261223.md)."""
from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1] / ".github/workflows"
IDLE = ("github.event_name == 'workflow_run' && contains(fromJSON('[\"cancelled\",\"skipped\"]'), "
        "github.event.workflow_run.conclusion)")


class WorkflowStormTests(unittest.TestCase):
    def test_consumers_ignore_displaced_runs_without_displacing_real_ones(self):
        for name, guards in (("qikvrt_autonomous_pr_continuation.yml", 1), ("qikvrt_expected_head_promotion.yml", 2)):
            text = (ROOT / name).read_text(encoding="utf-8").replace('\\"', '"')
            group = re.search(r"(?m)^concurrency:\n  group: (.+)$", text)[1]
            self.assertTrue(group.endswith("${{ (" + IDLE + ") && format('-noop-{0}', github.run_id) || '' }}"), name)
            self.assertEqual(text.count("!(" + IDLE + ")"), guards, name)

    def test_chain_does_not_listen_to_the_watchdog(self):
        text = (ROOT / "qikvrt_watchdog_durable_obligations.yml").read_text(encoding="utf-8")
        triggers = text[text.index("\non:\n"):text.index("\npermissions:")]
        self.assertNotIn("reflexive", triggers)
        for source in ('"claude"', '"QIKVRT watchdog periodic wakeup"', "issue_comment", "workflow_dispatch"):
            self.assertIn(source, triggers)


if __name__ == "__main__":
    unittest.main()
