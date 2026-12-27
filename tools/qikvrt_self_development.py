#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Self-development: the repository turns one open task into a reviewable pull request by itself.

derive (tools/qikvrt_failure_tasks.py) and select -> propose (tools/qikvrt_local_model.py, no token) -> verify (another machine, no write access)
-> publish (write access, runs nothing the model wrote). It never approves and never merges.
Contract: docs/QIKVRT_SELF_DEVELOPMENT_V1.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.qikvrt_auto_merge import test_state  # noqa: E402
from tools import qikvrt_failure_tasks as failure_tasks  # noqa: E402
from tools import qikvrt_integration_queue as integration  # noqa: E402
from tools import qikvrt_retained_acceptance as retained  # noqa: E402
from tools.qikvrt_integration_queue import patient  # noqa: E402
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
        if task.get("importance") not in {1, 2, 3, 4, 5} or not task.get("importance_reason"):
            raise Hold(f"TASK_WITHOUT_REASONED_IMPORTANCE {task['id']}")
        task["acceptance"] = [sys.executable, "-B", test]
    return data["tasks"]


def branch(root: Path, task: Mapping[str, Any]) -> str:
    """Bound to the task and its test: a changed task is a new one, an unchanged one is published once."""
    # What the task is, not how urgent: a new assessment does not make published work new.
    subject = {k: v for k, v in task.items() if k not in {"acceptance", "importance", "importance_reason", "signal"}}
    if "derived" in task:   # the failure itself, not the run in which it was seen last
        subject = failure_tasks.identity(task["derived"])
    subject["test_sha256"] = hashlib.sha256((root / task["acceptance_test"]).read_bytes()).hexdigest()
    return f"qikvrt-self/{task['id'].lower()}-" + hashlib.sha256(
        json.dumps(subject, sort_keys=True).encode()).hexdigest()[:12]


def stale_patch(root: Path, name: str, task: Mapping[str, Any]) -> tuple[bool, str]:
    """Is the published branch behind this main, and which change does it carry?

    publish() makes main a parent of every branch tip; the other parent, if any, is the previous tip."""
    git(root, "fetch", "-q", "--depth=2", "origin", f"refs/heads/{name}")
    tip, *parents = git(root, "rev-list", "--parents", "-n1", "FETCH_HEAD").split()
    if git(root, "rev-parse", "HEAD").strip() in parents:
        return False, ""
    return True, git(root, "diff", "--binary", "--no-ext-diff", "--no-textconv", parents[-1], tip, "--", *task["allowed_paths"])


def restore(root: Path, name: str) -> dict[str, Any] | None:
    """The derived task of an open branch, from its own commit: the log it came from may be out of the window by now."""
    git(root, "fetch", "-q", "--depth=40", "origin", f"refs/heads/{name}")
    for line in git(root, "log", "-40", "--format=%B", "FETCH_HEAD").splitlines():
        if line.startswith("derived: "):
            try:
                task = failure_tasks.build(root, json.loads(line.removeprefix("derived: ")))
            except (ValueError, KeyError, TypeError, OSError, SyntaxError, ProposalHold):
                return None
            return task if branch(root, task) == name else None
    return None


def urgency(failures: int | None) -> int:
    """0 to 4 from the failures of the last 24 hours on main; not measured counts as not urgent."""
    return sum((failures or 0) >= step for step in (1, 5, 20, 100))


def rank(tasks: list[dict[str, Any]], failures: Mapping[str, int | None]) -> list[dict[str, Any]]:
    """Importance (maintained, 1 to 5, with its reason) times measured urgency. Same input, same order."""
    out = []
    for task in tasks:
        seen = failures.get(task["signal"]) if task.get("signal") else None
        out.append(dict(task, priority={"task": task["id"], "importance": task["importance"], "failures_24h": seen,
                                        "urgency": urgency(seen), "score": task["importance"] * (1 + urgency(seen)),
                                        "reason": task["importance_reason"]}))
    return sorted(out, key=lambda t: (-t["priority"]["score"], -t["priority"]["importance"], t["id"]))


def select(root: Path, published: Mapping[str, str], failed: int, *, stale: Any = stale_patch,
           failures: Mapping[str, int | None] | None = None, refresh_only: bool = False,
           derived: list[dict[str, Any]] | tuple[()] = ()) -> dict[str, Any]:
    """published: branch -> state of its pull request (open, closed or none).

    First bring an outdated pull request up to date, which needs no model; then the open task of the highest
    priority. After `failed` unsuccessful attempts in a row the next one follows, so one hard task blocks no
    other. A closed pull request is a decision and stays closed.

    refresh_only: woken by a move of main (the main CI run), not by the clock. Then only an outdated
    pull request is brought up to date; no new task starts, so a push still proves nothing about
    development (Owner 26.12.2026 10:13: a main move outside the chain left pull requests behind
    for the 4-7 hours between the watchdog's runs)."""
    ready, behind, view = [], [], {}
    for task in [*load(root), *derived]:
        name = branch(root, task)
        if acceptance(root, task["acceptance"])[0]:
            view[task["id"]] = "FULFILLED"
        elif name not in published:
            view[task["id"]] = "OPEN"
            ready.append(dict(task, branch=name))
        elif published[name] != "open":
            view[task["id"]] = "PUBLISHED_" + published[name].upper()
        else:
            outdated, patch = stale(root, name, task)
            view[task["id"]] = "BEHIND_MAIN" if outdated else "PUBLISHED_OPEN"
            if outdated:
                behind.append(dict(task, branch=name, refresh=patch))
    behind, ready = rank(behind, failures or {}), rank(ready, failures or {})
    chosen = behind[0] if behind else None if refresh_only else ready[failed % len(ready)] if ready else None
    return {"tasks": view, "task": chosen, "more": len(behind) + len(ready) > 1,
            "ranking": [t["priority"] for t in [*behind, *ready]]}


def measured_failures(call: Any, repository: str, tasks: list[dict[str, Any]], now: dt.datetime) -> dict[str, int | None]:
    since, out = (now - dt.timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ"), {}
    for name in sorted({t["signal"] for t in tasks if t.get("signal")}):
        try:
            out[name] = int(call(repository, "GET", f"actions/workflows/{name}/runs?branch=main&status=failure"
                                                    f"&per_page=1&created=%3E%3D{since}")["total_count"])
        except (Hold, KeyError, TypeError, ValueError):
            out[name] = None
    return out


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_: Any) -> None:
        return None


def stored_log(repository: str, job: int, *, opener: Any = None) -> str:
    """GitHub answers with the address of the stored log. It is read there without the credential."""
    opener = opener or urllib.request.build_opener(_Stay())
    try:
        opener.open(urllib.request.Request(f"https://api.github.com/repos/{repository}/actions/jobs/{job}/logs", headers={
            "Authorization": f"Bearer {os.environ.get('GH_TOKEN', '')}", "Accept": "application/vnd.github+json",
            "User-Agent": "qik-vrt"}), timeout=60)
        raise Hold("the log address was not announced")
    except urllib.error.HTTPError as exc:
        address = exc.headers.get("Location") or ""
        if exc.code != 302 or urllib.parse.urlsplit(address).scheme != "https":
            raise Hold(f"HTTP {exc.code} for the log address") from None
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "qik-vrt"}), timeout=60) as answer:
        return answer.read(20_000_000).decode("utf-8", "replace")


def job_log(repository: str, job: int) -> str:
    def read() -> str:
        done = subprocess.run(["gh", "api", f"repos/{repository}/actions/jobs/{job}/logs"], capture_output=True)
        if done.returncode:
            raise Hold(f"gh: {done.stderr.decode('utf-8', 'replace').strip()[:200]}")
        return done.stdout.decode("utf-8", "replace")
    try:
        return patient(read)
    except Hold as first:
        try:
            return stored_log(repository, job)
        except (Hold, OSError, ValueError) as second:
            raise Hold(f"{first}; stored log: {str(second)[:200]}") from None


def from_failures(call: Any, repository: str, now: dt.datetime, log: Any = job_log) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Tasks the repository derives from its own failed runs, and what it saw besides."""
    try:
        seen = failure_tasks.observe(lambda path: call(repository, "GET", path), lambda job: log(repository, job), now)
    except (Hold, KeyError, TypeError, ValueError) as exc:
        return [], {"state": "NOT_MEASURED", "reason": str(exc)[:200]}
    tasks, rest = failure_tasks.derive(ROOT, seen.pop("records"))
    return tasks, {**seen, "derived": [t["id"] for t in tasks], "not_derived": rest}


def failed_in_a_row(call: Any, repository: str) -> int:
    """Attempts of this chain since its last success; idle and cancelled runs decided nothing."""
    count = 0
    runs = call(repository, "GET", "actions/workflows/qikvrt_self_development.yml/runs?branch=main&status=completed&per_page=30")
    for run in runs["workflow_runs"]:
        if run["conclusion"] == "success":
            break
        count += run["conclusion"] in {"failure", "timed_out"}
    return count


def applies(root: Path, patch: str) -> bool:
    return bool(patch) and subprocess.run(["git", "-C", str(root), "apply", "--check", "-"], input=patch,
                                          capture_output=True, text=True).returncode == 0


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


def table(ranking: str) -> str:
    """The order as the selecting job computed it; that job runs no model output."""
    rows = [f"| {r['task']} | {r['importance']} | {'nicht gemessen' if r['failures_24h'] is None else r['failures_24h']} | "
            f"{r['urgency']} | **{r['score']}** | {r['reason']} |" for r in json.loads(ranking or "[]")]
    return "\n".join(["| Aufgabe | Wichtigkeit (1–5) | Fehlläufe auf main, 24 h | Dringlichkeit (0–4) | Rang | Grund der Wichtigkeit |",
                      "|---|---|---|---|---|---|", *rows]) if rows else "Rangfolge nicht übergeben."


def origin(task: Mapping[str, Any], run: str) -> str:
    if "derived" not in task:
        return ""
    seen = task["derived"]
    return (f"\n**Diese Aufgabe hat das Repository selbst gefunden:** Lauf {run.rsplit('/', 1)[0]}/{seen['run']} "
            f"(`{seen['workflow']}`, {seen['at']}) scheiterte. Aufgabe und Abnahme sind ohne Mensch und ohne Modell aus dem "
            "Protokoll abgeleitet und auf `main` nachgestellt.\n")


def body(task: Mapping[str, Any], receipt: Mapping[str, Any], proposal: Mapping[str, Any], run: str) -> str:
    fence = "`" * 3
    return f"""QIKVRT_SELF_DEVELOPMENT_V1

Diesen PR hat das Repository selbst erzeugt: Auswahl, Vorschlag, Gegenprüfung und Veröffentlichung ohne Mensch und ohne KI-Dienst. Keine persönliche Erklärung von Ingolf Lohmann, keine Freigabe, kein EFFECT_ACK.

**Aufgabe {task['id']}:** {task['goal']}
{origin(task, run)}
**Warum diese zuerst** (vom Repository berechnet: Wichtigkeit × gemessene Dringlichkeit):

{table(os.environ.get('QIKVRT_RANKING', ''))}

- **Vorschlag:** offenes Modell `{proposal.get('model_sha256', '')[:16]}…` auf der CPU des Runners, Runde {len(proposal.get('rounds', []))}
- **Abnahme:** `{task['acceptance_test']}` war auf der Basis rot und ist jetzt grün, auf einer zweiten Maschine wiederholt
- **Regression:** {', '.join('`' + m + '`' for m in receipt['regression']) or 'keine genannt'}
- **Geändert:** {', '.join('`' + p + '`' for p in receipt['changed'])} (dazu die erzeugten Integritätsdateien)
- **Dauerhaft abgesichert:** `{retained.DIRECTORY}/{task['id']}.json`; der Pflichttest wiederholt die Abnahme auf jedem späteren Stand
- **Patch SHA-256:** `{receipt['patch_sha256']}`
- **Lauf:** {run}

Begründung des Modells, ungeprüft:

{fence}text
{str(proposal.get('explanation', ''))[:1500].replace(fence, "'''")}
{fence}
"""


def api(repository: str, method: str, path: str, payload: Mapping[str, Any] | None = None) -> Any:
    return patient(lambda: _request(repository, method, path, payload))


def _request(repository: str, method: str, path: str, payload: Mapping[str, Any] | None = None) -> Any:
    body_from = ["--input", "-"] if payload is not None else []
    done = subprocess.run(["gh", "api", "-X", method, f"repos/{repository}/{path}", *body_from],
                          input=json.dumps(payload) if payload is not None else None, capture_output=True, text=True)
    if done.returncode:
        raise Hold(f"{method} {path}: {done.stderr.strip()[:600]}")
    return json.loads(done.stdout) if done.stdout.strip() else {}


def pull_request(call: Any, repository: str, name: str) -> dict[str, Any] | None:
    """The latest pull request of this branch, whatever its state."""
    found = call(repository, "GET", f"pulls?state=all&sort=created&direction=desc&head={repository.split('/')[0]}:{name}")
    return found[0] if found else None


def publish(root: Path, patch: Path, task: Mapping[str, Any], receipt: Mapping[str, Any],
            proposal: Mapping[str, Any], *, repository: str, run: str, call: Any = api) -> dict[str, Any]:
    """Runs only main's own integrity generator; the change itself is applied, never executed."""
    if receipt.get("state") != "VERIFIED" or receipt.get("task") != task["id"] \
            or receipt.get("patch_sha256") != hashlib.sha256(patch.read_bytes()).hexdigest():
        raise Hold("VERIFICATION_DOES_NOT_BIND_THIS_PATCH")
    changed = check_patch(root, patch, task)
    # The acceptance outlives the task: from here on the required test repeats it on every state (#991).
    git(root, "add", retained.write(root, retained.record(root, task, changed, receipt["patch_sha256"], run)))
    for _ in range(2):  # the manifest lists itself
        subprocess.run([sys.executable, "-B", "tools/qikvrt_integrity.py", "generate"], cwd=root, check=True,
                       stdout=subprocess.DEVNULL)
        git(root, "add", *GENERATED)
    name = branch(root, task)
    source = "\nderived: " + json.dumps(task["derived"], sort_keys=True) if "derived" in task else ""
    git(root, "-c", "user.name=github-actions[bot]", "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit", "-q", "-m",
        f"self-development {task['id']}: {task['title']}\n\npatch_sha256: {receipt['patch_sha256']}\nrun: {run}{source}")
    head = git(root, "rev-parse", "HEAD").strip()
    existing = pull_request(call, repository, name)
    if existing:
        if existing["state"] != "open":
            raise Hold("PULL_REQUEST_WAS_CLOSED")
        # The same change on the new main: previous tip first, main second, so the push is a fast-forward.
        base = git(root, "rev-parse", "HEAD~1").strip()
        git(root, "fetch", "-q", "--depth=1", "origin", f"refs/heads/{name}")
        head = git(root, "-c", "user.name=github-actions[bot]", "-c",
                   "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit-tree", f"{head}^{{tree}}",
                   "-p", git(root, "rev-parse", "FETCH_HEAD").strip(), "-p", base, "-m",
                   f"self-development {task['id']}: same task on main {base[:12]}\n\n"
                   f"patch_sha256: {receipt['patch_sha256']}\nrun: {run}{source}").strip()
    git(root, "push", "-q", "origin", f"{head}:refs/heads/{name}")  # no force: a foreign tip refuses
    result = {"branch": name, "head": head}
    try:
        opened = existing or call(repository, "POST", "pulls", {
            "title": f"self-development {task['id']}: {task['title']}", "head": name, "base": "main",
            "body": body(task, receipt, proposal, run)})
        result.update(state="PULL_REQUEST_UPDATED" if existing else "PULL_REQUEST_OPEN",
                      pull_request=opened["number"], url=opened.get("html_url"))
    except Hold as exc:
        result.update(state="BRANCH_PUBLISHED_PR_REFUSED", reason=str(exc))
        return result
    # GitHub holds the pull_request runs of the workflow token until a person admits them (#912). The same
    # test is therefore started here, and the review gate observes its result on the exact head.
    for workflow, inputs in (("qikvrt_ci.yml", None), ("qikvrt_requested_review_executor.yml", {"pr": str(opened["number"])})):
        try:
            call(repository, "POST", f"actions/workflows/{workflow}/dispatches",
                 {"ref": name if inputs is None else "main", **({"inputs": inputs} if inputs else {})})
        except Hold as exc:
            result.setdefault("not_started", []).append(f"{workflow}: {exc}")
    return result


def reserve(api: Any, call: Any, repository: str, number: int) -> str:
    """Take the integration lease before the test, not after it: otherwise main moves meanwhile."""
    try:
        integration.transact(api, lambda s, now: integration.enqueue(s, now, number))
        return integration.take_turn(api, number, call(repository, "GET", "git/ref/heads/main")["object"]["sha"])
    except (integration.QueueHold, integration.ApiError, Hold) as exc:
        return f"NOT_RESERVED {str(exc)[:200]}"   # the pull request stays valid; it only waits longer


def land(call: Any, repository: str, published: Mapping[str, Any], *, wait: Any = time.sleep, rounds: int = 40) -> dict[str, Any]:
    """Wait until every check of the published head has ended, then start the automatic merge once."""
    number, head = published["pull_request"], published["head"]
    started, remaining = False, 6
    for _ in range(rounds):
        pr = call(repository, "GET", f"pulls/{number}")
        if pr["state"] != "open" or pr["head"]["sha"] != head:
            return {"state": "MERGED" if pr.get("merged") else "SUBJECT_CHANGED", "pull_request": number}
        main = call(repository, "GET", "git/ref/heads/main")["object"]["sha"]
        if call(repository, "GET", f"compare/{main}...{head}").get("behind_by"):
            return {"state": "MAIN_MOVED", "pull_request": number}   # can no longer merge; the next run brings it up to date
        if not started:
            runs = call(repository, "GET", f"commits/{head}/check-runs?filter=latest&per_page=100")["check_runs"]
            if test_state(runs) == "REQUIRED_TEST_NOT_GREEN":
                return {"state": "TEST_RED", "pull_request": number}
            if test_state(runs) == "SUCCESS" and all(r["status"] == "completed" for r in runs):
                call(repository, "POST", "actions/workflows/qikvrt_auto_merge.yml/dispatches", {"ref": "main"})
                started = True
        else:
            remaining -= 1
            if not remaining:
                return {"state": "NOT_MERGED", "pull_request": number, "reason": "see the run of the automatic merge"}
        wait(120)   # the hourly allowance is shared with every other run
    return {"state": "TEST_DID_NOT_END", "pull_request": number}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("select", "verify", "publish", "land"))
    parser.add_argument("--directory", type=Path, required=True)
    args = parser.parse_args(argv)
    here, read = args.directory, lambda n: json.loads((args.directory / n).read_text(encoding="utf-8"))
    here.mkdir(parents=True, exist_ok=True)
    try:
        if args.command == "select":
            remote = git(ROOT, "ls-remote", "origin", "refs/heads/qikvrt-self/*").split()
            names = [r.removeprefix("refs/heads/") for r in remote[1::2]]
            repository, now = os.environ["GITHUB_REPOSITORY"], dt.datetime.now(dt.timezone.utc)
            refresh_only = os.environ.get("QIKVRT_REFRESH_ONLY") == "true"
            published = {n: (pull_request(api, repository, n) or {"state": "none"})["state"] for n in names}
            found, seen = ([], {}) if refresh_only else from_failures(api, repository, now)
            known = [t for n in names if n.startswith("qikvrt-self/f-") and published[n] == "open" and (t := restore(ROOT, n))]
            derived = list({t["id"]: t for t in [*found, *known]}.values())
            result = select(ROOT, published, failed_in_a_row(api, repository),
                            failures=measured_failures(api, repository, [*load(ROOT), *derived], now),
                            refresh_only=refresh_only, derived=derived)
            chosen = result["task"] or {}
            # A change that no longer fits the new main goes back to the model.
            refresh = applies(ROOT, chosen.get("refresh", ""))
            if refresh:
                (here / "change.patch").write_text(chosen["refresh"], encoding="utf-8")
                (here / "proposal.json").write_text("{}", encoding="utf-8")
            if chosen:
                (here / "task.json").write_text(json.dumps({k: v for k, v in chosen.items() if k not in {"refresh", "priority"}},
                                                           ensure_ascii=False), encoding="utf-8")
            if output := os.environ.get("GITHUB_OUTPUT"):
                with open(output, "a", encoding="utf-8") as stream:
                    for key, value in (("work", bool(chosen)), ("refresh", refresh), ("more", result["more"])):
                        print(f"{key}={str(value).lower()}", file=stream)
                    print(f"derived={json.dumps(chosen['derived'], sort_keys=True) if 'derived' in chosen else ''}", file=stream)
                    print(f"ranking={json.dumps(result['ranking'], ensure_ascii=False)}", file=stream)
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with open(summary, "a", encoding="utf-8") as stream:
                    print(f"## Rangfolge\n\n{table(json.dumps(result['ranking']))}\n\nGewählt: {chosen.get('id')}\n\n"
                          f"## Eigene Fehlläufe, 48 h\n\n```json\n{json.dumps(seen, ensure_ascii=False, indent=1)}\n```", file=stream)
            result = {"state": "SELECTED" if chosen else "NOTHING_OPEN", "tasks": result["tasks"],
                      "task": chosen.get("id"), "refresh": refresh, "ranking": result["ranking"], "failures": seen}
        elif args.command == "land":
            published = read("published.json")
            result = land(api, os.environ["GITHUB_REPOSITORY"], published) if published.get("pull_request") else {"state": "NO_PULL_REQUEST"}
            if result["state"] in {"TEST_RED", "TEST_DID_NOT_END", "NOT_MERGED"}:   # cannot use its turn: give it back
                try:
                    integration.transact(integration.GhApi(os.environ["GITHUB_REPOSITORY"], str(ROOT)),
                                         lambda s, now: integration.release(s, now, published["pull_request"]))
                except (integration.QueueHold, integration.ApiError) as exc:
                    print(f"lease not released: {exc}", file=sys.stderr)
            if output := os.environ.get("GITHUB_OUTPUT"):
                with open(output, "a", encoding="utf-8") as stream:
                    print(f"again={str(result['state'] == 'MAIN_MOVED').lower()}", file=stream)
            result.pop("reason", None) and print("not merged: see the run of the automatic merge", file=sys.stderr)
        else:
            chosen = read("task.json")["id"]   # a pointer only: the task itself is read from trusted main
            # or, if derived, from the output of the selecting job, which runs no model
            record = os.environ.get("QIKVRT_DERIVED")
            task = next(t for t in [*load(ROOT), *([failure_tasks.build(ROOT, json.loads(record))] if record else [])]
                        if t["id"] == chosen)
            if args.command == "verify":
                result = verify(ROOT, here / "change.patch", task)
                (here / "verification.json").write_text(json.dumps(result), encoding="utf-8")
            else:
                result = publish(ROOT, here / "change.patch", task, read("verification.json"), read("proposal.json"),
                                 repository=os.environ["GITHUB_REPOSITORY"],
                                 run=f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}")
                if result.get("pull_request"):
                    queue_api = integration.GhApi(os.environ["GITHUB_REPOSITORY"], str(ROOT))
                    result["lease"] = reserve(queue_api, api, os.environ["GITHUB_REPOSITORY"], result["pull_request"])
                (here / "published.json").write_text(json.dumps(result), encoding="utf-8")
    except (Hold, ProposalHold, StopIteration, KeyError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"HOLD SELF_DEVELOPMENT {args.command}: {type(exc).__name__} {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 1 if result.get("reason") or result.get("not_started") else 0


if __name__ == "__main__":
    raise SystemExit(main())
