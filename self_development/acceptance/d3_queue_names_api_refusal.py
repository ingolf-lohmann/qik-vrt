# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D3: a refused GitHub call ends the queue command with a named HOLD, not with a traceback.

Observed 25.12.2026: promote of #912 was refused (405, required check expected) and printed a traceback."""
import contextlib
import io
import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tools import qikvrt_integration_queue as subject


class QueueNamesApiRefusal(unittest.TestCase):
    def run_with(self, error):
        def refuse(*_):
            raise error
        out = io.StringIO()
        with mock.patch.object(subject, "GhApi", return_value=None), mock.patch.object(subject, "promote", refuse), \
                contextlib.redirect_stdout(out):
            code = subject.main(["promote", "--pr", "912", "--head", "a" * 40])
        return code, json.loads(out.getvalue())

    def test_api_refusal_is_a_named_hold(self):
        code, receipt = self.run_with(subject.ApiError(405, "Required status check expected"))
        self.assertEqual((code, receipt["state"]), (1, "HOLD"))
        self.assertIn("405", receipt["reason"])
        self.assertIn("Required status check expected", receipt["reason"])

    def test_queue_hold_is_unchanged(self):
        self.assertEqual(self.run_with(subject.QueueHold("NO_LEASE")), (1, {"state": "HOLD", "reason": "NO_LEASE"}))


if __name__ == "__main__":
    unittest.main()
