#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The repository derives tasks for its self-development from its own failed runs on main.

A failure becomes a task only if its log yields the acceptance test as well, without a person and without a model:
a tool whose main() let an exception escape as a traceback, or a unit test that is red on main itself. Every task is
replayed on main before it counts. Everything else is counted by cause and named, never turned into work: an exhausted
hourly allowance is no programming error. Reads only. Contract: docs/QIKVRT_SELF_DEVELOPMENT_V1.md
"""
from __future__ import annotations

import ast
import datetime as dt
import hashlib
import json
import re
import shlex
import sys
from pathlib import Path
from typing import Any, Callable, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.qikvrt_auto_merge import explicit_only  # noqa: E402
from tools.qikvrt_local_model import ProposalHold, acceptance, excerpt, permitted  # noqa: E402

REPLAY = "self_development/acceptance/derived_crash.py"
WINDOW = dt.timedelta(hours=48)
PER_WORKFLOW, RUNS = 8, 60          # at most 1 + 2 * RUNS reads, and only when a new task may start
FRAME = re.compile(r'  File "([^"]+)", line \d+, in (\S+)')
NAME = re.compile(r"[A-Za-z_]\w*(\.[A-Za-z_]\w*)*")
ALLOWANCE = re.compile(r"rate limit|RATE_LIMIT", re.I)
TIMED_OUT = re.compile(r"(?m)^##\[error\]The (?:action|job)\b[^\n]*(?:has timed out|exceeded the maximum execution time)")
STANDSTILL = 3                      # so many failures in a row, same cause, same main: nothing moves by repeating it
REFUSED = re.compile(r"\b(?:HTTP[ _]?|_|: )(403|429|5\d\d)\b")


def plain(log: str) -> str:
    """The log without time stamps and colours."""
    return re.sub(r"\x1b\[[0-9;]*m", "", re.sub(r"(?m)^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ?", "", log)).replace("\r", "")


def inside(path: str) -> str | None:
    """A path of the runner's checkout, relative to the repository."""
    found = re.search(r"/((?:tools|tests)/[\w/]+\.py)$", path) or re.fullmatch(r"((?:tools|tests)/[\w/]+\.py)", path)
    return found.group(1) if found else None


def dotted(path: str) -> str:
    return path.removesuffix(".py").replace("/", ".")


def arguments(text: str, tool: str) -> list[str]:
    """The arguments of the last command that started this tool. Shell variables become a neutral word."""
    joined, last = re.sub(r"\\\n\s*", " ", text), []
    for line in joined.splitlines():
        if "python" not in line or not re.search(rf"(?:{re.escape(tool)}|-m {re.escape(dotted(tool))})(?:\s|$)", line):
            continue
        try:
            words = shlex.split(line.strip())
        except ValueError:
            continue
        start = next((i for i, w in enumerate(words) if w in (tool, dotted(tool)) or w.endswith("/" + tool)), None)
        if start is None:
            continue
        last = []
        for word in words[start + 1:]:
            if re.match(r"\d?[<>|&;]|\)", word):
                break
            last.append("placeholder" if "$" in word else word.rstrip(";"))
    return last


def crash(text: str) -> dict[str, Any] | None:
    """The last traceback of a tool whose main() called a function that raised."""
    blocks = list(re.finditer(r"Traceback \(most recent call last\):\n((?:  .*\n)+)([A-Za-z_][\w.]*)(?::|\n|$)", text))
    for block in reversed(blocks):
        frames = [(inside(p), f) for p, f in FRAME.findall(block.group(1))]
        at = next((i for i, (p, f) in enumerate(frames) if p and p.startswith("tools/") and f == "main"), None)
        if at is None or at + 1 >= len(frames) or not frames[at + 1][0] or not frames[at + 1][0].startswith("tools/"):
            continue
        tool, (callee_path, callee) = frames[at][0], frames[at + 1]
        name = block.group(2).replace("__main__.", dotted(tool) + ".")
        if NAME.fullmatch(callee) and NAME.fullmatch(name):
            return {"module": dotted(tool), "callee_module": dotted(callee_path), "callee": callee, "exception": name,
                    "argv": arguments(text[:block.start()], tool)}
    return None


def red_test(text: str) -> dict[str, Any] | None:
    """A failed unit test together with the tool in which it failed."""
    for found in re.finditer(r"(?m)^(?:FAIL|ERROR): (test_\w+) \((tests\.[\w.]+)\)$", text):
        case = found.group(2) if found.group(2).endswith("." + found.group(1)) else f"{found.group(2)}.{found.group(1)}"
        block = text[found.end():].split("\n======", 1)[0]
        frames = [(inside(p), f) for p, f in FRAME.findall(block)]
        deepest = next(((p, f) for p, f in reversed(frames) if p and p.startswith("tools/")), None)
        if deepest:
            return {"test": case, "path": deepest[0], "function": deepest[1]}
    return None


def cause(text: str) -> str:
    """Why the run failed, as far as its log says. Not measured is said, not guessed."""
    if not text.strip():
        return "NO_LOG"
    if ALLOWANCE.search(text):
        return "GITHUB_ALLOWANCE_EXHAUSTED"
    if TIMED_OUT.search(text):
        return "TIMED_OUT"
    if "Traceback (most recent call last)" in text:
        return "CRASH"
    named = re.findall(r"(?m)^(?:\{.*\"(?:reason|detail)\": \"([^\"]{3,120})|(?:HOLD|BLOCK)[ _]([^\n]{3,120}))", text)
    if named:
        return "NAMED " + re.sub(r"\d{5,}|[0-9a-f]{12,}", "#", next(filter(None, named[-1]))).strip()
    return "REFUSED_BY_A_SERVICE" if REFUSED.search(text) else "NOT_NAMED_IN_THE_LOG"


def observe(call: Callable[[str], Any], log: Callable[[int], str], now: dt.datetime) -> dict[str, Any]:
    """Newest failed runs on main, bounded per workflow, so that one noisy workflow hides no other."""
    since = (now - WINDOW).strftime("%Y-%m-%dT%H:%M:%SZ")
    runs = call(f"actions/runs?branch=main&status=failure&per_page=100&created=%3E%3D{since}")
    taken, causes, records, seen, newest = {}, {}, [], set(), {}
    for run in runs["workflow_runs"]:
        name = run["path"].split("@")[0].rsplit("/", 1)[-1]
        if taken.get(name, 0) >= PER_WORKFLOW or sum(taken.values()) >= RUNS:
            continue
        taken[name] = taken.get(name, 0) + 1
        jobs = call(f"actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
        failed = [j for j in jobs if j["conclusion"] in ("failure", "timed_out")]
        try:
            text = plain("\n".join(log(j["id"]) for j in failed[:3]))
            key = f"{name}: {cause(text)}"
        except RuntimeError as exc:         # said, not taken for an empty log (run 52014388510 read none and did not say why)
            text, key = "", f"{name}: LOG_NOT_READABLE {re.sub(r'[0-9]{5,}', '#', str(exc))[:300]}"
        causes[key] = causes.get(key, 0) + 1
        newest.setdefault(name, []).append((key, run.get("head_sha"), run["id"], run["created_at"]))
        found = next(({kind: seen_in} for kind, read in (("crash", crash), ("red_test", red_test)) if (seen_in := read(text))), None)
        if found and (mark := json.dumps(found, sort_keys=True)) not in seen:
            seen.add(mark)
            records.append({**found, "workflow": name, "run": run["id"], "at": run["created_at"]})
    return {"failed_runs_48h": runs["total_count"], "read": sum(taken.values()),
            "causes": dict(sorted(causes.items(), key=lambda c: (-c[1], c[0]))), "records": records,
            "standstills": standstills(call, newest)}


def standstills(call: Callable[[str], Any], newest: Mapping[str, list[tuple[Any, ...]]]) -> list[dict[str, Any]]:
    """A workflow that failed STANDSTILL times in a row for the same cause on the same main, with no success since.

    Repeating it under unchanged conditions moves nothing; that is named here, once per workflow, and is no
    task. One further read per workflow, and only for one that already shows the pattern. Only failed runs
    are read: a cancelled run and a green run that achieved nothing are not seen here."""
    found = []
    for name, failures in sorted(newest.items()):
        key, main = failures[0][0], failures[0][1]
        row = []
        for failure in failures:                # newest first; the row ends where cause or main differ
            if (failure[0], failure[1]) != (key, main):
                break
            row.append(failure)
        if len(row) < STANDSTILL or not isinstance(main, str) or not main:
            continue
        entry = {"workflow": name, "cause": key.split(": ", 1)[1], "main": main}
        try:
            last = call(f"actions/workflows/{name}/runs?branch=main&status=success&per_page=1").get("workflow_runs") or []
        except RuntimeError as exc:             # said for this workflow; the rest of the observation stands
            found.append({**entry, "state": "NOT_MEASURED", "reason": re.sub(r"[0-9]{5,}", "#", str(exc))[:200]})
            continue
        since = str(last[0].get("created_at", "")) if last else ""
        row = [f for f in row if str(f[3]) > since]     # what failed before the last success is no part of the row
        if len(row) >= STANDSTILL:
            found.append({**entry, "state": "STANDSTILL", "failures_in_a_row": len(row), "since": row[-1][3],
                          "runs": [f[2] for f in row]})
    return found


def identity(record: Mapping[str, Any]) -> dict[str, Any]:
    """What the failure is; not in which run it was seen."""
    return {k: record[k] for k in ("crash", "red_test") if k in record}


def related_tests(root: Path, path: str) -> list[str]:
    """At most four test modules that name this tool and are green on main without further packages."""
    stem, found = Path(path).stem, []
    for test in sorted((root / "tests").glob("test_*.py"), key=lambda p: (p.stem != f"test_{stem}", p.name)):
        if len(found) < 4 and re.search(rf"\b{stem}\b", test.read_text(encoding="utf-8")) \
                and acceptance(root, [sys.executable, "-B", "-m", "unittest", f"tests.{test.stem}"], timeout=300)[0]:
            found.append(f"tests.{test.stem}")
    return found


def build(root: Path, record: Mapping[str, Any]) -> dict[str, Any]:
    """The task for this record; the same record gives the same task on every machine. Runs nothing."""
    where = f"run {int(record['run'])} of {record['workflow']} on {record['at']}"
    if "crash" in record:
        item = record["crash"]
        if not all(NAME.fullmatch(item[k]) for k in ("module", "callee_module", "callee", "exception")) \
                or not all(isinstance(a, str) for a in item["argv"]):
            raise ValueError("RECORD_INVALID")
        path, short, focus, test = item["module"].replace(".", "/") + ".py", item["exception"].rpartition(".")[2], "main", REPLAY
        command = [sys.executable, "-B", REPLAY, json.dumps(item, sort_keys=True)]
        origin = item["exception"].rpartition(".")[0]
        how = (f"In the except clause it is written {record['reachable']}." if record.get("reachable") else
               f"Import it: from {origin} import {short}.")
        title = f"{Path(path).name} names a {short} instead of ending in a traceback"
        goal = (f"In main() of {path} the call that reaches {item['callee']}() can raise {short}. main() does not catch it: {where} "
                f"ended in a traceback. Catch {short} in main() the way main() already handles refusals: if there is an "
                f"except clause that prints the reason and returns a nonzero code, add {short} to it, otherwise add one that "
                f"prints str(exc) and returns 2. {how} The code stays nonzero, the failure is named and not hidden. Nothing else changes.")
    else:
        item = record["red_test"]
        path, test = item["path"], "/".join(item["test"].split(".")[:2]) + ".py"
        if not NAME.fullmatch(item["test"]) or not re.fullmatch(r"tests/test_\w+\.py", test):
            raise ValueError("RECORD_INVALID")
        command = [sys.executable, "-B", "-m", "unittest", item["test"]]
        tree = ast.parse((root / path).read_text(encoding="utf-8"))
        focus = next((n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))
                      and any(getattr(d, "name", None) == item["function"] for d in ast.walk(n))), "")
        title = f"{Path(path).name} passes {item['test'].rsplit('.', 1)[-1]} again"
        goal = (f"The test {item['test']} is red on main: {where}. It fails in {item['function']}() of {path}. "
                "Correct that function so that the test passes. The test is right and stays unchanged.")
    if not permitted(path, [path]) or explicit_only(path):
        raise ValueError(f"PATH_NEEDS_A_PERSON {path}")
    excerpt((root / path).read_text(encoding="utf-8"), [focus])   # the model must be able to read what it changes
    regression = [m for m in record.get("regression", []) if re.fullmatch(r"tests\.test_\w+", m)]
    return {"id": "F-" + hashlib.sha256(json.dumps(identity(record), sort_keys=True).encode()).hexdigest()[:8],
            "title": title, "goal": goal, "allowed_paths": [path], "focus": {path: [focus]}, "acceptance_test": test,
            "acceptance": command, "regression": regression, "importance": 3,
            "importance_reason": "derived by the repository from its own failed run; an unnamed failure costs a manual investigation",
            "signal": record["workflow"], "derived": dict(record)}


def derive(root: Path, records: list[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Replay every record on main. Only what is red there, in the recorded way, becomes a task."""
    tasks, rest = {}, []
    for record in records:
        subject = (record.get("crash") or {}).get("module") or (record.get("red_test") or {}).get("test", "")
        try:
            task = build(root, record)
        except (ValueError, KeyError, TypeError, OSError, SyntaxError, ProposalHold) as exc:
            rest.append({"subject": subject, "result": f"NOT_DERIVABLE {str(exc)[:160]}"})
            continue
        green, output = acceptance(root, task["acceptance"])
        if green:
            rest.append({"subject": subject, "result": "FIXED_ON_MAIN"})
        elif "crash" in record and "ESCAPED" not in output:
            rest.append({"subject": subject, "result": output.strip()[-200:] or "NOT_REPLAYABLE"})
        else:
            described = {}
            if "crash" in record:
                known, answer = acceptance(root, [*task["acceptance"], "--describe"])
                described = {"reachable": json.loads(answer.strip().splitlines()[-1])["reachable"]} if known else {}
            tasks[task["id"]] = build(root, {**record, **described, "regression": related_tests(root, task["allowed_paths"][0])})
    return list(tasks.values()), rest
