#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Sandbox qualification for tools/qikvrt_static_multifile_publish.py (A07 / Stage 2).

Runs the SAME remote script locally against a temporary webroot, and exercises the
lease-routed publish end to end minus the real host: path safety, per-file CAS,
atomic multi-file write, idempotency, fence routing, and manifest safety. The real
host end-to-end and the receiver-side signed evidence remain host-side (D07.7).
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
T0 = dt.datetime(2026, 12, 22, 12, 0, tzinfo=dt.timezone.utc)


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _pub_hex(sk):
    return sk.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw).hex()


class MultifilePublishTests(unittest.TestCase):
    def setUp(self):
        self.m = _load("qikvrt_static_multifile_publish")
        self.lease = _load("qikvrt_static_writer_lease")
        self.Fence = self.lease.FenceBlocked
        self.webroot = pathlib.Path(tempfile.mkdtemp())
        self.source = pathlib.Path(tempfile.mkdtemp())
        store = tempfile.mkdtemp()
        os.chmod(store, 0o700)
        self.store = pathlib.Path(store)
        for d in (self.webroot, self.source, self.store):
            self.addCleanup(lambda p=d: __import__("shutil").rmtree(p, ignore_errors=True))
        self.sk = Ed25519PrivateKey.generate()
        self.lease.set_trust_anchor(self.store, _pub_hex(self.sk))

    def _write(self, rel, data: bytes):
        p = self.source / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def _runner(self):
        # bind the webroot into the payload the module builds
        base = self.m.run_remote_local

        def run(payload):
            payload = dict(payload, webroot=str(self.webroot))
            return base(payload)
        return run

    def _sign(self, effect_id, generation, nonce, resolution, observed):
        return self.sk.sign(self.lease.evidence_message(effect_id, generation, nonce, resolution, observed)).hex()

    def _publish(self, token):
        return self.m.publish(self.store, token, self.source, str(self.webroot),
                              run_remote=self._runner(), sign_evidence=self._sign, now=T0)

    # ---------- happy path: whole tree published ----------
    def test_publishes_nested_tree(self):
        self._write("index.html", b"<h1>home</h1>")
        self._write("news/der-entscheidende-unterschied/index.html", b"<article>x</article>")
        self._write("assets/css/qikvrt.css", b"body{}")
        a = self.lease.acquire(self.store, "writerA", require_authority=False, now=T0)
        result = self._publish(a["fencing_token"])
        self.assertEqual(result["resolution"], "VERIFIED")
        self.assertTrue(all(f["installed"] for f in result["files"]))
        self.assertEqual(result["open_obligations"], [])
        self.assertEqual((self.webroot / "news/der-entscheidende-unterschied/index.html").read_bytes(),
                         b"<article>x</article>")
        self.assertEqual((self.webroot / "assets/css/qikvrt.css").read_bytes(), b"body{}")

    def test_idempotent_republish(self):
        self._write("index.html", b"<h1>home</h1>")
        a = self.lease.acquire(self.store, "writerA", require_authority=False, now=T0)
        self._publish(a["fencing_token"])
        result = self._publish(a["fencing_token"])  # identical content, same generation
        self.assertEqual(result["resolution"], "ALREADY_RECONCILED")  # idempotent no-op (C04)
        self.assertEqual((self.webroot / "index.html").read_bytes(), b"<h1>home</h1>")

    def test_update_via_cas(self):
        self._write("index.html", b"v1")
        a = self.lease.acquire(self.store, "writerA", require_authority=False, now=T0)
        self._publish(a["fencing_token"])
        (self.source / "index.html").write_bytes(b"v2")
        result = self._publish(a["fencing_token"])
        self.assertEqual((self.webroot / "index.html").read_bytes(), b"v2")
        self.assertTrue(any(f["effect"] == "INSTALLED" for f in result["files"]))

    # ---------- fence routing: a stale token admits no write ----------
    def test_stale_token_blocks_publish_and_webroot_untouched(self):
        self._write("index.html", b"<h1>home</h1>")
        a = self.lease.acquire(self.store, "writerA", require_authority=False, now=T0)
        self.lease.acquire(self.store, "writerA", require_authority=False, now=T0 + dt.timedelta(seconds=1))  # a is now stale
        with self.assertRaises(self.Fence) as ctx:
            self._publish(a["fencing_token"])
        self.assertIn("STALE_FENCING_TOKEN", str(ctx.exception))
        self.assertFalse((self.webroot / "index.html").exists())  # no mutation admitted

    # ---------- remote script safety (run directly) ----------
    def _payload(self, files, mode="install", root_identity=None):
        rid = root_identity
        if rid is None:
            rb = self.m.run_remote_local({"mode": "readback", "webroot": str(self.webroot),
                                          "files": [{"relpath": f["relpath"]} for f in files]})
            rid = rb["root_identity"]
        return {"mode": mode, "webroot": str(self.webroot), "root_identity": rid, "files": files}

    def _b64(self, data):
        import base64
        return base64.b64encode(data).decode()

    def test_path_traversal_rejected(self):
        import base64
        body = self._b64(b"evil")
        files = [{"relpath": "../escape.html", "sha256": __import__("hashlib").sha256(b"evil").hexdigest(),
                  "expected_previous_sha256": None, "body": body}]
        with self.assertRaises(RuntimeError) as ctx:
            self.m.run_remote_local(self._payload(files))
        self.assertIn("UNSAFE_RELPATH", str(ctx.exception))

    def test_absolute_path_rejected(self):
        files = [{"relpath": "/etc/x", "sha256": __import__("hashlib").sha256(b"e").hexdigest(),
                  "expected_previous_sha256": None, "body": self._b64(b"e")}]
        with self.assertRaises(RuntimeError) as ctx:
            self.m.run_remote_local(self._payload(files))
        self.assertIn("UNSAFE_RELPATH", str(ctx.exception))

    def test_symlink_component_rejected(self):
        outside = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(outside, ignore_errors=True))
        os.symlink(outside, self.webroot / "link")  # a symlinked directory in the webroot
        files = [{"relpath": "link/x.html", "sha256": __import__("hashlib").sha256(b"e").hexdigest(),
                  "expected_previous_sha256": None, "body": self._b64(b"e")}]
        with self.assertRaises(RuntimeError):  # O_NOFOLLOW on the symlinked component fails
            self.m.run_remote_local(self._payload(files))
        self.assertFalse((outside / "x.html").exists())

    def test_payload_sha_mismatch_rejected(self):
        files = [{"relpath": "a.html", "sha256": "0" * 64,  # wrong sha for the body
                  "expected_previous_sha256": None, "body": self._b64(b"real")}]
        with self.assertRaises(RuntimeError) as ctx:
            self.m.run_remote_local(self._payload(files))
        self.assertIn("STATIC_PAYLOAD_MISMATCH", str(ctx.exception))

    def test_cas_predecessor_mismatch_rejected(self):
        import hashlib
        # install v1
        v1 = b"v1"
        files1 = [{"relpath": "a.html", "sha256": hashlib.sha256(v1).hexdigest(),
                   "expected_previous_sha256": None, "body": self._b64(v1)}]
        self.m.run_remote_local(self._payload(files1))
        # now try to install v2 asserting the WRONG predecessor
        v2 = b"v2"
        files2 = [{"relpath": "a.html", "sha256": hashlib.sha256(v2).hexdigest(),
                   "expected_previous_sha256": "f" * 64, "body": self._b64(v2)}]
        with self.assertRaises(RuntimeError) as ctx:
            self.m.run_remote_local(self._payload(files2))
        self.assertIn("STATIC_PREDECESSOR_CHANGED", str(ctx.exception))
        self.assertEqual((self.webroot / "a.html").read_bytes(), v1)  # unchanged

    # ---------- manifest safety ----------
    def test_manifest_rejects_source_symlink(self):
        self._write("real.html", b"x")
        os.symlink(self.source / "real.html", self.source / "link.html")
        with self.assertRaises(ValueError) as ctx:
            self.m.build_manifest(self.source)
        self.assertIn("SYMLINK_IN_SOURCE", str(ctx.exception))

    def test_manifest_rejects_oversize_file(self):
        self._write("big.bin", b"x" * 2048)
        with self.assertRaises(ValueError) as ctx:
            self.m.build_manifest(self.source, limit=1024)
        self.assertIn("FILE_TOO_LARGE", str(ctx.exception))

    # ---------- A07.5: large file via stdin (beyond argv ARG_MAX) ----------
    def test_large_file_publishes_via_stdin(self):
        big = b"x" * (2 * 1024 * 1024)  # 2 MiB, far beyond a safe argv size
        self._write("big.bin", big)
        a = self.lease.acquire(self.store, "writerA", require_authority=False, now=T0)
        result = self._publish(a["fencing_token"])
        self.assertEqual(result["resolution"], "VERIFIED")
        self.assertEqual((self.webroot / "big.bin").read_bytes(), big)

    # ---------- A07.1b / A07.6: restart converges to the full consistent tree ----------
    def test_restart_converges_after_partial(self):
        import hashlib
        self._write("a.html", b"A")
        self._write("b.html", b"B")
        self._write("c.html", b"C")
        # Simulate a crash mid-publish: only a.html reached the webroot.
        rb = self.m.run_remote_local({"mode": "readback", "webroot": str(self.webroot),
                                      "files": [{"relpath": "a.html"}]})
        self.m.run_remote_local({"mode": "install", "webroot": str(self.webroot),
                                 "root_identity": rb["root_identity"], "files": [
                                     {"relpath": "a.html", "sha256": hashlib.sha256(b"A").hexdigest(),
                                      "expected_previous_sha256": None,
                                      "body": __import__("base64").b64encode(b"A").decode()}]})
        self.assertTrue((self.webroot / "a.html").exists() and not (self.webroot / "b.html").exists())
        # Re-run the full publish: a.html ALREADY_PRESENT, b/c INSTALLED -> consistent tree.
        a = self.lease.acquire(self.store, "writerA", require_authority=False, now=T0)
        result = self._publish(a["fencing_token"])
        self.assertEqual(result["resolution"], "VERIFIED")
        self.assertEqual((self.webroot / "b.html").read_bytes(), b"B")
        self.assertEqual((self.webroot / "c.html").read_bytes(), b"C")
        effects = {f["relpath"]: f["effect"] for f in result["files"]}
        self.assertEqual(effects["a.html"], "ALREADY_PRESENT")

    def test_manifest_is_deterministic_and_posix(self):
        self._write("b/2.html", b"2")
        self._write("a/1.html", b"1")
        rels = [e["relpath"] for e in self.m.build_manifest(self.source)]
        self.assertEqual(rels, sorted(rels))
        self.assertIn("a/1.html", rels)


if __name__ == "__main__":
    unittest.main()
