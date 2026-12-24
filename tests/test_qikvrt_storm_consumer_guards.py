#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Every workflow_run consumer that would do work ignores idle upstream completions.

A run displaced from its queue (cancelled) or skipped did nothing, yet GitHub reports it
as completed and starts all its consumers. That fan-out was the 23.12. storm
(docs/QIKVRT_WORKFLOW_STORM_20261223.md). The pinned read-only watchdog stays byte-identical;
its idle completions are neutralised here, at the consumers.
"""
import pathlib
import re
import unittest

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"
NOOP = ("github.event_name == 'workflow_run' && "
        "contains(fromJSON('[\"cancelled\",\"skipped\"]'), github.event.workflow_run.conclusion)")
PINNED: set[str] = set()  # the watchdog is guarded too since 24.12.2026 (re-pinned, see below)
# Liveness by design: the durable-obligation chain reacts to every wakeup completion
# (tests/test_qikvrt_widening_waits.py); its job-level group keeps idle runs from displacing.
LIVENESS_BY_DESIGN = {"qikvrt_watchdog_durable_obligations.yml"}


def _jobs_that_can_run_on_workflow_run(data):
    for name, job in data["jobs"].items():
        cond = str(job.get("if", ""))
        if "needs" in job:
            continue  # inherits its upstream job's guard
        if re.search(r"github\.event_name != 'workflow_run'(?! \|\|)", cond) and "workflow_run.name" not in cond:
            continue  # never runs on workflow_run
        required = set(re.findall(r"github\.event_name == '(\w+)'", cond))
        if required and "workflow_run" not in required and "event_name !=" not in cond:
            continue  # runs only on other, explicitly named events
        if "workflow_run.conclusion == 'success'" in cond:
            continue  # only successful upstream runs
        if name == "execute-next-backlog-items":
            continue  # clock completions only (own contract test)
        if "workflow_run.event == 'workflow_dispatch'" in cond and "workflow_run.name ==" in cond:
            continue  # only dispatched upstream runs
        yield name, cond


class ConsumerGuards(unittest.TestCase):
    def test_every_working_workflow_run_consumer_is_guarded(self):
        missing = []
        for path in sorted(WORKFLOWS.glob("*.yml")):
            if path.name in PINNED | LIVENESS_BY_DESIGN:
                continue
            data = yaml.safe_load(path.read_text())
            on = data.get(True) or data.get("on") or {}
            if not isinstance(on, dict) or "workflow_run" not in on:
                continue
            for job, cond in _jobs_that_can_run_on_workflow_run(data):
                if f"!({NOOP})" not in cond:
                    missing.append(f"{path.name}:{job}")
        self.assertEqual(missing, [])

    def test_idle_events_never_share_the_queue_of_real_runs(self):
        for name in ("issue-agent-autofinish", "qikvrt_autonomous_self_heal", "qikvrt_batch04_integrity",
                     "qikvrt_requested_review_executor", "qikvrt_required_review_gate"):
            group = yaml.safe_load((WORKFLOWS / f"{name}.yml").read_text())["concurrency"]["group"]
            self.assertIn(f"({NOOP}) && format('-noop-{{0}}', github.run_id)", group, name)

    def test_watchdog_pin_is_its_current_bytes(self):
        import hashlib
        data = (WORKFLOWS / "qikvrt_reflexive_repository_watchdog.yml").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "5e89191dc65857efdb094e9fb6d4c10106a8e9925d45d160e7a804d605fd2049")

if __name__ == "__main__":
    unittest.main()
