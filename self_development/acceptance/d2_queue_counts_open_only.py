# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D2: joining the integration queue drops closed pull requests, so the position is a real one.

Observed 24.12.2026: #907 and #908 were closed and still counted; #909 was told position 4."""
import contextlib
import datetime as dt
import io
import json
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tools import qikvrt_integration_queue as subject

NOW = dt.datetime(2026, 12, 25, tzinfo=dt.timezone.utc)


def state(*numbers):
    return {**subject.empty_state(), "queue": [{"pr": n, "enqueued_at": "2026-12-24T00:00:00Z"} for n in numbers]}


class QueueCountsOpenOnly(unittest.TestCase):
    def test_closed_entries_are_dropped_and_order_is_kept(self):
        out = subject.enqueue(state(905, 907, 908, 909), NOW, 910, lambda n: n not in (907, 908))
        self.assertEqual([e["pr"] for e in out["state"]["queue"]], [905, 909, 910])
        self.assertEqual((out["result"], out["position"]), ("ENQUEUED", 3))

    def test_without_the_check_nothing_changes(self):
        out = subject.enqueue(state(905, 907), NOW, 910)
        self.assertEqual(([e["pr"] for e in out["state"]["queue"]], out["position"]), ([905, 907, 910], 3))

    def test_command_line_uses_the_check(self):
        out = io.StringIO()
        with mock.patch.object(subject, "GhApi", return_value=None), \
                mock.patch.object(subject, "_pr_open", lambda api, n: n != 907), \
                mock.patch.object(subject, "transact", lambda api, change: change(state(905, 907), NOW)), \
                contextlib.redirect_stdout(out):
            self.assertEqual(subject.main(["enqueue", "--pr", "910"]), 0)
        self.assertEqual([e["pr"] for e in json.loads(out.getvalue())["queue"]], [905, 910])


if __name__ == "__main__":
    unittest.main()
