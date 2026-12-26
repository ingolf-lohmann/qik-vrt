# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""D5: runs that start while the watchdog reads the inventory do not invalidate it.

Observed 25.12.2026: total_count grew between two pages (134 runs, 100 read), the whole observation was
discarded and the watchdog went red. The newest run of the first page bounds the snapshot."""
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from tools import qikvrt_reflexive_repository_watchdog as subject

HEAD, START = "a" * 40, datetime(2026, 12, 25, tzinfo=timezone.utc)


def run(number):
    return {"id": number, "head_sha": HEAD, "created_at": (START + timedelta(seconds=number)).isoformat()}


class InventoryWhileRunsStart(unittest.TestCase):
    def collect(self, count, *, new_per_request):
        runs, requests = [run(n) for n in range(count, 0, -1)], []

        def read(endpoint, destination):
            query = parse_qs(urlsplit(endpoint).query)
            chosen, bound = list(runs), query.get("created", [None])[0]
            if bound:
                self.assertTrue(bound.startswith("<="), bound)
                limit = datetime.fromisoformat(bound[2:].replace("Z", "+00:00"))
                chosen = [r for r in runs if datetime.fromisoformat(r["created_at"]) <= limit]
            page = int(query["page"][0])
            requests.append(endpoint)
            for _ in range(new_per_request):
                runs.insert(0, run(len(runs) + 1))
            return {"total_count": len(chosen), "workflow_runs": chosen[(page - 1) * 100:page * 100]}
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(subject, "_readback_page", side_effect=read):
            value = subject.collect_runs(repository="example/qik-vrt", expected_head=HEAD, directory=pathlib.Path(directory))
        return value, requests

    def test_new_runs_do_not_break_the_snapshot(self):
        value, requests = self.collect(234, new_per_request=3)
        self.assertEqual((value["truncated"], value["first_blocker"]), (False, None))
        self.assertEqual([r["id"] for r in value["workflow_runs"]], list(range(234, 0, -1)))
        self.assertEqual((value["total_count"], len(requests)), (234, 3))      # no additional request

    def test_quiet_and_empty_inventories_are_unchanged(self):
        for count, pages in ((0, 1), (1, 1), (100, 1), (213, 3)):
            with self.subTest(count):
                value, requests = self.collect(count, new_per_request=0)
                self.assertEqual((value["truncated"], len(value["workflow_runs"]), len(requests)), (False, count, pages))


if __name__ == "__main__":
    unittest.main()
