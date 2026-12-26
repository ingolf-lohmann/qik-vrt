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
DEPTH = ("(github.event_name != 'workflow_run' || github.event.workflow_run.event != 'workflow_run' || "
         "(github.event.workflow_run.conclusion == 'success' && contains(fromJSON('[\"QIKVRT requested review executor\","
         "\"QIKVRT required code-owner review\",\"QIK-VRT backlog executor\"]'), github.event.workflow_run.name)))")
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


def _decide(expression, event, quota=None):
    """A GitHub `if` for one event, with GitHub's own operators translated one to one."""
    import json
    import re
    name, *upstream = event
    upstream_event, conclusion, workflow = (*upstream, None, None, None)[:3]
    values = {"github.event_name": name, "github.repository": "ingolf-lohmann/qik-vrt", "github.ref": "refs/heads/main",
              "github.event.workflow_run.event": upstream_event, "github.event.workflow_run.conclusion": conclusion,
              "github.event.workflow_run.name": workflow, "github.event.workflow_run.head_repository.full_name": "ingolf-lohmann/qik-vrt",
              "needs.quota.result": (quota or {}).get("result"), "needs.quota.outputs.admit": (quota or {}).get("admit")}
    python = re.sub(r"'[^']*'|!=|&&|\|\||!|(?:github|needs)\.[A-Za-z_.]+",
                    lambda m: {"&&": " and ", "||": " or ", "!": " not ", "!=": "!="}.get(
                        m[0], m[0] if m[0][0] == "'" else f"V[{m[0]!r}]"), " ".join(expression.split()))
    return bool(eval(python, {"__builtins__": {}}, {"V": values, "fromJSON": json.loads, "cancelled": lambda: False,
                                                    "contains": lambda box, item: item in box}))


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
                if f"!({NOOP}) && {DEPTH}" not in cond:
                    missing.append(f"{path.name}:{job}")
        self.assertEqual(missing, [])

    def test_idle_events_never_share_the_queue_of_real_runs(self):
        for name in ("issue-agent-autofinish", "qikvrt_autonomous_self_heal", "qikvrt_batch04_integrity",
                     "qikvrt_requested_review_executor", "qikvrt_required_review_gate"):
            group = yaml.safe_load((WORKFLOWS / f"{name}.yml").read_text())["concurrency"]["group"]
            self.assertIn(f"(({NOOP}) || !{DEPTH}) && format('-noop-{{0}}', github.run_id)", group, name)

    EXEMPT = ("QIKVRT requested review executor", "QIKVRT required code-owner review", "QIK-VRT backlog executor")

    def test_the_real_conditions_decide_the_eight_cases(self):
        """Evaluates the `if` of the workflows themselves, not a copy of the rule (26.12.2026, assessment of #893/#897)."""
        watchdog = yaml.safe_load((WORKFLOWS / "qikvrt_reflexive_repository_watchdog.yml").read_text())["jobs"]
        promotion = yaml.safe_load((WORKFLOWS / "qikvrt_expected_head_promotion.yml").read_text())["jobs"]
        review = self.EXEMPT[0]
        cases = (  # event, upstream event, conclusion, name -> watchdog asks for quota, watchdog may observe, promotion may work
            ("direct pull request", ("pull_request",), (False, True, None)),
            ("direct push", ("push",), (True, True, None)),
            ("root completion", ("workflow_run", "pull_request", "success", "QIKVRT CI"), (True, True, True)),
            ("failed root completion", ("workflow_run", "push", "failure", "QIKVRT CI"), (True, True, True)),
            ("ordinary recursive completion", ("workflow_run", "workflow_run", "success", "QIKVRT workflow executor"), (False, False, False)),
            ("successful review completion", ("workflow_run", "workflow_run", "success", review), (True, True, True)),
            ("failed review completion", ("workflow_run", "workflow_run", "failure", review), (False, False, False)),
            ("cancelled completion", ("workflow_run", "pull_request", "cancelled", "QIKVRT CI"), (False, False, False)),
            ("clock", ("workflow_run", "schedule", "success", "QIKVRT watchdog periodic wakeup"), (True, True, True)),
        )
        for label, event, (asks, observes, promotes) in cases:
            with self.subTest(label):
                self.assertEqual(_decide(watchdog["quota"]["if"], event), asks)
                # A skipped quota job must not open the door: the observer carries the guard itself.
                outcome = {"result": "success", "admit": "true"} if asks else {"result": "skipped", "admit": ""}
                self.assertEqual(_decide(watchdog["pre-deadlock-observation"]["if"], event, outcome), observes)
                refused = _decide(watchdog["pre-deadlock-observation"]["if"], event, {"result": "success", "admit": "false"})
                self.assertFalse(refused)
                if promotes is not None:
                    self.assertEqual(_decide(promotion["native-conditional-closure"]["if"], event, outcome), promotes)

    def test_nothing_depends_on_a_suppressed_completion_alone(self):
        """Every guarded consumer still hears CI or the clock itself, or its upstream is exempt; the exempt edges form no cycle."""
        names, heard = {}, {}
        for path in sorted(WORKFLOWS.glob("*.yml")):
            data = yaml.safe_load(path.read_text())
            on = data.get(True) or data.get("on") or {}
            names[data.get("name")] = path.name
            if DEPTH in path.read_text():
                heard[data["name"]] = set(on["workflow_run"]["workflows"])
        self.assertGreaterEqual(len(heard), 13)
        self.assertLessEqual(set(self.EXEMPT), set(names))
        roots = {"QIKVRT CI", "QIKVRT watchdog periodic wakeup"}
        for consumer, upstreams in heard.items():
            self.assertTrue(upstreams & (roots | set(self.EXEMPT)), consumer)
        edges = {name: [c for c, ups in heard.items() if name in ups] for name in self.EXEMPT}

        def depth(name, seen=()):
            self.assertNotIn(name, seen, "cycle")
            return max([1 + depth(c, (*seen, name)) for c in edges.get(name, [])], default=0)
        self.assertLessEqual(max(map(depth, self.EXEMPT)), 2)

    def test_watchdog_pin_is_its_current_bytes(self):
        import hashlib
        data = (WORKFLOWS / "qikvrt_reflexive_repository_watchdog.yml").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "fcee4a7e65718d0ed39d2674feb9f11c0f3300cbe5fa70cb0c9ef14e4f806d13")

if __name__ == "__main__":
    unittest.main()
