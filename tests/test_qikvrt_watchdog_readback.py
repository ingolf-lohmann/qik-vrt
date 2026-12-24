# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Regressions R01-R11 for the read-only watchdog readback (R12 needs a live schedule)."""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import qikvrt_watchdog_readback as rb  # noqa: E402
from tools import qikvrt_authority_transition as transition  # noqa: E402

REPO = "ingolf-lohmann/qik-vrt"
ISSUE = 765
NOW = datetime(2026, 12, 22, 10, 30, tzinfo=timezone.utc)


def comment(identifier, body, updated="2026-12-22T09:48:28Z", created=None):
    return {"id": identifier, "body": body, "user": {"login": "RaumzeitTerminal"},
            "issue_url": f"https://api.github.com/repos/{REPO}/issues/{ISSUE}",
            "created_at": created or updated, "updated_at": updated}


class ListServer:
    """Fake GitHub: list endpoint works; single-comment endpoint always fails."""

    def __init__(self, comments, page_size=rb.PAGE_SIZE):
        self.comments = list(comments)
        self.page_size = page_size
        self.calls = []

    def __call__(self, endpoint, destination):
        self.calls.append(endpoint)
        if "/issues/comments/" in endpoint:
            raise rb.ReadbackHold("SINGLE_ID_GET_FAILED")
        assert f"repos/{REPO}/issues/{ISSUE}/comments?" in endpoint
        page = int(endpoint.rsplit("page=", 1)[1])
        since = None
        if "since=" in endpoint:
            since = endpoint.split("since=", 1)[1].split("&", 1)[0].replace("%3A", ":")
        items = [c for c in self.comments if since is None or c["updated_at"] >= since]
        start = (page - 1) * self.page_size
        return items[start:start + self.page_size]


class CommentReadbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.checkpoint = self.dir / "state" / "checkpoint.json"

    def tearDown(self):
        self.tmp.cleanup()

    def run_readback(self, server, **kwargs):
        return rb.readback_comments(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                                    directory=self.dir / "pages", now=NOW, fetch=server, **kwargs)

    def test_r01_list_path_replaces_failing_single_get(self):
        server = ListServer([comment(7945976966, "QIKVRT_P0_PROVIDER_DEADLOCK_20261222_V1"),
                             comment(7946423243, "QIKVRT_CONTROL_PLANE_DISCOVERY_20261222_V1",
                                     "2026-12-22T10:03:15Z")])
        result = self.run_readback(server)
        self.assertEqual(result["state"], "READBACK_COMPLETE")
        self.assertEqual(result["markers"]["QIKVRT_P0_PROVIDER_DEADLOCK_20261222_V1"][0]["id"], 7945976966)
        self.assertFalse(any("/issues/comments/" in call for call in server.calls))

    def test_r02_multiple_pages_are_read_completely(self):
        items = [comment(1000 + i, f"c{i}", f"2026-12-22T09:{i // 60:02d}:{i % 60:02d}Z") for i in range(250)]
        result = self.run_readback(ListServer(items))
        self.assertEqual(len(result["received"]), 250)
        self.assertEqual(result["page_requests"], 7)  # 3 pages + 3 rechecks + empty page 4

    def test_r02_page_shift_during_collection_holds(self):
        items = [comment(1000 + i, f"c{i}") for i in range(150)]
        server = ListServer(items)
        original = server.__call__

        def shifting(endpoint, destination):
            value = original(endpoint, destination)
            if endpoint.endswith("page=2"):
                server.comments.insert(0, comment(999, "inserted"))
            return value
        with self.assertRaisesRegex(rb.ReadbackHold, "CHANGED_DURING_COLLECTION|DUPLICATED"):
            self.run_readback(shifting)
        self.assertFalse(self.checkpoint.exists())

    def test_d02_change_on_later_page_holds(self):
        items = [comment(1000 + i, f"c{i}") for i in range(150)]
        server = ListServer(items)
        original = server.__call__

        def editing(endpoint, destination):
            value = original(endpoint, destination)
            if endpoint.endswith("page=2") and "recheck" not in str(destination):
                server.comments[140] = comment(1140, "edited during collection")
            return value
        with self.assertRaisesRegex(rb.ReadbackHold, "CHANGED_DURING_COLLECTION"):
            self.run_readback(editing)
        self.assertFalse(self.checkpoint.exists())

    def test_d02_append_after_last_page_holds(self):
        items = [comment(1000 + i, f"c{i}") for i in range(100)]
        server = ListServer(items)
        original = server.__call__

        def appending(endpoint, destination):
            value = original(endpoint, destination)
            if endpoint.endswith("page=2") and "recheck" not in str(destination):
                server.comments.append(comment(5000, "late"))
            return value
        with self.assertRaisesRegex(rb.ReadbackHold, "CHANGED_DURING_COLLECTION"):
            self.run_readback(appending)

    def test_d03_obligation_stays_pending_across_restart_until_ack(self):
        server = ListServer([comment(1, "QIKVRT_A_V1")])
        first = self.run_readback(server)
        digest = first["received"][0]["body_sha256"]
        restarted = self.run_readback(server)  # process restarted before processing
        self.assertEqual(restarted["received"], [])
        self.assertEqual([p["id"] for p in restarted["pending"]], [1])
        with self.assertRaisesRegex(rb.ReadbackHold, "ACK_DIGEST_MISMATCH"):
            rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                           identifier=1, body_sha256="0" * 64, evidence_sha256="e" * 64)
        done = rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                              identifier=1, body_sha256=digest, evidence_sha256="e" * 64)
        self.assertEqual(done["pending_count"], 0)
        self.assertEqual(self.run_readback(server)["pending"], [])
        with self.assertRaisesRegex(rb.ReadbackHold, "ACK_NOT_PENDING"):
            rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                           identifier=1, body_sha256=digest, evidence_sha256="e" * 64)

    def test_d03_edit_after_ack_becomes_pending_again(self):
        server = ListServer([comment(1, "v1")])
        first = self.run_readback(server)
        rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                       identifier=1, body_sha256=first["received"][0]["body_sha256"], evidence_sha256="e" * 64)
        server.comments[0] = comment(1, "v2", "2026-12-22T10:20:00Z")
        result = self.run_readback(server)
        self.assertEqual([p["id"] for p in result["pending"]], [1])

    def test_checkpoint_operations_are_serialised(self):
        server = ListServer([comment(1, "a")])
        with rb.checkpoint_lock(self.checkpoint):
            with self.assertRaisesRegex(rb.ReadbackHold, "CHECKPOINT_LOCKED"):
                self.run_readback(server, lock_timeout=0.1)
            with self.assertRaisesRegex(rb.ReadbackHold, "CHECKPOINT_LOCKED"):
                rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                               identifier=1, body_sha256="0" * 64, evidence_sha256="e" * 64, lock_timeout=0.1)
        self.assertFalse(self.checkpoint.exists())
        self.assertEqual(self.run_readback(server)["state"], "READBACK_COMPLETE")

    def test_concurrent_readback_and_ack_lose_no_update(self):
        import threading
        server = ListServer([comment(1, "a"), comment(2, "b")])
        first = self.run_readback(server)
        digests = {c["id"]: c["body_sha256"] for c in first["received"]}
        server.comments.append(comment(3, "c", "2026-12-22T10:05:00Z"))
        errors = []

        def ack(identifier):
            try:
                rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint,
                               identifier=identifier, body_sha256=digests[identifier], evidence_sha256="e" * 64)
            except Exception as exc:  # pragma: no cover - reported below
                errors.append(exc)
        threads = [threading.Thread(target=ack, args=(i,)) for i in (1, 2)]
        threads.append(threading.Thread(target=lambda: self.run_readback(server)))
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        final = json.loads(self.checkpoint.read_bytes())
        self.assertEqual(sorted(final["pending"]), ["3"])
        self.assertEqual(sorted(final["comments"], key=int), ["1", "2", "3"])

    def test_ack_requires_evidence(self):
        first = self.run_readback(ListServer([comment(1, "a")]))
        with self.assertRaisesRegex(rb.ReadbackHold, "ACK_EVIDENCE_REQUIRED"):
            rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint, identifier=1,
                           body_sha256=first["received"][0]["body_sha256"], evidence_sha256="")
        done = rb.acknowledge(repository=REPO, issue=ISSUE, checkpoint_path=self.checkpoint, identifier=1,
                              body_sha256=first["received"][0]["body_sha256"], evidence_sha256="e" * 64)
        self.assertEqual(done["evidence_sha256"], "e" * 64)
        stored = json.loads(self.checkpoint.read_bytes())["acked"]["1"]
        self.assertEqual(stored, {"body_sha256": first["received"][0]["body_sha256"], "evidence_sha256": "e" * 64})

    def test_only_first_line_marker_is_declared(self):
        result = self.run_readback(ListServer([
            comment(1, "QIKVRT_OWN_RECEIPT_V1\n\nrefers to QIKVRT_OTHER_REVIEW_V1"),
            comment(2, "text mentioning QIKVRT_OWN_RECEIPT_V1 only", "2026-12-22T09:50:00Z")]))
        self.assertEqual(result["declared"], {"QIKVRT_OWN_RECEIPT_V1": [
            {"id": 1, "body_sha256": result["received"][0]["body_sha256"]}]})
        self.assertEqual(len(result["markers"]["QIKVRT_OWN_RECEIPT_V1"]), 2)

    def test_readback_preserves_dispatch_records(self):
        server = ListServer([comment(1, "a")])
        self.run_readback(server)
        value = json.loads(self.checkpoint.read_bytes())
        value["dispatched"] = {"1": {"key": "k" * 0 + "1" * 64, "body_sha256": value["comments"]["1"]["body_sha256"],
                                     "head": "a" * 40, "tree": "b" * 40, "attempt": 1,
                                     "intended_at": "2026-12-22T09:00:00Z"}}
        rb.save_checkpoint(self.checkpoint, value)
        server.comments.append(comment(2, "b", "2026-12-22T10:00:00Z"))
        self.run_readback(server)
        self.assertIn("1", json.loads(self.checkpoint.read_bytes())["dispatched"])

    def test_r03_repeated_reception_is_idempotent(self):
        server = ListServer([comment(1, "QIKVRT_A_V1")])
        first = self.run_readback(server)
        second = self.run_readback(server)
        self.assertEqual(len(first["received"]), 1)
        self.assertEqual(second["received"], [])
        self.assertEqual(second["reverified"], [])
        self.assertEqual(second["unchanged_count"], 1)
        self.assertEqual(second["since"], "2026-12-22T09:38:28Z")  # overlap window

    def test_r04_interruption_keeps_previous_checkpoint(self):
        server = ListServer([comment(1, "a")])
        self.run_readback(server)
        before = self.checkpoint.read_bytes()
        server.comments.append(comment(2, "b", "2026-12-22T10:00:00Z"))

        def broken(endpoint, destination):
            if endpoint.endswith("page=1") and "first" not in str(destination):
                raise rb.ReadbackHold("COMMENT_LIST_TRANSPORT_UNAVAILABLE")
            return server(endpoint, destination)
        with self.assertRaises(rb.ReadbackHold):
            self.run_readback(broken)
        self.assertEqual(self.checkpoint.read_bytes(), before)
        resumed = self.run_readback(server)
        self.assertEqual([c["id"] for c in resumed["received"]], [2])

    def test_r05_later_edit_is_reverified(self):
        server = ListServer([comment(1, "original QIKVRT_A_V1")])
        self.run_readback(server)
        server.comments[0] = comment(1, "edited QIKVRT_A_V1", "2026-12-22T10:10:00Z")
        result = self.run_readback(server)
        self.assertEqual(len(result["reverified"]), 1)
        self.assertNotEqual(result["reverified"][0]["body_sha256"],
                            result["reverified"][0]["previous_body_sha256"])

    def test_foreign_issue_entry_holds(self):
        bad = comment(1, "x")
        bad["issue_url"] = f"https://api.github.com/repos/{REPO}/issues/1"
        with self.assertRaisesRegex(rb.ReadbackHold, "COMMENT_ENTRY_INVALID"):
            self.run_readback(ListServer([bad]))

    def test_checkpoint_bound_to_subject(self):
        self.run_readback(ListServer([comment(1, "a")]))
        with self.assertRaisesRegex(rb.ReadbackHold, "CHECKPOINT_BINDING_MISMATCH"):
            rb.readback_comments(repository=REPO, issue=766, checkpoint_path=self.checkpoint,
                                 directory=self.dir, now=NOW, fetch=ListServer([]))


def make_sink(directory: pathlib.Path) -> pathlib.Path:
    directory.mkdir(mode=0o700)
    os.chmod(directory, 0o700)
    path = directory / "control.sqlite"
    db = sqlite3.connect(path)
    state = {"schema": transition.SCHEMA, "control_plane_epoch": "c" * 64, "authority_epoch": 7,
             "revision": 3, "phase": "ACTIVE",
             "binding": {"node_id": "node-a", "repository": REPO, "head": "a" * 40, "tree": "b" * 40,
                         "manifest_sha256": "d" * 64, "scheduler_sha256": "e" * 64},
             "fence": "f" * 64, "scheduler": {"schedules": []},
             "root_repository": transition.recovery.ROOT_REPOSITORY}
    db.executescript("CREATE TABLE state (singleton INTEGER PRIMARY KEY CHECK(singleton=1), document BLOB NOT NULL);"
                     "CREATE TABLE observations (id TEXT PRIMARY KEY, token_hash TEXT NOT NULL, document BLOB NOT NULL,"
                     " expires_ns INTEGER NOT NULL); PRAGMA user_version=1;")
    db.execute("INSERT INTO state VALUES (1, ?)", (transition.canonical_json_bytes(state),))
    db.commit()
    db.close()
    os.chmod(path, 0o600)
    return path


class ControlPlaneObservationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_r06_unknown_binding_is_typed_hold(self):
        result = rb.observe_control_plane(None, now=NOW)
        self.assertEqual((result["state"], result["reason"]), ("HOLD", "CONTROL_PLANE_BINDING_UNKNOWN"))

    def test_r07_unreachable_sink_is_never_initialised(self):
        missing = self.dir / "private" / "control.sqlite"
        result = rb.observe_control_plane(missing, now=NOW)
        self.assertEqual(result["reason"], "CONTROL_PLANE_UNREACHABLE")
        self.assertFalse(result["init_attempted"])
        self.assertFalse(missing.exists())
        self.assertFalse(missing.parent.exists())

    def test_r08_r09_observation_without_lease_changes_nothing(self):
        path = make_sink(self.dir / "private")
        before = path.read_bytes()
        result = rb.observe_control_plane(path, now=NOW)
        self.assertEqual(result["state"], "OBSERVED")
        self.assertFalse(result["writer_admission_used"])
        self.assertEqual((result["authority_epoch"], result["revision"], result["phase"]), (7, 3, "ACTIVE"))
        self.assertEqual(path.read_bytes(), before)
        db = sqlite3.connect(path)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM observations").fetchone()[0], 0)
        db.close()

    def test_r09_untrusted_permissions_hold_without_repair(self):
        path = make_sink(self.dir / "private")
        os.chmod(path, 0o644)
        result = rb.observe_control_plane(path, now=NOW)
        self.assertEqual(result["reason"], "CONTROL_PLANE_PATH_UNTRUSTED")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)

    def test_r10_observation_is_evidence_bound(self):
        path = make_sink(self.dir / "private")
        result = rb.observe_control_plane(path, now=NOW)
        self.assertEqual(result["sink_file_sha256"], rb._sha256(path.read_bytes()))
        self.assertRegex(result["state_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(result["binding"]["repository"], REPO)

    def test_r11_secrets_are_never_emitted(self):
        path = make_sink(self.dir / "private")
        text = json.dumps(rb.observe_control_plane(path, now=NOW))
        self.assertNotIn("f" * 64, text)
        self.assertNotIn("c" * 64, text)
        self.assertIn(rb._sha256(("f" * 64).encode()), text)

    def test_wal_journal_mode_holds(self):
        path = make_sink(self.dir / "private")
        db = sqlite3.connect(path)
        self.assertEqual(db.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        db.close()  # last connection closes; WAL mode persists in the header
        os.chmod(path, 0o600)
        before = sorted(p.name for p in path.parent.iterdir())
        result = rb.observe_control_plane(path, now=NOW)
        self.assertEqual(result["state"], "HOLD")
        self.assertIn(result["reason"], {"CONTROL_PLANE_JOURNAL_MODE_UNQUALIFIED",
                                         "CONTROL_PLANE_SIDE_FILES_PRESENT"})
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), before)

    def test_side_files_hold(self):
        path = make_sink(self.dir / "private")
        pathlib.Path(f"{path}-journal").write_bytes(b"hot")
        self.assertEqual(rb.observe_control_plane(path, now=NOW)["reason"], "CONTROL_PLANE_SIDE_FILES_PRESENT")

    def test_observation_creates_no_side_files(self):
        path = make_sink(self.dir / "private")
        before = sorted(p.name for p in path.parent.iterdir())
        self.assertEqual(rb.observe_control_plane(path, now=NOW)["state"], "OBSERVED")
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), before)

    def test_d01_path_swap_holds(self):
        path = make_sink(self.dir / "private")
        other = make_sink(self.dir / "other")
        real_connect = rb.sqlite3.connect

        def swapping(*args, **kwargs):
            os.replace(other, path)  # attacker swaps the file under the path
            return real_connect(*args, **kwargs)
        rb.sqlite3.connect = swapping
        try:
            result = rb.observe_control_plane(path, now=NOW)
        finally:
            rb.sqlite3.connect = real_connect
        self.assertEqual((result["state"], result["reason"]), ("HOLD", "CONTROL_PLANE_PATH_SWAPPED"))

    def test_d01_concurrent_write_holds(self):
        path = make_sink(self.dir / "private")
        real_connect = rb.sqlite3.connect

        def writing(*args, **kwargs):
            db = real_connect(path)
            db.execute("UPDATE state SET document=document")
            db.execute("PRAGMA user_version=1")
            db.commit()
            db.close()
            with open(path, "r+b") as handle:  # guarantee a byte change
                handle.seek(24)  # file change counter
                handle.write(b"\x00\x00\x00\x07")
            return real_connect(*args, **kwargs)
        rb.sqlite3.connect = writing
        try:
            result = rb.observe_control_plane(path, now=NOW)
        finally:
            rb.sqlite3.connect = real_connect
        self.assertEqual((result["state"], result["reason"]), ("HOLD", "CONTROL_PLANE_CHANGED_DURING_OBSERVATION"))

    def test_d01_reads_through_descriptor_immutably(self):
        path = make_sink(self.dir / "private")
        result = rb.observe_control_plane(path, now=NOW)
        self.assertEqual(result["read_mode"], "FD_BOUND_IMMUTABLE")

    def test_invalid_state_holds(self):
        path = make_sink(self.dir / "private")
        os.chmod(path, 0o600)
        db = sqlite3.connect(path)
        db.execute("UPDATE state SET document=?", (b'{"schema":"x"}',))
        db.commit()
        db.close()
        self.assertEqual(rb.observe_control_plane(path, now=NOW)["reason"],
                         "CONTROL_PLANE_STATE_INVALID_OR_UNREADABLE")


if __name__ == "__main__":
    unittest.main()
