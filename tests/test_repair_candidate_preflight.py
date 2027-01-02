"""Regression guard for REUSE_BEFORE_CREATE / HISTORICAL_SUCCESS_REUSE.

These tests pin the lesson of the redundant PR #1104: once the carrier is
already fixed durably on main (a release-asset successor pinned in
CONTAINER_CARRIER.json), a candidate that introduces a *new* alternate
carrier-acquisition path must be refused before it is ever created. A genuinely
needed fix (no durable pin yet) is still allowed.
"""
import hashlib
import json
import unittest

from tools import qikvrt_source_candidate as c


def _blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


DURABLE_PIN = json.dumps({
    "schema": "qikvrt-s1-frozen-container-carrier/v1",
    "artifact_id": 13562706664,
    "archive_sha256": "64822d5f64709192c659ac5264e2c33265e1f494917eaab535293b344d4016a1",
    "release_tag": "qikvrt-pr494-candidate-sha256-64822d5f",
    "release_asset_name": "qikvrt-pr494-successor-64822d5f.zip",
}).encode()

EXPIRED_PIN = json.dumps({
    "schema": "qikvrt-s1-frozen-container-carrier/v1",
    "artifact_id": 11521962723,
    "archive_sha256": "5a912ccde96253bdba5f5e82cd0a36a4ff89de58dabbe57977bc1acf298d9695",
}).encode()

CONSUMER_OLD = b"def execute(args):\n    carrier_download(expected, archive)\n"
CONSUMER_WITH_ALT = b"def execute(args):\n    # committed runtime/self-host/carrier-parts fallback\n    artifact_join(carrier_parts, archive, ...)\n"


def _tree_and_blobs(pin_bytes):
    tree = {
        c.CARRIER_PIN: ("100644", _blob(pin_bytes)),
        c.CARRIER_CONSUMER: ("100644", _blob(CONSUMER_OLD)),
    }
    store = {_blob(pin_bytes): pin_bytes, _blob(CONSUMER_OLD): CONSUMER_OLD}
    return tree, (lambda bid: store[bid])


class ReusePreflight(unittest.TestCase):
    def test_redundant_carrier_repair_is_blocked_when_already_durable(self):
        tree, read_blob = _tree_and_blobs(DURABLE_PIN)
        results = {c.CARRIER_CONSUMER: CONSUMER_WITH_ALT}
        with self.assertRaises(c.Refused) as caught:
            c.reuse_preflight(results, tree, read_blob)
        self.assertIn("REDUNDANT_REPAIR_CARRIER_ALREADY_DURABLE", str(caught.exception))

    def test_same_repair_is_allowed_when_no_durable_pin_yet(self):
        # The expired-original pin: a carrier fix IS genuinely needed -> not redundant.
        tree, read_blob = _tree_and_blobs(EXPIRED_PIN)
        results = {c.CARRIER_CONSUMER: CONSUMER_WITH_ALT}
        c.reuse_preflight(results, tree, read_blob)  # must not raise

    def test_unrelated_consumer_edit_is_not_blocked(self):
        # Durable pin present, but the candidate adds no alternate carrier source.
        tree, read_blob = _tree_and_blobs(DURABLE_PIN)
        results = {c.CARRIER_CONSUMER: CONSUMER_OLD + b"# a harmless comment\n"}
        c.reuse_preflight(results, tree, read_blob)  # must not raise

    def test_qualify_surfaces_the_refusal(self):
        # End-to-end: qualify() must return REFUSED with the redundancy reason.
        tree = {
            c.CARRIER_PIN: ("100644", _blob(DURABLE_PIN)),
            c.CARRIER_CONSUMER: ("100644", _blob(CONSUMER_OLD)),
        }
        store = {_blob(DURABLE_PIN): DURABLE_PIN, _blob(CONSUMER_OLD): CONSUMER_OLD}
        before, after = _blob(CONSUMER_OLD), _blob(CONSUMER_WITH_ALT)
        body = CONSUMER_WITH_ALT.decode()
        diff = (
            "diff --git a/%s b/%s\n" % (c.CARRIER_CONSUMER, c.CARRIER_CONSUMER)
            + "index %s..%s 100644\n" % (before[:7], after[:7])
            + "--- a/%s\n+++ b/%s\n" % (c.CARRIER_CONSUMER, c.CARRIER_CONSUMER)
            + "@@ -1,2 +1,3 @@\n"
            + "".join("-" + ln + "\n" for ln in CONSUMER_OLD.decode().splitlines())
            + "".join("+" + ln + "\n" for ln in body.splitlines())
        ).encode()
        verdict = c.qualify(diff, tree, lambda bid: store[bid])
        self.assertEqual(verdict["state"], "REFUSED")
        self.assertIn("REDUNDANT_REPAIR_CARRIER_ALREADY_DURABLE", verdict["reason"])


class UniversalInvariant(unittest.TestCase):
    def test_all_present_candidate_is_redundant_on_authority(self):
        # AuthorityChecked: a candidate whose every result is already on main is redundant.
        with self.assertRaises(c.Refused) as caught:
            c.reuse_preflight({}, {}, lambda bid: b"", all_present=True)
        self.assertIn("REDUNDANT_REPAIR_ALREADY_ON_AUTHORITY", str(caught.exception))

    def test_invariant_runs_every_registered_probe(self):
        # The invariant is class-independent: any registered necessity probe is consulted.
        sentinel = {"ran": False}

        def probe(results, tree, read_blob):
            sentinel["ran"] = True
            if results.get("tools/marker.py"):
                raise c.Refused("REDUNDANT_REPAIR_CUSTOM_CLASS")

        c.NECESSITY_PROBES.append(probe)
        try:
            c.reuse_preflight({"tools/other.py": b"x"}, {}, lambda bid: b"")
            self.assertTrue(sentinel["ran"])
            with self.assertRaises(c.Refused) as caught:
                c.reuse_preflight({"tools/marker.py": b"x"}, {}, lambda bid: b"")
            self.assertIn("REDUNDANT_REPAIR_CUSTOM_CLASS", str(caught.exception))
        finally:
            c.NECESSITY_PROBES.remove(probe)

    def test_assert_not_redundant_blocks_before_creation(self):
        # Pre-creation guard: the carrier-class redundant repair is refused before it is posted.
        tree = {
            c.CARRIER_PIN: ("100644", _blob(DURABLE_PIN)),
            c.CARRIER_CONSUMER: ("100644", _blob(CONSUMER_OLD)),
        }
        store = {_blob(DURABLE_PIN): DURABLE_PIN, _blob(CONSUMER_OLD): CONSUMER_OLD}
        before, after = _blob(CONSUMER_OLD), _blob(CONSUMER_WITH_ALT)
        diff = (
            "diff --git a/%s b/%s\n" % (c.CARRIER_CONSUMER, c.CARRIER_CONSUMER)
            + "index %s..%s 100644\n" % (before[:7], after[:7])
            + "--- a/%s\n+++ b/%s\n" % (c.CARRIER_CONSUMER, c.CARRIER_CONSUMER)
            + "@@ -1,2 +1,3 @@\n"
            + "".join("-" + ln + "\n" for ln in CONSUMER_OLD.decode().splitlines())
            + "".join("+" + ln + "\n" for ln in CONSUMER_WITH_ALT.decode().splitlines())
        ).encode()
        with self.assertRaises(c.Refused) as caught:
            c.assert_not_redundant(diff, tree, lambda bid: store[bid])
        self.assertIn("REDUNDANT_REPAIR_CARRIER_ALREADY_DURABLE", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
