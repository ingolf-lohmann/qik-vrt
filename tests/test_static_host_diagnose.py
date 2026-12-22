#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Read-only classification contract for tools/qikvrt_static_host_diagnose.py.

Verifies the fail-closed, mutation-free, Mesh-independent diagnosis without any
host binding present: every case returns a stable code and never raises.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import pathlib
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


def _args(**kw):
    base = dict(production_binding=None, binding_sha256=None, receipts=None,
               s1_config_path=None, s1_admission_path=None, s1_admission_sha256=None,
               attempt_host_readback=False)
    base.update(kw)
    return types.SimpleNamespace(**base)


class StaticHostDiagnoseTests(unittest.TestCase):
    def setUp(self):
        self.mod = _load()

    def test_no_reference_is_reference_missing(self):
        result = self.mod.diagnose(_args())
        self.assertEqual(result["diagnostic_code"], "HOLD_BINDING_REFERENCE_MISSING")
        self.assertFalse(result["mutation"])
        self.assertFalse(result["host_contacted"])
        self.assertTrue(result["mesh_independent"])

    def test_missing_file_is_unresolved(self):
        result = self.mod.diagnose(_args(production_binding=pathlib.Path("/tmp/does-not-exist.json"),
                                         binding_sha256="a" * 64))
        self.assertEqual(result["diagnostic_code"], "HOLD_BINDING_UNRESOLVED")

    def test_digest_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "binding.json"
            path.write_bytes(b'{"x":1}')
            os.chmod(path, 0o600)
            result = self.mod.diagnose(_args(production_binding=path, binding_sha256="a" * 64))
        self.assertEqual(result["diagnostic_code"], "HOLD_BINDING_DIGEST_MISMATCH")

    def test_valid_digest_wrong_schema_is_unresolved(self):
        with tempfile.TemporaryDirectory() as d:
            path = pathlib.Path(d) / "binding.json"
            data = b'{"x":1}'
            path.write_bytes(data)
            os.chmod(path, 0o600)
            digest = hashlib.sha256(data).hexdigest()
            result = self.mod.diagnose(_args(production_binding=path, binding_sha256=digest))
        self.assertEqual(result["diagnostic_code"], "HOLD_BINDING_UNRESOLVED")

    def test_all_codes_are_declared(self):
        for code in ("HOLD_BINDING_REFERENCE_MISSING", "HOLD_BINDING_UNRESOLVED",
                     "HOLD_BINDING_DIGEST_MISMATCH", "HOLD_EXECUTOR_UNAVAILABLE",
                     "HOLD_HOST_IDENTITY_MISMATCH", "HOLD_HOST_AUTH_REJECTED",
                     "HOLD_WRITER_ADMISSION_FAILED", "HOLD_SESSION_EXPIRED"):
            self.assertIn(code, self.mod.CODES)


if __name__ == "__main__":
    unittest.main()
