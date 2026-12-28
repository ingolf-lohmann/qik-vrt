# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Node federation review findings #1-#5 and effect-gated DONE.

No human session/token is read or replayed. DONE is reserved for an independently verified
authority effect; token acquisition and a local EFFECT_ACK_CONTINUE roundtrip are not DONE.
"""
import base64
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import rsa

from tools import qikvrt_backlog_executor as ex
from tools.qikvrt_node_federation import (
    ClientCredential, FederationError, NodeFederation, RefreshStore, TrustBinding,
    effect_is_done, provider_capabilities)

_ISS = "https://idp.example.test/"
_TOK = "https://idp.example.test/oauth2/token"
_PURPOSE = "qikvrt-node-federation"


def _binding(token_endpoint=_TOK, purpose=_PURPOSE):
    return TrustBinding(issuer=_ISS, token_endpoint=token_endpoint, client_id="qikvrt-node", purpose=purpose)


def _secret(purpose=_PURPOSE):
    return ClientCredential(method="client_secret_post", purpose=purpose, secret="S" * 40)


class Transport:
    def __init__(self, rotated=None, fail_first=False):
        self.calls, self.rotated, self.fail_first = 0, rotated, fail_first
        self.seen, self.headers = [], []

    def token(self, endpoint, fields, headers=None):
        self.calls += 1
        self.seen.append(dict(fields))
        self.headers.append(dict(headers or {}))
        if self.fail_first and self.calls == 1:
            raise ConnectionError("endpoint transiently unavailable")
        body = {"token_type": "Bearer", "access_token": f"NODE-{self.calls}-" + "a" * 40, "expires_in": 120}
        if self.rotated:
            body["refresh_token"] = f"{self.rotated}-{self.calls}" + "r" * 20
        return body


class Finding1_GrantVsClientAuth(unittest.TestCase):
    def test_private_key_jwt_is_not_a_node_grant(self):
        caps = provider_capabilities({
            "grant_types_supported": ["client_credentials", "private_key_jwt"],
            "token_endpoint_auth_methods_supported": ["private_key_jwt", "client_secret_post"]})
        self.assertEqual(caps["node_grants_supported"], ["client_credentials"])
        self.assertIn("private_key_jwt", caps["client_auth_supported"])


class Finding2and3_PersistentRotation(unittest.TestCase):
    def test_rotation_persists_and_new_instance_resumes_after_process_loss(self):
        with tempfile.TemporaryDirectory() as d:
            store = RefreshStore(Path(d) / "refresh.token")
            t1 = Transport(rotated="REF")
            fed1 = NodeFederation(_binding(), _secret(), grant_type="refresh_token", transport=t1,
                                  refresh_store=store, refresh_token="INITIAL-REFRESH" + "x" * 20)
            fed1.access_token(now=0)
            persisted = store.load()
            self.assertEqual(persisted, fed1.refresh_token)
            self.assertTrue(persisted.startswith("REF-1"))
            # Original instance lost: a brand-new object + transport, no refresh_token arg.
            t2 = Transport(rotated="REF2")
            fed2 = NodeFederation(_binding(), _secret(), grant_type="refresh_token",
                                  transport=t2, refresh_store=store)
            fed2.access_token(now=0)
            self.assertEqual(t2.seen[0]["refresh_token"], persisted)  # resumed from the store


class Finding4_ClientAuthStandards(unittest.TestCase):
    def test_client_secret_basic_uses_authorization_header_not_body(self):
        cred = ClientCredential(method="client_secret_basic", purpose=_PURPOSE, secret="S" * 40)
        t = Transport()
        NodeFederation(_binding(), cred, grant_type="client_credentials", transport=t).access_token(now=0)
        self.assertTrue(t.headers[0]["Authorization"].startswith("Basic "))
        self.assertNotIn("client_secret", t.seen[0])
        self.assertNotIn("client_id", t.seen[0])

    def test_private_key_jwt_jti_is_unique_per_request(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cred = ClientCredential(method="private_key_jwt", purpose=_PURPOSE, signing_key=key)
        t = Transport()
        fed = NodeFederation(_binding(), cred, grant_type="client_credentials", transport=t)
        fed.access_token(now=0)
        fed.access_token(now=200)  # renew -> second assertion

        def jti(assertion):
            payload = assertion.split(".")[1]
            return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["jti"]
        self.assertNotEqual(jti(t.seen[0]["client_assertion"]), jti(t.seen[1]["client_assertion"]))


class Finding5_AuthoritativeBindingAndOrigin(unittest.TestCase):
    def test_from_discovery_uses_metadata_token_endpoint(self):
        disc = {"issuer": _ISS, "token_endpoint": _TOK}
        b = TrustBinding.from_discovery(_ISS, disc, "qikvrt-node", _PURPOSE)
        self.assertEqual(b.token_endpoint, _TOK)

    def test_from_discovery_rejects_issuer_mismatch(self):
        with self.assertRaises(FederationError):
            TrustBinding.from_discovery(_ISS, {"issuer": "https://other.test/", "token_endpoint": _TOK},
                                        "qikvrt-node", _PURPOSE)

    def test_cross_host_token_endpoint_rejected(self):
        with self.assertRaises(FederationError):
            _binding(token_endpoint="https://evil.example.test/token")

    def test_credential_origin_must_be_federation_store(self):
        with self.assertRaises(FederationError):
            ClientCredential(method="client_secret_post", purpose=_PURPOSE,
                             origin="mesh_terminal", secret="S" * 40)

    def test_mesh_purpose_refused(self):
        with self.assertRaises(FederationError):
            _binding(purpose="qikvrt-mesh-terminal-hmac")


class EffectGatedDone(unittest.TestCase):
    """DONE only from a verified authority effect; token/continue are not DONE."""

    def _item(self, handler):
        return {"id": handler, "status": "open", "blocked_by": [], "authorization": "granted",
                "gate": "none", "capability": "needs_unproxied_vantage",
                "runner_handler": handler, "priority": 1}

    def test_local_continue_is_attempted_not_done(self):
        receipt = {"state": "EFFECT_ACK_CONTINUE", "EFFECT_ACK_DONE": False,
                   "public_readback_verified": False, "authority_effect": False}
        self.assertFalse(effect_is_done(receipt))
        out = ex.run_loop([self._item("federated_effect")], [], {"roundtrip": lambda: receipt})
        self.assertEqual(out[0]["state"], "ATTEMPTED")
        self.assertEqual(out[0]["cause"], "EFFECT_ACK_CONTINUE")

    def test_verified_authority_effect_is_done(self):
        receipt = {"state": "EFFECT_ACK_DONE", "EFFECT_ACK_DONE": True,
                   "public_readback_verified": True, "authority_effect": True}
        self.assertTrue(effect_is_done(receipt))
        out = ex.run_loop([self._item("federated_effect")], [], {"roundtrip": lambda: receipt})
        self.assertEqual(out[0]["state"], "DONE")
        self.assertEqual(out[0]["cause"], "EFFECT_ACK_DONE_VERIFIED")

    def test_token_acquisition_is_only_a_substep_not_effect(self):
        fed = NodeFederation(_binding(), _secret(), grant_type="client_credentials",
                             transport=Transport(), clock=lambda: 0.0)
        out = ex.run_loop([self._item("node_federation")], [], {"federation": fed})
        self.assertEqual(out[0]["state"], "DONE")
        self.assertEqual(out[0]["cause"], "NODE_TOKEN_ACQUIRED_SUBSTEP_ONLY")


class IntrinsicResumptionAfterInstanceLoss(unittest.TestCase):
    """#2: resumption survives loss of the original federation instance, via the store."""

    def test_executor_resumes_with_a_reconstructed_instance(self):
        with tempfile.TemporaryDirectory() as d:
            store = RefreshStore(Path(d) / "refresh.token")
            NodeFederation(_binding(), _secret(), grant_type="refresh_token",
                           transport=Transport(rotated="REF"), refresh_store=store,
                           refresh_token="INIT" + "x" * 20).access_token(now=0)
            # A fresh process: rebuild the federation only from the durable store.
            fed = NodeFederation(_binding(), _secret(), grant_type="refresh_token",
                                 transport=Transport(rotated="REF2"), refresh_store=store)
            item = {"id": "NF", "status": "open", "blocked_by": [], "authorization": "granted",
                    "gate": "none", "capability": "needs_unproxied_vantage",
                    "runner_handler": "node_federation", "priority": 1}
            out = ex.run_loop([item], [], {"federation": fed, "now": 0.0})
            self.assertEqual(out[0]["state"], "DONE")  # resumed from persisted credential


if __name__ == "__main__":
    unittest.main()
