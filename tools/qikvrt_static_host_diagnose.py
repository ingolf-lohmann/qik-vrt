#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Read-only, fail-closed diagnosis of the existing static-host deployment path.

Performs NO mutation and establishes NO public Mesh dependency. It reuses the
existing adapter primitives (``qikvrt_self_host_provider.static_binding``,
``Receipts``, ``static_read``) rather than reimplementing them, and classifies
why ``host-static-*`` cannot yet authenticate/admit into one stable code.

Design notes answering the #787 review (D01–D06 + redaction):
  D01  The process exit code reflects the verdict: HOLD_* -> 2, ready/OK -> 0.
  D02  Local ``ssh`` presence is a necessary precondition only, not proof of a
       reachable native executor; executor reachability is established solely by
       the optional host readback and reported separately.
  D03  When a receipts lease and a host readback are both requested, the lease is
       HELD ACROSS the readback. A lease-only probe is labelled as a probe, not a
       durable admission.
  D04  ``HOLD_STATIC_SSH_OUTCOME_UNVERIFIED`` is an ambiguous transport outcome
       (network / timeout / rejection) and is reported as HOLD_HOST_CONTACT_UNVERIFIED,
       never silently as an authentication rejection.
  D05  ``HOLD_SESSION_EXPIRED`` is a reserved code of the persistent generation-fenced
       lease upgrade; this read-only path never emits it and says so.
  D06  A positive readiness verdict is scoped: without the S1 config/admission
       references it is BINDING_RESOLVED (binding only). ``--require-s1-admission``
       demands those references for an EXECUTOR_READY verdict.
  Redaction  ``error_token`` is drawn from an explicit allowlist of adapter error
       identifiers; raw exception text and filesystem paths are never published.
"""
from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import re
import shutil
import sys

SCHEMA = "qikvrt_static_host_diagnose_v1"

CODES = (
    "BINDING_RESOLVED",                  # binding valid; S1 admission not required/checked
    "BINDING_RESOLVED_EXECUTOR_READY",   # binding + S1 admission + ssh client present
    "HOST_READBACK_OK",                  # optional read-only SSH readback succeeded
    "HOLD_EXECUTOR_UNAVAILABLE",         # ssh client binary absent (precondition only)
    "HOLD_BINDING_REFERENCE_MISSING",    # a required reference/arg is absent
    "HOLD_BINDING_UNRESOLVED",           # reference present but not resolvable in context
    "HOLD_BINDING_DIGEST_MISMATCH",      # integrity pin violated
    "HOLD_SESSION_EXPIRED",              # reserved: belongs to the generation-fenced lease
    "HOLD_HOST_IDENTITY_MISMATCH",       # original host not confirmed (host-key/readback)
    "HOLD_HOST_CONTACT_UNVERIFIED",      # ambiguous transport outcome (net/timeout/rejection)
    "HOLD_HOST_AUTH_REJECTED",           # reserved: only on distinguishable auth rejection
    "HOLD_WRITER_ADMISSION_FAILED",      # exclusive single-writer lease not obtainable
)

_HOLD_CODES = frozenset(c for c in CODES if c.startswith("HOLD_"))

# D04/redaction: only these adapter error identifiers may be republished. Anything
# else (including raw messages and filesystem paths) is reported as UNCLASSIFIED.
ALLOWED_ERROR_TOKENS = frozenset({
    "FILE_REFERENCE_NOT_FOUND",
    "PROVIDER_INPUT_PIN_MISMATCH",
    "INDEPENDENT_NONZERO_PROVIDER_PIN_REQUIRED",
    "EXACT_PRIVATE_PROVIDER_INPUT_REQUIRED",
    "BOUNDED_SINGLE_LINK_PROVIDER_FILE_REQUIRED",
    "PRIVATE_PATH_MUST_BE_ABSOLUTE_AND_NOT_SYMLINKED",
    "OWNER_ONLY_PRIVATE_PATH_REQUIRED",
    "HOLD_EXACT_IONOS_VPS_STATIC_BINDING_REQUIRED",
    "HOLD_EXISTING_HOST_IDENTITY_AND_AUTHORIZATION_REQUIRED",
    "HOLD_EXISTING_PUBLIC_VPS_IP_REQUIRED",
    "HOLD_EXPLICIT_EXISTING_WEBROOT_REQUIRED",
    "HOLD_SSH_ENDPOINT_INVALID",
    "HOLD_SSH_HOST_KEY_BINDING_CHANGED",
    "HOLD_STATIC_SSH_OUTCOME_UNVERIFIED",
    "HOLD_STATIC_READBACK_INVALID",
})
_TOKEN_RE = re.compile(r"[A-Z][A-Z0-9_]{6,}")


def _error_token(exc: BaseException) -> str:
    if isinstance(exc, FileNotFoundError):
        return "FILE_REFERENCE_NOT_FOUND"
    for candidate in _TOKEN_RE.findall(str(exc)):
        if candidate in ALLOWED_ERROR_TOKENS:
            return candidate
    return "UNCLASSIFIED"


def _tools_on_path():
    tools = pathlib.Path(__file__).resolve().parent
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))


def _provider():
    _tools_on_path()
    return importlib.import_module("qikvrt_self_host_provider")


def _lease():
    _tools_on_path()
    return importlib.import_module("qikvrt_static_writer_lease")


def _classify_binding_token(token: str) -> str:
    mapping = {
        "FILE_REFERENCE_NOT_FOUND": "HOLD_BINDING_UNRESOLVED",
        "PROVIDER_INPUT_PIN_MISMATCH": "HOLD_BINDING_DIGEST_MISMATCH",
        "INDEPENDENT_NONZERO_PROVIDER_PIN_REQUIRED": "HOLD_BINDING_REFERENCE_MISSING",
        "EXACT_PRIVATE_PROVIDER_INPUT_REQUIRED": "HOLD_BINDING_REFERENCE_MISSING",
        "HOLD_SSH_HOST_KEY_BINDING_CHANGED": "HOLD_HOST_IDENTITY_MISMATCH",
    }
    return mapping.get(token, "HOLD_BINDING_UNRESOLVED")


def _reference_present(path, digest) -> str | None:
    if path is None or not str(path) or digest is None or not str(digest):
        return "HOLD_BINDING_REFERENCE_MISSING"
    if not pathlib.Path(path).exists():
        return "HOLD_BINDING_UNRESOLVED"
    return None


def diagnose(args) -> dict:
    provider = _provider()
    result = {
        "schema": SCHEMA,
        "diagnostic_code": None,
        "stage": None,
        "host_contacted": False,
        "mutation": False,
        "mesh_independent": True,
        "ssh_client_present": None,
        "writer_lease": None,
        "checked": {"binding": False, "s1_config": False, "s1_admission": False,
                    "lease_session": False, "executor_precondition": False, "host_readback": False},
        "error_token": None,
        "reserved_codes": ["HOLD_HOST_AUTH_REJECTED"],
        "effect_ack_done": False,
    }

    # Stage 1 — reference presence (no file read yet).
    missing = _reference_present(args.production_binding, args.binding_sha256)
    if missing:
        result.update(diagnostic_code=missing, stage="reference")
        return result

    # Stage 2 — binding validation via the existing adapter primitive.
    try:
        value = provider.static_binding(pathlib.Path(args.production_binding), args.binding_sha256)
    except BaseException as exc:  # noqa: BLE001 — diagnosis must not crash
        token = _error_token(exc)
        result.update(diagnostic_code=_classify_binding_token(token), stage="binding", error_token=token)
        return result
    result["checked"]["binding"] = True

    # Stage 2b — S1 admission/config references (presence + digest only).
    s1_refs = (("s1_config", args.s1_config_path, None),
               ("s1_admission", args.s1_admission_path, args.s1_admission_sha256))
    s1_complete = True
    for label, path, digest in s1_refs:
        if not path:
            s1_complete = False
            continue
        if not pathlib.Path(path).exists():
            result.update(diagnostic_code="HOLD_BINDING_UNRESOLVED", stage=label,
                          error_token="FILE_REFERENCE_NOT_FOUND")
            return result
        if digest:
            try:
                provider.pinned(pathlib.Path(path), digest)
            except BaseException as exc:  # noqa: BLE001
                token = _error_token(exc)
                result.update(diagnostic_code=_classify_binding_token(token), stage=label, error_token=token)
                return result
        result["checked"][label] = True
    if args.require_s1_admission and not s1_complete:
        result.update(diagnostic_code="HOLD_BINDING_REFERENCE_MISSING", stage="s1-admission")
        return result

    # Stage 2c — lease session (D05): a held lease past its expiry is reported as
    # HOLD_SESSION_EXPIRED via the generation-fenced lease, not merely reserved.
    if args.lease_store:
        try:
            status = _lease().session_status(pathlib.Path(args.lease_store))
        except BaseException as exc:  # noqa: BLE001
            result.update(diagnostic_code="HOLD_WRITER_ADMISSION_FAILED", stage="lease-session",
                          error_token=_error_token(exc))
            return result
        result["checked"]["lease_session"] = True
        if status.get("state") == "HOLD_SESSION_EXPIRED":
            result.update(diagnostic_code="HOLD_SESSION_EXPIRED", stage="lease-session")
            return result

    # Stage 3 — native executor PRECONDITION only (D02): ssh client present?
    result["ssh_client_present"] = shutil.which("ssh") is not None
    result["checked"]["executor_precondition"] = True
    if not result["ssh_client_present"]:
        result.update(diagnostic_code="HOLD_EXECUTOR_UNAVAILABLE", stage="executor")
        return result

    # Stage 4+5 — single-writer lease and optional read-only host readback.
    # D03: when both are requested, hold the lease ACROSS the readback.
    def _host_readback() -> dict | None:
        if not args.attempt_host_readback:
            return None
        result["host_contacted"] = True
        result["checked"]["host_readback"] = True
        try:
            provider.static_read(value)
            return {"diagnostic_code": "HOST_READBACK_OK", "stage": "host-readback"}
        except BaseException as exc:  # noqa: BLE001
            token = _error_token(exc)
            if token in ("HOLD_SSH_HOST_KEY_BINDING_CHANGED", "HOLD_STATIC_READBACK_INVALID"):
                code = "HOLD_HOST_IDENTITY_MISMATCH"
            else:  # D04: ambiguous transport outcome, not asserted as auth rejection
                code = "HOLD_HOST_CONTACT_UNVERIFIED"
            return {"diagnostic_code": code, "stage": "host-readback", "error_token": token}

    host_outcome = None
    if args.receipts:
        try:
            receipts = provider.Receipts(pathlib.Path(args.receipts))
            with receipts.locked():
                result["writer_lease"] = "held_through_readback" if args.attempt_host_readback else "probe_acquired"
                host_outcome = _host_readback()
        except BaseException as exc:  # noqa: BLE001
            if result["writer_lease"] is None:
                result.update(diagnostic_code="HOLD_WRITER_ADMISSION_FAILED", stage="writer",
                              error_token=_error_token(exc))
                return result
            raise
    else:
        host_outcome = _host_readback()

    if host_outcome is not None:
        result.update(**host_outcome)
        return result

    ready = result["checked"]["s1_admission"] and result["checked"]["s1_config"]
    result.update(diagnostic_code="BINDING_RESOLVED_EXECUTOR_READY" if ready else "BINDING_RESOLVED",
                  stage="ready")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production-binding", type=pathlib.Path)
    parser.add_argument("--binding-sha256")
    parser.add_argument("--receipts", type=pathlib.Path,
                        help="existing owner-only receipts directory for the single-writer lease check")
    parser.add_argument("--s1-config-path", type=pathlib.Path)
    parser.add_argument("--s1-admission-path", type=pathlib.Path)
    parser.add_argument("--s1-admission-sha256")
    parser.add_argument("--lease-store", type=pathlib.Path,
                        help="generation-fenced lease store; an expired held lease yields HOLD_SESSION_EXPIRED (D05)")
    parser.add_argument("--require-s1-admission", action="store_true",
                        help="require S1 config+admission references for an EXECUTOR_READY verdict (D06)")
    parser.add_argument("--attempt-host-readback", action="store_true",
                        help="perform ONE read-only SSH readback; runs only where the provisioned key resolves")
    args = parser.parse_args()
    result = diagnose(args)
    json.dump(result, sys.stdout, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    # D01: verdict-bound exit code.
    return 2 if result["diagnostic_code"] in _HOLD_CODES else 0


if __name__ == "__main__":
    raise SystemExit(main())
