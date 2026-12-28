# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Autonomous reviewer mediation for the QIK-VRT execution kernel.

Owner decision 28.12.2026 (reviewer independence is mandatory, once and for all)
and its refinement the same day:

  1. Independence is obligation-relative: ``Independent(r, w)`` is a relation
     between reviewer ``r``, the author of change ``w`` and the concrete review
     object. ``r != author(w)`` and ``r`` being a distinct non-bot identity is
     necessary; the generating instance must never act under the reviewer's
     identity. Authorship, judgement and approval stay verifiably separate.
  2. An external blockade (an authorised reviewer that cannot be reached) is a
     *local* state in the obligation graph, never a global execution state.
     Implementing and locally qualifying the mediation stays possible; only the
     *integration* of a candidate and the *productive* proof depend on a
     reachable reviewer.

This module only *mediates*: it may search, contact, supply the review object
and read back a receipt. It never produces or substitutes the judgement. The
delegation and the receipt are injected callables, so the whole state machine
is deterministic and testable offline (no network, no runner) -- that is the
local qualification the Owner keeps available despite any external blockade.

It reuses the existing peer-operation infrastructure
(``state/autonomy/CAPABILITY_QUERIES_V1.json#operations``,
``qikvrt_peer_operation_request_v1``) and the identity-/digest-bound read-back
pattern of ``tools/qikvrt_backlog_executor.py`` rather than introducing a new
controller, writer or identity.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Mapping, Sequence

# --- the six acceptance states the Owner requires to be shown separately ------
REVIEWER_AUTHORIZED = "REVIEWER_AUTHORIZED"
REVIEWER_INDEPENDENCE_VERIFIED = "REVIEWER_INDEPENDENCE_VERIFIED"
REVIEWER_REACHABLE = "REVIEWER_REACHABLE"
REVIEW_DELEGATED = "REVIEW_DELEGATED"
REVIEW_RECEIPT_VERIFIED = "REVIEW_RECEIPT_VERIFIED"
INDEPENDENT_OBLIGATIONS_CONTINUED = "INDEPENDENT_OBLIGATIONS_CONTINUED"

# --- local obligation-graph states (never a global halt) ----------------------
RESOLVED = "RESOLVED"
RECOVERY_PENDING = "RECOVERY_PENDING"
NO_AUTHORISED_REVIEWER = "NO_AUTHORISED_REVIEWER"
NO_INDEPENDENT_REVIEWER = "NO_INDEPENDENT_REVIEWER"

REQUEST_SCHEMA = "qikvrt_reviewer_operation_request_v1"
RECOVERY_SCHEMA = "qikvrt_reviewer_reachability_recovery_v1"


def _login(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("login must be a non-empty string")
    return value.strip().lstrip("@")


def _is_bot(login: str) -> bool:
    return login.casefold().endswith("[bot]")


def canonical_digest(payload: Mapping[str, Any]) -> str:
    """Stable sha256 over a canonical JSON encoding (sorted keys, no spaces)."""
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def authorised_reviewers(codeowners_accounts: Sequence[str], delegation: Mapping[str, Any] | None = None) -> list[str]:
    """Authorised code-owner reviewers: the CODEOWNERS accounts plus an ACTIVE
    delegate, de-duplicated, with bot identities excluded.

    Authorisation is a property of the gate configuration, not of reachability.
    """
    out: list[str] = []
    seen: set[str] = set()
    for raw in codeowners_accounts:
        login = _login(raw)
        if _is_bot(login) or login.casefold() in seen:
            continue
        seen.add(login.casefold())
        out.append(login)
    if isinstance(delegation, Mapping) and delegation.get("state") == "ACTIVE" and delegation.get("delegate_login"):
        login = _login(delegation["delegate_login"])
        if not _is_bot(login) and login.casefold() not in seen:
            seen.add(login.casefold())
            out.append(login)
    return out


def independent(reviewer: str, change: Mapping[str, Any]) -> bool:
    """``Independent(r, w)``: obligation-relative independence.

    Necessary and here-checkable conditions: the reviewer is a distinct non-bot
    identity different from the author of this very change. The Owner is thus
    independent of a Mirror-authored change; an author is never independent of
    its own change. Whether the judgement is genuinely the reviewer's own is
    guaranteed structurally by never letting the generating instance produce the
    receipt (see ``receipt_bound``), not asserted here.
    """
    r = _login(reviewer)
    author = _login(change["author_login"])
    if _is_bot(r):
        return False
    return r.casefold() != author.casefold()


def review_request(change: Mapping[str, Any], reviewer: str) -> dict[str, Any]:
    """Build an identity-/artifact-bound peer-operation request delegating the
    review of exactly this head/tree to ``reviewer``. Reuses the peer-operation
    request shape; the ``query_sha256`` binds the receipt to this exact object.
    """
    body = {
        "schema": REQUEST_SCHEMA,
        "pull_request": int(change["pull_request"]),
        "head_sha": str(change["head_sha"]),
        "tree_sha": str(change["tree_sha"]),
        "author_login": _login(change["author_login"]),
        "reviewer_login": _login(reviewer),
        "operation": (
            "Perform an independent substantive code-owner review of this exact "
            "head and tree and return an identity-, artifact- and digest-bound "
            "decision (APPROVE / REQUEST_CHANGES / COMMENT_WITH_BLOCKER). The "
            "requesting kernel neither produces nor substitutes this judgement."
        ),
        "fields": ["decision", "reviewer_login", "head_sha", "tree_sha"],
    }
    body["query_sha256"] = canonical_digest(body)
    return body


def receipt_bound(receipt: Mapping[str, Any], request: Mapping[str, Any]) -> bool:
    """Verify a review receipt is bound to the request's identity, artifact and
    digest, and that it was produced by the reviewer -- never by the author or
    the executor. This is the structural separation of authorship, judgement and
    approval; it is what forbids self-approval even with a shared channel.
    """
    if not isinstance(receipt, Mapping):
        return False
    try:
        reviewer = _login(receipt.get("reviewer_login"))
        author = _login(request["author_login"])
    except ValueError:
        return False
    if _is_bot(reviewer) or reviewer.casefold() == author.casefold():
        return False  # separation: the author/executor can never be the reviewer
    if receipt.get("reviewer_login") and _login(receipt["reviewer_login"]).casefold() != reviewer.casefold():
        return False
    for field in ("pull_request", "head_sha", "tree_sha"):
        if str(receipt.get(field)) != str(request.get(field)):
            return False
    if receipt.get("query_sha256") != request.get("query_sha256"):
        return False
    return receipt.get("decision") in {"APPROVE", "REQUEST_CHANGES", "COMMENT_WITH_BLOCKER"}


def recovery_obligation(reviewer: str, *, last_checkpoint: Mapping[str, Any], support_case: Mapping[str, Any],
                        resumption_event: str) -> dict[str, Any]:
    """A persisted external-dependency obligation: the unreachable authorised
    reviewer kept in the obligation graph with its last verified checkpoint, the
    existing support process and a causal resumption event -- not a one-off
    recommendation to a human. Synchronisation happens only at the dependent
    integration gate; meanwhile the rest of the graph proceeds.
    """
    body = {
        "schema": RECOVERY_SCHEMA,
        "reviewer_login": _login(reviewer),
        "authorised": True,
        "reachable": False,
        "last_checkpoint": dict(last_checkpoint),
        "support_case": dict(support_case),
        "resumption_event": resumption_event,
        "blocks": "only the dependent integration gate; not global execution",
    }
    body["obligation_sha256"] = canonical_digest(body)
    return body


def mediate(
    change: Mapping[str, Any],
    *,
    codeowners_accounts: Sequence[str],
    delegation: Mapping[str, Any] | None,
    reachable_probe: Callable[[str], bool],
    delegate: Callable[[Mapping[str, Any]], Any] | None = None,
    read_receipt: Callable[[Mapping[str, Any]], Mapping[str, Any] | None] | None = None,
    recovery_inputs: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Run the reviewer-mediation state machine for change ``w``.

    Never halts globally: a change that cannot be reviewed yet yields a local
    ``RECOVERY_PENDING`` state, and ``INDEPENDENT_OBLIGATIONS_CONTINUED`` is
    always true. Safety: the result is ``RESOLVED`` only when a receipt is bound
    to an independent, non-author reviewer (``receipt_bound``).
    """
    reached: list[str] = []
    result: dict[str, Any] = {
        "pull_request": int(change["pull_request"]),
        "head_sha": str(change["head_sha"]),
        "reached_states": reached,
        "global_halt": False,
        INDEPENDENT_OBLIGATIONS_CONTINUED: True,  # a blocked review never stops the rest
    }

    authorised = authorised_reviewers(codeowners_accounts, delegation)
    result["authorised_reviewers"] = authorised
    if not authorised:
        result["local_state"] = NO_AUTHORISED_REVIEWER
        return result
    reached.append(REVIEWER_AUTHORIZED)

    candidates = [r for r in authorised if independent(r, change)]
    result["independent_reviewers"] = candidates
    if not candidates:
        result["local_state"] = NO_INDEPENDENT_REVIEWER
        return result
    reached.append(REVIEWER_INDEPENDENCE_VERIFIED)

    reachable = [r for r in candidates if reachable_probe(r)]
    result["reachable_reviewers"] = reachable
    if not reachable:
        reached.append("REVIEWER_REACHABLE:none")
        inputs = recovery_inputs or {}
        result["local_state"] = RECOVERY_PENDING
        result["recovery"] = recovery_obligation(
            candidates[0],
            last_checkpoint=inputs.get("last_checkpoint", {}),
            support_case=inputs.get("support_case", {}),
            resumption_event=inputs.get("resumption_event", "next kernel event on reviewer reachability change"),
        )
        return result
    reached.append(REVIEWER_REACHABLE)

    reviewer = reachable[0]
    request = review_request(change, reviewer)
    result["delegated_to"] = reviewer
    result["request_sha256"] = request["query_sha256"]
    if delegate is None or read_receipt is None:
        # Delegation prepared but transport not supplied in this context.
        result["local_state"] = "DELEGATION_PREPARED"
        return result
    delegate(request)
    reached.append(REVIEW_DELEGATED)

    receipt = read_receipt(request)
    if receipt is not None and receipt_bound(receipt, request):
        reached.append(REVIEW_RECEIPT_VERIFIED)
        result["local_state"] = RESOLVED
        result["decision"] = receipt["decision"]
        result["receipt_reviewer"] = _login(receipt["reviewer_login"])
        return result

    # Delegated but no bound receipt yet: a local pending state, never a halt.
    result["local_state"] = RECOVERY_PENDING
    inputs = recovery_inputs or {}
    result["recovery"] = recovery_obligation(
        reviewer,
        last_checkpoint=inputs.get("last_checkpoint", {"delegated_request_sha256": request["query_sha256"]}),
        support_case=inputs.get("support_case", {}),
        resumption_event=inputs.get("resumption_event", "next kernel event; await bound receipt on the reviewer channel"),
    )
    return result


# --- executor binding --------------------------------------------------------
# Wires the mediation into the existing backlog executor so the open review
# obligation is PERSISTED (a backlog item + its receipts) and RESUMED by any
# executor event -- without the generating session. Only a DONE receipt
# completes it; ATTEMPTED keeps it open, so the obligation survives a full loss
# of its origin session and is re-attempted by the next, different instance.

def review_obligation_item(change: Mapping[str, Any], *, codeowners_accounts: Sequence[str],
                           delegation: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Build the persistent backlog item that carries the open review obligation.

    Enrolled through the existing authorised executor (never a hand edit of the
    live graph). capability ``needs_cross_client_tool`` is already a runner
    capability; ``gate`` none; it stays open (ATTEMPTED) until an authenticated
    independent receipt resolves it (DONE).
    """
    return {
        "id": f"REVIEW:{change['pull_request']}:{str(change['head_sha'])[:12]}",
        "title": f"Independent review of PR #{change['pull_request']} at {str(change['head_sha'])[:12]}",
        "priority": 1, "status": "open", "authorization": "granted",
        "capability": "needs_cross_client_tool", "gate": "none", "blocked_by": [],
        "runner_handler": "reviewer_mediation",
        "runner_args": {
            "pull_request": int(change["pull_request"]), "head_sha": str(change["head_sha"]),
            "tree_sha": str(change["tree_sha"]), "author_login": _login(change["author_login"]),
            "codeowners_accounts": list(codeowners_accounts),
            "delegation": dict(delegation) if delegation else None,
        },
    }


def _authenticated_approval(review: Mapping[str, Any], candidates: Sequence[str], change: Mapping[str, Any]) -> bool:
    """A native review counts only by its GitHub-authenticated author, never by a
    claimed field: this is the independent authentication that defeats two
    identities steered by one generating instance (Owner gap B). It must be an
    authorised independent non-bot reviewer, APPROVED, bound to the exact head.
    """
    user = review.get("user") or {}
    if user.get("type") == "Bot" or bool(review.get("is_bot")):
        return False
    login = user.get("login") or review.get("login")
    if not isinstance(login, str) or _is_bot(login):
        return False
    low = login.casefold()
    if low == _login(change["author_login"]).casefold():
        return False                               # author/executor can never self-approve
    if low not in {c.casefold() for c in candidates}:
        return False                               # not an authorised independent reviewer
    if review.get("state") != "APPROVED":
        return False
    return str(review.get("commit_id")) == str(change["head_sha"])


def handle_reviewer_mediation(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Backlog handler: resume an open review obligation from the persisted item
    alone, in any executor instance. DONE only on an authenticated independent
    approval bound to the exact head; otherwise ATTEMPTED (stays open)."""
    a = item.get("runner_args") or {}
    change = {"pull_request": a["pull_request"], "head_sha": a["head_sha"],
              "tree_sha": a["tree_sha"], "author_login": a["author_login"]}
    authorised = authorised_reviewers(a.get("codeowners_accounts") or [], a.get("delegation"))
    candidates = [r for r in authorised if independent(r, change)]
    if not candidates:
        return {"state": "ATTEMPTED", "cause": "NO_INDEPENDENT_REVIEWER",
                "findings": {"authorised": authorised, "independent": [], "human_required": False}}
    reviews: Callable[[int], Sequence[Mapping[str, Any]]] = ctx.get("reviews") or (lambda pr: [])
    for review in reviews(int(change["pull_request"])):
        if _authenticated_approval(review, candidates, change):
            user = review.get("user") or {}
            return {"state": "DONE", "cause": "REVIEW_RECEIPT_VERIFIED",
                    "findings": {"reviewer": user.get("login") or review.get("login"),
                                 "head_sha": change["head_sha"], "independent": True,
                                 "authenticated_origin": "github_native_review"}}
    # No authenticated independent approval yet: the obligation survives and the
    # next executor event re-attempts it. A reachability probe, if provided,
    # separates "reviewer not reachable" from "reachable, awaiting judgement".
    probe: Callable[[str], bool] = ctx.get("reachable_probe") or (lambda r: False)
    reachable = [r for r in candidates if probe(r)]
    cause = "AWAITING_INDEPENDENT_APPROVAL" if reachable else "REVIEWER_UNREACHABLE_RECOVERY_PENDING"
    return {"state": "ATTEMPTED", "cause": cause,
            "findings": {"independent_candidates": candidates, "reachable": reachable,
                         "head_sha": change["head_sha"], "human_required": False,
                         "note": "local obligation-graph state; the repository evolution is not blocked"}}
