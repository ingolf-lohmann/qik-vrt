#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""TEMDD contract qualification of the virtual VPS (universal-terminal compose).

Qualifies the Infrastructure-as-Code definition as an event/contract model,
statically and without Docker: service topology, service modes vs. the
entrypoint's handled set, container hardening invariants, the mesh subnet
against the MC68000 policy contract, the virtual Mega ST (mc68000) service, and
loopback-only host exposure with public TLS gated behind an explicit profile.

This qualifies the definition. It is not a build or run of the stack, and not a
deployment. Bringing it up locally needs Docker+network on a runner; bringing it
up on the IONOS VPS is the owner's credentialed host step (see
deploy/universal-terminal/IONOS_DEPLOY_RUNBOOK.md).
"""
import json
import os
import re
import unittest

import yaml

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.join(_HERE, "..")
_COMPOSE = os.path.join(_REPO, "deploy", "universal-terminal", "compose.yaml")
_ENTRYPOINT = os.path.join(_REPO, "deploy", "universal-terminal", "service-entrypoint.sh")
_POLICY = os.path.join(_REPO, "policy", "QIKVRT_CLOUD_TRANSPUTER_V1.json")

# cap_add allowed per service beyond cap_drop:[ALL] (least privilege).
_ALLOWED_CAP_ADD = {
    "qikvrt-sshd": {"CHOWN", "DAC_OVERRIDE", "SETGID", "SETUID"},
    "qikvrt-sqld": {"CHOWN", "DAC_OVERRIDE", "SETGID", "SETUID"},
    "qikvrt-edge": {"NET_BIND_SERVICE"},
}


def _load_compose():
    with open(_COMPOSE, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _entrypoint_modes():
    with open(_ENTRYPOINT, "r", encoding="utf-8") as fh:
        text = fh.read()
    modes = set()
    for m in re.finditer(r"^\s*([a-z0-9]+(?:\|[a-z0-9]+)*)\)", text, re.MULTILINE):
        for tok in m.group(1).split("|"):
            modes.add(tok)
    return modes


def _qikvrt_services(compose):
    """Services that run the QIK-VRT image (exclude the external caddy edge)."""
    out = {}
    for name, spec in compose["services"].items():
        img = str(spec.get("image", ""))
        if "universal-terminal" in img or "QIKVRT_UNIVERSAL_TERMINAL_IMAGE" in img:
            out[name] = spec
    return out


class ComposeStructureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = _load_compose()
        cls.services = cls.c["services"]
        cls.qikvrt = _qikvrt_services(cls.c)
        cls.modes = _entrypoint_modes()
        with open(_POLICY, "r", encoding="utf-8") as fh:
            cls.policy = json.load(fh)

    def test_core_services_present(self):
        for name in ["qikvrt-universal-terminal", "qikvrt-gateway", "qikvrt-mc68000",
                     "qikvrt-sshd", "qikvrt-sqld", "qikvrt-dnsd", "qikvrt-smtpd",
                     "qikvrt-snmpd", "qikvrt-mirror"]:
            self.assertIn(name, self.services, "missing service %s" % name)

    def test_every_service_mode_is_handled_by_entrypoint(self):
        for name, spec in self.qikvrt.items():
            env = spec.get("environment", {})
            mode = env.get("QIKVRT_SERVICE_MODE") if isinstance(env, dict) else None
            self.assertIsNotNone(mode, "%s has no QIKVRT_SERVICE_MODE" % name)
            self.assertIn(mode, self.modes,
                          "%s mode %r not handled by service-entrypoint.sh" % (name, mode))

    def test_hardening_invariants(self):
        for name, spec in self.qikvrt.items():
            self.assertIs(spec.get("read_only"), True, "%s not read_only" % name)
            self.assertIn("ALL", spec.get("cap_drop", []), "%s cap_drop lacks ALL" % name)
            self.assertIn("no-new-privileges:true", spec.get("security_opt", []),
                          "%s lacks no-new-privileges" % name)
            extra = set(spec.get("cap_add", []) or [])
            self.assertLessEqual(extra, _ALLOWED_CAP_ADD.get(name, set()),
                                 "%s has unexpected cap_add %s" % (name, extra))

    def test_mesh_subnet_matches_mc68000_policy(self):
        subnet = self.c["networks"]["qikvrt_mesh"]["ipam"]["config"][0]["subnet"]
        gateway = self.c["networks"]["qikvrt_mesh"]["ipam"]["config"][0]["gateway"]
        self.assertEqual(subnet, self.policy["ip_bootstrap"]["subnet"])
        self.assertEqual(gateway, "10.73.0.1")

    def test_mc68000_service_is_the_virtual_mega_st(self):
        m = self.services["qikvrt-mc68000"]
        self.assertEqual(m["environment"]["QIKVRT_SERVICE_MODE"], "m68k")
        self.assertEqual(m["environment"]["QIKVRT_BOOTSTRAP_SERVER_IP"], "10.73.0.1")

    def test_static_ips_unique_and_in_subnet(self):
        seen = {}
        for name, spec in self.services.items():
            nets = spec.get("networks", {})
            if isinstance(nets, dict):
                conf = nets.get("qikvrt_mesh")
                if isinstance(conf, dict) and "ipv4_address" in conf:
                    ip = conf["ipv4_address"]
                    self.assertTrue(ip.startswith("10.73.0."), "%s ip not in subnet" % name)
                    self.assertNotIn(ip, seen, "duplicate ip %s (%s, %s)" % (ip, name, seen.get(ip)))
                    seen[ip] = name

    def test_host_ports_bind_loopback_only_for_qikvrt_services(self):
        for name, spec in self.qikvrt.items():
            for p in spec.get("ports", []) or []:
                self.assertTrue(str(p).startswith("127.0.0.1:"),
                                "%s publishes non-loopback port %r" % (name, p))

    def test_public_tls_edge_is_profile_gated(self):
        edge = self.services.get("qikvrt-edge")
        self.assertIsNotNone(edge)
        self.assertIn("public-tls", edge.get("profiles", []),
                      "public TLS edge must be gated behind the public-tls profile")
        # It is the only service permitted to publish 80/443.
        pub = [str(p) for p in edge.get("ports", [])]
        self.assertTrue(any(p.startswith("80:") or p.startswith("443:") for p in pub))


if __name__ == "__main__":
    unittest.main(verbosity=2)
