# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D4: joining the queue twice answers with the place already held."""
import datetime as dt
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tools import qikvrt_integration_queue as subject

NOW = dt.datetime(2026, 12, 25, tzinfo=dt.timezone.utc)


def state(*numbers, lease=None):
    return {**subject.empty_state(), "lease": lease,
            "queue": [{"pr": n, "enqueued_at": "2026-12-24T00:00:00Z"} for n in numbers]}


class PositionWhenAlreadyQueued(unittest.TestCase):
    def test_place_in_the_queue(self):
        out = subject.enqueue(state(7, 8, 9), NOW, 8)
        self.assertEqual((out["result"], out["position"], len(out["state"]["queue"])), ("ALREADY_QUEUED", 2, 3))

    def test_lease_holder_has_position_zero(self):
        out = subject.enqueue(state(7, lease={"pr": 5}), NOW, 5)
        self.assertEqual((out["result"], out["position"]), ("ALREADY_QUEUED", 0))

    def test_new_entry_is_unchanged(self):
        out = subject.enqueue(state(7), NOW, 8)
        self.assertEqual((out["result"], out["position"]), ("ENQUEUED", 2))


if __name__ == "__main__":
    unittest.main()
