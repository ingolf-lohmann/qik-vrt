#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Path B time dimension: a derived HLC projection that never touches the
canonical sealed event store. Runnable without Node 24 / Python 3.12."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("src", "tools"):
    if str(ROOT / sub) not in sys.path:
        sys.path.insert(0, str(ROOT / sub))

import qikvrt_temdd_event_ledger as led
import qikvrt_temdd_time_dimension as td
from qikvrt_hybrid_logical_clock import Stamp


def _subject():
    return {"repository": "ingolf-lohmann/qik-vrt", "pr": 457, "head": "a" * 40, "tree": "b" * 40}


def _event(nid, kind="OBSERVE", payload=None):
    return {"schema": led.SCHEMA, "kind": kind, "subject": _subject(),
            "provenance": {"source": "transputer", "native_event_id": nid},
            "observed_at": "2026-12-23T00:00:00Z", "message": "fixture",
            "payload": payload or {}}


class TimeDimensionBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state = Path(self.tmp.name) / "state"
        self.state.mkdir()
        self.time_dir = Path(self.tmp.name) / "time"  # OUTSIDE the sealed state dir
        self.events_store = self.state / "temdd" / "events.sqlite3"

    def _write(self, events):
        ledger = led.Ledger(self.state, _subject())
        try:
            for e in events:
                ledger.append(e)
            frontier = ledger.history_frontier()
        finally:
            ledger.close()
        return frontier

    def _dim(self):
        return td.TimeDimension(self.events_store, self.time_dir)


class CanonicalIsUntouched(TimeDimensionBase):
    def test_reconcile_never_modifies_the_sealed_store_or_its_frontier(self):
        # The canonical invariant (I1/I2): the events.sqlite3 main-file bytes,
        # the full canonical row set, the schema/meta and the history frontier
        # are all unchanged. (A transient read-only -shm index SQLite may create
        # is not canonical content and carries no event data.)
        f0 = self._write([_event("e1"), _event("e2"), _event("e3")])
        main_before = self.events_store.read_bytes()
        with sqlite3.connect(self.events_store) as ev:
            rows_before = ev.execute("SELECT * FROM events ORDER BY seq").fetchall()
            meta_before = dict(ev.execute("SELECT key,value FROM meta"))
        self._dim().reconcile()
        self.assertEqual(self.events_store.read_bytes(), main_before, "events.sqlite3 bytes changed")
        with sqlite3.connect(self.events_store) as ev:
            self.assertEqual(ev.execute("SELECT * FROM events ORDER BY seq").fetchall(), rows_before)
            self.assertEqual(dict(ev.execute("SELECT key,value FROM meta")), meta_before)
        ro = led.Ledger(self.state, _subject(), read_only=True)
        try:
            self.assertEqual(ro.history_frontier(), f0, "events frontier changed")
        finally:
            ro.close()

    def test_projection_lives_outside_the_sealed_state_directory(self):
        self._write([_event("e1")])
        self._dim().reconcile()
        self.assertTrue((self.time_dir / "event_time.sqlite3").is_file())
        names = {p.name for p in (self.state / "temdd").iterdir()}
        self.assertNotIn("event_time.sqlite3", names)


class DerivationProperties(TimeDimensionBase):
    def test_every_stamp_is_bound_to_a_unique_event_identity(self):
        self._write([_event("e1"), _event("e2"), _event("e3")])
        self._dim().reconcile()
        with sqlite3.connect(self.events_store) as ev:
            events = {r[0]: r[1:] for r in ev.execute(
                "SELECT seq,source,native_id,binding,body_digest FROM events")}
        with sqlite3.connect(self.time_dir / "event_time.sqlite3") as tt:
            times = list(tt.execute(
                "SELECT seq,source,native_id,binding,body_digest FROM event_time"))
        self.assertEqual(len(times), len(events))
        for seq, source, native_id, binding, body_digest in times:
            self.assertEqual((source, native_id, binding, body_digest), events[seq])

    def test_hlc_is_strictly_monotone_in_seq_order(self):
        self._write([_event(f"e{i}") for i in range(12)])
        self._dim().reconcile()
        with sqlite3.connect(self.time_dir / "event_time.sqlite3") as tt:
            rows = tt.execute("SELECT seq,hlc FROM event_time ORDER BY seq").fetchall()
        stamps = [Stamp.decode(hlc) for _, hlc in rows]
        for earlier, later in zip(stamps, stamps[1:]):
            self.assertLess(earlier, later)

    def test_rebuild_is_deterministic_and_frontier_stable(self):
        self._write([_event("e1"), _event("e2")])
        dim = self._dim()
        dim.reconcile()
        first = dim.time_frontier()
        dim.reconcile()
        self.assertEqual(dim.time_frontier(), first)

    def test_inbound_remote_stamp_merges_cross_node_causality(self):
        remote = Stamp(10 ** 15, 0, "peerX")  # far ahead of local wall-clock ms
        self._write([_event("e1"),
                     _event("e2", payload={"hlc_inbound": remote.encode()})])
        self._dim().reconcile()
        with sqlite3.connect(self.time_dir / "event_time.sqlite3") as tt:
            hlc = dict(tt.execute("SELECT seq,hlc FROM event_time"))
        merged = Stamp.decode(hlc[2])
        self.assertGreaterEqual(merged.l, remote.l)
        self.assertGreater(merged, remote)


class CrashAndEpochRecovery(TimeDimensionBase):
    def test_torn_projection_is_rebuilt_from_the_canonical_source(self):
        self._write([_event("e1"), _event("e2"), _event("e3")])
        dim = self._dim()
        clean = dim.reconcile()["events"]
        store = self.time_dir / "event_time.sqlite3"
        # Simulate a crash that left the derived projection incomplete.
        with sqlite3.connect(store) as tt:
            tt.execute("DELETE FROM event_time WHERE seq >= 2")
        dim.reconcile()
        with sqlite3.connect(store) as tt:
            self.assertEqual(tt.execute("SELECT COUNT(*) FROM event_time").fetchone()[0], clean)

    def test_stale_epoch_projection_is_never_carried_over(self):
        self._write([_event("e1")])
        store_dir = self.time_dir
        store_dir.mkdir(parents=True, exist_ok=True)
        stale = store_dir / "event_time.sqlite3"
        with sqlite3.connect(stale) as tt:
            tt.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            tt.execute("CREATE TABLE event_time (seq INTEGER PRIMARY KEY, binding TEXT NOT NULL, "
                       "source TEXT NOT NULL, native_id TEXT NOT NULL, hlc TEXT NOT NULL, body_digest TEXT NOT NULL)")
            tt.execute("INSERT INTO meta VALUES ('epoch','ffffffffffffffffffffffffffffffff')")
            tt.execute("INSERT INTO event_time VALUES (999,'x','transputer','ghost','1.000000.z','y')")
        self._dim().reconcile()
        with sqlite3.connect(stale) as tt:
            seqs = [r[0] for r in tt.execute("SELECT seq FROM event_time")]
            epoch = dict(tt.execute("SELECT key,value FROM meta"))["epoch"]
        self.assertNotIn(999, seqs)
        with sqlite3.connect(self.events_store) as ev:
            canonical_epoch = dict(ev.execute("SELECT key,value FROM meta"))["epoch"]
        self.assertEqual(epoch, canonical_epoch)


class EvidenceCertificate(TimeDimensionBase):
    def test_certificate_binds_both_frontiers_under_one_epoch(self):
        events_frontier = self._write([_event("e1"), _event("e2")])
        dim = self._dim()
        dim.reconcile()
        cert = dim.evidence_certificate(events_frontier)
        self.assertEqual(cert["events_frontier"], events_frontier)
        self.assertEqual(cert["time_frontier"], dim.time_frontier())
        self.assertNotEqual(cert["events_frontier"], cert["time_frontier"])
        with sqlite3.connect(self.events_store) as ev:
            self.assertEqual(cert["epoch"], dict(ev.execute("SELECT key,value FROM meta"))["epoch"])

    def test_different_event_content_yields_a_different_time_frontier(self):
        self._write([_event("e1"), _event("e2")])
        a = self._dim().time_frontier()
        # Fresh store with different events -> different canonical identities.
        self.tmp.cleanup()
        self.setUp()
        self._write([_event("x1"), _event("x2"), _event("x3")])
        b = self._dim().time_frontier()
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()
