#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Property contract for tools/qikvrt_static_writer_lease.py.

Verifies the generation-fenced single-writer lease: monotonicity, single-writer
invariant, stale-token fencing, lease expiry (D05 session expiry), reconciliation,
continuity across succession, non-bypassable verify, and persistence/atomicity.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import pathlib
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = ROOT / "tools" / "qikvrt_static_writer_lease.py"


def _load():
    spec = importlib.util.spec_from_file_location("qikvrt_static_writer_lease", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


T0 = dt.datetime(2026, 12, 22, 7, 0, tzinfo=dt.timezone.utc)


class StaticWriterLeaseTests(unittest.TestCase):
    def setUp(self):
        self.m = _load()
        self.Fence = self.m.FenceBlocked
        d = tempfile.mkdtemp()
        os.chmod(d, 0o700)
        self.store = pathlib.Path(d)
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))

    def test_acquire_initial(self):
        r = self.m.acquire(self.store, "writerA", now=T0)
        self.assertEqual((r["epoch"], r["generation"], r["state"]), (1, 1, "CLAIMED"))
        self.assertTrue(r["fencing_token"])

    def test_generation_monotonic_and_epoch_succession(self):
        a = self.m.acquire(self.store, "writerA", now=T0)
        b = self.m.acquire(self.store, "writerA", now=T0 + dt.timedelta(seconds=10))  # renewal
        self.assertEqual((b["epoch"], b["generation"]), (1, 2))
        self.m.release(self.store, b["fencing_token"], now=T0 + dt.timedelta(seconds=20))
        c = self.m.acquire(self.store, "writerB", now=T0 + dt.timedelta(seconds=30))  # succession
        self.assertEqual((c["epoch"], c["generation"]), (2, 3))
        self.assertGreater(c["generation"], a["generation"])

    def test_single_writer_invariant(self):
        self.m.acquire(self.store, "writerA", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerB", now=T0 + dt.timedelta(seconds=5))
        self.assertIn("ACTIVE_EXCLUSIVE_WRITER_LEASE", str(ctx.exception))

    def test_stale_token_is_fenced(self):
        a = self.m.acquire(self.store, "writerA", now=T0)
        b = self.m.acquire(self.store, "writerA", now=T0 + dt.timedelta(seconds=10))
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=11))
        self.assertIn("STALE_FENCING_TOKEN", str(ctx.exception))
        self.assertEqual(self.m.verify(self.store, b["fencing_token"],
                                       now=T0 + dt.timedelta(seconds=11))["generation"], 2)

    def test_lease_expiry_and_session_status(self):
        a = self.m.acquire(self.store, "writerA", lease_seconds=60, now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=61))
        self.assertIn("WRITER_LEASE_EXPIRED", str(ctx.exception))
        status = self.m.session_status(self.store, now=T0 + dt.timedelta(seconds=61))
        self.assertEqual(status["state"], "HOLD_SESSION_EXPIRED")

    def test_reconciliation_blocks_reexecution(self):
        a = self.m.acquire(self.store, "writerA", now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "UNCERTAIN", nonce="n1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "VERIFIED", nonce="n2", now=T0)
        self.assertIn("RECONCILE_REQUIRED", str(ctx.exception))
        self.m.reconcile(self.store, a["fencing_token"], "upload-index", "ABSENT", now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "VERIFIED", nonce="n2", now=T0)
        self.assertEqual(r["obligations"], [])

    def test_replay_same_nonce_different_content_refused(self):
        a = self.m.acquire(self.store, "writerA", now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "VERIFIED", nonce="rep", now=T0)
        # identical replay is idempotent
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "VERIFIED", nonce="rep", now=T0)
        # same nonce, different content -> replay/divergence refused
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "upload-y", "VERIFIED", nonce="rep", now=T0)
        self.assertIn("JOURNAL_CONFLICT", str(ctx.exception))

    def test_open_obligation_survives_succession(self):
        a = self.m.acquire(self.store, "writerA", lease_seconds=60, now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-css", "UNCERTAIN", nonce="c1", now=T0)
        # lease expires; a new writer succeeds and still sees the open obligation
        b = self.m.acquire(self.store, "writerB", now=T0 + dt.timedelta(seconds=61))
        self.assertEqual([o["effect_id"] for o in b["obligations"]], ["upload-css"])

    def test_verify_is_only_admit_path(self):
        self.m.acquire(self.store, "writerA", now=T0)
        with self.assertRaises(self.Fence):
            self.m.verify(self.store, "deadbeef" * 8, now=T0)

    def test_persistence_across_fresh_calls(self):
        a = self.m.acquire(self.store, "writerA", now=T0)
        # A fresh module import simulates a process restart; state must persist.
        m2 = _load()
        r = m2.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=1))
        self.assertEqual(r["epoch"], 1)

    def test_store_must_be_owner_only(self):
        d = tempfile.mkdtemp()
        os.chmod(d, 0o755)
        with self.assertRaises(self.Fence):
            self.m.acquire(pathlib.Path(d), "writerA", now=T0)

    # --- authority binding: no second authority (D07.1 / global single-writer) ---
    def _auth(self, epoch, writer, control_sha="a" * 40):
        return {"schema": self.m.AUTHORITY_SCHEMA, "epoch": epoch, "writer": writer,
                "control_sha": control_sha}

    def test_holder_must_be_authority_writer(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerB", authority=self._auth(3, "writerA"), now=T0)
        self.assertIn("AUTHORITY_WRITER_MISMATCH", str(ctx.exception))
        r = self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA"), now=T0)
        self.assertEqual(r["authority_epoch"], 3)

    def test_superseded_authority_is_fenced_at_verify(self):
        r = self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA"), now=T0)
        # same authority epoch passes
        self.assertEqual(self.m.verify(self.store, r["fencing_token"],
                                       authority=self._auth(3, "writerA"), now=T0)["epoch"], 1)
        # advanced authority (succession) fences the held token
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(4, "writerC"), now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    def test_cannot_drop_authority_binding(self):
        self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA"), now=T0)
        self.m.release(self.store, self.m._read_control(self.store)["fencing_token"], now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", now=T0 + dt.timedelta(seconds=1))
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    def test_authority_epoch_cannot_regress(self):
        self.m.acquire(self.store, "writerA", authority=self._auth(5, "writerA"), now=T0)
        self.m.release(self.store, self.m._read_control(self.store)["fencing_token"], now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=self._auth(2, "writerA"),
                           now=T0 + dt.timedelta(seconds=1))
        self.assertIn("AUTHORITY_EPOCH_REGRESSION", str(ctx.exception))

    def test_manipulated_attestation_is_fenced(self):
        r = self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA", "b" * 40), now=T0)
        # same epoch/writer but a DIFFERENT control_sha (forged/stale authority ref)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(3, "writerA", "c" * 40), now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    def test_invalid_attestation_shape_refused(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA",
                           authority={"schema": self.m.AUTHORITY_SCHEMA, "epoch": 1, "writer": "writerA"}, now=T0)
        self.assertIn("ATTESTATION_INVALID", str(ctx.exception))

    def test_require_authority_partition_fails_closed(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", require_authority=True, now=T0)
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    # --- crash recovery (D07.4) ---
    def test_recover_surfaces_open_obligations(self):
        a = self.m.acquire(self.store, "writerA", now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "UNCERTAIN", nonce="rx", now=T0)
        rec = self.m.recover(self.store, now=T0)
        self.assertTrue(rec["requires_reconcile"])
        self.assertEqual([o["effect_id"] for o in rec["open_obligations"]], ["upload-x"])


if __name__ == "__main__":
    unittest.main()
