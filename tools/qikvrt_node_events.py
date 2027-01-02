#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""What did which node write into the repository since when: asked of the refs, not of the memory.

Owner, 2 January 2027, 16:49 CET: a node must not struggle to find what another node wrote minutes
before; that is an eventing problem: which node signals what to which nodes, and why.

In a git repository the event is the ref. A write exists for other nodes exactly when a ref of the
Authority points to it; chat, a workspace behind a login and objects without a ref are not events.
So the receiving node does not search by guessed words. It asks one question of all refs:

    python3 -B tools/qikvrt_node_events.py since --minutes 60            every ref moved in the last hour
    python3 -B tools/qikvrt_node_events.py since --minutes 60 --node codex --terms Lean Muster
    python3 -B tools/qikvrt_node_events.py since --minutes 60 --receipt FILE   the answer as a record

Answer: the events with locator (ref, commit, node, paths), or NO_REPOSITORY_EVENT. With
policy/NODE_EVENT_SIGNAL_V1.json the second answer is the acknowledgement the writer gets back:
EFFECT_NACK, NO_EFFECT_CHECKABLE_RECEPTION. Nothing is assumed about where else the work may lie.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
POLICY = pathlib.Path("policy/NODE_EVENT_SIGNAL_V1.json")
MIRROR = "refs/qikvrt-node-events"
REFSPECS = ("+refs/heads/*:%s/heads/*", "+refs/pull/*/head:%s/pull/*", "+refs/qikvrt/*:%s/qikvrt/*",
            "+refs/tags/*:%s/tags/*", "+refs/notes/*:%s/notes/*")
GENERATED = {"REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt"}
LICENSE = {"classification": "json_non_source", "copyright": "Copyright 2027 Ingolf Lohmann",
           "license": "CC-BY-NC-ND-4.0", "license_text_ref": "LICENSES/CC-BY-NC-ND-4.0.txt",
           "rights_holder": "Ingolf Lohmann"}


def git(root: pathlib.Path, *arguments: str) -> str:
    done = subprocess.run(["git", *arguments], cwd=root, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(arguments[:3])}: {done.stderr.strip()[:300]}")
    return done.stdout


def node_of(ref: str, author: str, rules: list[dict]) -> str:
    """The node a ref belongs to: by its namespace first, by the author of its tip second."""
    for rule in rules:
        if any(re.search(pattern, ref) for pattern in rule.get("ref_patterns", [])):
            return rule["node"]
    for rule in rules:
        if any(re.search(pattern, author, re.I) for pattern in rule.get("author_patterns", [])):
            return rule["node"]
    return "UNKNOWN"


def sync(root: pathlib.Path, remote: str = "origin") -> int:
    """Bring every ref namespace of the Authority here. Returns the number of refs the remote lists."""
    git(root, "fetch", "--quiet", "--prune", remote, *[spec % MIRROR for spec in REFSPECS])
    return len(git(root, "ls-remote", remote).splitlines())


def events(root: pathlib.Path, since: dt.datetime, prefix: str, base: str, rules: list[dict]) -> list[dict]:
    listed = git(root, "for-each-ref", "--sort=-creatordate",
                 "--format=%(creatordate:iso-strict)%09%(objectname)%09%(refname)%09%(authorname)%09%(subject)",
                 prefix)
    found, seen = [], {}
    for line in listed.splitlines():
        when, commit, ref, author, subject = (line.split("\t") + [""] * 5)[:5]
        if not when or dt.datetime.fromisoformat(when) < since:
            continue
        short = ref[len(prefix) + 1:] if ref.startswith(prefix + "/") else ref
        if commit in seen:
            seen[commit]["refs"].append(short)
            continue
        try:
            fork = git(root, "merge-base", base, commit).strip()
            paths = [p for p in git(root, "diff", "--name-only", "--no-renames", fork, commit).splitlines()
                     if p not in GENERATED]
        except RuntimeError:
            paths = []
        event = {"when": when, "node": node_of(short, author, rules), "refs": [short], "commit": commit,
                 "author": author, "subject": subject[:160], "paths": paths[:200], "paths_total": len(paths)}
        seen[commit] = event
        found.append(event)
    return found


def matching(root: pathlib.Path, found: list[dict], terms: list[str]) -> list[dict]:
    """Of the events, those whose changed files contain one of the terms, with the files that do."""
    pattern = "|".join(re.escape(term) for term in terms)
    hits = []
    for event in found:
        if not event["paths"]:
            continue
        done = subprocess.run(["git", "grep", "-l", "-i", "-E", pattern, event["commit"], "--", *event["paths"]],
                              cwd=root, capture_output=True, text=True)
        files = [line.split(":", 1)[1] for line in done.stdout.splitlines() if ":" in line]
        if files:
            hits.append({**event, "matching_paths": files})
    return hits


def answer(found: list[dict], node: str | None, terms: list[str], hits: list[dict] | None, since: dt.datetime,
           observed: dt.datetime, refs_listed: int | None, claim: str | None) -> dict:
    selected = [event for event in found if node in (None, event["node"])]
    relevant = hits if hits is not None else selected
    newest = {}
    for event in found:
        newest.setdefault(event["node"], event["when"])
    verdict = "REPOSITORY_EVENT_FOUND" if relevant else "NO_REPOSITORY_EVENT"
    record = {"_license": LICENSE, "schema": "qikvrt_node_event_readback_v1", "policy": POLICY.as_posix(),
              "observed_utc": observed.strftime("%Y-%m-%dT%H:%M:%SZ"), "since_utc": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
              "asked": {"node": node, "terms": terms, "claim": claim},
              "refs_listed_by_the_authority": refs_listed, "events_in_window": len(found),
              "newest_event_per_node": newest, "verdict": verdict,
              "events": [{k: v for k, v in event.items() if k != "paths"} | {"paths": event["paths"][:25]}
                         for event in relevant[:50]]}
    if verdict == "NO_REPOSITORY_EVENT":
        record["acknowledgement"] = {
            "state": "EFFECT_NACK", "reason": "NO_EFFECT_CHECKABLE_RECEPTION",
            "meaning": "No ref of the Authority moved in the window carries the claimed write. "
                       "The work is neither confirmed nor refuted; it is not an event for other nodes until a ref points to it.",
            "owed_by_the_writer": "a ref in the Authority and a report with locator: repository, ref, commit, path"}
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    since = commands.add_parser("since")
    since.add_argument("--minutes", type=int, required=True)
    since.add_argument("--node")
    since.add_argument("--terms", nargs="*", default=[])
    since.add_argument("--claim")
    since.add_argument("--receipt", type=pathlib.Path)
    since.add_argument("--no-fetch", action="store_true")
    ns = parser.parse_args(argv)
    rules = json.loads((ROOT / POLICY).read_text(encoding="utf-8"))["nodes"]
    listed = None if ns.no_fetch else sync(ROOT)
    now = dt.datetime.now(dt.timezone.utc)
    start = now - dt.timedelta(minutes=ns.minutes)
    found = events(ROOT, start, MIRROR, f"{MIRROR}/heads/main", rules)
    selected = [event for event in found if ns.node in (None, event["node"])]
    hits = matching(ROOT, selected, ns.terms) if ns.terms else None
    record = answer(found, ns.node, ns.terms, hits, start, now, listed, ns.claim)
    if ns.receipt:
        ns.receipt.parent.mkdir(parents=True, exist_ok=True)
        ns.receipt.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{record['verdict']}: {len(record['events'])} event(s); window {record['since_utc']} to {record['observed_utc']}; "
          f"{record['events_in_window']} moved ref tip(s) in all; refs listed: {listed}")
    for event in record["events"][:20]:
        print(f"  {event['when']} {event['node']:<10} {event['commit'][:9]} {event['refs'][0]} | {event['subject'][:70]}")
    return 0 if record["verdict"] == "REPOSITORY_EVENT_FOUND" else 3


if __name__ == "__main__":
    sys.exit(main())
