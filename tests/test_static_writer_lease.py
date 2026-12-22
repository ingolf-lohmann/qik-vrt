#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Property + hardening contract for tools/qikvrt_static_writer_lease.py.

Covers the generation-fenced single-writer lease and the static-source reviews
A01-A06, B01-B09 and C01-C04, plus a model-based state-transition qualification
(arbitrary admissible sequences of admission / intent / interruption / replay /
reconciliation / succession preserve the invariants).
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import os
import pathlib
import random
import tempfile
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = ROOT / "tools" / "qikvrt_static_writer_lease.py"

T0 = dt.datetime(2026, 12, 22, 7, 0, tzinfo=dt.timezone.utc)
NA = (T0 + dt.timedelta(hours=1)).isoformat()
NA_PAST = (T0 - dt.timedelta(seconds=1)).isoformat()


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
        self.m.set_trust_anchor(self.store, self.pub)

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

    # ---------- core lease properties ----------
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
        self._local(now=T0 + dt.timedelta(seconds=10))
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=11))
        self.assertIn("STALE_FENCING_TOKEN", str(ctx.exception))

    def test_lease_expiry_and_session_status(self):
        a = self._local(lease_seconds=60, now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=61))
        self.assertIn("WRITER_LEASE_EXPIRED", str(ctx.exception))
        self.assertEqual(self.m.session_status(self.store, now=T0 + dt.timedelta(seconds=61))["state"],
                         "HOLD_SESSION_EXPIRED")

    def test_persistence_across_fresh_calls(self):
        a = self._local(now=T0)
        m2 = _load()
        self.assertEqual(m2.verify(self.store, a["fencing_token"], now=T0 + dt.timedelta(seconds=1))["epoch"], 1)

    def test_store_must_be_owner_only(self):
        d = tempfile.mkdtemp()
        os.chmod(d, 0o755)
        with self.assertRaises(self.Fence):
            self.m.acquire(pathlib.Path(d), "writerA", require_authority=False, now=T0)

    # ---------- C02: commit is intent-only; resolution needs signed evidence ----------
    def test_commit_is_intent_only_and_needs_evidence_to_resolve(self):
        a = self._local(now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "e", nonce="n", now=T0)
        self.assertEqual([o["state"] for o in r["obligations"]], ["UNCERTAIN"])  # no direct VERIFIED
        # the ONLY way to clear it is signed, bound evidence
        with self.assertRaises(self.Fence):
            self.m.reconcile(self.store, a["fencing_token"], "e", 1, "n", "VERIFIED", now=T0)
        self.m.reconcile(self.store, a["fencing_token"], "e", 1, "n", self._evidence("e", 1, "n"), now=T0)
        self.assertEqual(self.m.recover(self.store, now=T0)["open_obligations"], [])

    def test_identical_intent_replay_is_idempotent(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "x", nonce="rep", now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "x", nonce="rep",
                                 now=T0 + dt.timedelta(seconds=120))
        self.assertEqual(len(r["obligations"]), 1)

    # ---------- B03: open obligation blocks a new mutation ----------
    def test_open_obligation_blocks_new_mutation(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "a", nonce="n1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.commit_effect(self.store, a["fencing_token"], "b", nonce="n2", now=T0)
        self.assertIn("RECONCILE_REQUIRED", str(ctx.exception))

    # ---------- C04: a reconciled obligation is never revived ----------
    def test_reconciled_obligation_not_revived(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "z", nonce="n1", now=T0)
        self.m.reconcile(self.store, a["fencing_token"], "z", 1, "n1", self._evidence("z", 1, "n1"), now=T0)
        r = self.m.commit_effect(self.store, a["fencing_token"], "z", nonce="n1", now=T0)  # identical re-submit
        self.assertEqual(r["obligations"], [])

    def test_new_obligation_after_reconcile_preserved(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "z", nonce="n1", now=T0)
        self.m.reconcile(self.store, a["fencing_token"], "z", 1, "n1", self._evidence("z", 1, "n1"), now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "z", nonce="n2", now=T0)  # new distinct obligation
        keys = {(o["effect_id"], o["generation"], o["nonce"]) for o in self.m.recover(self.store, now=T0)["open_obligations"]}
        self.assertIn(("z", 1, "n2"), keys)

    # ---------- C03: journal integrity (chain + schema) ----------
    def test_edited_journal_entry_is_integrity_hold(self):
        a = self._local(now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "e", nonce="n", now=T0)
        directory = self.store / self.m.JOURNAL_DIR
        target = next(p for p in directory.glob("*effect-n.json"))
        target.write_bytes(b'{"schema":"qikvrt_static_effect_intent_v1","effect_id":"e","nonce":"n","state":"UNCERTAIN","epoch":1,"generation":1,"x":1}')
        with self.assertRaises(self.Fence) as ctx:
            self.m.recover(self.store, now=T0)
        self.assertIn("INTEGRITY_HOLD", str(ctx.exception))

    def test_extra_unchained_entry_is_integrity_hold(self):
        self._local(now=T0)
        directory = self.store / self.m.JOURNAL_DIR
        (directory / "000000000001-000000000001-effect-ghost.json").write_bytes(b'{"schema":"qikvrt_static_effect_intent_v1"}')
        with self.assertRaises(self.Fence) as ctx:
            self.m.recover(self.store, now=T0)
        self.assertIn("INTEGRITY_HOLD", str(ctx.exception))

    def test_semantic_validation_rejects_missing_fields(self):
        with self.assertRaises(self.Fence):
            self.m._validate_journal_entry("x-effect-y.json", {"state": "UNCERTAIN"})  # no schema/fields

    # ---------- C01: trust-anchor succession must be authorized ----------
    def test_trust_anchor_overwrite_requires_authorized_succession(self):
        new = Ed25519PrivateKey.generate()
        new_pub = _pub_hex(new)
        with self.assertRaises(self.Fence) as ctx:
            self.m.set_trust_anchor(self.store, new_pub)  # no authorization
        self.assertIn("SUCCESSION_REQUIRED", str(ctx.exception))
        # authorized by the CURRENT anchor -> allowed
        auth = {"signature": self.sk.sign(self.m.rotation_message(new_pub)).hex()}
        self.m.set_trust_anchor(self.store, new_pub, authorization=auth)
        self.assertEqual(self.m._trust_anchor(self.store), new_pub)

    def test_unauthorized_succession_is_refused(self):
        attacker = Ed25519PrivateKey.generate()
        new_pub = _pub_hex(attacker)
        auth = {"signature": attacker.sign(self.m.rotation_message(new_pub)).hex()}  # self-signed, not by current
        with self.assertRaises(self.Fence) as ctx:
            self.m.set_trust_anchor(self.store, new_pub, authorization=auth)
        self.assertIn("SUCCESSION_UNAUTHORIZED", str(ctx.exception))

    # ---------- B01/B02: pinned anchor, signed + fresh attestation ----------
    def test_forged_key_is_refused_against_pinned_anchor(self):
        forged = self._auth(3, "writerA", key=Ed25519PrivateKey.generate())
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=forged, now=T0)
        self.assertIn("AUTHORITY_SIGNATURE_INVALID", str(ctx.exception))

    def test_expired_attestation_is_refused(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", authority=self._auth(3, "writerA", not_after=NA_PAST), now=T0)
        self.assertIn("AUTHORITY_ATTESTATION_EXPIRED", str(ctx.exception))

    def test_signed_attestation_admits_and_supersede_fences(self):
        att = self._auth(3, "writerA")
        r = self.m.acquire(self.store, "writerA", authority=att, now=T0)
        self.assertEqual(r["authority_epoch"], 3)
        with self.assertRaises(self.Fence) as ctx:
            self.m.verify(self.store, r["fencing_token"], authority=self._auth(4, "writerC"), now=T0)
        self.assertIn("AUTHORITY_SUPERSEDED", str(ctx.exception))

    def test_default_requires_authority(self):
        with self.assertRaises(self.Fence) as ctx:
            self.m.acquire(self.store, "writerA", now=T0)
        self.assertIn("AUTHORITY_ATTESTATION_REQUIRED", str(ctx.exception))

    # ---------- A04: reconcile under the full fence ----------
    def test_reconcile_refused_when_lease_expired(self):
        a = self._local(lease_seconds=60, now=T0)
        self.m.commit_effect(self.store, a["fencing_token"], "e1", nonce="k1", now=T0)
        with self.assertRaises(self.Fence) as ctx:
            self.m.reconcile(self.store, a["fencing_token"], "e1", 1, "k1",
                             self._evidence("e1", 1, "k1"), now=T0 + dt.timedelta(seconds=61))
        self.assertIn("WRITER_LEASE_EXPIRED", str(ctx.exception))

    # ---------- model-based state-transition qualification ----------
    def test_model_based_random_sequences_preserve_invariants(self):
        rng = random.Random(1234)
        token, gen, holder = None, 0, "w0"
        model_open, model_reconciled = {}, set()  # key -> True ; set of keys
        now = T0
        for step in range(400):
            now = now + dt.timedelta(seconds=1)
            op = rng.choice(["acquire", "commit", "reconcile", "release", "recover"])
            if op == "acquire":
                candidate = "w" + str(rng.randint(0, 3))
                try:
                    r = self.m.acquire(self.store, candidate, require_authority=False, now=now)
                except self.Fence as exc:
                    # a live lease held by a different writer must refuse (single writer)
                    self.assertIn("ACTIVE_EXCLUSIVE_WRITER_LEASE", str(exc))
                    continue
                self.assertGreater(r["generation"], gen)  # strict monotonicity
                gen, token, holder = r["generation"], r["fencing_token"], candidate
                # obligations carried forward == model open set
                self.assertEqual({(o["effect_id"], o["generation"], o["nonce"]) for o in r["obligations"]},
                                 set(model_open))
            elif op == "commit" and token:
                eid = "e" + str(rng.randint(0, 2))
                nonce = "x" + str(rng.randint(0, 3))
                key = (eid, gen, nonce)
                try:
                    r = self.m.commit_effect(self.store, token, eid, nonce=nonce, now=now)
                except self.Fence as exc:
                    # the only admissible refusals: reconcile-first, or a nonce reused
                    # with a different effect in the same generation (journal conflict)
                    self.assertTrue(any(s in str(exc) for s in
                                        ("RECONCILE_REQUIRED", "JOURNAL_CONFLICT")))
                    continue
                if key not in model_reconciled:
                    model_open[key] = True
            elif op == "reconcile" and token and model_open:
                eid, g, nonce = rng.choice(list(model_open))
                try:
                    self.m.reconcile(self.store, token, eid, g, nonce, self._evidence(eid, g, nonce), now=now)
                except self.Fence:
                    continue
                model_open.pop((eid, g, nonce), None)
                model_reconciled.add((eid, g, nonce))
            elif op == "release" and token:
                self.m.release(self.store, token, now=now)
                token = None
            elif op == "recover":
                rec = self.m.recover(self.store, now=now)
                observed = {(o["effect_id"], o["generation"], o["nonce"]) for o in rec["open_obligations"]}
                # INVARIANT: reconstructed open set never contains a reconciled key,
                # and matches the reference model exactly.
                self.assertTrue(observed.isdisjoint(model_reconciled))
                self.assertEqual(observed, set(model_open))


if __name__ == "__main__":
    unittest.main()
