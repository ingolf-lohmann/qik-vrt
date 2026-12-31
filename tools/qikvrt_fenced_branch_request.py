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

Resumption (``--resume``, run on every push to main): a request branch under
refs/heads/qikvrt-request/ is a persistent continuation ANCHOR, never a standing
write permission. On each event the oldest pending request is re-admitted from
scratch against the state observed NOW -- exactly one open PR, current head,
strict fast-forward, the one writer lease -- so a request whose writer was
unavailable (e.g. the writer itself crashed) is published once the writer is
repaired, without a new message from anyone. Anchors older than
MAX_REQUEST_AGE_DAYS, already contained in their target, or no longer a
fast-forward are skipped with their reason and never published.
"""
from __future__ import annotations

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
REQUEST_BRANCH_PREFIX = "refs/heads/qikvrt-request/"
MAX_REQUEST_AGE_DAYS = 14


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
    return {"target_branch": branch, "expected_head": expected,
            "candidate_head": candidate, "request_ref": request_ref}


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
    main = (api.ref("refs/heads/main") or {}).get("object", {}).get("sha")
    if not isinstance(main, str) or not SHA.fullmatch(main):
        raise RequestBlocked("MAIN_UNREADABLE")
    return {"selected": {"head_sha": r["expected_head"], "head_ref": r["target_branch"],
                         "pull_request": pull["number"]},
            "base_sha": main, "request": r}


def run(api: Any, request: Mapping[str, Any], run_id: int, fence: Any = None,
        *, trusted_main: str | None = None) -> dict[str, Any]:
    """Admit, take the one lease, publish atomically, read back."""
    fence = fence or _load("qikvrt_writer_fence")
    plan = admit(api, request)
    if trusted_main is not None and plan["base_sha"] != trusted_main:
        raise RequestBlocked("TRUSTED_MAIN_DRIFT")
    plan["turn_number"] = run_id   # create-only turn receipt; run ids are unique
    try:
        claim = fence.acquire(api, plan, run_id)
    except RuntimeError as exc:
        cause = getattr(exc, "cause", None)
        raise RequestBlocked("WRITER_ADMISSION_REFUSED:" + str(exc)
                             + (f";cause={cause}" if cause else "")) from exc
    plan.update(writer_claim=claim["writer_claim"], control_sha=claim["control_sha"])
    effect_ref = EFFECT_PREFIX + f"{plan['selected']['pull_request']}/{run_id}"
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
            "effect_ack_done": False}


def pending_requests(api: Any, now: Any, *, megast_only: bool = False) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Request anchors that are still worth admitting, oldest first. Read-only."""
    import datetime
    pending, skipped = [], []
    prefix = "git/matching-refs/heads/qikvrt-request/" + ("megast/candidate/" if megast_only else "")
    for entry in api.call("GET", prefix) or []:
        name, sha = entry.get("ref", ""), (entry.get("object") or {}).get("sha", "")
        rest = name[len(REQUEST_BRANCH_PREFIX):] if name.startswith(REQUEST_BRANCH_PREFIX) else ""
        if not REQUEST.fullmatch(name) or not SHA.fullmatch(sha) or "/" not in rest:
            skipped.append({"request_ref": name, "reason": "REQUEST_REF_MALFORMED"})
            continue
        target = rest.rsplit("/", 1)[0]
        if not BRANCH.fullmatch(target) or target.startswith(RESERVED_TARGETS):
            skipped.append({"request_ref": name, "reason": "TARGET_BRANCH_INVALID"})
            continue
        committed = ((api.call("GET", f"git/commits/{sha}") or {}).get("committer") or {}).get("date", "")
        try:
            moment = datetime.datetime.fromisoformat(committed.replace("Z", "+00:00"))
        except ValueError:
            skipped.append({"request_ref": name, "reason": "CANDIDATE_DATE_UNREADABLE"})
            continue
        if now - moment > datetime.timedelta(days=MAX_REQUEST_AGE_DAYS):
            skipped.append({"request_ref": name, "reason": "ANCHOR_EXPIRED"})
            continue
        current = (api.ref("refs/heads/" + target) or {}).get("object", {}).get("sha")
        if not current:
            skipped.append({"request_ref": name, "reason": "TARGET_BRANCH_ABSENT"})
            continue
        if current == sha:
            skipped.append({"request_ref": name, "reason": "ALREADY_PUBLISHED"})
            continue
        status = (api.call("GET", f"compare/{current}...{sha}") or {}).get("status")
        if status != "ahead":
            reason = "ALREADY_PUBLISHED" if status in ("behind", "identical") else "NOT_A_FAST_FORWARD_OF_CURRENT_HEAD"
            skipped.append({"request_ref": name, "reason": reason})
            continue
        pending.append({"requested_at": moment.isoformat(), "request": {
            "target_branch": target, "expected_head": current, "candidate_head": sha, "request_ref": name}})
    pending.sort(key=lambda p: (p["requested_at"], p["request"]["request_ref"]))
    return pending, skipped


def resume(api: Any, run_id: int, fence: Any = None, now: Any = None) -> dict[str, Any]:
    """Re-admit the oldest pending anchor against the state observed now."""
    import datetime
    pending, skipped = pending_requests(api, now or datetime.datetime.now(datetime.timezone.utc))
    for position, entry in enumerate(pending):
        try:
            admit(api, entry["request"])  # read-only; a refused anchor must not block newer ones
        except RequestBlocked as exc:
            skipped.append({"request_ref": entry["request"]["request_ref"], "reason": str(exc)})
            continue
        # Lease or publication failures are not skipped: they fail the run closed.
        result = run(api, entry["request"], run_id, fence=fence)
        result.update(resumed_from=entry["request"]["request_ref"],
                      still_pending=len(pending) - position - 1, skipped=skipped)
        return result
    return {"state": "NO_PENDING_REQUEST", "skipped": skipped}


def _successful_source(api: Any, upstream: int, main: str) -> dict[str, Any]:
    if (api.repository != "ingolf-lohmann/qik-vrt" or type(upstream) is not int or upstream <= 0
            or not SHA.fullmatch(main)):
        raise RequestBlocked("CI_CONTEXT_INVALID")
    ci = api.call("GET", f"actions/runs/{upstream}")
    actor = (ci.get("actor") or {}).get("id")
    if (ci.get("id") != upstream or ci.get("run_attempt") != 1
            or ci.get("status") != "completed" or ci.get("conclusion") != "success"
            or (ci.get("triggering_actor") or {}).get("id") != actor):
        raise RequestBlocked("CI_SOURCE_REFUSED")
    for key in ("repository", "head_repository"):
        repo = ci.get(key) or {}
        if repo.get("id") != 1273784147 or repo.get("full_name") != api.repository:
            raise RequestBlocked("CI_REPOSITORY_MISMATCH")
    return ci


def ci_request(api: Any, upstream: int, main: str, now: Any = None) -> dict[str, str]:
    """Reconstruct exactly one request from GitHub metadata. Never load a candidate file."""
    import datetime
    ci = _successful_source(api, upstream, main)
    if (ci.get("event") != "push" or ci.get("name") != "QIKVRT CI"
            or ci.get("path") != ".github/workflows/qikvrt_ci.yml"
            or (ci.get("actor") or {}).get("id") not in (371222110, 294949349)):
        raise RequestBlocked("CI_SOURCE_REFUSED")
    branch = ci.get("head_branch") or ""
    candidate = ci.get("head_sha") or ""
    match = re.fullmatch(r"qikvrt-request/(megast/candidate/[0-9]+-[0-9a-f]{12})/[A-Za-z0-9][A-Za-z0-9._-]*", branch)
    if not match or not SHA.fullmatch(candidate):
        raise RequestBlocked("CI_ANCHOR_INVALID")
    jobs = api.call("GET", f"actions/runs/{upstream}/jobs?per_page=100")
    tests = [j for j in jobs["jobs"] if j.get("name") == "test"]
    if (jobs.get("total_count") != len(jobs["jobs"]) or len(tests) != 1
            or tests[0].get("head_sha") != candidate or tests[0].get("run_id") != upstream
            or tests[0].get("conclusion") != "success"):
        raise RequestBlocked("CI_TEST_JOB_MISSING")
    steps = {step["name"]: step.get("conclusion") for step in tests[0]["steps"]}
    if any(steps.get(name) != "success" for name in (
            "Full compile, launcher, protocol, handler, security and TCP/IP tests",
            "Enforce terminal tested-fixpoint disposition",
            "Bind the committed subject actually accepted by the complete test gate")):
        raise RequestBlocked("CI_SUBJECT_UNVERIFIED")

    commit = api.call("GET", "git/commits/" + candidate)
    if commit.get("sha") != candidate or len(commit["parents"]) != 1:
        raise RequestBlocked("CI_PARENT_INVALID")
    request = validate_inputs({"request_ref": "refs/heads/" + branch, "target_branch": match[1],
                               "candidate_head": candidate, "expected_head": commit["parents"][0]["sha"]})
    moment = datetime.datetime.fromisoformat(commit["committer"]["date"].replace("Z", "+00:00"))
    if moment.tzinfo is None or not datetime.timedelta() <= (
            (now or datetime.datetime.now(datetime.timezone.utc)) - moment
    ) <= datetime.timedelta(days=MAX_REQUEST_AGE_DAYS):
        raise RequestBlocked("CI_ANCHOR_OUT_OF_DATE")

    # A branch cannot supply a weaker CI definition or publish a workflow change.
    def github_tree(sha):
        obj = commit if sha == candidate else api.call("GET", "git/commits/" + sha)
        root = obj["tree"]["sha"]
        if obj["sha"] != sha or not SHA.fullmatch(root):
            raise RequestBlocked("CI_COMMIT_MISMATCH")
        tree = api.call("GET", "git/trees/" + root)
        entries = [e for e in tree["tree"] if e["path"] == ".github" and e["type"] == "tree"]
        if (tree.get("sha") != root or tree.get("truncated") is not False
                or len(entries) != 1 or not SHA.fullmatch(entries[0]["sha"])):
            raise RequestBlocked("CI_GITHUB_TREE_UNVERIFIED")
        return entries[0]["sha"]

    proposed = github_tree(candidate)
    if github_tree(request["expected_head"]) != proposed:
        raise RequestBlocked("CI_GITHUB_TREE_DRIFT")
    trusted = github_tree(main)
    if trusted != proposed:
        # A merge may have updated the writer itself since the request was tested.
        def ci_blob(root):
            tree = api.call("GET", f"git/trees/{root}?recursive=1")
            files = [e for e in tree["tree"] if e["path"] == "workflows/qikvrt_ci.yml"
                     and e["type"] == "blob" and e["mode"] == "100644"]
            if (tree.get("sha") != root or tree.get("truncated") is not False
                    or len(files) != 1 or not SHA.fullmatch(files[0]["sha"])):
                raise RequestBlocked("CI_WORKFLOW_UNVERIFIED")
            return files[0]["sha"]
        if ci_blob(trusted) != ci_blob(proposed):
            raise RequestBlocked("CI_WORKFLOW_DRIFT")
    return request


def catch_up(api: Any, upstream: int, main: str, run_id: int, fence: Any = None, now: Any = None) -> dict[str, Any]:
    """An automatic merge may have emitted no push. Recheck earlier tested anchors once."""
    import datetime
    source = _successful_source(api, upstream, main)
    if (source.get("event") != "workflow_dispatch" or source.get("name") != "QIK-VRT backlog executor"
            or source.get("path") != ".github/workflows/qikvrt_backlog_executor.yml"
            or source.get("head_branch") != "main" or source.get("head_sha") != main
            or (source.get("actor") or {}).get("id") != 41898282):
        raise RequestBlocked("BACKLOG_SOURCE_REFUSED")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    pending, skipped = pending_requests(api, now, megast_only=True)
    for item in pending:
        req = item["request"]
        matches = api.call("GET", "actions/runs?event=push&head_sha="
                           + req["candidate_head"] + "&per_page=100")
        try:
            ids = [r["id"] for r in matches["workflow_runs"]
                   if r.get("path") == ".github/workflows/qikvrt_ci.yml"
                   and "refs/heads/" + (r.get("head_branch") or "") == req["request_ref"]]
            if matches["total_count"] != len(matches["workflow_runs"]) or len(ids) != 1:
                raise RequestBlocked("REQUEST_CI_NOT_UNIQUE")
            if ci_request(api, ids[0], main, now) != req:
                raise RequestBlocked("REQUEST_CI_MISMATCH")
            admit(api, req)
        except RequestBlocked as exc:
            skipped.append({"request_ref": req["request_ref"], "reason": str(exc)})
            continue
        # Never try a different writer after acquiring a lease or attempting a publication.
        result = run(api, req, run_id, fence=fence, trusted_main=main)
        result.update(request_ci_run=ids[0], skipped=skipped)
        return result
    return {"state": "NO_TESTED_MEGAST_REQUEST", "skipped": skipped}


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: qikvrt_fenced_branch_request.py <repository> <request.json>|--resume|--from-ci", file=sys.stderr)
        return 2
    import os
    rest = _load("qikvrt_autonomous_self_heal").GitHubREST(argv[1])
    try:
        if argv[2] == "--resume":
            result = resume(rest, int(os.environ["GITHUB_RUN_ID"]))
        elif argv[2] == "--from-ci":
            upstream = int(os.environ["UPSTREAM_RUN"])
            trusted = os.environ["GITHUB_SHA"]
            run_id = int(os.environ["GITHUB_RUN_ID"])
            if os.environ["UPSTREAM_EVENT"] == "workflow_dispatch":
                result = catch_up(rest, upstream, trusted, run_id)
            else:
                request = ci_request(rest, upstream, trusted)
                result = run(rest, request, run_id, trusted_main=trusted)
                result["request_ci_run"] = upstream
        else:
            request = json.loads(pathlib.Path(argv[2]).read_text(encoding="utf-8"))
            result = run(rest, request, int(os.environ["GITHUB_RUN_ID"]))
    except (RequestBlocked, RuntimeError, KeyError, ValueError) as exc:
        print(json.dumps({"state": "HOLD", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
