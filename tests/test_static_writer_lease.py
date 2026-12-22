#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Property + hardening contract for tools/qikvrt_static_writer_lease.py.

Covers the generation-fenced single-writer lease and the two static-source reviews
(A01-A06 and B01-B09): pinned trust anchor, signed attestations with validity
window, re-authentication + fence at every execution point, reconciliation under
fence with cryptographically bound evidence, composite obligation identity,
journal-based crash recovery with integrity HOLD, and replay idempotency.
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

T0 = dt.datetime(2026, 12, 22, 7, 0, tzinfo=dt.timezone.utc)
NA = (T0 + dt.timedelta(hours=1)).isoformat()          # attestation valid window
NA_PAST = (T0 - dt.timedelta(seconds=1)).isoformat()   # already-expired attestation


def _load():
    spec = importlib.util.spec_from_file_location("qikvrt_static_writer_lease", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
        self.m.set_trust_anchor(self.store, self.pub)  # pinned authority key (B01)

    def _local(self, holder="writerA", **kw):
        return self.m.acquire(self.store, holder, require_authority=False, **kw)

    def _auth(self, epoch, writer, control_sha="a" * 40, not_after=NA, key=None):
        key = key or self.sk
        sig = key.sign(self.m.attestation_message(epoch, writer, control_sha, not_after)).hex()
        return {"schema": self.m.AUTHORITY_SCHEMA, "epoch": epoch, "writer": writer,
                "control_sha": control_sha, "not_after": not_after, "signature": sig}

    def _evidence(self, effect_id, generation, nonce, resolution="ABSENT", observed="a" * 64, key=None):
        key = key or self.sk
        sig = key.sign(self.m.evidence_message(effect_id, generation, nonce, resolution, observed)).hex()
        return {"schema": self.m.EVIDENCE_SCHEMA, "effect_id": effect_id, "generation": generation,
                "nonce": nonce, "resolution": resolution, "observed_sha256": observed, "signature": sig}

    # ---------- core lease properties (host-local mode) ----------
    def test_acquire_initial(self):
        r = self._local(now=T0)
        self.assertEqual((r["epoch"], r["generation"], r["state"]), (1, 1, "CLAIMED"))

    def test_generation_monotonic_and_epoch_succession(self):
        a = self._local(now=T0)
        b = self._local(now=T0 + dt.timedelta(seconds=10))
        self.assertEqual((b["epoch"], b["generation"]), (1, 2))
        self.m.release(self.store, b["fencing_token"], now=T0 + dt.timedelta(seconds=20))
        c = self._local("writerB", now=T0 + dt.timedelta(seconds=30))
        self.assertEqual((c["epoch"], c["generation"]), (2, 3))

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
        self.assertEqual(self.m.session_status(self.store, now=T0 + dt.timedelta(seconds=61))["state"],
                         "HOLD_SESSION_EXPIRED")

    def test_verify_is_only_admit_path(self):
        self._local(now=T0)
        with self.assertRaises(self.Fence):
            self.m.verify(self.store, "deadbeef" * 8, now=T0)

    def test_persistence_across_fresh_calls(self):
        a = self._local(now=T0)
        m2 = _load()
        self.assertEqual(m2.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=1))["epoch"], 1)

    def test_store_must_be_owner_only(self):
        d = tempfile.mkdtemp()
        os.chmod(d, 0o755)
        with self.assertRaises(self.Fence):
            self.m.acquire(pathlib.Path(d), "writerA", require_authority=False, now=T0)

    # ---------- A05/B08: replay idempotency ----------
    def test_identical_uncertain_replay_is_idempotent(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "UNCERTAIN", nonce="rep", now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "UNCERTAIN", nonce="rep",
                                 now=T0 + dt.timedelta(seconds=120))  # time-shifted identical replay
        self.assertEqual(len(r["obligations"]), 1)

    def test_replay_same_nonce_different_content_refused(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-x", "VERIFIED", nonce="rep", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "upload-y", "VERIFIED", nonce="rep", now=T0)
        self.assertIn("JOURNAL_CONFLICT", str(ctx.exception))

    # ---------- B03: reconcile-first; open obligation blocks new mutation ----------
    def test_open_obligation_blocks_new_mutation(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-index", "UNCERTAIN", nonce="n1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "other", "VERIFIED", nonce="n2", now=T0)
        self.assertIn("RECONCILE_REQUIRED", str(ctx.exception))
        self.m.reconcile(self.store, a["fencing_token"], "upload-index", 1, "n1",
                         self._evidence("upload-index", 1, "n1"), now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "other", "VERIFIED", nonce="n3", now=T0)
        self.assertEqual(r["obligations"], [])

    # ---------- B05: a new obligation after an earlier reconciliation is preserved ----------
    def test_new_obligation_after_reconcile_preserved(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "upload-z", "UNCERTAIN", nonce="n1", now=T0)
        self.m.reconcile(self.store, a["fencing_token"], "upload-z", 1, "n1",
                         self._evidence("upload-z", 1, "n1"), now=T0)
        # a later, newly arisen obligation reusing the SAME effect_id must not be masked
        self.m.commit_effect(self.store, a["fencing_token"], "upload-z", "UNCERTAIN", nonce="n2", now=T0)
        rec = self.m.recover(self.store, now=T0)
        keys = {(o["effect_id"], o["generation"], o["nonce"]) for o in rec["open_obligations"]}
        self.assertIn(("upload-z", 1, "n2"), keys)

    # ---------- B06/B07: reconcile requires signed, bound evidence ----------
    def test_reconcile_requires_signed_evidence(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "e", "UNCERTAIN", nonce="k", now=T0)
        with self.assertRaises(self.Fence) as ctx:  # bare/invalid evidence
            self.m.reconcile(self.store, a["fencing_token"], "e", 1, "k", "VERIFIED", now=T0)
        self.assertIn("EVIDENCE_INVALID", str(ctx.exception))
        wrong = Ed25519PrivateKey.generate()
        with self.assertRaises(self.Fence) as ctx:  # signed by a non-authority key
            self.m.reconcile(self.store, a["fencing_token"], "e", 1, "k",
                             self._evidence("e", 1, "k", key=wrong), now=T0)
        self.assertIn("EVIDENCE_UNSIGNED", str(ctx.exception))

    # ---------- B04/A06: journal crash recovery with composite identity ----------
    def test_recover_reconstructs_orphan_obligation(self):
        a = self._local(now=T0)
        c = self.m._read_control(self.store)
        # crash AFTER journal write, BEFORE control update:
        self.m._journal(self.store, c["epoch"], c["generation"], "effect-orphan",
                        {"effect_id": "upload-o", "nonce": "orphan", "state": "UNCERTAIN",
                         "epoch": c["epoch"], "generation": c["generation"]})
        rec = self.m.recover(self.store, now=T0)
        self.assertTrue(rec["requires_reconcile"] and rec["reconstructed_from_journal"])
        self.assertIn("upload-o", [o["effect_id"] for o in rec["open_obligations"]])

    def test_corrupt_journal_entry_is_integrity_hold(self):
        self._local(now=T0)
        directory = self.store / self.m.JOURNAL_DIR
        (directory / "000000000001-000000000001-effect-bad.json").write_bytes(b"{ not json")
        with self.assertRaises(self.Fence) as ctx:
            self.m.recover(self.store, now=T0)
        self.assertIn("INTEGRITY_HOLD", str(ctx.exception))

    # ---------- B01: pinned trust anchor; no caller-chosen key ----------
    def test_forged_key_is_refused_against_pinned_anchor(self):
        wrong = Ed25519PrivateKey.generate()
        forged = self._auth(3, "writerA", key=wrong)  # not the pinned authority key
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=forged, now=T0)
        self.assertIn("AUTHORITY_SIGNATURE_INVALID", str(ctx.exception))

    def test_authority_requires_trust_anchor(self):
        bare = tempfile.mkdtemp()
        os.chmod(bare, 0o700)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(pathlib.Path(bare), "writerA", authority=self._auth(1, "writerA"), now=T0)
        self.assertIn("TRUST_ANCHOR_REQUIRED", str(ctx.exception))

    # ---------- A01/A03/B02/B09: signed, fresh, bound attestation ----------
    def test_signed_attestation_admits_and_verifies(self):
        att = self._auth(3, "writerA")
        r = self.m.acquire(self.store, "writerA", authority=att, now=T0)
        self.assertEqual(r["authority_epoch"], 3)
        self.assertEqual(self.m.verify(self.store, r["fencing_token"], authority=att, now=T0)["epoch"], 1)

    def test_expired_attestation_is_refused(self):  # B02 / B09 cached attestation
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA", not_after=NA_PAST), now=T0)
        self.assertIn("AUTHORITY_ATTESTATION_EXPIRED", str(ctx.exception))

    def test_holder_must_be_authority_writer(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerB", authority=self._auth(3, "writerA"), now=T0)
        self.assertIn("AUTHORITY_WRITER_MISMATCH", str(ctx.exception))

    def test_superseded_authority_is_fenced_at_verify(self):
        att = self._auth(3, "writerA")
        r = self.m.acquire(self.store, "writerA", authority=att, now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(4, "writerC"), now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    def test_manipulated_control_sha_is_fenced(self):
        r = self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA", "b" * 40), now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(3, "writerA", "c" * 40), now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    # ---------- A02/B03: secure by default, binding cannot be dropped ----------
    def test_default_requires_authority(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", now=T0)  # no require_authority=False
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    def test_cannot_drop_authority_binding(self):
        self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA"), now=T0)
        self.m.release(self.store, self.m._read_control(self.store)["fencing_token"], now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", require_authority=False, now=T0 + dt.timedelta(seconds=1))
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    def test_authority_epoch_cannot_regress(self):
        self.m.acquire(self.store, "writerA", authority=self._auth(5, "writerA"), now=T0)
        self.m.release(self.store, self.m._read_control(self.store)["fencing_token"], now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=self._auth(2, "writerA"),
                           now=T0 + dt.timedelta(seconds=1))
        self.assertIn("AUTHORITY_EPOCH_REGRESSION", str(ctx.exception))

    # ---------- A04: reconcile under the full fence ----------
    def test_reconcile_refused_when_lease_expired(self):
        a = self._local(lease_seconds=60, now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "e1", "UNCERTAIN", nonce="k1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.reconcile(self.store, a["fencing_token"], "e1", 1, "k1",
                             self._evidence("e1", 1, "k1"), now=T0 + dt.timedelta(seconds=61))
        self.assertIn("WRITER_LEASE_EXPIRED", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
