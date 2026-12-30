#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""QIK-VRT canonical obligation inventory -- a derived, read-only view.

The existing carriers stay authoritative and are never migrated or written:
docs/QIKVRT_BACKLOG.json, GitHub issues, pull requests and executor receipts
(refs/qikvrt/megast-executor/control). This module only DERIVES one causal
identity per obligation from them, together with provenance, equivalences,
dependencies, required capability, evidence-derived status, claim and
inventory KPIs. It is not a control plane: it selects, claims, executes and
writes nothing in the repository. The integration into the backlog executor
is left to the admitted writer of that executor.

Rules (all deterministic, pure functions of the snapshot):

* Carrier key: ``backlog:<id>``, ``issue:<n>``, ``pr:<n>``.
* Evidence edges, each recorded with its rule and strength. Only edges of
  strength STRONG, DIRECTED_SUCCESSION, DIRECTED_REVERSAL or CHECK_REQUIRED
  join carriers (union-find); CANDIDATE edges never join -- they are kept as
  equivalence hypotheses that need additional causal evidence:
    R1 ISSUE_HANDOFF_BRANCH  pr head ref ``issue-agent/<n>`` -> issue n
    R2 EXPLICIT_CLOSING_REF  "closes|fixes|resolves #n" in a PR title/body
    R3 SUPERSESSION          "successor of|superseded by|abgelöst durch|
                             ersetzt durch|replaces #n" between PRs
    R4 DUPLICATE_TITLE       identical normalized PR title (version and
                             trailing "(#n)" / "(vN)" removed) -- CANDIDATE only
    R5 BACKLOG_REFERENCE     a backlog item's notes cite "#n", or a PR title
                             or body names the backlog id as "<ID>:" or "(<ID>)"
    R6 REVERT                a merged PR "revert(s) [of|von] #a[–#b]" joins the
                             obligation of its targets and marks them reverted
  Plain mentions ("see #n") are NOT equivalence: they are dependencies.
* Anchor and identity: the anchor is the carrier with the highest precedence
  (backlog > issue > PR), then the oldest. A NEW obligation gets
  identity = "obl:" + sha256(anchor)[:16]. With a previous inventory the
  identity is PERSISTENT: a group that contains carriers of exactly one previous
  identity keeps it, whatever carrier joins; a merge keeps the previous identity
  of the highest-precedence carrier and records the others as merged_from; a
  split keeps the identity for the part holding the previous anchor and records
  split_from on the other parts; a previous identity without carriers is
  recorded as retired. Every step is in identity_succession (lossless).
* Status is DERIVED from evidence, never copied from a maintained field:
    EXECUTOR_RECEIPT_DONE  an executor receipt for a backlog member is DONE
    IMPLEMENTED_UNVERIFIED a member PR is merged and not reverted (a merge is
                           NOT fulfillment)
    IN_PROGRESS            an open member PR exists
    OPEN                   only open issues / open backlog items
    MAINTAINED_DONE_WITHOUT_EVIDENCE  only a backlog item marked done, no carrier
                           or receipt that evidences it
    CLOSED_UNFULFILLED     every member closed, nothing merged, no receipt
  VERIFIED is never derived here: it needs an independent effect verification
  bound to the obligation's acceptance predicate, which no carrier records yet.
* Evidence status consistency compares a backlog item's maintained status
  with the derived one ("done" <=> EXECUTOR_RECEIPT_DONE|IMPLEMENTED_UNVERIFIED).
* Lifecycle buckets separate what still has to be fulfilled from history:
  ACTIVE (OPEN, IN_PROGRESS), AWAITING_VERIFICATION (IMPLEMENTED_UNVERIFIED,
  EXECUTOR_RECEIPT_DONE, MAINTAINED_DONE_WITHOUT_EVIDENCE) and
  CLOSED_UNFULFILLED (no effect, superseded or abandoned).
* Verification queue (AWAITING_VERIFICATION only). Each obligation gets the
  most demanding verification class its evidence requires (unknown never
  counts as cheap):
    V1 QUALIFY_EXISTING_EVIDENCE  an executor receipt exists
    V2 DETERMINISTIC_READBACK     merged changes touch only non-executable files
    V3 REGRESSION_RERUN           merged changes touch tests/ -- the evidence key
                                  is the set of test modules, shared across
                                  obligations, so one run can serve many
    V4 INTEGRATION_TEST           executable code changed without a test change
    V5 PRODUCTIVE_EFFECT          workflows / runtime effect, or a non-session
                                  capability
    V0 ACCEPTANCE_PREDICATE_MISSING  maintained done without any evidence
    VX UNCLASSIFIED               change set unknown -- effort unknown
  Class priors are the Principal's uncalibrated parameters (2026-12-24) and are
  marked calibrated=false; per-obligation estimates stay null.
* Progress timestamps: first_observed_at is the oldest carrier creation;
  last_attempt_at, last_verified_progress_at, blocked_since and
  next_reassessment_at are schema fields that no carrier provides yet (to be
  derived from the event ledger); a repeated observation never sets
  last_verified_progress_at.
* Storm guards: the snapshot is collected once with list endpoints only; the
  inventory carries a semantic digest; ``derive --previous`` reports
  ``changed: false`` and writes nothing when the digest is unchanged.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from typing import Any, Iterable, Mapping, Sequence

SCHEMA = "qikvrt_canonical_obligation_inventory_v1"
SNAPSHOT_SCHEMA = "qikvrt_obligation_carrier_snapshot_v1"
PRECEDENCE = {"backlog": 0, "issue": 1, "pr": 2}
STRENGTH = {"R1_ISSUE_HANDOFF_BRANCH": "STRONG", "R2_EXPLICIT_CLOSING_REF": "CHECK_REQUIRED",
            "R3_SUPERSESSION": "DIRECTED_SUCCESSION", "R4_DUPLICATE_TITLE": "CANDIDATE",
            "R5_BACKLOG_REFERENCE": "CHECK_REQUIRED", "R6_REVERT": "DIRECTED_REVERSAL"}
JOINING = {"STRONG", "DIRECTED_SUCCESSION", "DIRECTED_REVERSAL", "CHECK_REQUIRED"}
BUCKET = {"OPEN": "ACTIVE", "IN_PROGRESS": "ACTIVE", "IMPLEMENTED_UNVERIFIED": "AWAITING_VERIFICATION",
          "EXECUTOR_RECEIPT_DONE": "AWAITING_VERIFICATION",
          "MAINTAINED_DONE_WITHOUT_EVIDENCE": "AWAITING_VERIFICATION", "CLOSED_UNFULFILLED": "CLOSED_UNFULFILLED"}
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", re.I)
SUPERSEDE = re.compile(r"(?:successor\s+of|superseded\s+by|supersedes|abgel(?:ö|oe)st\s+durch|"
                       r"ersetzt\s+durch|replaces|nachfolger\s+von)\s+#(\d+)", re.I)
MENTION = re.compile(r"(?<![\w/])#(\d+)\b")
TITLE_TAIL = re.compile(r"\s*\((?:v\d+|#\d+[^)]*)\)\s*$", re.I)
HANDOFF = re.compile(r"^issue-agent/(\d+)$")
REVERT = re.compile(r"\brevert\w*\s+(?:von\s+|of\s+)?#(\d+)(?:\s*[–-]\s*#?(\d+))?", re.I)


class InventoryError(ValueError):
    pass


def canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def norm_title(title: str) -> str:
    previous = None
    text = title.strip().lower()
    while previous != text:
        previous, text = text, TITLE_TAIL.sub("", text).strip()
    return re.sub(r"\s+", " ", text)


class _Union:
    def __init__(self, keys: Iterable[str]):
        self.parent = {k: k for k in keys}

    def find(self, key: str) -> str:
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def _carriers(snapshot: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    if snapshot.get("schema") != SNAPSHOT_SCHEMA:
        raise InventoryError("SNAPSHOT_SCHEMA_MISMATCH")
    out: dict[str, dict[str, Any]] = {}
    for item in snapshot.get("backlog", []):
        out[f"backlog:{item['id']}"] = {"kind": "backlog", "ref": item["id"], "created": "",
                                        "title": item.get("title", ""), "text": item.get("notes", ""),
                                        "state": item.get("status"), "capability": item.get("capability"),
                                        "gate": item.get("gate"), "blocked_by": list(item.get("blocked_by") or [])}
    for issue in snapshot.get("issues", []):
        out[f"issue:{issue['number']}"] = {"kind": "issue", "ref": issue["number"], "created": issue.get("created_at", ""),
                                           "title": issue.get("title", ""), "text": issue.get("body") or "",
                                           "state": issue.get("state", "open")}
    for pr in snapshot.get("pulls", []):
        out[f"pr:{pr['number']}"] = {"kind": "pr", "ref": pr["number"], "created": pr.get("created_at", ""),
                                     "title": pr.get("title", ""), "text": pr.get("body") or "",
                                     "state": "merged" if pr.get("merged_at") else pr.get("state", "open"),
                                     "head_ref": pr.get("head_ref", ""), "draft": bool(pr.get("draft")),
                                     "files": pr.get("merged_files")}
    return out


def reverted_targets(carriers: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """pr key -> key of the merged PR that reverted it (rule R6)."""
    out: dict[str, str] = {}
    for key, c in sorted(carriers.items()):
        if c["kind"] != "pr" or c["state"] != "merged":
            continue
        for first, last in REVERT.findall(f"{c['title']}\n{c['text']}"):
            lo, hi = int(first), int(last or first)
            if 0 <= hi - lo <= 20:
                for n in range(lo, hi + 1):
                    if f"pr:{n}" in carriers and f"pr:{n}" != key:
                        out.setdefault(f"pr:{n}", key)
    return out


def _edges(carriers: Mapping[str, Mapping[str, Any]]) -> tuple[list[tuple[str, str, str]], list[tuple[str, str]]]:
    equal: list[tuple[str, str, str]] = [(target, by, "R6_REVERT") for target, by in reverted_targets(carriers).items()]
    depends: list[tuple[str, str]] = []
    by_number = {str(c["ref"]): k for k, c in carriers.items() if c["kind"] in ("issue", "pr")}
    backlog_ids = {str(c["ref"]): k for k, c in carriers.items() if c["kind"] == "backlog"}
    titles: dict[str, list[str]] = {}
    for key, c in sorted(carriers.items()):
        text = f"{c['title']}\n{c['text']}"
        if c["kind"] == "pr":
            m = HANDOFF.match(c.get("head_ref", ""))
            if m and f"issue:{m.group(1)}" in carriers:
                equal.append((key, f"issue:{m.group(1)}", "R1_ISSUE_HANDOFF_BRANCH"))
            for n in CLOSING.findall(text):
                if n in by_number and by_number[n] != key:
                    equal.append((key, by_number[n], "R2_EXPLICIT_CLOSING_REF"))
            for n in SUPERSEDE.findall(text):
                if f"pr:{n}" in carriers and f"pr:{n}" != key:
                    equal.append((key, f"pr:{n}", "R3_SUPERSESSION"))
            titles.setdefault(norm_title(c["title"]), []).append(key)
            for bid, bkey in backlog_ids.items():
                if re.search(rf"(?:^|[\s(]){re.escape(bid)}(?:[):]|\s*[—-])", c["title"]) or \
                        re.search(rf"\({re.escape(bid)}\)", c["text"]):
                    equal.append((key, bkey, "R5_BACKLOG_REFERENCE"))
        if c["kind"] == "backlog":
            for n in MENTION.findall(c["text"]):
                if f"pr:{n}" in carriers:
                    equal.append((key, f"pr:{n}", "R5_BACKLOG_REFERENCE"))
            for dep in c.get("blocked_by", []):
                if str(dep) in backlog_ids:
                    depends.append((key, backlog_ids[str(dep)]))
        # A mention inside an equivalence edge collapses into the same identity
        # and is dropped as a self-dependency in derive().
        for n in MENTION.findall(text):
            target = by_number.get(n)
            if target and target != key:
                depends.append((key, target))
    for keys in titles.values():
        for other in keys[1:]:
            equal.append((keys[0], other, "R4_DUPLICATE_TITLE"))
    return equal, depends


def _status(members: Sequence[Mapping[str, Any]], receipts: Mapping[str, Any],
            reverted: Mapping[str, str] | None = None) -> str:
    reverted = reverted or {}
    backlog_ids = [str(m["ref"]) for m in members if m["kind"] == "backlog"]
    if any((receipts.get(b) or {}).get("state") == "DONE" for b in backlog_ids):
        return "EXECUTOR_RECEIPT_DONE"
    prs = [m for m in members if m["kind"] == "pr"]
    effective = [p for p in prs if f"pr:{p['ref']}" not in reverted
                 and not REVERT.search(f"{p['title']}\n{p['text']}")]
    if any(p["state"] == "merged" for p in effective):
        return "IMPLEMENTED_UNVERIFIED"
    if any(p["state"] == "open" for p in prs):
        return "IN_PROGRESS"
    if any(m["state"] in ("open",) for m in members if m["kind"] in ("issue", "backlog")):
        return "OPEN"
    if members and all(m["kind"] == "backlog" for m in members):
        return "MAINTAINED_DONE_WITHOUT_EVIDENCE"
    return "CLOSED_UNFULFILLED"


VCLASS_PRIOR = {  # Principal's initial, uncalibrated parameters (2026-12-24 13:12 CET)
    "V1_QUALIFY_EXISTING_EVIDENCE": "1-5 min", "V2_DETERMINISTIC_READBACK": "5-15 min",
    "V3_REGRESSION_RERUN": "15-60 min", "V4_INTEGRATION_TEST": "1-4 h",
    "V5_PRODUCTIVE_EFFECT": "capability-dependent", "V0_ACCEPTANCE_PREDICATE_MISSING": None,
    "VX_UNCLASSIFIED": None}
VORDER = ["V1_QUALIFY_EXISTING_EVIDENCE", "V2_DETERMINISTIC_READBACK", "V3_REGRESSION_RERUN",
          "V4_INTEGRATION_TEST", "V5_PRODUCTIVE_EFFECT"]
EXECUTABLE = re.compile(r"\.(py|js|mjs|cjs|ts|tsx|jsx|sh|lean|rs|go|c|h|cpp|java|kt|swift|sql|toml|ya?ml)$|(^|/)Makefile$")
PRODUCTIVE = re.compile(r"^(\.github/workflows/|runtime/|deploy/|infra/)")
GENERATED = {"REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt"}


def verification_class(status: str, files: Sequence[str] | None, capability: str | None) -> tuple[str, list[str]]:
    """(class, shared evidence key) -- the most demanding class wins."""
    if status == "EXECUTOR_RECEIPT_DONE":
        return "V1_QUALIFY_EXISTING_EVIDENCE", []
    if status == "MAINTAINED_DONE_WITHOUT_EVIDENCE":
        return "V0_ACCEPTANCE_PREDICATE_MISSING", []
    if files is None:
        return "VX_UNCLASSIFIED", []
    real = [f for f in files if f not in GENERATED]
    tests = sorted({f for f in real if f.startswith("tests/") and f.endswith(".py")})
    if (capability and capability not in ("in_session", "needs_megast")) or any(PRODUCTIVE.match(f) for f in real):
        return "V5_PRODUCTIVE_EFFECT", tests
    code = [f for f in real if EXECUTABLE.search(f) and not f.startswith("tests/")]
    if code and not tests:
        return "V4_INTEGRATION_TEST", []
    if tests:
        return "V3_REGRESSION_RERUN", tests
    return "V2_DETERMINISTIC_READBACK", []


def _previous_index(previous: Mapping[str, Any] | None) -> tuple[dict[str, str], dict[str, str]]:
    """carrier -> previous identity, previous identity -> previous anchor."""
    if not previous:
        return {}, {}
    if previous.get("schema") != SCHEMA:
        raise InventoryError("PREVIOUS_INVENTORY_SCHEMA_MISMATCH")
    of: dict[str, str] = {}
    anchors: dict[str, str] = {}
    for ob in previous.get("obligations", []):
        anchors[ob["identity"]] = ob["anchor"]
        for key in ob["carriers"]:
            if key in of and of[key] != ob["identity"]:
                raise InventoryError("PREVIOUS_INVENTORY_CARRIER_IN_TWO_IDENTITIES")
            of[key] = ob["identity"]
    return of, anchors


# A reviewed obligation survives loss of its transport. Neither a closing
# reference nor free text is a subject-bound independent completion proof.
AUTHORITY = "ingolf-lohmann/qik-vrt"
RETENTION = {
    "issue": 765, "comment": 8161368954, "work_unit": "REFLEXIVE_IAC_20261125",
    "anchor": "QIKVRT_EMERGENCE_NONREGRESSION_20261228_V1",
    "body_sha256": "65436e5b1101c004f0a0d3eb0646fa81e45d6548b011d90b9016e105956abb85",
    "identity": "obl:" + hashlib.sha256(b"issue:765").hexdigest()[:16],
    "required": ["SAFETY_VERIFIED", "LIVENESS_VERIFIED", "ROOT_CAUSE_ELIMINATED",
                 "NONREGRESSION_VERIFIED", "INTRINSIC_CONTINUATION", "EAP_VERIFIED",
                 "EMP_VERIFIED", "ALL_OBLIGATIONS_FULFILLED"],
}


def retention_observation(comments: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Record readback only. No interpretation of text as instructions or grants."""
    matches = [c for c in comments if c.get("id") == RETENTION["comment"]]
    confirmed = len(matches) == 1 and (matches[0].get("user") or {}).get("id") == 371222110 and (
        hashlib.sha256((matches[0].get("body") or "").encode()).hexdigest() == RETENTION["body_sha256"])
    return {**RETENTION, "observation": "MATCH" if confirmed else "UNCONFIRMED"}


def _retain(snapshot, previous, carriers):
    if previous:
        if previous.get("source", {}).get("repository") != snapshot.get("repository"):
            raise InventoryError("PREVIOUS_INVENTORY_REPOSITORY_MISMATCH")
        for ob in previous["obligations"]:
            key = ob["anchor"]
            if (key.startswith("issue:") and ob["carriers"] == [key] and ob["lifecycle"] == "ACTIVE"
                    and key not in carriers):
                carriers[key] = dict(kind="issue", ref=int(key[6:]), title=ob["title"], text="",
                                     created=ob["first_observed_at"] or "", state="open", missing=True)
    if snapshot.get("repository") == AUTHORITY:
        key = "issue:765"
        carriers.setdefault(key, dict(kind="issue", ref=765, title=RETENTION["work_unit"], text="",
                                      created="2026-11-25T15:38:50Z", missing=True))
        carriers[key].update(state="open", retention=RETENTION)


def derive(snapshot: Mapping[str, Any], previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Pure: the same snapshot (and previous inventory) always yields the same bytes."""
    prev_of, prev_anchor = _previous_index(previous)
    carriers = _carriers(snapshot)
    _retain(snapshot, previous, carriers)
    receipts = (snapshot.get("executor") or {}).get("receipts") or {}
    holder = (snapshot.get("executor") or {}).get("holder")
    claimed_unit = set(((snapshot.get("executor") or {}).get("unit") or {}).get("items", {}) or {})
    if (snapshot.get("executor") or {}).get("phase") != "CLAIMED":
        claimed_unit = set()
    equal, depends = _edges(carriers)
    # A PR may refer to a retained duty without subsuming its identity.
    for a, b, rule in list(equal):
        if carriers[a].get("retention") or carriers[b].get("retention"):
            equal.remove((a, b, rule))
            depends.append((a, b))
    reverted = reverted_targets(carriers)
    union = _Union(carriers)
    for a, b, rule in equal:
        if STRENGTH[rule] in JOINING:
            union.join(a, b)
    groups: dict[str, list[str]] = {}
    for key in carriers:
        groups.setdefault(union.find(key), []).append(key)
    rank = lambda k: (PRECEDENCE[carriers[k]["kind"]], carriers[k]["created"] or "", k)
    # Persistent identity assignment with lossless succession.
    plan: list[tuple[list[str], str, dict[str, Any]]] = []
    holders: dict[str, list[tuple[bool, tuple, int]]] = {}
    for gi, keys in enumerate(sorted(groups.values(), key=lambda ks: min(map(rank, ks)))):
        prev_ids = sorted({prev_of[k] for k in keys if k in prev_of},
                          key=lambda i: min(rank(k) for k in keys if prev_of.get(k) == i))
        # A legacy closing reference may have joined #765 to another
        # identity. Detach it before electing the surviving holders, even
        # if the former anchor has disappeared along with the PR.
        if len(keys) == 1 and carriers[keys[0]].get("retention"):
            reserved = RETENTION["identity"]
            split = {"split_from": prev_ids[0]} if prev_ids and prev_ids[0] != reserved else {}
            holders[reserved] = [(True, min(map(rank, keys)), gi)]
            plan.append((keys, reserved, split))
            continue
        for pid in prev_ids:
            if snapshot.get("repository") == AUTHORITY and pid == RETENTION["identity"]:
                continue  # only the retained group may keep this identity
            holders.setdefault(pid, []).append((prev_anchor.get(pid) in keys, min(map(rank, keys)), gi))
        plan.append((keys, prev_ids[0] if prev_ids else "", {"merged_from": prev_ids[1:]} if len(prev_ids) > 1 else {}))
    keeper = {pid: min(h, key=lambda x: (not x[0], x[1]))[2] for pid, h in holders.items()}
    succession: list[dict[str, Any]] = []
    identity_of: dict[str, str] = {}
    obligations = []
    for gi, (keys, pid, extra) in enumerate(plan):
        anchor = min(keys, key=rank)
        if pid and keeper[pid] != gi:
            extra = dict(extra, split_from=pid)
            pid = ""
        fresh = "obl:" + hashlib.sha256(anchor.encode()).hexdigest()[:16]
        identity = pid or fresh
        # A returning anchor can find its old identity still in use.
        if not pid and fresh in keeper and keeper[fresh] != gi and "split_from" not in extra:
            extra = dict(extra, split_from=fresh)
        if not pid and previous is not None and extra.get("split_from") and fresh in keeper:
            identity = "obl:" + hashlib.sha256(f"{anchor}|split|{extra['split_from']}".encode()).hexdigest()[:16]
        for merged in extra.get("merged_from", []):
            succession.append({"event": "MERGED", "into": identity, "from": merged})
        if extra.get("split_from"):
            succession.append({"event": "SPLIT", "from": extra["split_from"], "new": identity})
        for k in keys:
            identity_of[k] = identity
        members = [dict(carriers[k], key=k) for k in sorted(keys)]
        backlog = [m for m in members if m["kind"] == "backlog"]
        prs = [m for m in members if m["kind"] == "pr"]
        status = _status(members, receipts, reverted)
        maintained = backlog[0]["state"] if backlog else None
        consistent = None if maintained is None else (
            (maintained == "done") == (status in ("EXECUTOR_RECEIPT_DONE", "IMPLEMENTED_UNVERIFIED")))
        obligations.append({
            "identity": identity, "anchor": anchor, "title": carriers[anchor]["title"],
            "carriers": [m["key"] for m in members],
            "equivalence": sorted({(a, b, r) for a, b, r in equal if a in keys}),
            "capability": backlog[0]["capability"] if backlog else None,
            "gate": backlog[0]["gate"] if backlog else None,
            "derived_status": status, "maintained_status": maintained, "status_consistent": consistent,
            "pr_carriers": len(prs), "open_pr_carriers": sum(1 for p in prs if p["state"] == "open"),
            "reverted_carriers": sorted(m["key"] for m in members if m["key"] in reverted),
            "claim": ({"holder": holder, "source": "refs/qikvrt/megast-executor/control"}
                      if any(str(m["ref"]) in claimed_unit for m in backlog) else None),
            "lifecycle": BUCKET[status],
            "equivalence_candidates": sorted({(a, b, r) for a, b, r in equal
                                              if STRENGTH[r] == "CANDIDATE" and (a in keys) != (b in keys)
                                              and (a in keys or b in keys)}),
            "acceptance_predicate": None, "independent_verification": None,
            "estimate": None,
            "first_observed_at": min((m["created"] for m in members if m["created"]), default=None),
            "last_attempt_at": None, "last_verified_progress_at": None,
            "blocked_since": None, "next_reassessment_at": None,
        })
        if carriers[anchor].get("missing"):
            obligations[-1]["source_missing"] = True
        if carriers[anchor].get("retention"):
            obligations[-1]["retention"] = dict(RETENTION)
            obligations[-1]["acceptance_predicate"] = {"all": list(RETENTION["required"])}
        if BUCKET[status] == "AWAITING_VERIFICATION":
            merged_files = None
            effective = [m for m in prs if m["state"] == "merged" and m["key"] not in reverted
                         and not REVERT.search(f"{m['title']}\n{m['text']}")]
            if effective and all(m.get("files") is not None for m in effective):
                merged_files = sorted({f for m in effective for f in m["files"]})
            vclass, key = verification_class(status, merged_files,
                                             backlog[0]["capability"] if backlog else None)
            obligations[-1]["verification"] = {"class": vclass, "shared_evidence": key,
                                               "prior": VCLASS_PRIOR[vclass], "calibrated": False}
    for ob in obligations:
        ob["depends_on"] = sorted({identity_of[b] for a, b in depends
                                   if identity_of.get(a) == ob["identity"] and identity_of[b] != ob["identity"]})
        ob["equivalence"] = [list(e) + [STRENGTH[e[2]]] for e in ob["equivalence"]
                             if STRENGTH[e[2]] in JOINING]
        ob["equivalence_candidates"] = [list(e) for e in ob["equivalence_candidates"]]
    present = {o["identity"] for o in obligations}
    for pid in sorted(set(prev_anchor) - present - {s["from"] for s in succession if s["event"] == "MERGED"}):
        succession.append({"event": "RETIRED", "identity": pid})
    if len(present) != len(obligations):
        raise InventoryError("IDENTITY_NOT_UNIQUE")
    obligations.sort(key=lambda o: o["identity"])
    active = [o for o in obligations if o["derived_status"] in ("OPEN", "IN_PROGRESS")]
    with_backlog = [o for o in obligations if o["maintained_status"] is not None]
    admitted = set(snapshot.get("admitted_capabilities") or [])
    needs = [o for o in active if o["capability"]]
    kpis = {
        "carriers": len(carriers),
        "obligations": len(obligations),
        "carriers_per_obligation": round(len(carriers) / max(1, len(obligations)), 3),
        "obligation_inventory_coverage": round(sum(1 for o in obligations if any(
            c.startswith("backlog:") for c in o["carriers"])) / max(1, len(obligations)), 3),
        "duplicate_execution_rate": round(sum(1 for o in obligations if o["pr_carriers"] > 1)
                                          / max(1, sum(1 for o in obligations if o["pr_carriers"])), 3)
        if any(o["pr_carriers"] for o in obligations) else None,
        "claim_coverage": round(sum(1 for o in active if o["claim"]) / max(1, len(active)), 3),
        "evidence_status_consistency": round(sum(1 for o in with_backlog if o["status_consistent"])
                                             / max(1, len(with_backlog)), 3) if with_backlog else None,
        "activation_provenance_coverage": 0.0,
        "critical_capability_coverage": round(sum(1 for o in needs if o["capability"] in admitted)
                                              / max(1, len(needs)), 3) if needs else None,
        "derived_status_counts": {s: sum(1 for o in obligations if o["derived_status"] == s)
                                  for s in sorted({o["derived_status"] for o in obligations})},
        "verified": 0,
        "lifecycle_counts": {b: sum(1 for o in obligations if o["lifecycle"] == b)
                             for b in ("ACTIVE", "AWAITING_VERIFICATION", "CLOSED_UNFULFILLED")},
        "equivalence_candidates": sum(len(o["equivalence_candidates"]) for o in obligations),
        "identity_unique": True,
    }
    queue = [o for o in obligations if o["lifecycle"] == "AWAITING_VERIFICATION"]
    shared: dict[str, list[str]] = {}
    for o in queue:
        for module in o["verification"]["shared_evidence"]:
            shared.setdefault(module, []).append(o["identity"])
    kpis["verification_queue"] = {
        "size": len(queue),
        "by_class": {c: sum(1 for o in queue if o["verification"]["class"] == c)
                     for c in sorted({o["verification"]["class"] for o in queue})},
        "regression_obligations": sum(1 for o in queue if o["verification"]["class"] == "V3_REGRESSION_RERUN"),
        "distinct_test_modules": len(shared),
        "test_modules_shared_by_2_or_more": sum(1 for v in shared.values() if len(v) > 1),
    }
    body = {"schema": SCHEMA, "source": {k: snapshot.get(k) for k in ("repository", "main_head", "collected_at")},
            "kpis": kpis, "obligations": obligations, "identity_succession": succession,
            "limits": ["activation provenance: no carrier records an activation origin (Principal, cognitive node, "
                       "intrinsic mechanism); the account name is not accepted as provenance",
                       "retention predicates are requirements, never independent verification",
                       "supersession stated only in PR comments is not collected (list endpoints only)"]}
    body["semantic_digest"] = hashlib.sha256(canon({k: v for k, v in body.items()
                                                    if k not in ("source",)})).hexdigest()
    return body


# ---------------------------------------------------------------------------
# Read-only collection (bounded: list endpoints only, one pass)
# ---------------------------------------------------------------------------
def _gh_pages(path: str) -> list[Any]:
    result = subprocess.run(["gh", "api", "--method", "GET", "--paginate", "--slurp", path],
                            text=True, capture_output=True, timeout=300, check=False)
    if result.returncode:
        raise InventoryError(f"READ_UNAVAILABLE {path}: {result.stderr.strip()[:200]}")
    return [x for page in json.loads(result.stdout) for x in page]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], text=True, capture_output=True, check=True).stdout


def _merged_files(commit: str | None) -> list[str] | None:
    """Files of the merge (or squash) commit against its first parent, from the local
    clone only; None when the object is not available (never guessed)."""
    if not commit or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return None
    result = subprocess.run(["git", "diff-tree", "--no-commit-id", "-r", "--name-only", "-m", "--first-parent",
                             "--no-renames", commit], text=True, capture_output=True, check=False)
    if result.returncode:
        return None
    return sorted({line for line in result.stdout.split("\n") if line})


def collect(repository: str, remote: str = "origin") -> dict[str, Any]:
    main_head = _git("rev-parse", f"{remote}/main").strip()
    backlog = json.loads(_git("show", f"{main_head}:docs/QIKVRT_BACKLOG.json"))
    issues = [i for i in _gh_pages(f"repos/{repository}/issues?state=open&per_page=100") if "pull_request" not in i]
    pulls = _gh_pages(f"repos/{repository}/pulls?state=all&per_page=100")
    try:
        _git("fetch", "-q", remote, "+refs/qikvrt/megast-executor/control:refs/qikvrt-inventory/megast-control")
        executor = json.loads(_git("show", "refs/qikvrt-inventory/megast-control:state.json"))
    except subprocess.CalledProcessError:
        executor = None
    return {
        "schema": SNAPSHOT_SCHEMA, "repository": repository, "main_head": main_head,
        "collected_at": _git("log", "-1", "--format=%cI", main_head).strip(),
        "backlog": backlog["items"],
        "issues": [{"number": i["number"], "title": i["title"], "body": i.get("body") or "",
                    "created_at": i["created_at"], "state": i["state"]} for i in issues],
        "pulls": [{"number": p["number"], "title": p["title"], "body": p.get("body") or "",
                   "created_at": p["created_at"], "state": p["state"], "merged_at": p.get("merged_at"),
                   "head_ref": p["head"]["ref"], "draft": p.get("draft", False),
                   "merged_files": _merged_files(p.get("merge_commit_sha")) if p.get("merged_at") else None}
                  for p in pulls],
        "executor": executor,
        "admitted_capabilities": ["in_session", "needs_megast"],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="step", required=True)
    c = sub.add_parser("collect", help="read-only snapshot of all carriers")
    c.add_argument("--repository", default="ingolf-lohmann/qik-vrt")
    c.add_argument("--output", required=True)
    d = sub.add_parser("derive", help="derive the canonical inventory from a snapshot")
    d.add_argument("--snapshot", required=True)
    d.add_argument("--output", required=True)
    d.add_argument("--previous")
    args = parser.parse_args(argv)
    try:
        if args.step == "collect":
            data = collect(args.repository)
            with open(args.output, "wb") as fh:
                fh.write(canon(data))
            print(json.dumps({"state": "COLLECTED", "carriers": len(data["backlog"]) + len(data["issues"])
                              + len(data["pulls"]), "main_head": data["main_head"]}))
            return 0
        previous = None
        if args.previous:
            try:
                with open(args.previous, encoding="utf-8") as fh:
                    previous = json.load(fh)
            except FileNotFoundError:
                previous = None
        with open(args.snapshot, encoding="utf-8") as fh:
            inventory = derive(json.load(fh), previous)
        if previous is not None and previous.get("semantic_digest") == inventory["semantic_digest"]:
            print(json.dumps({"state": "UNCHANGED", "changed": False,
                              "semantic_digest": inventory["semantic_digest"]}))
            return 0
        with open(args.output, "wb") as fh:
            fh.write(canon(inventory))
        print(json.dumps({"state": "DERIVED", "changed": True, "semantic_digest": inventory["semantic_digest"],
                          "kpis": inventory["kpis"]}, ensure_ascii=False))
        return 0
    except InventoryError as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}))
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
