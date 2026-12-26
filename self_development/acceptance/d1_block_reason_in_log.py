# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D1: a BLOCK of the self-heal tool names its reason on stderr; stdout stays the unchanged receipt.

The workflow redirects stdout to a file, so run 51669951617 failed with exit 2 and an empty log."""
import contextlib
import io
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tools import qikvrt_autonomous_self_heal as subject


class BlockReasonInLog(unittest.TestCase):
    def test_reason_on_stderr_and_receipt_on_stdout(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = subject.main(["repair-consume"])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out.getvalue()), {
            "state": "BLOCK", "failure_class": "AUTONOMOUS_SELF_HEAL_BLOCKED",
            "detail": "repair input, authenticated observations and current subject required"})
        self.assertIn("repair input, authenticated observations and current subject required", err.getvalue())


if __name__ == "__main__":
    unittest.main()
