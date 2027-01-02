# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""A release binds bytes (Owner release of 02.01.2027, 06:27 MEZ, for the candidates returned at 06:23 MEZ).

The chains written with tools/qikvrt_essay_release_chain.py must stay what the publisher accepts. If a file of a
released candidate is changed afterwards, this test fails: then the release no longer covers the package, and the
chain has to be withdrawn or the candidate returned to the author again. It must not be repaired by recomputing
hashes under the old decision.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RELEASED = {
    "docs/publications/2027-01-01-der-monolith-und-das-blaue-licht": "der-monolith-und-das-blaue-licht-20270101-02",
    # "Wir sind alle Sternenkinder" left this list on 02.01.2027: version 1.2.0 (Owner, 12:07 MEZ) changed the bytes that the
    # release of 1.1.0 was bound to, so that chain was taken out of the package. It returns with the chain of 1.2.0.
}
RETURNED_AT, AUTHORIZED_AT = "2027-01-02T05:23:31+00:00", "2027-01-02T05:27:00+00:00"


class ReleasedCandidates(unittest.TestCase):
    def test_the_machine_proof_verifier_accepts_each_bundle(self):
        for package in RELEASED:
            with self.subTest(package=package):
                done = subprocess.run([sys.executable, "-B", "tools/qikvrt_zenodo_machine_proof.py", "--proof-bundle", f"{package}/MACHINE_PROOF_BUNDLE.json"],
                                      cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn("ZENODO_MACHINE_PROOF_STATE=verified", done.stdout)

    def test_the_publisher_accepts_each_publish_request_and_the_decision_follows_the_return(self):
        from tools import qikvrt_zenodo_publish as publisher
        for package, authorization_id in RELEASED.items():
            with self.subTest(package=package):
                folder = ROOT / package
                loaded = publisher.load_manifest(folder / "publish-request.json", ROOT)
                self.assertGreater(len(loaded["files"]), 10)
                authorization = json.loads((folder / "OWNER_ZENODO_AUTHORIZATION.json").read_text(encoding="utf-8"))
                receipt = json.loads((folder / "PREPUBLICATION_RETURN_RECEIPT.json").read_text(encoding="utf-8"))
                self.assertEqual(authorization["authorization_id"], authorization_id)
                self.assertTrue(authorization["single_use"])
                self.assertEqual((receipt["return"]["returned_at"], authorization["authorization_event"]["authorized_at"]), (RETURNED_AT, AUTHORIZED_AT))
                self.assertLess(RETURNED_AT, AUTHORIZED_AT)
                provenance = json.loads((folder / "OWNER_DECISION_PROVENANCE.json").read_text(encoding="utf-8"))
                self.assertEqual([m["verbatim"] for m in provenance["owner_messages"]][-2:], ["ja", "ja"])
                self.assertFalse(provenance["normalized_decision_is_verbatim_owner_utterance"])
                self.assertFalse((folder / "zenodo-publication.json").exists(), "a publication record would end this test's subject")


if __name__ == "__main__":
    unittest.main()
