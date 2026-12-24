#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only go-live preflight, including negative cases.

Classification is a pure function of observations, so readiness, blocking,
unknown and failure paths are tested without any network. A guard test asserts
the tool contains no DNS-mutation, credential, or commit path.
"""
import importlib.util
import os
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_golive_preflight.py")
_spec = importlib.util.spec_from_file_location("qikvrt_golive_preflight", _TOOL)
pf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pf)


def _obs(**over):
    o = {
        "host": "raumzeitterminal.de",
        "observed_at": "2026-12-22T00:00:00Z",
        "dns": {"a": ["217.160.0.52"], "aaaa": ["2001:8d8:100f:f000::205"]},
        "tls_public": {"ok": True, "not_after": "Jan 21 2027", "subject": "raumzeitterminal.de"},
        "http_public": {"status": 200, "sha256": "deadbeef", "bytes": 10, "content_matches": True},
        "vantage_attested": True,  # positive tests represent an attested un-proxied vantage
    }
    o.update(over)
    return o


class TestClassification(unittest.TestCase):
    def _verdict(self, obs):
        return pf.classify(obs)["rollup"]["verdict"]

    def test_all_good_is_ready(self):
        self.assertEqual(self._verdict(_obs()), pf.READY)

    def test_http_525_blocks(self):
        r = pf.classify(_obs(http_public={"status": 525, "class": "HTTP_ERROR"}))
        self.assertEqual(r["rollup"]["verdict"], pf.BLOCKED)
        h = {c["id"]: c for c in r["checks"]}["http_public"]
        self.assertEqual(h["reason_code"], "HTTP_525_ORIGIN_TLS")

    def test_content_mismatch_blocks(self):
        obs = _obs(http_public={"status": 200, "sha256": "x", "content_matches": False})
        self.assertEqual(self._verdict(obs), pf.BLOCKED)

    def test_tls_cert_invalid_blocks(self):
        obs = _obs(tls_public={"ok": False, "class": "TLS_CERT_INVALID", "error": "bad"})
        self.assertEqual(self._verdict(obs), pf.BLOCKED)

    def test_no_http_response_is_unknown(self):
        obs = _obs(http_public={"status": None, "class": "NETWORK_OR_TLS", "error": "egress"})
        # content_binding also becomes unknown; nothing blocked -> UNKNOWN
        self.assertEqual(self._verdict(obs), pf.UNKNOWN)

    def test_dns_unresolved_is_unknown(self):
        obs = _obs(dns={"error": "gaierror"}, http_public={"status": 200, "sha256": "d", "content_matches": True})
        self.assertEqual(self._verdict(obs), pf.UNKNOWN)

    def test_dns_no_records_blocks(self):
        obs = _obs(dns={"a": [], "aaaa": []})
        self.assertEqual(self._verdict(obs), pf.BLOCKED)

    def test_provider_binding_is_owner_scope_noncritical(self):
        c = {x["id"]: x for x in pf.classify(_obs())["checks"]}["provider_binding"]
        self.assertEqual(c["status"], pf.UNKNOWN)
        self.assertFalse(c["critical"])
        self.assertEqual(c["reason_code"], "PROVIDER_BINDING_OWNER_SCOPE")

    def test_origin_direct_included_when_present(self):
        ids = {c["id"] for c in pf.classify(_obs(origin_direct={"ok": True})) ["checks"]}
        self.assertIn("origin_direct", ids)

    def test_rollup_never_mutates_dns(self):
        self.assertFalse(pf.classify(_obs())["rollup"]["mutates_dns"])

    def test_unverified_vantage_forbids_false_ready(self):
        # No proxy marker, but vantage NOT attested -> external claims stay UNKNOWN.
        r = pf.classify(_obs(vantage_attested=False))
        self.assertNotEqual(r["rollup"]["verdict"], pf.READY)
        self.assertEqual(r["rollup"]["path_integrity"], "UNVERIFIED")
        tainted = {c["id"]: c for c in r["checks"]}
        self.assertEqual(tainted["tls_public"]["status"], pf.UNKNOWN)
        self.assertEqual(tainted["tls_public"]["reason_code"], "OBSERVATION_PATH_UNVERIFIED")

    def test_attested_unproxied_vantage_can_be_ready(self):
        r = pf.classify(_obs(vantage_attested=True))
        self.assertEqual(r["rollup"]["verdict"], pf.READY)
        self.assertEqual(r["rollup"]["path_integrity"], "ESTABLISHED")

    def test_proxy_interception_forbids_false_ready(self):
        # Even with all raw observations good, a proxied vantage must not read READY.
        r = pf.classify(_obs(proxy_intercepted=True, vantage="proxied_untrusted"))
        self.assertNotEqual(r["rollup"]["verdict"], pf.READY)
        self.assertEqual(r["rollup"]["observation_vantage"], "proxied_untrusted")
        tainted = {c["id"]: c for c in r["checks"]}
        for cid in ("tls_public", "http_public", "content_binding"):
            self.assertEqual(tainted[cid]["status"], pf.UNKNOWN)
            self.assertEqual(tainted[cid]["reason_code"], "PROXY_INTERCEPTION")

    def test_cas_digest_deterministic(self):
        r = pf.classify(_obs())
        self.assertEqual(pf.cas_digest(r), pf.cas_digest(r))


class TestNoMutationGuard(unittest.TestCase):
    def test_source_has_no_mutation_or_credential_path(self):
        # Target concrete mutation/credential MECHANISMS, not prose mentions.
        with open(_TOOL, encoding="utf-8") as fh:
            src = fh.read()
        for forbidden in ("IONOS_DNS_API_KEY", "GITHUB_TOKEN", "subprocess",
                          "requests", "workflow_dispatch", "/dispatches",
                          "method=\"POST\"", "method=\"PUT\"", "method=\"DELETE\"", "data="):
            self.assertNotIn(forbidden, src, f"preflight must not use: {forbidden}")
        # os.environ is read ONLY for benign proxy-vantage detection, never secrets.
        for line in src.splitlines():
            if "os.environ" in line:
                self.assertTrue(("HTTPS_PROXY" in line or "https_proxy" in line),
                                f"os.environ used for something other than proxy detection: {line.strip()}")


class TestCliRuns(unittest.TestCase):
    def test_main_json_runs_on_unresolvable_host(self):
        with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as fh:
            fh.write("x")
            ef = fh.name
        try:
            rc = pf.main(["qikvrt_golive_preflight.py", "--host", "invalid.invalid",
                          "--expect-file", ef, "--timeout", "1", "--json"])
        finally:
            os.unlink(ef)
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
