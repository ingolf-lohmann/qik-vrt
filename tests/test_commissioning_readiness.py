#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only virtual VPS commissioning readiness probe.

Asserts structural invariants and repository-derived (environment-independent)
checks only, so the same probe turns green on a properly provisioned host
instead of being pinned to this rehearsal workspace.
"""
import importlib.util
import json
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_commissioning_readiness.py")
_spec = importlib.util.spec_from_file_location("qikvrt_commissioning_readiness", _TOOL)
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)


class TestStructure(unittest.TestCase):
    def setUp(self):
        self.result = cr.run_all()

    def test_schema_and_shape(self):
        self.assertEqual(self.result["schema"], "qikvrt_commissioning_readiness_v1")
        self.assertIn("checks", self.result)
        self.assertIn("rollup", self.result)
        for c in self.result["checks"]:
            self.assertEqual(set(c), {"id", "status", "reason_code", "detail", "critical"})
            self.assertIn(c["status"], (cr.READY, cr.BLOCKED, cr.INFO))

    def test_rollup_is_consistent(self):
        r = self.result["rollup"]
        self.assertIsInstance(r["live_commissioning_ready"], bool)
        crit_blocked = [c["id"] for c in self.result["checks"]
                        if c["critical"] and c["status"] == cr.BLOCKED]
        self.assertEqual(sorted(r["critical_blockers"]), sorted(crit_blocked))
        self.assertEqual(r["live_commissioning_ready"], not crit_blocked)

    def test_json_mode_runs(self):
        rc = cr.main(["qikvrt_commissioning_readiness.py", "--json"])
        self.assertEqual(rc, 0)


class TestRepositoryDerivedChecks(unittest.TestCase):
    def test_rest_localhost_guard_ready(self):
        c = cr.check_rest_localhost_guard()
        self.assertEqual(c["status"], cr.READY, "localhost/SSO hold guard must be present in REST source")

    def test_sso_flags_mirror_policy_file(self):
        pol = json.loads(cr.SSO_POLICY.read_text(encoding="utf-8"))
        enforced = bool(pol["implementation_status"]["digital_twin_rest_sso_enforced"])
        checks = {c["id"]: c for c in cr.check_sso_policy_bindings()}
        expect = cr.READY if enforced else cr.BLOCKED
        self.assertEqual(checks["sso_enforced"]["status"], expect)

    def test_edge_public_contract_detected(self):
        c = cr.check_edge_public_contract()
        self.assertEqual(c["reason_code"], "EDGE_PUBLIC_TLS_DEFINED")


if __name__ == "__main__":
    unittest.main()
