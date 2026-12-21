# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""EFFECT_ACK hardening layer: evidence binding, independence and revocation."""
import copy
import pathlib
import sys
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import qikvrt_effect_ack_hardening as H  # noqa: E402


def make_key():
    key = Ed25519PrivateKey.generate()
    return key, key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class HardeningTests(unittest.TestCase):
    def setUp(self):
        self.key, pub = make_key()
        self.registry = H.VerifierRegistry()
        self.registry.register("V1", pub)

    def cert(self, at=100, signed=True):
        cert = {"B": "obj-42", "G": {"scope": "full"}, "H": "sha256:" + "a" * 64,
                "R": "sha256:" + "b" * 64, "T": "trust-root-X",
                "F": {"writer": "W", "epoch": 1, "generation": 0},
                "pi": {"policy_id": "P1", "version": "1", "sha256": "c" * 64},
                "tau": {"from": 0, "until": 1000}, "sigma": ["V1"]}
        cert["evidence"] = {
            p: {"verifier": "V1", "at": at,
                "sig": self.key.sign(H.predicate_message(p, cert, at)).hex()}
            for p in H.PREDICATES} if signed else {"origin": True, "semantics": True, "policy": True}
        return cert

    def verify(self, cert, now=100, producer_id="PROD"):
        return H.verify_effect_done_hardened(
            cert, registry=self.registry, now=now, producer_id=producer_id)

    def test_predicate_evidence_binding(self):
        with self.assertRaisesRegex(ValueError, "PREDICATE_EVIDENCE_ABSENT"):
            self.verify(self.cert(signed=False))
        self.assertIs(self.verify(self.cert()), True)

    def test_independent_verification_required(self):
        with self.assertRaisesRegex(ValueError, "PRODUCER_SELF_VERIFICATION"):
            self.verify(self.cert(), producer_id="V1")

    def test_certificate_carries_pi_tau_sigma(self):
        for field in ("pi", "tau", "sigma"):
            cert = self.cert()
            del cert[field]
            with self.subTest(field), self.assertRaisesRegex(ValueError, "MISSING_" + field.upper()):
                self.verify(cert)

    def test_every_certificate_field_is_signed(self):
        changes = {"G": {"scope": "other"}, "R": "x", "T": "x", "F": {"writer": "X"},
                   "H": "x", "B": "x", "tau": {"from": 0, "until": 9999},
                   "pi": {"policy_id": "OTHER", "version": "1", "sha256": "c" * 64},
                   "sigma": ["V1", "V2"]}
        for field, value in changes.items():
            cert = self.cert()
            cert[field] = value
            with self.subTest(field), self.assertRaisesRegex(ValueError, "INDEPENDENT_VERIFICATION_FAILED"):
                self.verify(cert)

    def test_verifier_must_be_listed_in_sigma(self):
        key, pub = make_key()
        self.registry.register("V2", pub)
        cert = self.cert()
        for p in H.PREDICATES:
            cert["evidence"][p] = {"verifier": "V2", "at": 100,
                                   "sig": key.sign(H.predicate_message(p, cert, 100)).hex()}
        with self.assertRaisesRegex(ValueError, "VERIFIER_NOT_IN_SIGMA"):
            self.verify(cert)

    def test_signing_time_is_signed_and_not_in_the_future(self):
        cert = self.cert(at=100)
        cert["evidence"]["origin"]["at"] = 50
        with self.assertRaisesRegex(ValueError, "INDEPENDENT_VERIFICATION_FAILED"):
            self.verify(cert)
        with self.assertRaisesRegex(ValueError, "SIGNED_IN_FUTURE"):
            self.verify(self.cert(at=101), now=100)

    def test_revocation_splits_historical_and_current(self):
        cert = self.cert(at=100)
        self.verify(cert, now=100)
        self.registry.record_acceptance(cert, now=100, producer_id="PROD")
        self.registry.revoke("V1", effective_from=150)
        self.assertIs(H.is_historically_valid(cert, registry=self.registry), True)
        with self.assertRaisesRegex(ValueError, "INDEPENDENT_VERIFICATION_FAILED"):
            self.verify(cert, now=200)

    def test_backdated_signature_of_revoked_key_is_not_historical(self):
        """The key holder can sign any 'at'; only a recorded acceptance dates it."""
        self.registry.revoke("V1", effective_from=150)
        cert = self.cert(at=100)  # really created after the revocation
        self.assertIs(H.is_historically_valid(cert, registry=self.registry), False)
        with self.assertRaises(ValueError):
            self.registry.record_acceptance(cert, now=200, producer_id="PROD")
        self.assertIs(H.is_historically_valid(cert, registry=self.registry), False)

    def test_acceptance_is_bound_to_exact_certificate_and_first_time(self):
        cert = self.cert()
        self.registry.record_acceptance(cert, now=100, producer_id="PROD")
        self.registry.record_acceptance(cert, now=120, producer_id="PROD")
        self.assertEqual(self.registry.accepted_at(cert), 100)
        changed = copy.deepcopy(cert)
        changed["tau"]["until"] = 9999
        self.assertIs(H.is_historically_valid(changed, registry=self.registry), False)


if __name__ == "__main__":
    unittest.main()
