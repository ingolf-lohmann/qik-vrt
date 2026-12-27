#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the refinement-conformance harness (α ∘ δ_phys = δ_virt ∘ α)."""
import importlib.util
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOL = os.path.join(_HERE, "..", "tools", "qikvrt_refinement_conformance.py")
_spec = importlib.util.spec_from_file_location("qikvrt_refinement_conformance", _TOOL)
rc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rc)


class HarnessTests(unittest.TestCase):
    def test_two_independent_impls_are_equivalent(self):
        cases = rc.generate_corpus(n=500, seed=1)
        r = rc.verify_refinement(cases, rc.delta_ref, rc.delta_virt, rc.alpha_identity)
        self.assertEqual(r["verdict"], rc.EQUIVALENT, r)
        self.assertEqual(r["checked"], 500)

    def test_divergence_is_detected(self):
        def buggy(state, instr):
            s = rc.delta_ref(state, instr)
            if instr[0] == "ADD":  # intentionally drop the overflow flag
                s["flags"]["V"] = 0
            return s
        # A corpus containing ADD overflow cases must expose the bug.
        cases = rc.generate_corpus(n=500, seed=7)
        r = rc.verify_refinement(cases, rc.delta_ref, buggy, rc.alpha_identity)
        self.assertEqual(r["verdict"], rc.DIVERGENCE)
        self.assertIn("first_mismatch", r)

    def test_oracle_unavailable_is_fail_closed(self):
        cases = rc.generate_corpus(n=10)
        self.assertEqual(
            rc.verify_refinement(cases, None, rc.delta_virt, rc.alpha_identity)["verdict"],
            rc.ORACLE_UNAVAILABLE)
        self.assertEqual(
            rc.verify_refinement(cases, rc.delta_ref, None, rc.alpha_identity)["verdict"],
            rc.ORACLE_UNAVAILABLE)

    def test_empty_corpus(self):
        self.assertEqual(
            rc.verify_refinement([], rc.delta_ref, rc.delta_virt, rc.alpha_identity)["verdict"],
            rc.EMPTY_CORPUS)

    def test_add_overflow_edge_semantics_match(self):
        # 0x7FFFFFFF + 1 -> signed overflow, N set, V set, no carry
        st = rc.new_state([1, 0x7FFFFFFF])  # D0=1, D1=0x7FFFFFFF
        instr = ("ADD", 0, 1)  # D1 = D1 + D0
        a = rc.delta_ref(st, instr)
        b = rc.delta_virt(st, instr)
        self.assertEqual(a["D"], b["D"])
        self.assertEqual(a["flags"], b["flags"])
        self.assertEqual(a["D"][1], 0x80000000)
        self.assertEqual(a["flags"]["V"], 1)
        self.assertEqual(a["flags"]["C"], 0)
        self.assertEqual(a["flags"]["N"], 1)

    def test_sub_borrow_edge_semantics_match(self):
        st = rc.new_state([1, 0])  # D0=1, D1=0
        instr = ("SUB", 0, 1)  # D1 = D1 - D0 = -1 -> 0xFFFFFFFF, carry(borrow)=1
        a = rc.delta_ref(st, instr)
        b = rc.delta_virt(st, instr)
        self.assertEqual(a, b)
        self.assertEqual(a["D"][1], 0xFFFFFFFF)
        self.assertEqual(a["flags"]["C"], 1)
        self.assertEqual(a["flags"]["N"], 1)

    def test_moveq_sign_extends(self):
        st = rc.new_state()
        instr = ("MOVEQ", 0x80, 3)  # negative immediate -> sign-extend
        a = rc.delta_ref(st, instr)
        b = rc.delta_virt(st, instr)
        self.assertEqual(a["D"][3], 0xFFFFFF80)
        self.assertEqual(a, b)

    def test_alpha_is_applied_on_both_sides(self):
        # A projecting alpha that drops D7 must not break commutation for ops
        # that never read/write D7.
        def alpha_drop_d7(state):
            s = rc._copy(state)
            s["D"][7] = 0
            return s
        cases = [(rc.new_state([i for i in range(8)]), ("ADD", 0, 1))]
        r = rc.verify_refinement(cases, rc.delta_ref, rc.delta_virt, alpha_drop_d7)
        self.assertEqual(r["verdict"], rc.EQUIVALENT)

    def test_run_self_test_equivalent_and_not_production_proof(self):
        r = rc.run()
        self.assertEqual(r["verdict"], rc.EQUIVALENT)
        self.assertFalse(r["proves_production_refinement"])

    def test_main_exit_code(self):
        self.assertEqual(rc.main(["--cases", "50"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
