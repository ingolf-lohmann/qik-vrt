# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Widening waits (docs/QIKVRT_WIDENING_WAIT_V1.md): schedule, budgets, no new fixed-rate waits."""
from __future__ import annotations

import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts import qikvrt_sync_ci_admission as admission  # noqa: E402
from tools import qikvrt_zenodo_actions as zenodo  # noqa: E402

# Fixed-rate loops kept on purpose: file -> (count, reason).
FIXED = {
    "deploy/universal-terminal/entrypoint.sh": (4, "byte-pinned original source: start-up probes and supervision"),
    "deploy/universal-terminal/cloud-entrypoint.sh": (2, "byte-pinned original source: start-up probes and supervision"),
    "deploy/universal-terminal/railway-capture-hook.sh": (1, "sub-second local capture probe"),
    ".github/workflows/qikvrt_effect_ack_finalize.yml": (1, "historical one-time release workflow"),
    ".github/workflows/qikvrt_status_report_finalize.yml": (1, "historical one-time release workflow"),
    "deploy/universal-terminal/service-entrypoint.sh": (2, "byte-pinned original source: start-up probes and supervision"),
    "interfaces/devops_terminal_bridge.py": (1, "live display stream, 60 s per connection"),
    "tools/qikvrt_self_host.py": (2, "sub-second local start-up probes"),
}


class WideningWaitTests(unittest.TestCase):
    def test_zenodo_keeps_its_budget_with_logarithmic_probes(self):
        sleeps = []
        client = zenodo.ZenodoClient("t" * 32, "https://sandbox.zenodo.org/api", transport=object(),
                                     sleeper=sleeps.append)
        self.assertEqual(sum(1 for _ in client.probes()), 6)
        self.assertEqual(sleeps, [2, 4, 8, 16, 28])          # 58 s as before, 6 probes instead of 30

    def test_ci_admission_probes_at_the_deadline(self):
        clock, seen = [0.0], []
        sha = "a" * 40

        def request(method, path, token, body=None):
            if path.endswith("/commits/main"):
                seen.append(clock[0])
                return {"sha": sha}
            return {"workflow_runs": []}
        originals = admission.request, admission.time.monotonic, admission.time.sleep
        admission.request = request
        admission.time.monotonic = lambda: clock[0]
        admission.time.sleep = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
        try:
            with self.assertRaisesRegex(admission.AdmissionError, "CI_TIMEOUT"):
                admission.execute("o/r", "main", sha, "t", deadline_seconds=900, interval=10)
        finally:
            admission.request, admission.time.monotonic, admission.time.sleep = originals
        self.assertEqual(seen[1:], [0, 10, 30, 70, 150, 310, 630, 900])

    def bridge(self, workflow, timeout):
        """Run a dispatch bridge against a stub API in which the run never appears."""
        text = (ROOT / ".github/workflows" / workflow).read_text(encoding="utf-8")
        start = text.index("        run: |\n", text.index("POLL_TIMEOUT_SECONDS:")) + len("        run: |\n")
        body = "".join(line[10:] if line.strip() else "\n" for line in text[start:].splitlines(True)
                       if not line.strip() or line.startswith("          "))
        with tempfile.TemporaryDirectory() as directory:
            folder = pathlib.Path(directory)
            (folder / "now").write_text("1000000000")
            stubs = {
                "date": 'case "$*" in *%s*) cat "$F/now";; *) echo 2026-01-01T00:00:00Z;; esac',
                "sleep": 'echo "$1" >> "$F/sleeps"; echo $(( $(cat "$F/now") + $1 )) > "$F/now"',
                "curl": 'o=""; while [ $# -gt 0 ]; do [ "$1" = --output ] && o="$2"; shift; done\n'
                        'if [ -n "$o" ]; then : > "$o"; printf 204; else echo "{\\"workflow_runs\\":[]}"; fi',
            }
            for name, script in stubs.items():
                (folder / name).write_text("#!/bin/bash\n" + script + "\n")
                (folder / name).chmod(0o700)
            env = {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}", "F": str(folder),
                   "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "x", "POLL_TIMEOUT_SECONDS": str(timeout),
                   "WORKFLOW": "w.yml"}
            result = subprocess.run(["bash", "-c", body], env=env, capture_output=True, text=True, timeout=30)
            self.assertIn("RUN_NOT_OBSERVED", result.stderr)
            return [int(n) for n in (folder / "sleeps").read_text().split()]

    def test_seed_bridge_widens_up_to_the_deadline(self):
        self.assertEqual(self.bridge("qikvrt_seed_registry_acceptance_dispatch_bridge.yml", 100),
                         [3, 6, 12, 24, 48, 7])

    def test_ruleset_bridge_widens_up_to_the_deadline(self):
        sleeps = self.bridge("qikvrt_ruleset_authority_dispatch_bridge.yml", 100)
        self.assertEqual(sleeps[:6], [3, 6, 12, 24, 48, 7])

    def test_a_holding_wakeup_still_activates_the_chain(self):
        text = (ROOT / ".github/workflows/qikvrt_watchdog_durable_obligations.yml").read_text(encoding="utf-8")
        triggers, jobs = text.split("\njobs:\n", 1)
        clock = (ROOT / ".github/workflows/qikvrt_watchdog_periodic_wakeup.yml").read_text(encoding="utf-8")
        name = re.search(r"(?m)^name: (.+)$", clock)[1]
        self.assertIn(f'      - "{name}"\n', triggers)
        self.assertNotIn("schedule:", triggers)              # one clock only
        self.assertNotIn("workflow_run.conclusion", jobs)    # a failed or holding wakeup counts too

    def test_every_failed_cycle_arms_an_alarm(self):
        text = (ROOT / ".github/workflows/qikvrt_watchdog_durable_obligations.yml").read_text(encoding="utf-8")
        step = text[text.index("        id: fallback\n"):]
        step = step[step.index("        run: |\n") + len("        run: |\n"):step.index("\n      - name:")]
        body = "".join(line[10:] for line in step.splitlines(True))
        now = 1_798_020_000
        for answer, failed, wait, following in ((f"0 {now + 777}", "0", 777, "0"), (f"0 {now + 777}", "3", 777, "3"),
                                                ("17 1", "0", 300, "1"), ("17 1", "3", 2400, "4"),
                                                ("17 1", "9", 153600, "9"), ("null null", "1", 600, "2"),
                                                ("", "x", 300, "1")):
            with tempfile.TemporaryDirectory() as directory:
                folder = pathlib.Path(directory)
                (folder / "gh").write_text(f"#!/bin/bash\necho '{answer}'\n")
                (folder / "date").write_text(f"#!/bin/bash\ncase \"$*\" in '-u +%s') echo {now};; *) shift 2; echo \"${{1#@}}\";; esac\n")
                for name in ("gh", "date"):
                    (folder / name).chmod(0o700)
                env = {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}",
                       "GITHUB_OUTPUT": str(folder / "out"), "FAILED": failed}
                subprocess.run(["bash", "-c", body], env=env, check=True, capture_output=True, timeout=10)
                self.assertEqual((folder / "out").read_text(), f"wake_at={now + wait}\nfailed_cycles={following}\n")
        self.assertIn("if: always() && needs.durable-obligation-observe.outputs.wake_at != ''", text)
        self.assertIn('-f "inputs[failed_cycles]=$FAILED"', text)

    def test_no_new_fixed_rate_waits(self):
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", ".github/workflows", "deploy", "interfaces",
                                 "scripts", "tools", "src", "runtime"], capture_output=True, text=True, check=True)
        found = {}
        for name in listed.stdout.splitlines():
            if not name.endswith((".py", ".sh", ".yml")):
                continue
            text = (ROOT / name).read_text(encoding="utf-8", errors="replace")
            hits = re.findall(r"(?:\btime\.sleep\(\s*[0-9.]+\s*\)|\bsleep +[0-9]+\b)", text)
            if hits:
                found[name] = len(hits)
        self.assertEqual(found, {name: count for name, (count, _reason) in FIXED.items()})


# A displaced or skipped run did nothing and must not start work (docs/QIKVRT_WORKFLOW_STORM_20261223.md).
WORKFLOWS = ROOT / ".github/workflows"
IDLE = ("github.event_name == 'workflow_run' && contains(fromJSON('[\"cancelled\",\"skipped\"]'), "
        "github.event.workflow_run.conclusion)")
DEPTH = ("(github.event_name != 'workflow_run' || github.event.workflow_run.event != 'workflow_run' || "
         "(github.event.workflow_run.conclusion == 'success' && contains(fromJSON('[\"QIKVRT requested review executor\","
         "\"QIKVRT required code-owner review\",\"QIK-VRT backlog executor\"]'), github.event.workflow_run.name)))")


class WorkflowStormTests(unittest.TestCase):
    def test_consumers_ignore_displaced_runs_without_displacing_real_ones(self):
        for name, guards in (("qikvrt_autonomous_pr_continuation.yml", 2), ("qikvrt_expected_head_promotion.yml", 3),
                             ("issue-agent-autofinish.yml", 2)):
            text = (WORKFLOWS / name).read_text(encoding="utf-8").replace('\\"', '"')
            group = re.search(r"(?m)^concurrency:\n  group: (.+)$", text)[1]
            # Fan-out depth guard (docs/QIKVRT_FANOUT_DEPTH_GUARD_20261224.md): runs it holds back are idle too.
            self.assertTrue(group.endswith("${{ ((" + IDLE + ") || !" + DEPTH + ") && format('-noop-{0}', github.run_id) || '' }}"), name)
            self.assertEqual(text.count("!(" + IDLE + ")"), guards, name)

    def test_chain_does_not_listen_to_the_watchdog(self):
        text = (WORKFLOWS / "qikvrt_watchdog_durable_obligations.yml").read_text(encoding="utf-8")
        triggers = text[text.index("\non:\n"):text.index("\npermissions:")]
        self.assertNotIn("reflexive", triggers)
        for source in ('"claude"', '"QIKVRT watchdog periodic wakeup"', "issue_comment", "workflow_dispatch"):
            self.assertIn(source, triggers)


class QuotaGovernorTests(unittest.TestCase):
    """docs/QIKVRT_QUOTA_GOVERNOR_V1.md: the real controller step against a simulated quota."""

    def decide(self, remaining, left, reserve=40, event="workflow_run", limit=1000, raw=None, status=200,
               remembered=None, outputs=None, calls=None):
        text = (WORKFLOWS / "qikvrt_quota_governor.yml").read_text(encoding="utf-8")
        body = text[text.index("        run: |\n") + len("        run: |\n"):]
        body = body.split("\n      - name:", 1)[0] + "\n"     # only the decision script
        body = "".join(line[10:] if line.strip() else line for line in body.splitlines(True))
        with tempfile.TemporaryDirectory() as directory:
            folder = pathlib.Path(directory)
            answer = raw if raw is not None else (
                f"HTTP/2.0 {status} X\\r\\nX-Ratelimit-Limit: {limit}\\r\\nX-Ratelimit-Remaining: {remaining}\\r\\n"
                f"X-Ratelimit-Reset: {1_000_000 + left}\\r\\n\\r\\n{{\"x-ratelimit-remaining: 5000\": 1}}\\n")
            if remembered is not None:
                (folder / ".qikvrt-quota").mkdir()
                (folder / ".qikvrt-quota" / "refused_until").write_text(f"{remembered}\n")
            gh = f"echo call >> {folder / 'calls'}; printf '{answer}'; exit {int(status != 200)}"
            for name, script in (("gh", gh), ("date", "echo 1000000")):
                (folder / name).write_text("#!/bin/bash\n" + script + "\n")
                (folder / name).chmod(0o700)
            env = {**os.environ, "PATH": f"{folder}{os.pathsep}{os.environ['PATH']}", "RESERVE": str(reserve),
                   "GITHUB_REPOSITORY": "o/r", "BURST": "35", "MARGIN": "100", "EVENT_NAME": event, "GITHUB_OUTPUT": str(folder / "out")}
            subprocess.run(["bash", "-c", body], env=env, check=True, capture_output=True, timeout=10, cwd=folder)
            lines = dict(line.split("=", 1) for line in (folder / "out").read_text().splitlines())
            if outputs is not None:
                outputs.update(lines)
                memory = folder / ".qikvrt-quota" / "refused_until"
                outputs["memory"] = memory.read_text().strip() if memory.exists() else ""
            if calls is not None:
                calls.append((folder / "calls").read_text().count("call") if (folder / "calls").exists() else 0)
            return lines.get("admit") == "true"

    def test_reserve_pacing_release_and_unreadable_quota(self):
        self.assertTrue(self.decide(1000, 3600))           # after the release
        self.assertFalse(self.decide(700, 3500))           # too fast for the clock
        self.assertTrue(self.decide(600, 1800))
        self.assertFalse(self.decide(499, 60))             # the reserve is never touched
        self.assertTrue(self.decide(499, 60, reserve=30))  # more important work still runs
        self.assertFalse(self.decide(0, 0, raw=""))
        self.assertFalse(self.decide(0, 0, raw="HTTP/2.0 200 OK\\r\\n\\r\\n{}"))

    def test_a_refused_call_throttles_whatever_the_remaining_quota_claims(self):
        self.assertTrue(self.decide(900, 1000))
        for status in (403, 429, 500):
            self.assertFalse(self.decide(900, 1000, status=status))

    def test_an_explicit_start_is_always_admitted(self):
        self.assertTrue(self.decide(0, 3000, event="workflow_dispatch"))

    def test_every_governed_job_waits_for_admission_and_is_replayed_by_the_clock(self):
        for name, jobs in (("qikvrt_autonomous_pr_continuation.yml", 1), ("qikvrt_expected_head_promotion.yml", 2),
                           ("issue-agent-autofinish.yml", 1)):
            text = (WORKFLOWS / name).read_text(encoding="utf-8")
            self.assertEqual(text.count("    needs: quota\n"), jobs, name)
            self.assertEqual(text.count("needs.quota.outputs.admit == 'true'"), jobs, name)
            clock = "QIKVRT reflexive repository watchdog" if "continuation" in name else "QIKVRT watchdog periodic wakeup"
            self.assertIn(clock, text[:text.index("\njobs:")], name)

    def test_a_refusal_is_remembered_until_its_reset(self):
        # docs/QIKVRT_GOVERNOR_REFUSAL_MEMORY_20261224.md
        out = {}
        self.assertFalse(self.decide(0, 1200, status=403, outputs=out))
        self.assertEqual((out["remember"], out["memory"]), ("1001200", "1001200"))
        out = {}
        self.assertFalse(self.decide(900, 1000, status=403, outputs=out, raw="HTTP/2.0 403 X\\r\\n\\r\\n{}"))
        self.assertEqual(out["remember"], "")                 # no readable reset: nothing to remember

    def test_a_remembered_refusal_throttles_without_a_call_until_its_reset(self):
        calls = []
        self.assertFalse(self.decide(4000, 3000, remembered=1000500, calls=calls))
        self.assertEqual(calls, [0])                         # no measuring call while remembered
        self.assertTrue(self.decide(4000, 3600, remembered=999999, calls=calls))   # reset passed
        self.assertEqual(calls[-1], 1)
        self.assertTrue(self.decide(0, 3000, event="workflow_dispatch", remembered=1000500))

    def test_the_memory_lives_in_the_actions_cache_not_the_rest_api(self):
        text = (WORKFLOWS / "qikvrt_quota_governor.yml").read_text(encoding="utf-8")
        steps = text[text.index("    steps:\n"):].split("\n      - name:")
        self.assertIn("uses: actions/cache/restore@", steps[1])
        self.assertIn("restore-keys: qikvrt-quota-refusal-\n", steps[1])
        self.assertIn("uses: actions/cache/save@", steps[-1])
        self.assertIn("if: steps.decide.outputs.remember != ''\n", steps[-1])
        for step in (steps[1], steps[-1]):
            self.assertIn("continue-on-error: true", step)


if __name__ == "__main__":
    unittest.main()
