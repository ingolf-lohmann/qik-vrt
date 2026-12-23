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

    # --- A4: cross-node receive semantics ---

    def test_inbound_hlc_merge_preserves_cross_node_causality(self):
        # Local clock is modest; a remote event is far ahead. Receiving it must
        # lift our stamp strictly above the remote one (a -> b => HLC(a) < HLC(b)).
        led = m.Ledger(self._dir('r'), _subject(), hlc_clock=Constant(1_000_000))
        self.addCleanup(led.close)
        remote = '9000000000.000005.ledger:remoteXY'
        r = led.append(_event('e1'), inbound_hlc=remote)
        got = led.event_hlc(_seq(r))
        self.assertLess(_key(remote), _key(got), "receive must order strictly after the remote stamp")
        self.assertEqual(got.split('.')[0], '9000000000')  # adopts the higher physical component

    def test_local_only_stamp_does_not_claim_remote_causality(self):
        # Without receive-merge, a later local event is NOT ordered after an
        # unmerged remote stamp -> documents that local stamping alone is total,
        # not cross-node causal.
        led = m.Ledger(self._dir('r2'), _subject(), hlc_clock=Constant(1_000_000))
        self.addCleanup(led.close)
        r = led.append(_event('e1'))  # purely local
        local = led.event_hlc(_seq(r))
        remote = '9000000000.000000.ledger:remoteXY'
        self.assertLess(_key(local), _key(remote),
                        "a local-only stamp carries no claim to be after an unmerged remote event")

    def test_invalid_inbound_hlc_fails_closed(self):
        led = m.Ledger(self._dir('r3'), _subject())
        self.addCleanup(led.close)
        with self.assertRaises(m.Hold):
            led.append(_event('e1'), inbound_hlc='not-a-stamp')

    # --- A5: temporal evidence sealing ---

    def test_time_frontier_is_stable_and_binds_identity(self):
        led = m.Ledger(self._dir('t'), _subject())
        self.addCleanup(led.close)
        led.append(_event('e1'))
        led.append(_event('e2'))
        tf = led.time_frontier()
        self.assertRegex(tf, r'[0-9a-f]{64}')
        self.assertEqual(tf, led.time_frontier(), "time frontier is deterministic for a fixed state")

    def test_time_tamper_detected_while_events_frontier_unchanged(self):
        led = m.Ledger(self._dir('t2'), _subject())
        self.addCleanup(led.close)
        r = led.append(_event('e1'))
        events_before = led.history_frontier()
        time_before = led.time_frontier()
        with led.db:
            led.db.execute('UPDATE event_time SET hlc=? WHERE seq=?', ('1.000000.forged', _seq(r)))
        # The sealed events frontier cannot see the time side-channel...
        self.assertEqual(led.history_frontier(), events_before)
        # ...but the temporal certificate catches the forgery.
        self.assertNotEqual(led.time_frontier(), time_before)

    def test_evidence_certificate_carries_both_frontiers(self):
        led = m.Ledger(self._dir('t3'), _subject())
        self.addCleanup(led.close)
        led.append(_event('e1'))
        cert = led.evidence_certificate()
        self.assertEqual(set(cert), {'epoch', 'events_frontier', 'time_frontier'})
        self.assertEqual(cert['events_frontier'], led.history_frontier())
        self.assertEqual(cert['time_frontier'], led.time_frontier())


class ReplayExperimentTests(unittest.TestCase):
    """A6: deterministic replay experiments -- restart, clock regression, reorder, relay."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def _dir(self, name):
        return Path(self.temp.name) / name

    def test_monotone_across_restart(self):
        d = self._dir('a')
        led = m.Ledger(d, _subject(), hlc_clock=Stepped(base=1_000_000, step=1000))
        s1 = led.event_hlc(_seq(led.append(_event('e1'))))
        led.close()
        # Reopen with a NON-advancing clock; resume must still move strictly forward.
        led2 = m.Ledger(d, _subject(), hlc_clock=Constant(1_000_000))
        self.addCleanup(led2.close)
        s2 = led2.event_hlc(_seq(led2.append(_event('e2'))))
        self.assertLess(_key(s1), _key(s2), "HLC must not regress across restart")

    def test_monotone_under_clock_regression(self):
        class Regressing:
            def __init__(self): self.seq = [5000, 3000, 1000]; self.i = 0
            def __call__(self):
                v = self.seq[min(self.i, len(self.seq) - 1)]; self.i += 1; return v
        led = m.Ledger(self._dir('b'), _subject(), hlc_clock=Regressing())
        self.addCleanup(led.close)
        stamps = [led.event_hlc(_seq(led.append(_event(f'e{i}')))) for i in range(3)]
        self.assertTrue(all(_key(stamps[i]) < _key(stamps[i + 1]) for i in range(2)),
                        "a backwards-moving clock must not produce a backwards stamp")

    def test_message_reordering_tolerated(self):
        # Receive a high remote stamp, then a lower one; local stamps stay monotone.
        led = m.Ledger(self._dir('c'), _subject(), hlc_clock=Constant(1_000_000))
        self.addCleanup(led.close)
        hi = led.event_hlc(_seq(led.append(_event('e1'), inbound_hlc='8000000000.000003.ledger:peerHI')))
        lo = led.event_hlc(_seq(led.append(_event('e2'), inbound_hlc='2000000000.000000.ledger:peerLO')))
        self.assertLess(_key(hi), _key(lo), "out-of-order receive must still advance the local clock")

    def test_two_node_relay_causal_chain(self):
        a = m.Ledger(self._dir('na'), _subject(), hlc_clock=Constant(1_000_000))
        b = m.Ledger(self._dir('nb'), _subject(), hlc_clock=Constant(1_000_000))
        self.addCleanup(a.close); self.addCleanup(b.close)
        sa1 = a.event_hlc(_seq(a.append(_event('a1'))))             # A local
        sb1 = b.event_hlc(_seq(b.append(_event('b1'), inbound_hlc=sa1)))  # B receives a1
        sb2 = b.event_hlc(_seq(b.append(_event('b2'))))             # B local
        sa2 = a.event_hlc(_seq(a.append(_event('a2'), inbound_hlc=sb2)))  # A receives b2
        self.assertTrue(_key(sa1) < _key(sb1) < _key(sb2) < _key(sa2),
                        "the relayed causal chain must be strictly increasing across nodes")


class MonolithSchemaCouplingTests(unittest.TestCase):
    """Guard the coupling that CI caught: the ledger's tables (now incl. event_time)
    must all be admitted by the portable-monolith allowlist, else portable
    export/restore fails MONOLITH_UNADMITTED_SCHEMA. Runnable without Node."""
    def test_every_ledger_table_is_monolith_admitted(self):
        import sqlite3
        sys.path.insert(0, str(ROOT / 'tools'))
        import qikvrt_self_host as host
        with tempfile.TemporaryDirectory() as tmp:
            led = m.Ledger(Path(tmp), _subject())
            try:
                led.append(_event('e1'))  # ensures event_time exists and is populated
                store = Path(tmp) / 'temdd' / 'events.sqlite3'
                with sqlite3.connect(store) as db:
                    tables = {r[0] for r in db.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                led.close()
        self.assertIn('event_time', tables)
        self.assertTrue(tables <= set(host.MONOLITH_ALLOWED_TABLES),
                        f"ledger tables not admitted by monolith: {tables - set(host.MONOLITH_ALLOWED_TABLES)}")


class RuntimeSignatureCouplingTests(unittest.TestCase):
    """The ingress calls runtime.append(event, inbound_hlc=...). Every runtime must accept
    AND forward it: a missing parameter killed the packaged ingress without a reply."""
    def test_every_runtime_append_forwards_the_inbound_stamp(self):
        import ast
        found = 0
        for name in ('src/qikvrt_temdd_event_ledger.py', 'tools/qikvrt_self_host.py'):
            for cls in ast.walk(ast.parse((ROOT / name).read_text(encoding='utf-8'))):
                if not isinstance(cls, ast.ClassDef) or not cls.name.endswith('Runtime'):
                    continue
                for fn in (n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == 'append'):
                    found += 1
                    self.assertIn('inbound_hlc', [a.arg for a in fn.args.args], cls.name)
                    self.assertIn('inbound_hlc', [k.arg for c in ast.walk(fn) if isinstance(c, ast.Call)
                                                  for k in c.keywords], cls.name)
        self.assertEqual(found, 2)


class IngressRelayDecodeTests(unittest.TestCase):
    """A4 transport wiring: the real ingress path carries the inbound relay stamp."""
    def test_bare_event_is_local_append(self):
        ev, inbound = m.decode_ingress(m.canonical(_event('e1')))
        self.assertEqual(inbound, None)
        self.assertEqual(ev['provenance']['native_event_id'], 'e1')

    def test_relay_wrapper_carries_inbound_hlc(self):
        frame = {'event': _event('e2'), 'inbound_hlc': '9000000000.000001.ledger:peer'}
        ev, inbound = m.decode_ingress(m.canonical(frame))
        self.assertEqual(inbound, '9000000000.000001.ledger:peer')
        self.assertEqual(ev['provenance']['native_event_id'], 'e2')

    def test_malformed_relay_stamp_fails_closed(self):
        frame = {'event': _event('e3'), 'inbound_hlc': 'bogus'}
        with self.assertRaises(m.Hold):
            m.decode_ingress(m.canonical(frame))

    def test_unknown_frame_fails_closed(self):
        with self.assertRaises(m.Hold):
            m.decode_ingress(m.canonical({'not': 'an event'}))


def _key(stamp):
    l, c, node = stamp.split('.')
    return (int(l), int(c), node)


if __name__ == '__main__':
    unittest.main()
