# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Completion core: acceptance is re-derived from the certificate, never trusted."""
import copy
import pathlib
import sys
import unittest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
import qikvrt_completion_core as CC  # noqa: E402
import qikvrt_effect_ack_hardening as H  # noqa: E402

EPOCH, GENERATION, UNIT = "epoch-1", 0, "wu-recon"


def make_key():
    key = Ed25519PrivateKey.generate()
    return key, key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def quorum(state, voters):
    if not voters or len(set(voters) - {state["authority"]}) < 2:
        raise CC.CompletionError("NO_QUORUM")


class CompletionCoreTests(unittest.TestCase):
    def setUp(self):
        self.key, self.pub = make_key()

    def state(self):
        state = {"authority": "W", "epoch": EPOCH, "generation": GENERATION, "verifiers": {},
                 "revoked_verifiers": {}, "completed_work_units": {}}
        return CC.register_verifier(state, "V1", self.pub, {"voters": ["X", "Y"]}, quorum)

    def request(self, now=100, signed_at=100, value=0.95, **changes):
        request = {"work_unit": UNIT, "source_head": "29d7a712", "source_tree": "tree-xyz",
                   "threshold": 0.5, "policy_id": "P1", "policy_sha256": "d" * 64,
                   "validity_window": {"from": 0, "until": 1000}, "now": now}
        request.update(changes)
        dims = {d: {"value": value, "bound_epoch": EPOCH, "bound_generation": GENERATION}
                for d in CC.DIMENSIONS}
        for d in CC.INDEPENDENT:
            dims[d].update(verifier="V1", signed_at=signed_at)
        request["evidence"] = {**{c: True for c in CC.CONJUNCTS}, "cei_dimensions": dims}
        binding = CC.b_tuple(self.state(), request)
        for d in CC.INDEPENDENT:
            dims[d]["sig"] = self.key.sign(
                CC._canon({"dim": d, "value": value, "B": binding})).hex()
        return request

    def completed(self, **kwargs):
        state, out = CC.manifest_completion(self.state(), self.request(**kwargs))
        self.assertEqual(out["reasons"], [])
        self.assertIs(CC.verify_completion(state, UNIT, now=100), True)
        return state

    def rejected(self, reason, **kwargs):
        state, out = CC.manifest_completion(self.state(), self.request(**kwargs))
        self.assertIs(out["done"], False)
        self.assertTrue(any(reason in r for r in out["reasons"]), out["reasons"])
        self.assertNotIn("completion_certificate", state)

    def test_policy_sha256_in_binding(self):
        self.assertEqual(CC.b_tuple(self.state(), self.request())["P"]["policy_sha256"], "d" * 64)
        self.rejected("POLICY_SHA256", policy_sha256="")
        self.completed()

    def test_validity_window(self):
        self.rejected("VALIDITY_WINDOW", now=2000)
        self.assertIs(CC.verify_completion(self.completed(), UNIT, now=2000), False)

    def test_threshold_and_window_are_distinct(self):
        policy = CC.b_tuple(self.state(), self.request())["P"]
        self.assertEqual(set(policy), {"cei_threshold", "policy_id", "policy_sha256", "validity_window"})

    def test_threshold_must_be_a_number_in_range(self):
        for threshold in (float("nan"), -1, 2, None, True):
            with self.subTest(threshold):
                self.rejected("THRESHOLD_INVALID", threshold=threshold)

    def test_revocation_splits_historical_and_current(self):
        state = self.completed()
        self.assertIs(CC.is_historically_valid(state), True)
        state["revoked_verifiers"] = {"V1": 150}
        self.assertIs(CC.verify_completion(state, UNIT, now=200), False)
        self.assertIs(CC.is_historically_valid(state), True)

    def test_certificate_without_attestations_is_rejected(self):
        state = self.state()
        state["completion_certificate"] = {"epoch": EPOCH, "generation": GENERATION, "independent": {},
                                           "B": {"W": UNIT, "E": EPOCH, "G": GENERATION}}
        self.assertIs(CC.verify_completion(state, UNIT, now=100), False)
        self.assertIs(CC.is_historically_valid(state), False)

    def test_malformed_certificates_are_rejected_not_raised(self):
        for path in (("B",), ("evidence",), ("B", "P"), ("evidence", "cei_dimensions"), ("evidence", "conjuncts")):
            for value in (None, [], "x", {}):
                state = self.completed()
                target = state["completion_certificate"]
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.subTest(path=path, value=value):
                    self.assertIs(CC.verify_completion(state, UNIT, now=100), False)
                    self.assertIs(CC.is_historically_valid(state), False)

    def test_tampered_certificate_is_rejected(self):
        def dims(cert): return cert["evidence"]["cei_dimensions"]
        tampering = {
            "missing_dimension": lambda c: dims(c).pop("safety"),
            "missing_independent": lambda c: dims(c).pop("human_benefit"),
            "changed_value": lambda c: dims(c)["safety"].update(value=1.0),
            "changed_signing_time": lambda c: dims(c)["human_benefit"].update(signed_at=1),
            "false_conjunct": lambda c: c["evidence"]["conjuncts"].update(safety_verified=False),
            "changed_cei": lambda c: c.update(cei=1.0),
            "changed_threshold": lambda c: c["B"]["P"].update(cei_threshold=0.1),
            "changed_window": lambda c: c["B"]["P"].update(validity_window={"from": 0, "until": 9999}),
        }
        for name, tamper in tampering.items():
            state = self.completed()
            tamper(state["completion_certificate"])
            with self.subTest(name):
                self.assertIs(CC.verify_completion(state, UNIT, now=100), False)
                self.assertIs(CC.is_historically_valid(state), False)

    def test_backdated_signature_of_revoked_key_is_not_historical(self):
        """A certificate first accepted at 100 is swapped for one signed after revocation."""
        state = self.completed()
        state["revoked_verifiers"] = {"V1": 150}
        forged, _ = CC.manifest_completion(self.state(), self.request(value=0.99, signed_at=90))
        state["completion_certificate"] = copy.deepcopy(forged["completion_certificate"])
        self.assertIs(CC.is_historically_valid(state), False)

    def test_future_signature_is_rejected(self):
        self.rejected("SIGNED_IN_FUTURE", now=100, signed_at=101)

    def test_certificate_does_not_alias_the_request(self):
        request = self.request()
        state, _ = CC.manifest_completion(self.state(), request)
        request["evidence"]["cei_dimensions"]["safety"]["value"] = 0.0
        self.assertIs(CC.verify_completion(state, UNIT, now=100), True)

    def test_recursive_self_application(self):
        state, out, _ = CC.self_certify(
            now=100, verifier_id="SELFV", verifier_pub=self.pub, verifier_priv=self.key,
            quorum_fn=quorum, work_unit="reconcile")
        self.assertIs(out["done"], True)
        self.assertIs(CC.verify_completion(state, "reconcile", now=100), True)
        self.assertIs(CC.verify_completion(state, "some-other-unit", now=100), False)

    def test_registries_agree_anti_puppet(self):
        def voters_only(voters):
            quorum({"authority": "W"}, voters)
        registry = H.VerifierRegistry()
        with self.assertRaises(ValueError):
            registry.register_quorum("W", self.pub, authority="W", quorum_voters=["W"], quorum_fn=voters_only)
        registry.register_quorum("V9", self.pub, authority="W", quorum_voters=["X", "Y"], quorum_fn=voters_only)
        self.assertIn("V9", registry._pub)


if __name__ == "__main__":
    unittest.main()
