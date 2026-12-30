# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Historical validity is dated by a recorded acceptance, never by the signer's own time.

The holder of a revoked key can sign any earlier time, so 'signed before the
revocation' alone proves nothing."""
import pathlib
import sys
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import qikvrt_completion_core as CC  # noqa: E402
import qikvrt_effect_ack_hardening as H  # noqa: E402


def keypair():
    key = Ed25519PrivateKey.generate()
    return key, key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def quorum(voters):
    if not voters or len(set(voters)) < 2:
        raise ValueError("NO_QUORUM")


class HardeningHistoricalValidity(unittest.TestCase):
    def setUp(self):
        self.key, pub = keypair()
        self.registry = H.VerifierRegistry()
        self.registry.register_quorum("V1", pub, authority="PROD", quorum_voters=["X", "Y"], quorum_fn=quorum)

    def cert(self, at=100):
        cert = {"B": "obj", "G": {"s": 1}, "H": "h", "R": "r", "T": "t", "F": {"w": 1},
                "pi": {"policy_id": "P", "version": "1", "sha256": "c" * 64},
                "tau": {"from": 0, "until": 1000}, "sigma": ["V1"], "evidence": {}}
        cert["evidence"] = {p: {"verifier": "V1", "at": at,
                                "sig": self.key.sign(H.attestation_message(p, cert, at)).hex()}
                            for p in H.PREDICATES}
        return cert

    def test_accepted_before_revocation_stays_historically_valid(self):
        cert = self.cert()
        self.registry.record_acceptance(cert, now=100, producer_id="PROD")
        self.registry.revoke("V1", effective_from=150)
        self.assertIs(H.is_historically_valid(cert, registry=self.registry), True)
        with self.assertRaises(ValueError):
            H.verify_effect_done_hardened(cert, registry=self.registry, now=200, producer_id="PROD")

    def test_unrecorded_certificate_is_not_historically_valid(self):
        self.assertIs(H.is_historically_valid(self.cert(), registry=self.registry), False)

    def test_backdated_signature_of_revoked_key_is_rejected(self):
        self.registry.revoke("V1", effective_from=150)
        forged = self.cert(at=100)  # really made after the revocation
        self.assertIs(H.is_historically_valid(forged, registry=self.registry), False)
        with self.assertRaises(ValueError):
            self.registry.record_acceptance(forged, now=200, producer_id="PROD")
        self.assertIs(H.is_historically_valid(forged, registry=self.registry), False)

    def test_first_acceptance_is_kept(self):
        cert = self.cert()
        self.registry.record_acceptance(cert, now=100, producer_id="PROD")
        self.registry.record_acceptance(cert, now=120, producer_id="PROD")
        self.assertEqual(self.registry.accepted_at(cert), 100)


class CompletionHistoricalValidity(unittest.TestCase):
    def certify(self, key, pub, now):
        def q(state, voters):
            if not voters or len(set(voters) - {state["authority"]}) < 2:
                raise CC.CompletionError("NO_QUORUM")
        state, out, _ = CC.self_certify(now=now, verifier_id="V1", verifier_pub=pub, verifier_priv=key,
                                        quorum_fn=q, work_unit="unit")
        self.assertIs(out["done"], True)
        return state

    def test_acceptance_is_recorded_with_certificate_digest(self):
        key, pub = keypair()
        record = self.certify(key, pub, 100)["completed_work_units"]["unit"]
        self.assertEqual(record["accepted_at"], 100)
        self.assertRegex(record["certificate_sha256"], r"^[0-9a-f]{64}$")

    def test_swapped_backdated_certificate_is_not_historically_valid(self):
        key, pub = keypair()
        state = self.certify(key, pub, 100)
        self.assertIs(CC.is_historically_valid(state), True)
        state["revoked_verifiers"] = {"V1": 150}
        self.assertIs(CC.is_historically_valid(state), True)
        forged = self.certify(key, pub, 90)  # made later, dated before the revocation
        state["completion_certificate"] = forged["completion_certificate"]
        state["asserters"] = forged["asserters"]  # isolate the backdating: only the verifier key is revoked
        self.assertIs(CC.is_historically_valid(state), False)


if __name__ == "__main__":
    unittest.main()
