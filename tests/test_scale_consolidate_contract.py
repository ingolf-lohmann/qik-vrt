#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""TEMDD contract: bind Consolidate(Scale(S)) ≡ S to the real service topology.

Checks (statically, no Docker) that the scale/consolidate contract is consistent
with the universal-terminal compose definition: every service is classified, the
class matches the persistent-volume rule, and the declared state carriers equal
the compose's persistent named volumes. This qualifies the design; it is not a
running HA cluster or a production proof of lossless consolidation.
"""
import importlib.util
import json
import os
import unittest

import yaml

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.join(_HERE, "..")
_COMPOSE = os.path.join(_REPO, "deploy", "universal-terminal", "compose.yaml")
_CONTRACT = os.path.join(_REPO, "docs", "QIKVRT_SCALE_CONSOLIDATE_CONTRACT.json")

# reuse the abstract invariant model
_spec = importlib.util.spec_from_file_location(
    "qikvrt_reconfiguration_invariant",
    os.path.join(_REPO, "tools", "qikvrt_reconfiguration_invariant.py"))
ri = importlib.util.module_from_spec(_spec)
import sys
sys.modules[_spec.name] = ri
_spec.loader.exec_module(ri)


def _persistent_volumes(service_spec, named_volumes):
    out = []
    for v in (service_spec.get("volumes") or []):
        src = str(v).split(":", 1)[0]
        if src in named_volumes:
            out.append(src)
    return out


class ScaleConsolidateContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compose = yaml.safe_load(open(_COMPOSE, encoding="utf-8"))
        cls.contract = json.load(open(_CONTRACT, encoding="utf-8"))
        cls.named = set((cls.compose.get("volumes") or {}).keys())
        cls.services = cls.compose["services"]

    def test_every_service_is_classified(self):
        for name in self.services:
            self.assertIn(name, self.contract["services"], "unclassified service %s" % name)

    def test_class_matches_persistent_volume_rule(self):
        for name, spec in self.services.items():
            vols = _persistent_volumes(spec, self.named)
            decl = self.contract["services"][name]
            expected = "STATEFUL_SINGLETON" if vols else "STATELESS_REPLICABLE"
            self.assertEqual(decl["class"], expected,
                             "%s: class %s but persistent volumes %s" % (name, decl["class"], vols))

    def test_state_carriers_equal_compose_persistent_volumes(self):
        for name, spec in self.services.items():
            vols = sorted(_persistent_volumes(spec, self.named))
            decl = sorted(self.contract["services"][name]["state_carriers"])
            self.assertEqual(decl, vols, "%s state_carriers mismatch" % name)

    def test_S_is_union_of_stateful_carriers(self):
        # The invariant's S corresponds exactly to the stateful state carriers.
        from_contract = set()
        for s in self.contract["services"].values():
            from_contract.update(s["state_carriers"])
        from_compose = set()
        for name, spec in self.services.items():
            from_compose.update(_persistent_volumes(spec, self.named))
        self.assertEqual(from_contract, from_compose)

    def test_scaling_stateless_adds_no_state_element(self):
        # Model tie-in: replicate the STATELESS set, consolidate, S preserved.
        import random
        rng = random.Random(73)
        # S = one element per stateful carrier (payload stand-ins)
        carriers = sorted({c for s in self.contract["services"].values()
                           for c in s["state_carriers"]})
        state = ri.State(payload={c: "v" for c in carriers})
        # scale across N nodes with replication, consolidate -> must equal S
        dist = ri.scale(state, num_nodes=5, replication_factor=2, rng=rng)
        res = ri.consolidate(dist)
        self.assertTrue(res.ok)
        self.assertEqual(res.state.canonical(), state.canonical())

    def test_stateless_services_have_no_carriers_and_stateful_have_some(self):
        for name, decl in self.contract["services"].items():
            if decl["class"] == "STATELESS_REPLICABLE":
                self.assertEqual(decl["state_carriers"], [])
            else:
                self.assertTrue(decl["state_carriers"], "%s stateful but no carriers" % name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
