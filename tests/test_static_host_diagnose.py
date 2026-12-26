#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Classification + hardening contract for tools/qikvrt_static_host_diagnose.py.

Covers the #787 review items: verdict-bound exit code (D01), executor precondition
semantics (D02), lease held across readback (D03), ambiguous transport outcome not
asserted as auth rejection (D04), reserved codes (D05), scoped readiness (D06), and
allowlisted error tokens with no path leakage (redaction).
"""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
MODULE = ROOT / "tools" / "qikvrt_static_host_diagnose.py"


def _load():
    spec = importlib.util.spec_from_file_location("qikvrt_static_host_diagnose", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_sibling(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _args(**kw):
    base = dict(production_binding=None, binding_sha256=None, receipts=None,
               s1_config_path=None, s1_admission_path=None, s1_admission_sha256=None,
               lease_store=None, require_s1_admission=False, attempt_host_readback=False)
    base.update(kw)
    return types.SimpleNamespace(**base)


def _stub_provider(*, binding=None, binding_exc=None, read_exc=None, lock_exc=None, pinned_exc=None):
    class _Receipts:
        def __init__(self, directory):
            self.directory = directory

        @contextlib.contextmanager
        def locked(self):
            if lock_exc is not None:
                raise lock_exc
            yield

    def static_binding(path, sha):
        if binding_exc is not None:
            raise binding_exc
        return binding if binding is not None else {"webroot": "/var/www"}

    def pinned(path, sha):
        if pinned_exc is not None:
            raise pinned_exc
        return {"ok": True}

    def static_read(value):
        if read_exc is not None:
            raise read_exc
        return {"schema": "qikvrt-static-host-readback/v1", "sha256": "x"}

    return types.SimpleNamespace(static_binding=static_binding, pinned=pinned,
                                 static_read=static_read, Receipts=_Receipts)


class StaticHostDiagnoseTests(unittest.TestCase):
    def setUp(self):
        self.mod = _load()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        # An existing binding file so stage-1 reference checks pass; its content is
        # irrelevant whenever static_binding is stubbed.
        self.binding = pathlib.Path(self._tmp.name) / "binding.json"
        self.binding.write_bytes(b"{}")
        os.chmod(self.binding, 0o600)

    def _use_stub(self, **kw):
        """Install a stub provider and a present ssh client for stage 2+ tests."""
        self.mod._provider = lambda: _stub_provider(**kw)
        self.mod.shutil.which = lambda name: "/usr/bin/ssh"
        return dict(production_binding=self.binding, binding_sha256="a" * 64)

    # --- real provider: reference/binding/integrity classification ---
    def test_no_reference_is_reference_missing(self):
        r = self.mod.diagnose(_args())
        self.assertEqual(r["diagnostic_code"], "HOLD_BINDING_REFERENCE_MISSING")
        self.assertFalse(r["mutation"])
        self.assertFalse(r["host_contacted"])

    def test_missing_file_is_unresolved(self):
        r = self.mod.diagnose(_args(production_binding=pathlib.Path("/tmp/does-not-exist.json"),
                                    binding_sha256="a" * 64))
        self.assertEqual(r["diagnostic_code"], "HOLD_BINDING_UNRESOLVED")

    def test_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "binding.json"
            path.write_bytes(b'{"x":1}')
            os.chmod(path, 0o600)
            r = self.mod.diagnose(_args(production_binding=path, binding_sha256="a" * 64))
        self.assertEqual(r["diagnostic_code"], "HOLD_BINDING_DIGEST_MISMATCH")
        self.assertEqual(r["error_token"], "PROVIDER_INPUT_PIN_MISMATCH")

    def test_valid_digest_wrong_schema_is_unresolved(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "binding.json"
            data = b'{"x":1}'
            path.write_bytes(data)
            os.chmod(path, 0o600)
            digest = hashlib.sha256(data).hexdigest()
            r = self.mod.diagnose(_args(production_binding=path, binding_sha256=digest))
        self.assertEqual(r["diagnostic_code"], "HOLD_BINDING_UNRESOLVED")
        self.assertEqual(r["error_token"], "HOLD_EXACT_IONOS_VPS_STATIC_BINDING_REQUIRED")

    # --- redaction: no path leakage, allowlisted token only ---
    def test_error_token_is_allowlisted_and_redacts_paths(self):
        import json
        secret = "/home/alex/.ssh/id_ed25519"
        base = self._use_stub(binding_exc=ValueError(secret + " OWNER_ONLY_PRIVATE_PATH_REQUIRED"))
        r = self.mod.diagnose(_args(**base))
        blob = json.dumps(r)
        self.assertNotIn(secret, blob)
        self.assertNotIn("/home/alex", blob)
        self.assertIn(r["error_token"], self.mod.ALLOWED_ERROR_TOKENS)
        self.assertEqual(r["error_token"], "OWNER_ONLY_PRIVATE_PATH_REQUIRED")

    def test_unknown_error_is_unclassified(self):
        import json
        base = self._use_stub(binding_exc=ValueError("/private/leak this is a raw message"))
        r = self.mod.diagnose(_args(**base))
        self.assertEqual(r["error_token"], "UNCLASSIFIED")
        self.assertNotIn("/private/leak", json.dumps(r))

    # --- D06: scoped readiness ---
    def test_binding_only_without_s1_is_not_executor_ready(self):
        r = self.mod.diagnose(_args(**self._use_stub()))
        self.assertEqual(r["diagnostic_code"], "BINDING_RESOLVED")

    def test_require_s1_without_refs_holds(self):
        base = self._use_stub()
        r = self.mod.diagnose(_args(require_s1_admission=True, **base))
        self.assertEqual(r["diagnostic_code"], "HOLD_BINDING_REFERENCE_MISSING")

    def test_full_s1_is_executor_ready(self):
        base = self._use_stub()
        cfg = pathlib.Path(self._tmp.name) / "config.json"; cfg.write_bytes(b"{}")
        adm = pathlib.Path(self._tmp.name) / "admission.json"; adm.write_bytes(b"{}")
        r = self.mod.diagnose(_args(s1_config_path=cfg, s1_admission_path=adm,
                                    s1_admission_sha256="b" * 64, **base))
        self.assertEqual(r["diagnostic_code"], "BINDING_RESOLVED_EXECUTOR_READY")

    # --- D04: ambiguous transport outcome ---
    def test_ssh_unverified_is_contact_unverified_not_auth_rejected(self):
        base = self._use_stub(read_exc=ValueError("HOLD_STATIC_SSH_OUTCOME_UNVERIFIED"))
        r = self.mod.diagnose(_args(attempt_host_readback=True, **base))
        self.assertEqual(r["diagnostic_code"], "HOLD_HOST_CONTACT_UNVERIFIED")
        self.assertTrue(r["host_contacted"])

    def test_host_key_change_is_identity_mismatch(self):
        base = self._use_stub(read_exc=ValueError("HOLD_SSH_HOST_KEY_BINDING_CHANGED"))
        r = self.mod.diagnose(_args(attempt_host_readback=True, **base))
        self.assertEqual(r["diagnostic_code"], "HOLD_HOST_IDENTITY_MISMATCH")

    # --- D03: lease held across readback ---
    def test_lease_held_through_readback(self):
        base = self._use_stub()
        r = self.mod.diagnose(_args(receipts=pathlib.Path(self._tmp.name),
                                    attempt_host_readback=True, **base))
        self.assertEqual(r["writer_lease"], "held_through_readback")
        self.assertEqual(r["diagnostic_code"], "HOST_READBACK_OK")

    def test_lease_probe_without_readback(self):
        base = self._use_stub()
        r = self.mod.diagnose(_args(receipts=pathlib.Path(self._tmp.name), **base))
        self.assertEqual(r["writer_lease"], "probe_acquired")

    def test_writer_admission_failure(self):
        base = self._use_stub(lock_exc=OSError("locked"))
        r = self.mod.diagnose(_args(receipts=pathlib.Path(self._tmp.name), **base))
        self.assertEqual(r["diagnostic_code"], "HOLD_WRITER_ADMISSION_FAILED")

    # --- D01: verdict-bound exit code (subprocess) ---
    def test_exit_code_is_two_on_hold(self):
        proc = subprocess.run([sys.executable, "-B", str(MODULE)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("HOLD_BINDING_REFERENCE_MISSING", proc.stdout)

    # --- D05: session expiry is functionally detected via the fenced lease ---
    def test_expired_lease_yields_session_expired(self):
        import datetime as dt
        lease = _load_sibling("qikvrt_static_writer_lease")
        store = pathlib.Path(self._tmp.name) / "lease"
        store.mkdir(mode=0o700)
        past = dt.datetime(2020, 1, 1, tzinfo=dt.timezone.utc)
        lease.acquire(store, "writerA", require_authority=False, lease_seconds=1, now=past)  # long expired
        base = self._use_stub()
        r = self.mod.diagnose(_args(lease_store=store, **base))
        self.assertEqual(r["diagnostic_code"], "HOLD_SESSION_EXPIRED")
        self.assertTrue(r["checked"]["lease_session"])

    def test_reserved_codes_declared(self):
        self.assertIn("HOLD_HOST_AUTH_REJECTED", self.mod.CODES)
        self.assertIn("HOLD_SESSION_EXPIRED", self.mod.CODES)


if __name__ == "__main__":
    unittest.main()
