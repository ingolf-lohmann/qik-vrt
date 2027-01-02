# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""A resource grant the Owner gives once at the provider; no agent handles the credential.

`qikvrt_personal_auth` proves who signs in (OIDC, scopes `openid offline_access`, nothing else). This
module is its sibling for the other half of single sign-on: the Owner consents at the provider to a
named, narrow resource scope, and the provider hands the resulting token to this process, which keeps
it in the same operating-system secret store. The protected store, the private configuration outside
the repository, the loopback redirect, the refused HTTP redirects and the pending journal are the
existing ones and are imported, not rebuilt.

The first profile is Zenodo, for publishing. What is not established by this file or its tests:
Zenodo's endpoints and token behaviour have not been observed live from here (`status()` says so), and
a test double never attests a live grant. `run` hands the bearer to one command of the host through
its environment; whether a publisher runs on that host is outside this file.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import threading
import time
from urllib.parse import urlencode

try:    # the terminal imports its modules flat, the tests as a package; one module object either way
    from .qikvrt_personal_auth import AuthBlock, OIDCTransport, b64, encoded, load_private_json
except ImportError:
    from qikvrt_personal_auth import AuthBlock, OIDCTransport, b64, encoded, load_private_json

# Interoperability is several authentication methods behind one discipline, not one method forced on all.
# A method, a provider and a scope are added here, in review, and never by configuration: the configuration
# names neither an endpoint, a scope, nor a credential variable.
OAUTH2_METHOD = "oauth2_authorization_code"   # Zenodo today; Microsoft and GitHub as later profiles
API_KEY_METHOD = "provider_api_key"           # a provider whose API authenticates with a static key
METHODS = (OAUTH2_METHOD, API_KEY_METHOD)

ZENODO_PROFILE = "zenodo_oauth2_v1"
# One provider, its exact origin and the two scopes its publisher needs. A profile is added here, in
# review, and never by configuration: the configuration cannot name an endpoint or a scope.
PROFILES = {
    ZENODO_PROFILE: {
        "method": OAUTH2_METHOD,
        "authorization_endpoint": "https://zenodo.org/oauth/authorize",
        "token_endpoint": "https://zenodo.org/oauth/token",
        "scopes": ("deposit:actions", "deposit:write"),
        "callback": "/personal/grant/zenodo/callback",
        "live_observation": "ENDPOINTS_NOT_OBSERVED_LIVE",
    },
}
IONOS_DNS_PROFILE = "ionos_dns_api_key_v1"
# A static-key provider. The key is the Owner's, created at the provider, and lives in the host's protected
# store or in the CI secret the provider's own tool already reads (tools/qikvrt_ionos_dns.py reads
# IONOS_DNS_API_KEY and sends it as X-API-Key). Unlike an OAuth scope, an API key's privileges are set at
# the provider and are not narrowed here; the allowed operations below are a documented expectation, not an
# enforced restriction (the tool and the workflow enforce them).
API_KEY_PROFILES = {
    IONOS_DNS_PROFILE: {
        "method": API_KEY_METHOD,
        "provider": "ionos_dns",
        "key_env": "IONOS_DNS_API_KEY",
        "api_base": "https://api.hosting.ionos.com/dns/v1",
        "auth_header": "X-API-Key",
        "operations": ("readback", "web-readback", "apply", "web-apply"),
        "privilege_scope": "PROVIDER_ASSIGNED_NOT_NARROWED_BY_PROFILE",
        "live_observation": "ENDPOINTS_NOT_OBSERVED_LIVE",
    },
}
PENDING = {"GRANT_PENDING"}
SECRET_KEYS = ("access_token", "refresh_token", "client_secret")


def validate_config(config, origin):
    """The private file names the registered application and nothing the profile already fixes."""
    if not isinstance(config, dict) or set(config) != {"provider_profile", "client_id", "redirect_uri"}:
        raise AuthBlock("GRANT_CONFIG_FIELDS_INVALID")
    profile = PROFILES.get(config["provider_profile"]) if isinstance(config["provider_profile"], str) else None
    if profile is None:
        raise AuthBlock("GRANT_PROVIDER_PROFILE_UNSUPPORTED")
    client = config["client_id"]
    if not isinstance(client, str) or not 1 <= len(client) <= 255 or not client.isascii() or any(
            c.isspace() or c in "<>&?#" for c in client):
        raise AuthBlock("GRANT_REGISTERED_CLIENT_REQUIRED")
    if not isinstance(origin, str) or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}", origin) or not (
            1 <= int(origin.rsplit(":", 1)[1]) <= 65535) or config["redirect_uri"] != origin + profile["callback"]:
        raise AuthBlock("GRANT_EXACT_LOOPBACK_REDIRECT_REQUIRED")
    return dict(config)


def load_config(path, origin):
    return validate_config(load_private_json(path), origin)


def _token(value):
    return isinstance(value, str) and 1 <= len(value) <= 16384 and not any(c.isspace() for c in value)


def _api_key(value):
    # Exactly the provider tool's acceptance (non-empty, contains '.', no whitespace), with a length guard.
    return (isinstance(value, str) and 1 <= len(value) <= 16384
            and "." in value and not any(c.isspace() for c in value))


def profile_method(name):
    """The authentication method of a known profile, or a fail-closed block for an unknown one."""
    if isinstance(name, str) and name in PROFILES:
        return PROFILES[name]["method"]
    if isinstance(name, str) and name in API_KEY_PROFILES:
        return API_KEY_PROFILES[name]["method"]
    raise AuthBlock("GRANT_PROVIDER_PROFILE_UNSUPPORTED")


def supported_profiles():
    """Every profile mapped to its method. Extensibility lives here, in review, never in configuration."""
    out = {name: prof["method"] for name, prof in PROFILES.items()}
    out.update({name: prof["method"] for name, prof in API_KEY_PROFILES.items()})
    return out


class DelegatedGrant:
    """One grant in one protected slot. The slot is the store's; use a provider name of its own."""

    def __init__(self, store, config, *, transport=None, clock=time.time):
        origin = config["redirect_uri"].split("/personal/")[0] if isinstance(config, dict) and isinstance(
            config.get("redirect_uri"), str) else ""
        self.config = validate_config(config, origin)
        self.profile = PROFILES[self.config["provider_profile"]]
        self.store, self.clock = store, clock
        self.transport = transport if transport is not None else OIDCTransport()
        self.lock, self.pending = threading.RLock(), None
        self.binding = hashlib.sha256(encoded(self.config)).hexdigest()
        grant = store.read().get("grant", {})
        if grant and grant.get("binding") != self.binding:
            # Another application's token is never adopted. The Owner revokes the old grant first.
            raise AuthBlock("GRANT_BINDING_CHANGED_REVOKE_OLD_GRANT_FIRST")

    def _state(self):
        grant = self.store.read().get("grant", {})
        if grant and grant.get("binding") != self.binding:
            raise AuthBlock("GRANT_BINDING_MISMATCH")
        return grant

    def _save(self, grant):
        bundle = self.store.read()
        bundle["grant"] = grant
        self.store.write(bundle)

    def provision_client_secret(self, stream):
        """The Owner enters the application's secret on the host, through a stream and never an argument.

        Zenodo's registered applications are confidential clients. The secret goes straight into the
        protected store; it is not echoed, not logged, and replaces nothing while a grant is active."""
        with self.lock:
            raw = stream.readline(16386)
            value = raw.decode("utf-8", "strict") if isinstance(raw, bytes) else raw
            value = value[:-1] if value.endswith("\n") else value
            if not _token(value):
                raise AuthBlock("GRANT_CLIENT_SECRET_REJECTED")
            grant = self._state()
            if grant.get("state") in PENDING | {"GRANTED"}:
                raise AuthBlock("GRANT_ACTIVE_REVOKE_FIRST")
            self._save({"binding": self.binding, "state": "CLIENT_PROVISIONED", "client_secret": value})

    def begin(self):
        """The address the Owner opens. Consent is given at the provider, to the provider's own page."""
        with self.lock:
            if self.pending and self.clock() < self.pending["until"]:
                raise AuthBlock("GRANT_AUTHORIZATION_ALREADY_PENDING")
            grant = self._state()
            if grant.get("state") in PENDING:
                raise AuthBlock("GRANT_PRIOR_EFFECT_UNRESOLVED_NO_RETRY")
            if not _token(grant.get("client_secret")):
                raise AuthBlock("GRANT_CLIENT_SECRET_NOT_PROVISIONED")
            verifier, state = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
            self.pending = {"verifier": verifier, "state": state, "until": self.clock() + 300}
            fields = {"client_id": self.config["client_id"], "redirect_uri": self.config["redirect_uri"],
                      "response_type": "code", "scope": " ".join(self.profile["scopes"]), "state": state,
                      "code_challenge_method": "S256",
                      "code_challenge": b64(hashlib.sha256(verifier.encode()).digest())}
            return {"authorization_url": self.profile["authorization_endpoint"] + "?" + urlencode(fields),
                    "state": state}

    def complete(self, fields):
        """Redeem the provider's code once. Returns status; the token never leaves through this call."""
        with self.lock:
            pending, self.pending = self.pending, None  # consumed before the exchange, also on mismatch
            if (not pending or self.clock() >= pending["until"] or not isinstance(fields, dict)
                    or not hmac.compare_digest(str(fields.get("state", "")), pending["state"])):
                raise AuthBlock("GRANT_STATE_EXPIRED_OR_MISMATCH")
            if (set(fields) - {"code", "state", "error", "error_description"} or "error" in fields
                    or not isinstance(fields.get("code"), str) or not 1 <= len(fields["code"]) <= 4096):
                raise AuthBlock("GRANT_AUTHORIZATION_REJECTED")
            previous = self._state()
            if previous.get("state") in PENDING:
                raise AuthBlock("GRANT_PRIOR_EFFECT_UNRESOLVED_NO_RETRY")
            secret = previous.get("client_secret")
            if not _token(secret):
                raise AuthBlock("GRANT_CLIENT_SECRET_NOT_PROVISIONED")
            # Journal first: a crash or timeout after the provider issued a token must not redeem again.
            self._save({"binding": self.binding, "state": "GRANT_PENDING", "client_secret": secret})
            rejected = {"binding": self.binding, "state": "CLIENT_PROVISIONED", "client_secret": secret}
            try:
                result = self.transport.request(self.profile["token_endpoint"], {
                    "grant_type": "authorization_code", "client_id": self.config["client_id"],
                    "client_secret": secret, "redirect_uri": self.config["redirect_uri"],
                    "code": fields["code"], "code_verifier": pending["verifier"]})
            except AuthBlock as exc:
                if str(exc) == "OIDC_AUTHENTICATION_REJECTED":  # a definite refusal leaves nothing pending
                    self._save(rejected)
                raise
            try:
                grant = self._granted(result, secret)
            except AuthBlock:
                self._save(rejected)
                raise
            self._save(grant)
            return self.status()

    def _granted(self, result, secret):
        if not isinstance(result, dict) or not isinstance(result.get("token_type"), str) or (
                result["token_type"].lower() != "bearer") or not _token(result.get("access_token")):
            raise AuthBlock("GRANT_TOKEN_REJECTED")
        allowed = set(self.profile["scopes"])
        scope = result.get("scope", " ".join(self.profile["scopes"]))
        if not isinstance(scope, str) or set(scope.split()) != allowed:
            # More than asked is an escalation; less cannot publish. Either way it is not this grant.
            raise AuthBlock("GRANT_SCOPE_DIFFERS")
        grant = {"binding": self.binding, "state": "GRANTED", "client_secret": secret,
                 "access_token": result["access_token"], "scope": " ".join(sorted(allowed)),
                 "granted_at": self.clock(), "evidence_class": self.transport.evidence_class}
        if "refresh_token" in result:
            if not _token(result["refresh_token"]):
                raise AuthBlock("GRANT_TOKEN_REJECTED")
            grant["refresh_token"] = result["refresh_token"]
        if "expires_in" in result:
            expires = result["expires_in"]
            if type(expires) not in {int, float} or not 30 <= expires <= 366 * 86400:
                raise AuthBlock("GRANT_TOKEN_LIFETIME_INVALID")
            grant["expires_at"] = self.clock() + expires
        return grant

    def bearer(self):
        """For the admitted native process that performs the granted effect, and for nothing else.

        No HTTP route, log line, status or evidence may carry the return value."""
        with self.lock:
            grant = self._state()
            if grant.get("state") != "GRANTED":
                raise AuthBlock("GRANT_REQUIRED")
            if "expires_at" in grant and self.clock() >= grant["expires_at"] - 30:
                raise AuthBlock("GRANT_EXPIRED_REAUTHORIZATION_REQUIRED")
            return grant["access_token"]

    def run(self, argv, *, variable, environment, runner):
        """Run one command of the host with the bearer in its environment, and in nothing else.

        The command line carries no secret, so it may be logged; the child's output is the child's.
        This is how a publisher on the host uses the grant without any cognition reading it."""
        if (not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(a, str) and a for a in argv)
                or not isinstance(variable, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{2,63}", variable)):
            raise AuthBlock("GRANT_COMMAND_INVALID")
        bearer = self.bearer()
        if any(bearer in a for a in argv):
            raise AuthBlock("GRANT_COMMAND_INVALID")
        return runner(list(argv), env={**environment, variable: bearer})

    def forget(self):
        """Drop the token locally. Revoking it at the provider is the Owner's act and is not claimed."""
        with self.lock:
            grant = self._state()
            if grant.get("state") in PENDING:
                raise AuthBlock("GRANT_PRIOR_EFFECT_UNRESOLVED_NO_RETRY")
            self.pending = None
            secret = grant.get("client_secret")
            self._save({"binding": self.binding, "state": "CLIENT_PROVISIONED", "client_secret": secret}
                       if _token(secret) else {"binding": self.binding, "state": "NOT_PROVISIONED"})
            return {"local_forget": True, "remote_revocation": "OWNER_ACT_AT_PROVIDER_NOT_PERFORMED"}

    def sensitive_values(self):
        grant = self._state()
        values = [grant[key] for key in SECRET_KEYS if isinstance(grant.get(key), str) and grant[key]]
        if self.pending:
            values += [self.pending["verifier"], self.pending["state"]]
        return values

    def status(self):
        with self.lock:
            grant = self._state()
            return {"schema": "qikvrt_delegated_grant_status_v1",
                    "state": grant.get("state", "NOT_PROVISIONED"),
                    "provider_profile": self.config["provider_profile"],
                    "scope": grant.get("scope"), "expires_at": grant.get("expires_at"),
                    "refreshable": "refresh_token" in grant,
                    "credential_store": self.store.evidence_class,
                    "credential_reference": self.store.profile,
                    "evidence_class": grant.get("evidence_class"),
                    "provider_endpoints": self.profile["live_observation"],
                    "agent_handled_credential": False, "effect_ack_done": False}


class ProviderKeyGrant:
    """A static-key provider under the same discipline as the OAuth grant: no credential is handled here.

    There is no consent exchange to perform. The key is created by the Owner at the provider and lives in
    the host's protected store or in the CI secret the provider's own tool already reads. This adapter never
    stores, returns, logs or journals the key. Like `DelegatedGrant.run`, it hands the key to one host
    command through its environment, under the variable the provider's tool reads, and nowhere else. The
    provider's assigned privileges are not narrowed here; the tool and the workflow bound the operation."""

    def __init__(self, profile_name):
        profile = API_KEY_PROFILES.get(profile_name) if isinstance(profile_name, str) else None
        if profile is None:
            raise AuthBlock("GRANT_PROVIDER_PROFILE_UNSUPPORTED")
        self.profile_name, self.profile = profile_name, profile

    def run(self, argv, *, environment, runner, key_provider):
        """Run one host command with the provider key in its environment, under the profile's variable.

        `key_provider` is a callable of the host returning the key at call time (the CI secret, the OS
        store); the key is shape-checked, never placed on the command line, and never kept."""
        variable = self.profile["key_env"]
        if (not isinstance(argv, (list, tuple)) or not argv
                or not all(isinstance(a, str) and a for a in argv) or not callable(key_provider)
                or not re.fullmatch(r"[A-Z][A-Z0-9_]{2,63}", variable)):
            raise AuthBlock("GRANT_COMMAND_INVALID")
        key = key_provider()
        if not _api_key(key):
            raise AuthBlock("GRANT_PROVIDER_KEY_REQUIRED")
        if any(key in a for a in argv):
            raise AuthBlock("GRANT_COMMAND_INVALID")
        return runner(list(argv), env={**environment, variable: key})

    def sensitive_values(self):
        return []  # the key is never held by this adapter

    def status(self):
        return {"schema": "qikvrt_delegated_grant_status_v1", "method": API_KEY_METHOD,
                "state": "PROVIDER_KEY_EXTERNAL", "provider_profile": self.profile_name,
                "provider": self.profile["provider"], "key_variable": self.profile["key_env"],
                "api_base": self.profile["api_base"], "auth_header": self.profile["auth_header"],
                "operations": list(self.profile["operations"]),
                "privilege_scope": self.profile["privilege_scope"],
                "provider_endpoints": self.profile["live_observation"], "key_held_here": False,
                "agent_handled_credential": False, "effect_ack_done": False}
