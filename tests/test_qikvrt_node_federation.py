# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""SSO-05/06/08: provider-capability determination and autonomous node-token renewal.

No human session or token is read or replayed: the node authenticates with its own
client credential, and renewal after expiry is automatic (no human in the loop).
"""
import unittest

from tools.qikvrt_node_federation import (
    FederationError, NodeFederation, provider_capabilities)

_EP = "https://idp.example.test/oauth2/token"
_GRANT = {"grant_type": "client_credentials", "client_id": "qikvrt-node",
          "client_secret": "S" * 40}


class _Transport:
    def __init__(self):
        self.calls = 0

    def token(self, endpoint, fields):
        self.calls += 1
        return {"token_type": "Bearer", "access_token": f"NODE-{self.calls}-" + "a" * 40,
                "expires_in": 120}


class ProviderCapability(unittest.TestCase):
    def test_reports_supported_node_grants(self):  # SSO-05
        disc = {"token_endpoint": _EP,
                "grant_types_supported": ["authorization_code", "client_credentials", "refresh_token"],
                "token_endpoint_auth_methods_supported": ["client_secret_post", "private_key_jwt"]}
        caps = provider_capabilities(disc)
        self.assertEqual(caps["node_grants_supported"], ["client_credentials", "refresh_token"])
        self.assertTrue(caps["private_key_jwt"])
        self.assertTrue(caps["autonomous_renewal_possible"])

    def test_provider_without_node_grants_cannot_autonomously_renew(self):
        caps = provider_capabilities({"grant_types_supported": ["authorization_code"],
                                      "token_endpoint_auth_methods_supported": ["none"]})
        self.assertEqual(caps["node_grants_supported"], [])
        self.assertFalse(caps["autonomous_renewal_possible"])


class AutonomousRenewal(unittest.TestCase):
    def test_acquires_once_then_reuses_before_expiry(self):  # SSO-06
        t = _Transport()
        fed = NodeFederation(_EP, _GRANT, transport=t)
        self.assertEqual(fed.access_token(now=0), "NODE-1-" + "a" * 40)
        self.assertEqual(fed.access_token(now=10), "NODE-1-" + "a" * 40)
        self.assertEqual(t.calls, 1)

    def test_renews_automatically_after_expiry_without_human(self):  # SSO-08
        t = _Transport()
        fed = NodeFederation(_EP, _GRANT, transport=t)
        fed.access_token(now=0)
        token2 = fed.access_token(now=200)  # past exp(120) - skew: autonomous renewal
        self.assertEqual(token2, "NODE-2-" + "a" * 40)
        self.assertEqual(t.calls, 2)
        self.assertEqual(fed.acquisitions, 2)

    def test_non_bearer_or_missing_token_fails_closed(self):
        class Bad:
            def token(self, endpoint, fields):
                return {"token_type": "Bearer"}  # no access_token
        with self.assertRaises(FederationError):
            NodeFederation(_EP, _GRANT, transport=Bad()).access_token(now=0)

    def test_non_https_endpoint_rejected(self):
        with self.assertRaises(FederationError):
            NodeFederation("http://idp.example.test/token", _GRANT, transport=_Transport())

    def test_unsupported_grant_rejected(self):
        with self.assertRaises(FederationError):
            NodeFederation(_EP, {"grant_type": "password"}, transport=_Transport())


if __name__ == "__main__":
    unittest.main()
