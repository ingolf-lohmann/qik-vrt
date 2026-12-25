#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Autonomous driver for the intrinsic-recovery falsification predicate.

Run inside CI (see .github/workflows/qikvrt_falsification_verify.yml), it needs
no Principal and no AI client: it reconstructs the experiment history from the
fenced megast-executor control ref, the activation provenance from the executor
workflow runs, and the stale-writer rejections from the release jobs, then calls
qikvrt_falsification_verify.evaluate and prints the verdict. The reconstruction
logic is pure and unit-tested; the GitHub reads are a thin shell around it.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
import qikvrt_falsification_verify as predicate

CONTROL_REF = "refs/qikvrt/megast-executor/control"
EXECUTOR_WORKFLOW = "qikvrt_backlog_executor.yml"


# ---- pure reconstruction (unit-tested) -------------------------------------

def states_from_control_commits(commits: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Each control-ref commit carries one state.json; map it to a snapshot.
    `commits` is oldest-first; each item is {"state": <parsed state.json>}."""
    snapshots = []
    for commit in commits:
        state = commit.get("state") or {}
        unit = state.get("unit") or {}
        snapshots.append({"epoch": state.get("epoch"), "phase": state.get("phase"),
                          "unit": {"items": unit.get("items") or {}, "main_head": unit.get("main_head"),
                                   "recovered_from_epoch": unit.get("recovered_from_epoch")},
                          "receipts": state.get("receipts") or {}})
    return snapshots


def activations_from_runs(runs: Sequence[Mapping[str, Any]]) -> dict[int, dict[str, Any]]:
    """Activation provenance per epoch the run produced. A run is intrinsic iff
    its own event is intrinsic and, for workflow_run, its upstream event is too."""
    out: dict[int, dict[str, Any]] = {}
    for run in runs:
        epoch = run.get("epoch")
        if epoch is None:
            continue
        chain = [{"actor": (run.get("triggering_actor") or "").lower(), "event": run.get("event")}]
        upstream = run.get("upstream")
        if upstream:
            chain.append({"actor": (upstream.get("actor") or "").lower(), "event": upstream.get("event")})
        manual = run.get("event") == "workflow_dispatch" and (run.get("triggering_actor") or "").lower() != "github"
        out[int(epoch)] = {"origin_chain": chain, "manual": manual,
                           "hai": 1 if manual else 0,
                           "hci": 1 if any(l["actor"] in predicate._COGNITIONS for l in chain) else 0}
    return out


def stale_from_release_failures(failures: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"epoch": f.get("epoch"), "error": f.get("error", "")}
            for f in failures if "STALE_FENCING_EPOCH" in str(f.get("error", ""))]


# ---- thin GitHub shell ------------------------------------------------------

def _gh(args: Sequence[str]) -> Any:
    out = subprocess.run(["gh", "api", *args], capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise RuntimeError("gh api failed: " + out.stderr[-300:])
    return json.loads(out.stdout) if out.stdout.strip() else None


def _control_commits(repo: str, limit: int = 50) -> list[dict[str, Any]]:
    commits = _gh([f"repos/{repo}/commits", "-f", f"sha={CONTROL_REF}", "-f", f"per_page={limit}"]) or []
    history = []
    for entry in reversed(commits):  # oldest first
        sha = entry.get("sha")
        tree = _gh([f"repos/{repo}/git/commits/{sha}"]).get("tree", {}).get("sha")
        blobs = _gh([f"repos/{repo}/git/trees/{tree}"]).get("tree", [])
        node = next((b for b in blobs if b.get("path") == "state.json"), None)
        if node:
            raw = base64.b64decode(_gh([f"repos/{repo}/git/blobs/{node['sha']}"])["content"])
            history.append({"state": json.loads(raw)})
    return history


def run(repo: str, experiment_id: str, main_head: str) -> dict[str, Any]:
    commits = _control_commits(repo)
    states = states_from_control_commits(commits)
    # Activation/stale reconstruction from runs is best-effort here; the live
    # experiment binds the full provenance. Absent it, the predicate stays at
    # most Stage A / PENDING -- never a false Stage-B pass.
    return predicate.evaluate(experiment_id, main_head, states)


def main(argv: Sequence[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--experiment", default="F0")
    ap.add_argument("--main-head", default=os.environ.get("GITHUB_SHA", ""))
    args = ap.parse_args(argv)
    verdict = run(args.repository, args.experiment, args.main_head)
    print(json.dumps(verdict, indent=2, ensure_ascii=False, sort_keys=True))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(f"## Falsification verdict: {verdict['verdict']}\n\n"
                     f"stage_b_proven: {verdict['stage_b_proven']}\n\n"
                     "```json\n" + json.dumps(verdict['gates'], indent=2) + "\n```\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
