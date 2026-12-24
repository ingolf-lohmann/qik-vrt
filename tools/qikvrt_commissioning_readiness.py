#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT virtual VPS commissioning readiness probe (read-only, stdlib-only).

"Generalprobe in der Generalprobe": this probe reports, for each precondition
of taking the virtual VPS (deploy/universal-terminal) into operation with SSO
against the Linux Secret Service, whether it is READY or BLOCKED, with an exact
reason code. It is designed to be run unchanged later on the real IONOS host to
check the same preconditions there.

STRICT READ-ONLY. It never authenticates, never contacts an identity provider,
never reads, writes or injects a secret, and never starts a service. It only
inspects presence/metadata of local facilities and static repository policy.
Presence of a facility is not an attestation that live SSO succeeded; the SSO
authority policy's own forbid-list governs that.

Exit code 0 always (reporting tool); consumers read the JSON `rollup`.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SSO_POLICY = ROOT / "policy" / "QIKVRT_DIGITAL_TWIN_SSO_AUTHORITY_V1.json"
REST_SRC = ROOT / "src" / "qikvrt_digital_twin_rest.py"
COMPOSE = ROOT / "deploy" / "universal-terminal" / "compose.yaml"
# The RSA live-signature tests pin this runtime; see tests/test_qikvrt_personal_auth.py.
REQUIRED_CRYPTOGRAPHY = "50.0.2"

READY = "READY"
BLOCKED = "BLOCKED"
INFO = "INFO"


def _check(cid, status, reason, detail, critical):
    return {"id": cid, "status": status, "reason_code": reason, "detail": detail, "critical": critical}


def check_secret_service():
    path = Path("/usr/bin/secret-tool")
    try:
        info = path.stat()
    except OSError:
        return _check("linux_secret_service", BLOCKED,
                      "OS_SECRET_SERVICE_UNAVAILABLE_NO_FALLBACK",
                      "/usr/bin/secret-tool (libsecret) absent; adapter fails closed, no fallback.", True)
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        return _check("linux_secret_service", BLOCKED,
                      "OS_SECRET_TOOL_NOT_TRUSTED_SYSTEM_BINARY",
                      "secret-tool present but not a root-owned, non-world-writable system binary.", True)
    return _check("linux_secret_service", READY, "OS_SECRET_SERVICE_PRESENT",
                  "Trusted secret-tool present (unlocked login collection still required at use).", True)


def check_dbus_session():
    addr = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
    if not addr:
        return _check("dbus_session", BLOCKED, "DBUS_SESSION_BUS_UNSET",
                      "No D-Bus session bus; Secret Service cannot be reached (headless).", True)
    return _check("dbus_session", READY, "DBUS_SESSION_BUS_PRESENT", "D-Bus session bus address set.", True)


def check_oidc_signature_runtime():
    try:
        import cryptography  # type: ignore
    except Exception:
        return _check("oidc_signature_runtime", BLOCKED, "OIDC_RSA_RUNTIME_ABSENT",
                      "cryptography not importable; live OIDC id_token signature verification cannot run.", True)
    ver = getattr(cryptography, "__version__", "unknown")
    if ver != REQUIRED_CRYPTOGRAPHY:
        return _check("oidc_signature_runtime", BLOCKED, "OIDC_RSA_RUNTIME_VERSION_MISMATCH",
                      f"cryptography {ver} present; live-SSO acceptance pins {REQUIRED_CRYPTOGRAPHY}.", True)
    return _check("oidc_signature_runtime", READY, "OIDC_RSA_RUNTIME_PINNED",
                  f"cryptography {ver} matches the pinned live-SSO runtime.", True)


def _load_policy():
    try:
        return json.loads(SSO_POLICY.read_text(encoding="utf-8"))
    except Exception:
        return None


def check_sso_policy_bindings():
    pol = _load_policy()
    if pol is None:
        return [_check("sso_policy_present", BLOCKED, "SSO_POLICY_UNREADABLE",
                       "SSO authority policy missing or unparseable.", True)]
    out = []
    impl = pol.get("implementation_status", {})
    ident = pol.get("identity", {})
    enforced = bool(impl.get("digital_twin_rest_sso_enforced"))
    out.append(_check("sso_enforced", READY if enforced else BLOCKED,
                      "SSO_ENFORCED" if enforced else "SSO_ENFORCEMENT_NOT_DONE",
                      f"policy.implementation_status.digital_twin_rest_sso_enforced={enforced}", True))
    eff = bool(impl.get("effect_ack_done"))
    out.append(_check("sso_effect_ack", READY if eff else BLOCKED,
                      "EFFECT_ACK_DONE" if eff else "EFFECT_ACK_NOT_DONE",
                      f"policy.implementation_status.effect_ack_done={eff}", True))
    for key, cid in (("registered_client_id", "oidc_client_bound"),
                     ("registered_owner_subject", "owner_subject_bound"),
                     ("active_authenticated_session", "live_session"),
                     ("external_ionos_sso_federation", "ionos_federation")):
        val = ident.get(key)
        ok = val not in (None, "NOT_BOUND", "NOT_VERIFIED", False)
        out.append(_check(cid, READY if ok else BLOCKED,
                          f"{key.upper()}={val}", f"policy.identity.{key}={val}", True))
    return out


def check_rest_localhost_guard():
    try:
        src = REST_SRC.read_text(encoding="utf-8")
    except OSError:
        return _check("digital_twin_rest_guard", BLOCKED, "REST_SRC_ABSENT",
                      "Digital Twin REST source not found.", False)
    has_local = 'ns.bind not in ("127.0.0.1", "::1")' in src
    has_hold = "HOLD_SSO_SESSION_NOT_ESTABLISHED" in src
    if has_local and has_hold:
        return _check("digital_twin_rest_guard", READY, "REST_LOCALHOST_SSO_GUARD_PRESENT",
                      "Non-localhost bind requires validated SSO; otherwise holds. Anonymous question access stays local.", False)
    return _check("digital_twin_rest_guard", BLOCKED, "REST_GUARD_INCOMPLETE",
                  "Localhost/SSO hold guard not found as expected.", True)


def check_container_runtime():
    docker = Path("/usr/bin/docker").exists() or Path("/usr/local/bin/docker").exists()
    dockerd = Path("/usr/bin/dockerd").exists() or Path("/usr/local/bin/dockerd").exists()
    if docker and dockerd:
        return _check("container_runtime", INFO, "CONTAINER_RUNTIME_PRESENT",
                      "docker/dockerd present. Base-image egress and daemon start are environment-gated and checked at run time.", False)
    return _check("container_runtime", BLOCKED, "CONTAINER_RUNTIME_ABSENT",
                  "docker/dockerd not both present; the virtual VPS stack cannot be built/run here.", False)


def check_edge_public_contract():
    try:
        src = COMPOSE.read_text(encoding="utf-8")
    except OSError:
        return _check("edge_public_contract", BLOCKED, "COMPOSE_ABSENT", "compose.yaml not found.", False)
    ok = "qikvrt-edge:" in src and "public-tls" in src and "443:443" in src
    return _check("edge_public_contract", INFO if ok else BLOCKED,
                  "EDGE_PUBLIC_TLS_DEFINED" if ok else "EDGE_PUBLIC_TLS_MISSING",
                  "World-facing TLS edge (Caddy, profile public-tls, :80/:443) is defined; activation is an owner/host step.", False)


def run_all():
    checks = [check_secret_service(), check_dbus_session(), check_oidc_signature_runtime()]
    checks.extend(check_sso_policy_bindings())
    checks.append(check_rest_localhost_guard())
    checks.append(check_container_runtime())
    checks.append(check_edge_public_contract())
    critical_blocked = [c for c in checks if c["critical"] and c["status"] == BLOCKED]
    rollup = {
        "live_commissioning_ready": not critical_blocked,
        "critical_blockers": [c["id"] for c in critical_blocked],
        "counts": {
            "ready": sum(1 for c in checks if c["status"] == READY),
            "blocked": sum(1 for c in checks if c["status"] == BLOCKED),
            "info": sum(1 for c in checks if c["status"] == INFO),
        },
        "note": "Virtual rehearsal probe. READY means a precondition is met here; "
                "it is never an attestation that live SSO or production deployment occurred.",
    }
    return {"schema": "qikvrt_commissioning_readiness_v1", "checks": checks, "rollup": rollup}


def main(argv):
    ap = argparse.ArgumentParser(description="QIK-VRT virtual VPS commissioning readiness probe (read-only).")
    ap.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = ap.parse_args(argv[1:])
    result = run_all()
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    for c in result["checks"]:
        print(f"  [{c['status']:7}] {c['id']:26} {c['reason_code']}")
        print(f"            {c['detail']}")
    r = result["rollup"]
    print(f"\nlive_commissioning_ready = {r['live_commissioning_ready']}")
    if r["critical_blockers"]:
        print("critical blockers: " + ", ".join(r["critical_blockers"]))
    print(f"counts: {r['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
