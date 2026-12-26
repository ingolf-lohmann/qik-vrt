#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Read-only mirror for humans: in which order QIK-VRT works, and how that order moved.

It selects nothing itself. Tasks come from the executor's own projection, the merge
order from the state of the integration queue, the past from the commit histories of
both state refs and of main. It writes one HTML file and never a ref, a branch, a
status or a run.

    GITHUB_REPOSITORY=ingolf-lohmann/qik-vrt \\
      python3 -B tools/qikvrt_sequence_mirror.py --html reihenfolge.html
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import qikvrt_integration_queue as queue  # noqa: E402
from tools import qikvrt_megast_executor as executor  # noqa: E402

SCHEMA = "qikvrt_sequence_mirror_v1"
TEMPLATE = ROOT / "docs/monitor/sequence-view.html"
SLOT = '<script type="application/json" id="sequence">null</script>'
PR_IN_SUBJECT = re.compile(r"^Merge pull request #(\d+) |\(#(\d+)\)$")


def merged_number(subject: str) -> int | None:
    """The pull request a first-parent commit of main names itself, else None."""
    found = PR_IN_SUBJECT.search(subject)
    return int(found.group(1) or found.group(2)) if found else None


def executor_events(states: Sequence[tuple[str, Mapping[str, Any]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Runs and events from the successive states of the control ref, oldest first."""
    runs: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for index, (at, state) in enumerate(states):
        if state["phase"] == "CLAIMED":
            items, following = sorted(state["unit"]["items"]), states[index + 1] if index + 1 < len(states) else None
            runs.append({"epoch": state["epoch"], "items": items, "from": at, "to": following and following[0],
                         "interrupted": bool(following and following[1]["phase"] == "CLAIMED")})
            events.append({"at": at, "kind": "claim", "epoch": state["epoch"], "items": items,
                           "resumes": state["unit"].get("recovered_from_epoch")})
        elif index and states[index - 1][1]["phase"] == "CLAIMED":
            receipts = state["receipts"]
            results = {k: receipts[k]["state"] for k in sorted(states[index - 1][1]["unit"]["items"])
                       if k in receipts and receipts[k].get("epoch") == state["epoch"]}
            events.append({"at": at, "kind": "release", "epoch": state["epoch"], "results": results})
    return runs, events


def queue_events(states: Sequence[tuple[str, Mapping[str, Any]]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Stretches per pull request (waiting, seat) and events from successive queue states."""
    stretches: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    current: dict[int, dict[str, Any]] = {}
    for index, (at, state) in enumerate(states):
        places = {entry["pr"]: "waiting" for entry in state["queue"]}
        if state["lease"]:
            places[state["lease"]["pr"]] = "seat"
        for pr in sorted(set(current) | set(places)):
            before, now = current.get(pr), places.get(pr)
            if before and before["place"] == now:
                continue
            if before:
                before["to"] = at
                del current[pr]
            if now:
                current[pr] = {"pr": pr, "place": now, "from": at, "to": None}
                stretches.append(current[pr])
            if index:    # the first state read is a starting point, not a change
                events.append({"at": at, "kind": {"waiting": "queued", "seat": "admitted", None: "left"}[now], "pr": pr})
    return stretches, events


def held_seat(stretches: Sequence[Mapping[str, Any]], pr: int | None, at: str, begin: str | None) -> bool | None:
    """Whether `pr` held the integration seat when it was merged; None where the queue does not say."""
    if pr is None or begin is None or at < begin:
        return None
    late = executor.iso(executor.parse_time(at) - dt.timedelta(minutes=2))    # clocks of two writers
    early = executor.iso(executor.parse_time(at) + dt.timedelta(minutes=2))
    return any(s["pr"] == pr and s["place"] == "seat" and s["from"] <= early
               and (s["to"] is None or s["to"] >= late) for s in stretches)


def compose(projection: Mapping[str, Any], queue_commit: str | None, queue_state: Mapping[str, Any],
            main_head: str, open_prs: Mapping[int, str], titles: Mapping[int, str],
            control_states: Sequence[tuple[str, Mapping[str, Any]]],
            queue_states: Sequence[tuple[str, Mapping[str, Any]]],
            merges: Sequence[tuple[str, int | None, str]], since: str, complete: bool) -> dict[str, Any]:
    """One document for the page. The order is taken over from its carriers, never computed here."""
    runs, ran = executor_events(control_states)
    stretches, moved = queue_events(queue_states)
    merged = [{"at": at, "kind": "merged", "pr": pr, "subject": subject,
               "seat": held_seat(stretches, pr, at, queue_states[0][0] if queue_states else None)}
              for at, pr, subject in merges]
    events = sorted((e for e in ran + moved + merged if e["at"] >= since), key=lambda e: e["at"])
    waiting = [entry["pr"] for entry in queue_state["queue"]]
    lease = queue_state["lease"]
    named = {str(pr): title for pr, title in {**titles, **open_prs}.items()}
    placed = set(waiting) | ({lease["pr"]} if lease else set())
    return {"schema": SCHEMA, "observed_at": projection["observed_at"], "main": main_head, "since": since,
            "history_complete": complete, "projection": dict(projection),
            "integration": {"commit": queue_commit, "epoch": queue_state["epoch"],
                            "seat": lease and {k: lease[k] for k in ("pr", "granted_at", "expires_at")},
                            "waiting": waiting, "open": len(open_prs),
                            "not_queued": len(set(open_prs) - placed)},
            "titles": named, "runs": [r for r in runs if r["to"] is None or r["to"] >= since],
            "stretches": [s for s in stretches if s["to"] is None or s["to"] >= since], "events": events,
            "authority": False, "scheduler": False, "grants_execution": False}


def render(seen: Mapping[str, Any], template: str | None = None) -> str:
    page = TEMPLATE.read_text(encoding="utf-8") if template is None else template
    if page.count(SLOT) != 1:
        raise executor.Hold("VIEW_TEMPLATE_INVALID")
    data = json.dumps(seen, ensure_ascii=False, sort_keys=True).replace("<", "\\u003c")
    return page.replace(SLOT, SLOT.replace("null", data))


# --------------------------------------------------------------------------------------- reading

def git(*arguments: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *arguments], check=True, capture_output=True,
                          text=True, timeout=300).stdout


def fetched(ref: str) -> str:
    git("fetch", "-q", "origin", ref)
    return git("rev-parse", "FETCH_HEAD").strip()


def utc(value: str) -> str:
    return executor.iso(dt.datetime.fromisoformat(value.replace("Z", "+00:00")))


def history(tip: str, since: str, *options: str) -> list[tuple[str, str, str]]:
    """(commit, time, message) oldest first: everything since `since` and one state before it."""
    rows = [record.split("\x1f", 2) for record in git("log", "--first-parent", *options,
            "--format=%H%x1f%cI%x1f%B%x1e", tip).split("\x1e") if record.strip()]
    out: list[tuple[str, str, str]] = []
    for commit, at, message in rows:
        out.append((commit.strip(), utc(at), message.strip()))
        if out[-1][1] < since:
            break
    return out[::-1]


def pages(api: Any, path: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for page in range(1, 31):
        batch = api.call("GET", f"{path}&per_page=100&page={page}")
        rows += batch
        if len(batch) < 100:
            return rows
    raise executor.Hold("OPEN_PULL_REQUESTS_TRUNCATED")


def observe(repository: str, hours: int) -> dict[str, Any]:
    now = executor.now_utc()
    since = executor.iso(now - dt.timedelta(hours=hours))
    api = queue.GhApi(repository)
    main_head = fetched("refs/heads/main")
    if git("rev-parse", "HEAD:docs/QIKVRT_BACKLOG.json") != git("rev-parse", f"{main_head}:docs/QIKVRT_BACKLOG.json"):
        raise executor.Hold("CHECKOUT_BACKLOG_IS_NOT_CURRENT_MAIN")
    control = fetched(executor.CONTROL_REF)
    state = json.loads(git("show", f"{control}:state.json"))
    projection = executor.projection(executor.all_items(ROOT), executor.valid_state(state), control, main_head, now)
    queue_commit = fetched(f"refs/{queue.REF}")
    queue_log = history(queue_commit, since)
    queue_states = [(at, json.loads(message)) for _, at, message in queue_log]
    control_log = history(control, since)
    control_states = [(at, json.loads(git("show", f"{commit}:state.json"))) for commit, at, _ in control_log]
    main_log = history(main_head, since)
    merges = [(at, merged_number(message.splitlines()[0]), message.splitlines()[0])
              for _, at, message in main_log if at >= since]
    cut = Path(git("rev-parse", "--path-format=absolute", "--git-path", "shallow").strip())
    cuts = set(cut.read_text(encoding="utf-8").split()) if cut.is_file() else set()
    # Too short only where a shallow copy ends inside the period, not where a history really begins.
    complete = all(log[0][1] < since or log[0][0] not in cuts for log in (main_log, control_log, queue_log))
    open_prs = {row["number"]: row["title"] for row in pages(api, "pulls?state=open")}
    titles = {pr: subject for _, pr, subject in merges if pr}
    for pr in sorted({e["pr"] for _, s in queue_states for e in s["queue"] + ([s["lease"]] if s["lease"] else [])}):
        if pr not in open_prs:
            titles[pr] = api.call("GET", f"pulls/{pr}")["title"]
    return compose(projection, queue_commit, queue_states[-1][1], main_head, open_prs, titles,
                   control_states, queue_states, merges, since, complete)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--html", type=Path, required=True, help="write the page for humans to this file")
    parser.add_argument("--hours", type=int, default=72, help="how far back the course of events reaches")
    args = parser.parse_args(argv)
    if not 1 <= args.hours <= 720:
        parser.error("--hours must be between 1 and 720")
    try:
        seen = observe(os.environ["GITHUB_REPOSITORY"], args.hours)
        args.html.write_text(render(seen), encoding="utf-8")
    except (executor.Hold, queue.ApiError, subprocess.CalledProcessError) as exc:
        print(json.dumps({"state": "HOLD", "reason": f"{type(exc).__name__}: {exc}"[:300]}), file=sys.stderr)
        return 1
    print(json.dumps({"schema": SCHEMA, "observed_at": seen["observed_at"], "main": seen["main"],
                      "events": len(seen["events"]), "history_complete": seen["history_complete"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
