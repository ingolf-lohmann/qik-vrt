#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Bounded repository-native QIK-VRT self-healing controller."""
from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile
import stat
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "state/autonomy/AUTONOMOUS_SELF_HEALING_CONTRACT_V1.json"
DEPENDENCY_POLICY = ROOT / "policy/QIKVRT_FULL_NODE_RECOVERY_AND_DERIVATION_V1.json"
DELEGATION = (
    ROOT
    / "state/authorization/delegations/"
    "OWNER_AUTONOMOUS_REPOSITORY_CONTINUATION_V2.json"
)
PROMOTION_CONDITIONS = (
    "CURRENT_BASE_REOBSERVED",
    "HEAD_UNCHANGED",
    "DIFF_ALLOWLISTED",
    "NO_EXTERNAL_EFFECT",
    "ALL_APPLICABLE_GATES_TERMINAL_GREEN",
    "NO_COMPETING_WRITER",
)


class SelfHealBlock(RuntimeError):
    pass


# A trusted workflow copies this controller before checking out a candidate.
# Generated projections/data are outside the control plane. New workflow/test/
# policy/tool paths are included automatically, so additions cannot evade it.
PIPELINE_PREFIXES = (
    ".github/workflows/", "tools/", "tests/", "runtime/toolchains/",
    "policy/", "state/autonomy/", "state/authorization/", "src/",
)
PIPELINE_FILES = {".gitattributes", "AI", "AI_CONTEXT.json", "AGENTS.md", "AI_ADAPTERS.json", "Makefile"}
PIPELINE_REQUIRED = {"Makefile", "AGENTS.md", "tools/qikvrt_autonomous_self_heal.py"}
PIPELINE_SCHEMA = "qikvrt_pipeline_binding_v1"


def _pipeline_path(path: str) -> bool:
    return path in PIPELINE_FILES or path.startswith(PIPELINE_PREFIXES)


def pipeline_binding(repository: pathlib.Path, reference: str | None = None) -> dict[str, Any]:
    """Bounded read-only inventory of exact Git checkout bytes and modes.

    A reference is an externally selected trusted full SHA, never candidate data.
    Without a reference, include tracked and untracked protected working files.
    This local filesystem/Git observation does not authenticate an external node.
    """
    root = repository.resolve(strict=True)
    if reference is not None and (len(reference) != 40
            or any(c not in "0123456789abcdef" for c in reference)):
        raise SelfHealBlock("pipeline reference must be a full Git SHA-1")
    command = (["git", "ls-tree", "-r", "-l", "-z", "--full-tree", reference]
               if reference else ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    try:
        raw = subprocess.check_output(command, cwd=root, timeout=60, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as exc:
        raise SelfHealBlock("pipeline Git observation failed") from exc
    if len(raw) > 4 * 1024 * 1024:
        raise SelfHealBlock("pipeline inventory bound exceeded")
    entries = {}
    total_bytes = 0
    for item in raw.split(b"\0"):
        if not item:
            continue
        if reference:
            metadata, path_raw = item.split(b"\t", 1)
            mode, kind, blob, raw_size = metadata.decode("ascii").split()
            path = path_raw.decode("utf-8")
        else:
            path = item.decode("utf-8")
        if not _pipeline_path(path):
            continue
        if reference:
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise SelfHealBlock("pipeline requires regular files: " + path)
            if int(raw_size) > 16 * 1024 * 1024:
                raise SelfHealBlock("pipeline reference file size rejected: " + path)
            try:
                # Reference bytes must use the trusted checkout's Git attributes:
                # e.g. LF blobs become CRLF PowerShell files on checkout. This
                # runs before candidate checkout under trusted runner Git config.
                content = subprocess.check_output(
                    ["git", "cat-file", "--filters", reference + ":" + path],
                    cwd=root, timeout=60, stderr=subprocess.PIPE)
            except subprocess.CalledProcessError as exc:
                raise SelfHealBlock("pipeline reference checkout observation failed") from exc
            if len(content) > 16 * 1024 * 1024:
                raise SelfHealBlock("pipeline filtered file size rejected: " + path)
        else:
            file = root / path
            if any(parent.is_symlink() for parent in file.parents if parent != root):
                raise SelfHealBlock("pipeline parent symlink: " + path)
            before = file.lstat()
            if not stat.S_ISREG(before.st_mode) or before.st_size > 16 * 1024 * 1024:
                raise SelfHealBlock("pipeline file type/size rejected: " + path)
            content = file.read_bytes()
            after = file.lstat()
            if (before.st_ino, before.st_size, before.st_mtime_ns, before.st_mode) != (
                    after.st_ino, after.st_size, after.st_mtime_ns, after.st_mode):
                raise SelfHealBlock("pipeline file changed while reading: " + path)
            mode = "100755" if before.st_mode & 0o111 else "100644"
        total_bytes += len(content)
        if total_bytes > 256 * 1024 * 1024:
            raise SelfHealBlock("pipeline total byte bound exceeded")
        blob = hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest()
        entries[path] = {"path": path, "mode": mode, "blob": blob}
    if not PIPELINE_REQUIRED <= set(entries) or len(entries) > 10000:
        raise SelfHealBlock("pipeline inventory incomplete or excessive")
    records = [entries[path] for path in sorted(entries)]
    digest = hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"schema": PIPELINE_SCHEMA, "records": records, "sha256": digest}


def verify_pipeline_binding(expected: Any, observed: Any) -> None:
    for binding in (expected, observed):
        if (not isinstance(binding, dict) or set(binding) != {"schema", "records", "sha256"}
                or binding["schema"] != PIPELINE_SCHEMA or not isinstance(binding["records"], list)):
            raise SelfHealBlock("malformed pipeline binding")
        records = binding["records"]
        if len(records) > 10000 or any(not isinstance(r, dict)
                or set(r) != {"path", "mode", "blob"} or not isinstance(r["path"], str)
                or r["mode"] not in {"100644", "100755"} or not isinstance(r["blob"], str)
                or len(r["blob"]) != 40 or any(c not in "0123456789abcdef" for c in r["blob"])
                for r in records):
            raise SelfHealBlock("malformed pipeline records")
        paths = [r["path"] for r in records]
        if (paths != sorted(set(paths)) or not PIPELINE_REQUIRED <= set(paths)
                or any(not _pipeline_path(p) for p in paths)):
            raise SelfHealBlock("pipeline record coverage/order differs")
        digest = hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if binding["sha256"] != digest:
            raise SelfHealBlock("pipeline binding digest mismatch")
    if expected != observed:
        raise SelfHealBlock("PIPELINE_INVARIANT_MISMATCH_REQUIRES_SEPARATE_REVIEW")


def continuation_verification_decision(statuses: Any) -> str:
    """A clean NOOP still needs its dedicated verifier. Never blind redispatch.

    Statuses must come from the authenticated exact-commit status GET. Existing
    status is only a readback obligation, never acceptance or independent review.
    """
    if not isinstance(statuses, list) or any(not isinstance(s, dict) for s in statuses):
        raise SelfHealBlock("malformed exact-head status response")
    existing = [s for s in statuses if s.get("context") == "QIKVRT autonomous exact-head verification"]
    if len(existing) > 1:
        raise SelfHealBlock("ambiguous dedicated verifier status")
    if not existing:
        return "DISPATCH_REQUIRED"
    if existing[0].get("state") not in {"pending", "success", "failure", "error"}:
        raise SelfHealBlock("unknown dedicated verifier state")
    return "EXISTING_VERIFICATION_REQUIRES_READBACK"


def ci_continuation_receipt(repository: pathlib.Path, reference: str | None,
                            outcome: str | None, repository_name: str | None,
                            event: str | None, run_id: int | None,
                            run_attempt: int | None) -> dict[str, Any]:
    """Consume the repository command; retain a finite run's next obligation.

    This read-only receipt neither dispatches a writer nor accepts the product.
    A failed test stays failed while the native continuation remains obligated.
    """
    if (reference is None or len(reference) != 40
            or any(c not in "0123456789abcdef" for c in reference)):
        raise SelfHealBlock("CI continuation requires an exact current HEAD")
    if (outcome not in {"success", "failure", "cancelled", "skipped"}
            or event not in {"push", "pull_request", "workflow_dispatch"}
            or type(run_id) is not int or run_id < 1
            or type(run_attempt) is not int or run_attempt < 1
            or not isinstance(repository_name, str) or repository_name.count("/") != 1):
        raise SelfHealBlock("CI execution witness is incomplete")
    root = repository.resolve(strict=True)
    if root != ROOT.resolve():
        raise SelfHealBlock("CI must consume its own repository-native controller")

    def git(*arguments: str) -> bytes:
        return subprocess.check_output(["git", *arguments], cwd=root,
                                       timeout=60, stderr=subprocess.PIPE)

    head, tree = git("rev-parse", "HEAD", "HEAD^{tree}").decode("ascii").splitlines()
    if head != reference:
        raise SelfHealBlock("CI continuation subject changed; fresh binding required")
    contract = load_contract()
    # Bind actual executed bytes, not the stale commit identity of a dirty tree.
    for path in (CONTRACT.relative_to(ROOT).as_posix(), DEPENDENCY_POLICY.relative_to(ROOT).as_posix(),
                 "tools/qikvrt_autonomous_self_heal.py", "tools/qikvrt_mesh_recovery.py",
                 "tools/qikvrt_seed_common.py", "tools/qikvrt_subprocess.py",
                 "tools/qikvrt_workflow_executor.py"):
        if git("show", head + ":" + path) != (root / path).read_bytes():
            raise SelfHealBlock("CI command bytes differ from the bound subject")
    if git("rev-parse", "HEAD").decode("ascii").strip() != head:
        raise SelfHealBlock("CI continuation subject changed during readback")
    return {
        "schema": "qikvrt_native_ci_continuation_receipt_v1",
        "owner_command": contract["continuous_integration"]["owner_command"],
        "gap_and_cause_priority": contract["gap_and_cause_priority"],
        "contract_sha256": hashlib.sha256(CONTRACT.read_bytes()).hexdigest(),
        "execution_routing": contract["execution_routing"],
        "dependency_policy_sha256": hashlib.sha256(DEPENDENCY_POLICY.read_bytes()).hexdigest(),
        "repository": repository_name, "head": head, "tree": tree,
        "execution": {"event": event, "run_id": run_id,
                      "run_attempt": run_attempt, "terminal_test_outcome": outcome},
        "state": "EFFECT_ACK_CONTINUE", "global_ci_stop": False,
        "next_required_action": ("REOBSERVE_ADMITTED_NATIVE_CONTINUATION"
                                 if outcome == "success" else
                                 "CLASSIFY_FAILURE_AND_EXECUTE_ONLY_ADMITTED_REPAIR"),
        "continuation_workflow": contract["pull_request_continuation"]["workflow_path"],
        "predecessor_evidence_transfer": False, "writer_authorization_implied": False,
        "ordinary_release": False, "effect_ack_done": False,
    }


@dataclass(frozen=True)
class CommandResult:
    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str


def run(command: Sequence[str], timeout: int = 900) -> CommandResult:
    completed = subprocess.run(
        list(command),
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    return CommandResult(
        tuple(command),
        completed.returncode,
        completed.stdout,
        completed.stderr,
    )


def _load_json(path: pathlib.Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise SelfHealBlock(f"{label} cannot be loaded: {exc}") from exc
    if not isinstance(value, dict):
        raise SelfHealBlock(f"{label} must be a JSON object")
    return value


def _validate_promotion_policy(
    policy: Any,
    *,
    proposal_workflow_may_merge: bool | None,
    standing_delegation: bool | None,
) -> Mapping[str, Any]:
    if not isinstance(policy, Mapping):
        raise SelfHealBlock("promotion policy is absent")
    if policy.get("unconditional_automatic_merge") != "FORBIDDEN":
        raise SelfHealBlock("unconditional automatic merge must remain forbidden")
    if policy.get("expected_head_bound_promotion") != "ALLOWED_ONLY_IF":
        raise SelfHealBlock("expected-head-bound promotion policy differs")
    if policy.get("conditions") != list(PROMOTION_CONDITIONS):
        raise SelfHealBlock("expected-head-bound promotion conditions differ")
    if policy.get("requires_existing_repository_bound_promotion_contract") is not True:
        raise SelfHealBlock("repository-bound promotion contract is required")
    if policy.get("general_auto_merge_authorization") is not False:
        raise SelfHealBlock("general automatic-merge authorization is forbidden")
    if (
        proposal_workflow_may_merge is not None
        and policy.get("proposal_workflow_may_merge")
        is not proposal_workflow_may_merge
    ):
        raise SelfHealBlock("proposal workflow promotion boundary differs")
    if (
        standing_delegation is not None
        and policy.get("standing_delegation") is not standing_delegation
    ):
        raise SelfHealBlock("standing promotion delegation differs")
    return policy


def load_delegation() -> dict[str, Any]:
    value = _load_json(DELEGATION, "autonomous continuation delegation")
    if value.get("schema") != "qikvrt_owner_autonomous_repository_continuation_v2":
        raise SelfHealBlock("delegation schema mismatch")
    if value.get("authorization_scope", {}).get("state") != "ACTIVE":
        raise SelfHealBlock("autonomous continuation delegation is not active")
    _validate_promotion_policy(
        value.get("promotion_policy"),
        proposal_workflow_may_merge=None,
        standing_delegation=True,
    )
    if "unconditional_automatic_merge_or_unbound_promotion" not in set(
        value.get("not_authorized", [])
    ):
        raise SelfHealBlock("delegation does not forbid unbound promotion")
    return value


def _validate_handlers(handlers: Any) -> list[dict[str, Any]]:
    if not isinstance(handlers, list) or not handlers:
        raise SelfHealBlock("allowlisted_handlers must be a non-empty list")
    result: list[dict[str, Any]] = []
    failure_classes: set[str] = set()
    for raw in handlers:
        if not isinstance(raw, dict):
            raise SelfHealBlock("each repair handler must be an object")
        failure_class = raw.get("failure_class")
        if not isinstance(failure_class, str) or not failure_class:
            raise SelfHealBlock("repair handler failure_class is missing")
        if failure_class in failure_classes:
            raise SelfHealBlock(f"duplicate repair handler: {failure_class}")
        failure_classes.add(failure_class)
        for key in ("probe", "repair", "mutable_paths"):
            value = raw.get(key)
            if not isinstance(value, list) or not value or not all(
                isinstance(item, str) and item for item in value
            ):
                raise SelfHealBlock(f"{failure_class} has invalid {key}")
        signature = raw.get("failure_signature")
        if signature is not None and (
            not isinstance(signature, str) or not signature
        ):
            raise SelfHealBlock(f"{failure_class} has invalid failure_signature")
        result.append(raw)
    order = [handler["failure_class"] for handler in result]
    if (
        "PUBLICATION_OVERVIEW_DRIFT" in order
        and "REPOSITORY_NATIVE_INTEGRITY_STALE" in order
        and order.index("PUBLICATION_OVERVIEW_DRIFT")
        > order.index("REPOSITORY_NATIVE_INTEGRITY_STALE")
    ):
        raise SelfHealBlock("publication overview repair must precede integrity repair")
    return result


def load_contract() -> dict[str, Any]:
    value = _load_json(CONTRACT, "autonomous self-healing contract")
    if value.get("schema") != "qikvrt_autonomous_self_healing_contract_v1":
        raise SelfHealBlock("contract schema mismatch")
    validate_repair_handoff_contract(value)
    validate_gap_cause_priority(value)
    routing = value.get("execution_routing", {})
    routing_required = {
        "rule_id": "QIKVRT_REPOSITORY_OWNS_EXECUTION_V1",
        "repository_tasks_executor": "REPOSITORY_NATIVE_CI_CD_AND_ADMITTED_MESH_EXECUTORS",
        "external_trigger_owns_repository_execution": False,
        "external_schedule_required_for_repository_liveness": False,
        "dependency_mirroring_policy": DEPENDENCY_POLICY.relative_to(ROOT).as_posix(),
        "dependency_mirroring_rule_id": "QIKVRT_CQF_POST_BINDING_REPOSITORY_MIRRORING_V1",
        "all_other_external_dependencies_in_scope": True,
        "external_dependency_after_successful_binding": "REPLACE_WITH_VERIFIED_REPOSITORY_MIRROR",
    }
    if (not isinstance(routing, dict) or any(type(routing.get(k)) is not type(v)
            or routing.get(k) != v for k, v in routing_required.items())):
        raise SelfHealBlock("repository execution and CQF mirroring invariant is absent or weakened")
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        from tools.qikvrt_mesh_recovery import RecoveryError, validate_dependency_mirroring_requirement
    except ImportError as exc:
        raise SelfHealBlock("repository dependency verifier closure is missing") from exc
    try:
        validate_dependency_mirroring_requirement(
            _load_json(DEPENDENCY_POLICY, "dependency mirroring policy"), required=True)
    except RecoveryError as exc:
        raise SelfHealBlock(str(exc)) from exc
    continuous = value.get("continuous_integration", {})
    owner = continuous.get("owner_command", {})
    if (owner.get("literal") != "Never stop CI" or owner.get("issuer") != "Ingolf Lohmann"
            or continuous.get("scope") != "REPOSITORY_NATIVE_CI"
            or continuous.get("active") is not True
            or any(continuous.get(key) is not False for key in (
                "first_success_terminal", "first_failure_terminal",
                "release_done_stops_ci", "blocked_lane_stops_global_ci"))
            or continuous.get("bounded_jobs_and_fail_closed_writers") is not True):
        raise SelfHealBlock("repository-native Never stop CI invariant is absent or weakened")
    execution_model = value.get("execution_model", {})
    if execution_model.get("promotion") != "expected_head_bound_only":
        raise SelfHealBlock("promotion must remain expected-head-bound")
    contract_policy = _validate_promotion_policy(
        value.get("promotion_policy"),
        proposal_workflow_may_merge=False,
        standing_delegation=None,
    )
    delegation = load_delegation()
    delegation_policy = delegation["promotion_policy"]
    if contract_policy["conditions"] != delegation_policy["conditions"]:
        raise SelfHealBlock("contract and delegation promotion conditions differ")
    if value.get("promotion_gate_order") != [
        "NEW_CURRENT_MAIN_DRAFT",
        "REPOSITORY_NATIVE_INTEGRITY_MATERIALIZATION",
        "EXACT_HEAD_GATES",
        "EXPECTED_HEAD_BOUND_PROMOTION",
    ]:
        raise SelfHealBlock("promotion gate order differs")
    forbidden = set(value.get("forbidden_effects", []))
    if not {
        "unconditional_automatic_merge",
        "unbound_or_stale_head_promotion",
        "force_push",
        "zenodo_mutation",
        "ietf_mutation",
        "deployment",
    }.issubset(forbidden):
        raise SelfHealBlock("forbidden-effect boundary differs")
    candidate = value.get("candidate_contract", {})
    if (
        candidate.get("pull_request_mode") != "draft"
        or candidate.get("deduplicate_by")
        != "base_revision_and_semantic_fingerprint"
        or candidate.get("proposal_workflow_may_merge") is not False
    ):
        raise SelfHealBlock("candidate review boundary differs")
    value["allowlisted_handlers"] = _validate_handlers(
        value.get("allowlisted_handlers")
    )
    return value


def allowed_paths(contract: dict[str, Any]) -> set[str]:
    result: set[str] = set()
    for handler in contract["allowlisted_handlers"]:
        result.update(handler["mutable_paths"])
    return result


def changed_paths() -> list[str]:
    result = run(("git", "diff", "--name-only", "--"), timeout=60)
    if result.returncode:
        raise SelfHealBlock(result.stderr.strip() or "git diff failed")
    return sorted(line for line in result.stdout.splitlines() if line)


def semantic_fingerprint(paths: Sequence[str]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        payload = (ROOT / path).read_bytes()
        digest.update(path.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(payload).digest())
    return digest.hexdigest()


def candidate_identity(base_revision: str, fingerprint: str) -> str:
    if (
        len(base_revision) != 40
        or any(character not in "0123456789abcdef" for character in base_revision)
    ):
        raise SelfHealBlock("base revision is not a Git SHA-1")
    if (
        len(fingerprint) != 64
        or any(character not in "0123456789abcdef" for character in fingerprint)
    ):
        raise SelfHealBlock("semantic fingerprint is not a SHA-256")
    payload = (
        base_revision.encode("ascii")
        + b"\0"
        + fingerprint.encode("ascii")
    )
    return hashlib.sha256(payload).hexdigest()


def observed_base_revision() -> str:
    result = run(("git", "rev-parse", "--verify", "HEAD^{commit}"), timeout=60)
    value = result.stdout.strip()
    if result.returncode or len(value) != 40:
        raise SelfHealBlock(result.stderr.strip() or "cannot bind current HEAD")
    return value


def repair_handler(handler: dict[str, Any]) -> dict[str, Any]:
    probe = run(tuple(handler["probe"]))
    if probe.returncode == 0:
        return {"failure_class": handler["failure_class"], "state": "NOOP"}
    combined = probe.stdout + "\n" + probe.stderr
    signature = handler.get("failure_signature")
    if signature and signature not in combined:
        raise SelfHealBlock(
            f"{handler['failure_class']} probe did not emit its exact failure signature"
        )
    if (
        handler["failure_class"] == "ANTICIPATION_PROJECTION_DRIFT"
        and "projection drift:" not in combined
    ):
        raise SelfHealBlock(
            "anticipation failure is not an allowlisted projection drift"
        )
    repair = run(tuple(handler["repair"]))
    if repair.returncode:
        raise SelfHealBlock(
            f"repair failed for {handler['failure_class']}: "
            f"{repair.stderr.strip() or repair.stdout.strip()}"
        )
    # Successful execution is not proof that the original operation works.
    # Repeat the identical probe before granting even a scoped symptom result.
    readback = run(tuple(handler["probe"]))
    if readback.returncode:
        raise SelfHealBlock(
            f"original operation still fails after repair for {handler['failure_class']}; "
            "gap and cause remain OWNER_HIGHEST open obligations"
        )

    def observation(result: CommandResult) -> dict[str, Any]:
        return {"command": list(result.command), "returncode": result.returncode,
                "stdout_sha256": hashlib.sha256(result.stdout.encode("utf-8")).hexdigest(),
                "stderr_sha256": hashlib.sha256(result.stderr.encode("utf-8")).hexdigest()}

    return {"failure_class": handler["failure_class"],
            "state": "SYMPTOM_VERIFIED_CAUSE_OPEN", "priority": "OWNER_HIGHEST",
            "original_operation_verified": True,
            "probe_before": observation(probe), "repair_command": observation(repair),
            "probe_after": observation(readback),
            "cause": "UNESTABLISHED", "cause_closed": False,
            "repair_complete": False, "effect_ack_done": False,
            "next_required_action": "ESTABLISH_AND_REPAIR_CAUSE_WITH_REGRESSION_AND_FRESH_READBACK"}


def execute(apply: bool) -> dict[str, Any]:
    contract = load_contract()
    initial = run(
        ("git", "status", "--porcelain=v1", "--untracked-files=all"),
        timeout=60,
    )
    if initial.returncode or initial.stdout.strip():
        raise SelfHealBlock("controller requires a clean repository")
    base_revision = observed_base_revision()
    before_pipeline = pipeline_binding(ROOT)
    boot = run(
        (
            "python3",
            "-B",
            "tools/ai_runtime_bootloader.py",
            "--profile",
            "all",
            "--json",
        )
    )
    if boot.returncode not in (0, 2):
        raise SelfHealBlock("AI runtime bootloader returned an unrecognized state")
    actions: list[dict[str, Any]] = []
    if apply:
        for handler in contract["allowlisted_handlers"]:
            actions.append(repair_handler(handler))
    paths = changed_paths()
    unexpected = sorted(set(paths) - allowed_paths(contract))
    if unexpected:
        raise SelfHealBlock(f"non-allowlisted mutation: {unexpected}")
    verify_pipeline_binding(before_pipeline, pipeline_binding(ROOT))
    fingerprint = semantic_fingerprint(paths) if paths else None
    candidate_id = (
        candidate_identity(base_revision, fingerprint)
        if fingerprint is not None
        else None
    )
    state = "CANDIDATE_READY" if paths else "NOOP"
    return {
        "schema": "qikvrt_autonomous_self_heal_result_v1",
        "state": state,
        "observed_base_revision": base_revision,
        "semantic_fingerprint": fingerprint,
        "candidate_identity": candidate_id,
        "changed_paths": paths,
        "actions": actions,
        "gap_and_cause_priority": contract["gap_and_cause_priority"],
        "pipeline_binding_sha256": before_pipeline["sha256"],
        "pipeline_invariant_verified": True,
        "external_effect": "NONE",
        "promotion_policy": {
            "unconditional_automatic_merge": "FORBIDDEN",
            "expected_head_bound_promotion": "ALLOWED_ONLY_IF",
            "conditions": list(PROMOTION_CONDITIONS),
        },
        "completion_claims": {
            "PASS": False,
            "FINAL_PASS": False,
            "EFFECT_ACK_DONE": False,
            "FULL_SYNC": False,
            "SYMMETRIC_CANONICALITY": False,
        },
    }


PR_MARKER = "<!-- qikvrt-autonomous-self-heal:enabled -->"
RECONCILE_MARKER = "<!-- qikvrt-autonomous-reconcile:enabled -->"
# Identities under which THIS autonomous writer pushes. None of them may be the
# delegate that admits a ready PR for reconcile (NO_SELF_GRANT).
WRITER_IDENTITIES = frozenset({
    "qik-vrt-autonomous-pr-continuation",
    "qik-vrt-autonomous-pr-continuation[bot]",
    "github-actions[bot]",
})
CONTINUATION_MARKER = "<!-- qikvrt-autonomous-pr-continuation -->"
CONTINUATION_REFS = "refs/qikvrt/pr-continuation/"
SHA_PATTERN = re.compile(r"[0-9a-f]{40}\Z")
ATTEMPT_PATTERN = re.compile(
    re.escape(CONTINUATION_REFS)
    + r"attempts/([1-9][0-9]*)-([1-9][0-9]*)-([0-9a-f]{40})-([0-9a-f]{40})-([1-9][0-9]*)\Z"
)


class GitHubREST:
    """Use Git Data REST and GitHub GraphQL for atomic multi-ref CAS."""

    def __init__(self, repository: str):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise SelfHealBlock("invalid repository identity")
        self.repository = repository
        self.prefix = f"repos/{repository}/"

    def call(self, method: str, path: str, payload: Any = None) -> Any:
        endpoint = self.prefix + path if path else self.prefix.rstrip("/")
        command = ["gh", "api", "--method", method, endpoint]
        if payload is not None:
            command += ["--input", "-"]
        result = subprocess.run(command, input=None if payload is None else json.dumps(payload),
                                text=True, capture_output=True, timeout=120, check=False)
        if result.returncode:
            match = re.search(r"HTTP ([0-9]{3})", result.stderr)
            code = match.group(1) if match else "AMBIGUOUS_TRANSPORT"
            raise SelfHealBlock(f"REST {method} {path}: {code}; no automatic retry")
        return json.loads(result.stdout) if result.stdout.strip() else None

    def pages(self, path: str) -> list[Any]:
        result = subprocess.run(["gh", "api", "--method", "GET", "--paginate", "--slurp",
                                 self.prefix + path], text=True, capture_output=True,
                                timeout=120, check=False)
        if result.returncode:
            raise SelfHealBlock(f"complete REST inventory unavailable: {path}")
        pages = json.loads(result.stdout)
        if not isinstance(pages, list) or not all(isinstance(page, list) for page in pages):
            raise SelfHealBlock(f"invalid REST page inventory: {path}")
        return [item for page in pages for item in page]

    def ref(self, ref: str) -> Any:
        try:
            return self.call("GET", "git/ref/" + ref.removeprefix("refs/"))
        except SelfHealBlock as exc:
            if ": 404;" in str(exc):
                return None
            raise

    def create_once(self, ref: str, sha: str) -> bool:
        """A rejected/ambiguous acquisition never grants permission to act."""
        existing = self.ref(ref)
        if existing is not None:
            if existing.get("ref") != ref or existing.get("object", {}).get("sha") != sha:
                raise SelfHealBlock("conflicting immutable continuation receipt: " + ref)
            return False
        try:
            self.call("POST", "git/refs", {"ref": ref, "sha": sha})
        except SelfHealBlock:
            # Independent observation is safe. Even a matching ref cannot prove
            # ownership after a timeout or a race; only a confirmed create can.
            self.ref(ref)
            raise
        observed = self.ref(ref)
        if observed is None or observed.get("ref") != ref or observed.get("object", {}).get("sha") != sha:
            raise SelfHealBlock("immutable continuation receipt readback mismatch")
        return True


    @staticmethod
    def record_once(path: pathlib.Path, value: Any) -> None:
        """Durable original request/response bytes; an existing intent is never overwritten."""
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        descriptor = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)

    def atomic_request(self, changes: list[dict[str, str]], *, operation_id: str) -> dict[str, Any]:
        """Prepare the fixed existing updateRefs operation without submitting it."""
        if not changes or not all(
            isinstance(c, dict) and
            set(c) == {"name", "beforeOid", "afterOid"} and
            c["name"].startswith("refs/") and
            all(SHA_PATTERN.fullmatch(c[k] or "") for k in ("beforeOid", "afterOid"))
            for c in changes
        ):
            raise SelfHealBlock("INVALID_ATOMIC_REF_TRANSACTION")
        if (len({change["name"] for change in changes}) != len(changes)
                or not isinstance(operation_id, str)
                or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", operation_id)):
            raise SelfHealBlock("INVALID_ATOMIC_REF_TRANSACTION")
        metadata = self.call("GET", "")
        repository_id = metadata.get("node_id") if isinstance(metadata, dict) else None
        if not isinstance(repository_id, str) or not repository_id:
            raise SelfHealBlock("GITHUB_REPOSITORY_NODE_ID_REQUIRED")
        mutation = ("mutation($input:UpdateRefsInput!){updateRefs(input:$input)"
                    "{clientMutationId}}")
        return {"query": mutation, "variables": {"input": {
            "repositoryId": repository_id, "clientMutationId": operation_id,
            "refUpdates": changes,
        }}}

    def atomic_refs(self, changes: list[dict[str, str]], *, operation_id: str,
                    journal: pathlib.Path | None = None,
                    expected_request: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """One POST, original response preservation, no replay on any outcome."""
        payload = self.atomic_request(changes, operation_id=operation_id)
        if expected_request is not None and payload != expected_request:
            raise SelfHealBlock("ATOMIC_REQUEST_DRIFT")
        if journal is not None:
            self.record_once(journal / "request.json", payload)
        try:
            result = subprocess.run(
                ["gh", "api", "graphql", "--input", "-"],
                input=json.dumps(payload, separators=(",", ":")), text=True,
                capture_output=True, check=False, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            if journal is not None:
                self.record_once(journal / "response.json", {
                    "returncode": None, "transport_error": type(exc).__name__,
                    "stdout": (getattr(exc, "stdout", None) or b"").decode("utf-8", "replace")
                        if isinstance(getattr(exc, "stdout", None), bytes)
                        else (getattr(exc, "stdout", None) or ""),
                })
            raise SelfHealBlock("ATOMIC_REF_TRANSPORT_UNCONFIRMED; readback only") from exc
        if journal is not None:
            self.record_once(journal / "response.json", {
                "returncode": result.returncode, "stdout": result.stdout,
                "stderr": result.stderr, "transport_error": None,
            })
        if result.returncode:
            raise SelfHealBlock("ATOMIC_REF_CAS_REJECTED_OR_AMBIGUOUS; readback only")
        try:
            outcome = json.loads(result.stdout)
        except (ValueError, TypeError) as exc:
            raise SelfHealBlock("ATOMIC_REF_RESPONSE_INVALID; readback only") from exc
        data = outcome.get("data") if isinstance(outcome, dict) else None
        updated = data.get("updateRefs") if isinstance(data, dict) else None
        if (not isinstance(outcome, dict) or "errors" in outcome
                or not isinstance(updated, dict) or updated.get("clientMutationId") != operation_id):
            raise SelfHealBlock("ATOMIC_REF_CAS_NOT_CONFIRMED; readback only")
        return outcome


def _writer_fence():
    """Load only the helper colocated with this trusted controller byte source."""
    source = pathlib.Path(__file__).resolve().with_name("qikvrt_writer_fence.py")
    if not source.is_file() or source.is_symlink():
        raise SelfHealBlock("TRUSTED_WRITER_FENCE_HELPER_MISSING")
    spec = importlib.util.spec_from_file_location("qikvrt_colocated_writer_fence", source)
    if spec is None or spec.loader is None:
        raise SelfHealBlock("TRUSTED_WRITER_FENCE_HELPER_INVALID")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _structural_pr_ok(pr: Mapping[str, Any], repository: str) -> bool:
    head, base = pr.get("head") or {}, pr.get("base") or {}
    return (pr.get("state") == "open"
            and (head.get("repo") or {}).get("full_name") == repository
            and (base.get("repo") or {}).get("full_name") == repository
            and base.get("ref") == "main" and head.get("ref") != "main"
            and SHA_PATTERN.fullmatch(head.get("sha") or "") is not None)


def admission_mode(pr: Mapping[str, Any], repository: str) -> str | None:
    """The one bounded operation this PR is admitted for, or None.

    DRAFT_CONTINUATION: a draft PR opted into self-heal continuation (unchanged
    legacy path). READY_RECONCILE: a review-ready PR opted into deterministic
    branch RECONCILIATION only. Reconciliation integrates current main and
    regenerates allowlisted derived artifacts on the PR branch; it is a DISTINCT
    operation from merge admission -- it never merges to main, never approves,
    and never carries a review across a head change (an approval bound to a
    superseded head does not qualify the reconciled head; see
    review_requalification_required). Both modes share the same single-writer
    lease, exact-head/exact-main CAS, allowlisted-mutation fence and quota gate.
    """
    if not _structural_pr_ok(pr, repository):
        return None
    body = pr.get("body") or ""
    if pr.get("draft") is True and PR_MARKER in body:
        return "DRAFT_CONTINUATION"
    if pr.get("draft") is False and RECONCILE_MARKER in body:
        return "READY_RECONCILE"
    return None


def eligible_pr(pr: Mapping[str, Any], repository: str) -> bool:
    return admission_mode(pr, repository) is not None


def review_requalification_required(reviews: Sequence[Mapping[str, Any]], head_sha: str) -> bool:
    """RC08: a review decision bound to any commit other than the current head
    must not be treated as valid for a reconciled head. True when an APPROVED
    review references a commit different from head_sha. The plane never acts on
    this to merge -- it only refuses to represent a superseded approval as
    current -- because reconciliation and merge admission stay separate."""
    return any((r.get("state") == "APPROVED" and r.get("commit_id") != head_sha) for r in reviews)


# ---------------------------------------------------------------------------
# Ready-PR reconcile admission: DERIVED from the EXISTING committed owner
# delegation, never a new signed-policy island (REUSE_BEFORE_CREATE for keys,
# trust roots and delegations). The owner delegations here are not Ed25519
# documents; their trust root is the committed Authority-repo state at verified
# main, protected by the same independent-review gate as every other
# authorization. So this EVALUATES an already-granted authorization; it never
# grants one. Ready-PR reconcile (integrate main + regenerate allowlisted
# integrity artifacts, exact-head/main bound, never force-push, never
# merge-to-main, never branch-protection change) already lies inside
# OWNER_AUTONOMOUS_REPOSITORY_CONTINUATION_V2's standing
# allowed_without_reinteraction scope and outside its not_authorized set.
# ---------------------------------------------------------------------------
READY_RECONCILE_OBLIGATION = "RECONCILE_READY_PR"
AUTHORITY_DELEGATION_PATH = "state/authorization/delegations/OWNER_AUTONOMOUS_REPOSITORY_CONTINUATION_V2.json"
AUTHORITY_DELEGATIONS_DIR = "state/authorization/delegations"
# Pinned so the writer cannot rebind the consumer onto a substituted or forged
# authorization record (TRUST_ROOT_PINNED / VERIFIER_INTEGRITY).
AUTHORITY_DELEGATION_PIN = {
    "schema": "qikvrt_owner_autonomous_repository_continuation_v2",
    "delegation_id": "OWNER-AUTONOMOUS-REPOSITORY-CONTINUATION-V2",
    "owner_name": "Ingolf Lohmann",
}
# Pinned digest of the delegation's NORMATIVE CONTENT (its authorizing clauses),
# not merely its identity: a writer that extends allowed_without_reinteraction or
# edits not_authorized without touching id/schema/owner still fails this bind
# (AP21/AP22). Raising this bar does not by itself prove VERIFIER_INTEGRITY --
# that still rests on governance over the verifier and authorization paths, which
# is why admission also fails closed when governance is not enforced (AP23/AP25).
AUTHORITY_DELEGATION_CONTENT_DIGEST = "8ad1f6336340118c3a60fcedf00272e26dfcd7c2a11abd4bc86e3f7225fe4e85"


def _delegation_content_digest(delegation: Mapping[str, Any]) -> str:
    # Deterministic canonical JSON (sorted keys, no insignificant whitespace) --
    # identical bytes to qikvrt_crypto_core.canon, but with NO cryptography
    # dependency, so this module loads on a minimal node that has neither
    # qikvrt_crypto_core nor the cryptography package. Hashing needs no signature
    # library; only the origin-attest verifier (elsewhere) checks signatures.
    content = {"allowed_without_reinteraction": sorted(delegation.get("allowed_without_reinteraction") or []),
               "not_authorized": sorted(delegation.get("not_authorized") or []),
               "authorization_scope": delegation.get("authorization_scope") or {}}
    canonical = json.dumps(content, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def latest_revocation_state(revocations: Sequence[Mapping[str, Any]], delegation_id: str) -> str | None:
    """AP24: the MOST RECENT decision naming the delegation wins, so an older
    ACTIVE record cannot overwrite a newer REVOCATION. Ordered by (sequence,
    effective_date)."""
    decisions = [r for r in (revocations or [])
                 if isinstance(r, Mapping) and r.get("delegation_id") == delegation_id and r.get("state")]
    if not decisions:
        return None
    return max(decisions, key=lambda r: (r.get("sequence", 0), str(r.get("effective_date", "")))).get("state")
# The reconcile operation must ALREADY be covered without reinteraction; it may
# never be stretched beyond what the standing delegation grants.
RECONCILE_REQUIRED_ALLOWANCES = ("repository_native_integrity_regeneration",)
PROTECTION_FORBIDDEN_TOKEN = "automatic_branch_protection_change"


def derive_ready_reconcile_authorization(delegation: Any, revocations: Sequence[Mapping[str, Any]],
                                         request: Mapping[str, Any]) -> tuple[bool, str, dict[str, bool]]:
    """Derive admission from the existing owner delegation. Evaluation, not grant.
    Gates realise the hardened NO_SELF_GRANT conjunction (directive section 2):
    SIGNATURE/SOURCE authentic (the committed record read from verified main) &
    TRUST_ROOT_PINNED & VERIFIER_INTEGRITY & KEY_SEPARATION & REVOCATION_ENFORCED.
    Pure and idempotent; the verdict is recomputable from durable main state."""
    gates = {g: False for g in ("POLICY_AUTHENTIC", "POLICY_CURRENT", "DELEGATION_VALID",
                                "SCOPE_MATCH", "OBLIGATION_BOUND", "NOT_REVOKED", "NO_SELF_GRANT")}
    if not isinstance(delegation, Mapping):
        return False, "AUTHORITY_DELEGATION_ABSENT", gates
    # TRUST_ROOT_PINNED + VERIFIER_INTEGRITY (AP13/AP14): only the pinned
    # delegation identity is accepted, and only when read from verified main.
    if (delegation.get("schema") != AUTHORITY_DELEGATION_PIN["schema"]
            or delegation.get("delegation_id") != AUTHORITY_DELEGATION_PIN["delegation_id"]
            or (delegation.get("owner") or {}).get("name") != AUTHORITY_DELEGATION_PIN["owner_name"]):
        return False, "AUTHORITY_TRUST_ROOT_NOT_PINNED", gates
    # Bind the NORMATIVE CONTENT, not just the contract identity (AP21/AP22):
    # an extended scope or edited not_authorized with unchanged id is rejected.
    if _delegation_content_digest(delegation) != AUTHORITY_DELEGATION_CONTENT_DIGEST:
        return False, "AUTHORITY_CONTENT_NOT_BOUND", gates
    if request.get("authorization_source") != "VERIFIED_MAIN":
        return False, "AUTHORITY_SOURCE_NOT_VERIFIED_MAIN", gates
    gates["POLICY_AUTHENTIC"] = True
    scope = delegation.get("authorization_scope") or {}
    if scope.get("state") != "ACTIVE":
        return False, "DELEGATION_NOT_ACTIVE", gates
    gates["POLICY_CURRENT"] = True
    allowances = set(delegation.get("allowed_without_reinteraction") or [])
    not_auth = set(delegation.get("not_authorized") or [])
    if not allowances:
        return False, "DELEGATION_EMPTY", gates
    gates["DELEGATION_VALID"] = True
    # REVOCATION_ENFORCED (AP15/AP24): the record's own revoked state, or the
    # MOST RECENT decision naming this id, closes the gate. A stale ACTIVE record
    # cannot override a newer revocation, and a replayed record cannot reopen it.
    if scope.get("state") == "REVOKED" or latest_revocation_state(revocations, delegation.get("delegation_id")) == "REVOKED":
        return False, "DELEGATION_REVOKED", gates
    gates["NOT_REVOKED"] = True
    # SCOPE_MATCH: the reconcile allowance is already present and repository
    # internal continuation is delegated -- scope is never stretched.
    if not (set(RECONCILE_REQUIRED_ALLOWANCES) <= allowances) or scope.get("repository_internal_continuation") is not True:
        return False, "RECONCILE_NOT_IN_DELEGATED_SCOPE", gates
    gates["SCOPE_MATCH"] = True
    if request.get("operation") != READY_RECONCILE_OBLIGATION:
        return False, "OBLIGATION_BINDING_MISMATCH", gates
    gates["OBLIGATION_BOUND"] = True
    # NO_SELF_GRANT: "no admissible operation sequence enables self-authorization"
    # requires MORE than confining the writer to the PR branch. It also requires
    # that governance over the authorization AND verifier paths is actually
    # enforced (so the writer cannot, with its execution identity, edit the
    # delegation, the not_authorized set, or the verifier itself without
    # independent review), and that the writer identity is technically separated
    # from the authorization identity. These rest on real governance, not on this
    # program's self-restraint, so they fail closed to HOLD when unproven.
    if not (request.get("reconcile_writes_pr_branch_only") is True
            and request.get("mutates_authorization_path") is not True
            and PROTECTION_FORBIDDEN_TOKEN in not_auth):
        return False, "WRITER_SELF_GRANT_FORBIDDEN", gates
    if request.get("governance_enforced") is not True:
        return False, "GOVERNANCE_NOT_ENFORCED", gates  # AP23/AP25/AP27 -- main/verifier path not review-gated
    if request.get("key_separation_enforced") is not True:
        return False, "KEY_SEPARATION_NOT_ENFORCED", gates  # AP26 -- writer == authority identity
    gates["NO_SELF_GRANT"] = True
    return True, "ADMISSION_VALID", gates


DEFERRAL_PATTERN = re.compile(re.escape(CONTINUATION_REFS)
                              + r"deferrals/([1-9][0-9]*)/([0-9a-f]{40})-([0-9a-f]{40})-([0-9]{4}w[0-9]{2})")


def revalidation_period(now: datetime.datetime | None = None) -> str:
    """UTC ISO week. FORBIDDEN is an error class, not a unique cause: a
    permission change outside the repository (installation or Actions
    settings) is not visible in any tree, so every deferral is re-validated
    once per week by exactly one bounded attempt."""
    year, week, _ = (now or datetime.datetime.now(datetime.timezone.utc)).isocalendar()
    return f"{year:04d}w{week:02d}"


def deferred_heads(refs: Sequence[Mapping[str, Any]], workflow_tree: str,
                   period: str) -> set[tuple[int, str]]:
    """Cause-bound deferrals: (pull request, exact head) rejected under this workflow tree.

    A deferral is created only after an atomic, effect-free FORBIDDEN claim
    rejection. GitHub refuses integration tokens refs whose workflow files
    diverge, so the cause is the pair (exact head, main's .github/workflows
    tree). Unrelated main changes keep the deferral (no starvation under a
    moving main); a head change or a workflow change on main re-admits the
    pull request automatically, without a principal impulse.
    """
    result = set()
    for ref in refs:
        match = DEFERRAL_PATTERN.fullmatch(ref.get("ref") or "")
        if match is None or SHA_PATTERN.fullmatch(ref.get("object", {}).get("sha") or "") is None:
            raise SelfHealBlock("malformed continuation deferral inventory")
        if match.group(3) == workflow_tree and match.group(4) == period:
            result.add((int(match.group(1)), match.group(2)))
    return result


def workflow_tree(api: GitHubREST, commit: str) -> str:
    """Exact Git tree id of .github/workflows at commit; fail closed."""
    tree = api.call("GET", f"git/commits/{commit}")["tree"]["sha"]
    for name in (".github", "workflows"):
        listing = api.call("GET", f"git/trees/{tree}")
        entries = listing.get("tree") if isinstance(listing, dict) else None
        # Absence counts only for a complete, well-formed listing (R11).
        if not isinstance(entries, list) or listing.get("truncated") is not False:
            raise SelfHealBlock("workflow tree listing incomplete; fail closed")
        match = [entry for entry in entries if entry.get("path") == name and entry.get("type") == "tree"]
        if not match and not any(entry.get("path") == name for entry in entries):
            return "0" * 40  # no workflow tree is itself an exact, comparable state
        if len(match) != 1 or SHA_PATTERN.fullmatch(match[0].get("sha") or "") is None:
            raise SelfHealBlock("workflow tree of main is not observable")
        tree = match[0]["sha"]
    return tree


def rank_prs(prs: Sequence[Mapping[str, Any]], repository: str,
             attempts: Sequence[Mapping[str, Any]],
             comments: Mapping[int, Sequence[Mapping[str, Any]]],
             deferred: frozenset[tuple[int, str]] | set[tuple[int, str]] = frozenset()) -> list[dict[str, Any]]:
    """Least recently attempted, then PR number. Heads never reset service age.

    Native workflow concurrency serializes distinct runs. The run claim below
    excludes duplicate attempts of the same run; per-effect claims additionally
    fence duplicate successors and handoffs. Failed and NOOP attempts count.
    """
    last: dict[int, int] = {}
    for ref in attempts:
        match = ATTEMPT_PATTERN.fullmatch(ref.get("ref") or "")
        if match is None or ref.get("object", {}).get("sha") != match.group(3):
            raise SelfHealBlock("malformed immutable attempt inventory")
        turn, number = int(match.group(1)), int(match.group(2))
        last[number] = max(last.get(number, 0), turn)
    result = []
    for pr in prs:
        if not eligible_pr(pr, repository):
            continue
        number = int(pr["number"])
        if (number, pr["head"]["sha"]) in deferred:
            continue
        legacy = [str(comment.get("created_at") or "")
                  for comment in comments.get(number, [])
                  if (comment.get("user") or {}).get("login") == "github-actions[bot]"
                  and (comment.get("body") or "").startswith(CONTINUATION_MARKER + "\n")]
        # Old native comments bootstrap the rotation without changing old PRs.
        rank = (2, last[number], "") if number in last else ((1, 0, max(legacy)) if legacy else (0, 0, ""))
        result.append({"pull_request": number, "head_ref": pr["head"]["ref"],
                       "head_sha": pr["head"]["sha"], "base_ref": "main", "rank": list(rank),
                       "admission_mode": admission_mode(pr, repository)})
    return sorted(result, key=lambda item: (tuple(item["rank"]), item["pull_request"]))


def without_content(api: GitHubREST, candidates: Sequence[Mapping[str, Any]]) -> list[int]:
    """Opted-in drafts whose diff against their merge base is empty.

    Such a PR delivers nothing: continuing it only re-integrates main and makes
    workflow runs (observed 24.12.: #459, 99 commits and 30 comments in 24 h at
    changed_files=0). Only an explicit integer 0 from GitHub excludes a PR; an
    unknown or unreadable count keeps the existing behaviour."""
    empty = []
    for pr in candidates:
        try:
            detail = api.call("GET", f"pulls/{int(pr['number'])}")
        except SelfHealBlock:
            continue
        count = (detail or {}).get("changed_files")
        if isinstance(count, int) and not isinstance(count, bool) and count == 0:
            empty.append(int(pr["number"]))
    return sorted(empty)


def observe_pr_plan(api: GitHubREST) -> dict[str, Any]:
    prs = api.pages("pulls?state=open&per_page=100")
    candidates = [pr for pr in prs if eligible_pr(pr, api.repository)]
    no_content = without_content(api, candidates)
    prs = [pr for pr in prs if int(pr["number"]) not in no_content]
    candidates = [pr for pr in candidates if int(pr["number"]) not in no_content]
    comments = {int(pr["number"]): api.pages(f"issues/{pr['number']}/comments?per_page=100")
                for pr in candidates}
    attempts = api.pages("git/matching-refs/qikvrt/pr-continuation/attempts/")
    turns = api.pages("git/matching-refs/qikvrt/pr-continuation/turns/")
    turn_numbers = []
    for ref in turns:
        match = re.fullmatch(re.escape(CONTINUATION_REFS) + r"turns/([1-9][0-9]*)", ref.get("ref") or "")
        if match is None or SHA_PATTERN.fullmatch(ref.get("object", {}).get("sha") or "") is None:
            raise SelfHealBlock("malformed continuation turn inventory")
        turn_numbers.append(int(match.group(1)))
    main_sha = api.ref("refs/heads/main")["object"]["sha"]
    workflows = workflow_tree(api, main_sha)
    period = revalidation_period()
    deferred = deferred_heads(api.pages("git/matching-refs/qikvrt/pr-continuation/deferrals/"),
                              workflows, period)
    ranked = rank_prs(prs, api.repository, attempts, comments, deferred)
    ranked, authority_verdicts = _apply_ready_reconcile_authority(api, ranked, prs, comments, main_sha)
    return {"schema": "qikvrt_pr_continuation_selection_v1", "repository": api.repository,
            "base_sha": main_sha, "strategy": "LEAST_RECENTLY_ATTEMPTED_THEN_PR_NUMBER",
            "ranked": ranked, "selected": ranked[0] if ranked else None, "no_content": no_content,
            "turn_number": max(turn_numbers, default=0) + 1, "workflow_tree": workflows, "revalidation_period": period,
            "authority_verdicts": authority_verdicts, "state": "READ_ONLY_PLAN", "main_activation": False}


def load_authority_delegation(api: GitHubREST, ref: str) -> tuple[Any, list[Mapping[str, Any]]]:
    """Read the EXISTING owner delegation and any later revocation decisions at
    `ref` (verified main). Absent or unreadable -> (None, []), which makes every
    ready-reconcile admission HOLD (fail closed). No new trust file is required."""
    def read_json(path: str) -> Any:
        try:
            return json.loads(base64.b64decode(api.call("GET", f"contents/{path}?ref={ref}")["content"]))
        except Exception:  # fail closed on 404, malformed content or decode error
            return None
    delegation = read_json(AUTHORITY_DELEGATION_PATH)
    revocations: list[Mapping[str, Any]] = []
    try:
        listing = api.call("GET", f"contents/{AUTHORITY_DELEGATIONS_DIR}?ref={ref}")
        for entry in (listing if isinstance(listing, list) else []):
            record = read_json(entry.get("path", ""))
            if isinstance(record, Mapping) and record.get("state") == "REVOKED" and record.get("delegation_id"):
                revocations.append(record)
    except Exception:
        pass
    return delegation, revocations


def governance_enforced(api: GitHubREST) -> bool:
    """Live check that main's authorization and verifier paths are actually
    protected by an independent-review gate. The whole NO_SELF_GRANT guarantee
    rests on this (directive #440); it is read fresh and fails closed. An
    unprotected main (as currently observed) returns False, so every ready
    reconcile HOLDs rather than trusting an unenforced invariant."""
    try:
        branch = api.call("GET", "branches/main")
        if branch.get("protected") is True:
            prot = api.call("GET", "branches/main/protection")
            reviews = prot.get("required_pull_request_reviews") or {}
            if int(reviews.get("required_approving_review_count", 0)) >= 1:
                return True
    except Exception:
        pass
    try:
        rulesets = api.call("GET", "rulesets")
        if isinstance(rulesets, list) and any(r.get("enforcement") == "active" for r in rulesets):
            return True
    except Exception:
        pass
    return False


def _apply_ready_reconcile_authority(api: GitHubREST, ranked: list[dict[str, Any]],
                                     prs: Sequence[Mapping[str, Any]],
                                     comments: Mapping[int, Sequence[Mapping[str, Any]]],
                                     ref: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Intrinsic admission consumer (directive section 5): for every ranked
    READY_RECONCILE PR, derive admission from the EXISTING owner delegation at
    verified main and keep it only when ADMISSION_VALID; draft continuation is
    untouched (RC01). The verdict is a pure function of durable main state, so it
    is recomputable after a runner abort (AP19), and is also persisted in the
    plan artifact."""
    if not any(item.get("admission_mode") == "READY_RECONCILE" for item in ranked):
        return ranked, {}
    delegation, revocations = load_authority_delegation(api, ref)
    enforced = governance_enforced(api)
    kept: list[dict[str, Any]] = []
    verdicts: dict[str, Any] = {}
    for item in ranked:
        if item.get("admission_mode") != "READY_RECONCILE":
            kept.append(item)
            continue
        num = item["pull_request"]
        request = {"repository": api.repository, "pr": num, "operation": READY_RECONCILE_OBLIGATION,
                   "authorization_source": "VERIFIED_MAIN", "reconcile_writes_pr_branch_only": True,
                   "mutates_authorization_path": False,
                   # KEY_SEPARATION cannot exceed what governance actually enforces:
                   # without a review-gated authorization/verifier path the single
                   # execution identity is not technically separated.
                   "governance_enforced": enforced, "key_separation_enforced": enforced}
        admitted, verdict, gates = derive_ready_reconcile_authorization(delegation, revocations, request)
        verdicts[str(num)] = {"admitted": admitted, "verdict": verdict, "gates": gates}
        if admitted:
            kept.append(item)
    return kept, verdicts


def reobserve_selection(api: GitHubREST, plan: Mapping[str, Any], head: str) -> dict[str, Any]:
    selected = plan["selected"]
    pr = api.call("GET", f"pulls/{selected['pull_request']}")
    if (not eligible_pr(pr, api.repository) or pr["head"]["sha"] != head
            or pr["head"]["ref"] != selected["head_ref"]
            or api.ref("refs/heads/main")["object"]["sha"] != plan["base_sha"]):
        raise SelfHealBlock("opt-in, exact head, branch or current main changed")
    return pr


def _acquire_forbidden(journal: Any) -> bool:
    """True only if exactly this acquire attempt's journal (R10) recorded a
    GraphQL FORBIDDEN and its readback classified the attempt CLAIM_REJECTED."""
    if not isinstance(journal, pathlib.Path) or not journal.is_absolute():
        return False
    try:
        response = json.loads((journal / "response.json").read_text())
        readback = json.loads((journal / "readback.json").read_text())
        errors = json.loads(response.get("stdout") or "").get("errors") or []
    except (OSError, ValueError, AttributeError):
        return False
    return (readback.get("state") == "CLAIM_REJECTED" and readback.get("automatic_retry") is False
            and bool(errors) and all((error or {}).get("type") == "FORBIDDEN" for error in errors))


def claim_pr_plan(api: GitHubREST, plan: dict[str, Any], run_id: int) -> dict[str, Any]:
    if run_id < 1:
        raise SelfHealBlock("native run identity is required")
    if plan["selected"] is None:
        return dict(plan, state="NO_ELIGIBLE_PR")
    prior_run = api.ref(CONTINUATION_REFS + f"runs/{run_id}")
    if prior_run is not None:
        if prior_run.get("object", {}).get("sha") != plan["base_sha"]:
            raise SelfHealBlock("prior native run binding differs; readback only")
        return dict(plan, selected=None, state="DUPLICATE_RUN_NOOP")
    selected = plan["selected"]
    reobserve_selection(api, plan, selected["head_sha"])
    # Durable lease and monotonically increasing fencing are bound to
    # run, turn and attempt in one atomic updateRefs CAS.
    writer_fence = _writer_fence()
    try:
        claim = writer_fence.acquire(api, plan, run_id)
    except RuntimeError as exc:
        if str(exc) == "CLAIM_REJECTED" and _acquire_forbidden(getattr(exc, "journal", None)):
            # Effect-free (readback-proven) and caused by missing integration
            # permission for this exact head: defer it so other eligible
            # pull requests are selected. Never retried on the same cause.
            ref = (CONTINUATION_REFS + f"deferrals/{selected['pull_request']}/"
                   f"{selected['head_sha']}-{plan['workflow_tree']}-{plan['revalidation_period']}")
            api.create_once(ref, plan["base_sha"])
            raise SelfHealBlock("CLAIM_REJECTED_FORBIDDEN_DEFERRED") from exc
        raise SelfHealBlock(str(exc)) from exc
    successors = api.pages(f"git/matching-refs/qikvrt/pr-continuation/effects/{selected['pull_request']}/")
    resume = []
    for ref in successors:
        match = re.fullmatch(re.escape(CONTINUATION_REFS) + rf"effects/{selected['pull_request']}/([0-9a-f]{{40}})-([0-9a-f]{{40}})/successor", ref.get("ref") or "")
        if match and match.group(2) == plan["base_sha"] and ref.get("object", {}).get("sha") == selected["head_sha"]:
            resume.append(match.group(1))
    if len(resume) > 1:
        raise SelfHealBlock("ambiguous predecessor handoff binding")
    if resume:
        selected = dict(selected, source_head_sha=resume[0], resume_handoff=True)
    return dict(plan, selected=selected, state="SELECTION_CLAIMED",
                run_id=run_id, **claim)

def handoff_pr(api: GitHubREST, plan: Mapping[str, Any], candidate: str) -> dict[str, Any]:
    selected = plan["selected"]
    reobserve_selection(api, plan, candidate)
    number = selected["pull_request"]
    source = selected.get("source_head_sha", selected["head_sha"])
    key = CONTINUATION_REFS + f"effects/{number}/{source}-{plan['base_sha']}/"
    target_url = f"https://github.com/{api.repository}/actions/runs/{plan['run_id']}"
    context = "QIKVRT autonomous exact-head verification"
    statuses = api.pages(f"commits/{candidate}/statuses?per_page=100")
    if not any(status.get("context") == context for status in statuses):
        if not api.create_once(key + "status", candidate):
            raise SelfHealBlock("STATUS_OUTCOME_UNESTABLISHED; no duplicate POST")
        api.call("POST", f"statuses/{candidate}", {"state": "pending", "context": context,
                 "description": "Exact repaired head awaits separate verification", "target_url": target_url})
        if not any(s.get("context") == context for s in api.pages(f"commits/{candidate}/statuses?per_page=100")):
            raise SelfHealBlock("status readback missing")
    accepted = api.ref(key + "dispatch-accepted")
    if accepted is not None and accepted.get("object", {}).get("sha") != candidate:
        raise SelfHealBlock("dispatch acceptance binding differs")
    if accepted is None:
        if not api.create_once(key + "dispatch", candidate):
            raise SelfHealBlock("DISPATCH_OUTCOME_UNESTABLISHED; native readback required, no duplicate POST")
        api.call("POST", "dispatches", {"event_type": "qikvrt_autonomous_exact_head_verify", "client_payload": {
            "repository": api.repository, "pull_request": number, "head_ref": selected["head_ref"],
            "head_sha": candidate, "source_head_sha": source, "base_sha": plan["base_sha"]}})
        api.create_once(key + "dispatch-accepted", candidate)
    marker = f"<!-- qikvrt-pr-continuation-effect:{source}:{candidate} -->"
    comments = api.pages(f"issues/{number}/comments?per_page=100")
    if not any(marker in (c.get("body") or "") for c in comments):
        if not api.create_once(key + "comment", candidate):
            raise SelfHealBlock("COMMENT_OUTCOME_UNESTABLISHED; no duplicate POST")
        body = (CONTINUATION_MARKER + "\n" + marker + "\n"
                "History-preserving successor; independent exact-head verification requested.\n\n"
                f"- previous exact head: `{source}`\n- candidate head: `{candidate}`\n"
                f"- bound main: `{plan['base_sha']}`\n- selection receipt: `{plan['attempt_ref']}`\n\n"
                "Dispatch acceptance is not workflow admission, Code-Owner approval, Main activation, "
                "PASS, FINAL_PASS or EFFECT_ACK_DONE. No publication or deployment is claimed.")
        comment = api.call("POST", f"issues/{number}/comments", {"body": body})
        if api.call("GET", f"issues/comments/{comment['id']}").get("body") != body:
            raise SelfHealBlock("comment exact readback mismatch")
    return {"state": "HANDOFF_SUBMITTED", "candidate_head": candidate,
            "workflow_admission": "UNESTABLISHED", "code_owner_approval": False, "main_activation": False}


def local_git(root: pathlib.Path, *args: str, payload: bytes | None = None) -> bytes:
    result = subprocess.run(["git", *args], cwd=root, input=payload,
                            capture_output=True, timeout=120, check=False)
    if result.returncode:
        raise SelfHealBlock("local Git operation failed: " + " ".join(args[:2]))
    return result.stdout


def import_rest_commit(api: GitHubREST, root: pathlib.Path, sha: str) -> dict[str, Any]:
    value = api.call("GET", f"git/commits/{sha}")
    verification = value.get("verification") or {}
    candidates = []
    if verification.get("payload") and verification.get("signature"):
        headers, message = verification["payload"].split("\n\n", 1)
        for tail in ("", "\n"):
            signature = "\n ".join((verification["signature"].rstrip("\n") + tail).split("\n"))
            candidates.append((headers + "\ngpgsig " + signature + "\n\n" + message).encode())
    prefix = ["tree " + value["tree"]["sha"], *["parent " + p["sha"] for p in value["parents"]]]
    identities = {}
    for role in ("author", "committer"):
        identity = value[role]
        stamp = int(datetime.datetime.fromisoformat(identity["date"].replace("Z", "+00:00")).timestamp())
        identities[role] = f"{role} {identity['name']} <{identity['email']}> {stamp} "
    zones = ["+0000"] + [f"{'+' if offset >= 0 else '-'}{abs(offset)//60:02d}{abs(offset)%60:02d}"
                          for offset in range(-12 * 60, 14 * 60 + 1, 15) if offset]
    messages = [value["message"], value["message"] + "\n"]
    def reconstruct(author_zone: str, committer_zone: str, message: str) -> bytes:
        lines = prefix + [identities['author'] + author_zone, identities['committer'] + committer_zone]
        return ("\n".join(lines) + "\n\n" + message).encode()
    def matches(raw: bytes) -> bool:
        return hashlib.sha1(b"commit " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == sha
    raw = next((raw for raw in candidates if matches(raw)), None)
    if raw is None:
        raw = next((raw for zone in zones for message in messages
                    if matches(raw := reconstruct(zone, zone, message))), None)
    if raw is None:
        raw = next((raw for author_zone in zones for committer_zone in zones for message in messages
                    if matches(raw := reconstruct(author_zone, committer_zone, message))), None)
    if raw is None:
        raise SelfHealBlock("raw REST commit cannot be reconstructed exactly; no substitute commit")
    actual = local_git(root, "hash-object", "-w", "-t", "commit", "--stdin", payload=raw).decode().strip()
    if actual != sha:
        raise SelfHealBlock("REST commit object mismatch")
    shallow = root / ".git/shallow"
    entries = set(shallow.read_text().splitlines()) if shallow.exists() else set()
    shallow.write_text("\n".join(sorted(entries | {sha})) + "\n")
    return value


def import_rest_snapshot(api: GitHubREST, root: pathlib.Path, sha: str, checkout: bool = False) -> None:
    """Import exact bytes via REST archive + Git data, with no Git network I/O.

    Archives may apply .gitattributes line-end conversions. Repair any differing
    blob from the raw REST blob endpoint and recompute the entire Git tree.
    This is explicitly a shallow snapshot, never a complete-history backup.
    """
    if SHA_PATTERN.fullmatch(sha) is None:
        raise SelfHealBlock("snapshot SHA is malformed")
    root.mkdir(parents=True, exist_ok=True)
    if not (root / ".git").exists():
        local_git(root, "init", "-b", "main")
    metadata = api.call("GET", f"git/commits/{sha}")
    tree = api.call("GET", f"git/trees/{metadata['tree']['sha']}?recursive=1")
    if tree.get("truncated"):
        raise SelfHealBlock("REST snapshot tree inventory is incomplete")
    with tempfile.TemporaryDirectory(prefix="qikvrt-rest-") as directory:
        stage = pathlib.Path(directory)
        archive = stage / "source.tar.gz"
        with archive.open("wb") as output:
            result = subprocess.run(["gh", "api", "--method", "GET", api.prefix + f"tarball/{sha}"],
                                    stdout=output, stderr=subprocess.PIPE, timeout=900, check=False)
        if result.returncode:
            raise SelfHealBlock("REST archive download failed")
        extracted = stage / "source"
        extracted.mkdir()
        with tarfile.open(archive) as bundle:
            bundle.extractall(extracted, filter="data")
        roots = list(extracted.iterdir())
        if len(roots) != 1 or not roots[0].is_dir():
            raise SelfHealBlock("REST archive root is malformed")
        objects = {}
        for item in tree["tree"]:
            if item["type"] == "tree":
                continue
            if item["type"] != "blob":
                raise SelfHealBlock("non-blob snapshot transport is outside this scope")
            path = roots[0] / item["path"]
            if pathlib.PurePosixPath(item["path"]).is_absolute() or ".." in pathlib.PurePosixPath(item["path"]).parts:
                raise SelfHealBlock("unsafe REST tree path")
            raw = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
            identity = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            if identity != item["sha"]:
                cached = subprocess.run(["git", "cat-file", "blob", item["sha"]], cwd=root,
                                        capture_output=True, timeout=120, check=False)
                if cached.returncode == 0:
                    raw = cached.stdout
                else:
                    blob = api.call("GET", "git/blobs/" + item["sha"])
                    raw = base64.b64decode(blob["content"])
            actual = local_git(root, "hash-object", "-w", "--no-filters", "--stdin", payload=raw).decode().strip()
            if actual != item["sha"]:
                raise SelfHealBlock("REST snapshot blob mismatch: " + item["path"])
            objects[item["path"]] = item
        # Build trees without touching the live index or trusting archive modes.
        directories = {""}
        for path in objects:
            parent = pathlib.PurePosixPath(path).parent
            while str(parent) != ".":
                directories.add(str(parent)); parent = parent.parent
        written = {}
        for directory in sorted(directories, key=lambda p: (p.count("/"), len(p)), reverse=True):
            entries = []
            for path, item in objects.items():
                parent = str(pathlib.PurePosixPath(path).parent)
                if ("" if parent == "." else parent) == directory:
                    entries.append((pathlib.PurePosixPath(path).name, item["mode"], "blob", item["sha"]))
            for path, identity in written.items():
                parent = str(pathlib.PurePosixPath(path).parent)
                if ("" if parent == "." else parent) == directory:
                    entries.append((pathlib.PurePosixPath(path).name, "040000", "tree", identity))
            payload = b"".join(f"{mode} {kind} {identity}\t{name}".encode() + b"\0"
                               for name, mode, kind, identity in entries)
            written[directory] = local_git(root, "mktree", "-z", payload=payload).decode().strip()
        if written[""] != metadata["tree"]["sha"]:
            raise SelfHealBlock("REST snapshot full tree mismatch")
    import_rest_commit(api, root, sha)
    if checkout:
        local_git(root, "update-ref", "refs/heads/main", sha)
        local_git(root, "reset", "--hard", sha)


def create_rest_tree(api: GitHubREST, payload: Mapping[str, Any], expected: str) -> dict[str, Any]:
    """Reconcile one ambiguous immutable-object write; never repeat its POST.

    A 5xx or lost transport reply does not establish that GitHub rejected the
    tree. Its content-addressed identity permits one independent GET. Recompute
    the original Git tree bytes; a matching response field alone is insufficient.
    This grants no ref ownership, review, promotion or execution admission.
    """
    try:
        return api.call("POST", "git/trees", payload)
    except (SelfHealBlock, subprocess.TimeoutExpired) as failure:
        if isinstance(failure, SelfHealBlock) and not re.search(
                r": (5[0-9]{2}|AMBIGUOUS_TRANSPORT);", str(failure)):
            raise
        try:
            value = api.call("GET", "git/trees/" + expected)
            if (not isinstance(value, Mapping) or value.get("sha") != expected
                    or value.get("truncated") is not False or not isinstance(value.get("tree"), list)):
                raise ValueError("incomplete or mismatched tree")
            entries = []
            names = set()
            types = {"040000": "tree", "100644": "blob", "100755": "blob",
                     "120000": "blob", "160000": "commit"}
            for entry in value["tree"]:
                name, mode, kind, identity = (entry[key] for key in ("path", "mode", "type", "sha"))
                if (not isinstance(name, str) or not name or name in {".", ".."}
                        or "/" in name or "\0" in name or name in names
                        or types.get(mode) != kind or SHA_PATTERN.fullmatch(identity) is None):
                    raise ValueError("invalid tree entry")
                names.add(name)
                entries.append((name.encode() + (b"/" if kind == "tree" else b""),
                    mode.lstrip("0").encode() + b" " + name.encode() + b"\0" + bytes.fromhex(identity)))
            raw = b"".join(body for _, body in sorted(entries))
            actual = hashlib.sha1(b"tree " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
            if actual != expected:
                raise ValueError("tree byte identity mismatch")
            return value
        except (SelfHealBlock, subprocess.TimeoutExpired, KeyError, TypeError, ValueError) as readback:
            raise SelfHealBlock("REST tree creation unresolved; expected_tree=" + expected
                                + "; retain original attempt; readback only, no repeated POST") from readback


def export_rest_successor(api: GitHubREST, root: pathlib.Path, plan: Mapping[str, Any], candidate: str) -> None:
    # Re-read the immutable attempt receipt before exporting any successor.
    # This prevents stale or fabricated selection files from authorizing writes.
    selected = plan.get("selected")
    if not isinstance(selected, Mapping):
        raise SelfHealBlock("WRITER_NOT_ADMITTED: missing selected work unit")
    run_id = plan.get("run_id")
    if type(run_id) is not int or run_id < 1:
        raise SelfHealBlock("WRITER_NOT_ADMITTED: missing native run identity")
    receipt = plan.get("attempt_ref")
    expected = (CONTINUATION_REFS + f"attempts/{plan.get('turn_number')}-{selected.get('pull_request')}-"
                f"{selected.get('head_sha')}-{plan.get('base_sha')}-{run_id}")
    if receipt != expected:
        raise SelfHealBlock("WRITER_NOT_ADMITTED: attempt binding mismatch")
    observed = api.ref(receipt)
    if observed is None or observed.get("ref") != receipt or observed.get("object", {}).get("sha") != selected.get("head_sha"):
        raise SelfHealBlock("WRITER_NOT_ADMITTED: attempt receipt readback failed")
    if api.ref("refs/heads/main")["object"]["sha"] != plan.get("base_sha"):
        raise SelfHealBlock("WRITER_NOT_ADMITTED: main exact-head changed")
    source = plan["selected"]["head_sha"]
    if candidate == source:
        raise SelfHealBlock("NOOP cannot create an external successor")
    commits = local_git(root, "rev-list", "--reverse", candidate, "^" + source, "^" + plan["base_sha"]).decode().splitlines()
    if not commits or len(commits) > 2:
        raise SelfHealBlock("successor must contain only the bounded merge and repair commits")
    for sha in commits:
        raw = local_git(root, "cat-file", "commit", sha).decode()
        headers, message = raw.split("\n\n", 1)
        parents, identities = [], {}
        for line in headers.splitlines():
            if line.startswith("parent "): parents.append(line.split()[1])
            elif line.startswith(("author ", "committer ")):
                match = re.fullmatch(r"(author|committer) (.*) <([^<>]*)> ([0-9]+) ([+-][0-9]{4})", line)
                if match is None: raise SelfHealBlock("local successor identity is malformed")
                role, name, email, stamp, zone = match.groups()
                offset = (int(zone[1:3]) * 60 + int(zone[3:])) * (1 if zone[0] == "+" else -1)
                date = datetime.datetime.fromtimestamp(int(stamp), datetime.timezone(datetime.timedelta(minutes=offset)))
                identities[role] = {"name": name, "email": email, "date": date.isoformat()}
        parent_tree = local_git(root, "rev-parse", parents[0] + "^{tree}").decode().strip()
        paths = local_git(root, "diff", "--name-only", "-z", parents[0], sha).split(b"\0")
        entries = []
        for path_bytes in paths:
            if not path_bytes: continue
            path = path_bytes.decode()
            item = local_git(root, "ls-tree", "-z", sha, "--", path).rstrip(b"\0")
            if not item:
                entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None}); continue
            mode, kind, identity = item.split(b"\t", 1)[0].decode().split()
            blob = local_git(root, "cat-file", "blob", identity)
            remote = api.call("POST", "git/blobs", {"content": base64.b64encode(blob).decode(), "encoding": "base64"})
            if remote.get("sha") != identity: raise SelfHealBlock("outgoing blob readback mismatch")
            entries.append({"path": path, "mode": mode, "type": kind, "sha": identity})
        expected_tree = local_git(root, "rev-parse", sha + "^{tree}").decode().strip()
        tree = create_rest_tree(api, {"base_tree": parent_tree, "tree": entries}, expected_tree)
        if tree.get("sha") != expected_tree: raise SelfHealBlock("outgoing tree mismatch")
        # GitHub stores the commit message verbatim (API-created commits carry no
        # trailing newline). Send git's exact message bytes, so the remote commit
        # hashes to the same id; stripping the newline made every successor mismatch.
        created = api.call("POST", "git/commits", {"tree": expected_tree, "parents": parents,
                           "message": message, **identities})
        if created.get("sha") != sha: raise SelfHealBlock("outgoing commit mismatch")
        if api.call("GET", f"git/commits/{sha}").get("tree", {}).get("sha") != expected_tree:
            raise SelfHealBlock("outgoing commit independent readback mismatch")
    reobserve_selection(api, plan, source)
    selected = plan["selected"]
    key = CONTINUATION_REFS + f"effects/{selected['pull_request']}/{source}-{plan['base_sha']}/successor"
    # updateRefs atomically advances the control lease/fence, exact target
    # branch and successor receipt. No standalone PATCH, no ambiguous retry.
    writer_fence = _writer_fence()
    try:
        writer_fence.publish(api, plan, candidate, effect_ref=key)
    except RuntimeError as exc:
        raise SelfHealBlock(str(exc)) from exc
    reobserve_published(api, plan, candidate, key)


def reobserve_published(api: GitHubREST, plan: Mapping[str, Any], candidate: str, effect_ref: str) -> None:
    """Post-publication readback from the refs themselves.

    The pulls API reports a new head only eventually; right after the atomic
    publication it may still show the source head, which turned a verified
    effect into a false BLOCK (run 51236733657: branch and receipt both at the
    successor). Authority is the branch ref and the receipt ref; the pull
    request must still be the same opted-in PR on an unchanged main."""
    selected = plan["selected"]
    if ((api.ref("refs/heads/" + selected["head_ref"]) or {}).get("object", {}).get("sha") != candidate
            or (api.ref(effect_ref) or {}).get("object", {}).get("sha") != candidate):
        raise SelfHealBlock("published successor readback mismatch")
    pr = api.call("GET", f"pulls/{selected['pull_request']}")
    if (not eligible_pr(pr, api.repository) or pr["head"]["ref"] != selected["head_ref"]
            or pr["head"]["sha"] not in (candidate, selected["head_sha"])
            or api.ref("refs/heads/main")["object"]["sha"] != plan["base_sha"]):
        raise SelfHealBlock("opt-in, exact head, branch or current main changed")


def pr_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="Existing autonomous PR continuation, REST-only")
    parser.add_argument("command", choices=("pr-plan", "pr-select", "pr-checkout", "pr-import", "pr-fixtures", "pr-publish", "pr-resume", "pr-bootstrap-checkout", "pr-bootstrap"))
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY"))
    parser.add_argument("--root", type=pathlib.Path, default=pathlib.Path.cwd())
    parser.add_argument("--sha")
    parser.add_argument("--selection", type=pathlib.Path)
    parser.add_argument("--output", type=pathlib.Path)
    parser.add_argument("--request", type=pathlib.Path)
    parser.add_argument("--journal", type=pathlib.Path)
    args = parser.parse_args(argv)
    api = GitHubREST(args.repository or "")
    if args.command == "pr-bootstrap":
        if args.request is None or args.journal is None:
            raise SelfHealBlock("BOOTSTRAP_REQUEST_AND_JOURNAL_REQUIRED")
        try:
            result = _writer_fence().bootstrap(api, json.loads(args.request.read_text()),
                                               root=args.root, journal=args.journal)
        except (RuntimeError, ValueError, OSError) as exc:
            result = {"state": "BOOTSTRAP_HOLD", "reason": str(exc),
                      "error_type": type(exc).__name__, "readback_verified": False,
                      "automatic_retry": False, "effect_ack_done": False}
            if not (args.journal / "result.json").exists():
                api.record_once(args.journal / "result.json", result)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0 if result.get("readback_verified") else 2
    elif args.command == "pr-bootstrap-checkout":
        # Only this direct Owner-bound push may load the candidate bootstrap.
        # This command imports bytes, never grants a writer or mutates remote refs.
        if (os.environ.get("GITHUB_EVENT_NAME") != "push"
                or os.environ.get("GITHUB_ACTOR_ID") != "294949349"
                or os.environ.get("GITHUB_REF") != "refs/heads/repair/writer-fencing-temdd-20261118"
                or args.sha != os.environ.get("GITHUB_SHA")
                or (api.ref(os.environ["GITHUB_REF"]) or {}).get("object", {}).get("sha") != args.sha):
            raise SelfHealBlock("BOOTSTRAP_CHECKOUT_BINDING_INVALID")
        import_rest_snapshot(api, args.root, args.sha, checkout=True)
        result = {"state": "EXACT_BOOTSTRAP_REST_CHECKOUT", "head_sha": args.sha}
    elif args.command == "pr-checkout":
        sha = api.ref("refs/heads/main")["object"]["sha"]
        if args.sha != sha:
            raise SelfHealBlock("trusted controller main binding changed before checkout")
        import_rest_snapshot(api, args.root, sha, checkout=True)
        result = {"state": "EXACT_SHALLOW_REST_CHECKOUT", "head_sha": sha}
    elif args.command == "pr-import":
        import_rest_snapshot(api, args.root, args.sha)
        result = {"state": "EXACT_SHALLOW_REST_IMPORT", "head_sha": args.sha}
    elif args.command == "pr-fixtures":
        # Existing make-test fixture: its manifest chooses this historical
        # source commit for an isolated local worktree. Import the declared
        # source without altering the fixture, its tests or the current index.
        manifest = args.root / "release/observer-relative-retrocausality-current-synthesis-zenodo-v2/publish-request.json"
        if manifest.exists():
            fixture = json.loads(manifest.read_text())["source_head"]
            import_rest_snapshot(api, args.root, fixture)
            result = {"state": "EXACT_HISTORICAL_TEST_FIXTURE_IMPORT", "head_sha": fixture}
        else:
            result = {"state": "NO_HISTORICAL_FIXTURE_REQUIRED"}
    elif args.command in ("pr-plan", "pr-select"):
        result = observe_pr_plan(api)
        if args.command == "pr-select":
            checked = local_git(args.root, "rev-parse", "HEAD").decode().strip()
            if result["base_sha"] != checked:
                result = {**result, "state": "MAIN_MOVED", "selected": None}
            else:
                result = claim_pr_plan(api, result, int(os.environ["GITHUB_RUN_ID"]))
        if args.output: args.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")
        if args.command == "pr-select":
            selected = result["selected"]
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
                print("found=" + ("true" if selected else "false"), file=output)
                if selected:
                    for key in ("head_ref", "head_sha", "base_ref"):
                        print(key + "=" + str(selected[key]), file=output)
                    print("pr_number=" + str(selected["pull_request"]), file=output)
                    print("base_sha=" + result["base_sha"], file=output)
                    print("resume_handoff=" + ("true" if selected.get("resume_handoff") else "false"), file=output)
    else:
        plan = json.loads(args.selection.read_text())
        if args.command == "pr-publish":
            export_rest_successor(api, args.root, plan, args.sha)
        elif not plan["selected"].get("resume_handoff") or args.sha != plan["selected"]["head_sha"]:
            raise SelfHealBlock("resume requires an existing exact successor binding")
        result = handoff_pr(api, plan, args.sha)
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


def validate_gap_cause_priority(value: Mapping[str, Any]) -> Mapping[str, Any]:
    required = {
        "rule_id": "QIKVRT_CI_GAP_AND_CAUSE_HIGHEST_PRIORITY_V1",
        "normative_status": "REQUIRED",
        "scope": "EVERY_IDENTIFIED_GAP_IN_EVERY_QIKVRT_LAYER",
        "gap_priority": "OWNER_HIGHEST", "cause_priority": "OWNER_HIGHEST",
        "repair_authorized": True,
        "unknown_cause": "OPEN_HIGHEST_PRIORITY_CAUSAL_DIAGNOSIS",
        "repair_command_success_is_gap_closure": False,
        "symptom_resolution_is_cause_closure": False,
        "noop_discharges_open_causes": False,
        "closure_requires": ["ORIGINAL_FAILING_OPERATION_FRESHLY_VERIFIED",
                             "SOURCE_BOUND_CAUSE_ESTABLISHED",
                             "CAUSE_REPAIR_REGRESSION_VERIFIED",
                             "FRESH_EXACT_SUBJECT_EFFECT_READBACK"],
        "regression_policy": "canonical/SHIFT_LEFT_ROOT_CAUSE_REGRESSION_POLICY_V25.json",
        "writer_admission": "EXISTING_ALLOWLIST_AND_INDEPENDENT_NATIVE_EFFECT_BOUNDARIES",
    }
    actual = value.get("gap_and_cause_priority")
    if not isinstance(actual, Mapping) or any(
            type(actual.get(key)) is not type(expected) or actual.get(key) != expected
            for key, expected in required.items()):
        raise SelfHealBlock("highest-priority gap-and-cause CI rule absent or weakened")
    owner = actual.get("owner_command", {})
    if (not isinstance(owner, Mapping) or owner.get("issuer") != "Ingolf Lohmann"
            or owner.get("literal") != "Lücken sind höchstprior zu schließen und die Ursache für das Entstehen jeglicher Lücke ebenso!"
            or owner.get("authorization") != "Freigabe erteilt."):
        raise SelfHealBlock("gap-and-cause Product Owner instruction binding differs")
    return actual


def validate_repair_handoff_contract(value: Mapping[str, Any]) -> None:
    required = {"producer": "tools/qikvrt_reflexive_repository_watchdog.py:repair-handoff",
                "consumer": "tools/qikvrt_autonomous_self_heal.py:repair-consume",
                "carrier": ".github/workflows/qikvrt_autonomous_pr_continuation.yml",
                "manual_owner_relay_required": False, "unknown_cause": "ADMITTED_ANALYSIS_HOLD",
                "analysis_is_writer_authority": False, "new_executor": False,
                "maximum_hops": 1, "fresh_source_and_subject_readback": True,
                "activation": "INDEPENDENT_NATIVE_MAIN_ADMISSION"}
    actual = value.get("error_analysis_handoff")
    if not isinstance(actual, Mapping) or any(
            type(actual.get(k)) is not type(v) or actual.get(k) != v for k,v in required.items()):
        raise SelfHealBlock("automatic error-analysis consumer contract absent or weakened")


def consume_repair_input(envelope: Mapping[str, Any], source: Mapping[str, Any],
                         jobs: Mapping[str, Any], *, repository: str, head: str,
                         tree: str, inbox: pathlib.Path) -> dict[str, Any]:
    """Admit authenticated source data to the existing consumer, without a writer grant.

    The workflow obtains source/jobs with its own GitHub credential. Payload text
    is never a command, cause proof or authority. Unknown repair classes stay HOLD.
    """
    priority_rule = validate_gap_cause_priority(_load_json(CONTRACT, "gap-and-cause contract"))
    if envelope.get("schema") != "qikvrt_error_analysis_handoff_v1":
        raise SelfHealBlock("unsupported repair envelope")
    subject = {"repository": repository, "head": head, "tree": tree}
    if envelope.get("subject") != subject or not all(
            re.fullmatch("[0-9a-f]{40}", x or "") for x in (head, tree)):
        raise SelfHealBlock("stale or foreign repair subject")
    origin = envelope.get("origin", {})
    if not isinstance(origin, Mapping) or not isinstance(source.get("repository"), Mapping):
        raise SelfHealBlock("malformed producer binding")
    if (source.get("repository", {}).get("full_name") != repository
            or source.get("head_sha") != head
            or source.get("path") != origin.get("workflow_path")
            or source.get("id") != origin.get("run_id")
            or source.get("run_attempt") != origin.get("run_attempt")
            or source.get("event") != origin.get("event")
            or source.get("status") != "completed"
            or source.get("conclusion") not in {"success", "failure"}
            or type(source.get("id")) is not int or source["id"] <= 0
            or type(source.get("run_attempt")) is not int or source["run_attempt"] <= 0):
        raise SelfHealBlock("unbound producer run or attempt")
    if origin.get("workflow_path") != ".github/workflows/qikvrt_reflexive_repository_watchdog.yml":
        raise SelfHealBlock("producer is outside the admitted observer path")
    raw_jobs = jobs.get("jobs", [])
    if (not isinstance(raw_jobs, list) or not raw_jobs
            or jobs.get("total_count") != len(raw_jobs)):
        raise SelfHealBlock("incomplete producer job observation")
    for job in raw_jobs:
        if (not isinstance(job, Mapping) or type(job.get("id")) is not int or job["id"] <= 0
                or job.get("run_id") != source["id"] or job.get("head_sha") != head
                or job.get("run_attempt") != source["run_attempt"]
                or job.get("status") != "completed" or not isinstance(job.get("steps"), list)
                or any(not isinstance(s, Mapping) for s in job["steps"])):
            raise SelfHealBlock("foreign or unfinished producer job")
    if len({j['id'] for j in raw_jobs}) != len(raw_jobs):
        raise SelfHealBlock("duplicate producer job evidence")
    if not any(step.get("name") == "Bind error analysis for the existing repair consumer"
               and step.get("status") == "completed" and step.get("conclusion") == "success"
               for job in raw_jobs for step in job.get("steps", [])):
        raise SelfHealBlock("handoff producer step was not executed")
    text = envelope.get("analysis_utf8")
    if not isinstance(text, str) or len(text.encode("utf-8")) > 8 * 1024 * 1024:
        raise SelfHealBlock("invalid analysis bytes")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if digest != envelope.get("analysis_sha256"):
        raise SelfHealBlock("analysis byte drift")
    analysis = json.loads(text)
    if (analysis.get("repository") != repository or analysis.get("head_sha") != head
            or analysis.get("tree_sha") != tree
            or analysis.get("schema") not in {"qikvrt_reflexive_repository_watchdog_receipt_v1",
                                              "qikvrt_reflexive_observation_failure_receipt_v1"}
            or envelope.get("hop_count") != 1 or envelope.get("effect_permission") is not False
            or envelope.get("consumer") != "tools/qikvrt_autonomous_self_heal.py:repair-consume"):
        raise SelfHealBlock("unbound analysis or forbidden effect escalation")
    canonical = lambda x: (json.dumps(x, ensure_ascii=False, sort_keys=True,
                                      indent=2, allow_nan=False) + "\n").encode("utf-8")
    identity = hashlib.sha256(canonical({"subject": subject, "origin": origin,
                                        "analysis_sha256": digest})).hexdigest()
    if identity != envelope.get("work_unit_id"):
        raise SelfHealBlock("work unit binding drift")
    if envelope.get("state") == "NOOP":
        return {"state": "NOOP", "work_unit_id": identity, "effect_ack_done": False}
    if envelope.get("state") != "REPAIR_INPUT_REQUIRED" or analysis.get("disposition") != "HOLD":
        raise SelfHealBlock("handoff disposition drift")
    inbox.mkdir(parents=True, exist_ok=True)
    path = inbox / (identity + ".json")
    content = canonical(dict(envelope))
    try:
        # Never overwrite another receipt; retries must read back identical bytes.
        with path.open("xb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        state = "ADMITTED_ANALYSIS_HOLD"
    except FileExistsError:
        state = "DUPLICATE_READBACK"
    if path.read_bytes() != content:
        raise SelfHealBlock("repair inbox readback conflict")
    return {"schema": "qikvrt_repair_consumer_receipt_v1", "state": state,
            "work_unit_id": identity, "subject": subject, "origin": dict(origin),
            "analysis_sha256": digest, "inbox_sha256": hashlib.sha256(content).hexdigest(),
            "analysis_admitted": True, "consumer": "tools/qikvrt_autonomous_self_heal.py",
            "inbox_readback_verified": True, "writer_admitted": False,
            "repair_executed": False, "cause": "UNESTABLISHED",
            "gap_priority": priority_rule["gap_priority"],
            "cause_priority": priority_rule["cause_priority"],
            "gap_closed": False, "cause_closed": False, "repair_complete": False,
            "first_blocker": analysis.get("first_blocker"),
            "next_action": "ESTABLISH_CAUSE_AND_MATCH_EXISTING_ALLOWLISTED_REPAIR",
            "effect_ack_done": False}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "apply", "pipeline-bind", "pipeline-verify", "verification-decision", "ci-continuation", "repair-consume"))
    parser.add_argument("--repository", type=pathlib.Path, default=ROOT)
    parser.add_argument("--reference")
    parser.add_argument("--binding", type=pathlib.Path)
    parser.add_argument("--statuses", type=pathlib.Path)
    parser.add_argument("--test-outcome")
    parser.add_argument("--repository-name")
    parser.add_argument("--event")
    parser.add_argument("--run-id", type=int)
    parser.add_argument("--run-attempt", type=int)
    parser.add_argument("--envelope", type=pathlib.Path)
    parser.add_argument("--source-run", type=pathlib.Path)
    parser.add_argument("--source-jobs", type=pathlib.Path)
    parser.add_argument("--expected-head")
    parser.add_argument("--expected-tree")
    parser.add_argument("--inbox", type=pathlib.Path)
    try:
        if argv and argv[0].startswith("pr-"):
            return pr_cli(argv)
        args = parser.parse_args(argv)
        if args.command == "repair-consume":
            if not all((args.envelope, args.source_run, args.source_jobs, args.inbox,
                        args.expected_head, args.expected_tree, args.repository_name)):
                raise SelfHealBlock("repair input, authenticated observations and current subject required")
            validate_repair_handoff_contract(_load_json(CONTRACT, "repair handoff contract"))
            result = consume_repair_input(_load_json(args.envelope, "repair envelope"),
                _load_json(args.source_run, "producer run"),
                _load_json(args.source_jobs, "producer jobs"), repository=args.repository_name,
                head=args.expected_head, tree=args.expected_tree, inbox=args.inbox)
        elif args.command == "ci-continuation":
            result = ci_continuation_receipt(args.repository, args.reference,
                args.test_outcome, args.repository_name, args.event,
                args.run_id, args.run_attempt)
        elif args.command == "pipeline-bind":
            result = pipeline_binding(args.repository, args.reference)
        elif args.command == "pipeline-verify":
            if args.binding is None:
                raise SelfHealBlock("trusted pipeline binding required")
            expected = _load_json(args.binding, "trusted pipeline binding")
            verify_pipeline_binding(expected, pipeline_binding(args.repository))
            result = {"state": "PIPELINE_INVARIANT_VERIFIED", "sha256": expected["sha256"],
                      "effect_ack_done": False}
        elif args.command == "verification-decision":
            if args.statuses is None:
                raise SelfHealBlock("authenticated exact-head statuses required")
            value = _load_json(args.statuses, "exact-head statuses")
            count = value.get("total_count")
            statuses = value.get("statuses")
            if (type(count) is not int or count < 0 or not isinstance(statuses, list)
                    or count != len(statuses)):
                raise SelfHealBlock("incomplete exact-head status inventory; readback required")
            result = {"state": continuation_verification_decision(statuses),
                      "effect_ack_done": False}
        else:
            result = execute(args.command == "apply")
    except (
        OSError,
        ValueError,
        json.JSONDecodeError,
        subprocess.TimeoutExpired,
        subprocess.CalledProcessError,
        SelfHealBlock,
    ) as exc:
        print(
            json.dumps(
                {
                    "state": "BLOCK",
                    "failure_class": "AUTONOMOUS_SELF_HEAL_BLOCKED",
                    "detail": str(exc),
                },
                sort_keys=True,
            )
        )
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
