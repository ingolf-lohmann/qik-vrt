# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Path B: the claude:mirror node grant reads its token from an owner-only 0600 file.

These tests prove the grant is a node service credential (a file token used as an HMAC
key), never an SSO/session replay, and that it fails closed: an empty, absent or wrongly
permissioned token_file makes the config load raise, so the mesh cannot run without the
owner-placed node token.
"""
import os
import tempfile
import unittest
from pathlib import Path

from tools.qikvrt_self_host import owner_rest_grants

_TERMINAL = "T" * 40  # the read-only terminal key, distinct from any grant token


def _config(token_file: str) -> dict:
    return {"owner_rest_grants": [{"principal": "claude:mirror",
                                   "token_file": token_file,
                                   "permissions": ["prepare", "commit", "readback"]}]}


class ClaudeMirrorNodeGrant(unittest.TestCase):

    def test_valid_0600_token_file_yields_claude_mirror_grant(self):
        with tempfile.TemporaryDirectory() as d:
            tf = Path(d) / "claude-mirror.token"
            tf.write_text("N" * 40)
            os.chmod(tf, 0o600)
            grants = owner_rest_grants(_config(str(tf)), _TERMINAL)
            self.assertEqual(len(grants), 1)
            self.assertEqual(grants[0]["principal"], "claude:mirror")
            self.assertEqual(grants[0]["permissions"], ["prepare", "commit", "readback"])
            self.assertEqual(grants[0]["token"], "N" * 40)

    def test_empty_token_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            tf = Path(d) / "claude-mirror.token"
            tf.write_text("")
            os.chmod(tf, 0o600)
            with self.assertRaises(ValueError):
                owner_rest_grants(_config(str(tf)), _TERMINAL)

    def test_absent_token_file_fails_closed(self):
        # Fail closed either way: a wrong-shape path raises ValueError, a simply absent
        # file raises OSError. Both abort the config load, so the mesh cannot start.
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises((ValueError, OSError)):
                owner_rest_grants(_config(str(Path(d) / "missing.token")), _TERMINAL)

    def test_world_readable_token_file_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            tf = Path(d) / "claude-mirror.token"
            tf.write_text("N" * 40)
            os.chmod(tf, 0o644)
            with self.assertRaises(ValueError):
                owner_rest_grants(_config(str(tf)), _TERMINAL)


if __name__ == "__main__":
    unittest.main()
