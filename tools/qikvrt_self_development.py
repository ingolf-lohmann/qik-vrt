#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Self-development: the repository turns one open task into a reviewable pull request by itself.

select -> propose (tools/qikvrt_local_model.py, no token) -> verify (another machine, no write access)
-> publish (write access, runs nothing the model wrote). It never approves and never merges.
Contract: docs/QIKVRT_SELF_DEVELOPMENT_V1.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.qikvrt_local_model import ProposalHold, acceptance, permitted  # noqa: E402

TASKS = "docs/QIKVRT_SELF_DEVELOPMENT_TASKS.json"
SCHEMA = "qikvrt_self_development_tasks_v1"
MAX_PATCH = 60_000
GENERATED = ["REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt"]


class Hold(RuntimeError):
    """Typed stop with a named reason; nothing was published."""


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if done.returncode:
        raise Hold(f"GIT_{args[0].upper()}_FAILED {done.stderr.strip()[-300:]}")
    return done.stdout


def load(root: Path) -> list[dict[str, Any]]:
    data = json.loads((root / TASKS).read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise Hold("TASKS_SCHEMA_MISMATCH")
    for task in data["tasks"]:
        test = task["acceptance_test"]
        if not test.startswith("self_development/acceptance/") or not (root / test).is_file():
            raise Hold(f"ACCEPTANCE_TEST_MISSING {task['id']}")
        if not task["allowed_paths"] or not all(permitted(p, task["allowed_paths"]) for p in task["allowed_paths"]):
            raise Hold(f"TASK_PATHS_INVALID {task['id']}")
        task["acceptance"] = [sys.executable, "-B", test]
    return data["tasks"]


def branch(root: Path, task: Mapping[str, Any]) -> str:
    """Bound to the task and its test: a changed task is a new one, an unchanged one is published once."""
    subject = {k: v for k, v in task.items() if k != "acceptance"}
    subject["test_sha256"] = hashlib.sha256((root / task["acceptance_test"]).read_bytes()).hexdigest()
    return f"qikvrt-self/{task['id'].lower()}-" + hashlib.sha256(
        json.dumps(subject, sort_keys=True).encode()).hexdigest()[:12]


def select(root: Path, published: set[str], turn: int) -> dict[str, Any]:
    """Open means: red on this main and not published yet. `turn` rotates, so one hard task blocks no other."""
    ready, view = [], {}
    for task in load(root):
        name = branch(root, task)
        if name in published:
            view[task["id"]] = "PUBLISHED"
        elif acceptance(root, task["acceptance"])[0]:
            view[task["id"]] = "FULFILLED"
        else:
            view[task["id"]] = "OPEN"
            ready.append(dict(task, branch=name))
    return {"tasks": view, "task": ready[turn % len(ready)] if ready else None}


def check_patch(root: Path, patch: Path, task: Mapping[str, Any]) -> list[str]:
    """Apply to the index and worktree; only plain content changes of the task's own files pass."""
    if not patch.is_file() or not 0 < patch.stat().st_size <= MAX_PATCH:
        raise Hold("PATCH_MISSING_OR_OVERSIZE")
    git(root, "apply", "--index", str(patch))
    raw = git(root, "diff", "--cached", "--raw", "-z", "--no-renames", "HEAD").split("\0")[:-1]
    changed = []
    for meta, path in zip(raw[::2], raw[1::2]):
        old, new, _, _, kind = meta.lstrip(":").split()
        if kind != "M" or old != new or not permitted(path, list(task["allowed_paths"])):
            raise Hold(f"PATCH_CHANGE_REFUSED {kind} {path[:80]}")
        changed.append(path)
    if not changed:
        raise Hold("PATCH_WITHOUT_EFFECT")
    return changed


def verify(root: Path, patch: Path, task: Mapping[str, Any]) -> dict[str, Any]:
    if acceptance(root, task["acceptance"])[0]:
        raise Hold("ACCEPTANCE_ALREADY_GREEN_ON_BASE")
    digest = hashlib.sha256(patch.read_bytes()).hexdigest()
    changed = check_patch(root, patch, task)
    green, output = acceptance(root, task["acceptance"])
    if not green:
        raise Hold(f"ACCEPTANCE_RED_ON_SECOND_MACHINE {output[-300:]}")
    for module in task.get("regression", []):
        green, output = acceptance(root, [sys.executable, "-B", "-m", "unittest", module], timeout=1200)
        if not green:
            raise Hold(f"REGRESSION {module} {output[-300:]}")
    if hashlib.sha256(patch.read_bytes()).hexdigest() != digest:   # the tested code may not swap its own evidence
        raise Hold("PATCH_CHANGED_DURING_VERIFICATION")
    return {"state": "VERIFIED", "task": task["id"], "changed": changed, "regression": task.get("regression", []),
            "patch_sha256": digest}


def body(task: Mapping[str, Any], receipt: Mapping[str, Any], proposal: Mapping[str, Any], run: str) -> str:
    fence = "`" * 3
    return f"""QIKVRT_SELF_DEVELOPMENT_V1

Diesen PR hat das Repository selbst erzeugt: Auswahl, Vorschlag, Gegenprüfung und Veröffentlichung ohne Mensch und ohne KI-Dienst. Keine persönliche Erklärung von Ingolf Lohmann, keine Freigabe, kein EFFECT_ACK.

**Aufgabe {task['id']}:** {task['goal']}

- **Vorschlag:** offenes Modell `{proposal.get('model_sha256', '')[:16]}…` auf der CPU des Runners, Runde {len(proposal.get('rounds', []))}
- **Abnahme:** `{task['acceptance_test']}` war auf der Basis rot und ist jetzt grün, auf einer zweiten Maschine wiederholt
- **Regression:** {', '.join('`' + m + '`' for m in receipt['regression']) or 'keine genannt'}
- **Geändert:** {', '.join('`' + p + '`' for p in receipt['changed'])} (dazu die erzeugten Integritätsdateien)
- **Patch SHA-256:** `{receipt['patch_sha256']}`
- **Lauf:** {run}

Begründung des Modells, ungeprüft:

{fence}text
{str(proposal.get('explanation', ''))[:1500].replace(fence, "'''")}
{fence}
"""


def api(repository: str, method: str, path: str, payload: Mapping[str, Any]) -> Any:
    done = subprocess.run(["gh", "api", "-X", method, f"repos/{repository}/{path}", "--input", "-"],
                          input=json.dumps(payload), capture_output=True, text=True)
    if done.returncode:
        raise Hold(f"{method} {path}: {done.stderr.strip()[-300:]}")
    return json.loads(done.stdout) if done.stdout.strip() else {}


def publish(root: Path, patch: Path, task: Mapping[str, Any], receipt: Mapping[str, Any],
            proposal: Mapping[str, Any], *, repository: str, run: str, call: Any = api) -> dict[str, Any]:
    """Runs only main's own integrity generator; the change itself is applied, never executed."""
    if receipt.get("state") != "VERIFIED" or receipt.get("task") != task["id"] \
            or receipt.get("patch_sha256") != hashlib.sha256(patch.read_bytes()).hexdigest():
        raise Hold("VERIFICATION_DOES_NOT_BIND_THIS_PATCH")
    check_patch(root, patch, task)
    for _ in range(2):  # the manifest lists itself
        subprocess.run([sys.executable, "-B", "tools/qikvrt_integrity.py", "generate"], cwd=root, check=True,
                       stdout=subprocess.DEVNULL)
        git(root, "add", *GENERATED)
    name = branch(root, task)
    git(root, "-c", "user.name=github-actions[bot]", "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit", "-q", "-m",
        f"self-development {task['id']}: {task['title']}\n\npatch_sha256: {receipt['patch_sha256']}\nrun: {run}")
    head = git(root, "rev-parse", "HEAD").strip()
    git(root, "push", "-q", "origin", f"{head}:refs/heads/{name}")  # no force: an existing branch refuses
    result = {"branch": name, "head": head}
    try:
        opened = call(repository, "POST", "pulls", {"title": f"self-development {task['id']}: {task['title']}",
                                                    "head": name, "base": "main",
                                                    "body": body(task, receipt, proposal, run)})
        result.update(state="PULL_REQUEST_OPEN", pull_request=opened["number"], url=opened.get("html_url"))
    except Hold as exc:
        result.update(state="BRANCH_PUBLISHED_PR_REFUSED", reason=str(exc))
        return result
    # Events of the workflow token start no pull_request run, so the required checks are started explicitly.
    for workflow, inputs in (("qikvrt_ci.yml", None), ("qikvrt_requested_review_executor.yml", {"pr": str(opened["number"])})):
        try:
            call(repository, "POST", f"actions/workflows/{workflow}/dispatches",
                 {"ref": name if inputs is None else "main", **({"inputs": inputs} if inputs else {})})
        except Hold as exc:
            result.setdefault("not_started", []).append(f"{workflow}: {exc}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("select", "verify", "publish"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--turn", type=int, default=0)
    args = parser.parse_args(argv)
    here, read = args.directory, lambda n: json.loads((args.directory / n).read_text(encoding="utf-8"))
    here.mkdir(parents=True, exist_ok=True)
    try:
        if args.command == "select":
            remote = git(ROOT, "ls-remote", "origin", "refs/heads/qikvrt-self/*").split()
            result = select(ROOT, {r.removeprefix("refs/heads/") for r in remote[1::2]}, args.turn)
            if result["task"]:
                (here / "task.json").write_text(json.dumps(result["task"], ensure_ascii=False), encoding="utf-8")
            if output := os.environ.get("GITHUB_OUTPUT"):
                with open(output, "a", encoding="utf-8") as stream:
                    print(f"work={'true' if result['task'] else 'false'}", file=stream)
            result = {"state": "SELECTED" if result["task"] else "NOTHING_OPEN", "tasks": result["tasks"],
                      "task": (result["task"] or {}).get("id")}
        else:
            chosen = read("task.json")["id"]   # a pointer only: the task itself is read from trusted main
            task = next(t for t in load(ROOT) if t["id"] == chosen)
            if args.command == "verify":
                result = verify(ROOT, here / "change.patch", task)
                (here / "verification.json").write_text(json.dumps(result), encoding="utf-8")
            else:
                result = publish(ROOT, here / "change.patch", task, read("verification.json"), read("proposal.json"),
                                 repository=os.environ["GITHUB_REPOSITORY"],
                                 run=f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
    except (Hold, ProposalHold, StopIteration, KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"HOLD SELF_DEVELOPMENT {args.command}: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 1 if result.get("reason") or result.get("not_started") else 0


if __name__ == "__main__":
    raise SystemExit(main())
