# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Autonomous node federation, distinct from OIDC id_token verification.

OIDC id_token verification (src/qikvrt_personal_auth.py) checks who a human signed in as.
Node federation answers a different function: the node authenticates as *itself* to a
provider token endpoint with its *own* OAuth client credential and renews automatically,
without a human in the loop and without ever replaying a human session or token.

Separations enforced here (review findings):
  * OAuth grant type and client-authentication method are different dimensions. A grant
    (client_credentials, refresh_token, token-exchange) is not a client-auth method
    (client_secret_basic/post, private_key_jwt). NODE_GRANTS holds grants only.
  * Refresh-token rotation: a provider-issued new refresh_token is adopted for the next
    renewal, so rotation does not break the next cycle.
  * Provider trust binding: issuer, token_endpoint, client and purpose must agree. The
    node credential is sent ONLY to the token_endpoint of the bound issuer.
  * The mesh terminal's internal HMAC key (owner_rest_grants token_file) is NOT an OAuth
    client credential and is refused here by purpose.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import urlsplit

# OAuth grant types usable by a node without a human. private_key_jwt is NOT here: it is a
# client-authentication method, listed separately.
NODE_GRANTS = ("client_credentials", "refresh_token",
               "urn:ietf:params:oauth:grant-type:token-exchange")
CLIENT_AUTH_METHODS = ("client_secret_basic", "client_secret_post", "private_key_jwt")

# Reserved purpose of the local mesh terminal HMAC key; never an external OAuth credential.
MESH_TERMINAL_PURPOSE = "qikvrt-mesh-terminal-hmac"


class FederationError(RuntimeError):
    """Fail closed: a malformed response, an untrusted endpoint or a misused credential."""


class TokenTransport(Protocol):
    def token(self, endpoint: str, fields: Mapping[str, str]) -> Mapping[str, Any]: ...


def provider_capabilities(discovery: Mapping[str, Any]) -> dict[str, Any]:
    """From an OIDC discovery document, report node-federation grants and client-auth
    methods SEPARATELY, and whether autonomous renewal is possible (needs both)."""
    if not isinstance(discovery, Mapping):
        raise FederationError("DISCOVERY_DOCUMENT_INVALID")
    grants = discovery.get("grant_types_supported", [])
    auth_methods = discovery.get("token_endpoint_auth_methods_supported", [])
    if not isinstance(grants, list) or not isinstance(auth_methods, list):
        raise FederationError("DISCOVERY_DOCUMENT_INVALID")
    node_grants = sorted(set(NODE_GRANTS) & set(grants))
    client_auth = sorted(set(CLIENT_AUTH_METHODS) & set(auth_methods))
    return {"token_endpoint": discovery.get("token_endpoint"),
            "node_grants_supported": node_grants,
            "client_auth_supported": client_auth,
            "private_key_jwt": "private_key_jwt" in auth_methods,
            "autonomous_renewal_possible": bool(node_grants) and bool(client_auth)}


@dataclass(frozen=True)
class TrustBinding:
    """Binds a node credential to one issuer, its token endpoint, one client and a purpose.
    The credential may only ever be sent to this issuer's own token endpoint."""
    issuer: str
    token_endpoint: str
    client_id: str
    purpose: str

    def __post_init__(self) -> None:
        iss, tok = urlsplit(self.issuer), urlsplit(self.token_endpoint)
        if iss.scheme != "https" or tok.scheme != "https" or not iss.netloc or not tok.netloc:
            raise FederationError("TRUST_BINDING_REQUIRES_HTTPS")
        if tok.netloc != iss.netloc:
            # The node credential must not be sent to an endpoint outside the bound issuer.
            raise FederationError("TOKEN_ENDPOINT_NOT_IN_ISSUER_AUTHORITY")
        if not self.client_id or not self.purpose:
            raise FederationError("TRUST_BINDING_INCOMPLETE")
        if self.purpose == MESH_TERMINAL_PURPOSE:
            raise FederationError("MESH_TERMINAL_HMAC_IS_NOT_AN_OAUTH_CREDENTIAL")


@dataclass(frozen=True)
class ClientCredential:
    """The node's OWN OAuth client secret (client_secret_*) or signing key (private_key_jwt).
    Bound to a purpose that must equal the trust binding's purpose."""
    method: str
    purpose: str
    secret: str = ""              # for client_secret_basic / client_secret_post
    signing_key: Any = None       # an RSA private key object for private_key_jwt

    def __post_init__(self) -> None:
        if self.method not in CLIENT_AUTH_METHODS:
            raise FederationError("UNSUPPORTED_CLIENT_AUTH_METHOD")
        if self.purpose == MESH_TERMINAL_PURPOSE:
            raise FederationError("MESH_TERMINAL_HMAC_IS_NOT_AN_OAUTH_CREDENTIAL")


def _b64(raw: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


class NodeFederation:
    def __init__(self, binding: TrustBinding, credential: ClientCredential, *,
                 grant_type: str, transport: TokenTransport, refresh_token: str | None = None,
                 clock: Callable[[], float] = time.time, skew: float = 30.0) -> None:
        if grant_type not in NODE_GRANTS:
            raise FederationError("UNSUPPORTED_NODE_GRANT")
        if credential.purpose != binding.purpose:
            raise FederationError("CREDENTIAL_PURPOSE_NOT_BOUND_TO_ISSUER")
        if grant_type == "refresh_token" and not refresh_token:
            raise FederationError("REFRESH_GRANT_REQUIRES_INITIAL_REFRESH_TOKEN")
        self.binding = binding
        self.credential = credential
        self.grant_type = grant_type
        self.transport = transport
        self.clock = clock
        self.skew = skew
        self._refresh_token = refresh_token
        self._token: str | None = None
        self._expiry: float = 0.0
        self.acquisitions = 0

    def _client_assertion(self, now: float) -> dict[str, str]:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        header = {"alg": "RS256", "typ": "JWT"}
        claims = {"iss": self.binding.client_id, "sub": self.binding.client_id,
                  "aud": self.binding.token_endpoint, "iat": int(now), "exp": int(now) + 300,
                  "jti": _b64(hashlib.sha256(f"{self.binding.client_id}{now}".encode()).digest()[:16])}
        signing_input = _b64(json.dumps(header).encode()) + "." + _b64(json.dumps(claims).encode())
        sig = self.credential.signing_key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
        return {"client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                "client_assertion": signing_input + "." + _b64(sig)}

    def _fields(self, now: float) -> dict[str, str]:
        fields = {"grant_type": self.grant_type, "client_id": self.binding.client_id}
        if self.grant_type == "refresh_token":
            fields["refresh_token"] = self._refresh_token  # type: ignore[assignment]
        if self.credential.method == "private_key_jwt":
            fields.update(self._client_assertion(now))
        else:  # client_secret_post (basic would move it to the Authorization header)
            fields["client_secret"] = self.credential.secret
        return fields

    def _acquire(self, now: float) -> None:
        response = self.transport.token(self.binding.token_endpoint, self._fields(now))
        if (not isinstance(response, Mapping)
                or response.get("token_type") not in ("Bearer", "bearer")
                or not isinstance(response.get("access_token"), str)
                or not 32 <= len(response["access_token"]) <= 4096
                or not response["access_token"].isascii()
                or type(response.get("expires_in")) is not int
                or not 0 < response["expires_in"] <= 86400):
            raise FederationError("NODE_TOKEN_RESPONSE_REJECTED")
        # Refresh-token rotation: adopt a newly issued refresh_token for the next cycle.
        rotated = response.get("refresh_token")
        if rotated is not None:
            if not isinstance(rotated, str) or not 20 <= len(rotated) <= 4096:
                raise FederationError("ROTATED_REFRESH_TOKEN_REJECTED")
            self._refresh_token = rotated
            self.grant_type = "refresh_token"
        self._token = response["access_token"]
        self._expiry = now + response["expires_in"]
        self.acquisitions += 1

    def access_token(self, now: float | None = None) -> str:
        now = self.clock() if now is None else now
        if self._token is None or now >= self._expiry - self.skew:
            self._acquire(now)
        return self._token  # type: ignore[return-value]

    @property
    def refresh_token(self) -> str | None:
        return self._refresh_token
