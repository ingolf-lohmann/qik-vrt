# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""verify_completion must reject incomplete, re-scored or malformed certificates."""
import copy
import pathlib
import sys
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import qikvrt_completion_core as CC  # noqa: E402

UNIT = "reconcile"


def quorum(state, voters):
    if not voters or len(set(voters) - {state["authority"]}) < 2:
        raise CC.CompletionError("NO_QUORUM")


class CertificateCompletenessTests(unittest.TestCase):
    def certified(self):
        key = Ed25519PrivateKey.generate()
        pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        state, out, _ = CC.self_certify(now=100, verifier_id="V1", verifier_pub=pub, verifier_priv=key,
                                        quorum_fn=quorum, work_unit=UNIT)
        self.assertIs(out["done"], True)
        self.assertIs(CC.verify_completion(state, UNIT, now=100), True)
        return state

    def signed_input(self):
        from unittest.mock import patch
        captured = []
        manifest = CC.manifest_completion
        def observe(state, request):
            captured.append(copy.deepcopy((state, request)))
            return manifest(state, request)
        with patch.object(CC, "manifest_completion", observe):
            self.certified()
        return captured[0]

    def test_completion_and_discovery_are_one_transition(self):
        state, request = self.signed_input()
        state["evolution_catalog"] = {
            "next": {"kind": "obligation", "requires": [UNIT]},
            "possible": {"kind": "possibility", "requires": [UNIT]},
            "blocked": {"kind": "obligation", "requires": [UNIT, "next"]}}
        _, out = CC.manifest_completion(state, request)
        scan = state["completion_discoveries"][out["discovery"]]
        self.assertEqual(scan["found"], {"obligation": ["next"], "possibility": ["possible"]})
        self.assertEqual(scan["waiting"], {"blocked": ["next"]})
        self.assertFalse(scan["grants_execution"])
        self.assertEqual(scan["cause"], CC.certificate_digest(state["completion_certificate"]))
        saved = copy.deepcopy(state)
        CC.manifest_completion(state, dict(request, now=101))
        self.assertEqual(state, saved)

    def test_catalog_failure_and_rejected_proof_leave_no_partial_state(self):
        state, request = self.signed_input()
        state["evolution_catalog"] = {"x": {"kind": "invalid"}}
        saved = copy.deepcopy(state)
        with self.assertRaises(CC.CompletionError):
            CC.manifest_completion(state, request)
        self.assertEqual(state, saved)
        request["evidence"]["emp_verified"]["value"] = False
        self.assertFalse(CC.manifest_completion(state, request)[1]["done"])
        self.assertEqual(state, saved)

    def assertRejected(self, state):
        self.assertIs(CC.verify_completion(state, UNIT, now=100), False)
        self.assertIs(CC.is_historically_valid(state), False)

    def test_certificate_without_attestations_is_rejected(self):
        state = self.certified()
        cert = state["completion_certificate"]
        for key in ("independent", "conjuncts", "attributed_dims"):
            cert[key] = {}
        self.assertRejected(state)

    def test_every_missing_part_is_rejected(self):
        for section in ("independent", "conjuncts", "attributed_dims"):
            for name in list(self.certified()["completion_certificate"][section]):
                state = self.certified()
                del state["completion_certificate"][section][name]
                with self.subTest(section=section, name=name):
                    self.assertRejected(state)

    def test_cei_and_threshold_are_rederived(self):
        changes = {
            "raised_cei": lambda c: c.update(cei=1.0),
            "lowered_threshold": lambda c: c["B"]["P"].update(cei_threshold=0.0),
            "threshold_above_cei": lambda c: c["B"]["P"].update(cei_threshold=1.0),
        }
        for name, change in changes.items():
            state = self.certified()
            change(state["completion_certificate"])
            with self.subTest(name):
                self.assertIs(CC.verify_completion(state, UNIT, now=100), False)

    def test_malformed_certificates_return_false(self):
        for key in ("independent", "conjuncts", "attributed_dims", "B"):
            for value in (None, [], "x"):
                state = self.certified()
                state["completion_certificate"][key] = value
                with self.subTest(key=key, value=value):
                    self.assertRejected(state)


if __name__ == "__main__":
    unittest.main()
