#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT go-live preflight for raumzeitterminal.de (read-only, stdlib-only).

Qualifies whether the production path is ready to serve this site, WITHOUT ever
mutating DNS, triggering a production commit, or presupposing an authorization
model. It performs only read-only, publicly observable probes: DNS A/AAAA
resolution, TLS handshake with correct SNI, public HTTP(S) fetch, content
binding against a repository artifact, and an optional direct origin check for a
candidate target IPv4. It writes a recoverable snapshot of the *observable*
state and a CAS digest with a timestamp.

It NEVER: uses the IONOS API key or any stored credential, authenticates as the
owner, changes a DNS record, or hands off to an executor. The authenticated
provider-side zone binding is out of scope for a public probe and is reported as
owner-scope, not as a passed check.

Statuses: READY (observed good) · BLOCKED (observed not-ready) ·
UNKNOWN (not determinable, e.g. no egress) · FAILED (probe raised).
Exit code is always 0; consumers read the JSON `rollup`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import socket
import ssl
import sys
import time
import urllib.request

READY, BLOCKED, UNKNOWN, FAILED = "READY", "BLOCKED", "UNKNOWN", "FAILED"
DEFAULT_HOST = "raumzeitterminal.de"


# ---------- observation (network, read-only) ----------

def observe(host, target_ipv4, expect_bytes, timeout):
    obs = {"host": host, "observed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    # DNS A / AAAA via getaddrinfo (no record mutation; resolution only).
    try:
        a, aaaa = set(), set()
        for fam, _t, _p, _c, sa in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP):
            (a if fam == socket.AF_INET else aaaa if fam == socket.AF_INET6 else set()).add(sa[0])
        obs["dns"] = {"a": sorted(a), "aaaa": sorted(aaaa)}
    except Exception as e:  # noqa: BLE001
        obs["dns"] = {"error": f"{type(e).__name__}: {e}"}
    # Public TLS handshake with SNI + hostname/validity verification.
    obs["tls_public"] = _tls_probe(host, host, timeout)
    # Public HTTPS GET.
    obs["http_public"] = _http_probe(f"https://{host}/", timeout, expect_bytes)
    # Optional direct origin check against a candidate IPv4 (still SNI=host).
    if target_ipv4:
        obs["origin_direct"] = _tls_probe(target_ipv4, host, timeout)
    # Vantage integrity: a re-signing egress proxy (e.g. this agent sandbox,
    # issuer "Anthropic", HTTPS_PROXY set) makes external TLS/HTTP observations
    # untrustworthy. Detect it so the preflight never reports a false READY.
    issuers = [t.get("issuer") for t in (obs.get("tls_public"), obs.get("origin_direct"))
               if isinstance(t, dict)]
    obs["proxy_intercepted"] = _proxy_intercepted(issuers)
    obs["vantage"] = "proxied_untrusted" if obs["proxy_intercepted"] else "direct"
    return obs


# Issuer organisation substrings that indicate a private / enterprise / MITM CA
# rather than a public web CA. Not exhaustive by design (see path integrity).
_PRIVATE_CA_MARKERS = ("anthropic", "mitm", "proxy", "internal", "corp ", "enterprise", "qik")


def _proxy_intercepted(issuers):
    if os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy"):
        return True
    if os.path.exists(os.path.expanduser("~/.ccr/ca-bundle.crt")):
        return True
    return any(iss and any(m in str(iss).lower() for m in _PRIVATE_CA_MARKERS) for iss in issuers)


# External predicates whose truth depends on an unmediated TLS/HTTP path.
_EXTERNAL_PREDICATES = ("tls_public", "origin_direct", "http_public", "content_binding")


def path_integrity_state(obs):
    """Statement-relative observation-path integrity for external TLS/HTTP claims.

    INTERCEPTED: a re-signing proxy / private CA is detected on the path.
    UNVERIFIED:  no interception marker found, but the vantage was NOT attested
                 as unmediated -- absence of a marker is not proof of a direct
                 path, so external-TLS claims remain unqualified.
    ESTABLISHED: the operator attested an un-proxied vantage AND no interception
                 marker was detected; external-TLS claims may be admitted.
    """
    if obs.get("proxy_intercepted"):
        return "INTERCEPTED"
    if not obs.get("vantage_attested"):
        return "UNVERIFIED"
    return "ESTABLISHED"


def _tls_probe(connect_host, sni, timeout):
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((connect_host, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=sni) as tls:
                cert = tls.getpeercert()
        return {"ok": True, "not_after": cert.get("notAfter"), "subject": _cn(cert), "issuer": _issuer(cert)}
    except ssl.SSLCertVerificationError as e:
        return {"ok": False, "class": "TLS_CERT_INVALID", "error": str(e)}
    except ssl.SSLError as e:
        return {"ok": False, "class": "TLS_HANDSHAKE_FAILED", "error": str(e)}
    except (socket.timeout, TimeoutError) as e:
        return {"ok": None, "class": "TIMEOUT", "error": str(e)}
    except OSError as e:
        return {"ok": None, "class": "NETWORK_UNREACHABLE", "error": f"{type(e).__name__}: {e}"}


def _cn(cert):
    for rdn in cert.get("subject", ()):  # ((('commonName','x'),),)
        for k, v in rdn:
            if k == "commonName":
                return v
    return None


def _issuer(cert):
    found = {}
    for rdn in cert.get("issuer", ()):
        for k, v in rdn:
            found[k] = v
    return found.get("organizationName") or found.get("commonName")


def _http_probe(url, timeout, expect_bytes):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "qikvrt-golive-preflight/1"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (https only)
            body = resp.read(2_000_000)
            out = {"status": resp.status, "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "class": "HTTP_ERROR"}
    except urllib.error.URLError as e:
        return {"status": None, "class": "NETWORK_OR_TLS", "error": str(e.reason)}
    except Exception as e:  # noqa: BLE001
        return {"status": None, "class": "PROBE_FAILED", "error": f"{type(e).__name__}: {e}"}
    if expect_bytes is not None:
        out["content_matches"] = (out["sha256"] == hashlib.sha256(expect_bytes).hexdigest())
    return out


# ---------- classification (pure, testable) ----------

def _chk(cid, status, reason, detail, critical):
    return {"id": cid, "status": status, "reason_code": reason, "detail": detail, "critical": critical}


def classify(obs):
    checks = []

    dns = obs.get("dns", {})
    if "error" in dns:
        checks.append(_chk("dns_resolution", UNKNOWN, "DNS_UNRESOLVED",
                           f"A/AAAA not resolvable from here: {dns['error']}", True))
    elif dns.get("a") or dns.get("aaaa"):
        checks.append(_chk("dns_resolution", READY, "DNS_RESOLVES",
                           f"A={dns.get('a')} AAAA={dns.get('aaaa')}", True))
    else:
        checks.append(_chk("dns_resolution", BLOCKED, "DNS_NO_RECORDS", "No A/AAAA records.", True))

    checks.append(_tls_check("tls_public", obs.get("tls_public", {})))

    http = obs.get("http_public", {})
    st = http.get("status")
    if st is None:
        checks.append(_chk("http_public", UNKNOWN, http.get("class", "NETWORK_OR_TLS"),
                           f"No HTTP response: {http.get('error', 'n/a')}", True))
    elif 200 <= st < 300:
        checks.append(_chk("http_public", READY, "HTTP_OK", f"HTTP {st}.", True))
    else:
        cls = "HTTP_525_ORIGIN_TLS" if st == 525 else "HTTP_NOT_OK"
        checks.append(_chk("http_public", BLOCKED, cls, f"HTTP {st}.", True))

    if "content_matches" in http:
        ok = http["content_matches"]
        checks.append(_chk("content_binding", READY if ok else BLOCKED,
                           "CONTENT_MATCHES_ARTIFACT" if ok else "CONTENT_MISMATCH",
                           f"served sha256={http.get('sha256')}", True))
    else:
        checks.append(_chk("content_binding", UNKNOWN, "CONTENT_NOT_FETCHED",
                           "No body to bind against the repository artifact.", True))

    if "origin_direct" in obs:
        checks.append(_tls_check("origin_direct", obs["origin_direct"]))

    # Observation-path integrity (Admissible(e,p) => PathIntegrity(e,p)):
    # an external-TLS/HTTP claim is admissible only if its path is adequate for
    # THAT claim. Absence of a proxy marker is not proof of a direct path.
    state = path_integrity_state(obs)
    for c in checks:
        if c["id"] in _EXTERNAL_PREDICATES:
            c["path_integrity"] = state
            if state != "ESTABLISHED" and c["status"] in (READY, BLOCKED):
                c["status"] = UNKNOWN
                if state == "INTERCEPTED":
                    c["reason_code"] = "PROXY_INTERCEPTION"
                    c["detail"] = ("Egress intercepted by a re-signing proxy (HTTPS_PROXY / private CA / "
                                   "~/.ccr bundle); external TLS/HTTP state is not observable truthfully here.")
                else:
                    c["reason_code"] = "OBSERVATION_PATH_UNVERIFIED"
                    c["detail"] = ("Vantage not attested as un-proxied; absence of a proxy marker is not "
                                   "proof of a direct path. Re-run with --attest-unproxied-vantage from a "
                                   "host whose egress is known to be unmediated.")

    # Authenticated provider-side zone binding is not publicly observable.
    checks.append(_chk("provider_binding", UNKNOWN, "PROVIDER_BINDING_OWNER_SCOPE",
                       "Authenticated IONOS provider binding is not verifiable by a public read-only probe; "
                       "it is the owner's credentialed readback, out of scope here.", False))

    critical_not_ready = [c for c in checks if c["critical"] and c["status"] in (BLOCKED, UNKNOWN)]
    any_failed = [c for c in checks if c["status"] == FAILED]
    if any_failed:
        verdict = FAILED
    elif critical_not_ready:
        verdict = BLOCKED if any(c["status"] == BLOCKED for c in critical_not_ready) else UNKNOWN
    else:
        verdict = READY
    rollup = {
        "public_serving_ready": verdict == READY,
        "verdict": verdict,
        "not_ready": [c["id"] for c in critical_not_ready],
        "handover": {"READY": "awaiting human-authorized production commit (preflight performs none)",
                     "BLOCKED": "persistent cause handling", "UNKNOWN": "evidence gathering",
                     "FAILED": "causal recovery"}[verdict],
        "mutates_dns": False,
        "observation_vantage": obs.get("vantage", "direct"),
        "path_integrity": state,
        "note": "Read-only. READY means publicly observable serving is good; it never triggers a commit.",
    }
    return {"schema": "qikvrt_golive_preflight_v1", "observed_at": obs.get("observed_at"),
            "checks": checks, "rollup": rollup}


def _tls_check(cid, t):
    ok = t.get("ok")
    if ok is True:
        return _chk(cid, READY, "TLS_VALID", f"cert subject={t.get('subject')} notAfter={t.get('not_after')}", True)
    if ok is False:
        return _chk(cid, BLOCKED, t.get("class", "TLS_INVALID"), t.get("error", ""), True)
    return _chk(cid, UNKNOWN, t.get("class", "TLS_UNDETERMINED"), t.get("error", ""), True)


def cas_digest(result):
    payload = json.dumps(result["checks"], sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


# ---------- cli ----------

def main(argv):
    ap = argparse.ArgumentParser(description="QIK-VRT go-live preflight (read-only).")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--target-ipv4", default="")
    ap.add_argument("--expect-file", default="docs/index.html",
                    help="repository artifact the served root must match")
    ap.add_argument("--snapshot-out", default="", help="write recoverable observable-state snapshot JSON here")
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--attest-unproxied-vantage", action="store_true",
                    help="operator asserts this run's egress is unmediated; still refused if a "
                         "proxy/private-CA marker is detected. Required before external-TLS claims READY.")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv[1:])

    expect_bytes = None
    try:
        with open(args.expect_file, "rb") as fh:
            expect_bytes = fh.read()
    except OSError:
        pass

    obs = observe(args.host, args.target_ipv4 or None, expect_bytes, args.timeout)
    obs["vantage_attested"] = bool(args.attest_unproxied_vantage)
    result = classify(obs)
    result["observer"] = {
        "host_probed": args.host,
        "vantage_attested_unproxied": obs["vantage_attested"],
        "https_proxy_env_present": bool(os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")),
        "ccr_ca_bundle_present": os.path.exists(os.path.expanduser("~/.ccr/ca-bundle.crt")),
        "observed_issuers": [t.get("issuer") for t in (obs.get("tls_public"), obs.get("origin_direct"))
                             if isinstance(t, dict)],
        "proxy_intercepted": bool(obs.get("proxy_intercepted")),
    }
    result["cas_digest"] = cas_digest(result)
    result["evidence_valid_until"] = time.strftime(
        "%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 900))  # 15 min temporal validity

    if args.snapshot_out:
        snap = {"schema": "qikvrt_golive_observable_snapshot_v1", "observed_at": obs.get("observed_at"),
                "host": args.host, "observation": obs, "cas_digest": result["cas_digest"],
                "note": "Observable-state snapshot only; full authoritative zone capture is the owner's "
                        "credentialed provider readback and is not performed here."}
        with open(args.snapshot_out, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, indent=2, sort_keys=True)

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    for c in result["checks"]:
        print(f"  [{c['status']:7}] {c['id']:18} {c['reason_code']}")
        if c["detail"]:
            print(f"            {c['detail']}")
    r = result["rollup"]
    print(f"\nverdict = {r['verdict']} · public_serving_ready = {r['public_serving_ready']} · mutates_dns = {r['mutates_dns']}")
    if r["not_ready"]:
        print("not ready: " + ", ".join(r["not_ready"]))
    print(f"handover: {r['handover']}")
    print(f"cas_digest: {result['cas_digest']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
