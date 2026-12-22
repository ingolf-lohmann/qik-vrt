#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""DISPATCH -> RECEIVE -> VERIFY -> ACK -> CONTINUE for durable obligations of one work item.

Generalprobe QIKVRT_INTRINSIC_AUTONOMY_ACCEPTANCE_20261222_V1 (#765 7948667633),
revised for QIKVRT_GENERAL_REHEARSAL_PREMERGE_REVIEW_20261222_V1 (#765 7949193508).

Eligibility
    The comment contains the line ``QIKVRT_DISPATCH: claude`` and its GitHub
    ``author_association`` is OWNER, MEMBER or COLLABORATOR (on this personal
    repository every collaborator has push access). Bots never qualify.

Finding (1) - intent before effect, reconcile, bounded retry
    A dispatch INTENT {key, body, head, tree, attempt, intended_at} is CAS-pushed
    into the durable checkpoint BEFORE the repository_dispatch POST. The key
    sha256(issue|id|body|head|tree) is the stable identity of the obligation at
    that trusted main state. Every later pass reconciles: a verified run ->
    ACK; a failed/stale run, or no run receipt after RETRY_AFTER -> re-dispatch
    with attempt+1 (a new HEAD gives a new key); at MAX_ATTEMPTS a typed HOLD.
    Duplicate runs for one key are harmless: the receiver answers a key once.

Finding (2) - RECEIVE binds payload to HEAD, TREE, durable intent, work item.

Finding (3)/(5) - VERIFY
    * run receipt: first line ``QIKVRT_DISPATCH_RUN_V1`` by github-actions[bot],
      exact lines key / run_id / run_attempt;
    * the run (API): claude.yml, event repository_dispatch, conclusion success,
      head_sha == intent HEAD, run_attempt == receipt, triggering actor
      github-actions[bot], created after the intent;
    * effect predicate declared by the obligation (``QIKVRT_EXPECT: answer``
      default, or ``commit``): exactly one ``QIKVRT_DISPATCH_ANSWER_V1`` comment
      by github-actions[bot] carrying the exact key and the SAME run id and
      attempt; for ``commit`` additionally branch ``qikvrt/obligation/<key16>``
      whose head commit has the intent HEAD as only parent and exact key and
      run_id lines;
    * the evidence RECORD itself is stored in the checkpoint with the ACK
      (one CAS-push); its SHA-256 is the ack's evidence digest.

Finding (4) - the model runs in a read-only job; a deterministic publisher job
    (``publish``) posts the answer, pushes only the obligation branch and writes
    the run receipt last.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_watchdog_checkpoint_ref as store  # noqa: E402
from tools import qikvrt_watchdog_readback as rb  # noqa: E402

DISPATCH_LINE = re.compile(r"(?m)^QIKVRT_DISPATCH: claude\s*$")
EXPECT_LINE = re.compile(r"(?m)^QIKVRT_EXPECT: (answer|commit)\s*$")
RUN_MARKER = "QIKVRT_DISPATCH_RUN_V1"
ANSWER_MARKER = "QIKVRT_DISPATCH_ANSWER_V1"
KEY_LINE = "QIKVRT_DISPATCH_KEY: "
BOT = "github-actions[bot]"
TRUSTED_ASSOCIATIONS = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})
CLAUDE_WORKFLOW = ".github/workflows/claude.yml"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
HEX40 = re.compile(r"^[0-9a-f]{40}$")
RETRY_AFTER = timedelta(minutes=45)
MAX_ATTEMPTS = 3
MAX_ANSWER_BYTES = 60_000
MAX_PATCH_BYTES = 1_000_000


class CycleHold(RuntimeError):
    """Typed, non-terminal stop for one obligation or the whole pass."""


def idempotency_key(issue: int, identifier: int, body_sha256: str, head: str, tree: str) -> str:
    if not (HEX64.fullmatch(body_sha256) and HEX40.fullmatch(head) and HEX40.fullmatch(tree)):
        raise CycleHold("KEY_INPUT_INVALID")
    return rb._sha256(f"{issue}|{identifier}|{body_sha256}|{head}|{tree}".encode("ascii"))


def load_bodies(api: store.Api, repository: str, issue: int, max_pages: int = rb.MAX_PAGES) -> dict[int, dict[str, Any]]:
    """All comment bodies of the work item, read in full for this pass."""
    bodies: dict[int, dict[str, Any]] = {}
    for page in range(1, max_pages + 1):
        try:
            entries = api.call("GET", f"issues/{issue}/comments?per_page={rb.PAGE_SIZE}&page={page}")
        except store.ApiError:
            raise CycleHold("COMMENT_LIST_UNREADABLE") from None
        if not isinstance(entries, list) or len(entries) > rb.PAGE_SIZE:
            raise CycleHold("COMMENT_PAGE_INVALID")
        for entry in entries:
            rb._validate_comment(entry, repository, issue)
            if entry["id"] in bodies:
                raise CycleHold("COMMENT_DUPLICATED_ACROSS_PAGES")
            bodies[entry["id"]] = entry
        if len(entries) < rb.PAGE_SIZE:
            return bodies
    raise CycleHold("COMMENT_LIST_BUDGET_EXCEEDED")


def _body_sha(entry: Mapping[str, Any]) -> str:
    return rb._sha256(entry["body"].encode("utf-8"))


def _lines(body: str) -> list[str]:
    return [line.rstrip() for line in body.split("\n")]


def eligible(entry: Mapping[str, Any]) -> bool:
    login = entry["user"]["login"]
    return (bool(DISPATCH_LINE.search(entry["body"])) and not login.endswith("[bot]")
            and entry.get("author_association") in TRUSTED_ASSOCIATIONS)


def expected_effect(entry: Mapping[str, Any]) -> str:
    match = EXPECT_LINE.search(entry["body"])
    return match.group(1) if match else "answer"


def _field(lines: list[str], name: str) -> str | None:
    values = [line[len(name) + 2:] for line in lines if line.startswith(name + ": ")]
    return values[0] if len(values) == 1 else None


def _bot_documents(bodies: Mapping[int, Mapping[str, Any]], marker: str, key: str) -> list[dict[str, Any]]:
    """Bot comments whose FIRST line is the marker and that carry the exact key line."""
    found = []
    for identifier, entry in sorted(bodies.items()):
        lines = _lines(entry["body"])
        if entry["user"]["login"] != BOT or not lines or lines[0] != marker or f"{KEY_LINE}{key}" not in lines:
            continue
        run_id, attempt = _field(lines, "run_id"), _field(lines, "run_attempt")
        if not (run_id and run_id.isdigit() and attempt and attempt.isdigit()):
            continue
        found.append({"id": identifier, "run_id": int(run_id), "run_attempt": int(attempt),
                      "created_at": entry["created_at"], "body_sha256": _body_sha(entry)})
    return found


def _run_qualifies(run: Mapping[str, Any], record: Mapping[str, Any], receipt: Mapping[str, Any]) -> bool:
    try:
        created = rb._time(run.get("created_at"), "run_created_at")
    except rb.ReadbackHold:
        return False
    return (run.get("path") == CLAUDE_WORKFLOW and run.get("event") == "repository_dispatch"
            and run.get("status") == "completed" and run.get("conclusion") == "success"
            and run.get("head_sha") == record["head"] and run.get("run_attempt") == receipt["run_attempt"]
            and (run.get("triggering_actor") or {}).get("login") == BOT
            and created >= rb._time(record["intended_at"], "intended_at"))


def _commit_effect(api: store.Api, key: str, record: Mapping[str, Any], receipt: Mapping[str, Any]) -> Any:
    branch = f"qikvrt/obligation/{key[:16]}"
    try:
        ref = api.call("GET", f"git/ref/heads/{branch}")
        commit_sha = store._sha((ref.get("object") or {}).get("sha"))
        commit = api.call("GET", f"git/commits/{commit_sha}")
    except store.ApiError:
        return "EFFECT_COMMIT_MISSING"
    lines = _lines(str(commit.get("message", "")))
    parents = [p.get("sha") for p in commit.get("parents", [])]
    if (parents != [record["head"]] or f"{KEY_LINE}{key}" not in lines
            or f"run_id: {receipt['run_id']}" not in lines):
        return "EFFECT_COMMIT_NOT_BOUND"
    return {"kind": "commit", "branch": branch, "commit": commit_sha,
            "tree": store._sha((commit.get("tree") or {}).get("sha"))}


def assess(api: store.Api, *, issue: int, identifier: int, record: Mapping[str, Any],
           obligation: Mapping[str, Any], bodies: Mapping[int, Mapping[str, Any]],
           now: datetime) -> dict[str, Any]:
    """VERIFIED (with evidence), RETRY (with reason) or WAIT for one dispatched obligation."""
    key = record["key"]
    failures = []
    answers_all = _bot_documents(bodies, ANSWER_MARKER, key)
    for receipt in _bot_documents(bodies, RUN_MARKER, key):
        try:
            run = api.call("GET", f"actions/runs/{receipt['run_id']}")
        except store.ApiError:
            failures.append("RUN_UNREADABLE")
            continue
        if not _run_qualifies(run, record, receipt):
            failures.append("RUN_NOT_BOUND_OR_NOT_SUCCESSFUL")
            continue
        answers = [a for a in answers_all if (a["run_id"], a["run_attempt"]) == (receipt["run_id"], receipt["run_attempt"])]
        if len(answers) != 1:
            failures.append("ANSWER_MISSING_OR_AMBIGUOUS")
            continue
        effects = [{"kind": "answer", "id": answers[0]["id"], "body_sha256": answers[0]["body_sha256"]}]
        if expected_effect(obligation) == "commit":
            commit_effect = _commit_effect(api, key, record, receipt)
            if isinstance(commit_effect, str):
                failures.append(commit_effect)
                continue
            effects.append(commit_effect)
        evidence = {"schema": "qikvrt_dispatch_effect_evidence_v2", "issue": issue, "obligation": identifier,
                    "obligation_body_sha256": record["body_sha256"], "expected_effect": expected_effect(obligation),
                    "key": key, "attempt": record["attempt"], "head": record["head"], "tree": record["tree"],
                    "intended_at": record["intended_at"],
                    "run": {"id": receipt["run_id"], "attempt": receipt["run_attempt"], "path": run["path"],
                            "event": run["event"], "conclusion": run["conclusion"], "head_sha": run["head_sha"],
                            "created_at": run["created_at"], "triggering_actor": BOT},
                    "run_receipt": {"id": receipt["id"], "body_sha256": receipt["body_sha256"]},
                    "effects": effects}
        return {"state": "VERIFIED", "evidence": evidence, "evidence_sha256": rb._sha256(rb._canonical(evidence))}
    if failures:
        return {"state": "RETRY", "reason": failures[-1]}
    if now - rb._time(record["intended_at"], "intended_at") >= RETRY_AFTER:
        return {"state": "RETRY", "reason": "NO_RUN_RECEIPT_IN_TIME"}
    return {"state": "WAIT", "reason": "AWAITING_RUN"}


def plan(api: store.Api, *, issue: int, checkpoint: Mapping[str, Any], bodies: Mapping[int, Mapping[str, Any]],
         head: str, tree: str, now: datetime, max_dispatches: int = 1) -> dict[str, Any]:
    """Decision step on a loaded checkpoint: acks, new intents, holds, successor."""
    verified, holds, retry = [], {}, set()
    for key_id, record in sorted(checkpoint["dispatched"].items(), key=lambda item: int(item[0])):
        if checkpoint["pending"].get(key_id) != record["body_sha256"]:
            continue
        obligation = bodies.get(int(key_id))
        if obligation is None or _body_sha(obligation) != record["body_sha256"]:
            holds[key_id] = "OBLIGATION_NOT_FOUND_OR_CHANGED"
            continue
        outcome = assess(api, issue=issue, identifier=int(key_id), record=record, obligation=obligation,
                         bodies=bodies, now=now)
        if outcome["state"] == "VERIFIED":
            verified.append({"id": int(key_id), "body_sha256": record["body_sha256"], **outcome})
        elif outcome["state"] == "RETRY" and record["attempt"] < MAX_ATTEMPTS:
            retry.add(key_id)
            holds[key_id] = outcome["reason"]
        elif outcome["state"] == "RETRY":
            holds[key_id] = "DISPATCH_ATTEMPTS_EXHAUSTED:" + outcome["reason"]
        else:
            holds[key_id] = outcome["reason"]
    acked_now = {str(v["id"]) for v in verified}
    candidates = []
    for key_id, digest in sorted(checkpoint["pending"].items(), key=lambda item: int(item[0])):
        entry = bodies.get(int(key_id))
        if key_id in acked_now or entry is None or _body_sha(entry) != digest or not eligible(entry):
            continue
        previous = checkpoint["dispatched"].get(key_id)
        if previous is None or previous["body_sha256"] != digest:
            candidates.append((key_id, digest, 1))
        elif key_id in retry:
            candidates.append((key_id, digest, previous["attempt"] + 1))
    intents = [{"id": int(key_id), "record": {
        "key": idempotency_key(issue, int(key_id), digest, head, tree), "body_sha256": digest,
        "head": head, "tree": tree, "attempt": attempt, "intended_at": rb._iso(now)}}
        for key_id, digest, attempt in candidates[:max_dispatches]]
    successor = int(candidates[max_dispatches][0]) if len(candidates) > max_dispatches else None
    return {"verified": verified, "intents": intents, "holds": holds, "successor": successor}


def cycle(api: store.Api, *, repository: str, issue: int, local: Path, head: str, tree: str,
          now: datetime, max_dispatches: int = 1) -> dict[str, Any]:
    """Reconcile, ACK with stored evidence and intent in ONE CAS-push; only then dispatch."""
    pulled = store.pull(api, repository=repository, issue=issue, local=local)
    if not pulled["present"]:
        raise CycleHold("CHECKPOINT_ABSENT")
    bodies = load_bodies(api, repository, issue)
    with rb.checkpoint_lock(local):
        checkpoint = rb.load_checkpoint(local, repository, issue)
        decision = plan(api, issue=issue, checkpoint=checkpoint, bodies=bodies, head=head, tree=tree,
                        now=now, max_dispatches=max_dispatches)
        for item in decision["verified"]:
            key = str(item["id"])
            del checkpoint["pending"][key]
            checkpoint["acked"][key] = {"body_sha256": item["body_sha256"], "evidence_sha256": item["evidence_sha256"]}
            checkpoint["evidence"][key] = item["evidence"]
        for intent in decision["intents"]:
            checkpoint["dispatched"][str(intent["id"])] = intent["record"]
        rb.save_checkpoint(local, rb.validate_checkpoint(checkpoint, repository, issue))
    persisted = store.push(api, repository=repository, issue=issue, local=local, expected=pulled["commit"])
    dispatched, holds = [], dict(decision["holds"])
    for intent in decision["intents"]:
        record = intent["record"]
        try:
            api.call("POST", "dispatches", {"event_type": "claude", "client_payload": {
                "issue": issue, "obligation": intent["id"], "body_sha256": record["body_sha256"],
                "head": record["head"], "tree": record["tree"], "key": record["key"]}})
            dispatched.append({"id": intent["id"], "key": record["key"], "attempt": record["attempt"]})
        except store.ApiError:
            holds[str(intent["id"])] = "DISPATCH_NOT_CONFIRMED_INTENT_DURABLE"
    return {"schema": "qikvrt_autonomy_cycle_receipt_v2", "state": "CYCLE_PERSISTED", "observed_at": rb._iso(now),
            "commit": persisted["commit"], "head": head, "tree": tree,
            "verified": [{"id": v["id"], "evidence_sha256": v["evidence_sha256"]} for v in decision["verified"]],
            "dispatched": dispatched, "holds": holds, "successor": decision["successor"], "effect_ack_done": False}


def receive(api: store.Api, *, repository: str, payload: Any, main_head: str, main_tree: str,
            work_item: int) -> dict[str, Any]:
    """Receiver-side admission in the read-only job: the payload is only a pointer."""
    fields = {"issue", "obligation", "body_sha256", "head", "tree", "key"}
    if not isinstance(payload, Mapping) or set(payload) != fields:
        raise CycleHold("PAYLOAD_FIELDS_INVALID")
    issue, identifier = payload["issue"], payload["obligation"]
    if type(issue) is not int or type(identifier) is not int or identifier <= 0:
        raise CycleHold("PAYLOAD_IDS_INVALID")
    if issue != work_item:
        raise CycleHold("PAYLOAD_NOT_TRUSTED_WORK_ITEM")
    key = idempotency_key(issue, identifier, str(payload["body_sha256"]), str(payload["head"]), str(payload["tree"]))
    if key != payload["key"]:
        raise CycleHold("PAYLOAD_KEY_MISMATCH")
    if payload["head"] != main_head or payload["tree"] != main_tree:
        raise CycleHold("PAYLOAD_NOT_CURRENT_MAIN_HEAD_AND_TREE")
    _, checkpoint = store.read_checkpoint(api, repository=repository, issue=issue)
    record = (checkpoint or {}).get("dispatched", {}).get(str(identifier))
    if record is None or record["key"] != key or checkpoint["pending"].get(str(identifier)) != payload["body_sha256"]:
        raise CycleHold("NO_DURABLE_INTENT_FOR_KEY")
    bodies = load_bodies(api, repository, issue)
    entry = bodies.get(identifier)
    if entry is None or _body_sha(entry) != payload["body_sha256"]:
        raise CycleHold("OBLIGATION_NOT_FOUND_OR_CHANGED")
    if not eligible(entry):
        raise CycleHold("OBLIGATION_NOT_ELIGIBLE")
    if _bot_documents(bodies, RUN_MARKER, key):
        return {"state": "ALREADY_ANSWERED", "key": key}
    effect = expected_effect(entry)
    prompt = (
        f"Du bist der Claude-Knoten von QIK-VRT, nativ aus dem Workflow aufgerufen (keine Chat-Sitzung). "
        f"Bearbeite ausschliesslich die Verpflichtung in Kommentar {identifier} von Issue #{issue} "
        f"(Body-SHA-256 {payload['body_sha256']}, main HEAD {payload['head']}, TREE {payload['tree']}). "
        f"Du hast nur Leserechte; schreibe nichts nach GitHub. Schreibe deine Antwort als Markdown in die Datei "
        f"qikvrt-dispatch/answer.md im Arbeitsverzeichnis (hoechstens {MAX_ANSWER_BYTES} Bytes): was du "
        f"tatsaechlich ausgefuehrt und geprueft hast, ohne Behauptungen darueber hinaus. "
        + ("Die erwartete Wirkung ist eine Codeaenderung: lege sie zusaetzlich als Ergebnis von "
           "'git diff --binary' gegen den ausgecheckten HEAD in qikvrt-dispatch/effect.patch ab "
           f"(hoechstens {MAX_PATCH_BYTES} Bytes). " if effect == "commit" else
           "Die erwartete Wirkung ist eine Antwort; aendere keine Dateien ausser qikvrt-dispatch/answer.md. ")
    )
    return {"state": "ACCEPTED", "key": key, "issue": issue, "obligation": identifier, "effect": effect,
            "head": payload["head"], "prompt": prompt}


def publish(api: store.Api, *, repository: str, issue: int, key: str, run_id: int, run_attempt: int,
            head: str, effect: str, answer_path: Path, patch_path: Path, workdir: Path, token: str) -> dict[str, Any]:
    """Deterministic, scoped publisher: answer comment, optional obligation branch, run receipt LAST."""
    if not HEX64.fullmatch(key) or not HEX40.fullmatch(head) or effect not in {"answer", "commit"}:
        raise CycleHold("PUBLISH_INPUT_INVALID")
    if not answer_path.is_file() or not 0 < answer_path.stat().st_size <= MAX_ANSWER_BYTES:
        raise CycleHold("ANSWER_MISSING_OR_OVERSIZE")
    if effect == "commit" and (not patch_path.is_file() or not 0 < patch_path.stat().st_size <= MAX_PATCH_BYTES):
        raise CycleHold("PATCH_MISSING_OR_OVERSIZE")
    answer = answer_path.read_text(encoding="utf-8")
    bound = f"{KEY_LINE}{key}\nrun_id: {run_id}\nrun_attempt: {run_attempt}\nhead: {head}\n"
    result: dict[str, Any] = {}
    if effect == "commit":
        branch = f"qikvrt/obligation/{key[:16]}"
        git = ["git", "-C", str(workdir)]
        subprocess.run(git + ["checkout", "-q", "--detach", head], check=True)
        subprocess.run(git + ["apply", "--index", str(patch_path)], check=True)
        subprocess.run(git + ["-c", "user.name=github-actions[bot]",
                              "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                              "commit", "-q", "-m", f"qikvrt obligation effect\n\n{KEY_LINE}{key}\nrun_id: {run_id}\n"],
                       check=True)
        url = f"https://x-access-token:{token}@github.com/{repository}.git"
        subprocess.run(git + ["push", "-q", url, f"HEAD:refs/heads/{branch}"], check=True)
        result["branch"] = branch
    answered = api.call("POST", f"issues/{issue}/comments", {"body": (
        f"{ANSWER_MARKER}\n\nMaschinelle Antwort des nativ aufgerufenen Claude-Knotens (claude.yml, "
        f"repository_dispatch), veröffentlicht durch den deterministischen Publisher. Keine persönliche "
        f"Erklärung, keine Writer-Zulassung, kein EFFECT_ACK.\n\n{bound}\n---\n\n{answer}")})
    result["answer_comment"] = (answered or {}).get("id")
    posted = api.call("POST", f"issues/{issue}/comments", {"body": (
        f"{RUN_MARKER}\n\nMaschineller Laufbeleg (claude.yml, repository_dispatch). Keine persönliche "
        f"Erklärung, keine Writer-Zulassung, kein EFFECT_ACK.\n\n{bound}")})
    result["run_receipt_comment"] = (posted or {}).get("id")
    return {"state": "PUBLISHED", **result}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("cycle")
    run.add_argument("--repository", required=True)
    run.add_argument("--issue", type=int, required=True)
    run.add_argument("--local", type=Path, required=True)
    run.add_argument("--head", required=True)
    run.add_argument("--tree", required=True)
    accept = commands.add_parser("receive")
    accept.add_argument("--repository", required=True)
    accept.add_argument("--payload-file", type=Path, required=True)
    accept.add_argument("--main-head", required=True)
    accept.add_argument("--main-tree", required=True)
    accept.add_argument("--work-item", type=int, required=True)
    pub = commands.add_parser("publish")
    pub.add_argument("--repository", required=True)
    pub.add_argument("--issue", type=int, required=True)
    pub.add_argument("--key", required=True)
    pub.add_argument("--run-id", type=int, required=True)
    pub.add_argument("--run-attempt", type=int, required=True)
    pub.add_argument("--head", required=True)
    pub.add_argument("--effect", required=True)
    pub.add_argument("--answer", type=Path, required=True)
    pub.add_argument("--patch", type=Path, required=True)
    pub.add_argument("--workdir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        api = store.GhApi(args.repository)
        now = datetime.now(timezone.utc)
        if args.command == "cycle":
            result = cycle(api, repository=args.repository, issue=args.issue, local=args.local,
                           head=store._sha(args.head), tree=store._sha(args.tree), now=now)
        elif args.command == "receive":
            result = receive(api, repository=args.repository, payload=json.loads(args.payload_file.read_bytes()),
                             main_head=store._sha(args.main_head), main_tree=store._sha(args.main_tree),
                             work_item=args.work_item)
        else:
            result = publish(api, repository=args.repository, issue=args.issue, key=args.key, run_id=args.run_id,
                             run_attempt=args.run_attempt, head=store._sha(args.head), effect=args.effect,
                             answer_path=args.answer, patch_path=args.patch, workdir=args.workdir,
                             token=os.environ.get("GH_TOKEN", ""))
    except (CycleHold, store.RefStoreHold, rb.ReadbackHold, store.ApiError, ValueError,
            subprocess.CalledProcessError) as exc:
        result = {"state": "HOLD", "reason": f"{type(exc).__name__}:{str(exc)[:200]}", "effect_ack_done": False}
    sys.stdout.write(json.dumps(result, sort_keys=True, separators=(",", ":")) + "\n")
    return 0 if result["state"] != "HOLD" else rb.HOLD_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
