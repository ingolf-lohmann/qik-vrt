#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the host/m68k witness-equivalence refinement tool."""
import importlib.util
import os
import shutil
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOL = os.path.join(_HERE, "..", "tools", "qikvrt_m68k_witness_equivalence.py")
_spec = importlib.util.spec_from_file_location("qikvrt_m68k_witness_equivalence", _TOOL)
we = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(we)

_EXPECTED_CONTRACT = [
    "D0_BOUNDARY_CODES=0,1,2,3",
    "D0_BINARY_WEIGHTS=1,2",
    "D0_COMPOSITION_3=1+2",
    "NEXT_ORTHOGONAL_WEIGHT=4",
    "EFFECT_ACK_CODES=0,1,2,3,4",
    "EFFECT_ACK_REGISTER=D4",
    "OVERLAY_BANKS=4",
    "ORDINARY_RELEASE=EFFECT_ACK_DONE_ONLY",
]
_HOST_OUT = "ARCH=NON_M68K\n" + "\n".join(_EXPECTED_CONTRACT) + "\n"
_M68K_OUT = "ARCH=MC68000_FAMILY\n" + "\n".join(_EXPECTED_CONTRACT) + "\n"


class ProjectionTests(unittest.TestCase):
    def test_alpha_drops_arch_banner_only(self):
        self.assertEqual(we.project(_HOST_OUT), _EXPECTED_CONTRACT)
        self.assertEqual(we.project(_M68K_OUT), _EXPECTED_CONTRACT)
        # Different arch banner, identical contract under alpha:
        self.assertEqual(we.project(_HOST_OUT), we.project(_M68K_OUT))


class CompareTests(unittest.TestCase):
    def test_equivalent_when_projected_equal_and_rc0(self):
        self.assertEqual(we.compare(_HOST_OUT, 0, _M68K_OUT, 0)["verdict"], we.EQUIVALENT)

    def test_divergence_on_contract_difference(self):
        bad = _M68K_OUT.replace("OVERLAY_BANKS=4", "OVERLAY_BANKS=8")
        r = we.compare(_HOST_OUT, 0, bad, 0)
        self.assertEqual(r["verdict"], we.DIVERGENCE)
        self.assertEqual(r["reason"], "contract output differs")

    def test_divergence_on_nonzero_exit(self):
        self.assertEqual(we.compare(_HOST_OUT, 0, _M68K_OUT, 10)["verdict"], we.DIVERGENCE)

    def test_exit_codes_bound_to_verdict(self):
        self.assertEqual(we._EXIT[we.EQUIVALENT], 0)
        self.assertEqual(we._EXIT[we.DIVERGENCE], 2)
        self.assertEqual(we._EXIT[we.M68K_TOOLCHAIN_UNAVAILABLE], 2)


class HostLegTests(unittest.TestCase):
    def test_host_leg_builds_runs_and_emits_expected_contract(self):
        if shutil.which("gcc") is None:
            self.skipTest("no host gcc")
        repo = os.path.join(_HERE, "..")
        src = os.path.join(repo, we.PROBE)
        report = we.run(src=src)
        # Host leg must have run and produced the exact contract under alpha.
        self.assertIn("host", report, report)
        self.assertEqual(report["host"]["rc"], 0)
        self.assertEqual(report["host"]["contract"], _EXPECTED_CONTRACT)
        # Without the cross toolchain the verdict is the fail-closed unavailable;
        # with it, a real EQUIVALENT/DIVERGENCE. Both are acceptable here.
        self.assertIn(report["verdict"],
                      (we.EQUIVALENT, we.DIVERGENCE, we.M68K_TOOLCHAIN_UNAVAILABLE))
        self.assertFalse(report["proves_production_refinement"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
