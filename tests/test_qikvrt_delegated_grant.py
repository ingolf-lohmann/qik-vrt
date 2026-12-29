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
          "redirect_uri": ORIGIN + "/personal/grant/zenodo/callback"}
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
                       {"redirect_uri": "https://example.org/personal/grant/zenodo/callback"}):
            with self.subTest(change=change), self.assertRaises(AuthBlock):
                g.validate_config({**CONFIG, **change}, ORIGIN)
        for origin in ("http://localhost:8771", "http://127.0.0.1:0", "http://127.0.0.1:70000", "https://127.0.0.1:8771"):
            with self.subTest(origin=origin), self.assertRaises(AuthBlock):
                g.validate_config({**CONFIG, "redirect_uri": origin + "/personal/grant/zenodo/callback"}, origin)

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


    def test_one_host_command_gets_the_bearer_in_its_environment_and_nowhere_else(self):
        self.provision()
        self.consent()
        seen = []
        result = self.grant.run(["publisher", "--execute"], variable="ZENODO_ACCESS_TOKEN",
                                environment={"PATH": "/usr/bin"}, runner=lambda argv, env: seen.append((argv, env)) or 7)
        self.assertEqual(result, 7)
        self.assertEqual(seen, [(["publisher", "--execute"], {"PATH": "/usr/bin", "ZENODO_ACCESS_TOKEN": TOKEN})])
        for argv, variable in (([], "ZENODO_ACCESS_TOKEN"), (["p", ""], "ZENODO_ACCESS_TOKEN"), ("publisher", "ZENODO_ACCESS_TOKEN"),
                               (["p", "--token=" + TOKEN], "ZENODO_ACCESS_TOKEN"), (["p"], "lower"), (["p"], "A=B")):
            with self.subTest(argv=str(argv)[:20], variable=variable), self.assertRaisesRegex(AuthBlock, "GRANT_COMMAND_INVALID"):
                self.grant.run(argv, variable=variable, environment={}, runner=lambda *a, **k: self.fail("ran"))
        self.grant.forget()
        with self.assertRaisesRegex(AuthBlock, "GRANT_REQUIRED"):
            self.grant.run(["p"], variable="ZENODO_ACCESS_TOKEN", environment={}, runner=lambda *a, **k: self.fail("ran"))


class TerminalRouteTests(unittest.TestCase):
    """The routes of the existing terminal handler, with the doubles above. Not a live consent."""

    LOCAL = "test-local-client-secret-" + "x" * 32

    def setUp(self):
        import threading
        from http.server import ThreadingHTTPServer
        from src import qikvrt_effect_ack_http_terminal as terminal
        from src import qikvrt_personal_assistant as personal
        self.personal = personal
        self.tmp = tempfile.TemporaryDirectory()
        self.runtime = personal.PersonalRuntime(Path(self.tmp.name) / "private-state", "explicit-test-model",
                                                "test-provider-secret-" + "y" * 32, self.LOCAL, transport=object())
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), personal.personal_handler(terminal.Handler, self.runtime))
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.vault, self.provider = VaultDouble(), ProviderDouble()
        self.config = {**CONFIG, "redirect_uri": self.base + "/personal/grant/zenodo/callback"}
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.worker.join(timeout=3)
        self.runtime.close(); self.tmp.cleanup()

    def enable(self):
        self.runtime.zenodo_grant = g.DelegatedGrant(self.vault, self.config, transport=self.provider)
        self.runtime.zenodo_grant.provision_client_secret(io.StringIO(SECRET + "\n"))

    def call(self, path, body=None, *, token=True, origin=None, method=None):
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        headers = {"Authorization": "Bearer " + self.LOCAL} if token else {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if origin:
            headers["Origin"] = origin
        request = Request(self.base + path, data=self.personal.canonical(body) if body is not None else None,
                          headers=headers, method=method)
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, response.read().decode()
        except HTTPError as error:
            return error.code, error.read().decode()

    def test_without_a_configured_grant_the_routes_do_not_exist(self):
        for path, body in (("/personal/grant/zenodo/status", None), ("/personal/grant/zenodo/start", {"confirmed": True}),
                           ("/personal/grant/zenodo/callback?code=c&state=s", None)):
            self.assertEqual(self.call(path, body, origin=self.base)[0], 404, path)

    def test_the_signed_in_owner_starts_the_provider_redirect_completes_and_no_response_carries_a_secret(self):
        self.enable()
        self.assertEqual(self.call("/personal/grant/zenodo/status", token=False)[0], 403)
        self.assertEqual(self.call("/personal/grant/zenodo/start", {"confirmed": True}, token=False, origin=self.base)[0], 403)
        self.assertEqual(self.call("/personal/grant/zenodo/start", {"confirmed": True}, origin="https://zenodo.org")[0], 403)
        self.assertEqual(self.call("/personal/grant/zenodo/start", {"confirmed": True})[0], 403)          # no Origin
        self.assertEqual(self.call("/personal/grant/zenodo/start", {"confirmed": False}, origin=self.base)[0], 403)
        self.assertEqual(self.provider.calls, [])
        code, text = self.call("/personal/grant/zenodo/start", {"confirmed": True}, origin=self.base)
        self.assertEqual(code, 200)
        begun = json.loads(text)
        self.assertTrue(begun["authorization_url"].startswith("https://zenodo.org/oauth/authorize?"))
        seen = [text]
        code, text = self.call("/personal/grant/zenodo/callback?code=c&state=forged", token=False)
        self.assertEqual((code, json.loads(text)["reason"]), (403, "GRANT_STATE_EXPIRED_OR_MISMATCH"))
        seen.append(text)
        begun = json.loads(self.call("/personal/grant/zenodo/start", {"confirmed": True}, origin=self.base)[1])
        for bad in ("?code=c&code=d&state=" + begun["state"], "?code=c&state=" + begun["state"] + "&a=1&b=2&c=3", ""):
            self.assertEqual(self.call("/personal/grant/zenodo/callback" + bad, token=False)[0], 403, bad[:20])
        self.assertEqual(self.provider.calls, [])
        # the provider's redirect: a navigation from another site, without the local bearer
        code, text = self.call("/personal/grant/zenodo/callback?code=one-time&state=" + begun["state"], token=False)
        self.assertEqual(code, 200)
        self.assertIn("GRANTED", text)
        seen.append(text)
        code, text = self.call("/personal/grant/zenodo/status")
        self.assertEqual((code, json.loads(text)["state"]), (200, "GRANTED"))
        self.assertEqual(self.call("/personal/grant/zenodo/status?x=1")[0], 403)
        seen.append(text)
        code, text = self.call("/personal/grant/zenodo/forget", {"confirmed": True}, origin=self.base)
        self.assertEqual((code, json.loads(text)["remote_revocation"]), (200, "OWNER_ACT_AT_PROVIDER_NOT_PERFORMED"))
        seen.append(text)
        self.assertEqual(self.call("/personal/grant/zenodo/other", {"confirmed": True}, origin=self.base)[0], 404)
        for text in seen:
            for secret in (SECRET, TOKEN, self.LOCAL):
                self.assertNotIn(secret, text)
        self.assertEqual(len(self.provider.calls), 1)

    def test_the_runtime_refuses_to_persist_a_payload_that_contains_the_grant(self):
        self.enable()
        begun = self.runtime.zenodo_grant.begin()
        self.runtime.zenodo_grant.complete({"code": "c", "state": begun["state"]})
        for secret in (SECRET, TOKEN):
            with self.assertRaises(self.personal.CapabilityBlock):
                self.runtime._nonsecret({"note": "x " + secret})


class HostPublicationWorkflowTests(unittest.TestCase):
    """The host workflow uses the grant and never a repository secret for Zenodo."""

    def setUp(self):
        root = Path(g.__file__).resolve().parents[1]
        self.text = (root / ".github/workflows/qikvrt_publication_host.yml").read_text(encoding="utf-8")
        self.router = (root / ".github/workflows/qikvrt_publication_router.yml").read_text(encoding="utf-8")

    def test_no_secret_is_delivered_and_only_the_owner_starts_it_from_main(self):
        self.assertNotIn("secrets.", self.text)
        self.assertNotIn("ZENODO_ACCESS_TOKEN", self.text)
        self.assertEqual(self.text.count("workflow_dispatch"), 1)
        for trigger in ("pull_request", "push:", "schedule", "workflow_run", "issue_comment"):
            self.assertNotIn(trigger, self.text)
        self.assertIn("github.repository == 'ingolf-lohmann/qik-vrt' && github.ref == 'refs/heads/main' "
                      "&& github.actor == 'ingolf-lohmann'", self.text)

    def test_the_effect_runs_only_on_the_host_after_the_gates_and_through_the_grant(self):
        gates, publish = self.text.split("\n  publish:\n")
        self.assertIn("runs-on: ubuntu-24.04", gates)
        self.assertNotIn("--execute", gates)
        self.assertIn("needs: gates", publish)
        self.assertIn("runs-on: [self-hosted, linux, qikvrt-zenodo-host]", publish)
        self.assertIn("environment: zenodo-production", publish)
        self.assertEqual(publish.count("--execute"), 1)
        self.assertLess(publish.index("zenodo-grant-exec"), publish.index("tools/qikvrt_publication_router.py --json --execute"))
        self.assertIn('test "$(git rev-parse HEAD)" = "$EXPECTED_HEAD"', publish)

    def test_it_shares_the_one_publication_queue_and_pins_its_actions(self):
        self.assertIn("group: qikvrt-authority-zenodo-request", self.text)
        self.assertIn("group: qikvrt-authority-zenodo-request", self.router)
        import re
        for use in re.findall(r"uses: (\S+)", self.text):
            self.assertRegex(use, r"@[0-9a-f]{40}$")
            self.assertIn(use, self.router)      # the same pinned actions the existing publisher uses


if __name__ == "__main__":
    unittest.main()
