# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Node federation: review findings #1-#4 plus intrinsic resumption by the executor.

No human session or token is read or replayed: the node authenticates with its own OAuth
client credential, renewal is automatic, and an interrupted work-unit is resumed by the
existing executor loop (run_loop), not by an explicit token call.
"""
import unittest

from cryptography.hazmat.primitives.asymmetric import rsa

from tools import qikvrt_backlog_executor as ex
from tools.qikvrt_node_federation import (
    ClientCredential, FederationError, NodeFederation, TrustBinding, provider_capabilities)

_ISS = "https://idp.example.test/"
_TOK = "https://idp.example.test/oauth2/token"
_PURPOSE = "qikvrt-node-federation"


def _binding(token_endpoint=_TOK, purpose=_PURPOSE):
    return TrustBinding(issuer=_ISS, token_endpoint=token_endpoint,
                        client_id="qikvrt-node", purpose=purpose)


def _secret(purpose=_PURPOSE):
    return ClientCredential(method="client_secret_post", purpose=purpose, secret="S" * 40)


class Transport:
    def __init__(self, rotated=None, fail_first=False):
        self.calls = 0
        self.rotated = rotated
        self.fail_first = fail_first
        self.seen = []

    def token(self, endpoint, fields):
        self.calls += 1
        self.seen.append(dict(fields))
        if self.fail_first and self.calls == 1:
            raise ConnectionError("endpoint transiently unavailable")
        body = {"token_type": "Bearer", "access_token": f"NODE-{self.calls}-" + "a" * 40,
                "expires_in": 120}
        if self.rotated:
            body["refresh_token"] = f"{self.rotated}-{self.calls}" + "r" * 20
        return body


class Finding1_GrantVsClientAuth(unittest.TestCase):
    def test_private_key_jwt_is_not_counted_as_a_node_grant(self):
        caps = provider_capabilities({
            "grant_types_supported": ["authorization_code", "client_credentials", "private_key_jwt"],
            "token_endpoint_auth_methods_supported": ["private_key_jwt", "client_secret_post"]})
        self.assertEqual(caps["node_grants_supported"], ["client_credentials"])  # NOT private_key_jwt
        self.assertEqual(caps["client_auth_supported"], ["client_secret_post", "private_key_jwt"])
        self.assertTrue(caps["private_key_jwt"])


class Finding2_RefreshRotation(unittest.TestCase):
    def test_rotated_refresh_token_is_adopted_for_next_cycle(self):
        t = Transport(rotated="REFRESH")
        fed = NodeFederation(_binding(), _secret(), grant_type="refresh_token",
                             transport=t, refresh_token="INITIAL-REFRESH" + "x" * 20)
        fed.access_token(now=0)
        first_rotated = fed.refresh_token
        self.assertTrue(first_rotated.startswith("REFRESH-1"))
        fed.access_token(now=200)  # renew past expiry
        # The second call must have sent the rotated token from the first, not the initial one.
        self.assertEqual(t.seen[1]["refresh_token"], first_rotated)
        self.assertTrue(fed.refresh_token.startswith("REFRESH-2"))


class Finding3_TrustBinding(unittest.TestCase):
    def test_token_endpoint_outside_issuer_authority_rejected(self):
        with self.assertRaises(FederationError):
            _binding(token_endpoint="https://evil.example.test/oauth2/token")

    def test_non_https_rejected(self):
        with self.assertRaises(FederationError):
            TrustBinding(issuer="http://idp.example.test/", token_endpoint=_TOK,
                         client_id="c", purpose=_PURPOSE)

    def test_mesh_terminal_hmac_purpose_refused_as_oauth_credential(self):
        with self.assertRaises(FederationError):
            _binding(purpose="qikvrt-mesh-terminal-hmac")
        with self.assertRaises(FederationError):
            ClientCredential(method="client_secret_post", purpose="qikvrt-mesh-terminal-hmac",
                             secret="S" * 40)

    def test_credential_purpose_must_match_binding(self):
        with self.assertRaises(FederationError):
            NodeFederation(_binding(), _secret(purpose="other-purpose"),
                           grant_type="client_credentials", transport=Transport())


class PrivateKeyJwtClientAuth(unittest.TestCase):
    def test_private_key_jwt_sends_client_assertion_and_no_secret(self):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cred = ClientCredential(method="private_key_jwt", purpose=_PURPOSE, signing_key=key)
        t = Transport()
        NodeFederation(_binding(), cred, grant_type="client_credentials",
                       transport=t).access_token(now=0)
        self.assertIn("client_assertion", t.seen[0])
        self.assertEqual(t.seen[0]["client_assertion_type"],
                         "urn:ietf:params:oauth:client-assertion-type:jwt-bearer")
        self.assertNotIn("client_secret", t.seen[0])


class AutonomousRenewal(unittest.TestCase):
    def test_acquire_reuse_then_renew(self):
        t = Transport()
        fed = NodeFederation(_binding(), _secret(), grant_type="client_credentials", transport=t)
        self.assertEqual(fed.access_token(now=0), "NODE-1-" + "a" * 40)
        self.assertEqual(fed.access_token(now=10), "NODE-1-" + "a" * 40)  # reuse
        self.assertEqual(t.calls, 1)
        self.assertEqual(fed.access_token(now=200), "NODE-2-" + "a" * 40)  # autonomous renew
        self.assertEqual(t.calls, 2)

    def test_malformed_response_fails_closed(self):
        class Bad:
            def token(self, endpoint, fields):
                return {"token_type": "Bearer"}
        with self.assertRaises(FederationError):
            NodeFederation(_binding(), _secret(), grant_type="client_credentials",
                           transport=Bad()).access_token(now=0)


class Finding4_IntrinsicResumptionByExecutor(unittest.TestCase):
    """The executor (run_loop) resumes the work-unit; the test does not call access_token."""

    def _item(self):
        return {"id": "NF1", "status": "open", "blocked_by": [], "authorization": "granted",
                "gate": "none", "capability": "needs_unproxied_vantage",
                "runner_handler": "node_federation", "priority": 1}

    def test_attempted_then_done_across_executor_passes(self):
        fed = NodeFederation(_binding(), _secret(), grant_type="client_credentials",
                             transport=Transport(fail_first=True), clock=lambda: 0.0)
        items, ctx = [self._item()], {"federation": fed}
        first = ex.run_loop(items, [], ctx)             # executor pass 1: endpoint down
        self.assertEqual(first[0]["state"], "ATTEMPTED")
        self.assertEqual(first[0]["cause"], "FEDERATION_TOKEN_UNAVAILABLE")
        second = ex.run_loop(items, first, ctx)         # executor pass 2: resumes, succeeds
        self.assertEqual(second[0]["state"], "DONE")
        self.assertEqual(second[0]["cause"], "NODE_TOKEN_ACQUIRED")


if __name__ == "__main__":
    unittest.main()
