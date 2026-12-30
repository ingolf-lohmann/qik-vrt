#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The virtual Mega ST as an operative executor of repository obligations.

Four steps, one per job of .github/workflows/qikvrt_backlog_executor.yml:

claim    DISCOVERY of qualified images and ADMISSION of one owner. The control
         ref holds epoch, lease, unit and receipts; it moves only by an atomic
         updateRefs with exact predecessor. A crashed owner (lease expired or
         its run finished) is succeeded with a higher epoch: RECOVERY.
execute  ACTIVATION of the published OCI image and EXECUTION inside it. The
         decision per obligation is computed by MC68000 code under qemu-m68k
         (src/cloud_transputer/m68k_executor_admission.c). If an image cannot be
         activated, the next older qualified one is tried: SUCCESSION.
verify   Independent job on the native architecture: recomputes the decision,
         re-reads the image digest from the registry, observes the effect again
         and binds the result in an EAP protocol. Only this makes a receipt DONE.
release  PERSISTENCE of receipts and return of the lease, fenced by the epoch.

No host is needed: neither the IONOS VPS nor any other machine of the Owner.
Items needing a host, a production credential or a human gate are never
selected; the MC68000 decision refuses them a second time.
Handlers are the allowlisted read-only ones of tools/qikvrt_backlog_executor.py. One of them prepares
an effect; `release` makes it under the same lease (apply_effect), and only a later epoch that reads
it back publicly fulfils the obligation.

Liveness (Owner, 28.12.2026): Blocked(A), B independent of A and Ready(B) => B is executed. A fault, a hang,
a dying machine or an oversized result costs only its own obligation; finished results go on to verification;
a unit that ends without results parts, and a suspect runs alone after everything else that is ready. Shared
prerequisites (lease, fence, qualified image, catalogue) still stop all. Proof: tests/test_causal_blocker_isolation.py.

Progress (Owner, 28.12.2026, 11:50; replaces the widening retries of 26.12.): time is no reason to repeat an
obligation. An unfulfilled one runs again only if its premise has demonstrably changed: it was edited, the executing
mechanism is another one (only for what runs the repository's own programs), or a read-only probe finds another outcome. Events start a claim (a merge, a push, a
release, a message of the peer, the direct successor); no schedule does. Proof: tests/test_event_driven_continuation.py.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NamedTuple, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_backlog_executor as backlog  # noqa: E402

SCHEMA = "qikvrt_megast_executor_state_v1"
CONTROL_REF = "refs/qikvrt/megast-executor/control"
MESSAGE = "qikvrt megast executor state"
IMAGE_PATH = "ingolf-lohmann/qik-vrt/universal-terminal"
IMAGE = "ghcr.io/" + IMAGE_PATH
PUBLISH_WORKFLOW = "qikvrt_universal_terminal_image_publish.yml"
KERNEL = "src/cloud_transputer/m68k_executor_admission.c"
PROBE = "src/cloud_transputer/m68k_contract_probe.c"
POLICY = "policy/QIKVRT_CLOUD_TRANSPUTER_V1.json"
LEASE = dt.timedelta(minutes=75)          # exceeds the sum of the job timeouts (60)
MAX_IMAGES = 3
# GitHub refuses short bursts with 403/429 although quota is left (observed 24.12., run
# 51537329911: the lease was not returned). Waits widen; together they fit a job timeout.
PATIENCE = (5, 30, 60, 120, 240)
# The hourly quota can stay exhausted for the rest of its hour. The sentinel and a claim outwait it:
# an event is not repeated, so it must not be lost to a refusal (24.12.: a claim gave up after 455 s).
OUTWAIT = (5, 30, 60, 120, 240, 480, 900, 900, 900)
TRANSIENT = re.compile(r": (403|429|5[0-9][0-9]|AMBIGUOUS_TRANSPORT);")
MAX_DIRECT_SUCCESSORS = 3                 # afterwards the next event continues, never abandoned
ZERO = "0" * 40
SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
CFLAGS = ["-std=c90", "-pedantic-errors", "-Wall", "-Wextra", "-Werror", "-O2"]
ADMITTED = {"D0": 0, "D4": 1}


# Handlers that prepare a change outside this repository's control ref. Everything else only reads.
EFFECT_APPLIED = "EFFECT_APPLIED_AWAITING_READBACK"
EFFECT_MARGIN = dt.timedelta(minutes=10)  # an effect starts only while the lease outlives its job


# Causal blocker isolation (Owner, 28.12.2026): Blocked(A), B independent of A and ready => B is executed.
ITEM_LIMIT = 120        # seconds for one handler; a hanging one costs its own result only
UNIT_BUDGET = 420       # seconds after which `inside` starts no further item; the rest stays ready
CONTAINER_LIMIT = 600   # below the 15 minutes of the job, so that finished items are still handed over
FINDINGS_LIMIT = 20_000  # bytes of one receipt; more of it must not block the hand-over of the others


class Hold(RuntimeError):
    """Typed, non-terminal stop: nothing was executed or persisted beyond it."""


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def patiently(action: Callable[[], Any], pause: Callable[[float], None] = time.sleep,
              patience: Sequence[float] = PATIENCE) -> Any:
    """Repeat an idempotent GitHub call while its refusal is only transient."""
    for wait in (*patience, None):
        try:
            return action()
        except RuntimeError as exc:
            if wait is None or not TRANSIENT.search(str(exc)):
                raise Hold(f"GITHUB_UNAVAILABLE: {exc}") from exc
        pause(wait)


def sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


class Overtime(BaseException):
    """Not an Exception, so that no handler swallows its own time limit."""


def limited(action: Callable[[], Any], seconds: float) -> Any:
    """Run one item's work for at most `seconds`; the signal repeats in case something ignores it."""
    if threading.current_thread() is not threading.main_thread():
        return action()

    def ring(*_: Any) -> None:
        raise Overtime(f"longer than {seconds} s")
    before = signal.signal(signal.SIGALRM, ring)
    signal.setitimer(signal.ITIMER_REAL, seconds, 5)
    try:
        return action()
    except Overtime as exc:
        raise TimeoutError(str(exc)) from None
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


# ------------------------------------------------------------ durable state

class Control:
    """The state ref: a chain of commits, each holding exactly one state.json."""

    def __init__(self, repository: str):
        from tools import qikvrt_autonomous_self_heal as rest
        self.api = rest.GitHubREST(repository)
        self.repository = repository

    ref, message = CONTROL_REF, MESSAGE
    patience: Sequence[float] = PATIENCE
    pause = staticmethod(time.sleep)

    def call(self, method: str, path: str, body: Any = None) -> Any:
        # Reads, and Git objects no ref points to yet: repeating them changes nothing.
        return patiently(lambda: self.api.call(method, path, body), self.pause, self.patience)

    def head(self) -> str | None:
        ref = patiently(lambda: self.api.ref(self.ref), self.pause, self.patience)
        return None if ref is None else ref["object"]["sha"]

    def parents(self, commit: str) -> list[str]:
        return [p["sha"] for p in self.call("GET", f"git/commits/{commit}")["parents"]]

    def load(self, commit: str) -> Any:
        record = self.call("GET", f"git/commits/{commit}")
        entries = self.call("GET", f"git/trees/{record['tree']['sha']}")["tree"]
        if not record["message"].startswith(self.message) or [e["path"] for e in entries] != ["state.json"]:
            raise Hold("CONTROL_COMMIT_INVALID")
        return json.loads(base64.b64decode(self.call("GET", f"git/blobs/{entries[0]['sha']}")["content"]))

    def store(self, state: Mapping[str, Any], parent: str | None) -> str:
        blob = self.call("POST", "git/blobs", {"content": base64.b64encode(canonical(state)).decode(), "encoding": "base64"})
        tree = self.call("POST", "git/trees", {"tree": [{"path": "state.json", "mode": "100644", "type": "blob", "sha": blob["sha"]}]})
        return self.call("POST", "git/commits", {"message": f"{self.message}\n\nepoch {state['epoch']} {state.get('phase', '')}".rstrip() + "\n",
                                                 "tree": tree["sha"], "parents": [parent] if parent else []})["sha"]

    def swap(self, before: str | None, after: str) -> None:
        try:
            self.api.atomic_refs([{"name": self.ref, "beforeOid": before or ZERO, "afterOid": after}],
                                 operation_id=f"megast-{after[:16]}")
        except RuntimeError:
            pass  # the readback in write() is the only decision


def valid_state(state: Any) -> dict[str, Any]:
    if (not isinstance(state, dict) or state.get("schema") != SCHEMA or type(state.get("epoch")) is not int
            or state["epoch"] < 1 or state.get("phase") not in ("CLAIMED", "OPEN", "IDLE")
            or not isinstance(state.get("receipts"), dict) or type(state.get("failures")) is not int):
        raise Hold("CONTROL_STATE_INVALID")
    if state["phase"] == "CLAIMED":
        holder, unit = state.get("holder"), state.get("unit")
        if not (isinstance(holder, dict) and isinstance(unit, dict) and isinstance(state.get("lease_expires_at"), str)):
            raise Hold("CONTROL_STATE_INVALID")
    return state


def read(control: Any) -> tuple[str | None, dict[str, Any] | None]:
    commit = control.head()
    return (None, None) if commit is None else (commit, valid_state(control.load(commit)))


def write(control: Any, before: str | None, state: Mapping[str, Any]) -> str:
    commit = control.store(valid_state(dict(state)), before)
    for wait in (*PATIENCE[:2], None):
        control.swap(before, commit)
        observed = control.head()
        if observed == commit:
            return commit
        if observed != before or wait is None:
            break
        control.pause(wait)  # not applied; the exact predecessor makes a repetition safe
    raise Hold("CONTROL_CAS_LOST")  # another owner moved the state; its version stands


# ------------------------------------------------------------ claim

def qualified_images(control: Any, main_head: str) -> list[str]:
    """Newest images published by a successful run from a commit contained in main."""
    runs = control.call("GET", f"actions/workflows/{PUBLISH_WORKFLOW}/runs?branch=main&status=success&per_page=20")
    found: list[str] = []
    for run in runs.get("workflow_runs", []):
        commit = run.get("head_sha") or ""
        if (run.get("conclusion") != "success" or run.get("head_branch") != "main" or not SHA.fullmatch(commit)
                or commit in found):
            continue
        if control.call("GET", f"compare/{commit}...{main_head}").get("status") in ("ahead", "identical"):
            found.append(commit)
        if len(found) == MAX_IMAGES:
            break
    return found


# These causes mean that nothing was observed. No unchanged premise can hold such an obligation back.
UNOBSERVED = frozenset({"HANDLER_FAULT", "HANDLER_TIMEOUT", "EXECUTION_INTERRUPTED", "EFFECT_PREPARED"})
# What executes and judges. Another mechanism is another premise only where the claim cannot look itself:
# the repository's own programs in the machine. Every other handler is run read-only by the claim's probe,
# so a corrected reader shows as another outcome, and an unchanged outside is not asked again because the
# kernel was edited (28.12.2026: V1 ran three times for three merges, each time with the same answer).
MACHINE_BOUND = frozenset({"m68k_program_conformance"})
MECHANISM = sha256(b"\0".join(Path(f).read_bytes() for f in (__file__, backlog.__file__, backlog.candidate.__file__)))


def due(receipt: Mapping[str, Any] | None, digest: str, *, woken: bool = False, mechanism: str | None = None) -> bool:
    """Has the premise of this obligation changed since its receipt? The time that has passed is none."""
    if receipt is None or receipt["item_digest"] != digest:
        return True
    if receipt["state"] == "DONE":
        return False
    if receipt.get("cause") == EFFECT_APPLIED:      # its readback is the direct successor, once
        return True
    return woken or receipt.get("observed") is False or (mechanism is not None and receipt.get("mechanism") != mechanism)


def _release_changed(control: Any, item: Mapping[str, Any], receipt: Mapping[str, Any]) -> bool:
    """The receipt saw no published release; is one published now? (Observed 26.12.2026:
    REL1 read 07:41:29, Owner published 07:45:50, the retry interval of that time held the readback for 2 h.)"""
    args = item.get("runner_args") or {}
    tag, named = args.get("tag"), args.get("description_names")
    if receipt.get("cause") == "RELEASE_DESCRIPTION_MISMATCH" and tag and named:    # REL3: corrected since?
        return named in (control.call("GET", f"releases/tags/{tag}").get("body") or "")
    if (receipt.get("findings") or {}).get("published") is not False:
        return False
    release = control.call("GET", f"releases/tags/{tag}") if tag else None
    return isinstance(release, Mapping) and release.get("draft") is False


# A receipt is dated when the lease returns, minutes after its handler looked.
ANSWER_MARGIN = dt.timedelta(minutes=15)
# What a peer can say about an order before its result: it takes it on, or it does not.
ORDER_READ_CAUSES = (backlog.ORDER_RECEIVED, backlog.ORDER_DECLINED)


def _peer_answered(control: Any, item: Mapping[str, Any], receipt: Mapping[str, Any]) -> bool:
    """Has the asked peer answered since? (Observed 27.12.2026: five bound replies at 01:36:25Z,
    the tenth attempt at 23:24:45Z held their readback until 07:56:45Z.)

    On the comment channel the original handler judges: exact author, app and query digest.
    On the branch channel a commit newer than the receipt is enough to look again."""
    args = item.get("runner_args") or {}
    since = parse_time(receipt["observed_at"]) - ANSWER_MARGIN
    if args.get("delivery") and backlog.delivered(args["delivery"], lambda path: control.call("GET", path)):
        return True
    channel = args.get("comment_channel")
    if channel:
        path = f"issues/{int(channel['issue'])}/comments?since={iso(since)}&per_page=100"
        fresh = control.call("GET", path)
        seen = backlog.handle_peer_binding_readback(item, {
            "repository": "-", "peer_refs": lambda _: [], "peer_comments": lambda _: fresh,
            "api": lambda path: control.call("GET", path.removeprefix("repos/-/"))})
        # A receipt of the order is news once: it is recorded, and the order goes on waiting for its result.
        # A refusal is news the same way, and so is the change from one to the other.
        if seen["state"] == "DONE" or (seen["cause"] in ORDER_READ_CAUSES and seen["cause"] != receipt.get("cause")):
            return True
    if "order" in args or not args.get("channel"):
        return False    # an order is answered where GitHub names the writing app, nowhere else
    prefix = f"refs/heads/{args['channel']}/"
    for ref in control.call("GET", f"git/matching-refs/heads/{args['channel']}"):
        if ref["ref"].startswith(prefix):
            written = parse_time(control.call("GET", f"git/commits/{ref['object']['sha']}")["committer"]["date"])
            if since < written <= now_utc():
                return True
    return False


class _Once:
    """Each path is read at most once per claim, refusals included, and never waited for."""

    def __init__(self, control: Any):
        self.api, self.seen = getattr(control, "api", control), {}

    def call(self, method: str, path: str) -> Any:
        if path not in self.seen:
            try:
                self.seen[path] = self.api.call(method, path)
            except Exception as exc:
                self.seen[path] = exc
        if isinstance(self.seen[path], Exception):
            raise self.seen[path]
        return self.seen[path]


def origin_links(items, receipts):
    """Reconstruct only the contiguous, independently observed and released prefix."""
    catalog = {it["id"]: it for it in items}
    out, prior = {}, []
    for stage in backlog.ORIGIN_STAGES:
        r = receipts.get(stage)
        if (not r or stage not in catalog or r.get("item_id") != stage or not stored_completion(r)
                or r.get("item_digest") != backlog.item_digest(catalog[stage])):
            break
        seen = r["evidence"]["effect"].get("observed", {})
        chain = (r.get("findings") or {}).get("chain")
        if (seen.get("findings") != r.get("findings") or seen.get("cause") != "ORIGIN_STAGE_VERIFIED"
                or not isinstance(chain, list) or len(chain) != len(prior)+1 or chain[:-1] != prior):
            break
        out[stage] = prior = chain
    return out


def _another_outcome(control: Any, item: Mapping[str, Any], receipt: Mapping[str, Any], *, links=None) -> bool:
    """The read-only handler itself as the probe: would it end differently now?"""
    prefix = f"repos/{os.environ.get('GITHUB_REPOSITORY', 'ingolf-lohmann/qik-vrt')}/"
    now = limited(lambda: backlog.HANDLERS[item["runner_handler"]](item, {
        "repository": prefix[6:-1], "api": lambda path: control.call("GET", path.removeprefix(prefix)), "root": ROOT,
        "origin_links": links or {}, "public_json": lambda url: backlog._public_json(url, 5.0)}), PROBE_LIMIT)
    if len(json.dumps(now["findings"], sort_keys=True).encode()) > FINDINGS_LIMIT:     # judged as `inside` judges it
        now = {"state": "ATTEMPTED", "cause": "FINDINGS_TOO_LARGE"}
    return now["state"] == "DONE" or now["cause"] != receipt["cause"]


# Read-only: has the premise of an unfulfilled receipt changed since? The handler still decides in the
# machine and the verification after it; a probe admits a new attempt, never a result.
PROBE_LIMIT = 45
def _candidates_changed(control: Any, item: Mapping[str, Any], receipt: Mapping[str, Any]) -> bool:
    """Has a candidate arrived, or has the disposition of a known one changed (its pull request merged or closed)?"""
    prefix = f"repos/{os.environ.get('GITHUB_REPOSITORY', 'ingolf-lohmann/qik-vrt')}/"
    now = limited(lambda: backlog.HANDLERS[item["runner_handler"]](item, {
        "repository": prefix[6:-1], "api": lambda path: control.call("GET", path.removeprefix(prefix))}), PROBE_LIMIT)
    before = receipt.get("findings") or {}
    return (now["cause"], now["findings"]["candidates"], now["findings"].get("retention")) != (
        receipt["cause"], before.get("candidates"), before.get("retention"))


WAKE_PROBES: Mapping[str, Callable[[Any, Mapping[str, Any], Mapping[str, Any]], bool]] = {
    "release_readback": _release_changed,
    "peer_binding_readback": _peer_answered,
    "source_candidate": _candidates_changed,
}


def woken(control: Any, items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any],
          now: dt.datetime) -> set[str]:
    out, once = set(), _Once(control)
    for it in items:
        receipt = receipts.get(it.get("id"))
        if (not receipt or it.get("runner_handler") not in backlog.HANDLERS
                or due(receipt, backlog.item_digest(it)) or receipt["state"] == "DONE"):
            continue
        try:
            if backlog.origin_reader(it):
                changed = (it["id"] == "R3.4" and inventory_scope(os.environ) is not None
                           and inventory_scope(os.environ) != receipt.get("inventory_scope"))
                if changed or _another_outcome(once, it, receipt, links=origin_links(items, receipts)):
                    out.add(it["id"])
            elif WAKE_PROBES.get(it["runner_handler"], _another_outcome)(once, it, receipt):
                out.add(it["id"])
        except Exception:   # quota, transport, 404: no evidence of a change
            continue
    return out


NODES_PATH = Path(__file__).resolve().parents[1] / "state/autonomy/EXECUTION_CAPABILITIES_V1.json"


def all_items(root: Path = ROOT) -> list[dict[str, Any]]:
    """The backlog plus the recovery obligations the registry derives (recursive recovery)."""
    return (backlog.selector.load(str(root / "docs/QIKVRT_BACKLOG.json"))
            + backlog.recovery_items(root / "state/autonomy/EXECUTION_CAPABILITIES_V1.json"))


QUERIES_PATH = ROOT / "state/autonomy/CAPABILITY_QUERIES_V1.json"


def queries_document(path: Path | None = None) -> str:
    """The questions the Authority publishes on main to its authorized peers. Peers read
    main; their answers come back on their own channels and are read by the runner."""
    try:
        registry = json.loads((path or NODES_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        registry = {}
    return json.dumps({"schema": "qikvrt_capability_queries_v1", "owner": "Ingolf Lohmann",
                       "source": "state/autonomy/EXECUTION_CAPABILITIES_V1.json",
                       "generator": "python3 -B tools/qikvrt_megast_executor.py queries",
                       "order_receipt": backlog.order_receipt_form(),
                       "queries": backlog.capability_queries(registry),
                       "operations": backlog.operation_requests(
                           backlog.selector.load(str(ROOT / "docs/QIKVRT_BACKLOG.json")))}, indent=1, ensure_ascii=False) + "\n"


BINDING_STATES = ("UNAVAILABLE_LOCALLY", "UNKNOWN_SYSTEM_WIDE", "AVAILABLE_ON_AUTHORIZED_PEER",
                  "RECOVERY_EXECUTABLE", "EXHAUSTED_SYSTEM_WIDE_VERIFIED")
LOCAL_NODE = "github-actions-runner"


def load_bindings(path: Path | None = None) -> list[dict[str, Any]]:
    try:
        data = json.loads((path or NODES_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    found = data.get("bindings") if isinstance(data, dict) else None
    return [b for b in found if isinstance(b, dict)] if isinstance(found, list) else []


def binding_state(binding: Mapping[str, Any], nodes: Sequence[Mapping[str, Any]],
                  receipts: Mapping[str, Any]) -> dict[str, Any]:
    """Where an existing access binding is available, distinguishing (Owner 26.12.2026):

    UNAVAILABLE_LOCALLY            the executing node measured that it does not hold it
    UNKNOWN_SYSTEM_WIDE            authorized holder coverage or answers are incomplete
    AVAILABLE_ON_AUTHORIZED_PEER   an authorized node holds it and can run the operation in place
    RECOVERY_EXECUTABLE            an authorized holder is unasked and its channel is readable now
    EXHAUSTED_SYSTEM_WIDE_VERIFIED every authorized holder answered no and the peer set is
                                   enumerated with evidence

    A peer's answer counts only from a DONE receipt whose item digest equals the digest
    of the readback obligation synthesized now (current query). Holding without in-place
    execution is its own finding (HELD_NOT_EXECUTABLE_IN_PLACE), never NOT_HELD. Even exhaustion is not by itself a need for a human."""
    authorized = {n.get("id") for n in nodes if n.get("authorized") is True}
    holders = []
    for h in binding.get("holders", []):
        h = dict(h)
        r = receipts.get(f"Q:{binding['id']}:{h.get('node')}")
        f = (r or {}).get("findings") or {}
        if (r and h.get("state") == "UNQUERIED" and h.get("channel") and r.get("state") == "DONE"
                and isinstance(f.get("holds"), bool) and isinstance(f.get("can_execute_in_place"), bool)
                and r.get("item_digest") == backlog.item_digest(backlog.recovery_item(binding, h))):
            # only an answer to the current question counts: the receipt digest must equal
            # the digest of the obligation synthesized now (a stale yes or no is ignored)
            h["state"] = ("HOLDS" if f["holds"] and f["can_execute_in_place"]
                          else "HELD_NOT_EXECUTABLE_IN_PLACE" if f["holds"] else "NOT_HELD")
            h["answered_by"] = r.get("run_id")
        if h.get("node") in authorized:
            holders.append(h)
    local = next((h["state"] for h in holders if h.get("node") == LOCAL_NODE), None)
    unasked = [h for h in holders if h.get("state") == "UNQUERIED"]
    # A capability declaration is not possession evidence; an omitted declared
    # candidate must nevertheless be accounted for before a negative conclusion.
    relevant = {n["id"] for n in nodes if n.get("authorized") is True
                and binding.get("establishes") in (n.get("capabilities") or [])}
    unaccounted = sorted(relevant - {h["node"] for h in holders})
    if any(h.get("state") == "HOLDS" for h in holders):
        system = "AVAILABLE_ON_AUTHORIZED_PEER"
    elif any(h.get("channel") for h in unasked):
        system = "RECOVERY_EXECUTABLE"
    elif (not holders or unaccounted or not binding.get("peers_enumerated_evidence")
          or any(h.get("state") != "NOT_HELD" for h in holders)):
        # Empty, incomplete or indeterminate holder sets cannot prove exhaustion.
        system = "UNKNOWN_SYSTEM_WIDE"
    else:
        system = "EXHAUSTED_SYSTEM_WIDE_VERIFIED"
    return {"id": binding.get("id"), "establishes": binding.get("establishes"),
            "local": "UNAVAILABLE_LOCALLY" if local == "NOT_HELD" else local,
            "system_wide": system,
            "executor": sorted(h["node"] for h in holders if h.get("state") == "HOLDS"),
            "queries": sorted(f"Q:{binding['id']}:{h['node']}" for h in unasked if h.get("channel")),
            "unaskable": sorted(h["node"] for h in unasked if not h.get("channel")),
            "unaccounted_relevant_nodes": unaccounted,
            "held_not_executable_in_place": sorted(h["node"] for h in holders
                                                   if h.get("state") == "HELD_NOT_EXECUTABLE_IN_PLACE")}


def load_nodes(path: Path | None = None) -> list[dict[str, Any]]:
    """Execution nodes known to the repository, with authorization, reachability and
    the capabilities they provide. Absent registry = no node beyond the runner."""
    try:
        data = json.loads((path or NODES_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    nodes = data.get("nodes") if isinstance(data, dict) else None
    return [n for n in nodes if isinstance(n, dict)] if isinstance(nodes, list) else []


def observe_nodes(nodes: Sequence[Mapping[str, Any]], view: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """A node with `observed_by` takes its reachability from that obligation: reachable
    exactly when it is done (by a valid receipt for its current digest), never from a
    hand-kept flag. Other nodes keep their recorded, evidenced reachability."""
    status = {it["id"]: it.get("status") for it in view}
    out = []
    for n in nodes:
        n = dict(n)
        if n.get("observed_by"):
            n["reachable"] = status.get(n["observed_by"]) == "done"
        out.append(n)
    return out


def reachable_capabilities(nodes: Sequence[Mapping[str, Any]]) -> set[str]:
    """Capabilities of authorized nodes that are reachable now. Selection only: every
    execution still passes the exclusive lease (claim) and the allow-listed handler."""
    return {c for n in nodes if n.get("authorized") is True and n.get("reachable") is True
            for c in n.get("capabilities", [])}


def established(view: Sequence[Mapping[str, Any]]) -> set[str]:
    """Capabilities that a done obligation has established (key `establishes`)."""
    return {it["establishes"] for it in view if it.get("establishes") and it.get("status") == "done"}


def executable(item: Mapping[str, Any], made: set[str]) -> bool:
    """Runner-executable, or its missing capability has been established by a done
    obligation: then the dependent continues in the same tick (synchronous continuation).
    Authorization, gate and the allow-listed handler are never relaxed."""
    if backlog.runner_executable(item):
        return True
    return (item.get("capability") in made and item.get("authorization") == "granted"
            and item.get("gate", "none") == "none" and item.get("runner_handler") in backlog.HANDLERS)


def ready_items(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any], now: dt.datetime,
                *, clock: bool = False, nodes: Sequence[Mapping[str, Any]] | None = None,
                limit: int | None = backlog.MAX_ITEMS_PER_RUN,
                woken: Iterable[str] = (), mechanism: str | None = None) -> list[dict[str, Any]]:
    """Executable items whose premise is new. `now` dates nothing here any more; R2 (activation "clock") is history."""
    view = backlog.overlay(items, list(receipts.values()))
    index = backlog.selector._by_id(view)
    wake = set(woken)
    made = established(view) | reachable_capabilities(observe_nodes(load_nodes() if nodes is None else nodes, view))
    ready = [it for it in view if backlog.selector.is_actionable(it, index) and executable(it, made)
             and due(receipts.get(it["id"]), backlog.item_digest(it), woken=it["id"] in wake,
                     mechanism=mechanism if it.get("runner_handler") in MACHINE_BOUND else None) and (clock or it.get("activation") != "clock")]
    return sorted(ready, key=lambda it: fairness(it, receipts, wake))[:limit]


def fairness(item: Mapping[str, Any], receipts: Mapping[str, Any], wake: set[str]) -> tuple:
    """Progress invariant (Owner 27.12.2026): Blocked(o) never implies Blocked(Mega ST).

    Untried items (no receipt, or one for another digest) and woken ones come first, by rank. A
    retry of an unfulfilled receipt follows, the longest-waiting first, so no number of due retries
    can hold a ready item back, and across windows every retry reaches the front in turn."""
    receipt = receipts.get(item["id"])
    retry = (receipt is not None and receipt.get("item_digest") == backlog.item_digest(item)
             and item["id"] not in wake)
    return (retry, receipt["observed_at"] if retry else "", backlog.selector._rank(item))


def strikes(state: Mapping[str, Any], item_id: str, digest: str) -> int:
    """How often in a row a unit with exactly this obligation ended without any result for it."""
    entry = (state.get("unresolved") or {}).get(item_id) or {}
    return entry.get("count", 0) if entry.get("item_digest") == digest else 0


def with_strikes(state: Mapping[str, Any], unit: Mapping[str, str], answered: Iterable[str]) -> dict[str, Any]:
    """The unit's items without a result get one more strike; a result clears them."""
    out = {k: v for k, v in (state.get("unresolved") or {}).items() if k not in set(answered)}
    for name, digest in unit.items():
        if name not in set(answered):
            out[name] = {"item_digest": digest, "count": strikes(state, name, digest) + 1}
    return out


def isolate(ready: Sequence[Mapping[str, Any]], state: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The next unit. Items that never took a unit down with them go together and first; a suspect goes
    alone, the least suspected first, so that a single one can neither hold nor drag along the others."""
    def suspicion(it: Mapping[str, Any]) -> int:
        digest, receipt = backlog.item_digest(it), state["receipts"].get(it["id"]) or {}
        blind = receipt.get("observed") is False and receipt["item_digest"] == digest   # a fault, a hang, a dead machine
        return strikes(state, it["id"], digest) + (receipt["attempts"] if blind else 0)
    count = {it["id"]: suspicion(it) for it in ready}
    clean = [it for it in ready if not count[it["id"]]]
    return clean[:backlog.MAX_ITEMS_PER_RUN] or sorted(ready, key=lambda it: count[it["id"]])[:1]


def waiting_items(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any], now: dt.datetime,
                  nodes: Sequence[Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Executable items whose last attempt met an unchanged premise. They wait for an event, not for a date
    (`not_before` stays in the published shape and is always empty)."""
    chosen = {it["id"] for it in ready_items(items, receipts, now, nodes=nodes, limit=None)}
    return sorted(({"id": it["id"], "clock_only": it.get("activation") == "clock", "not_before": None,
                    "waits_for": "CHANGED_PREMISE"}
                   for it in ready_items(items, receipts, now, clock=True, nodes=nodes, limit=None, woken=receipts)
                   if it["id"] not in chosen), key=lambda w: w["id"])


def resting_phase(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any]) -> str:
    """Owner, 26 December 2026: as long as the backlog is not empty, IDLE is inadmissible."""
    view = backlog.overlay(items, list(receipts.values()))
    return "OPEN" if any(it.get("status") != "done" for it in view) else "IDLE"


def owner_finished(control: Any, holder: Mapping[str, Any], run_id: int, attempt: int) -> bool:
    if holder["run_id"] == run_id:
        return holder["run_attempt"] < attempt  # an older attempt of this very run is over
    try:
        return control.call("GET", f"actions/runs/{holder['run_id']}").get("status") == "completed"
    except (RuntimeError, ValueError, OSError):
        return False


CARRIER_CLASSES = ("INTRINSIC_EXECUTABLE", "INTRINSIC_RECOVERABLE", "CAPABILITY_UNREACHABLE",
                   "CAPABILITY_UNRESOLVED", "HUMAN_INTERVENTION_REQUIRED", "POLICY_GATE")


def classify_idle(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any],
                  now: dt.datetime, nodes: Sequence[Mapping[str, Any]] | None = None,
                  bindings: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Why nothing is executable (Owner, 25.12.2026): four states, never one bucket.

    NO_OPEN_OBLIGATIONS            nothing is open
    OPEN_WAITING                   executable obligations exist; the premise of their last attempt is unchanged
    OPEN_PREREQUISITE_RECOVERABLE  a missing prerequisite is established by another open
                                   obligation (followed transitively) or by a proposed,
                                   causally bound recovery
    OPEN_PREREQUISITE_MISSING      a prerequisite is missing and nothing establishes it

    The final carrier of every chain has one of five classes (Owner, 19:15):
    INTRINSIC_EXECUTABLE a runner or a reachable authorized node provides it;
    INTRINSIC_RECOVERABLE another operation can establish it; CAPABILITY_UNREACHABLE a
    known authorized node provides it but is not reachable now; CAPABILITY_UNRESOLVED no
    known node provides it and whether one exists is open; HUMAN_INTERVENTION_REQUIRED
    only with recorded proof (`human_required_proof`). Unreachability is never read as a
    need for a human. A policy gate is reported as POLICY_GATE. A chain that returns to
    itself is a cycle and never selected. Idle classification writes nothing.

    Existing access bindings (Owner, 26.12.2026) are resolved before any other route:
    a capability whose binding an authorized peer holds is INTRINSIC_EXECUTABLE there
    (the operation goes to that node, the credential never moves); one whose binding
    can still be asked of an authorized peer is INTRINSIC_RECOVERABLE through the
    synthesized readback obligations. HUMAN_INTERVENTION_REQUIRED additionally needs
    every binding for the capability to be EXHAUSTED_SYSTEM_WIDE_VERIFIED.
    """
    view = backlog.overlay(items, list(receipts.values()))
    nodes = observe_nodes(load_nodes() if nodes is None else nodes, view)
    index = backlog.selector._by_id(view)
    states = [binding_state(b, nodes, receipts) for b in (load_bindings() if bindings is None else bindings)]
    by_cap: dict[str, list[dict[str, Any]]] = {}
    for st in states:
        by_cap.setdefault(st["establishes"], []).append(st)
    on_peer = {c for c, sts in by_cap.items() if any(x["system_wide"] == "AVAILABLE_ON_AUTHORIZED_PEER" for x in sts)}
    askable = {c for c, sts in by_cap.items() if any(x["system_wide"] == "RECOVERY_EXECUTABLE" for x in sts)}
    made = established(view) | reachable_capabilities(nodes)
    known = {c for n in nodes if n.get("authorized") is True for c in n.get("capabilities", [])}
    human = sorted(r.get("item_id") or k for k, r in receipts.items() if r.get("human_intervention") is True)
    open_items = [it for it in view if it.get("status") == "open"]
    if not open_items:
        return {"state": "NO_OPEN_OBLIGATIONS", "obligations": [], "open_carriers": [],
                "proposed_recovery": [], "cycles": [], "human_interventions": human, "bindings": states}
    establishes = {it["establishes"]: it["id"] for it in open_items if it.get("establishes")}

    def missing_of(it: Mapping[str, Any]) -> str | None:
        deps = [d for d in it.get("blocked_by", []) if (index.get(d) or {}).get("status") != "done"]
        if it.get("gate", "none") != "none":
            return "gate:" + str(it["gate"])
        if it.get("authorization") != "granted":
            return "authorization:" + str(it.get("authorization"))
        if deps:                       # an open dependency comes first: follow the chain
            return "blocked_by:" + ",".join(deps)
        if backlog.origin_reader(it) or not executable(it, made):
            # The runner can inspect a proof without possessing its producer's credentials.
            return "capability:" + str(it.get("capability"))
        return None

    def chain(it: Mapping[str, Any]) -> tuple[list[str], str | None, str, bool]:
        """Recovery chain to the final carrier: (ids, carrier, carrier item, cycle)."""
        seen, ids, cur = set(), [], it
        while True:
            if cur["id"] in seen:
                return ids, None, cur["id"], True
            seen.add(cur["id"])
            missing = missing_of(cur)
            if missing is None:
                return ids, None, cur["id"], False
            nxt = None
            if missing.startswith("capability:") and missing.split(":", 1)[1] in on_peer | askable:
                return ids, missing, cur["id"], False   # an existing binding resolves it first
            if missing.startswith("capability:"):
                nxt = establishes.get(missing.split(":", 1)[1])
            elif missing.startswith("blocked_by:"):
                nxt = missing.split(":", 1)[1].split(",")[0]
            if nxt is None or nxt not in index or index[nxt].get("status") == "done":
                return ids, missing, cur["id"], False
            ids.append(nxt)
            cur = index[nxt]

    def carrier_class(carrier: str | None, holder: str) -> str:
        if carrier is None:
            return "INTRINSIC_EXECUTABLE"
        if not carrier.startswith("capability:"):
            return "POLICY_GATE" if carrier.startswith("gate:") else "CAPABILITY_UNRESOLVED"
        cap = carrier.split(":", 1)[1]
        if cap in backlog.RUNNER_CAPABILITIES or cap in made or cap in on_peer:
            return "INTRINSIC_EXECUTABLE"
        if cap in askable:
            return "INTRINSIC_RECOVERABLE"
        if ((index.get(holder) or {}).get("human_required_proof")
                and all(x["system_wide"] == "EXHAUSTED_SYSTEM_WIDE_VERIFIED" for x in by_cap.get(cap, []))):
            return "HUMAN_INTERVENTION_REQUIRED"
        if cap in known:
            return "CAPABILITY_UNREACHABLE"
        return "CAPABILITY_UNRESOLVED"

    rows, waiting, proposed = [], False, {}
    for it in sorted(open_items, key=backlog.selector._rank):
        missing = missing_of(it)
        if missing is None:
            waiting = waiting or not due(receipts.get(it["id"]), backlog.item_digest(it))
            continue
        ids, carrier, holder, cycle = chain(it)
        klass = "CYCLE" if cycle else carrier_class(carrier, holder)
        if klass == "INTRINSIC_RECOVERABLE" and carrier:
            cap = carrier.split(":", 1)[1]
            for st in by_cap.get(cap, []):
                for q in st["queries"]:
                    proposed.setdefault(q, {"id": q, "cause": holder, "establishes": cap,
                                            "action": "read the authorized peer's bound reply (runner obligation)",
                                            "for": []})["for"].append(it["id"])
        elif klass == "INTRINSIC_EXECUTABLE" and carrier and carrier.split(":", 1)[1] in on_peer:
            cap = carrier.split(":", 1)[1]
            rid = f"DELEGATE:{holder}:{cap}"
            proposed.setdefault(rid, {"id": rid, "cause": holder, "establishes": cap,
                                      "action": "run the operation in place on " + ",".join(
                                          sorted({e for x in by_cap[cap] for e in x["executor"]})),
                                      "for": []})["for"].append(it["id"])
        if klass in ("CAPABILITY_UNREACHABLE", "CAPABILITY_UNRESOLVED") and carrier:
            # the missing capability is itself the subject of recovery: one causally bound,
            # deterministic proposal per (holder, capability); never duplicated
            cap = carrier.split(":", 1)[1]
            rid = f"REC:{holder}:{cap}"
            proposed.setdefault(rid, {"id": rid, "cause": holder, "establishes": cap,
                                      "action": ("re-observe the reachability of the known nodes providing it"
                                                 if klass == "CAPABILITY_UNREACHABLE"
                                                 else "discover an authorized node or operation providing it"),
                                      "for": []})["for"].append(it["id"])
        rows.append({"id": it["id"], "missing": missing, "recovery_chain": ids, "cycle": cycle,
                     "carrier": carrier, "carrier_item": holder, "carrier_class": klass})
    recoverable = any((r["recovery_chain"] or r["carrier_class"] in ("CAPABILITY_UNREACHABLE",
                       "CAPABILITY_UNRESOLVED", "INTRINSIC_RECOVERABLE")) and not r["cycle"] for r in rows)
    state = ("OPEN_WAITING" if waiting else
             "OPEN_PREREQUISITE_RECOVERABLE" if recoverable else "OPEN_PREREQUISITE_MISSING")
    return {"state": state, "obligations": rows,
            "open_carriers": sorted({r["carrier"] for r in rows if r["carrier"]}),
            "proposed_recovery": sorted(proposed.values(), key=lambda r: r["id"]),
            "cycles": sorted(r["id"] for r in rows if r["cycle"]),
            "human_interventions": human, "bindings": states}


def projection(items: Sequence[Mapping[str, Any]], state: Mapping[str, Any] | None, control: str | None,
               source_head: str, now: dt.datetime, nodes: Sequence[Mapping[str, Any]] | None = None,
               bindings: Sequence[Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Read-only view of the executor's own state for any surface (docs/QIKVRT_OPERATIVE_SITE_V1.md).

    It uses the executor's selection functions, so a surface never decides itself. It
    grants nothing: execution starts only through the existing workflow, whose claim
    admits one owner by compare-and-swap."""
    receipts = (state or {}).get("receipts", {})
    ready = ready_items(items, receipts, now, nodes=nodes, limit=None)
    view = backlog.overlay(items, list(receipts.values()))
    held = bool(state) and state["phase"] == "CLAIMED" and now < parse_time(state["lease_expires_at"])
    counts, open_now = inventory(items, receipts), classify_idle(items, receipts, now, nodes=nodes, bindings=bindings)
    return {"schema": "qikvrt_operative_projection_v1", "observed_at": iso(now), "source_head": source_head,
            "control": {"ref": CONTROL_REF, "commit": control, "epoch": (state or {}).get("epoch"),
                        "phase": "CLAIMED" if held else resting_phase(items, receipts), "writer_active": held,
                        # One writer: the claim swaps the ref from exactly this commit, or it is refused.
                        "admission": "COMPARE_AND_SWAP_ON_CONTROL_COMMIT", "failures": (state or {}).get("failures"),
                        "lease": None if not held else {
                            "holder_run_id": (state.get("holder") or {}).get("run_id"),
                            "holder_run_attempt": (state.get("holder") or {}).get("run_attempt"),
                            "expires_at": state["lease_expires_at"],
                            "unit": (state.get("unit") or {}).get("id") if isinstance(state.get("unit"), dict) else None}},
            "liveness": liveness(counts, ready, held, open_now, receipts),
            "acceptance": acceptance(counts, view, receipts, backlog.valid_done(items, list(receipts.values()))),
            "orders": orders(items, receipts, backlog.valid_done(items, list(receipts.values()))),
            "next_step": None if not ready else {
                "id": ready[0]["id"], "title": ready[0].get("title"), "handler": ready[0]["runner_handler"],
                "item_digest": backlog.item_digest(ready[0])},
            "ready": [it["id"] for it in ready],
            "inventory": counts,
            "fulfilled": fulfilled(items, receipts),
            "discovery": (state or {}).get("discovery"),
            "waiting": waiting_items(items, receipts, now, nodes),
            "items": {it["id"]: {"title": it.get("title"), "status": it.get("status")} for it in view},
            "execute_with": {"workflow": ".github/workflows/qikvrt_backlog_executor.yml", "event": "workflow_dispatch",
                             "ref": "main", "admission": "claim job; ACTIVE_LEASE refuses a second writer"},
            "receipts": {k: {**{f: r.get(f) for f in ("state", "cause", "observed_at", "run_id", "attempts")},
                             "evidence": evidence_binding(r)} for k, r in sorted(receipts.items())},
            "open": open_now,
            "authority": False, "scheduler": False, "grants_execution": False}


def evidence_binding(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """What a receipt is bound to, copied and never judged: the item's digest, the commit of main it was
    made at, the mechanism, the epoch, and the EAP record with its own hash and the evidence it names."""
    ack = receipt.get("effect_ack") if isinstance(receipt.get("effect_ack"), dict) else {}
    protocol = ack.get("responsibility_protocol") if isinstance(ack.get("responsibility_protocol"), dict) else {}
    text = lambda value: value if isinstance(value, str) else None
    return {"item_digest": text(receipt.get("item_digest")), "main_head": text(receipt.get("main_head")),
            "mechanism": text(receipt.get("mechanism")),
            "epoch": receipt.get("epoch") if isinstance(receipt.get("epoch"), int) else None,
            "eap_state": text(ack.get("state")), "eap_protocol_hash": text(protocol.get("protocol_hash")),
            "eap_input_hash": text(protocol.get("input_hash")),
            "eap_evidence_refs": (refs := [ref for ref in protocol.get("evidence_refs") or [] if isinstance(ref, str)])[:16],
            "eap_evidence_refs_total": len(refs)}


# Received is not answered, and refused is not answered either: each is counted under its own cause.
NO_REPLY_CAUSES = ("NO_BOUND_REPLY_ON_CHANNEL", "HOLDER_ACTIVE_NO_BOUND_REPLY", *ORDER_READ_CAUSES)
ACCEPTANCE = ("ROOT_CAUSE_ELIMINATED", "INTRINSIC_CONTINUATION_VERIFIED", "ALL_SAFETY_INVARIANTS_VERIFIED",
              "EAP_VERIFIED", "EMP_VERIFIED", "ALL_OBLIGATIONS_FULFILLED")


def acceptance(counts: Mapping[str, int], view: Sequence[Mapping[str, Any]],
               receipts: Mapping[str, Any], counted: set[str]) -> dict[str, Any]:
    """The closing predicate of the Owner (29 December 2026). A condition is VERIFIED only where this
    projection itself carries the evidence; what it does not carry is NOT_VERIFIED, never assumed. Three
    conditions have no evidence source here at all, so `done` cannot become true from this view alone.

    `counted` are the obligations with a receipt that counts by the executor's own rule (DONE for their
    present wording, `backlog.valid_done`). An obligation an author entered as done, or one whose receipt
    belongs to an earlier wording, is done in the backlog and proven nowhere: it verifies no condition.
    A receipt that only says EFFECT_ACK_DONE proves no effect either: its protocol has to verify and to
    be bound to this obligation and to this evidence (`stored_completion`)."""
    finished = [it["id"] for it in view if it.get("status") == "done"]
    bound = [i for i in finished if i in counted and stored_completion(receipts[i])]
    entered = [i for i in finished if i not in counted]
    everything = counts["open"] == 0 and counts["total"] > 0
    verdict = lambda ok, basis: {"state": "VERIFIED" if ok else "NOT_VERIFIED", "basis": basis}
    none = verdict(False, "NO_EVIDENCE_SOURCE_IN_THIS_PROJECTION")
    conditions = {
        "ROOT_CAUSE_ELIMINATED": none, "INTRINSIC_CONTINUATION_VERIFIED": none,
        "ALL_SAFETY_INVARIANTS_VERIFIED": none,
        "EAP_VERIFIED": verdict(everything and len(bound) == len(finished),
                                f"{len(bound)} of {len(finished)} done obligations carry an intact EAP protocol with "
                                "EFFECT_ACK_DONE, bound to them and to their evidence, in a receipt for their present "
                                f"wording; {counts['open']} open"),
        "EMP_VERIFIED": verdict(False, "EMP_LEDGER_NOT_PART_OF_THIS_PROJECTION"),
        "ALL_OBLIGATIONS_FULFILLED": verdict(everything and not entered,
                                             f"{counts['done']} of {counts['total']} done; {len(entered)} of them "
                                             "entered as done without a receipt of the executor that counts")}
    return {"conditions": conditions, "done": all(conditions[name]["state"] == "VERIFIED" for name in ACCEPTANCE),
            "missing_or_stale_evidence_counts_as": "NOT_VERIFIED"}


ORDER_STATES = ("ORDER_PERSISTED", "DISPATCHED", "HOLDER_ACK_VERIFIED", "EXECUTION_STARTED", "RESULT_RECEIVED",
                "INDEPENDENTLY_VERIFIED", "EFFECT_VERIFIED")


def orders(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any], counted: set[str]) -> dict[str, Any]:
    """How far each bound order got, state by state (30 December 2026). Every state stands on evidence of its
    own: none follows from a later or an earlier one, except that a bound result carries the order's nonce and
    digest and so shows that the order was read. Handing over, starting and the effect have no evidence source
    here: this repository starts no peer, a peer reports no start, and a reported result is no effect."""
    out = {}
    for it in items:
        args = it.get("runner_args") or {}
        if "order" not in args:
            continue
        kept = receipts.get(it["id"]) or {}
        current = kept if kept.get("item_digest") == backlog.item_digest(it) else {}
        findings = current.get("findings") or {}
        result = it["id"] in counted
        read = findings.get("order_receipt") if current.get("cause") == backlog.ORDER_RECEIVED else None
        # A refusal shows that the order was read and is no acknowledgement: the state stays NOT_VERIFIED and says why.
        refused = findings.get("order_receipt") if current.get("cause") == backlog.ORDER_DECLINED else None
        # Whoever verifies is not the peer that answered; an obligation entered as done by an author verifies nothing.
        checks = sorted(r["id"] for r in items if it["id"] in (r.get("blocked_by") or []) and r["id"] in counted
                        and (r.get("runner_args") or {}).get("peer") != args["peer"])
        basis = {"ORDER_PERSISTED": "published on main with its digest",
                 "HOLDER_ACK_VERIFIED": "bound result" if result else None if not read else
                                        f"order receipt {read.get('comment_id')}, accepts={str(read.get('accepts')).lower()}",
                 "RESULT_RECEIVED": f"receipt of run {current.get('run_id')}" if result else None,
                 "INDEPENDENTLY_VERIFIED": ", ".join(checks) or None}
        absent = {name: "NO_EVIDENCE_SOURCE_IN_THIS_PROJECTION" for name in ("DISPATCHED", "EXECUTION_STARTED", "EFFECT_VERIFIED")}
        if refused and not result:
            absent["HOLDER_ACK_VERIFIED"] = f"DECLINED_BY_HOLDER: order receipt {refused.get('comment_id')}, accepts=false"
        out[it["id"]] = {"peer": args["peer"], "request_id": args["order"]["request_id"], "states": {
            name: {"state": "VERIFIED" if basis.get(name) else "NOT_VERIFIED",
                   "basis": basis.get(name) or absent.get(name, "NO_EVIDENCE_YET")} for name in ORDER_STATES}}
    return out


def liveness(counts: Mapping[str, int], ready: Sequence[Any], held: bool, open_now: Mapping[str, Any],
             receipts: Mapping[str, Any]) -> dict[str, Any]:
    """Makes one state visible and resolves nothing: work is open, nothing is executable, and no need for
    a human is proven (Owner, 29 December 2026: a case for the liveness of the whole system). It names
    what the open work waits on and which asked nodes have never answered. The selection is not touched."""
    stalled = counts["open"] > 0 and not ready and not held
    humans = len(open_now.get("human_interventions") or [])
    classes: dict[str, int] = {}
    for entry in open_now.get("obligations") or []:
        classes[entry.get("carrier_class")] = classes.get(entry.get("carrier_class"), 0) + 1
    # A node that has answered any question is not one "without any answer"; its open questions are
    # counted with every other missing reply, by the cause the executor recorded.
    answered = {key.rsplit(":", 1)[1] for key, receipt in receipts.items() if key.startswith("Q:") and receipt.get("state") == "DONE"}
    silent: dict[str, dict[str, int]] = {}
    unanswered: dict[str, int] = {}
    for key, receipt in receipts.items():
        if receipt.get("state") != "DONE" and receipt.get("cause") in NO_REPLY_CAUSES:
            unanswered[receipt["cause"]] = unanswered.get(receipt["cause"], 0) + 1
        if key.startswith("Q:") and receipt.get("cause") == "NO_BOUND_REPLY_ON_CHANNEL" and key.rsplit(":", 1)[1] not in answered:
            entry = silent.setdefault(key.rsplit(":", 1)[1], {"questions": 0, "attempts": 0})
            entry["questions"] += 1
            entry["attempts"] += receipt.get("attempts") or 0
    return {"continuation_required": counts["open"] > 0, "executable": len(ready), "writer_active": held,
            "proven_human_interventions": humans,
            "state": ("NOTHING_OPEN" if counts["open"] == 0 else "EXECUTING" if held else "EXECUTABLE" if ready
                      else "OPEN_NOTHING_EXECUTABLE_HUMAN_NEED_PROVEN" if humans
                      else "OPEN_NOTHING_EXECUTABLE_NO_HUMAN_NEED_PROVEN"),
            "unresolved_liveness_case": stalled and not humans,
            "open_by_carrier_class": dict(sorted(classes.items(), key=lambda kv: str(kv[0]))),
            "asked_nodes_without_any_answer": dict(sorted(silent.items())),
            "requests_without_reply_by_cause": dict(sorted(unanswered.items()))}


PROJECTION_REF = "refs/qikvrt/megast-executor/projection"


class ProjectionRef(Control):
    ref, message = PROJECTION_REF, "qikvrt megast executor projection"


def inventory(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any]) -> dict[str, int]:
    """Every obligation the executor answers for: the backlog and the questions derived from the register."""
    view = backlog.overlay(items, list(receipts.values()))
    still = [it for it in view if it.get("status") != "done"]
    tried = [it for it in still if (receipts.get(it["id"]) or {}).get("item_digest") == backlog.item_digest(it)]
    return {"total": len(view), "done": len(view) - len(still), "open": len(still), "attempted": len(tried),
            "derived": sum(it["id"].startswith("Q:") for it in view)}


def made_here(receipt: Mapping[str, Any]) -> bool:
    return any(adapter.readback_cause == receipt.get("cause") and adapter.attributed(receipt)
               for adapter in EFFECT_ADAPTERS.values())


def fulfilled(items: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any]) -> dict[str, int]:
    """Who fulfilled what (Owner, 28.12.2026: the measure is what gets done without him). A reading or an
    answered question is no productive effect, and `by_commit` was set by an author, not by the executor.
    An effect counts only if the executor made it: the same state brought about by others is a reading."""
    own = backlog.valid_done(items, list(receipts.values()))
    done = [it for it in items if it["id"] in own]
    effects = sum(it.get("runner_handler") in EFFECT_HANDLERS and made_here(receipts[it["id"]]) for it in done)
    questions = sum(it["id"].startswith("Q:") for it in done)
    return {"executor_effects": effects, "executor_questions": questions,
            "executor_readings": len(done) - effects - questions,
            "by_commit": sum(it.get("status") == "done" and it["id"] not in own for it in items)}


def publish(out: Any, seen: Mapping[str, Any], decision: Mapping[str, Any]) -> dict[str, Any]:
    """Put the projection where a page can read it (audit of the Owner, 27.12.2026: the pages showed the
    backlog alone, since `project` only printed). A copy for readers: the executor never reads it back.

    Unchanged content is not written again; `observed_at` then says since when it holds."""
    timeless = lambda body: {**body, "observed_at": None, "decision": {**body.get("decision", {}), "run_id": None}}
    body = {**seen, "epoch": seen["control"]["epoch"], "decision": dict(decision)}
    before = out.head()
    if before is not None and timeless(out.load(before)) == timeless(json.loads(canonical(body))):
        return {"result": "UNCHANGED", "commit": before}
    commit = out.store(body, before)
    out.swap(before, commit)
    return {"result": "PUBLISHED" if out.head() == commit else "SUPERSEDED", "commit": commit}


VIEW_PATH = ROOT / "docs/monitor/operative-view.html"
VIEW_SLOT = '<script type="application/json" id="projection">null</script>'


def render_view(seen: Mapping[str, Any], template: str | None = None) -> str:
    """The projection inside the page for humans: one file, no network access, no own selection."""
    page = VIEW_PATH.read_text(encoding="utf-8") if template is None else template
    if page.count(VIEW_SLOT) != 1:
        raise Hold("VIEW_TEMPLATE_INVALID")
    data = json.dumps(seen, ensure_ascii=False, sort_keys=True).replace("<", "\\u003c")
    return page.replace(VIEW_SLOT, VIEW_SLOT.replace("null", data))


def claim(control: Any, items: Sequence[Mapping[str, Any]], *, run_id: int, attempt: int, main_head: str,
          now: dt.datetime, origin: int | None = None, clock: bool = False) -> dict[str, Any]:
    owner = {"run_id": run_id, "run_attempt": attempt, "origin": origin, "claimed_at": iso(now)}
    before, state = read(control)
    state = state or {"schema": SCHEMA, "epoch": 0, "phase": "IDLE", "failures": 0, "receipts": {}}
    recovered = state["phase"] == "CLAIMED"
    if recovered and now < parse_time(state["lease_expires_at"]) and not owner_finished(control, state["holder"], run_id, attempt):
        return {"work": False, "reason": "ACTIVE_LEASE", "epoch": state["epoch"]}
    failures = state["failures"] + (1 if recovered else 0)
    following = {"schema": SCHEMA, "epoch": state["epoch"] + 1, "failures": failures,
                 "receipts": state["receipts"], "unresolved": dict(state.get("unresolved") or {}), "discovery_required": True}
    interrupted = state.get("unit") if recovered else None
    # A unit of several items is resumed whole once; if it dies again, one of them may be the cause: they part.
    if interrupted and failures <= (MAX_DIRECT_SUCCESSORS if len(interrupted["items"]) == 1 else 1):
        # Continuation, not replacement: the successor takes over the interrupted
        # work unit itself -- the same items with their digests, the same anchor
        # head and the same qualified images -- so obligation identity and state
        # continuity hold across the crash. A unit that keeps crashing is resumed
        # at most MAX_DIRECT_SUCCESSORS times, then re-planned from the backlog.
        if "discovery_catalog" in state:
            following["discovery_catalog"] = state["discovery_catalog"]
        following["probes_owed"] = bool(waiting_items(items, state["receipts"], now))   # the event may have been about them
        following.update(phase="CLAIMED", holder=owner,
                         lease_expires_at=iso(now + LEASE),
                         unit={"items": dict(interrupted["items"]), "main_head": interrupted["main_head"],
                               "images": list(interrupted["images"]), "recovered_from_epoch": state["epoch"],
                               "resumed": True})
        commit = write(control, before, following)
        return {"work": True, "reason": "RESUMED", "epoch": following["epoch"], "control": commit,
                "lease_expires_at": following["lease_expires_at"], "holder": following["holder"],
                "origin_links": origin_links(items, state["receipts"]), **following["unit"]}
    if interrupted:
        following["unresolved"] = with_strikes(state, interrupted["items"], ())
    ready = ready_items(items, state["receipts"], now, clock=clock, limit=None, mechanism=MECHANISM)
    # New work and the readback of an effect do not wait for probes of the outside world. The event that
    # started this claim may have been about something else, though: then the successor owes the probes.
    if any((state["receipts"].get(it["id"]) or {}).get("item_digest") != backlog.item_digest(it)
           or state["receipts"][it["id"]].get("cause") == EFFECT_APPLIED for it in ready):
        following["probes_owed"] = bool(waiting_items(items, state["receipts"], now))
    else:
        ready = ready_items(items, state["receipts"], now, clock=clock, limit=None, mechanism=MECHANISM,
                            woken=woken(control, items, state["receipts"], now))
    ready = isolate(ready, following)
    if not ready and not recovered:
        idle = classify_idle(items, state["receipts"], now)
        # work that an authorized peer could do, but that nothing here hands to it, is not "nothing"
        peers = any(p["id"].startswith("DELEGATE:") for p in idle["proposed_recovery"])
        return {"work": False, "reason": "PEER_OPERATION_WITHOUT_CARRIER" if peers else "NOTHING_EXECUTABLE",
                "epoch": state["epoch"], "idle": idle}  # no write
    images = qualified_images(control, main_head) if ready else []
    if ready:
        if not images:
            raise Hold("NO_QUALIFIED_MEGAST_IMAGE")
        following["discovery_catalog"] = sha256(canonical([items, load_nodes(), load_bindings()]))
        following.update(phase="CLAIMED", holder=owner,
                         lease_expires_at=iso(now + LEASE),
                         unit={"items": {it["id"]: backlog.item_digest(it) for it in ready}, "main_head": main_head,
                               "images": images, "recovered_from_epoch": state["epoch"] if recovered else None})
    else:
        following["phase"] = resting_phase(items, state["receipts"])
    commit = write(control, before, following)
    return {"work": bool(ready), "reason": "CLAIMED" if ready else "ABANDONED_LEASE_RETURNED",
            "epoch": following["epoch"], "control": commit, "lease_expires_at": following.get("lease_expires_at"),
            "holder": following.get("holder"), "origin_links": origin_links(items, state["receipts"]),
            **following.get("unit", {})}


# ------------------------------------------------------------ admission decision

def admission_inputs(item: Mapping[str, Any], *, identity: bool, lease: bool, presented: int, current: int) -> list[int]:
    return [int(item.get("status") == "open"), int(item.get("authorization") == "granted"),
            int(item.get("gate", "none") == "none"),
            int((backlog.origin_reader(item) if item.get("runner_handler") == "origin_readback"
                 else item.get("capability") in backlog.RUNNER_CAPABILITIES) and item.get("runner_handler") in backlog.HANDLERS),
            int(identity), int(lease), presented, current]


def build(source: Path, output: Path, compiler: Sequence[str]) -> Path:
    done = subprocess.run([*compiler, *CFLAGS, str(source), "-o", str(output)], capture_output=True, text=True, timeout=180)
    if done.returncode:
        raise Hold("PROGRAM_BUILD_FAILED: " + done.stderr[-300:])
    return output


def decide(command: Sequence[str], inputs: Sequence[int]) -> dict[str, Any]:
    done = subprocess.run([*command, *map(str, inputs)], capture_output=True, text=True, timeout=60)
    match = re.fullmatch(r"ARCH=(\w+)\nD0=([0-3]) D4=([0-4])\n", done.stdout)
    if done.returncode or match is None:
        raise Hold("ADMISSION_PROGRAM_FAILED")
    return {"arch": match[1], "D0": int(match[2]), "D4": int(match[3])}


# ------------------------------------------------------------ inside the Mega ST

def machine_identity(root: Path, image_root: Path = Path("/opt/qikvrt"), runner: str = "qemu-m68k",
                     selftest: Path = Path("/usr/local/bin/qikvrt-m68k-selftest")) -> dict[str, Any]:
    """The running image is the qualified machine and speaks main's current contract."""
    recorded = (image_root / "runtime/m68k/qikvrt-m68k-selftest.sha256").read_text().split()[0]
    observed = hashlib.sha256(selftest.read_bytes()).hexdigest()
    done = subprocess.run([runner, str(selftest)], capture_output=True, text=True, timeout=60)
    same = {path: (image_root / path).read_bytes() == (root / path).read_bytes() for path in (POLICY, PROBE)}
    ok = (recorded == observed and done.returncode == 0 and done.stdout.startswith("ARCH=MC68000_FAMILY\n")
          and all(same.values()))
    return {"ok": ok, "selftest_sha256": observed, "contract_sources_current": same}


def inside(plan: Mapping[str, Any], root: Path, output: Path) -> dict[str, Any]:
    identity = machine_identity(root)
    result: dict[str, Any] = {"schema": "qikvrt_megast_execution_v1", "epoch": plan["epoch"], "identity": identity,
                              "receipts": []}
    if not identity["ok"]:
        raise Hold("MEGAST_IDENTITY_REJECTED: " + json.dumps(identity, sort_keys=True))
    items = {it["id"]: it for it in all_items(root)}
    context = {"repository": plan["repository"], "api": public_api, "root": root, "main_head": plan["main_head"],
               "origin_links": plan.get("origin_links", {})}
    with tempfile.TemporaryDirectory() as folder:
        program = build(root / KERNEL, Path(folder) / "admission", ["m68k-linux-gnu-gcc", "-m68000", "-static"])
        result["admission_program_sha256"] = sha256(program.read_bytes())
        until = time.monotonic() + UNIT_BUDGET
        for name, digest in plan["items"].items():
            if time.monotonic() >= until:
                break       # not a failure of the unit: what is finished is handed over, the rest stays ready
            item = items.get(name, {})
            inputs = admission_inputs(item, identity=identity["ok"] and bool(item) and backlog.item_digest(item) == digest,
                                      lease=now_utc() < parse_time(plan["lease_expires_at"]),
                                      presented=plan["epoch"], current=plan["epoch"])
            decision = decide(["qemu-m68k", str(program)], inputs)
            receipt = {"item_id": name, "item_digest": digest, "inputs": inputs, "decision": decision}
            if {k: decision[k] for k in ADMITTED} != ADMITTED:
                receipt.update(state="REFUSED", cause="ADMISSION_REFUSED", findings={})
            else:
                # Written before the handler starts: if it takes the machine down, exactly this obligation
                # carries the interruption and its back-off, and the finished ones before it survive.
                receipt.update(state="ATTEMPTED", cause="EXECUTION_INTERRUPTED", findings={}, observed_at=iso(now_utc()))
                checkpoint(output, {**result, "receipts": [*result["receipts"], receipt]})
                try:
                    outcome = limited(lambda: backlog.HANDLERS[item["runner_handler"]](item, context), ITEM_LIMIT)
                    size = len(canonical(outcome.get("findings", {})))
                    if size > FINDINGS_LIMIT:
                        outcome = {"state": "ATTEMPTED", "cause": "FINDINGS_TOO_LARGE", "findings": {"bytes": size}}
                except Exception as exc:  # a handler fault is an attempt, never a result
                    outcome = {"state": "ATTEMPTED", "cause": "HANDLER_TIMEOUT" if isinstance(exc, TimeoutError) else "HANDLER_FAULT",
                               "findings": {"error": f"{type(exc).__name__}: {exc}"[:400]}}
                receipt.update(state=outcome["state"], cause=outcome["cause"], findings=outcome.get("findings", {}))
            receipt["observed_at"] = iso(now_utc())
            result["receipts"].append(receipt)
            checkpoint(output, result)
    return result


def checkpoint(output: Path, result: Mapping[str, Any]) -> None:
    partial = output.with_suffix(".tmp")
    partial.write_bytes(canonical(result) + b"\n")
    partial.replace(output)


def public_api(path: str) -> Any:
    """GitHub read without the gh client, which the image does not contain."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "qikvrt-megast"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request("https://api.github.com/" + path, headers=headers), timeout=60) as reply:
        return json.load(reply)


# ------------------------------------------------------------ activation on the runner

def docker(*arguments: str, timeout: int = 900) -> str:
    done = subprocess.run(["docker", *arguments], capture_output=True, text=True, timeout=timeout)
    if done.returncode:
        raise Hold("DOCKER_FAILED: " + (done.stderr or done.stdout).strip()[-400:])
    return done.stdout


CONTAINER = "qikvrt-megast-unit"


def container_command(reference: str, root: Path, exchange: Path) -> list[str]:
    return ["run", "--rm", f"--name={CONTAINER}-{reference[-12:]}", "--pull=never", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--pids-limit=256", "--memory=2g", "--tmpfs=/tmp:size=256m,mode=1777",
            f"--user={os.getuid()}:{os.getgid()}", "--env=GH_TOKEN", "--env=PYTHONDONTWRITEBYTECODE=1", "--env=HOME=/tmp",
            f"--volume={root}:/work:ro", f"--volume={exchange}:/exchange", "--workdir=/work", "--entrypoint=python3",
            reference, "-B", "tools/qikvrt_megast_executor.py", "inside"]


def execute(plan: Mapping[str, Any], root: Path, exchange: Path, run: Callable[..., str] = docker) -> dict[str, Any]:
    exchange.mkdir(parents=True, exist_ok=True)
    (exchange / "plan.json").write_bytes(canonical(plan))
    output, rejected = exchange / "execution.json", []
    for commit in plan["images"]:
        output.unlink(missing_ok=True)
        digests: list[str] = []
        try:
            run("pull", "--quiet", f"{IMAGE}:{commit}")
            digests = [d.partition("@")[2] for d in json.loads(run("image", "inspect", "--format={{json .RepoDigests}}", f"{IMAGE}:{commit}"))
                       if d.startswith(IMAGE + "@")]
            if len(digests) != 1 or not DIGEST.fullmatch(digests[0]):
                raise Hold("IMAGE_DIGEST_AMBIGUOUS")
            run(*container_command(f"{IMAGE}@{digests[0]}", root, exchange), timeout=CONTAINER_LIMIT)
            result = json.loads(output.read_bytes())
        except (Hold, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            if isinstance(exc, subprocess.TimeoutExpired):  # ends the client only; the machine would go on writing
                try:
                    run("kill", f"{CONTAINER}-{digests[0][-12:]}")
                except (Hold, OSError, subprocess.TimeoutExpired):
                    pass
            try:
                result = json.loads(output.read_bytes())
            except (OSError, ValueError):
                result = {}
            if not result.get("receipts"):      # this machine never worked: the next qualified one takes the unit
                rejected.append({"commit": commit, "reason": f"{type(exc).__name__}: {exc}"[:600]})
                continue
            # It worked and then died. Its finished receipts go to the independent verification like any
            # others; nothing is counted here, and no other machine repeats them.
            result["interrupted"] = f"{type(exc).__name__}: {exc}"[:600]
        result["image"] = {"commit": commit, "digest": digests[0], "rejected_predecessors": rejected}
        output.write_bytes(canonical(result) + b"\n")
        return result
    raise Hold("NO_MEGAST_ACTIVATED: " + json.dumps(rejected))


# ------------------------------------------------------------ independent verification

def registry_digest(commit: str) -> str:
    with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{IMAGE_PATH}:pull", timeout=60) as reply:
        token = json.load(reply)["token"]
    request = urllib.request.Request(f"https://ghcr.io/v2/{IMAGE_PATH}/manifests/{commit}", headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.oci.image.index.v1+json, "
        "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return sha256(reply.read())


def effect_protocol(receipt: Mapping[str, Any], evidence: Mapping[str, Any], subject: str) -> dict[str, Any]:
    """EAP for exactly this obligation; its state is the engine's, never set here."""
    from src import qikvrt_effect_ack as eap
    payload, reference = canonical(receipt), sha256(canonical(evidence))
    verified = evidence["verified"]
    result = eap.effect_ack_sync(eap.EffectAckRequest(
        protocol_root_id=subject, input_id=subject + ":" + receipt["item_id"], payload=payload, transport_ack=True,
        declared_input_hash=sha256(payload), origin_checked=evidence["origin"], context_checked=evidence["context"],
        semantics_reconstructed=evidence["decision"], effect_anticipated=evidence["decision"],
        risk_classified=True, risk_level=eap.RiskLevel.LOW, responsibility_assigned=True,
        responsibility_owner="Ingolf Lohmann", policy_allows_release=verified,
        connection_decision=eap.ConnectionDecision.RELEASE if verified else eap.ConnectionDecision.CONTINUE,
        reasons=(("EFFECT_REOBSERVED_ON_PUBLIC_SURFACE" if receipt["cause"] in
                  {adapter.readback_cause for adapter in EFFECT_ADAPTERS.values()}
                  else "READ_ONLY_OBLIGATION_REOBSERVED"),) if verified else ("REOBSERVATION_INCOMPLETE",),
        evidence_refs=(reference,), required_evidence_refs=(reference,)))
    eap.verify_protocol(result.protocol)
    return result.to_dict()


def verify(control: Any, plan: Mapping[str, Any], execution: Mapping[str, Any], root: Path, *,
           digest_of: Callable[[str], str] = registry_digest, context: Mapping[str, Any] | None = None) -> dict[str, Any]:
    head, state = read(control)
    if head != plan["control"] or state["phase"] != "CLAIMED" or state["epoch"] != plan["epoch"]:
        raise Hold("STALE_FENCING_EPOCH")
    if execution.get("epoch") != state["epoch"]:
        raise Hold("EXECUTION_NOT_OF_THIS_EPOCH")
    image = execution["image"]
    origin = image["commit"] in state["unit"]["images"] and digest_of(image["commit"]) == image["digest"]
    items = {it["id"]: it for it in all_items(root)}
    context = {"repository": plan["repository"], "api": public_api, "root": root,
               "main_head": state["unit"]["main_head"], **(context or {}),
               "origin_links": origin_links(list(items.values()), state["receipts"])}
    executed = {r["item_id"]: r for r in execution["receipts"]}
    if len(executed) != len(execution["receipts"]) or not set(executed) <= set(state["unit"]["items"]):
        raise Hold("EXECUTION_RECEIPT_IDENTITY_MISMATCH")
    results = {}
    with tempfile.TemporaryDirectory() as folder:
        program = build(root / KERNEL, Path(folder) / "admission", ["gcc"])
        def judge(name: str, digest: str) -> dict[str, Any]:
            receipt = executed[name]
            item = items.get(name, {})
            bound = bool(item) and backlog.item_digest(item) == digest == receipt["item_digest"]
            inputs = admission_inputs(item, identity=bound, lease=True, presented=plan["epoch"], current=state["epoch"])
            native = decide([str(program)], inputs)
            decision = (receipt["inputs"] == inputs and receipt["decision"]["arch"] == "MC68000_FAMILY"
                        and all(receipt["decision"][k] == native[k] == ADMITTED[k] for k in ADMITTED))
            effect: dict[str, Any] = {"same": False}
            if origin and bound and decision and receipt["state"] == "DONE":
                effect = backlog.reobserve(item, receipt, context)
            evidence = {"origin": origin, "context": bound, "decision": decision, "effect": effect,
                        "verified": origin and bound and decision and receipt["state"] == "DONE" and effect["same"] is True}
            if (origin and bound and decision and item.get("runner_handler") in EFFECT_HANDLERS
                    and receipt["cause"] == "EFFECT_PREPARED"):
                try:    # a second machine has to find the same preparation before anything is changed
                    again = backlog.HANDLERS[item["runner_handler"]](item, context)
                    evidence["prepared"] = all(again[k] == receipt[k] for k in ("state", "cause", "findings"))
                except Exception:
                    evidence["prepared"] = False
            protocol = effect_protocol(receipt, evidence, f"megast:{plan['repository']}:{plan['epoch']}")
            done = evidence["verified"] and protocol["ordinary_release"]
            return {"receipt": receipt, "evidence": evidence, "effect_ack": protocol,
                    "state": "DONE" if done else "ATTEMPTED"}

        for name, digest in state["unit"]["items"].items():
            if name not in executed:
                continue
            try:
                results[name] = limited(lambda: judge(name, digest), ITEM_LIMIT)
            except Exception as exc:    # no judgement on this one: it stays unresolved, the others keep theirs
                print(json.dumps({"item": name, "unresolved": f"{type(exc).__name__}: {exc}"[:300]}), file=sys.stderr)
    return {"schema": "qikvrt_megast_verification_v1", "epoch": state["epoch"], "control": head, "image": image,
            "results": results, "general_effect_ack_done": False,
            **({"interrupted": execution["interrupted"]} if execution.get("interrupted") else {})}


# ------------------------------------------------------------ the one admitted effect

RELEASE_IDENTITY = ("id", "tag_name", "target_commitish", "name", "draft", "prerelease", "published_at")


def apply_release_description(control: Any, plan: Mapping[str, Any], state: Mapping[str, Any],
                              item: Mapping[str, Any], receipt: dict[str, Any], now: dt.datetime) -> None:
    """REL2-specific change, never a generic permission to modify a provider.

    Readbacks local to this adapter do not spend the shared control-ref retry budget.
    Store the attempt before the PATCH in the returned receipt; after ambiguous
    transport only read, never repeat a PATCH within this epoch.
    """
    started = time.monotonic()
    prefix = f"repos/{plan['repository']}/"
    get = lambda path: control.api.call("GET", path.removeprefix(prefix))
    ready = limited(lambda: backlog.HANDLERS[item["runner_handler"]](
        item, {"repository": plan["repository"], "api": get}), ITEM_LIMIT)
    if (ready["cause"], ready["findings"]) != ("EFFECT_PREPARED", receipt["findings"]):
        receipt["cause"] = "EFFECT_PREPARATION_OUTDATED"
        return
    path = f"releases/{int(ready['findings']['release_id'])}"
    before, latest = limited(lambda: (get(path), get("releases/latest")["id"]), ITEM_LIMIT)
    target = backlog.release_description(item["runner_args"], plan["repository"])
    applied = {"operation": f"PATCH {path} body", "epoch": plan["epoch"], "run_id": state["holder"]["run_id"],
               "at": iso(now_utc()), "before_sha256": backlog._text_sha256(before["body"]), "before_body": before["body"]}
    if applied["before_sha256"] != item["runner_args"]["replaces_sha256"] or control.head() != plan["control"]:
        receipt["cause"] = "EFFECT_PREPARATION_OUTDATED"
        return
    if now + dt.timedelta(seconds=time.monotonic() - started) >= parse_time(state["lease_expires_at"]) - EFFECT_MARGIN:
        receipt["cause"] = "EFFECT_LEASE_MARGIN_INSUFFICIENT"
        return
    receipt["applied"] = applied
    try:
        control.api.call("PATCH", path, {"body": target})
    except RuntimeError as exc:
        applied["error"] = str(exc)[:200]
    # If this GET fails, the dispatcher preserves the ambiguous attempt and
    # continues with unrelated verified obligations.
    after, latest_after = limited(lambda: (get(path), get("releases/latest")["id"]), ITEM_LIMIT)
    applied.update(after_sha256=backlog._text_sha256(after["body"]),
                   only_the_description_changed=all(after.get(k) == before.get(k) for k in RELEASE_IDENTITY)
                   and [x["id"] for x in after["assets"]] == [x["id"] for x in before["assets"]]
                   and latest_after == latest)
    applied["confirmed"] = applied["after_sha256"] == backlog._text_sha256(target) and applied["only_the_description_changed"]
    receipt["cause"] = EFFECT_APPLIED if applied["confirmed"] else "EFFECT_UNCONFIRMED"


# ------------------------------------------------------------ the admitted source writer

candidate = backlog.candidate
INTEGRITY_FILES = ("REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt")
CANDIDATE_TESTS = (("qikvrt_ci.yml", lambda branch, number: {"ref": branch}),
                   ("qikvrt_requested_review_executor.yml", lambda branch, number: {"ref": "main", "inputs": {"pr": str(number)}}))
_GENERATE = ("import pathlib, sys\nsys.path.insert(0, sys.argv[1])\nfrom tools import qikvrt_integrity as i\n"
             "raise SystemExit(0 if getattr(i, sys.argv[3])(pathlib.Path(sys.argv[2])).ok else 1)")


def candidate_tree(root: Path, base: str, contents: Mapping[str, bytes | None],
                   modes: Mapping[str, str]) -> tuple[dict[str, bytes], str]:
    """The generated integrity files and the tree of `base` with `contents`, from a throw-away work tree.

    The candidate's bytes are written and hashed, never run: the integrity tool is the one of the
    checkout (`root`), which tools/qikvrt_source_candidate.py does not let a candidate touch."""
    def git(*arguments: str, at: Path = root) -> str:
        done = subprocess.run(["git", "-C", str(at), *arguments], capture_output=True, text=True, timeout=300)
        if done.returncode:
            raise RuntimeError(f"git {arguments[0]}: {(done.stderr or done.stdout).strip()[-200:]}")
        return done.stdout.strip()

    if git("rev-parse", "HEAD") != base:
        raise RuntimeError("CHECKOUT_IS_NOT_THE_PREPARED_BASE")
    with tempfile.TemporaryDirectory() as folder:
        tree = Path(folder) / "tree"
        git("worktree", "add", "--detach", str(tree), base)
        try:
            inside_tree = tree.resolve()
            for path, data in contents.items():
                target = tree / path
                existing = target.parent
                while not existing.exists():
                    existing = existing.parent
                if target.is_symlink() or not existing.resolve().is_relative_to(inside_tree):
                    raise RuntimeError("PATH_LEAVES_THE_WORK_TREE " + path)
                if data is None:
                    target.unlink()
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(0o755 if modes.get(path) == "100755" else 0o644)
            for action in ("generate", "generate", "verify"):
                git("add", "-A", at=tree)
                done = subprocess.run([sys.executable, "-I", "-B", "-c", _GENERATE, str(root), str(tree), action],
                                      capture_output=True, text=True, timeout=300)
                if done.returncode:
                    raise RuntimeError(f"integrity {action}: {(done.stderr or done.stdout).strip()[-200:]}")
            git("add", "-A", at=tree)
            return {name: (tree / name).read_bytes() for name in INTEGRITY_FILES}, git("write-tree", at=tree)
        finally:
            subprocess.run(["git", "-C", str(root), "worktree", "remove", "--force", str(tree)], capture_output=True)


def apply_source_candidate(control: Any, plan: Mapping[str, Any], state: Mapping[str, Any],
                           item: Mapping[str, Any], receipt: dict[str, Any], now: dt.datetime, *,
                           build: Callable[..., tuple[dict[str, bytes], str]] | None = None) -> None:
    """The candidate's own, narrow right to write source (Owner, 28.12.2026), used once and gone with the lease.

    Bound to: the work item and the peer of the obligation, the exact comment and diff by digest, the
    admitted paths, the exact head and tree of main, this epoch's lease. It creates one new branch
    megast/candidate/<comment>-<digest> with one commit and opens its pull request. It never moves an
    existing ref and never merges: tests, review gate and integration queue decide as for every pull
    request. A branch that exists is only read, so an unclear attempt is never repeated."""
    started = time.monotonic()
    repository = plan["repository"]
    prefix = f"repos/{repository}/"
    get = lambda path: control.api.call("GET", path.removeprefix(prefix))
    context = {"repository": repository, "api": get, "main_head": plan["main_head"]}
    ready = limited(lambda: backlog.HANDLERS[item["runner_handler"]](item, context), ITEM_LIMIT)
    prepared = (ready.get("findings") or {}).get("prepared") or {}
    branch = str(prepared.get("branch") or "")
    if ((ready["cause"], ready["findings"]) != ("EFFECT_PREPARED", receipt["findings"])
            or not branch.startswith(candidate.BRANCH_PREFIX) or control.head() != plan["control"]):
        receipt["cause"] = "EFFECT_PREPARATION_OUTDATED"
        return
    applied: dict[str, Any] = {"operation": f"create refs/heads/{branch} and open its pull request", "epoch": plan["epoch"],
                               "run_id": state["holder"]["run_id"], "at": iso(now_utc()), "branch": branch,
                               "comment": prepared["comment"], "patch_sha256": prepared["patch_sha256"]}
    late = lambda: now + dt.timedelta(seconds=time.monotonic() - started) >= parse_time(state["lease_expires_at"]) - EFFECT_MARGIN
    if prepared["kind"] == "integration":
        comment = get(f"issues/comments/{int(prepared['comment'])}")
        found = backlog.trusted_candidates([comment], item["runner_args"])
        head, root_tree, tree = backlog._main_tree(context, get)
        read = lambda sha: base64.b64decode(get(f"git/blobs/{sha}")["content"])
        judged = candidate.qualify(found[0][1], tree, read, candidate.EFFECT_HANDLERS) if found else {"state": "REFUSED"}
        if (not found or hashlib.sha256(found[0][1]).hexdigest() != prepared["patch_sha256"]
                or candidate.text_sha256(comment["body"]) != prepared["body_sha256"]
                or f"/issues/{int(item['runner_args']['issue'])}" not in comment.get("issue_url", "")
                or (head, root_tree) != (prepared["base"], prepared["base_tree"])
                or get("git/ref/heads/main")["object"]["sha"] != head
                or judged["state"] != "QUALIFIED" or judged["files"] != prepared["files"]):
            receipt["cause"] = "EFFECT_PREPARATION_OUTDATED"
            return
        entry = candidate.readback_item(prepared["comment"], prepared["patch_sha256"], judged["files"])
        contents = dict(judged["contents"])
        contents[candidate.BACKLOG] = candidate.with_readback(
            contents[candidate.BACKLOG] if contents.get(candidate.BACKLOG) is not None else read(tree[candidate.BACKLOG][1]), entry)
        modes = {**{path: tree[path][0] for path in contents if path in tree}, **{f["path"]: f["mode"] for f in judged["files"]}}
        generated, expected = (build or candidate_tree)(ROOT, head, contents, modes)
        if late():
            receipt["cause"] = "EFFECT_LEASE_MARGIN_INSUFFICIENT"
            return
        entries = []    # objects no ref points to yet: making them again changes nothing
        for path, data in {**contents, **generated}.items():
            blob = None if data is None else control.call(
                "POST", "git/blobs", {"content": base64.b64encode(data).decode(), "encoding": "base64"})["sha"]
            if data is not None and blob != candidate.blob_id(data):
                raise RuntimeError("BLOB_IS_NOT_THE_COMPUTED_ONE " + path)
            entries.append({"path": path, "mode": modes.get(path, "100644"), "type": "blob", "sha": blob})
        made = control.call("POST", "git/trees", {"base_tree": root_tree, "tree": entries})["sha"]
        if made != expected:
            receipt["cause"] = "EFFECT_TREE_MISMATCH"
            return
        message = (f"candidate(#{int(item['runner_args']['issue'])}): integrate repair candidate {int(prepared['comment'])}\n\n"
                   f"Diff SHA-256 {prepared['patch_sha256']}, applied without tolerance on {head}.\n"
                   f"Written by the Mega ST executor, epoch {plan['epoch']}, run {state['holder']['run_id']}. No session wrote this commit.\n")
        commit = control.call("POST", "git/commits", {"message": message, "tree": made, "parents": [head]})["sha"]
        if control.head() != plan["control"]:
            receipt["cause"] = "EFFECT_PREPARATION_OUTDATED"
            return
        applied.update(commit=commit, tree=made, base=head, readback=entry["id"])
        receipt["applied"] = applied     # stored before the write: after an unclear answer only read
        try:
            control.api.call("POST", "git/refs", {"ref": f"refs/heads/{branch}", "sha": commit})
        except RuntimeError as exc:
            applied["error"] = str(exc)[:200]
        if get(f"git/ref/heads/{branch}")["object"]["sha"] != commit:
            applied["confirmed"] = False
            receipt["cause"] = "EFFECT_UNCONFIRMED"
            return
    else:
        receipt["applied"] = applied
    issue = int(item["runner_args"]["issue"])
    body = (f"Gehört zu Arbeitsauftrag #{issue}. Vom Mega-ST-Executor übernommen, nicht von einer Sitzung.\n\n"
            f"- **Kandidat:** https://github.com/{repository}/issues/{issue}#issuecomment-{int(prepared['comment'])}\n"
            f"- **Diff:** SHA-256 `{prepared['patch_sha256']}`, ohne Toleranz angewendet\n"
            f"- **Übernahme:** Epoche {plan['epoch']}, Lauf {state['holder']['run_id']}, Control `{plan['control']}`\n"
            f"- **Nachlesen auf main:** Verpflichtung `CAND:{int(prepared['comment'])}` ist im Backlog eingetragen\n\n"
            "Die Integritätsdateien sind neu erzeugt. Tests, Freigabetor und Integrationsschlange entscheiden wie bei jedem Pull Request.\n\n"
            "Keine unabhängige Prüfung: Der Executor hat Herkunft, Prüfsummen, Pfade und Anwendbarkeit geprüft, nicht den Inhalt.\n")
    try:
        control.api.call("POST", "pulls", {"title": f"candidate(#{issue}): Reparaturkandidat {int(prepared['comment'])} übernehmen",
                                           "head": branch, "base": "main", "body": body, "draft": False})
    except RuntimeError as exc:
        applied["pull_request_error"] = str(exc)[:200]
    pulls = get(f"pulls?head={repository.split('/')[0]}:{branch}&state=open&per_page=5")
    applied["confirmed"] = bool(pulls) and pulls[0]["head"]["sha"] == applied.get("commit", pulls[0]["head"]["sha"])
    if applied["confirmed"]:
        applied["pull_request"] = pulls[0]["number"]
        for workflow, body_of in CANDIDATE_TESTS:   # a token push starts no workflow; the tests are started explicitly
            try:
                control.api.call("POST", f"actions/workflows/{workflow}/dispatches", body_of(branch, pulls[0]["number"]))
            except RuntimeError as exc:
                applied.setdefault("dispatch_refused", []).append(f"{workflow}: {exc}"[:160])
    receipt["cause"] = EFFECT_APPLIED if applied["confirmed"] else "EFFECT_UNCONFIRMED"


def source_candidate_attributed(receipt: Mapping[str, Any]) -> bool:
    return (receipt.get("applied") or {}).get("confirmed") is True


def release_description_attributed(receipt: Mapping[str, Any]) -> bool:
    applied = receipt.get("applied") or {}
    return (applied.get("confirmed") is True
            and applied.get("after_sha256") == (receipt.get("findings") or {}).get("body_sha256") is not None)


class EffectAdapter(NamedTuple):
    """An explicitly admitted implementation, including its effect attribution.

    Each new operation must add reviewed code, an exact authorization and an
    independent observation contract; a backlog entry alone grants no write.
    """
    apply: Callable[..., None]
    readback_cause: str
    attributed: Callable[[Mapping[str, Any]], bool]


EFFECT_ADAPTERS = {"release_description": EffectAdapter(
    apply_release_description, "RELEASE_DESCRIPTION_PUBLICLY_VISIBLE", release_description_attributed),
    "source_candidate": EffectAdapter(apply_source_candidate, "CANDIDATE_IN_FLIGHT", source_candidate_attributed)}
assert tuple(EFFECT_ADAPTERS) == candidate.EFFECT_HANDLERS
EFFECT_HANDLERS = frozenset(EFFECT_ADAPTERS)


def valid_preparation(result: Mapping[str, Any], name: str, digest: str, subject: str) -> bool:
    from src import qikvrt_effect_ack as eap
    try:
        r, evidence, ack = result["receipt"], result["evidence"], result["effect_ack"]
        protocol = eap.ResponsibilityProtocol.from_dict(ack["responsibility_protocol"])
        eap.verify_protocol(protocol)
        return (r["item_id"] == name and r["item_digest"] == digest and r["state"] == "ATTEMPTED"
                and result["state"] == "ATTEMPTED" and r["cause"] == "EFFECT_PREPARED"
                and all(evidence.get(k) is True for k in ("origin", "context", "decision", "prepared"))
                and evidence.get("verified") is False and ack.get("ordinary_release") is False
                and protocol.state is eap.EffectState.EFFECT_ACK_CONTINUE
                and protocol.input_id == subject + ":" + name
                and protocol.input_hash == sha256(canonical(r))
                and protocol.evidence_refs == (sha256(canonical(evidence)),))
    except (KeyError, TypeError, ValueError, eap.ProtocolIntegrityError):
        return False


def apply_effect(control: Any, plan: Mapping[str, Any], verification: Mapping[str, Any],
                 items: Sequence[Mapping[str, Any]], now: dt.datetime) -> dict[str, Any]:
    """The generalized cycle: confirmed preparation, fenced operation adapter,
    independently reobserved result in a successor epoch. Never release on apply.
    """
    out = json.loads(canonical(verification))
    index = {it["id"]: it for it in items}
    for name, result in out["results"].items():
        item, receipt = index.get(name, {}), result["receipt"]
        adapter = EFFECT_ADAPTERS.get(item.get("runner_handler"))
        if adapter is None or receipt["cause"] != "EFFECT_PREPARED":
            continue
        # These are shared control-plane gates and deliberately outside the adapter exception boundary.
        head, state = read(control)
        digest = backlog.item_digest(item)
        if (head != plan["control"] or head != out["control"] or state["phase"] != "CLAIMED" or state["epoch"] != plan["epoch"]
                or out.get("epoch") != state["epoch"] or state["unit"]["items"].get(name) != digest or item.get("status") != "open"
                or not backlog.runner_executable(item) or now + EFFECT_MARGIN >= parse_time(state["lease_expires_at"])
                or not valid_preparation(result, name, digest, f"megast:{plan['repository']}:{state['epoch']}")):
            continue
        try:
            adapter.apply(control, plan, state, item, receipt, now)
        except Hold:
            raise   # shared fencing/control-plane failure is not an adapter failure
        except Exception as exc:
            # One provider operation failed; do not throw away other obligations or
            # the evidence of a possibly issued effect. No completion is minted here.
            if receipt.get("applied") is not None:
                receipt["applied"].update(confirmed=False, readback_error=f"{type(exc).__name__}: {exc}"[:200])
                receipt["cause"] = "EFFECT_UNCONFIRMED"
            else:
                receipt["cause"] = "EFFECT_ADAPTER_UNAVAILABLE"
                receipt["adapter_error"] = f"{type(exc).__name__}: {exc}"[:200]
    return out


# ------------------------------------------------------------ release

def check_completion(result, name, digest, subject):
    """Treat the verify handoff as data. Bind the actual EAP to this receipt and observation."""
    from src import qikvrt_effect_ack as eap
    r, evidence, ack = result["receipt"], result["evidence"], result["effect_ack"]
    try:
        p = eap.ResponsibilityProtocol.from_dict(ack["responsibility_protocol"])
        eap.verify_protocol(p)
    except (KeyError, TypeError, ValueError, eap.ProtocolIntegrityError) as exc:
        raise Hold("INVALID_COMPLETION_PROTOCOL") from exc
    if not (r.get("item_id") == name and r.get("item_digest") == digest and r.get("state") == "DONE"
            and all(evidence.get(k) is True for k in ("verified", "origin", "context", "decision"))
            and evidence.get("effect", {}).get("same") is True and ack.get("ordinary_release") is True
            and p.state is eap.EffectState.EFFECT_ACK_DONE and p.input_id == subject + ":" + name
            and p.input_hash == sha256(canonical(r)) and p.evidence_refs == (sha256(canonical(evidence)),)):
        raise Hold("COMPLETION_SUBJECT_MISMATCH")


def stored_completion(receipt: Mapping[str, Any]) -> bool:
    """The bindings of check_completion, read again from a receipt as the control state keeps it: the
    protocol verifies (`verify_protocol`), says EFFECT_ACK_DONE for this obligation in its epoch, and names
    exactly the evidence stored beside it. The handoff receipt itself is not kept, so its input hash is
    not compared again; that happened once, in check_completion, before the receipt was stored."""
    from src import qikvrt_effect_ack as eap
    try:
        evidence, ack = receipt["evidence"], receipt["effect_ack"]
        p = eap.ResponsibilityProtocol.from_dict(ack["responsibility_protocol"])
        eap.verify_protocol(p)
        return (receipt["state"] == "DONE" and ack.get("state") == "EFFECT_ACK_DONE" and ack.get("ordinary_release") is True
                and all(evidence.get(k) is True for k in ("verified", "origin", "context", "decision"))
                and evidence.get("effect", {}).get("same") is True
                and p.state is eap.EffectState.EFFECT_ACK_DONE
                and p.input_id.endswith(f":{receipt['epoch']}:{receipt['item_id']}")
                and p.evidence_refs == (sha256(canonical(evidence)),))
    except (KeyError, TypeError, ValueError, AttributeError, eap.ProtocolIntegrityError):
        return False


def discovery_frontier(items, receipts, now, nodes, bindings):
    """Use the same admission predicates as claim, including gates and back-off."""
    view = backlog.overlay(items, list(receipts.values()))
    idle = classify_idle(items, receipts, now, nodes=nodes, bindings=bindings)
    return {"open": sorted(it["id"] for it in view if it.get("status") != "done"),
            "ready": [it["id"] for it in ready_items(items, receipts, now, nodes=nodes, limit=None)],
            "waiting": waiting_items(items, receipts, now, nodes),
            "possibilities": idle["proposed_recovery"], "cycles": idle["cycles"],
            "capabilities": sorted(established(view) | reachable_capabilities(observe_nodes(nodes, view)))}


def discover_after_release(items, previous, receipts, now, claim_ref, main_head, epoch, *,
                           nodes=None, bindings=None):
    """One atomic post-state for a batch. For each cause, remove just that
    completion and recompute to distinguish joint prerequisites from coincidences."""
    nodes = load_nodes() if nodes is None else nodes
    bindings = load_bindings() if bindings is None else bindings
    now = parse_time(iso(now))  # replay the identical retry boundary
    post = discovery_frontier(items, receipts, now, nodes, bindings)
    causes = {}
    for name, r in sorted(receipts.items()):
        if r.get("epoch") != epoch or r["state"] != "DONE":
            continue
        without = dict(receipts)
        without.pop(name)
        if name in previous:
            without[name] = previous[name]
        prior = discovery_frontier(items, without, now, nodes, bindings)
        causes[name] = {"receipt": sha256(canonical(r)),
                        "enabled": sorted(set(post["ready"]) - set(prior["ready"])),
                        "opened": sorted(set(post["capabilities"]) - set(prior["capabilities"])),
                        "proposed": [p["id"] for p in post["possibilities"] if p not in prior["possibilities"]]}
    return {"schema": "qikvrt_completion_discovery_v1", "claim": claim_ref, "epoch": epoch,
            "main_head": main_head, "observed_at": iso(now), "causes": causes, "frontier": post,
            "catalog": sha256(canonical([items, nodes, bindings])), "grants_execution": False}


def verify_discovery(state, claim_ref, main_head):
    """Check all and only new completions against the immutable claim and receipt bytes."""
    scan = state.get("discovery")
    done = {k: r for k, r in state["receipts"].items()
            if r.get("epoch") == state["epoch"] and r.get("state") == "DONE"}
    if not done:
        return scan is None
    if (not isinstance(scan, dict) or not isinstance(scan.get("causes"), dict)
            or not isinstance(scan.get("frontier"), dict)
            or not all(isinstance(scan["frontier"].get(k), list) for k in
                       ("open", "ready", "waiting", "possibilities", "cycles", "capabilities"))):
        return False
    return (scan.get("schema") == "qikvrt_completion_discovery_v1"
            and scan.get("grants_execution") is False and scan.get("claim") == claim_ref
            and scan.get("epoch") == state["epoch"] and scan.get("main_head") == main_head
            and state.get("discovery_digest") == sha256(canonical(scan))
            and set(scan["causes"]) == set(done)
            and all(isinstance(scan["causes"][k], dict)
                    and scan["causes"][k].get("receipt") == sha256(canonical(r))
                    and r.get("main_head") == main_head for k, r in done.items()))


def release(control: Any, plan: Mapping[str, Any], verification: Mapping[str, Any] | None,
            items: Sequence[Mapping[str, Any]], now: dt.datetime) -> dict[str, Any]:
    head, state = read(control)
    if head != plan["control"] or state["phase"] != "CLAIMED" or state["epoch"] != plan["epoch"]:
        raise Hold("STALE_FENCING_EPOCH")
    receipts = dict(state["receipts"])
    current = {it["id"]: backlog.item_digest(it) for it in items}
    answered: list[str] = []
    if verification is not None:
        if verification.get("control") != head or verification.get("epoch") != state["epoch"]:
            raise Hold("VERIFICATION_NOT_OF_THIS_EPOCH")
        answered = list(verification["results"])
        for name, result in verification["results"].items():
            digest = state["unit"]["items"][name]
            if result["state"] == "DONE":
                if current.get(name) != digest:
                    raise Hold("DISCOVERY_CATALOG_DRIFT")
                check_completion(result, name, digest, f"megast:{plan['repository']}:{state['epoch']}")
            prior = receipts.get(name)
            attempts = prior["attempts"] if prior and prior["item_digest"] == digest else 0
            receipts[name] = {"schema": backlog.RECEIPT_SCHEMA, "item_id": name, "item_digest": digest,
                              "state": result["state"], "cause": result["receipt"]["cause"], "attempts": attempts + 1,
                              "observed_at": iso(now), "epoch": state["epoch"], "run_id": state["holder"]["run_id"],
                              "main_head": state["unit"]["main_head"], "image": verification["image"]["digest"],
                              "decision": result["receipt"]["decision"], "findings": result["receipt"]["findings"],
                              "evidence": result["evidence"], "effect_ack": result["effect_ack"],
                              "mechanism": MECHANISM,
                              # an outcome that the independent look did not confirm is no observation either
                              "observed": result["receipt"]["cause"] not in UNOBSERVED
                              and (result["receipt"]["state"] != "DONE" or result["state"] == "DONE")}
            if name == "R3.4" and result["state"] == "ATTEMPTED":
                receipts[name]["inventory_scope"] = inventory_scope(os.environ)
            # who made the effect stays bound to the obligation until its readback fulfils it
            applied = result["receipt"].get("applied") or (prior.get("applied") if prior and prior["item_digest"] == digest else None)
            if applied:
                receipts[name]["applied"] = applied
            if result["receipt"].get("adapter_error"):
                receipts[name]["adapter_error"] = result["receipt"]["adapter_error"]
    # `failures` counts units in a row without a single result; who caused it is told by the strikes.
    failures = 0 if answered else state["failures"] + 1
    unresolved = with_strikes(state, state["unit"]["items"], answered)
    following = {"schema": SCHEMA, "epoch": state["epoch"], "phase": resting_phase(items, receipts),
                 "failures": failures, "receipts": receipts, "unresolved": unresolved, "discovery_required": True}
    if verification is not None and verification.get("interrupted"):
        following["execution_interruption"] = {
            "epoch": state["epoch"], "run_id": state["holder"]["run_id"], "failure": verification["interrupted"],
            "missing_receipts": sorted(set(state["unit"]["items"]) - set(answered)), "received": sorted(answered)}
    if any(r["state"] == "DONE" and r.get("epoch") == state["epoch"] for r in receipts.values()):
        nodes, bindings = load_nodes(), load_bindings()
        scan = discover_after_release(items, state["receipts"], receipts, now, head,
                                      state["unit"]["main_head"], state["epoch"], nodes=nodes, bindings=bindings)
        if state.get("discovery_catalog", scan["catalog"]) != scan["catalog"]:
            raise Hold("DISCOVERY_CATALOG_DRIFT")
        # Retain exactly the public inputs for independent replay even after main moves.
        following.update(discovery=scan, discovery_digest=sha256(canonical(scan)),
                         discovery_inputs=[items, nodes, bindings])
        following_ids = set(scan["frontier"]["ready"])
    else:
        following_ids = {it["id"] for it in ready_items(items, receipts, now, limit=None)}
    # What failed alone or observed nothing too often waits for the next event; ready work without that history does not.
    more = any(strikes(following, k, current[k]) < MAX_DIRECT_SUCCESSORS
               and not ((receipts.get(k) or {}).get("observed") is False and receipts[k]["item_digest"] == current[k]
                        and receipts[k]["attempts"] >= MAX_DIRECT_SUCCESSORS) for k in following_ids)
    if not verify_discovery(following, head, state["unit"]["main_head"]):
        raise Hold("DISCOVERY_INCOMPLETE")
    commit = write(control, head, following)
    return {"state": "RELEASED", "control": commit, "epoch": state["epoch"], "failures": failures,
            "done": sorted(backlog.valid_done(items, list(receipts.values()))),
            "successor": (more or state.get("probes_owed") is True) and failures < MAX_DIRECT_SUCCESSORS + backlog.MAX_ITEMS_PER_RUN}


# ------------------------------------------------------------ command line

MAX_HANDOFF = 90_000  # one environment variable; jobs hand over by job outputs


def receive(folder: Path, name: str) -> Any:
    raw = os.environ.get("QIKVRT_" + name.upper(), "")
    if not raw:
        return None
    value = json.loads(base64.b64decode(raw, validate=True))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_bytes(canonical(value) + b"\n")
    return value


def fitting(value: Any) -> Any:
    """Several results that are too large together: the largest ones wait for the next unit, alone if need be."""
    results = value.get("results") or {}
    while len(results) > 1 and len(canonical(value)) * 4 / 3 + 4 > MAX_HANDOFF:
        results.pop(max(results, key=lambda k: len(canonical(results[k]))))
    receipts = value.get("receipts") or []
    while isinstance(receipts, list) and len(receipts) > 1 and len(canonical(value)) * 4 / 3 + 4 > MAX_HANDOFF:
        receipts.remove(max(receipts, key=lambda r: len(canonical(r))))
    return value


def hand_over(folder: Path, name: str, value: Any, **more: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_bytes(canonical(value) + b"\n")
    raw = base64.b64encode(canonical(value)).decode()
    if len(raw) > MAX_HANDOFF:
        raise Hold("HANDOFF_TOO_LARGE")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        for key, text in {name: raw, **more}.items():
            print(f"{key}={text}", file=stream)


def inventory_scope(env):
    name, pin = env.get("IONOS_BINDING_SECRET_NAME", ""), env.get("IONOS_BINDING_SHA256", "")
    if (re.fullmatch(r"IONOS_[A-Z0-9_]*BINDING[A-Z0-9_]*", name)
            and re.fullmatch("[0-9a-f]{64}", pin) and pin != "0"*64):
        return sha256(canonical([name, pin]))
    return None


def request_inventory(control, plan, released, env):
    """Dispatch only the existing read-only job once for a newly persisted R3.4 demand.

    The release runner receives two public references, never the binding or token.
    No retry on an ambiguous POST. The verified response, not dispatch, wakes R3.4.
    """
    if "R3.4" not in plan.get("items", {}) or plan.get("repository") != "ingolf-lohmann/qik-vrt":
        return "NOT_SELECTED"
    if released.get("state") != "RELEASED" or control.head() != released["control"]:
        return "STALE_RELEASE"
    state = control.load(released["control"])
    r = state["receipts"].get("R3.4", {})
    if (r.get("epoch") != state["epoch"] or state["epoch"] != plan["epoch"]
            or r.get("state") != "ATTEMPTED" or r.get("cause") != "ORIGIN_AUTHENTICATED_INVENTORY_REQUIRED"
            or r.get("item_digest") != plan["items"]["R3.4"] or r.get("main_head") != plan["main_head"]
            or r.get("run_id") != plan["holder"]["run_id"] or plan["holder"]["run_attempt"] != 1):
        return "NO_NEW_INVENTORY_DEMAND"
    name, pin = env.get("IONOS_BINDING_SECRET_NAME", ""), env.get("IONOS_BINDING_SHA256", "")
    if inventory_scope(env) is None or r.get("inventory_scope") != inventory_scope(env):
        return "HOLD_IONOS_BINDING_REFERENCES"
    head = plan["main_head"]
    tree = control.call("GET", "git/commits/" + head)["tree"]["sha"]
    if (not re.fullmatch("[0-9a-f]{40}", tree) or control.call("GET", "git/ref/heads/main")["object"]["sha"] != head
            or control.head() != released["control"]):
        return "STALE_MAIN_OR_RELEASE"
    control.api.call("POST", "actions/workflows/qikvrt_workflow_executor.yml/dispatches", {
        "ref": "main", "inputs": {"task_mode": "ionos-inventory-classify", "expected_main_head": head,
        "expected_main_tree": tree, "ionos_binding_secret": name, "ionos_binding_sha256": pin}})
    return "REQUESTED_NOT_VERIFIED"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("step", choices=("claim", "execute", "inside", "verify", "release", "queries", "project", "publish"))
    parser.add_argument("--directory", type=Path, default=Path("/exchange"))
    parser.add_argument("--html", type=Path, help="project: also write the page for humans to this file")
    args = parser.parse_args(argv)
    if args.step == "queries":   # regenerate the published capability queries (pure function of the registry)
        QUERIES_PATH.write_text(queries_document(), encoding="utf-8")
        return 0
    folder: Path = args.directory
    try:
        if args.step == "inside":
            plan = json.loads((folder / "plan.json").read_bytes())
            result: dict[str, Any] = inside(plan, ROOT, folder / "execution.json")
        elif args.step == "execute":
            result = execute(receive(folder, "plan"), ROOT, folder)
            hand_over(folder, "execution", fitting(result))
        else:
            repository = os.environ["GITHUB_REPOSITORY"]
            control = Control(repository)
            items = all_items(ROOT)
            if args.step in ("project", "publish"):   # neither writes the control ref
                commit, state = read(control)
                head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], check=True,
                                      capture_output=True, text=True).stdout.strip()
                seen = projection(items, state, commit, head, now_utc())
                if args.step == "publish":
                    taken = receive(folder, "plan") or {"work": True, "reason": "RELEASED"}
                    print(json.dumps(publish(ProjectionRef(repository), seen, {
                        "work": taken["work"], "reason": taken.get("reason") or "SELECTED",
                        "run_id": int(os.environ["GITHUB_RUN_ID"])})))
                    return 0
                if args.html:
                    args.html.write_text(render_view(seen), encoding="utf-8")
                print(json.dumps(seen, indent=2, sort_keys=True, ensure_ascii=False))
                return 0
            if args.step == "claim":
                control.patience = OUTWAIT
                control.head()  # waits here, before the lease is dated
                head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], check=True,
                                      capture_output=True, text=True).stdout.strip()
                result = claim(control, items, run_id=int(os.environ["GITHUB_RUN_ID"]),
                               attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]), main_head=head, now=now_utc(),
                               origin=int(os.environ.get("QIKVRT_ORIGIN") or 0) or None)
                result["repository"] = repository
                # A resumed unit runs at its own anchor head, not at the current main.
                hand_over(folder, "plan", result, work=str(result["work"]).lower(),
                          main_head=result.get("main_head") or head)
            elif args.step == "verify":
                result = verify(control, receive(folder, "plan"), receive(folder, "execution"), ROOT)
                hand_over(folder, "verification", fitting(result))
            else:
                plan, verification = receive(folder, "plan"), receive(folder, "verification")
                if verification is not None:
                    try:
                        verification = apply_effect(control, plan, verification, items, now_utc())
                    except Exception as exc:    # the lease returns in any case; the successor reads what is there
                        print(json.dumps({"effect": "NOT_CONFIRMED", "reason": f"{type(exc).__name__}: {exc}"[:300]}), file=sys.stderr)
                result = release(control, plan, verification, items, now_utc())
                hand_over(folder, "released", result, successor=str(result["successor"]).lower())
                if "R3.4" in plan.get("items", {}):
                    try:
                        result["inventory_request"] = request_inventory(control, plan, result, os.environ)
                    except Exception:
                        result["inventory_request"] = "HOLD_INVENTORY_DISPATCH_UNCONFIRMED"
    except Hold as exc:
        print(json.dumps({"state": "HOLD", "step": args.step, "reason": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
