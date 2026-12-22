#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Property + hardening contract for tools/qikvrt_static_writer_lease.py.

Covers the generation-fenced single-writer lease and the static-source review:
monotonicity, single-writer invariant, stale-token fencing, lease expiry (D05),
reconciliation, continuity, non-bypassable verify, persistence, and the A01-A06
review fixes (signed-attestation authenticity, authority-bound by default,
re-authentication at verify, reconcile under fence, timestamp-free replay
idempotency, journal-based crash recovery).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import pathlib
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = ROOT / "tools" / "qikvrt_static_writer_lease.py"


def _load():
    spec = importlib.util.spec_from_file_location("qikvrt_static_writer_lease", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


T0 = dt.datetime(2026, 12, 22, 7, 0, tzinfo=dt.timezone.utc)


def _pub_hex(sk):
    return sk.public_key().public_bytes(serialization.Encoding.Raw,
                                         serialization.PublicFormat.Raw).hex()


class StaticWriterLeaseTests(unittest.TestCase):
    def setUp(self):
        self.m = _load()
        self.Fence = self.m.FenceBlocked
        d = tempfile.mkdtemp()
        os.chmod(d, 0o700)
        self.store = pathlib.Path(d)
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        self.sk = Ed25519PrivateKey.generate()
        self.pub = _pub_hex(self.sk)

    # host-local-only acquire (explicit opt-out of the secure default)
    def _local(self, holder="writerA", **kw):
        return self.m.acquire(self.store, holder, require_authority=False, **kw)

    # a validly signed single-authority attestation
    def _auth(self, epoch, writer, control_sha="a" * 40, key=None):
        key = key or self.sk
        sig = key.sign(self.m.attestation_message(epoch, writer, control_sha)).hex()
        return {"schema": self.m.AUTHORITY_SCHEMA, "epoch": epoch, "writer": writer,
                "control_sha": control_sha, "signature": sig}

    # ---------- core lease properties (host-local mode) ----------
    def test_acquire_initial(self):
        r = self._local(now=T0)
        self.assertEqual((r["epoch"], r["generation"], r["state"]), (1, 1, "CLAIMED"))
        self.assertTrue(r["fencing_token"])

    def test_generation_monotonic_and_epoch_succession(self):
        a = self._local(now=T0)
        b = self._local(now=T0 + dt.timedelta(seconds=10))
        self.assertEqual((b["epoch"], b["generation"]), (1, 2))
        self.m.release(self.store, b["fencing_token"], now=T0 + dt.timedelta(seconds=20))
        c = self._local("writerB", now=T0 + dt.timedelta(seconds=30))
        self.assertEqual((c["epoch"], c["generation"]), (2, 3))
        self.assertGreater(c["generation"], a["generation"])

    def test_single_writer_invariant(self):
        self._local(now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self._local("writerB", now=T0 + dt.timedelta(seconds=5))
        self.assertIn("ACTIVE_EXCLUSIVE_WRITER_LEASE", str(ctx.exception))

    def test_stale_token_is_fenced(self):
        a = self._local(now=T0)
        b = self._local(now=T0 + dt.timedelta(seconds=10))
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=11))
        self.assertIn("STALE_FENCING_TOKEN", str(ctx.exception))
        self.assertEqual(self.m.verify(self.store, b["fencing_token"],
                                       now=T0 + dt.timedelta(seconds=11))["generation"], 2)

    def test_lease_expiry_and_session_status(self):
        a = self._local(lease_seconds=60, now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=61))
        self.assertIn("WRITER_LEASE_EXPIRED", str(ctx.exception))
        status = self.m.session_status(self.store, now=T0 + dt.timedelta(seconds=61))
        self.assertEqual(status["state"], "HOLD_SESSION_EXPIRED")

    def test_reconciliation_blocks_reexecution(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "UNCERTAIN", nonce="n1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "VERIFIED", nonce="n2", now=T0)
        self.assertIn("RECONCILE_REQUIRED", str(ctx.exception))
        self.m.reconcile(self.store, a["fencing_token"], "upload-index", "ABSENT", now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "VERIFIED", nonce="n2", now=T0)
        self.assertEqual(r["obligations"], [])

    def test_open_obligation_survives_succession(self):
        a = self._local(lease_seconds=60, now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-css", "UNCERTAIN", nonce="c1", now=T0)
        b = self._local("writerB", now=T0 + dt.timedelta(seconds=61))
        self.assertEqual([o["effect_id"] for o in b["obligations"]], ["upload-css"])

    def test_verify_is_only_admit_path(self):
        self._local(now=T0)
        with self.assertRaises(self.Fence):
            self.m.verify(self.store, "deadbeef" * 8, now=T0)

    def test_persistence_across_fresh_calls(self):
        a = self._local(now=T0)
        m2 = _load()
        r = m2.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=1))
        self.assertEqual(r["epoch"], 1)

    def test_store_must_be_owner_only(self):
        d = tempfile.mkdtemp()
        os.chmod(d, 0o755)
        with self.assertRaises(self.Fence):
            self._local_store(pathlib.Path(d))

    def _local_store(self, store):
        return self.m.acquire(store, "writerA", require_authority=False, now=T0)

    # ---------- A05: timestamp-free replay idempotency ----------
    def test_replay_idempotent_across_time(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "VERIFIED", nonce="rep", now=T0)
        # identical replay at a LATER time is still byte-identical -> idempotent
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "VERIFIED", nonce="rep",
                             now=T0 + dt.timedelta(seconds=120))
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "upload-y", "VERIFIED", nonce="rep", now=T0)
        self.assertIn("JOURNAL_CONFLICT", str(ctx.exception))

    # ---------- A02: secure by default (no unbound admission) ----------
    def test_default_requires_authority(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", now=T0)  # no require_authority=False
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    # ---------- A01/A03: signed attestation authenticity ----------
    def test_signed_attestation_admits_and_verifies(self):
        att = self._auth(3, "writerA")
        r = self.m.acquire(self.store, "writerA", authority=att, authority_pubkey=self.pub, now=T0)
        self.assertEqual(r["authority_epoch"], 3)
        self.assertEqual(self.m.verify(self.store, r["fencing_token"], authority=att,
                                       authority_pubkey=self.pub, now=T0)["epoch"], 1)

    def test_forged_signature_is_refused(self):
        wrong = Ed25519PrivateKey.generate()
        forged = self._auth(3, "writerA", key=wrong)  # signed by a non-authority key
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=forged, authority_pubkey=self.pub, now=T0)
        self.assertIn("AUTHORITY_SIGNATURE_INVALID", str(ctx.exception))

    def test_pubkey_required_for_authority(self):
        att = self._auth(3, "writerA")
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=att, now=T0)  # no pubkey anchor
        self.assertIn("PUBKEY_REQUIRED", str(ctx.exception))

    def test_holder_must_be_authority_writer(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerB", authority=self._auth(3, "writerA"),
                           authority_pubkey=self.pub, now=T0)
        self.assertIn("AUTHORITY_WRITER_MISMATCH", str(ctx.exception))

    def test_superseded_authority_is_fenced_at_verify(self):
        att = self._auth(3, "writerA")
        r = self.m.acquire(self.store, "writerA", authority=att, authority_pubkey=self.pub, now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(4, "writerC"),
                          authority_pubkey=self.pub, now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    def test_manipulated_control_sha_is_fenced(self):
        att = self._auth(3, "writerA", "b" * 40)
        r = self.m.acquire(self.store, "writerA", authority=att, authority_pubkey=self.pub, now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(3, "writerA", "c" * 40),
                          authority_pubkey=self.pub, now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    def test_cannot_drop_authority_binding(self):
        att = self._auth(3, "writerA")
        self.m.acquire(self.store, "writerA", authority=att, authority_pubkey=self.pub, now=T0)
        self.m.release(self.store, self.m._read_control(self.store)["fencing_token"], now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", require_authority=False, now=T0 + dt.timedelta(seconds=1))
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    def test_authority_epoch_cannot_regress(self):
        self.m.acquire(self.store, "writerA", authority=self._auth(5, "writerA"), authority_pubkey=self.pub, now=T0)
        self.m.release(self.store, self.m._read_control(self.store)["fencing_token"], now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=self._auth(2, "writerA"),
                           authority_pubkey=self.pub, now=T0 + dt.timedelta(seconds=1))
        self.assertIn("AUTHORITY_EPOCH_REGRESSION", str(ctx.exception))

    def test_invalid_attestation_shape_refused(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority_pubkey=self.pub,
                           authority={"schema": self.m.AUTHORITY_SCHEMA, "epoch": 1, "writer": "writerA"}, now=T0)
        self.assertIn("ATTESTATION_INVALID", str(ctx.exception))

    # ---------- A04: reconcile under the full fence ----------
    def test_reconcile_refused_when_lease_expired(self):
        a = self._local(lease_seconds=60, now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "e1", "UNCERTAIN", nonce="k1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.reconcile(self.store, a["fencing_token"], "e1", "ABSENT", now=T0 + dt.timedelta(seconds=61))
        self.assertIn("WRITER_LEASE_EXPIRED", str(ctx.exception))

    # ---------- A06: journal-based crash recovery ----------
    def test_recover_reconstructs_obligation_from_journal(self):
        a = self._local(now=T0)
        control = self.m._read_control(self.store)
        # Simulate a crash AFTER the journal write but BEFORE the control update:
        # write an UNCERTAIN effect entry directly into the journal only.
        self.m._journal(self.store, control["epoch"], control["generation"], "effect-orphan",
                        {"effect_id": "upload-z", "nonce": "orphan", "state": "UNCERTAIN",
                         "epoch": control["epoch"], "generation": control["generation"]})
        rec = self.m.recover(self.store, now=T0)
        self.assertTrue(rec["requires_reconcile"])
        self.assertTrue(rec["reconstructed_from_journal"])
        self.assertIn("upload-z", [o["effect_id"] for o in rec["open_obligations"]])

    def test_recover_surfaces_control_obligations(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "UNCERTAIN", nonce="rx", now=T0)
        rec = self.m.recover(self.store, now=T0)
        self.assertTrue(rec["requires_reconcile"])
        self.assertIn("upload-x", [o["effect_id"] for o in rec["open_obligations"]])


if __name__ == "__main__":
    unittest.main()
