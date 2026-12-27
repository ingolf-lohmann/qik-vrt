#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the Hybrid Logical Clock: monotonicity, causality, total order, drift."""
import importlib.util
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_hybrid_logical_clock.py")
_spec = importlib.util.spec_from_file_location("qikvrt_hybrid_logical_clock", _TOOL)
hlc = importlib.util.module_from_spec(_spec)
# Register before exec so the ordered @dataclass can resolve its module.
sys.modules["qikvrt_hybrid_logical_clock"] = hlc
_spec.loader.exec_module(hlc)


class FakeClock:
    def __init__(self, t=1000):
        self.t = t

    def __call__(self):
        return self.t


class TestHLC(unittest.TestCase):
    def test_local_monotonic_increasing(self):
        clk = FakeClock(1000)
        c = hlc.HybridLogicalClock("A", clock=clk)
        s1 = c.local()
        s2 = c.local()  # same physical time -> counter advances
        self.assertEqual(s1.l, 1000)
        self.assertEqual(s1.c, 0)
        self.assertEqual(s2.l, 1000)
        self.assertEqual(s2.c, 1)
        self.assertLess(s1, s2)

    def test_physical_advance_resets_counter(self):
        clk = FakeClock(1000)
        c = hlc.HybridLogicalClock("A", clock=clk)
        c.local()
        c.local()
        clk.t = 2000
        s = c.local()
        self.assertEqual(s.l, 2000)
        self.assertEqual(s.c, 0)

    def test_causality_send_before_recv(self):
        ca = hlc.HybridLogicalClock("A", clock=FakeClock(1000))
        cb = hlc.HybridLogicalClock("B", clock=FakeClock(900))  # B slightly behind
        sent = ca.send()
        got = cb.recv(sent)
        self.assertLess(sent, got, "receive must be ordered after the send it merges")
        # B adopts the higher physical component despite its lagging clock
        self.assertEqual(got.l, 1000)
        self.assertEqual(got.c, sent.c + 1)

    def test_recv_equal_physical_takes_max_counter_plus_one(self):
        ca = hlc.HybridLogicalClock("A", clock=FakeClock(1000))
        cb = hlc.HybridLogicalClock("B", clock=FakeClock(1000))
        ca.local(); ca.local(); ca.local()      # A at c=2
        remote = ca.send()                        # l=1000 c=3
        cb.local()                                # B l=1000 c=0
        got = cb.recv(remote)                     # max(0,3)+1 = 4
        self.assertEqual(got.l, 1000)
        self.assertEqual(got.c, 4)

    def test_total_order_stable_with_node_tiebreak(self):
        s1 = hlc.Stamp(1000, 0, "A")
        s2 = hlc.Stamp(1000, 0, "B")
        s3 = hlc.Stamp(1000, 1, "A")
        self.assertEqual([s.encode() for s in hlc.total_order([s3, s2, s1])],
                         [s1.encode(), s2.encode(), s3.encode()])

    def test_encode_decode_roundtrip(self):
        s = hlc.Stamp(1734950400000, 7, "nodeX")
        self.assertEqual(hlc.Stamp.decode(s.encode()), s)

    def test_drift_suspect_flags_peer_ahead(self):
        c = hlc.HybridLogicalClock("A", clock=FakeClock(1000), max_skew_ms=250)
        self.assertTrue(c.drift_suspect(hlc.Stamp(2000, 0, "B")))   # 1000ms ahead
        self.assertFalse(c.drift_suspect(hlc.Stamp(1100, 0, "B")))  # within skew

    def test_drift_tracked(self):
        clk = FakeClock(5000)
        c = hlc.HybridLogicalClock("A", clock=clk)
        c.local()
        c.recv(hlc.Stamp(5300, 0, "B"))  # adopts l=5300 while pt=5000 -> drift 300
        self.assertGreaterEqual(c.max_drift_ms, 300)


if __name__ == "__main__":
    unittest.main()
