#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT repository-native backlog executor (read-only).

The repository fetches its next backlog item by itself: after one item is
processed, the executor asks again and processes the next, until no item is
executable by this vantage. The handlers run inside the virtual Mega ST
(tools/qikvrt_megast_executor.py), activated on a GitHub-hosted runner. That
vantage has capabilities a proxied assistant session lacks: an un-proxied
network, an independent GitHub client and the MC68000 machine itself.

Invariants (docs/QIKVRT_AUTONOMY_LOOP.md):
- Only items with authorization=granted, gate=none, a capability this runner
  has, and an allowlisted ``runner_handler`` are executed. Handlers are code in
  this file; the backlog JSON names a handler, it never supplies commands.
- Every handler is read-only and runs without any repository write right.
  Receipts, epoch and lease are kept in one fenced state ref, written only by
  the claim and release jobs, which run no handler.
- A receipt is bound to the item's canonical digest; editing the item voids
  its receipt. Only state DONE completes an item; ATTEMPTED never does.
- human_production gates and owner decisions are surfaced, never executed.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import hashlib
import http.client
import importlib.util
import itertools
import json
import os
import re
import pathlib
import socket
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from typing import Any, Callable, Mapping, Sequence

def _load_verify_sig():
    """Lazily load the Ed25519 verifier ONLY where a signature is actually
    checked, so this module (and every minimal node that copies it) loads even
    without qikvrt_crypto_core or the cryptography package. Absent -> None, and
    the caller fails closed (HOLD)."""
    try:
        from qikvrt_crypto_core import verify_sig
    except Exception:  # pragma: no cover - minimal node without the signature library
        src = str(pathlib.Path(__file__).resolve().parents[1] / "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        try:
            from qikvrt_crypto_core import verify_sig
        except Exception:
            return None
    return verify_sig


def attest_signing_payload(binding: Mapping[str, Any]) -> bytes:
    """Canonical bytes an issuer signs / a verifier checks. Deterministic JSON
    (sorted keys, no insignificant whitespace), identical to the shared canon but
    needing no signature library, so building the payload never fails at import."""
    payload = {field: (sorted(binding[field]) if field == "addresses" else binding[field])
               for field in _ATTEST_SIGNED_FIELDS}
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("qikvrt_next_backlog_item", ROOT / "tools" / "qikvrt_next_backlog_item.py")
selector = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(selector)
_spec = importlib.util.spec_from_file_location(
    "qikvrt_source_candidate", pathlib.Path(__file__).resolve().parent / "qikvrt_source_candidate.py")
candidate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(candidate)

RUNNER_CAPABILITIES = frozenset({"needs_unproxied_vantage", "needs_cross_client_tool", "needs_megast"})
RECEIPT_SCHEMA = "qikvrt_backlog_receipt_v1"
CARRY_SCHEMA = "qikvrt_backlog_receipts_v1"
ARTIFACT_NAME = "qikvrt-backlog-receipts"
MAX_ITEMS_PER_RUN = 10


def item_digest(item: Mapping[str, Any]) -> str:
    canonical = {k: v for k, v in item.items() if k != "status"}
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def valid_done(items: Sequence[Mapping[str, Any]], receipts: Sequence[Mapping[str, Any]]) -> set[str]:
    digests = {it["id"]: item_digest(it) for it in items}
    return {r["item_id"] for r in receipts
            if r.get("schema") == RECEIPT_SCHEMA and r.get("state") == "DONE"
            and digests.get(r.get("item_id")) == r.get("item_digest")}


def overlay(items: Sequence[Mapping[str, Any]], receipts: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    done = valid_done(items, receipts)
    return [dict(it, status="done") if it["id"] in done else dict(it) for it in items]


def runner_executable(item: Mapping[str, Any]) -> bool:
    return (item.get("authorization") == "granted" and item.get("gate", "none") == "none"
            and item.get("capability") in RUNNER_CAPABILITIES
            and item.get("runner_handler") in HANDLERS)


def next_item(items: Sequence[Mapping[str, Any]], receipts: Sequence[Mapping[str, Any]],
              skip: set[str]) -> dict[str, Any] | None:
    view = overlay(items, receipts)
    index = selector._by_id(view)
    ready = [it for it in view if it["id"] not in skip and selector.is_actionable(it, index)
             and runner_executable(it)]
    # Progress invariant (Owner 27.12.2026): a blocked obligation never holds the others back.
    # An item whose last receipt for its current digest is ATTEMPTED goes behind every item not yet
    # tried; it is still retried in the same run once the others had their turn, never dropped.
    attempted = {r["item_id"] for r in receipts
                 if r.get("state") == "ATTEMPTED" and r.get("item_digest") == item_digest(
                     next((x for x in items if x["id"] == r.get("item_id")), {}))}
    return min(ready, key=lambda it: (it["id"] in attempted, selector._rank(it))) if ready else None


# ---------------------------------------------------------------- handlers

def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _https_probe(host: str, path: str = "/", timeout: float = 20.0) -> dict[str, Any]:
    out: dict[str, Any] = {"host": host}
    try:
        out["addresses"] = sorted({a[4][0] for a in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)})
    except OSError as exc:
        out["dns_error"] = f"{type(exc).__name__}: {exc}"
        return out
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((host, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=host) as tls:
                cert = tls.getpeercert()
                out["edge_tls"] = {"version": tls.version(),
                                   "issuer": dict(x[0] for x in cert.get("issuer", ())).get("organizationName"),
                                   "not_after": cert.get("notAfter")}
    except (OSError, ssl.SSLError) as exc:
        out["edge_tls_error"] = f"{type(exc).__name__}: {exc}"
    request = urllib.request.Request(f"https://{host}{path}", method="GET",
                                     headers={"User-Agent": "qikvrt-backlog-executor"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, headers = response.status, response.headers
    except urllib.error.HTTPError as exc:
        status, headers = exc.code, exc.headers
    except (OSError, http.client.HTTPException) as exc:
        out["http_error"] = f"{type(exc).__name__}: {exc}"
        return out
    out["http_status"] = status
    out["server"] = headers.get("server")
    out["cf_ray"] = headers.get("cf-ray")
    return out


def _origin_direct(host: str, timeout: float = 20.0) -> dict[str, Any]:
    """Direct origin TLS to EACH resolved address with SNI and hostname
    verification. Unlike a connection to the public name (which can test only a
    fronting proxy's TLS termination), this confirms that the origin host itself
    serves a valid, hostname-matching certificate for the name -- the machine
    check that an O2 fix actually took. Read-only."""
    out: dict[str, Any] = {"host": host, "results": []}
    try:
        out["addresses"] = sorted({a[4][0] for a in socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)})
    except OSError as exc:
        out["dns_error"] = f"{type(exc).__name__}: {exc}"
        out["all_valid"] = False
        return out
    for ip in out["addresses"]:
        entry: dict[str, Any] = {"address": ip}
        try:
            verify = ssl.create_default_context()  # check_hostname + CA verification against `host`
            with socket.create_connection((ip, 443), timeout=timeout) as raw:
                with verify.wrap_socket(raw, server_hostname=host) as tls:
                    cert = tls.getpeercert()
                    entry.update(valid=True, tls=tls.version(),
                                 issuer=dict(x[0] for x in cert.get("issuer", ())).get("organizationName"),
                                 not_after=cert.get("notAfter"))
        except (OSError, ssl.SSLError) as exc:
            entry.update(valid=False, error=f"{type(exc).__name__}: {exc}"[:200])
        out["results"].append(entry)
    out["all_valid"] = bool(out["results"]) and all(r.get("valid") for r in out["results"])
    return out


_ATTEST_SIGNED_FIELDS = ("issuer", "key_id", "resource", "addresses", "host", "obligation",
                         "not_before", "not_after")


def _parse_iso(value: Any) -> datetime.datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=datetime.timezone.utc)


def verify_origin_binding(binding: Any, origin_direct: Sequence[Mapping[str, Any]], host: str,
                          obligation: Any, trusted: Any, now: datetime.datetime | None = None
                          ) -> tuple[bool, str]:
    """Verify a provider origin-binding attestation (resolved IP <-> IONOS
    resource). The attestation is PRODUCED by a credentialed provider step
    performed OUTSIDE this read-only handler; here it is only CONSUMED and never
    trusted merely because it exists. Every gate fails closed, so a verifier
    without a reachable trust root (producer) is not a closed causal chain.
    Returns (bound, reason)."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    if not isinstance(binding, Mapping):
        return False, "ATTEST_ABSENT_OR_MALFORMED"
    if binding.get("verified") is not True:
        return False, "ATTEST_NOT_ASSERTED_VERIFIED"
    if any(binding.get(field) in (None, "", []) for field in _ATTEST_SIGNED_FIELDS) or "signature" not in binding:
        return False, "ATTEST_FIELDS_MISSING"
    not_before, not_after = _parse_iso(binding.get("not_before")), _parse_iso(binding.get("not_after"))
    if not_before is None or not_after is None or not (not_before <= now <= not_after):
        return False, "ATTEST_EXPIRED_OR_NOT_YET_VALID"
    if binding.get("host") != host or str(binding.get("obligation")) != str(obligation):
        return False, "ATTEST_CAUSAL_BINDING_MISMATCH"  # not bound to this host/obligation
    attested = {a for a in (binding.get("addresses") or []) if isinstance(a, str)}
    resolved = {a for o in origin_direct for a in (o.get("addresses") or []) if isinstance(a, str)}
    if not resolved or not (resolved <= attested):
        return False, "ATTEST_ADDRESS_COVERAGE_INCOMPLETE"
    pub_hex = (trusted or {}).get(binding.get("key_id")) if isinstance(trusted, Mapping) else None
    if not pub_hex:
        return False, "ATTEST_ISSUER_UNTRUSTED_OR_NO_TRUST_ROOT"  # no reachable producer/trust root
    # Ed25519 (asymmetric): the trust store holds only the issuer's PUBLIC key,
    # so a verifier cannot mint attestations -- producer and verifier are
    # cryptographically separated (unlike a symmetric MAC). The verifier is
    # loaded lazily here; if the signature library is unavailable the attest
    # cannot be checked, so we fail closed rather than trust it.
    verify_sig = _load_verify_sig()
    if verify_sig is None:
        return False, "ATTEST_VERIFIER_UNAVAILABLE"
    if not verify_sig(str(pub_hex), attest_signing_payload(binding), str(binding.get("signature"))):
        return False, "ATTEST_SIGNATURE_INVALID"
    return True, "ORIGIN_BINDING_VERIFIED"


def _origin_binding_confirms(binding: Any, origin_direct: Sequence[Mapping[str, Any]]) -> bool:
    """Back-compatible boolean form with no trust root supplied: always fails
    closed on issuer verification (kept for callers that have no attestation)."""
    return verify_origin_binding(binding, origin_direct, binding.get("host") if isinstance(binding, Mapping) else None,
                                 binding.get("obligation") if isinstance(binding, Mapping) else None, None)[0]


def _public_json(url: str, timeout: float = 20.0) -> dict[str, Any]:
    """One anonymous GET with certificate and host name verification; a redirect is not followed."""
    request = urllib.request.Request(url, headers={"User-Agent": "qikvrt-public-readback", "Accept": "application/json"})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=timeout) as reply:
            return {"status": reply.status, "body": json.loads(reply.read(1_000_000))}
    except urllib.error.HTTPError as exc:
        return {"status": exc.code}
    except ValueError:
        return {"status": 200}
    except (OSError, http.client.HTTPException) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"[:200]}


def handle_public_service_readback(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Does every declared name serve exactly the decided package to anybody, over valid HTTPS?

    The terminal names its own package, so this proves which service answers under the name. It does not
    prove on which machine it runs: `host_identity_proof` stays false (R3.4)."""
    a = item.get("runner_args") or {}
    read: Callable[[str], dict[str, Any]] = ctx.get("public_json", _public_json)
    seen, causes = {}, set()
    for host in a["hosts"]:
        reply = read(f"https://{host}/api/terminal")
        body = reply.get("body") if isinstance(reply.get("body"), Mapping) else {}
        subject = body.get("subject") if isinstance(body.get("subject"), Mapping) else {}
        seen[host] = {"status": reply.get("status"), "error": reply.get("error"), "state": body.get("state"),
                      "manifest_sha256": body.get("manifest_sha256"), "source_head": subject.get("head")}
        causes.add("NO_VALID_HTTPS_ANSWER" if "error" in reply else
                   "ANOTHER_SERVICE_ANSWERS" if body.get("schema") != "qikvrt-self-host-terminal/v1" else
                   "ANOTHER_PACKAGE_IS_SERVED" if (body.get("manifest_sha256"), subject.get("head")) != (a["manifest_sha256"], a["source_head"])
                   else "TERMINAL_NOT_READY" if body.get("state") != "NATIVE_TEMDD_READY" else "PUBLIC_DOMAIN_SERVES_THE_DECIDED_PACKAGE")
    good = causes == {"PUBLIC_DOMAIN_SERVES_THE_DECIDED_PACKAGE"}
    return {"state": "DONE" if good else "ATTEMPTED",
            "cause": causes.pop() if len(causes) == 1 else "NAMES_ANSWER_DIFFERENTLY",
            "findings": {"hosts": seen, "host_identity_proof": False}}


def _http_probe(host: str, timeout: float = 20.0) -> dict[str, Any]:
    """Plain-HTTP read on port 80: does the host serve the name at all?"""
    request = urllib.request.Request(f"http://{host}/", method="HEAD", headers={"User-Agent": "qikvrt-backlog-executor"})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=timeout) as response:
            status, headers = response.status, response.headers
    except urllib.error.HTTPError as exc:
        status, headers = exc.code, exc.headers
    except (OSError, http.client.HTTPException) as exc:
        return {"host": host, "http80_error": f"{type(exc).__name__}: {exc}"[:200]}
    return {"host": host, "http80_status": status, "server": headers.get("server"), "location": headers.get("location")}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _dig(name: str, rtype: str) -> list[str] | None:
    try:
        done = subprocess.run(["dig", "+short", name, rtype], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    return sorted(line.strip() for line in done.stdout.splitlines() if line.strip()) if done.returncode == 0 else None


def classify_origin(probes: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
    """(state, cause) from un-proxied edge observations; DONE only if localized."""
    statuses = {p.get("http_status") for p in probes if "http_status" in p}
    cloudflare = any((p.get("server") or "").lower() == "cloudflare" for p in probes)
    if statuses and statuses <= {200, 301, 302, 304}:
        return "DONE", "NO_FAULT_ORIGIN_SERVES"
    if 525 in statuses and cloudflare:
        return "DONE", "CLOUDFLARE_EDGE_TO_ORIGIN_TLS_HANDSHAKE_FAILED"
    if 526 in statuses and cloudflare:
        return "DONE", "CLOUDFLARE_EDGE_REJECTS_ORIGIN_CERTIFICATE"
    if statuses & {521, 522, 523} and cloudflare:
        return "DONE", "CLOUDFLARE_EDGE_CANNOT_REACH_ORIGIN"
    if 530 in statuses and cloudflare:
        return "DONE", "CLOUDFLARE_ORIGIN_DNS_ERROR"
    if any("dns_error" in p for p in probes) and not statuses:
        return "DONE", "PUBLIC_DNS_DOES_NOT_RESOLVE"
    # Direct origin (no CDN edge): the host itself refuses the TLS handshake
    # for the requested name with a TLS alert -- no certificate/SNI binding.
    alerts = ("TLSV1_ALERT_INTERNAL_ERROR", "SSLV3_ALERT_HANDSHAKE_FAILURE", "TLSV1_UNRECOGNIZED_NAME",
              "TLSV1_ALERT_UNRECOGNIZED_NAME")
    if (not statuses and probes and all(p.get("addresses") for p in probes)
            and all(any(a in (p.get("edge_tls_error") or "") for a in alerts) for p in probes)):
        return "DONE", "ORIGIN_HOST_REJECTS_TLS_FOR_HOSTNAME"
    if (not statuses and probes and all(p.get("addresses") for p in probes)
            and all("CERTIFICATE_VERIFY_FAILED" in (p.get("edge_tls_error") or "") for p in probes)):
        return "DONE", "ORIGIN_HOST_PRESENTS_UNTRUSTED_CERTIFICATE"
    return "ATTEMPTED", "NOT_LOCALIZED"


def handle_origin_tls_diagnosis(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    hosts = list((item.get("runner_args") or {}).get("hosts") or [])
    if not hosts:
        return {"state": "ATTEMPTED", "cause": "NO_HOSTS_DECLARED", "findings": {}}
    probe: Callable[[str], dict[str, Any]] = ctx.get("probe", _https_probe)
    dig: Callable[[str, str], list[str] | None] = ctx.get("dig", _dig)
    direct: Callable[[str], dict[str, Any]] = ctx.get("origin_direct", _origin_direct)
    probes = [probe(h) for h in hosts]
    origin_direct = [direct(h) for h in hosts]
    dns = {h: {t: dig(h, t) for t in ("A", "AAAA", "CNAME")} for h in hosts}
    zone = ".".join(hosts[0].split(".")[-2:])
    dns["_zone_ns"] = {zone: dig(zone, "NS")}
    plain: Callable[[str], dict[str, Any]] = ctx.get("http_probe", _http_probe)
    http80 = [plain(h) for h in hosts]
    state, cause = classify_origin(probes)
    # A publicly resolved address serving a valid, hostname-matching certificate
    # proves only that THIS endpoint serves the name -- not that it is the
    # genuine origin VPS rather than a proxy or load balancer in front of it.
    # Origin IDENTITY requires a provider-side binding (resolved IP <-> IONOS
    # resource) that only a credentialed provider step can attest. This
    # read-only handler consumes such an attestation when one is supplied, but
    # never performs that credentialed step itself, so cert validity alone is
    # reported as UNBOUND and never as an O2 completion proof.
    endpoint_valid = bool(origin_direct) and all(o.get("all_valid") for o in origin_direct)
    binding = ctx.get("origin_binding")
    bound, reason = (verify_origin_binding(binding, origin_direct, hosts[0], item.get("id"),
                                           ctx.get("origin_trust"), ctx.get("now"))
                     if endpoint_valid else (False, "ENDPOINT_CERT_NOT_VALID"))
    if endpoint_valid:
        state, cause = (("DONE", "ORIGIN_DIRECT_TLS_VALID_AND_BOUND") if bound
                        else ("ATTEMPTED", "ENDPOINT_HOSTNAME_CERT_VALID_ORIGIN_UNBOUND"))
    if (item.get("runner_args") or {}).get("observe") and not (state == "DONE" and bound):
        # observation of reachability: a finished diagnosis is not a reachable,
        # bound origin; the obligation stays open and is tried again on a later event
        state = "ATTEMPTED"
    return {"state": state, "cause": cause,
            "findings": {"probes": probes, "origin_direct": origin_direct,
                         "origin_binding": binding, "origin_identity_bound": bound,
                         "origin_binding_reason": reason, "http80": http80, "dns": dns}}


def _gh_json(path: str) -> Any:
    done = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=60, check=False)
    if done.returncode != 0:
        raise RuntimeError(f"gh api {path}: {done.stderr.strip()[:200]}")
    return json.loads(done.stdout)


def handle_independent_github_readback(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    repo = ctx["repository"]
    api: Callable[[str], Any] = ctx.get("api", _gh_json)
    numbers = [int(n) for n in (item.get("runner_args") or {}).get("pull_requests") or []]
    if not numbers:
        return {"state": "ATTEMPTED", "cause": "NO_PULL_REQUESTS_DECLARED", "findings": {}}
    results, ok = [], True
    for n in numbers:
        pr = api(f"repos/{repo}/pulls/{n}")
        head, merge = pr["head"]["sha"], pr.get("merge_commit_sha")
        entry = {"pull_request": n, "merged": pr.get("merged") is True, "head": head, "merge_commit": merge}
        if entry["merged"] and merge:
            mc, hc = api(f"repos/{repo}/git/commits/{merge}"), api(f"repos/{repo}/git/commits/{head}")
            entry.update(merge_tree=mc["tree"]["sha"], head_tree=hc["tree"]["sha"],
                         head_is_parent=head in [p["sha"] for p in mc.get("parents", [])])
            entry["verified"] = entry["merge_tree"] == entry["head_tree"] and entry["head_is_parent"]
        else:
            entry["verified"] = False
        ok = ok and entry["verified"]
        results.append(entry)
    return {"state": "DONE" if ok else "ATTEMPTED",
            "cause": "ALL_MERGES_INDEPENDENTLY_VERIFIED" if ok else "MERGE_READBACK_MISMATCH",
            "findings": {"client": "github-actions-runner/GITHUB_TOKEN", "pull_requests": results}}


def handle_m68k_program_conformance(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Run the repository's own MC68000 programs on the machine that is present.

    Inside the Mega ST that is MC68000 code under qemu-m68k; the verifier runs the
    same sources natively. DONE here means "ran"; equality is decided there.
    """
    from tools import qikvrt_megast_executor as megast
    compiler = list(ctx.get("compiler", ["m68k-linux-gnu-gcc", "-m68000", "-static"]))
    runner = list(ctx.get("runner", ["qemu-m68k"]))
    root = pathlib.Path(ctx.get("root", ROOT))
    with tempfile.TemporaryDirectory() as folder:
        probe = megast.build(root / megast.PROBE, pathlib.Path(folder) / "probe", compiler)
        ran = subprocess.run([*runner, str(probe)], capture_output=True, text=True, timeout=60)
        kernel = megast.build(root / megast.KERNEL, pathlib.Path(folder) / "admission", compiler)
        table = []
        for bits in itertools.product((0, 1), repeat=6):
            for fence in ((1, 1), (1, 2), (0, 0)):
                decision = megast.decide([*runner, str(kernel)], [*bits, *fence])
                table.append([*bits, *fence, decision["D0"], decision["D4"]])
    lines = ran.stdout.splitlines()
    return {"state": "DONE" if ran.returncode == 0 else "ATTEMPTED",
            "cause": "MC68000_PROGRAMS_EXECUTED" if ran.returncode == 0 else "PROBE_EXIT_NONZERO",
            "findings": {"arch": lines[0] if lines else None, "contract": lines[1:], "decisions": len(table),
                         "decision_table_sha256": hashlib.sha256(json.dumps(table).encode()).hexdigest()}}


def _http_json(path: str, token: bool) -> tuple[int, Any]:
    """GitHub REST read returning (status, body); never raises on HTTP status."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "qikvrt-node-readback"}
    if token and os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    request = urllib.request.Request("https://api.github.com/" + path, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            return reply.status, json.load(reply)
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        return 0, {"error": f"{type(exc).__name__}: {exc}"[:200]}


def failed_nodes(root: pathlib.Path) -> dict[str, dict[str, Any]]:
    """Roles the normative policy records as failed, with their evidence (Owner rule of 16.10.2026).

    A node counts as failed only with node_status FAILED and non-empty failure_evidence; a bare
    mark without evidence retires nothing, so the node stays registered and is still read.
    """
    policy = json.loads((root / "policy" / "CANONICAL_UPSTREAM_REMOTE_V1.json").read_text(encoding="utf-8"))
    failed = {}
    for key, role in (("canonical_upstream", "AUTHORITY"), ("mirror", "MIRROR")):
        entry = policy.get(key) or {}
        evidence = entry.get("failure_evidence")
        if entry.get("node_status") == "FAILED" and isinstance(evidence, list) and evidence:
            failed[str(entry.get("role") or role)] = {"repository": entry.get("repository"),
                                                      "since": entry.get("failed_since"), "evidence": evidence}
    return failed


def registered_nodes(root: pathlib.Path) -> dict[str, str]:
    """Dynamic node discovery from the normative role policy (role -> owner/name), without failed nodes."""
    spec = importlib.util.spec_from_file_location("qikvrt_workflow_executor_roles", root / "tools" / "qikvrt_workflow_executor.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    roles = module.load_repository_roles(root)
    failed = failed_nodes(root)
    return {role: repo for role, repo in roles.items() if role not in failed}


def handle_node_readback(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Cross-node HEAD/TREE observation of every registered node (A08.1, part 1).

    A node is identified by (host, owner/name, numeric repository id), never by a
    local checkout directory, so equally named repositories cannot collide. Each
    node is read twice: anonymously and with the vantage's own token, so that
    "absent", "private" and "not granted" stay distinguishable.
    """
    root = pathlib.Path(ctx.get("root", ROOT))
    http_get: Callable[[str, bool], tuple[int, Any]] = ctx.get("http", _http_json)
    nodes = ctx.get("nodes") or registered_nodes(root)
    failed = ctx.get("failed_nodes", {}) if ctx.get("nodes") else failed_nodes(root)
    observed, unreadable = {}, []
    for role, repository in sorted(nodes.items()):
        entry: dict[str, Any] = {"repository": repository, "clients": {}}
        for client, token in (("anonymous", False), ("vantage_token", True)):
            status, meta = http_get(f"repos/{repository}", token)
            view: dict[str, Any] = {"repo_status": status}
            if status == 200 and isinstance(meta, Mapping):
                view.update(id=meta.get("id"), private=meta.get("private"), default_branch=meta.get("default_branch"))
                branch = meta.get("default_branch") or "main"
                ref_status, ref = http_get(f"repos/{repository}/git/ref/heads/{branch}", token)
                view["ref_status"] = ref_status
                head = (ref or {}).get("object", {}).get("sha") if ref_status == 200 else None
                if head:
                    commit_status, commit = http_get(f"repos/{repository}/git/commits/{head}", token)
                    view.update(head=head, tree=(commit or {}).get("tree", {}).get("sha") if commit_status == 200 else None)
            entry["clients"][client] = view
        seen = [v for v in entry["clients"].values() if v.get("head") and v.get("tree")]
        ids = {v.get("id") for v in seen}
        if seen and len(ids) == 1:
            entry.update(identity=["github.com", repository, ids.pop()], head=seen[0]["head"], tree=seen[0]["tree"])
        else:
            statuses = ",".join(f"{c}={v['repo_status']}" for c, v in entry["clients"].items())
            unreadable.append(f"{role}:{statuses}")
        observed[role] = entry
    ok = not unreadable
    return {"state": "DONE" if ok else "ATTEMPTED",
            "cause": "ALL_REGISTERED_NODES_OBSERVED" if ok else "NODE_UNREADABLE " + " ".join(unreadable),
            "findings": {"nodes": observed, "failed_nodes": failed,
                         "identities": sorted(list(e["identity"]) for e in observed.values() if "identity" in e)}}


def handle_firefox_addon_loopback_rehearsal(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """FX0: the add-on of this checkout in the Firefox that is present, against this checkout's own bridge.

    Inside the Mega ST that is the Firefox of the image; the verifier runs the same sources with its own
    Firefox. Loopback only, temporary unsigned load, no credential, external_effects NONE. DONE here means
    "the bridge itself shows one accepted local terminal input"; it replaces neither signature nor sign-in.
    """
    from tools import qikvrt_firefox_addon_rehearsal as rehearsal
    return rehearsal.rehearse(pathlib.Path(ctx.get("root", ROOT)))


def handle_falsification_probe(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only rehearsal obligation (handler taken over from #864).

    A pure function of the pinned commit: the sorted backlog ids, bound by digest.
    Whoever continues an interrupted unit at the same commit must find the same.
    """
    root = pathlib.Path(ctx.get("root", ROOT))
    ids = sorted(str(it.get("id")) for it in selector.load(str(root / "docs" / "QIKVRT_BACKLOG.json")))
    return {"state": "DONE", "cause": "FALSIFICATION_PROBE_OBSERVED",
            "findings": {"item_count": len(ids), "probe_sha256": hashlib.sha256(json.dumps(ids).encode()).hexdigest()}}


def reobserve(item: Mapping[str, Any], receipt: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Observe the same subject again, independently of the executor, and compare."""
    name = item["runner_handler"]
    if name == "m68k_program_conformance":
        ctx = {**ctx, "compiler": ["gcc"], "runner": []}
    try:
        again = HANDLERS[name](item, ctx)
    except Exception as exc:  # an unobservable effect is not a verified effect
        return {"same": False, "error": f"{type(exc).__name__}: {exc}"[:400]}
    keys = {"m68k_program_conformance": ("contract", "decisions", "decision_table_sha256"),
            "firefox_addon_loopback_rehearsal": ("addon", "addon_version", "addon_source_sha256", "prepare", "commit",
                                                 "events", "event_kind", "external_effects"),
            "independent_github_readback": ("pull_requests",),
            "node_readback": ("identities",),
            "public_service_readback": ("hosts",),
            "falsification_probe": ("probe_sha256",),
            "peer_binding_readback": ("holds", "can_execute_in_place"),
            "release_description": ("commit", "tree", "release_id", "notes_blob", "body_sha256"),
            "source_candidate_readback": ("comment", "patch_sha256", "files"),
            "release_readback": ("commit", "tree", "release_id")}.get(name, ())
    if name == "source_candidate_readback" and "arrived" in (receipt.get("findings") or {}):
        keys = (*keys, "arrived")       # the second observation must find the same pull request and the same commits
    same = (again["state"] == receipt["state"] == "DONE" and again["cause"] == receipt["cause"]
            and all(again["findings"].get(k) == receipt["findings"].get(k) is not None for k in keys))
    return {"same": same, "observed": {"state": again["state"], "cause": again["cause"], "findings": again["findings"]}}


def _sni_probe(address: str, host: str, timeout: float = 15.0) -> dict[str, Any]:
    """TLS to one address with SNI `host` and hostname verification, then one plain
    HTTPS GET with Host `host` over that same connection. Read-only."""
    out: dict[str, Any] = {"address": address, "host": host}
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((address, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=host) as tls:
                cert = tls.getpeercert()
                out["tls"] = {"version": tls.version(), "valid_for_host": True,
                              "issuer": dict(x[0] for x in cert.get("issuer", ())).get("organizationName"),
                              "not_after": cert.get("notAfter")}
                tls.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nUser-Agent: qikvrt-backlog-executor\r\n"
                            f"Connection: close\r\n\r\n".encode())
                head = tls.recv(4096).split(b"\r\n\r\n", 1)[0].decode("latin-1", "replace").split("\r\n")
                out["http_status_line"] = head[0][:80]
                out["headers"] = {k.strip().lower(): v.strip()[:120] for k, v in
                                  (line.split(":", 1) for line in head[1:] if ":" in line)
                                  if k.strip().lower() in ("server", "cf-ray", "location", "x-openai-site")}
    except ssl.SSLCertVerificationError as exc:
        out["tls_error"] = f"CERT_INVALID_FOR_HOST: {exc.verify_message}"
    except (OSError, ssl.SSLError) as exc:
        out["tls_error"] = f"{type(exc).__name__}: {exc}"[:200]
    return out


def classify_fault_domain(rows: Sequence[Mapping[str, Any]], current: Sequence[str],
                          expected: Sequence[str]) -> tuple[str, str]:
    """Where TLS for the name fails: at the addresses DNS returns now, at the addresses
    the bound site expects, or both. A measurement, never a mutation admission."""
    ok = {r["address"] for r in rows if (r.get("tls") or {}).get("valid_for_host")}
    cur_ok = bool(current) and all(a in ok for a in current)
    exp_ok = bool(expected) and all(a in ok for a in expected)
    if cur_ok:
        return "DONE", "CURRENT_TARGETS_SERVE_VALID_TLS"
    if exp_ok:
        return "DONE", "FAULT_AT_CURRENT_DNS_TARGETS_EXPECTED_EDGE_SERVES_VALID_TLS"
    if expected and not any(a in ok for a in expected):
        return "DONE", "FAULT_AT_CURRENT_TARGETS_AND_EXPECTED_EDGE"
    return "ATTEMPTED", "FAULT_DOMAIN_UNDETERMINED"


def handle_tls_fault_localization(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    a = item.get("runner_args") or {}
    host, expected = a.get("host"), list(a.get("expected_edge_ipv4") or [])
    if not host:
        return {"state": "ATTEMPTED", "cause": "NO_HOST_DECLARED", "findings": {}}
    dig: Callable[[str, str], list[str] | None] = ctx.get("dig", _dig)
    probe: Callable[[str, str], dict[str, Any]] = ctx.get("sni_probe", _sni_probe)
    current = sorted(set(dig(host, "A") or []))
    rows = [probe(addr, host) for addr in sorted(set(current) | set(expected))]
    state, cause = classify_fault_domain(rows, current, expected)
    return {"state": state, "cause": cause,
            "findings": {"host": host, "current_a": current, "current_aaaa": dig(host, "AAAA"),
                         "expected_edge_ipv4": expected, "probes": rows}}


def _http80_probe(address: str, host: str, timeout: float = 15.0) -> dict[str, Any]:
    """Plain TCP 80 with Host `host`: reachability and the first response line, nothing else."""
    out: dict[str, Any] = {"address": address, "port": 80, "host_header": host, "measured_at": _now()}
    try:
        with socket.create_connection((address, 80), timeout=timeout) as raw:
            raw.sendall(f"GET / HTTP/1.1\r\nHost: {host}\r\nUser-Agent: qikvrt-backlog-executor\r\n"
                        f"Connection: close\r\n\r\n".encode())
            head = raw.recv(4096).split(b"\r\n\r\n", 1)[0].decode("latin-1", "replace").split("\r\n")
            out["http_status_line"] = head[0][:80]
            out["server"] = next((line.split(":", 1)[1].strip()[:80] for line in head[1:]
                                  if line.lower().startswith("server:")), None)
    except OSError as exc:
        out["error"] = f"{type(exc).__name__}: {exc}"[:200]
    return out


def handle_address_probe(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Probe declared addresses directly, independent of DNS: TCP 80 and TLS 443 with SNI.

    Reachability is not host identity: a certificate valid for the name proves which name the
    server presents, not who operates the machine; identity stays with R3.4 (authenticated
    provider readback). DONE means measured, never verified."""
    a = item.get("runner_args") or {}
    host, addresses = a.get("host"), list(a.get("addresses") or [])
    if not host or not addresses:
        return {"state": "ATTEMPTED", "cause": "NO_HOST_OR_ADDRESS_DECLARED", "findings": {}}
    p80: Callable[[str, str], dict[str, Any]] = ctx.get("http80_probe", _http80_probe)
    p443: Callable[[str, str], dict[str, Any]] = ctx.get("sni_probe", _sni_probe)
    rows = [{"address": addr, "port80": p80(addr, host), "port443": p443(addr, host)} for addr in addresses]
    reachable = [r["address"] for r in rows if "error" not in r["port80"] or "tls" in r["port443"]]
    valid = [r["address"] for r in rows if (r["port443"].get("tls") or {}).get("valid_for_host")]
    cause = ("ADDRESS_SERVES_VALID_TLS_FOR_HOST" if valid else
             "ADDRESS_REACHABLE_WITHOUT_VALID_TLS_FOR_HOST" if reachable else "ADDRESS_UNREACHABLE")
    return {"state": "DONE", "cause": cause,
            "findings": {"host": host, "probes": rows, "reachable": reachable, "valid_tls_for_host": valid,
                         "identity_proof": False, "route_proof": False}}


# ---------------------------------------------------------------- recursive binding recovery

REGISTRY_PATH = ROOT / "state" / "autonomy" / "EXECUTION_CAPABILITIES_V1.json"
QUERY_SCHEMA = "qikvrt_capability_query_v1"
REPLY_SCHEMA = "qikvrt_capability_reply_v1"
REPLY_DIR = "capability-replies"
ORDER_RECEIPT_SCHEMA = "qikvrt_order_receipt_v1"
ORDER_RECEIVED = "ORDER_RECEIVED_RESULT_OPEN"
ORDER_DECLINED = "ORDER_DECLINED_BY_HOLDER"
ORDER_FIELDS = ("work_unit", "request_id", "nonce")
EVIDENCE_HEAD_TREE = "head_tree"
_NONCE = re.compile(r"[0-9a-f]{32,64}\Z")
_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_INSTANT = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\Z")     # one form, so that text order is time order


def capability_query(binding: Mapping[str, Any], holder: Mapping[str, Any]) -> dict[str, Any]:
    """The published question to one authorized peer, bound by its own digest.

    It asks whether the peer already holds the binding and can run the operation in
    place. It never asks for the credential: the operation goes to the credentialed
    node, not the credential to another node (Owner 26.12.2026)."""
    body = {"schema": QUERY_SCHEMA, "id": f"Q:{binding['id']}:{holder['node']}",
            "binding": binding["id"], "establishes": binding["establishes"],
            "operation": binding["operation"], "peer": holder["node"], "channel": holder["channel"],
            "reply": {"where": f"a branch under {holder['channel']}/ carrying {REPLY_DIR}/{binding['id']}.json",
                      "schema": REPLY_SCHEMA,
                      "fields": ["schema", "binding", "peer", "query_sha256", "holds", "can_execute_in_place", "evidence"]},
            **({"reply_comment": {"where": f"a fenced json block in a comment on issue #{holder['comment_channel']['issue']}",
                                  "author_user_id": holder["comment_channel"]["user_id"],
                                  "via_app": holder["comment_channel"]["app"]}}
               if holder.get("comment_channel") else {}),
            "forbidden": ["credential values", "copying the binding to another node"]}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    out = dict(body, query_sha256=digest)
    if holder.get("comment_channel"):
        out["comment_channel"] = dict(holder["comment_channel"])
    return out


def operation_requests(items: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Operations the Authority asks of a peer that holds the binding: the peer executes in
    place and answers in the reply schema plus `result`, which carries every named field."""
    out = []
    for it in items:
        a = it.get("runner_args") or {}
        if it.get("runner_handler") != "peer_binding_readback" or not a.get("fields"):
            continue
        if "loop" in a:
            _loop_shape(it)     # never part of the digest: the rule of a standing order is spelled out in its operation
        body = {"schema": "qikvrt_peer_operation_request_v1", "id": it["id"], "binding": a["binding"], "peer": a["peer"],
                "operation": a["operation"], "result_fields": a["fields"],
                "reply": {"schema": REPLY_SCHEMA, "where": f"a fenced json block in a comment on issue #{a['comment_channel']['issue']}",
                          "fields": ["schema", "binding", "peer", "query_sha256", "holds", "can_execute_in_place", "evidence", "result"]},
                "forbidden": ["credential values", "any mutation", "reporting a field that was not read"]}
        # An order (Owner 28.12.2026, 17:49): one work unit, one request, one nonce. They are part of the
        # digest, so an answer to another issue of the same work is an answer to another question.
        if "order" in a:
            order = a["order"]
            if not (isinstance(order, dict) and set(order) == set(ORDER_FIELDS) and order["work_unit"] == it["id"]
                    and all(isinstance(order[k], str) and order[k] for k in ORDER_FIELDS) and _NONCE.fullmatch(order["nonce"])):
                raise ValueError(f"{it['id']}: invalid order")
            body["order"] = dict(order)
            body["reply"]["fields"] = [*body["reply"]["fields"], *ORDER_FIELDS]
            body["reply"]["author"] = {k: a["comment_channel"][k] for k in ("user_id", "app", "app_id") if k in a["comment_channel"]}
            body["forbidden"] = ["credential values", "reporting a field that was not read", "an operation other than the named one"]
        if a.get("evidence") == EVIDENCE_HEAD_TREE:
            body["evidence_binding"] = "head and tree: the commit of main at which the answer holds, and its tree"
            body["reply"]["fields"] = [*body["reply"]["fields"], "head", "tree"]
        # Optional exact result pins are part of the authenticated question, not
        # merely documentation. Old operation digests remain unchanged.
        if "expected_result" in a:
            expected = a["expected_result"]
            if not isinstance(expected, dict) or not expected or any(
                    k not in a["fields"] or v is None for k, v in expected.items()):
                raise ValueError(f"{it['id']}: invalid expected_result")
            body["expected_result"] = expected
        # Optional time bounds, part of the digest as well: from when an answer counts, and which reported
        # instants have to lie after a known one. Orders without them keep their digest.
        if "not_before" in a or "later_than" in a:
            later = a.get("later_than", {})
            if not (_INSTANT.fullmatch(str(a.get("not_before"))) and isinstance(later, dict)
                    and all(k in a["fields"] and _INSTANT.fullmatch(str(v)) for k, v in later.items())):
                raise ValueError(f"{it['id']}: invalid time bounds")
            body.update(not_before=a["not_before"], later_than=later)
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        out.append(dict(body, query_sha256=digest))
    return out


def capability_queries(registry: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One query per (binding, authorized peer with a channel) whose answer is still open."""
    authorized = {n.get("id") for n in registry.get("nodes", []) if isinstance(n, dict) and n.get("authorized") is True}
    out = []
    for b in registry.get("bindings", []):
        if any(h.get("node") == "github-actions-runner" and h.get("state") == "HOLDS" for h in b.get("holders", [])):
            continue    # the executor holds it itself: no peer has to be asked
        for h in b.get("holders", []):
            if h.get("state") == "UNQUERIED" and h.get("channel") and h.get("node") in authorized:
                out.append(capability_query(b, h))
    return sorted(out, key=lambda q: q["id"])


def recovery_item(binding: Mapping[str, Any], holder: Mapping[str, Any]) -> dict[str, Any]:
    """The synthesized readback obligation for one (binding, holder); its digest binds
    every stored answer to the current question."""
    return _recovery_item(capability_query(binding, holder), holder.get("delivery"))


def _recovery_item(q: Mapping[str, Any], delivery: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return {"id": q["id"], "title": f"Antwort von {q['peer']} zur Bindung {q['binding']} lesen",
            "priority": 2, "status": "open", "authorization": "granted", "capability": "needs_megast",
            "gate": "none", "blocked_by": [], "runner_handler": "peer_binding_readback",
            "runner_args": {"binding": q["binding"], "peer": q["peer"], "channel": q["channel"],
                            "query_sha256": q["query_sha256"],
                            **({"comment_channel": q["comment_channel"]} if q.get("comment_channel") else {}),
                            **({"delivery": delivery} if delivery else {})},
            "notes": "Synthetisiert aus state/autonomy/EXECUTION_CAPABILITIES_V1.json (rekursive Wiederherstellung)."}


def recovery_items(registry_path: pathlib.Path | None = None) -> list[dict[str, Any]]:
    """Recovery obligations derived from the registry, a pure function of the commit:
    reading each peer's reply is runner work, so the recursion actually executes."""
    try:
        registry = json.loads((registry_path or REGISTRY_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    delivery = {f"Q:{b['id']}:{h['node']}": h.get("delivery") for b in registry.get("bindings", []) for h in b.get("holders", [])}
    return [_recovery_item(q, delivery[q["id"]]) for q in capability_queries(registry)]


def _peer_refs(channel: str, repository: str, api: Callable[[str], Any]) -> list[tuple[str, str]]:
    refs = api(f"repos/{repository}/git/matching-refs/heads/{channel}")
    # prefix match on GitHub's side: only branches below the peer's own channel count
    return [(r["ref"], r["object"]["sha"]) for r in refs
            if isinstance(r, dict) and r["ref"].startswith(f"refs/heads/{channel}/")]


def _peer_file(commit: str, path: str, repository: str, api: Callable[[str], Any]) -> bytes | None:
    """The file's bytes, or None when it does not exist. Any other failure (quota,
    transport) is raised: an unreadable channel is not an absent answer."""
    try:
        data = api(f"repos/{repository}/contents/{path}?ref={commit}")
    except (RuntimeError, OSError) as exc:
        if getattr(exc, "code", None) == 404 or "HTTP 404" in str(exc):
            return None
        raise
    return base64.b64decode(data.get("content", "")) if isinstance(data, dict) else None


def delivered(delivery: Mapping[str, Any], get: Callable[[str], Any]) -> str | None:
    """Some holders answer by effect: the original host may only hand its binding to the protected
    environment, it may not write branches. The job on main authenticates with exactly this binding,
    but is also green on a named HOLD without host contact, so its verifying step has to have
    succeeded itself. The last finished run decides; red, HOLD or absent proves nothing."""
    runs = get(f"actions/workflows/{delivery['workflow']}/runs?branch=main&status=completed&per_page=5")["workflow_runs"]
    for run in runs:
        for job in get(f"actions/runs/{run['id']}/jobs?per_page=100")["jobs"]:
            if job["name"] == delivery["job"] and job["conclusion"] in ("success", "failure"):
                proven = job["conclusion"] == "success" and any(
                    s.get("name") == delivery["verified_step"] and s.get("conclusion") == "success" for s in job.get("steps") or [])
                return f"run {run['id']} job {job['id']} at {run['head_sha']}" if proven else None
    return None


def handle_peer_binding_readback(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only: find the peer's reply on its own channel. Only a reply bound to the
    current query digest counts; a missing reply keeps the obligation open."""
    a = item.get("runner_args") or {}
    # The Mega ST image contains no gh client; it hands its own reader over as ctx["api"].
    api: Callable[[str], Any] = ctx.get("api", _gh_json)
    repository = ctx.get("repository") or os.environ.get("GITHUB_REPOSITORY", "ingolf-lohmann/qik-vrt")
    refs: Callable[[str], list[tuple[str, str]]] = ctx.get("peer_refs") or (lambda c: _peer_refs(c, repository, api))
    read: Callable[[str, str], bytes | None] = ctx.get("peer_file") or (lambda c, p: _peer_file(c, p, repository, api))
    if "loop" in a:
        return _review_loop(item, a, ctx, api, repository)
    seen = []
    # A generic delivery marker cannot fulfil an exact-value operation.
    if "expected_result" not in a and a.get("delivery") and (done := delivered(a["delivery"], lambda p: api(f"repos/{repository}/{p}"))):
        return {"state": "DONE", "cause": "HOLDER_DELIVERED_BINDING",
                "findings": {"holds": True, "can_execute_in_place": True, "evidence": done}}
    if "order" in a and (refused := _order_refused(a, ctx)):
        return {"state": "ATTEMPTED", "cause": refused, "findings": {"human_required": False}}
    # An order is answered on the comment channel only: there GitHub itself names the app that wrote.
    for ref, commit in ([] if "order" in a or not a.get("channel") else refs(a["channel"])):
        raw = read(commit, f"{REPLY_DIR}/{a['binding']}.json")
        if raw is None:
            continue
        try:
            reply = json.loads(raw)
        except ValueError:
            seen.append({"ref": ref, "commit": commit, "invalid": "JSON"})
            continue
        if not _is_bound(reply, a):
            seen.append({"ref": ref, "commit": commit, "invalid": "SHAPE_OR_QUERY_BINDING"})
            continue
        return _bound_reply(reply, raw, {"ref": ref, "commit": commit})
    channel = a.get("comment_channel")
    if not channel:
        return {"state": "ATTEMPTED", "cause": "NO_BOUND_REPLY_ON_CHANNEL",
                "findings": {"inspected": seen, "human_required": False}}
    # Owner 26.12.2026 14:21: an absent reply is the subject of recovery, not proof that a
    # human is needed. The holder may be unable to write its branch channel (Codex: push=false)
    # while it is active on a declared comment channel bound to its exact identity.
    comments: Callable[[int], list[Mapping[str, Any]]] = ctx.get("peer_comments") or (
        lambda issue: _issue_comments(issue, repository, api))
    own, last, received = 0, None, None
    for c in comments(int(channel["issue"])):
        user = c.get("user") or {}
        app = c.get("performed_via_github_app") or {}
        if (user.get("id") != channel["user_id"] or app.get("slug") != channel["app"]
                or ("app_id" in channel and app.get("id") != channel["app_id"])):
            continue    # anyone else cannot answer for the holder; a name typed into the text is no identity
        own += 1
        last = max(filter(None, (last, c.get("updated_at") or c.get("created_at"))), default=None)
        for block in _JSON_BLOCK.findall(str(c.get("body", ""))):
            try:
                reply = json.loads(block)
            except ValueError:
                continue
            if _is_order_receipt(reply, a):
                received = {"comment": c.get("html_url"), "comment_id": c.get("id"), "created_at": c.get("created_at"),
                            "accepts": reply["accepts"], "receipt_sha256": hashlib.sha256(block.encode("utf-8")).hexdigest()}
            if _is_bound(reply, a):
                if a.get("evidence") == EVIDENCE_HEAD_TREE and not _head_tree_on_main(reply, repository, api):
                    seen.append({"comment_id": c.get("id"), "invalid": "HEAD_TREE_NOT_ON_MAIN"})
                    continue
                if early := _outside_time_bounds(reply, c, a):
                    seen.append({"comment_id": c.get("id"), "invalid": early})
                    continue
                return _bound_reply(reply, block.encode("utf-8"), {"comment": c.get("html_url"), "comment_id": c.get("id")})
    diagnosis = {"inspected": seen, "human_required": False,
                 "comment_channel": {"issue": channel["issue"], "holder_comments": own, "holder_last_active": last}}
    if received and received["accepts"]:
        diagnosis.update(order_receipt=received, next="the order reached its peer; its result is still open")
        return {"state": "ATTEMPTED", "cause": ORDER_RECEIVED, "findings": diagnosis}
    if received:
        # A refusal is delivery too, and it is not an acknowledgement: until 30 December 2026 both were kept
        # as the same state, and a refused order waited for a result this peer had said it would not give.
        diagnosis.update(order_receipt=received, next="the peer read the order and does not take it on: no result follows from "
                         "this receipt; the order stays open until a later accepting receipt, a bound result or another holder")
        return {"state": "ATTEMPTED", "cause": ORDER_DECLINED, "findings": diagnosis}
    if own:
        diagnosis["next"] = "holder active on its comment channel; the bound question must reach it there"
        return {"state": "ATTEMPTED", "cause": "HOLDER_ACTIVE_NO_BOUND_REPLY", "findings": diagnosis}
    diagnosis["next"] = "no activity of the holder on any declared channel; qualify the holder's reachability"
    return {"state": "ATTEMPTED", "cause": "NO_BOUND_REPLY_ON_CHANNEL", "findings": diagnosis}


# ---------------------------------------------------------------- recursive correction (Owner, 30 December 2026)
# A review that was carried out is not the fulfilment of what it reviewed. Until 30 December a review order was
# done with its bound answer, whatever it said: GATE2 answered CHANGES_REQUIRED and counted as done, and the
# correction was bound by hand as one further round (#1076). The round is now a property of the kernel.
#
# A loop is a set of orders that main already holds: those an author answers (each answer reports a pull request,
# its head and its tree) and those a reviewer answers (each answer names exactly such a head and decides). Every
# member is done only when the head reported last has a review without blocking findings and the pull request
# still stands at it. Nothing is counted: a blocking review makes the correction owed again, a new head makes the
# review owed again, as often as it takes. The state is folded from the bound answers on the channel each time,
# so it survives every interruption of whoever writes, reviews or executes. Authors and reviewers are different
# peers under different accounts, or the loop decides nothing.
REVIEW_PASS, REVIEW_BLOCK = "NO_BLOCKING_FINDINGS", "CHANGES_REQUIRED"
REVIEW_OWED = "REVIEW_OWED_AT_REPORTED_HEAD"
CORRECTION_OWED = "CORRECTION_OWED_AFTER_BLOCKING_REVIEW"
HEAD_UNREPORTED = "PULL_REQUEST_HEAD_NOT_REPORTED"
LOOP_CAUSES = (REVIEW_OWED, CORRECTION_OWED, HEAD_UNREPORTED)
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")
_LOOP_SUBJECT = ("pull_request", "head", "tree")


def _loop_shape(it: Mapping[str, Any]) -> None:
    """The item is an order, a member of exactly one side, and bound to the loop by its own digest."""
    a = it.get("runner_args") or {}
    loop = a.get("loop")
    sides = ("authors", "reviews")
    if not (isinstance(loop, dict) and set(loop) == set(sides) and "order" in a
            and all(isinstance(loop[k], dict) and loop[k] and all(isinstance(n, str) and isinstance(d, str) and _SHA64.fullmatch(d)
                                                                 for n, d in loop[k].items()) for k in sides)
            and not set(loop["authors"]) & set(loop["reviews"])
            and [k for k in sides if loop[k].get(it["id"]) == a.get("query_sha256")] == [k for k in sides if it["id"] in loop[k]] != []
            and set(_LOOP_SUBJECT) <= set(a.get("fields") or [])
            and (it["id"] in loop["authors"] or {"decision", "review_url"} <= set(a["fields"]))):
        raise ValueError(f"{it['id']}: invalid loop")


def _loop_members(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> tuple[list[tuple[str, str, Mapping[str, Any]]] | None, str | None]:
    """The orders of the loop as main holds them, each at the digest this item names. A member that is missing
    or has become another question, or an author who is also a reviewer, decides nothing (fail closed)."""
    loop = item["runner_args"]["loop"]
    items = ctx.get("items")
    if items is None:
        items = selector.load(str(pathlib.Path(ctx.get("root") or ROOT) / "docs" / "QIKVRT_BACKLOG.json"))
    index = {it.get("id"): it for it in items}
    members = []
    for side in ("authors", "reviews"):
        for name, digest in loop[side].items():
            other = item if name == item["id"] else index.get(name) or {}
            args = other.get("runner_args") or {}
            if (other.get("runner_handler") != "peer_binding_readback" or "order" not in args or args.get("query_sha256") != digest
                    or not isinstance(args.get("comment_channel"), dict) or not set(_LOOP_SUBJECT) <= set(args.get("fields") or [])):
                return None, "REVIEW_LOOP_MEMBER_NOT_AS_BOUND"
            members.append((side, name, args))
    who = lambda side, key: {key(args) for s, _, args in members if s == side}
    for key in (lambda args: args["peer"], lambda args: args["comment_channel"].get("user_id")):
        if who("authors", key) & who("reviews", key):
            return None, "REVIEW_LOOP_NOT_INDEPENDENT"
    return members, None


def _review_loop(item: Mapping[str, Any], a: Mapping[str, Any], ctx: Mapping[str, Any],
                 api: Callable[[str], Any], repository: str) -> dict[str, Any]:
    """Read-only. Whose turn it is, read from the bound answers of every member in the order GitHub dated them."""
    # Delivery is independent of the loop verdict. Preserve the turn and blocking cause.
    delivery = {}
    def hold(cause, **more):
        return {"state": "ATTEMPTED", "cause": cause, "findings": {"human_required": False, **delivery, **more}}
    try:
        _loop_shape(item)
    except (ValueError, KeyError, TypeError):
        return hold("REVIEW_LOOP_INVALID")
    if refused := _order_refused(a, ctx):
        return hold(refused)
    members, fault = _loop_members(item, ctx)
    if members is None:
        return hold(str(fault))
    comments: Callable[[int], list[Mapping[str, Any]]] = ctx.get("peer_comments") or (
        lambda issue: _issue_comments(issue, repository, api))
    read: dict[int, list[Mapping[str, Any]]] = {}
    events = []
    for side, name, args in members:
        channel = args["comment_channel"]
        issue = int(channel["issue"])
        if issue not in read:
            read[issue] = list(comments(issue))
        for c in read[issue]:
            user, app = c.get("user") or {}, c.get("performed_via_github_app") or {}
            if (user.get("id") != channel["user_id"] or app.get("slug") != channel["app"]
                    or ("app_id" in channel and app.get("id") != channel["app_id"])):
                continue    # as for every order: nobody else answers for the peer
            for block in _JSON_BLOCK.findall(str(c.get("body", ""))):
                try:
                    reply = json.loads(block)
                except ValueError:
                    continue
                if name == item["id"] and _is_order_receipt(reply, args):
                    delivery["order_receipt"] = {
                        "comment": c.get("html_url"), "comment_id": c.get("id"), "created_at": c.get("created_at"),
                        "accepts": reply["accepts"], "receipt_sha256": hashlib.sha256(block.encode("utf-8")).hexdigest()}
                    continue
                if not _is_bound(reply, args) or _outside_time_bounds(reply, c, args):
                    continue
                r = reply.get("result")
                if not (isinstance(r, dict) and type(r.get("pull_request")) is int and r["pull_request"] > 0
                        and all(isinstance(r.get(k), str) and _SHA40.fullmatch(r[k]) for k in ("head", "tree"))):
                    continue
                if side == "reviews" and not (r.get("decision") in (REVIEW_PASS, REVIEW_BLOCK) and isinstance(r.get("review_url"), str)):
                    continue
                events.append({"side": side, "order": name, "at": str(c.get("created_at") or ""), "comment_id": c.get("id"),
                               "comment": c.get("html_url"), "result": r, "reply": reply, "raw": block.encode("utf-8")})
    events.sort(key=lambda e: (e["at"], e["comment_id"] if isinstance(e["comment_id"], int) else 0))
    current = verdict = None
    blocked: set[str] = set()
    stale = 0
    for e in events:
        r = e["result"]
        if e["side"] == "authors":
            # The same head again is no news, and a head a review has blocked is no correction of it. An answer
            # that names the review it corrects has to name the open one.
            if (current and r["head"] == current["result"]["head"]) or r["head"] in blocked:
                continue
            if (verdict and verdict["result"]["decision"] == REVIEW_BLOCK and "corrects" in r
                    and r["corrects"] != verdict["result"]["review_url"]):
                continue
            current, verdict = e, None
        elif current and all(r[k] == current["result"][k] for k in _LOOP_SUBJECT):
            verdict = e             # the last word of the reviewer on this head counts
            if r["decision"] == REVIEW_BLOCK:
                blocked.add(r["head"])
        else:
            stale += 1              # a review of a head that is not the reported one decides nothing
    side_of = lambda side: sorted({args["peer"] for s, _, args in members if s == side})
    loop: dict[str, Any] = {"round": len(blocked) + 1, "blocking_reviews": len(blocked), "answers_read": len(events),
                            "reviews_of_another_head": stale, "authors": side_of("authors"), "reviewers": side_of("reviews")}
    if not current:
        return hold(HEAD_UNREPORTED, loop=dict(loop, turn="authors"), next="no author of the loop has reported a head yet")
    subject = {k: current["result"][k] for k in _LOOP_SUBJECT}
    loop.update(subject, reported_by={"order": current["order"], "comment_id": current["comment_id"], "created_at": current["at"]})
    # The loop decides about what the pull request is, not about what was said of it: exact head, exact tree.
    live = api(f"repos/{repository}/pulls/{subject['pull_request']}")
    live_head = ((live.get("head") or {}).get("sha") if isinstance(live, dict) else None)
    commit = api(f"repos/{repository}/git/commits/{subject['head']}")
    live_tree = ((commit.get("tree") or {}).get("sha") if isinstance(commit, dict) else None)
    if live_head != subject["head"] or live_tree != subject["tree"]:
        return hold(HEAD_UNREPORTED, loop=dict(loop, turn="authors", pull_request_head=live_head, head_tree=live_tree),
                    next="the pull request stands at a head or tree no bound answer of an author names; an author reports it")
    if verdict is None:
        return hold(REVIEW_OWED, loop=dict(loop, turn="reviewers"),
                    next="the reported head has no review yet; a reviewer of the loop reviews exactly this head and tree")
    loop["review"] = {"order": verdict["order"], "decision": verdict["result"]["decision"], "review_url": verdict["result"]["review_url"],
                      "comment_id": verdict["comment_id"], "created_at": verdict["at"]}
    if verdict["result"]["decision"] == REVIEW_BLOCK:
        return hold(CORRECTION_OWED, loop=dict(loop, turn="authors"),
                    next="the review of the reported head has blocking findings; an author corrects them and reports the new head")
    done = _bound_reply(verdict["reply"], verdict["raw"], {"comment": verdict["comment"], "comment_id": verdict["comment_id"]})
    done["findings"]["loop"] = dict(loop, turn=None)
    return done


_JSON_BLOCK = re.compile(r"```json\s*\n(.*?)\n```", re.S)


def _is_bound(reply: Any, a: Mapping[str, Any]) -> bool:
    return (isinstance(reply, dict) and reply.get("schema") == REPLY_SCHEMA
            and reply.get("binding") == a["binding"] and reply.get("peer") == a["peer"]
            and reply.get("query_sha256") == a["query_sha256"]
            and isinstance(reply.get("holds"), bool) and isinstance(reply.get("can_execute_in_place"), bool)
            and (not a.get("fields") or _is_result(reply, a["fields"]))
            and ("expected_result" not in a or _matches_expected_result(reply, a))
            and ("order" not in a or all(reply.get(k) == a["order"][k] for k in ORDER_FIELDS)))


def _is_order_receipt(block: Any, a: Mapping[str, Any]) -> bool:
    """The peer has read exactly this order and says whether it takes it on. It proves delivery and nothing
    else: never a result, and it fulfils no obligation. The last one written by the peer counts, so a later
    acceptance replaces a refusal and a later refusal replaces an acceptance."""
    return (isinstance(block, dict) and "order" in a and block.get("schema") == ORDER_RECEIPT_SCHEMA
            and all(block.get(k) == a[k] for k in ("binding", "peer", "query_sha256"))
            and all(block.get(k) == a["order"][k] for k in ORDER_FIELDS) and isinstance(block.get("accepts"), bool))


def order_receipt_form() -> dict[str, Any]:
    """Published beside the orders and not inside them: their digests stay what they were."""
    return {"schema": ORDER_RECEIPT_SCHEMA, "where": "a fenced json block in a comment on the issue the order names, by the author it names",
            "fields": ["schema", "binding", "peer", "query_sha256", *ORDER_FIELDS, "accepts"],
            "accepts": "true: taken on, the result follows; false: read and not taken on",
            "proves": "delivery only; the order stays open until its bound result"}


def _outside_time_bounds(reply: Mapping[str, Any], comment: Mapping[str, Any], a: Mapping[str, Any]) -> str | None:
    """GitHub's own creation time decides whether the answer came late enough; the reported instants
    are the peer's statement and are only compared."""
    if "not_before" not in a:
        return None
    if not str(comment.get("created_at") or "") >= a["not_before"]:
        return "ANSWERED_BEFORE_NOT_BEFORE"
    for field, bound in a.get("later_than", {}).items():
        value = str(reply["result"].get(field))
        if not (_INSTANT.fullmatch(value) and value > bound):
            return f"NOT_LATER_THAN_BOUND:{field}"
    return None


def _order_refused(a: Mapping[str, Any], ctx: Mapping[str, Any]) -> str | None:
    """Only a proven capability is ordered: the registry names the peer as an authorized node and as a holder
    of exactly this binding on exactly this channel. Nothing follows from it for any other binding."""
    registry = ctx.get("registry")
    if registry is None:
        try:
            registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "ORDER_REGISTRY_UNREADABLE"
    if not any(n.get("id") == a["peer"] and n.get("authorized") is True for n in registry.get("nodes", [])):
        return "ORDER_PEER_NOT_AUTHORIZED"
    channel = a.get("comment_channel") or {}
    if "app_id" not in channel:
        return "ORDER_CHANNEL_WITHOUT_APP_IDENTITY"
    held = any(h.get("node") == a["peer"] and h.get("state") == "HOLDS" and h.get("comment_channel") == channel
               for b in registry.get("bindings", []) if b.get("id") == a["binding"] for h in b.get("holders", []))
    return None if held else "ORDER_BINDING_NOT_PROVEN_FOR_PEER"


def _head_tree_on_main(reply: Mapping[str, Any], repository: str, api: Callable[[str], Any]) -> bool:
    """The answer names the commit of main at which it holds. Read here, not believed: the commit exists,
    has exactly this tree and lies on main. An unreadable repository is raised, it is not a wrong answer."""
    head, tree = reply.get("head"), reply.get("tree")
    if not (isinstance(head, str) and isinstance(tree, str) and _SHA40.fullmatch(head) and _SHA40.fullmatch(tree)):
        return False
    try:
        if api(f"repos/{repository}/git/commits/{head}")["tree"]["sha"] != tree:
            return False
        main = api(f"repos/{repository}/git/ref/heads/main")["object"]["sha"]
        return head == main or api(f"repos/{repository}/compare/{head}...{main}").get("status") in ("ahead", "identical")
    except (RuntimeError, OSError) as exc:
        if getattr(exc, "code", None) in (404, 422) or "HTTP 404" in str(exc) or "HTTP 422" in str(exc):
            return False
        raise


def _matches_expected_result(reply: Mapping[str, Any], a: Mapping[str, Any]) -> bool:
    """Fail closed for a checkpoint or other exact result: null, wrong type,
    stale digest or a report without the observed values cannot fulfil it."""
    expected, result, fields = a.get("expected_result"), reply.get("result"), a.get("fields")
    return (isinstance(expected, dict) and bool(expected) and isinstance(fields, list)
            and isinstance(result, dict) and reply["holds"] is True
            and reply["can_execute_in_place"] is True
            and all(k in fields and k in result and v is not None
                    and type(result[k]) is type(v) and result[k] == v for k, v in expected.items()))


RESULT_LIMIT = 4000     # it is kept in the receipt and handed from job to job


def _is_result(reply: Mapping[str, Any], fields: Sequence[str]) -> bool:
    """An operation counts as executed only with every named field read by the holder itself."""
    result = reply.get("result")
    return (reply["holds"] and reply["can_execute_in_place"] and isinstance(result, dict)
            and all(result.get(f) is not None for f in fields) and len(json.dumps(result)) <= RESULT_LIMIT)


def _bound_reply(reply: Mapping[str, Any], raw: bytes, where: Mapping[str, Any]) -> dict[str, Any]:
    return {"state": "DONE", "cause": "PEER_REPORTED_RESULT" if "result" in reply else "PEER_HOLDS_BINDING" if reply["holds"] else "PEER_DOES_NOT_HOLD_BINDING",
            "findings": {"holds": reply["holds"], "can_execute_in_place": reply["can_execute_in_place"], **where,
                         "reply_sha256": hashlib.sha256(raw).hexdigest(),
                         **({"result": reply["result"]} if "result" in reply else {}),
                         **{k: reply[k] for k in (*ORDER_FIELDS, "head", "tree") if k in reply},
                         "evidence": str(reply.get("evidence", ""))[:400]}}


def _issue_comments(issue: int, repository: str, api: Callable[[str], Any], pages: int = 30) -> list[Mapping[str, Any]]:
    """All comments of one issue. A failed read is raised: an unreadable channel is not an absent answer."""
    out: list[Mapping[str, Any]] = []
    for page in range(1, pages + 1):
        batch = api(f"repos/{repository}/issues/{issue}/comments?per_page=100&page={page}")
        if not isinstance(batch, list):
            raise RuntimeError(f"issue {issue} comments: unexpected reply")
        out.extend(c for c in batch if isinstance(c, dict))
        if len(batch) < 100:
            return out
    return out


def handle_release_readback(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only: is the declared release published, and does its tag carry exactly the
    qualified commit and tree? Whoever publishes it, only this observation fulfils the
    obligation. It never creates a tag or a release."""
    a = item.get("runner_args") or {}
    api: Callable[[str], Any] = ctx.get("api", _gh_json)
    base = f"repos/{ctx['repository']}"

    def get(path: str) -> Any:
        try:
            return api(f"{base}/{path}")
        except (RuntimeError, OSError) as exc:
            if getattr(exc, "code", None) == 404 or "HTTP 404" in str(exc):
                return None
            raise   # quota or transport: not evidence of absence

    release, ref = get(f"releases/tags/{a['tag']}"), get(f"git/ref/tags/{a['tag']}")
    target = (ref or {}).get("object") or {}
    if target.get("type") == "tag":     # annotated tag: follow it to the commit
        target = (get(f"git/tags/{target['sha']}") or {}).get("object") or {}
    commit = target.get("sha") if target.get("type") == "commit" else None
    tree = ((get(f"git/commits/{commit}") or {}).get("tree") or {}).get("sha") if commit else None
    published = isinstance(release, Mapping) and release.get("draft") is False
    findings = {"tag": a["tag"], "commit": commit, "tree": tree, "published": published,
                "release_id": (release or {}).get("id"), "release_url": (release or {}).get("html_url")}
    if ref is not None and (commit, tree) != (a["commit"], a["tree"]):
        return {"state": "ATTEMPTED", "cause": "RELEASE_SUBJECT_MISMATCH", "findings": findings}
    if ref is None or not published:
        return {"state": "ATTEMPTED", "cause": "RELEASE_NOT_PUBLISHED", "findings": findings}
    if a.get("description_names") and a["description_names"] not in (release.get("body") or ""):
        return {"state": "ATTEMPTED", "cause": "RELEASE_DESCRIPTION_MISMATCH", "findings": findings}
    return {"state": "DONE", "cause": "RELEASE_PUBLISHED_AT_QUALIFIED_COMMIT", "findings": findings}


# The only release whose description may be prepared and corrected here (Owner, 28.12.2026 03:15 MEZ:
# exactly this operation, no general right). Another tag needs another decision and another commit.
CORRECTABLE_RELEASE = "v2026.12.26-repository-source-1.0.0"


def release_description(a: Mapping[str, Any], repository: str) -> str:
    """The reference that replaces the description: a pure function of the obligation."""
    link = f"https://github.com/{repository}/blob/{a['commit']}/{a['notes']}"
    return (f"Quellcode-Release des Repositorys. Maßgeblich sind die Release-Notizen im getaggten Stand: "
            f"[{a['notes']}]({link})\n\nTag `{a['tag']}`, Commit `{a['commit']}`.\n")


def _text_sha256(text: str | None) -> str:
    return "sha256:" + hashlib.sha256((text or "").replace("\r\n", "\n").encode()).hexdigest()


def _public_page(url: str) -> str:
    """What anybody sees: no credential is sent."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "qikvrt-public-readback"}), timeout=60) as reply:
        return reply.read(8_000_000).decode("utf-8", "replace")


def handle_release_description(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only preparation and readback of one description correction.

    EFFECT_PREPARED: tag, commit and tree are the qualified ones, the notes are the declared blob of that
    commit and the description is still exactly the one to be replaced. The change itself is made
    only by tools/qikvrt_megast_executor.py `apply_effect` under the lease, after an independent job
    confirmed this preparation. DONE: the reference is stored and publicly visible."""
    a = item.get("runner_args") or {}
    if a.get("tag") != CORRECTABLE_RELEASE:
        return {"state": "ATTEMPTED", "cause": "RELEASE_NOT_ADMITTED_FOR_CORRECTION", "findings": {}}
    subject = handle_release_readback({"runner_args": {k: a[k] for k in ("tag", "commit", "tree")}}, ctx)
    if subject["state"] != "DONE":
        return subject
    api: Callable[[str], Any] = ctx.get("api", _gh_json)
    base = f"repos/{ctx['repository']}"
    raw = base64.b64decode(api(f"{base}/contents/{a['notes']}?ref={a['commit']}")["content"])
    blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    release = api(f"{base}/releases/tags/{a['tag']}")
    target = release_description(a, ctx["repository"])
    findings = {**subject["findings"], "notes_blob": blob, "body_sha256": _text_sha256(release.get("body")),
                "target_sha256": _text_sha256(target)}
    if blob != a["notes_blob"]:
        return {"state": "ATTEMPTED", "cause": "RELEASE_NOTES_MISMATCH", "findings": findings}
    if findings["body_sha256"] == findings["target_sha256"]:
        shown = f"/blob/{a['commit']}/{a['notes']}" in ctx.get("page", _public_page)(findings["release_url"])
        return {"state": "DONE" if shown else "ATTEMPTED", "findings": findings,
                "cause": "RELEASE_DESCRIPTION_PUBLICLY_VISIBLE" if shown else "RELEASE_DESCRIPTION_NOT_YET_VISIBLE"}
    if findings["body_sha256"] != a["replaces_sha256"]:
        # somebody else has edited it since the authorization: never overwritten
        return {"state": "ATTEMPTED", "cause": "RELEASE_DESCRIPTION_CHANGED_BY_OTHERS", "findings": findings}
    return {"state": "ATTEMPTED", "cause": "EFFECT_PREPARED", "findings": findings}


# ------------------------------------------------------------ repair candidates of the peer

def _main_tree(ctx: Mapping[str, Any], api: Callable[[str], Any]) -> tuple[str, str, dict[str, tuple[str, str]]]:
    """Head, tree and every blob of main. Inside a unit the head is the unit's anchor."""
    base = f"repos/{ctx['repository']}"
    head = ctx.get("main_head") or api(f"{base}/git/ref/heads/main")["object"]["sha"]
    root = api(f"{base}/git/commits/{head}")["tree"]["sha"]
    listing = api(f"{base}/git/trees/{root}?recursive=1")
    if listing.get("truncated"):
        raise RuntimeError("tree listing truncated")     # an incomplete tree is no evidence of absence
    return head, root, {e["path"]: (e["mode"], e["sha"]) for e in listing["tree"] if e["type"] == "blob"}


def trusted_candidates(comments: Sequence[Mapping[str, Any]], a: Mapping[str, Any]) -> list[tuple[Mapping[str, Any], bytes]]:
    """Comments of exactly the admitted peer through exactly its app that carry one self-named diff."""
    out = []
    for c in comments:
        if ((c.get("user") or {}).get("id") == a["user_id"]
                and (c.get("performed_via_github_app") or {}).get("slug") == a["app"]
                and (diff := candidate.extract(c.get("body") or "")) is not None):
            out.append((c, diff))
    return out


def handle_source_candidate(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only: recognise the peer's repair candidates on the work item and qualify them against the exact tree.

    Every candidate gets its disposition from repository facts alone, so nothing has to be remembered:
    its branch exists (taken over, with the state of its pull request), main already holds its result,
    it is refused for a named reason, or it is QUALIFIED. For the oldest qualified one, and only while
    no other is in flight, the result is EFFECT_PREPARED. The branch and the pull request are made by
    tools/qikvrt_megast_executor.py `apply_source_candidate` under the lease, after an independent job
    found the same preparation. This obligation is a standing duty and is never DONE; each integration
    carries its own readback obligation (CAND:<comment>) into the backlog."""
    a = item.get("runner_args") or {}
    api: Callable[[str], Any] = ctx.get("api", _gh_json)
    base = f"repos/{ctx['repository']}"
    head, root, tree = _main_tree(ctx, api)
    comments: list[Mapping[str, Any]] = []
    for page in range(1, 11):
        batch = api(f"{base}/issues/{int(a['issue'])}/comments?since={a['since']}&per_page=100&page={page}")
        if not isinstance(batch, list):
            raise RuntimeError("issue comments: unexpected reply")
        comments += batch
        if len(batch) < 100:
            break
    taken = {r["ref"].removeprefix("refs/heads/")
             for r in api(f"{base}/git/matching-refs/heads/{candidate.BRANCH_PREFIX.rstrip('/')}")}
    read = lambda sha: base64.b64decode(api(f"{base}/git/blobs/{sha}")["content"])
    owner = ctx["repository"].split("/")[0]
    rows: list[dict[str, Any]] = []
    prepared: dict[str, Any] | None = None
    flying = False
    for c, diff in trusted_candidates(comments, a):
        patch = hashlib.sha256(diff).hexdigest()
        branch = candidate.BRANCH_PREFIX + candidate.key(c["id"], patch)
        row: dict[str, Any] = {"comment": c["id"], "patch_sha256": patch}
        if branch in taken:
            pulls = api(f"{base}/pulls?head={owner}:{branch}&state=all&per_page=5")
            pr = pulls[0] if pulls else None
            row.update(pull_request=pr["number"] if pr else None,
                       state="BRANCH_WITHOUT_PULL_REQUEST" if not pr else "MERGED" if pr.get("merged_at")
                       else "IN_FLIGHT" if pr["state"] == "open" else "CLOSED_UNMERGED")
            flying = flying or row["state"] in ("IN_FLIGHT", "BRANCH_WITHOUT_PULL_REQUEST")
            if row["state"] == "BRANCH_WITHOUT_PULL_REQUEST" and prepared is None:
                prepared = {"kind": "pull_request", "comment": c["id"], "patch_sha256": patch, "branch": branch}
        else:
            judged = candidate.qualify(diff, tree, read, candidate.EFFECT_HANDLERS)
            row["state"] = judged["state"]
            if judged["state"] == "REFUSED":
                row["reason"] = judged["reason"]
            elif judged["state"] == "QUALIFIED" and prepared is None:
                prepared = {"kind": "integration", "comment": c["id"], "patch_sha256": patch, "branch": branch,
                            "body_sha256": candidate.text_sha256(c["body"]), "base": head, "base_tree": root,
                            "files": judged["files"]}
        rows.append(row)
    if prepared and prepared["kind"] == "integration" and flying:
        prepared = None     # one at a time: the next is judged against the main the first one leaves behind
    findings = {"main_head": head, "main_tree": root, "candidates": rows[-12:], "prepared": prepared}
    if ctx["repository"] == "ingolf-lohmann/qik-vrt" and item.get("id") == "C1" and a["issue"] == 765:
        from tools.qikvrt_obligation_inventory import retention_observation
        findings["retention"] = retention_observation(comments)
    cause = "EFFECT_PREPARED" if prepared else "CANDIDATE_IN_FLIGHT" if flying else "NO_QUALIFIED_CANDIDATE"
    return {"state": "ATTEMPTED", "cause": cause, "findings": findings}


def handle_source_candidate_readback(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Read-only: did main receive exactly the blobs the integrated candidate produced?

    Main holds them, or the candidate's own commit held them and lies on main through its merged pull request.
    29 December 2026: #1043 was merged after #1037 had changed two of its four files. Main never held the
    candidate's blobs of those two, and every later change of such a file ends the first proof as well, so the
    obligation could not be fulfilled although the candidate had arrived. What follows does not undo an arrival."""
    a = item.get("runner_args") or {}
    api: Callable[[str], Any] = ctx.get("api", _gh_json)
    head, _, tree = _main_tree({"repository": ctx["repository"]}, api)      # the current main, not an anchor
    have = {path: (tree.get(path) or (None, None))[1] for path in a["files"]}
    findings = {"comment": a["comment"], "patch_sha256": a["patch_sha256"], "files": have}
    if have == a["files"]:
        return {"state": "DONE", "cause": "CANDIDATE_INTEGRATED_ON_MAIN", "findings": findings}
    if arrived := _candidate_arrived(a, ctx["repository"], api, head):
        return {"state": "DONE", "cause": "CANDIDATE_MERGED_INTO_MAIN", "findings": {**findings, "arrived": arrived}}
    return {"state": "ATTEMPTED", "cause": "CANDIDATE_NOT_ON_MAIN", "findings": findings}


def _candidate_arrived(a: Mapping[str, Any], repository: str, api: Callable[[str], Any], main: str) -> dict[str, Any] | None:
    """The merged pull request of the candidate's own branch: one of its commits holds exactly the candidate's
    blobs, its head is a parent of the merge commit, and the merge commit lies on main. Read here, not believed;
    a squash, a foreign branch or a commit that only resembles the candidate is no arrival."""
    base = f"repos/{repository}"
    branch = candidate.BRANCH_PREFIX + candidate.key(a["comment"], a["patch_sha256"])
    for pr in api(f"{base}/pulls?head={repository.split('/')[0]}:{branch}&state=all&per_page=5"):
        merge, tip = pr.get("merge_commit_sha"), pr.get("head") or {}
        if not pr.get("merged_at") or not merge or tip.get("ref") != branch:
            continue
        if tip.get("sha") not in [p["sha"] for p in api(f"{base}/git/commits/{merge}").get("parents", [])]:
            continue
        if merge != main and api(f"{base}/compare/{merge}...{main}").get("status") not in ("ahead", "identical"):
            continue
        for commit in api(f"{base}/pulls/{pr['number']}/commits?per_page=100"):
            listing = api(f"{base}/git/trees/{commit['commit']['tree']['sha']}?recursive=1")
            if listing.get("truncated"):
                raise RuntimeError("tree listing truncated")     # an incomplete tree is no evidence of absence
            blobs = {e["path"]: e["sha"] for e in listing["tree"] if e["type"] == "blob"}
            if {path: blobs.get(path) for path in a["files"]} == a["files"]:
                return {"pull_request": pr["number"], "merge_commit": merge, "candidate_commit": commit["sha"]}
    return None


try:
    from qikvrt_reviewer_mediation import handle_reviewer_mediation
except Exception:  # pragma: no cover - minimal node layout
    _here = str(pathlib.Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    from qikvrt_reviewer_mediation import handle_reviewer_mediation

HANDLERS: dict[str, Callable[[Mapping[str, Any], Mapping[str, Any]], dict[str, Any]]] = {
    "reviewer_mediation": handle_reviewer_mediation,
    "source_candidate": handle_source_candidate,
    "source_candidate_readback": handle_source_candidate_readback,
    "release_description": handle_release_description,
    "peer_binding_readback": handle_peer_binding_readback,
    "public_service_readback": handle_public_service_readback,
    "release_readback": handle_release_readback,
    "tls_fault_localization": handle_tls_fault_localization,
    "address_probe": handle_address_probe,
    "origin_tls_diagnosis": handle_origin_tls_diagnosis,
    "independent_github_readback": handle_independent_github_readback,
    "m68k_program_conformance": handle_m68k_program_conformance,
    "firefox_addon_loopback_rehearsal": handle_firefox_addon_loopback_rehearsal,
    "node_readback": handle_node_readback,
    "falsification_probe": handle_falsification_probe,
}


# ---------------------------------------------------------------- loop

def run_loop(items: Sequence[Mapping[str, Any]], receipts: list[dict[str, Any]], ctx: Mapping[str, Any],
             limit: int = MAX_ITEMS_PER_RUN) -> list[dict[str, Any]]:
    """Process one item, then fetch the next, until none is executable here."""
    new: list[dict[str, Any]] = []
    tried: set[str] = set()
    while len(new) < limit:
        item = next_item(items, receipts + new, tried)
        if item is None:
            break
        tried.add(item["id"])
        try:
            result = HANDLERS[item["runner_handler"]](item, ctx)
        except Exception as exc:  # a handler fault is an ATTEMPTED receipt, never DONE
            result = {"state": "ATTEMPTED", "cause": "HANDLER_FAULT", "findings": {"error": f"{type(exc).__name__}: {exc}"[:400]}}
        new.append({"schema": RECEIPT_SCHEMA, "item_id": item["id"], "item_digest": item_digest(item),
                    "handler": item["runner_handler"], "state": result["state"], "cause": result["cause"],
                    "findings": result.get("findings", {}), "run_id": ctx.get("run_id"),
                    "main_sha": ctx.get("main_sha"), "observed_at": _now()})
    return new


def load_carry(path: pathlib.Path | None) -> list[dict[str, Any]]:
    if path is None or not path.is_file():
        return []
    data = json.loads(path.read_text())
    if data.get("schema") != CARRY_SCHEMA or not isinstance(data.get("receipts"), list):
        raise ValueError("malformed carried receipts")
    return data["receipts"]


def summarize(items: Sequence[Mapping[str, Any]], receipts: Sequence[Mapping[str, Any]], new: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    view = overlay(items, receipts)
    sel = selector.select(view)
    return {"processed": [{"id": r["item_id"], "state": r["state"], "cause": r["cause"]} for r in new],
            "done": sorted(valid_done(items, receipts)),
            "dispatch_after": sel["dispatch"], "surfaced": sel["surfaced"], "counts": sel["counts"]}


def main(argv: Sequence[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--backlog", type=pathlib.Path, default=pathlib.Path(selector.DEFAULT_BACKLOG))
    ap.add_argument("--carry", type=pathlib.Path)
    ap.add_argument("--output", type=pathlib.Path, required=True)
    args = ap.parse_args(argv)
    # recovery obligations come from the registry next to the backlog's repository
    items = selector.load(str(args.backlog)) + recovery_items(
        args.backlog.resolve().parents[1] / "state" / "autonomy" / "EXECUTION_CAPABILITIES_V1.json")
    carried = load_carry(args.carry)
    ctx = {"repository": os.environ.get("GITHUB_REPOSITORY", ""), "run_id": os.environ.get("GITHUB_RUN_ID"),
           "main_sha": os.environ.get("GITHUB_SHA")}
    new = run_loop(items, carried, ctx)
    receipts = carried + new
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "receipts.json").write_text(json.dumps({"schema": CARRY_SCHEMA, "receipts": receipts},
                                                         indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    summary = summarize(items, receipts, new)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
