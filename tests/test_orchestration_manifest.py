#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Static qualification of the Swarm orchestration manifest vs. the contract.

Checks (no cluster) that stack.swarm.yaml realizes the scale/consolidate
contract: stateless services are replicated (>=2), stateful singletons are not
copy-replicated (==1), PostgreSQL has a primary/replica pair, restart policies
exist, the network is an overlay, and no static IPs survive. This qualifies the
orchestration envelope; the real cluster run / availability measurement is ops.
"""
import json
import os
import unittest

import yaml

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.join(_HERE, "..")
_STACK = os.path.join(_REPO, "deploy", "universal-terminal", "stack.swarm.yaml")
_CONTRACT = os.path.join(_REPO, "docs", "QIKVRT_SCALE_CONSOLIDATE_CONTRACT.json")


def _base_service(name):
    """Map a stack service to its contract service (strip the -replica partner)."""
    return name[:-len("-replica")] if name.endswith("-replica") else name


class OrchestrationManifestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(_STACK, encoding="utf-8") as fh:
            cls.stack = yaml.safe_load(fh)
        with open(_CONTRACT, encoding="utf-8") as fh:
            cls.contract = json.load(fh)["services"]
        cls.services = cls.stack["services"]

    def _class_of(self, stack_name):
        base = _base_service(stack_name)
        return self.contract.get(base, {}).get("class")

    def test_stateless_services_are_replicated(self):
        for name, spec in self.services.items():
            if self._class_of(name) == "STATELESS_REPLICABLE":
                replicas = spec["deploy"]["replicas"]
                self.assertGreaterEqual(replicas, 2, "%s must have >=2 replicas" % name)

    def test_stateful_singletons_are_not_copy_replicated(self):
        for name, spec in self.services.items():
            if self._class_of(name) == "STATEFUL_SINGLETON":
                self.assertEqual(spec["deploy"]["replicas"], 1,
                                 "%s is stateful and must stay a singleton" % name)

    def test_every_stateless_contract_service_is_present_and_scaled(self):
        present = set(self.services)
        for name, decl in self.contract.items():
            if decl["class"] == "STATELESS_REPLICABLE":
                self.assertIn(name, present, "stateless %s missing from stack" % name)
                self.assertGreaterEqual(self.services[name]["deploy"]["replicas"], 2)

    def test_postgres_has_primary_and_replica(self):
        self.assertIn("qikvrt-sqld", self.services)
        self.assertIn("qikvrt-sqld-replica", self.services)
        self.assertEqual(self.services["qikvrt-sqld"]["environment"]["QIKVRT_DB_ROLE"], "primary")
        self.assertEqual(self.services["qikvrt-sqld-replica"]["environment"]["QIKVRT_DB_ROLE"], "replica")

    def test_all_services_have_restart_policy(self):
        for name, spec in self.services.items():
            self.assertIn("restart_policy", spec["deploy"], "%s lacks restart_policy" % name)

    def test_network_is_overlay_and_no_static_ips(self):
        self.assertEqual(self.stack["networks"]["qikvrt_mesh"]["driver"], "overlay")
        for name, spec in self.services.items():
            nets = spec.get("networks")
            # must be a plain list (service-discovery), never a dict with ipv4_address
            self.assertIsInstance(nets, list, "%s uses non-list networks (static IP?)" % name)

    def test_stateful_services_declare_persistent_volumes(self):
        for name, spec in self.services.items():
            if self._class_of(name) == "STATEFUL_SINGLETON":
                self.assertTrue(spec.get("volumes"), "%s stateful but declares no volume" % name)

    def test_core_stateful_singletons_present(self):
        for name in ["qikvrt-universal-terminal", "qikvrt-mc68000", "qikvrt-smtpd",
                     "qikvrt-sshd", "qikvrt-mirror", "qikvrt-sqld"]:
            self.assertIn(name, self.services, "missing stateful service %s" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
