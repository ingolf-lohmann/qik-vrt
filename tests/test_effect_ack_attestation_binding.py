# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Every certificate field and the signing time are covered by each attestation."""
import pathlib
import sys
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import qikvrt_effect_ack_hardening as H  # noqa: E402


def quorum(voters):
    if not voters or len(set(voters)) < 2:
        raise ValueError("NO_QUORUM")


class AttestationBindingTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        pub = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        self.registry = H.VerifierRegistry()
        self.registry.register_quorum("V1", pub, authority="PROD", quorum_voters=["X", "Y"], quorum_fn=quorum)

    def cert(self, at=100, sigma=("V1",)):
        cert = {"B": "obj-42", "G": {"scope": "full"}, "H": "sha256:" + "a" * 64, "R": "sha256:" + "b" * 64,
                "T": "trust-root-X", "F": {"writer": "W", "epoch": 1, "generation": 0},
                "pi": {"policy_id": "P1", "version": "1", "sha256": "c" * 64},
                "tau": {"from": 0, "until": 1000}, "sigma": list(sigma), "evidence": {}}
        cert["evidence"] = {p: {"verifier": "V1", "at": at,
                                "sig": self.key.sign(H.attestation_message(p, cert, at)).hex()}
                            for p in H.PREDICATES}
        return cert

    def verify(self, cert, now=100):
        return H.verify_effect_done_hardened(cert, registry=self.registry, now=now, producer_id="PROD")

    def test_untampered_certificate_is_accepted(self):
        cert = self.cert()
        self.assertIs(self.verify(cert), True)
        self.registry.record_acceptance(cert, now=100, producer_id="PROD")
        self.assertIs(H.is_historically_valid(cert, registry=self.registry), True)

    def test_every_field_changed_after_signing_is_rejected(self):
        changes = {"B": "other", "G": {"scope": "part"}, "H": "x", "R": "x", "T": "x", "F": {"writer": "X"},
                   "pi": {"policy_id": "OTHER", "version": "1", "sha256": "c" * 64},
                   "tau": {"from": 0, "until": 9999}, "sigma": ["V1", "V2"]}
        for field, value in changes.items():
            cert = self.cert()
            cert[field] = value
            with self.subTest(field):
                with self.assertRaisesRegex(ValueError, "INDEPENDENT_VERIFICATION_FAILED"):
                    self.verify(cert)
                self.assertIs(H.is_historically_valid(cert, registry=self.registry), False)

    def test_signing_time_is_signed(self):
        cert = self.cert(at=100)
        cert["evidence"]["origin"]["at"] = 50
        with self.assertRaisesRegex(ValueError, "INDEPENDENT_VERIFICATION_FAILED"):
            self.verify(cert)
        self.assertIs(H.is_historically_valid(cert, registry=self.registry), False)

    def test_signature_from_the_future_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "SIGNED_IN_FUTURE"):
            self.verify(self.cert(at=101), now=100)

    def test_verifier_must_be_listed_in_sigma(self):
        with self.assertRaisesRegex(ValueError, "VERIFIER_NOT_IN_SIGMA"):
            self.verify(self.cert(sigma=("V9",)))


if __name__ == "__main__":
    unittest.main()
