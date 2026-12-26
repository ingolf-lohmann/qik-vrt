# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The sequence mirror takes its order over from the carriers and changes nothing."""
from __future__ import annotations

import inspect
import json
import re
import unittest

from tools import qikvrt_megast_executor as executor
from tools import qikvrt_sequence_mirror as M

T = [f"2026-12-26T0{n}:00:00Z" for n in range(8)]


def claimed(epoch, items, recovered=None):
    return {"epoch": epoch, "phase": "CLAIMED", "unit": {"items": dict.fromkeys(items, "d"),
            "recovered_from_epoch": recovered}, "receipts": {}}


def queued(waiting, seat=None):
    return {"epoch": 1, "queue": [{"pr": n, "enqueued_at": T[0]} for n in waiting],
            "lease": seat and {"pr": seat, "granted_at": T[1], "expires_at": T[2]}}


class SequenceMirrorTests(unittest.TestCase):
    def seen(self, title="t", **more):
        item = {"id": "X", "title": title, "priority": 1, "status": "open", "authorization": "granted",
                "capability": "needs_megast", "gate": "none", "blocked_by": [], "runner_handler": "node_readback"}
        plan = executor.projection([item], None, None, "a" * 40, executor.parse_time(T[6]), nodes=[
            {"node_id": "github-actions-runner", "authorized": True, "reachable": True,
             "capabilities": ["needs_megast"]}], bindings=[])
        states = [(T[1], queued([7, 5])), (T[2], queued([5], 7)), (T[4], queued([5]))]
        given = dict(projection=plan, queue_commit="b" * 40, queue_state=states[-1][1], main_head="c" * 40,
                     open_prs={5: "five", 9: "nine"}, titles={7: "seven"}, control_states=[], queue_states=states,
                     merges=[(T[3], 7, "seven (#7)"), (T[5], 9, "nine (#9)"), (T[0], 3, "three (#3)")],
                     since=T[0], complete=True)
        return M.compose(**{**given, **more})

    def test_merged_number_reads_only_what_the_commit_names(self):
        self.assertEqual(M.merged_number("Merge pull request #883 from a/b"), 883)
        self.assertEqual(M.merged_number("fix: x (#924) (#926)"), 926)
        self.assertIsNone(M.merged_number("fix: follow-up to #12 in the text"))

    def test_an_interrupted_run_and_its_successor(self):
        done = {"epoch": 2, "phase": "IDLE", "receipts": {"A": {"state": "DONE", "epoch": 2},
                                                           "B": {"state": "ATTEMPTED", "epoch": 1}}}
        runs, events = M.executor_events([(T[0], claimed(1, "AB")), (T[1], claimed(2, "AB", 1)), (T[2], done)])
        self.assertEqual([(r["interrupted"], r["to"]) for r in runs], [(True, T[1]), (False, T[2])])
        self.assertEqual([e["kind"] for e in events], ["claim", "claim", "release"])
        self.assertEqual(events[1]["resumes"], 1)
        self.assertEqual(events[2]["results"], {"A": "DONE"})    # B's receipt belongs to an earlier run

    def test_queue_history_becomes_stretches_and_events(self):
        stretches, events = M.queue_events([(T[1], queued([7, 5])), (T[2], queued([5], 7)), (T[4], queued([5]))])
        self.assertEqual([(s["pr"], s["place"], s["from"], s["to"]) for s in stretches],
                         [(5, "waiting", T[1], None), (7, "waiting", T[1], T[2]), (7, "seat", T[2], T[4])])
        self.assertEqual([(e["kind"], e["pr"]) for e in events], [("admitted", 7), ("left", 7)])

    def test_the_order_is_the_carriers_order(self):
        seen = self.seen()
        self.assertEqual(seen["integration"]["waiting"], [5])
        self.assertEqual((seen["integration"]["open"], seen["integration"]["not_queued"]), (2, 1))
        self.assertEqual(seen["projection"]["ready"], ["X"])
        self.assertFalse(seen["authority"] or seen["scheduler"] or seen["grants_execution"])

    def test_a_merge_says_whether_it_held_the_seat_or_that_nobody_knows(self):
        seats = {e["pr"]: e["seat"] for e in self.seen()["events"] if e["kind"] == "merged"}
        self.assertEqual(seats, {3: None, 7: True, 9: False})    # 3 was merged before the first queue state

    def test_page_holds_the_data_and_reaches_no_network(self):
        seen = self.seen(title="</script><script>alert(1)</script>", titles={7: "</script>"})
        template = M.TEMPLATE.read_text(encoding="utf-8")
        page = M.render(seen)
        self.assertEqual(page.count("</script>"), template.count("</script>"))
        embedded = page.split('id="sequence">', 1)[1].split("</script>", 1)[0]
        self.assertEqual(json.loads(embedded), json.loads(json.dumps(seen)))
        for forbidden in ("fetch(", "XMLHttpRequest", "innerHTML", "setInterval", "setTimeout", "localStorage",
                          "WebSocket", "EventSource", "<form", "src="):
            self.assertNotIn(forbidden, template)
        with self.assertRaises(executor.Hold):
            M.render(seen, "no slot")

    def test_the_program_only_reads(self):
        source = inspect.getsource(M)
        self.assertEqual(set(re.findall(r'api\.call\("([A-Z]+)"', source)), {"GET"})
        self.assertEqual(set(re.findall(r'(?<![\w.])git\("([a-z-]+)"', source)), {"fetch", "rev-parse", "show", "log"})
        for writer in ("queue.transact", "queue.enqueue", "queue.admit", "queue.promote", "publish(",
                       "executor.write", "executor.claim", "executor.release"):
            self.assertNotIn(writer, source)


if __name__ == "__main__":
    unittest.main()
