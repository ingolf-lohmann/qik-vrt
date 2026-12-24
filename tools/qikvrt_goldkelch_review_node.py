#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Goldkelch review node: autonomous, exact-head-bound semantic code review.

Owner decision 2026-12-24 17:10 ("a und b", option a): Goldkelch, the delegated
Code Owner reviewer already bound in
state/authorization/delegations/OWNER_REQUESTED_REVIEW_AND_ISSUE_LIFECYCLE_V1.json,
becomes an autonomous authorized review node with its own credentials.

Separation of roles:
- the semantic review is performed by a separate cognitive instance (the
  repository's Claude action) on the exact head, with read-only tools;
- only the submission of the native review uses Goldkelch's credential;
- the technical gates stay with the requested-review executor: a pull request
  is reviewed only after its technical disposition for the exact head is
  success, and the submitted review is bound to that head (commit_id);
- the node never merges, never dismisses, never edits a pull request.

This module holds the pure decisions; the workflow only moves bytes.
"""
from __future__ import annotations

import json
import re
import sys
from typing import Any, Mapping, Sequence

DELEGATE = "Goldkelch"
PRINCIPAL = "ingolf-lohmann"
TECHNICAL_STATUS_CONTEXT = "QIKVRT requested review disposition"
VERDICT_SCHEMA = "qikvrt_goldkelch_semantic_review_v1"
MARKER = "<!-- qikvrt-goldkelch-review-node:v1 head={head} -->"
VERDICTS = ("APPROVE", "REQUEST_CHANGES")
SHA = re.compile(r"[0-9a-f]{40}")


class NodeError(ValueError):
    pass


def _latest_status(statuses: Sequence[Mapping[str, Any]], context: str) -> Mapping[str, Any] | None:
    own = [s for s in statuses if s.get("context") == context
           and (s.get("creator") or {}).get("login") == "github-actions[bot]"]
    return max(own, key=lambda s: (str(s.get("created_at", "")), int(s.get("id", 0))), default=None)


def eligible(pr: Mapping[str, Any], statuses: Sequence[Mapping[str, Any]],
             reviews: Sequence[Mapping[str, Any]]) -> tuple[bool, str]:
    """May the node review this pull request at its current head now?"""
    head = (pr.get("head") or {}).get("sha")
    if not isinstance(head, str) or not SHA.fullmatch(head):
        return False, "HEAD_INVALID"
    if pr.get("state") != "open" or pr.get("draft"):
        return False, "NOT_OPEN_READY"
    if (pr.get("user") or {}).get("login") != PRINCIPAL:
        return False, "NOT_PRINCIPAL_AUTHORED"  # the delegation covers principal-authored PRs only
    if ((pr.get("head") or {}).get("repo") or {}).get("full_name") != ((pr.get("base") or {}).get("repo") or {}).get("full_name"):
        return False, "FOREIGN_HEAD_REPOSITORY"
    technical = _latest_status(statuses, TECHNICAL_STATUS_CONTEXT)
    if not technical or technical.get("state") != "success":
        return False, "TECHNICAL_DISPOSITION_NOT_SUCCESS"
    if any((r.get("user") or {}).get("login") == DELEGATE and r.get("commit_id") == head
           and r.get("state") in ("APPROVED", "CHANGES_REQUESTED") for r in reviews):
        return False, "ALREADY_REVIEWED_AT_HEAD"  # idempotent: one decisive review per head
    return True, "ELIGIBLE"


def parse_verdict(raw: str, head: str) -> dict[str, Any]:
    """Accept only a complete, head-bound verdict; anything else is no review."""
    try:
        value = json.loads(raw)
    except ValueError as exc:
        raise NodeError("VERDICT_NOT_JSON") from exc
    if not isinstance(value, Mapping) or value.get("schema") != VERDICT_SCHEMA:
        raise NodeError("VERDICT_SCHEMA")
    if value.get("head") != head:
        raise NodeError("VERDICT_HEAD_MISMATCH")
    if value.get("verdict") not in VERDICTS:
        raise NodeError("VERDICT_VALUE")
    findings = value.get("findings")
    if not isinstance(findings, list) or not all(isinstance(f, str) for f in findings):
        raise NodeError("VERDICT_FINDINGS")
    if value["verdict"] == "REQUEST_CHANGES" and not findings:
        raise NodeError("VERDICT_CHANGES_WITHOUT_FINDINGS")
    summary = value.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise NodeError("VERDICT_SUMMARY")
    return {"verdict": value["verdict"], "findings": findings, "summary": summary.strip()}


def review_payload(verdict: Mapping[str, Any], head: str, run_url: str) -> dict[str, Any]:
    lines = [MARKER.format(head=head), "", "**Goldkelch review node** (semantic review, exact head)", "",
             f"- head: `{head}`", f"- verdict: `{verdict['verdict']}`", f"- run: {run_url}", "",
             verdict["summary"]]
    if verdict["findings"]:
        lines += ["", "Findings:"] + [f"- {f}" for f in verdict["findings"]]
    lines += ["", "Semantic review by a separate cognitive instance; submitted with the delegated "
              "reviewer's credential under the Owner's decision of 2026-12-24. No merge is performed by this node."]
    return {"commit_id": head, "event": verdict["verdict"], "body": "\n".join(lines)}


def confirm_submission(review: Mapping[str, Any], head: str, event: str) -> None:
    expected = {"APPROVE": "APPROVED", "REQUEST_CHANGES": "CHANGES_REQUESTED"}[event]
    if ((review.get("user") or {}).get("login") != DELEGATE or review.get("commit_id") != head
            or review.get("state") != expected):
        raise NodeError("SUBMISSION_READBACK_MISMATCH")


def main(argv: Sequence[str]) -> int:
    mode = argv[1] if len(argv) > 1 else ""
    if mode == "eligible":
        pr, statuses, reviews = (json.load(open(p)) for p in argv[2:5])
        ok, reason = eligible(pr, statuses, reviews)
        print(json.dumps({"eligible": ok, "reason": reason, "head": pr["head"]["sha"], "base": pr["base"]["sha"]}))
        return 0
    if mode == "payload":
        verdict = parse_verdict(open(argv[2]).read(), argv[3])
        print(json.dumps(review_payload(verdict, argv[3], argv[4])))
        return 0
    if mode == "confirm":
        confirm_submission(json.load(open(argv[2])), argv[3], argv[4])
        print("CONFIRMED")
        return 0
    raise SystemExit("usage: eligible PR STATUSES REVIEWS | payload VERDICT HEAD RUN_URL | confirm REVIEW HEAD EVENT")


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv))
    except NodeError as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}), file=sys.stderr)
        raise SystemExit(2)
