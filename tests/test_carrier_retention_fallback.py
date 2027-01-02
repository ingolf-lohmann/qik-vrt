"""Carrier source selection for container-carrier (retention-independent).

These tests exercise only the source-selection branch added to execute():
a committed parts directory is preferred over the expiring GitHub Actions
artifact, and an unavailable original artifact with no committed parts raises
an actionable HOLD instead of an opaque transport error. Every integrity pin
stays with carrier_import/artifact_join; these tests stub the heavy import so
they need neither Docker nor network.
"""
import hashlib
import json
import tempfile
import types
import unittest
from pathlib import Path

from tools import qikvrt_self_host_container as c


def _pin(archive_sha256, archive_bytes):
    return {
        "schema": "qikvrt-s1-frozen-container-carrier/v1",
        "repository": "ingolf-lohmann/qik-vrt",
        "source_pr": 494,
        "source_head": "4bdda5c7534a2c4fbac224015179492a4b624b3a",
        "source_tree": "05e1a0b0605bcf2c2c177ceda98f112552fe02a3",
        "run_id": 37710500668,
        "artifact_id": 11521962723,
        "archive_bytes": archive_bytes,
        "archive_sha256": archive_sha256,
    }


class CarrierRetentionFallback(unittest.TestCase):
    def _root_with_pin(self, base, pin):
        root = Path(base)
        (root / "runtime/self-host").mkdir(parents=True)
        (root / "runtime/self-host/CONTAINER_CARRIER.json").write_bytes(
            (json.dumps(pin, sort_keys=True, indent=2) + "\n").encode())
        return root

    def _args(self, root, base):
        return types.SimpleNamespace(
            operation="container-carrier", root=root, carrier_archive=None,
            carrier_oci_archive=None, output=Path(base) / "out",
            receipt=Path(base) / "receipt.json")

    def test_committed_parts_are_used_without_any_download(self):
        with tempfile.TemporaryDirectory() as base:
            blob = b"original frozen carrier delivery bytes " * 32
            digest = hashlib.sha256(blob).hexdigest()
            root = self._root_with_pin(base, _pin(digest, len(blob)))
            src = Path(base) / "delivery.zip"
            src.write_bytes(blob)
            # Produce the committed parts with the project's own splitter.
            c.artifact_split(src, root / "runtime/self-host/carrier-parts", digest)

            seen = {}

            def no_download(*a, **k):
                raise AssertionError("carrier_download must not run when parts exist")

            def fake_import(expected, archive, output):
                seen["archive_bytes"] = Path(archive).read_bytes()
                return {"state": "STUBBED_IMPORT_OK"}

            self.addCleanup(setattr, c, "carrier_download", c.carrier_download)
            self.addCleanup(setattr, c, "carrier_import", c.carrier_import)
            c.carrier_download = no_download
            c.carrier_import = fake_import

            c.execute(self._args(root, base))
            # The reassembled archive handed to import is byte-identical to the
            # original, and it was built from committed parts, not a download.
            self.assertEqual(seen["archive_bytes"], blob)

    def test_missing_parts_and_expired_artifact_raise_actionable_hold(self):
        with tempfile.TemporaryDirectory() as base:
            blob = b"x" * 128
            root = self._root_with_pin(
                base, _pin(hashlib.sha256(blob).hexdigest(), len(blob)))

            def expired(*a, **k):
                raise OSError("HTTP Error 404: Not Found")

            self.addCleanup(setattr, c, "carrier_download", c.carrier_download)
            c.carrier_download = expired

            with self.assertRaises(ValueError) as caught:
                c.execute(self._args(root, base))
            self.assertTrue(str(caught.exception).startswith(
                "ORIGINAL_CARRIER_UNAVAILABLE_REPRODUCE_AND_REPIN"))


if __name__ == "__main__":
    unittest.main()
