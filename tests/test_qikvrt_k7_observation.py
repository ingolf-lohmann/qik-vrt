# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Amended K7 (QIKVRT_K7_FILESYSTEM_PURITY_AMENDMENT_20261223_V1): non-perturbing
observation requires equal logical state AND equal sealed filesystem digest AND
no mutation event during the observation."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tests.test_qikvrt_watchdog_readback import make_sink  # noqa: E402
from tools import qikvrt_watchdog_readback as rb  # noqa: E402
import src.qikvrt_temdd_event_ledger as ledger  # noqa: E402

SUBJECT = {"repository": "ingolf-lohmann/qik-vrt", "pr": 447, "head": "a" * 40, "tree": "b" * 40}
EVENT = {"schema": ledger.SCHEMA, "kind": "READBACK", "subject": SUBJECT,
         "provenance": {"source": "transputer", "native_event_id": "fixture:k7"},
         "observed_at": "2026-12-23T00:00:00Z", "message": "fixture only", "payload": {}}


class K7Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def sealed_ledger(self):
        state = self.dir / "state"
        writer = ledger.Ledger(state, SUBJECT)
        writer.append(EVENT)
        writer.close()
        return state

    def test_digest_is_deterministic_and_itself_non_perturbing(self):
        sink = make_sink(self.dir / "private")
        first = rb.sealed_fs_digest(sink.parent)
        record = rb.k7_observe([sink.parent], lambda: rb.sealed_fs_digest(sink.parent))
        self.assertEqual(record["verdict"], "K7_ESTABLISHED")
        self.assertEqual(record["observation"]["digest"], first["digest"])
        self.assertEqual(rb.sealed_fs_digest(sink.parent)["digest"], first["digest"])

    def test_descriptor_bound_control_plane_read_establishes_k7(self):
        sink = make_sink(self.dir / "private")
        record = rb.k7_observe([sink.parent], lambda: rb.observe_control_plane(sink, now=rb.datetime.now(rb.timezone.utc)))
        self.assertEqual(record["observation"]["state"], "OBSERVED")
        self.assertEqual((record["verdict"], record["mutation_event_count"]), ("K7_ESTABLISHED", 0))

    def test_ledger_read_only_path_violates_amended_k7_although_frontier_is_equal(self):
        state = self.sealed_ledger()
        protected = state / "temdd"

        def frontier():
            reader = ledger.Ledger(state, SUBJECT, read_only=True)
            try:
                return reader.history_frontier()
            finally:
                reader.close()
        protected_files = sorted(p.name for p in protected.iterdir())
        self.assertNotIn("events.sqlite3-wal", protected_files)
        record = rb.k7_observe([protected], frontier)
        self.assertEqual(record["observation"], frontier())             # logical state (legacy K7) unchanged
        self.assertEqual(record["verdict"], "K7_VIOLATED_OR_UNDECIDABLE")
        names = {e["name"] for e in record["mutation_events"]}
        self.assertTrue({"events.sqlite3-wal", "events.sqlite3-shm"} & names)

    def test_transient_mutation_undone_before_the_closing_digest_is_still_a_violation(self):
        sink = make_sink(self.dir / "private")

        def sneaky():
            tmp = sink.parent / "scratch"
            tmp.write_bytes(b"x")
            tmp.unlink()
            return "done"
        record = rb.k7_observe([sink.parent], sneaky)
        self.assertEqual(record["fs_digest_before"], record["fs_digest_after"])   # digest alone would pass
        self.assertEqual(record["verdict"], "K7_VIOLATED_OR_UNDECIDABLE")
        self.assertGreaterEqual(record["mutation_event_count"], 2)

    def test_attribute_change_is_seen(self):
        sink = make_sink(self.dir / "private")
        record = rb.k7_observe([sink.parent], lambda: os.utime(sink, ns=(1, 1)))
        self.assertEqual(record["verdict"], "K7_VIOLATED_OR_UNDECIDABLE")

    def test_logical_state_change_is_a_violation(self):
        sink = make_sink(self.dir / "private")
        states = iter([("h1", "j", "l"), ("h2", "j", "l")])
        record = rb.k7_observe([sink.parent], lambda: None, logical_state=lambda: next(states))
        self.assertFalse(record["logical_state_equal"])
        self.assertEqual(record["verdict"], "K7_VIOLATED_OR_UNDECIDABLE")

    def test_symlinked_protected_directory_is_refused(self):
        sink = make_sink(self.dir / "private")
        link = self.dir / "link"
        link.symlink_to(sink.parent)
        with self.assertRaisesRegex(rb.ReadbackHold, "K7_PROTECTED_DIRECTORY_REQUIRED"):
            rb.sealed_fs_digest(link)

    def test_cli_control_plane_k7(self):
        sink = make_sink(self.dir / "private")
        import contextlib
        import io
        import json
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = rb.main(["control-plane", "--control-plane", str(sink), "--k7"])
        record = json.loads(out.getvalue())
        self.assertEqual((code, record["state"], record["verdict"]), (0, "OBSERVED", "K7_ESTABLISHED"))


if __name__ == "__main__":
    unittest.main()
