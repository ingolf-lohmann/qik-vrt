#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Property-based qualification of Consolidate(Scale(S)) == S."""
import importlib.util
import os
import random
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOL = os.path.join(_HERE, "..", "tools", "qikvrt_reconfiguration_invariant.py")
_spec = importlib.util.spec_from_file_location("qikvrt_reconfiguration_invariant", _TOOL)
ri = importlib.util.module_from_spec(_spec)
# Register before exec so @dataclass can resolve the module (frozen dataclasses
# look up cls.__module__ in sys.modules during decoration).
sys.modules[_spec.name] = ri
_spec.loader.exec_module(ri)


def _sample_state():
    return ri.State(
        payload={"a": "1", "b": "2"},
        machine_state={"pc": 4096, "sr": {"flags": [1, 0, 1]}},
        obligations=frozenset({("eff1", 2, "n7"), ("eff2", 2, "n8")}),
        causal_edges=frozenset({("eff1", "eff2")}),
        evidences=frozenset({("eff1", "a" * 64)}),
    )


class RoundTripTests(unittest.TestCase):
    def test_identity_rr1_single_node(self):
        rng = random.Random(1)
        s = _sample_state()
        self.assertTrue(ri.invariant_holds(s, num_nodes=1, replication_factor=1, rng=rng))

    def test_elements_roundtrip_reconstructs_state(self):
        s = _sample_state()
        self.assertEqual(ri.from_elements(ri.elements(s)).canonical(), s.canonical())

    def test_empty_state_preserved(self):
        rng = random.Random(2)
        s = ri.State()
        self.assertTrue(ri.invariant_holds(s, num_nodes=3, replication_factor=2, rng=rng))

    def test_order_independent_equality(self):
        # canonical() must not depend on insertion order
        s1 = ri.State(payload={"a": "1", "b": "2"})
        s2 = ri.State(payload={"b": "2", "a": "1"})
        self.assertEqual(s1.canonical(), s2.canonical())


class ConservationTests(unittest.TestCase):
    def test_replicated_survives_single_node_loss(self):
        rng = random.Random(3)
        s = _sample_state()
        dist = ri.scale(s, num_nodes=4, replication_factor=2, rng=rng)
        # every element on 2 nodes -> dropping any single node still consolidates
        for drop in range(4):
            res = ri.consolidate(dist, dropped_nodes=[drop])
            self.assertTrue(res.ok, "dropping node %d lost data under RF=2" % drop)
            self.assertEqual(res.state.canonical(), s.canonical())

    def test_unique_element_on_dropped_node_is_detected_loss(self):
        s = _sample_state()
        # RF=1 assignment: put one obligation alone on node 1, rest on node 0
        els = list(ri.elements(s))
        assignment = {}
        lone = next(e for e in els if e[0] == "obl")
        for e in els:
            assignment[e] = [1] if e == lone else [0]
        dist = ri.scale_with_assignment(s, assignment, num_nodes=2)
        res = ri.consolidate(dist, dropped_nodes=[1])
        self.assertFalse(res.ok)
        self.assertEqual(res.status, ri.CONSERVATION_VIOLATION)
        self.assertGreaterEqual(res.missing, 1)

    def test_inadmissible_placement_nowhere_is_violation(self):
        s = _sample_state()
        els = list(ri.elements(s))
        # assign all but one element; one element placed nowhere (loss at scale time)
        assignment = {e: [0] for e in els[1:]}
        dist = ri.scale_with_assignment(s, assignment, num_nodes=1)
        res = ri.consolidate(dist)
        self.assertFalse(res.ok)
        self.assertEqual(res.status, ri.CONSERVATION_VIOLATION)

    def test_no_obligation_lost_or_duplicated_after_roundtrip(self):
        rng = random.Random(4)
        s = _sample_state()
        dist = ri.scale(s, num_nodes=5, replication_factor=3, rng=rng)
        res = ri.consolidate(dist)
        self.assertEqual(res.state.obligations, s.obligations)
        self.assertEqual(len(res.state.obligations), len(s.obligations))

    def test_cross_shard_causal_edge_preserved(self):
        rng = random.Random(5)
        s = _sample_state()
        dist = ri.scale(s, num_nodes=4, replication_factor=1, rng=rng)
        res = ri.consolidate(dist)
        self.assertIn(("eff1", "eff2"), res.state.causal_edges)


class CompositionTests(unittest.TestCase):
    def test_sequence_of_scale_consolidate_preserves_state(self):
        rng = random.Random(6)
        s = _sample_state()
        cur = s
        for _ in range(8):
            n = rng.randint(1, 6)
            rf = rng.randint(1, n)
            dist = ri.scale(cur, n, rf, rng)
            res = ri.consolidate(dist)
            self.assertTrue(res.ok)
            cur = res.state
        self.assertEqual(cur.canonical(), s.canonical())


class ModelBasedTests(unittest.TestCase):
    def test_random_admissible_reconfigurations_preserve_state(self):
        rng = random.Random(20261222)
        for _ in range(400):
            n = rng.randint(1, 6)
            rf = rng.randint(1, n)
            st = ri._random_state(rng)
            self.assertTrue(
                ri.invariant_holds(st, n, rf, rng),
                "invariant failed for n=%d rf=%d" % (n, rf),
            )

    def test_self_check_all_hold(self):
        held, trials = ri._self_check(trials=150)
        self.assertEqual(held, trials)


if __name__ == "__main__":
    unittest.main(verbosity=2)
