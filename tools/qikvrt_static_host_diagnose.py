#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Read-only, fail-closed diagnosis of the existing static-host deployment path.

This module performs NO mutation and establishes NO public Mesh dependency. It
reuses the existing adapter primitives (``qikvrt_self_host_provider.static_binding``,
``Receipts``, ``static_read``) rather than reimplementing them, and classifies why
``host-static-*`` cannot yet authenticate/admit into one stable diagnostic code.

Its purpose is to decide, before any productive write, whether the remaining
blocker is a code/context gap (missing mount, unresolved reference, unavailable
native executor) or a genuine credential/host matter — without transporting any
key, without creating a substitute identity, and without needing the public
HTTPS endpoint to be up. By default it does NOT contact the host; ``--attempt-
host-readback`` performs one read-only SSH readback that runs only where the
operator-provisioned key already resolves.
"""
from __future__ import annotations

import argparse
import importlib
import json
import pathlib
import shutil
import sys

SCHEMA = "qikvrt_static_host_diagnose_v1"

# Stable diagnostic codes (machine-distinguishable classes). Reserved codes are
# defined for completeness even when this read-only path cannot yet emit them.
CODES = (
    "BINDING_RESOLVED_EXECUTOR_READY",   # all local checks pass; host not contacted
    "HOST_READBACK_OK",                  # optional read-only SSH readback succeeded
    "HOLD_EXECUTOR_UNAVAILABLE",         # native executor (ssh) not reachable
    "HOLD_BINDING_REFERENCE_MISSING",    # a required reference/arg is absent
    "HOLD_BINDING_UNRESOLVED",           # reference present but not resolvable in context
    "HOLD_BINDING_DIGEST_MISMATCH",      # integrity pin violated
    "HOLD_SESSION_EXPIRED",              # reserved: time-bound admission expired
    "HOLD_HOST_IDENTITY_MISMATCH",       # original host not confirmed (host-key/readback)
    "HOLD_HOST_AUTH_REJECTED",           # authentication attempt rejected
    "HOLD_WRITER_ADMISSION_FAILED",      # exclusive single-writer lease not obtainable
)


def _provider():
    tools = pathlib.Path(__file__).resolve().parent
    if str(tools) not in sys.path:
        sys.path.insert(0, str(tools))
    return importlib.import_module("qikvrt_self_host_provider")


def _classify_binding_error(exc: BaseException) -> tuple[str, str]:
    text = str(exc)
    if isinstance(exc, FileNotFoundError) or "No such file" in text:
        return "HOLD_BINDING_UNRESOLVED", text
    table = (
        ("PROVIDER_INPUT_PIN_MISMATCH", "HOLD_BINDING_DIGEST_MISMATCH"),
        ("INDEPENDENT_NONZERO_PROVIDER_PIN_REQUIRED", "HOLD_BINDING_REFERENCE_MISSING"),
        ("SSH_HOST_KEY_BINDING_CHANGED", "HOLD_HOST_IDENTITY_MISMATCH"),
        ("PRIVATE_PATH_MUST_BE_ABSOLUTE", "HOLD_BINDING_UNRESOLVED"),
        ("OWNER_ONLY_PRIVATE_PATH_REQUIRED", "HOLD_BINDING_UNRESOLVED"),
        ("BOUNDED_SINGLE_LINK_PROVIDER_FILE_REQUIRED", "HOLD_BINDING_UNRESOLVED"),
        ("EXACT_PRIVATE_PROVIDER_INPUT_REQUIRED", "HOLD_BINDING_REFERENCE_MISSING"),
    )
    for needle, code in table:
        if needle in text:
            return code, text
    # Any remaining HOLD_* from static_binding means the reference exists but does
    # not resolve to a usable binding in this context.
    return "HOLD_BINDING_UNRESOLVED", text


def _reference_present(path: pathlib.Path | None, digest: str | None) -> str | None:
    if path is None or not str(path):
        return "HOLD_BINDING_REFERENCE_MISSING"
    if digest is None or not str(digest):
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
        "underlying": None,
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
        code, text = _classify_binding_error(exc)
        result.update(diagnostic_code=code, stage="binding", underlying=text[:200])
        return result

    # Stage 2b — optional S1 admission/config references (presence + digest only).
    for label, path, digest in (
        ("config", args.s1_config_path, None),
        ("admission", args.s1_admission_path, args.s1_admission_sha256),
    ):
        if path:
            if not pathlib.Path(path).exists():
                result.update(diagnostic_code="HOLD_BINDING_UNRESOLVED", stage="s1-" + label,
                              underlying=label + " reference does not resolve")
                return result
            if digest:
                try:
                    provider.pinned(pathlib.Path(path), digest)
                except BaseException as exc:  # noqa: BLE001
                    code, text = _classify_binding_error(exc)
                    result.update(diagnostic_code=code, stage="s1-" + label, underlying=text[:200])
                    return result

    # Stage 3 — native executor availability (no host contact).
    if shutil.which("ssh") is None:
        result.update(diagnostic_code="HOLD_EXECUTOR_UNAVAILABLE", stage="executor")
        return result

    # Stage 4 — exclusive single-writer admission (local lease; reuses Receipts flock).
    if args.receipts:
        try:
            receipts = provider.Receipts(pathlib.Path(args.receipts))
            with receipts.locked():
                pass
        except BaseException as exc:  # noqa: BLE001
            result.update(diagnostic_code="HOLD_WRITER_ADMISSION_FAILED", stage="writer",
                          underlying=str(exc)[:200])
            return result

    # Stage 5 — optional read-only host readback (only where the key resolves).
    if args.attempt_host_readback:
        result["host_contacted"] = True
        result["mesh_independent"] = True  # SSH readback needs no Mesh endpoint
        try:
            provider.static_read(value)
            result.update(diagnostic_code="HOST_READBACK_OK", stage="host-readback")
            return result
        except BaseException as exc:  # noqa: BLE001
            text = str(exc)
            if "SSH_HOST_KEY_BINDING_CHANGED" in text or "STATIC_READBACK_INVALID" in text:
                code = "HOLD_HOST_IDENTITY_MISMATCH"
            elif "STATIC_SSH_OUTCOME_UNVERIFIED" in text:
                code = "HOLD_HOST_AUTH_REJECTED"
            else:
                code = "HOLD_HOST_AUTH_REJECTED"
            result.update(diagnostic_code=code, stage="host-readback", underlying=text[:200])
            return result

    result.update(diagnostic_code="BINDING_RESOLVED_EXECUTOR_READY", stage="ready")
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
    parser.add_argument("--attempt-host-readback", action="store_true",
                        help="perform ONE read-only SSH readback; runs only where the provisioned key resolves")
    args = parser.parse_args()
    result = diagnose(args)
    json.dump(result, sys.stdout, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
