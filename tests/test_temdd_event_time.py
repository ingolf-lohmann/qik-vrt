# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""HLC time side-channel on the TEMDD ledger: stamping, determinism, seal-safety.

Every appended event gets a Hybrid Logical Clock stamp in a SEPARATE table, so
the sealed events journal and its frontier are unchanged. A deterministic clock
gives reproducible proper-time ("superdeterminism") sequences; the native
journal is never altered.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import qikvrt_temdd_event_ledger as m


def _subject():
    return {'repository': 'ingolf-lohmann/qik-vrt', 'pr': 447, 'head': 'a' * 40, 'tree': 'b' * 40}


def _event(nid, kind='OBSERVE'):
    return {'schema': m.SCHEMA, 'kind': kind, 'subject': _subject(),
            'provenance': {'source': 'transputer', 'native_event_id': nid},
            'observed_at': '2026-12-23T00:00:00Z', 'message': 'time fixture', 'payload': {}}


def _seq(receipt):
    return int(receipt['id'].split(':')[1])


class Stepped:
    """Deterministic monotone clock: base, base+step, base+2*step, ..."""
    def __init__(self, base=1_000_000, step=1000):
        self.t, self.step = base, step

    def __call__(self):
        v = self.t
        self.t += self.step
        return v


class Constant:
    def __init__(self, v=1_000_000):
        self.v = v

    def __call__(self):
        return self.v


class EventTimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def _dir(self, name):
        return Path(self.temp.name) / name

    def test_every_append_is_stamped_and_monotone(self):
        led = m.Ledger(self._dir('a'), _subject())
        self.addCleanup(led.close)
        r1 = led.append(_event('e1'))
        r2 = led.append(_event('e2'))
        s1 = led.event_hlc(_seq(r1))
        s2 = led.event_hlc(_seq(r2))
        self.assertIsNotNone(s1)
        self.assertIsNotNone(s2)
        self.assertLess(_key(s1), _key(s2), "stamps must be strictly increasing")

    def test_events_rows_unchanged_and_frontier_validates(self):
        led = m.Ledger(self._dir('b'), _subject())
        self.addCleanup(led.close)
        led.append(_event('e1'))
        row = led.db.execute('SELECT * FROM events ORDER BY seq').fetchone()
        self.assertEqual(len(row), 7, "events row must keep its original 7 columns (no hlc leak)")
        # Sealed streaming frontier still validates with the side-channel present.
        self.assertRegex(led.history_frontier(), r'[0-9a-f]{64}')

    def test_constant_clock_counter_breaks_ties(self):
        led = m.Ledger(self._dir('c'), _subject(), hlc_clock=Constant(1_000_000))
        self.addCleanup(led.close)
        r1 = led.append(_event('e1'))
        r2 = led.append(_event('e2'))
        l1, c1, _ = led.event_hlc(_seq(r1)).split('.')
        l2, c2, _ = led.event_hlc(_seq(r2)).split('.')
        self.assertEqual(l1, l2)
        self.assertEqual(int(c2), int(c1) + 1)

    def test_deterministic_mode_is_reproducible(self):
        # Two independent stores, same subject + same deterministic clock -> identical
        # proper-time sequence (reproducible Eigenzeit / superdeterminism mode).
        seqs = []
        for name in ('d1', 'd2'):
            led = m.Ledger(self._dir(name), _subject(), hlc_clock=Stepped())
            r1 = led.append(_event('e1'))
            r2 = led.append(_event('e2'))
            r3 = led.append(_event('e3'))
            # node id derives from the random epoch; compare the (l, c) prefix only.
            seqs.append([led.event_hlc(_seq(r)).rsplit('.', 1)[0] for r in (r1, r2, r3)])
            led.close()
        self.assertEqual(seqs[0], seqs[1], "deterministic clock must reproduce the proper-time sequence")

    def test_idempotent_reappend_keeps_same_stamp(self):
        led = m.Ledger(self._dir('e'), _subject())
        self.addCleanup(led.close)
        r1 = led.append(_event('e1'))
        again = led.append(_event('e1'))  # identical native event id -> idempotent
        self.assertEqual(r1, again)
        self.assertEqual(led.event_hlc(_seq(r1)), led.event_hlc(_seq(again)))


def _key(stamp):
    l, c, node = stamp.split('.')
    return (int(l), int(c), node)


if __name__ == '__main__':
    unittest.main()
