# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Fenced publication of a requested branch update: the only admitted writer path.

A requester (any session) pushes its candidate commit to a new request branch
refs/heads/qikvrt-request/... (sessions behind a branch-only proxy) or to
refs/qikvrt/requests/...
and dispatches .github/workflows/qikvrt_fenced_branch_request.yml. This module
admits the request only if

* the target is the head branch of exactly one open same-repository PR into main,
* the target head equals the requester's expected head (compare-and-swap),
* the candidate is a strict fast-forward of that head (no commit loss, no force),

and then publishes it through the existing writer fence: acquire() takes the one
repository-wide lease, publish() advances control ref, branch and effect receipt
in one atomic updateRefs. A concurrent or stale request fails closed; nothing is
retried automatically. Branch rulesets reject every other update path.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import pathlib
import re
import sys
from typing import Any, Mapping

REQUEST_PREFIX = "refs/qikvrt/requests/"
EFFECT_PREFIX = "refs/qikvrt/pr-continuation/effects/fenced-request/"
BRANCH = re.compile(r"(?!main\Z)(?!.*\.\.)(?!.*//)[A-Za-z0-9][A-Za-z0-9._/-]{0,199}\Z")
REQUEST = re.compile(r"refs/(?:qikvrt/requests|heads/qikvrt-request)/[A-Za-z0-9][A-Za-z0-9._/-]{0,199}\Z")
RESERVED_TARGETS = ("qikvrt-request/", "preserve/")
SHA = re.compile(r"[0-9a-f]{40}\Z")
OBLIGATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,119}\Z")
OBLIGATION_EFFECT_PREFIX = EFFECT_PREFIX + "obligation/"


def obligation_effect_ref(obligation_id: str) -> str:
    """Deterministic, create-only effect ref of one obligation (Owner 26.12.2026 01:55).

    The writer fence creates the effect ref with beforeOid=0 in the same atomic updateRefs
    as the branch update, so an obligation delivered again -- under a new lease and a new
    head -- cannot take effect twice: the second creation fails and nothing is written.
    Several legitimate partial effects of one obligation use distinct ids ("<id>:<part>").
    The effect ref proves at most-once mutation only; it never completes the obligation:
    DONE(o) needs the verified effect and the EAP/EMP verification as well."""
    return OBLIGATION_EFFECT_PREFIX + hashlib.sha256(obligation_id.encode("utf-8")).hexdigest()[:40]


class RequestBlocked(RuntimeError):
    """The request is not admitted; nothing was written."""


def _load(name: str):
    source = pathlib.Path(__file__).resolve().with_name(name + ".py")
    if not source.is_file() or source.is_symlink():
        raise RequestBlocked("TRUSTED_HELPER_MISSING:" + name)
    spec = importlib.util.spec_from_file_location(name, source)
    module = importlib.util.module_from_spec(spec)
    # A module executed from a file spec must be registered before it runs:
    # @dataclass (and anything else resolving cls.__module__) looks it up in
    # sys.modules and fails with AttributeError otherwise.
    previous = sys.modules.get(name)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        if previous is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = previous
        raise
    return module


def _tree(api: Any, commit: str) -> str | None:
    data = api.call("GET", f"git/commits/{commit}")
    return (data.get("tree") or {}).get("sha") if isinstance(data, dict) else None


def validate_inputs(request: Mapping[str, Any]) -> dict[str, str]:
    branch, expected = request.get("target_branch"), request.get("expected_head")
    candidate, request_ref = request.get("candidate_head"), request.get("request_ref")
    if not isinstance(branch, str) or not BRANCH.fullmatch(branch) or branch.startswith(RESERVED_TARGETS):
        raise RequestBlocked("TARGET_BRANCH_INVALID")
    for name, value in (("EXPECTED_HEAD", expected), ("CANDIDATE_HEAD", candidate)):
        if not isinstance(value, str) or not SHA.fullmatch(value):
            raise RequestBlocked(name + "_INVALID")
    if expected == candidate:
        raise RequestBlocked("NOOP_REQUEST")
    if not isinstance(request_ref, str) or not REQUEST.fullmatch(request_ref) or ".." in request_ref:
        raise RequestBlocked("REQUEST_REF_INVALID")
    out = {"target_branch": branch, "expected_head": expected,
           "candidate_head": candidate, "request_ref": request_ref}
    obligation = request.get("obligation_id")
    if obligation not in (None, ""):
        if not isinstance(obligation, str) or not OBLIGATION.fullmatch(obligation):
            raise RequestBlocked("OBLIGATION_ID_INVALID")
        out["obligation_id"] = obligation
    return out


def admit(api: Any, request: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only admission. Returns the plan for the existing writer fence."""
    r = validate_inputs(request)
    owner = api.repository.split("/", 1)[0]
    pulls = api.call("GET", f"pulls?state=open&base=main&head={owner}:{r['target_branch']}&per_page=2")
    if not isinstance(pulls, list) or len(pulls) != 1:
        raise RequestBlocked("TARGET_REQUIRES_EXACTLY_ONE_OPEN_PR")
    pull = pulls[0]
    head = pull.get("head") or {}
    if (head.get("ref") != r["target_branch"] or (head.get("repo") or {}).get("full_name") != api.repository
            or type(pull.get("number")) is not int or pull["number"] < 1):
        raise RequestBlocked("TARGET_PR_IDENTITY_MISMATCH")
    current = (api.ref("refs/heads/" + r["target_branch"]) or {}).get("object", {}).get("sha")
    if current != r["expected_head"] or head.get("sha") != r["expected_head"]:
        raise RequestBlocked("EXPECTED_HEAD_DRIFT")
    if (api.ref(r["request_ref"]) or {}).get("object", {}).get("sha") != r["candidate_head"]:
        raise RequestBlocked("REQUEST_REF_CANDIDATE_MISMATCH")
    compare = api.call("GET", f"compare/{r['expected_head']}...{r['candidate_head']}")
    if (not isinstance(compare, dict) or compare.get("status") != "ahead"
            or compare.get("behind_by") != 0 or not compare.get("ahead_by")):
        raise RequestBlocked("CANDIDATE_NOT_STRICT_FAST_FORWARD")
    if r.get("obligation_id"):
        existing = (api.ref(obligation_effect_ref(r["obligation_id"])) or {}).get("object", {}).get("sha")
        if existing:
            # the obligation already took effect: never mutate again. Same payload (same tree):
            # the existing effect is reconstructed for acknowledgement; another payload under the
            # same identity is an integrity conflict.
            same = _tree(api, existing) == _tree(api, r["candidate_head"])
            raise RequestBlocked(("OBLIGATION_ALREADY_APPLIED:effect=" + existing) if same
                                 else "OBLIGATION_PAYLOAD_CONFLICT")
    main = (api.ref("refs/heads/main") or {}).get("object", {}).get("sha")
    if not isinstance(main, str) or not SHA.fullmatch(main):
        raise RequestBlocked("MAIN_UNREADABLE")
    return {"selected": {"head_sha": r["expected_head"], "head_ref": r["target_branch"],
                         "pull_request": pull["number"]},
            "base_sha": main, "request": r}


def run(api: Any, request: Mapping[str, Any], run_id: int, fence: Any = None) -> dict[str, Any]:
    """Admit, take the one lease, publish atomically, read back."""
    fence = fence or _load("qikvrt_writer_fence")
    plan = admit(api, request)
    plan["turn_number"] = run_id   # create-only turn receipt; run ids are unique
    try:
        claim = fence.acquire(api, plan, run_id)
    except RuntimeError as exc:
        cause = getattr(exc, "cause", None)
        raise RequestBlocked("WRITER_ADMISSION_REFUSED:" + str(exc)
                             + (f";cause={cause}" if cause else "")) from exc
    plan.update(writer_claim=claim["writer_claim"], control_sha=claim["control_sha"])
    obligation = plan["request"].get("obligation_id")
    effect_ref = (obligation_effect_ref(obligation) if obligation
                  else EFFECT_PREFIX + f"{plan['selected']['pull_request']}/{run_id}")
    try:
        published = fence.publish(api, plan, plan["request"]["candidate_head"], effect_ref=effect_ref)
    except RuntimeError as exc:
        raise RequestBlocked("FENCED_PUBLICATION_REFUSED:" + str(exc)) from exc
    head = (api.ref("refs/heads/" + plan["selected"]["head_ref"]) or {}).get("object", {}).get("sha")
    if head != plan["request"]["candidate_head"]:
        raise RequestBlocked("PUBLICATION_READBACK_MISMATCH")
    return {"state": "FENCED_BRANCH_PUBLISHED", "pull_request": plan["selected"]["pull_request"],
            "target_branch": plan["selected"]["head_ref"], "previous_head": plan["selected"]["head_sha"],
            "head": head, "fencing_epoch": published["fencing_epoch"], "effect_ref": effect_ref,
            "obligation_id": obligation,
            "effect_ack_done": False}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: qikvrt_fenced_branch_request.py <repository> <request.json>", file=sys.stderr)
        return 2
    import os
    rest = _load("qikvrt_autonomous_self_heal").GitHubREST(argv[1])
    request = json.loads(pathlib.Path(argv[2]).read_text(encoding="utf-8"))
    try:
        result = run(rest, request, int(os.environ["GITHUB_RUN_ID"]))
    except (RequestBlocked, RuntimeError, KeyError, ValueError) as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
