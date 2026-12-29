# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Simulated provider and simulated vault. No test contacts Zenodo or holds a real credential."""
import copy
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from src import qikvrt_delegated_grant as g
from src.qikvrt_personal_auth import AuthBlock

ORIGIN = "http://127.0.0.1:8771"
CONFIG = {"provider_profile": "zenodo_oauth2_v1", "client_id": "registered-test-application",
          "redirect_uri": ORIGIN + "/delegated/zenodo/callback"}
SECRET, TOKEN = "test-client-secret-not-real", "test-access-token-not-real"


class VaultDouble:
    evidence_class = "SIMULATED_OS_VAULT_NOT_NATIVE"
    profile = "test-profile-only"

    def __init__(self):
        self.value = {"schema": "qikvrt_protected_personal_v1", "profile": self.profile}
        self.writes = []

    def read(self):
        return copy.deepcopy(self.value)

    def write(self, value):
        self.value = copy.deepcopy(value)
        self.writes.append(copy.deepcopy(value))


class ProviderDouble:
    evidence_class = "SIMULATED_PROVIDER_NOT_A_LIVE_GRANT"

    def __init__(self, **answer):
        self.calls, self.fail = [], None
        self.answer = {"token_type": "Bearer", "access_token": TOKEN, "scope": "deposit:write deposit:actions", **answer}

    def request(self, url, fields=None):
        self.calls.append((url, dict(fields or {})))
        if self.fail:
            raise AuthBlock(self.fail)
        return dict(self.answer)


class DelegatedGrantTests(unittest.TestCase):
    def setUp(self):
        self.vault, self.provider, self.now = VaultDouble(), ProviderDouble(), [1000.0]
        self.grant = g.DelegatedGrant(self.vault, CONFIG, transport=self.provider, clock=lambda: self.now[0])

    def provision(self):
        self.grant.provision_client_secret(io.StringIO(SECRET + "\n"))

    def consent(self, **changes):
        begun = self.grant.begin()
        return self.grant.complete({"code": "one-time-code", "state": begun["state"], **changes})

    def test_owner_consents_once_and_the_token_goes_only_into_the_vault(self):
        self.provision()
        begun = self.grant.begin()
        url = urlsplit(begun["authorization_url"])
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "zenodo.org", "/oauth/authorize"))
        self.assertEqual(query["scope"], "deposit:actions deposit:write")
        self.assertEqual((query["response_type"], query["redirect_uri"]), ("code", CONFIG["redirect_uri"]))
        self.assertNotIn(SECRET, begun["authorization_url"])
        status = self.grant.complete({"code": "one-time-code", "state": begun["state"]})
        self.assertEqual(status["state"], "GRANTED")
        self.assertFalse(status["agent_handled_credential"])
        self.assertFalse(status["effect_ack_done"])
        self.assertEqual(status["provider_endpoints"], "ENDPOINTS_NOT_OBSERVED_LIVE")
        text = json.dumps([begun, status])
        for value in (SECRET, TOKEN):
            self.assertNotIn(value, text)
        self.assertEqual(self.provider.calls[0][0], "https://zenodo.org/oauth/token")
        self.assertEqual(self.grant.bearer(), TOKEN)
        self.assertEqual(set(self.grant.sensitive_values()), {SECRET, TOKEN})

    def test_the_configuration_cannot_name_an_endpoint_a_scope_or_another_host(self):
        for change in ({"token_endpoint": "https://evil.example/token"}, {"scope": "user:email"},
                       {"provider_profile": "anything_else"}, {"client_id": "a b"}, {"client_id": ""},
                       {"redirect_uri": "http://127.0.0.1:8771/personal/auth/callback"},
                       {"redirect_uri": "https://example.org/delegated/zenodo/callback"}):
            with self.subTest(change=change), self.assertRaises(AuthBlock):
                g.validate_config({**CONFIG, **change}, ORIGIN)
        for origin in ("http://localhost:8771", "http://127.0.0.1:0", "http://127.0.0.1:70000", "https://127.0.0.1:8771"):
            with self.subTest(origin=origin), self.assertRaises(AuthBlock):
                g.validate_config({**CONFIG, "redirect_uri": origin + "/delegated/zenodo/callback"}, origin)

    def test_no_consent_address_without_the_application_secret_and_no_secret_by_argument(self):
        with self.assertRaisesRegex(AuthBlock, "GRANT_CLIENT_SECRET_NOT_PROVISIONED"):
            self.grant.begin()
        for bad in ("", "\n", "with space\n", "x" * 16385):
            with self.subTest(bad=bad[:12]), self.assertRaisesRegex(AuthBlock, "GRANT_CLIENT_SECRET_REJECTED"):
                self.grant.provision_client_secret(io.StringIO(bad))
        self.grant.provision_client_secret(io.BytesIO(SECRET.encode() + b"\n"))
        self.assertEqual(self.grant.status()["state"], "CLIENT_PROVISIONED")

    def test_a_code_is_redeemed_at_most_once_and_only_for_its_own_state(self):
        self.provision()
        begun = self.grant.begin()
        with self.assertRaisesRegex(AuthBlock, "GRANT_AUTHORIZATION_ALREADY_PENDING"):
            self.grant.begin()
        with self.assertRaisesRegex(AuthBlock, "GRANT_STATE_EXPIRED_OR_MISMATCH"):
            self.grant.complete({"code": "c", "state": "forged"})
        with self.assertRaisesRegex(AuthBlock, "GRANT_STATE_EXPIRED_OR_MISMATCH"):
            self.grant.complete({"code": "c", "state": begun["state"]})  # the mismatch consumed it
        self.assertEqual(self.provider.calls, [])
        begun = self.grant.begin()
        self.now[0] += 301
        with self.assertRaisesRegex(AuthBlock, "GRANT_STATE_EXPIRED_OR_MISMATCH"):
            self.grant.complete({"code": "c", "state": begun["state"]})
        for extra in ({"error": "access_denied"}, {"token": "x"}, {"code": ""}):
            begun = self.grant.begin()
            with self.subTest(extra=extra), self.assertRaisesRegex(AuthBlock, "GRANT_AUTHORIZATION_REJECTED"):
                self.grant.complete({"code": "c", "state": begun["state"], **extra})
        self.assertEqual(self.provider.calls, [])

    def test_an_unresolved_exchange_is_never_retried_and_a_refusal_leaves_nothing_pending(self):
        self.provision()
        self.provider.fail = "OIDC_RESULT_UNRESOLVED_NO_RETRY"
        with self.assertRaises(AuthBlock):
            self.consent()
        self.assertEqual(self.grant.status()["state"], "GRANT_PENDING")
        for call in (self.grant.begin, self.grant.forget):
            with self.assertRaisesRegex(AuthBlock, "GRANT_PRIOR_EFFECT_UNRESOLVED_NO_RETRY"):
                call()
        with self.assertRaisesRegex(AuthBlock, "GRANT_REQUIRED"):
            self.grant.bearer()

        self.setUp()
        self.provision()
        self.provider.fail = "OIDC_AUTHENTICATION_REJECTED"
        with self.assertRaises(AuthBlock):
            self.consent()
        self.assertEqual(self.grant.status()["state"], "CLIENT_PROVISIONED")
        self.provider.fail = None
        self.assertEqual(self.consent()["state"], "GRANTED")

    def test_a_grant_that_differs_from_what_was_asked_is_not_stored(self):
        for answer in ({"scope": "deposit:write deposit:actions user:email"}, {"scope": "deposit:write"},
                       {"token_type": "mac"}, {"access_token": ""}, {"access_token": "a b"},
                       {"refresh_token": ""}, {"expires_in": 5}, {"expires_in": True}, {"expires_in": "3600"}):
            self.setUp()
            self.provider.answer.update(answer)
            self.provision()
            with self.subTest(answer=answer), self.assertRaises(AuthBlock):
                self.consent()
            self.assertEqual(self.grant.status()["state"], "CLIENT_PROVISIONED")
            self.assertNotIn("access_token", self.vault.value["grant"])

    def test_expiry_forgetting_and_a_changed_application(self):
        self.provider.answer.update(expires_in=3600, refresh_token="test-refresh-not-real")
        self.provision()
        status = self.consent()
        self.assertTrue(status["refreshable"])
        self.assertEqual(status["expires_at"], 4600.0)
        self.now[0] = 4571
        with self.assertRaisesRegex(AuthBlock, "GRANT_EXPIRED_REAUTHORIZATION_REQUIRED"):
            self.grant.bearer()
        with self.assertRaisesRegex(AuthBlock, "GRANT_ACTIVE_REVOKE_FIRST"):
            self.provision()
        with self.assertRaisesRegex(AuthBlock, "GRANT_BINDING_CHANGED_REVOKE_OLD_GRANT_FIRST"):
            g.DelegatedGrant(self.vault, {**CONFIG, "client_id": "another-application"}, transport=self.provider)
        result = self.grant.forget()
        self.assertEqual(result["remote_revocation"], "OWNER_ACT_AT_PROVIDER_NOT_PERFORMED")
        self.assertEqual(self.grant.status()["state"], "CLIENT_PROVISIONED")
        self.assertNotIn("access_token", self.vault.value["grant"])

    def test_the_private_file_is_read_by_the_existing_reader(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "zenodo.json"
            path.write_text(json.dumps(CONFIG), encoding="utf-8")
            os.chmod(path, 0o644)
            with self.assertRaisesRegex(AuthBlock, "OIDC_CONFIG_REQUIRES_PRIVATE_REGULAR_FILE"):
                g.load_config(path, ORIGIN)
            os.chmod(path, 0o600)
            self.assertEqual(g.load_config(path, ORIGIN), CONFIG)
        with self.assertRaisesRegex(AuthBlock, "OIDC_CONFIG_MUST_BE_PRIVATE_OUTSIDE_REPOSITORY"):
            g.load_config(Path(g.__file__).resolve().parents[1] / "zenodo.json", ORIGIN)


if __name__ == "__main__":
    unittest.main()
