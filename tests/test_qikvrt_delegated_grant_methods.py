# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""The grant abstraction carries more than one authentication method, and the known cases stay compatible.

These tests guard two properties the Owner asked for on 2027-01-01: open enough for a new method or provider
to be added in review, and concrete enough that the existing Zenodo OAuth profile is unchanged and the new
IONOS key profile agrees, byte for byte, with the provider tool that already uses the key.
"""
import unittest

from src import qikvrt_delegated_grant as g
from src.qikvrt_personal_auth import AuthBlock
from tools import qikvrt_ionos_dns as dns


class MethodRegistryTests(unittest.TestCase):
    def test_supported_profiles_and_methods(self):
        self.assertEqual(g.supported_profiles(),
                         {g.ZENODO_PROFILE: g.OAUTH2_METHOD, g.IONOS_DNS_PROFILE: g.API_KEY_METHOD})
        self.assertEqual(set(g.METHODS), {g.OAUTH2_METHOD, g.API_KEY_METHOD})
        self.assertEqual(g.profile_method(g.ZENODO_PROFILE), g.OAUTH2_METHOD)
        self.assertEqual(g.profile_method(g.IONOS_DNS_PROFILE), g.API_KEY_METHOD)
        for bad in ("unknown", "", 0, None, []):
            with self.assertRaises(AuthBlock):
                g.profile_method(bad)

    def test_zenodo_oauth_profile_unchanged(self):
        # Compatibility guard: the proven OAuth profile keeps its exact endpoints, scopes and callback.
        profile = g.PROFILES[g.ZENODO_PROFILE]
        self.assertEqual(profile["method"], g.OAUTH2_METHOD)
        self.assertEqual(profile["authorization_endpoint"], "https://zenodo.org/oauth/authorize")
        self.assertEqual(profile["token_endpoint"], "https://zenodo.org/oauth/token")
        self.assertEqual(profile["scopes"], ("deposit:actions", "deposit:write"))
        self.assertEqual(profile["callback"], "/personal/grant/zenodo/callback")
        self.assertEqual(profile["live_observation"], "ENDPOINTS_NOT_OBSERVED_LIVE")


class IonosProfileCompatibilityTests(unittest.TestCase):
    def test_profile_points_at_the_existing_tool(self):
        profile = g.API_KEY_PROFILES[g.IONOS_DNS_PROFILE]
        self.assertEqual(profile["key_env"], dns.KEY_ENV)
        self.assertEqual(profile["api_base"], dns.API_ROOT)
        self.assertEqual(profile["auth_header"], "X-API-Key")
        self.assertEqual(profile["method"], g.API_KEY_METHOD)

    def test_key_shape_agrees_with_the_tool(self):
        def tool_accepts(value):
            try:
                dns.API(value)
                return True
            except dns.DNSHold:
                return False
        for value in ("prefix.secret", "a.b", "", "nodot", "has space.x", "x.", ".y"):
            self.assertEqual(g._api_key(value), tool_accepts(value), value)


class ProviderKeyGrantTests(unittest.TestCase):
    def setUp(self):
        self.grant = g.ProviderKeyGrant(g.IONOS_DNS_PROFILE)
        self.seen = []

    def runner(self, argv, env):
        self.seen.append((argv, env))
        return 0

    def test_run_injects_key_under_the_tool_variable(self):
        result = self.grant.run(["readback", "--zone", "raumzeitterminal.de"],
                                environment={"PATH": "/usr/bin"}, runner=self.runner,
                                key_provider=lambda: "prefix.secret")
        self.assertEqual(result, 0)
        argv, env = self.seen[0]
        self.assertEqual(argv, ["readback", "--zone", "raumzeitterminal.de"])
        self.assertEqual(env, {"PATH": "/usr/bin", "IONOS_DNS_API_KEY": "prefix.secret"})

    def test_run_rejects_missing_or_malformed_key(self):
        for provider in (lambda: "", lambda: "nodot", lambda: "has space.x"):
            with self.assertRaises(AuthBlock) as ctx:
                self.grant.run(["readback"], environment={}, runner=self.runner, key_provider=provider)
            self.assertEqual(str(ctx.exception), "GRANT_PROVIDER_KEY_REQUIRED")
        self.assertEqual(self.seen, [])

    def test_run_refuses_key_on_the_command_line_or_bad_argv(self):
        with self.assertRaises(AuthBlock):
            self.grant.run(["readback", "prefix.secret"], environment={}, runner=self.runner,
                           key_provider=lambda: "prefix.secret")
        for argv in ([], ["", "x"], "readback"):
            with self.assertRaises(AuthBlock):
                self.grant.run(argv, environment={}, runner=self.runner, key_provider=lambda: "prefix.secret")
        with self.assertRaises(AuthBlock):
            self.grant.run(["readback"], environment={}, runner=self.runner, key_provider="not-callable")
        self.assertEqual(self.seen, [])

    def test_status_and_sensitive_values_hold_nothing(self):
        status = self.grant.status()
        self.assertEqual(status["method"], g.API_KEY_METHOD)
        self.assertEqual(status["state"], "PROVIDER_KEY_EXTERNAL")
        self.assertEqual(status["key_variable"], "IONOS_DNS_API_KEY")
        self.assertEqual(status["api_base"], "https://api.hosting.ionos.com/dns/v1")
        self.assertEqual(status["auth_header"], "X-API-Key")
        self.assertEqual(status["operations"], ["readback", "web-readback", "apply", "web-apply"])
        self.assertFalse(status["key_held_here"])
        self.assertFalse(status["agent_handled_credential"])
        self.assertFalse(status["effect_ack_done"])
        self.assertEqual(self.grant.sensitive_values(), [])

    def test_unknown_key_profile_is_blocked(self):
        for bad in ("nope", g.ZENODO_PROFILE, "", None):
            with self.assertRaises(AuthBlock):
                g.ProviderKeyGrant(bad)


if __name__ == "__main__":
    unittest.main()
