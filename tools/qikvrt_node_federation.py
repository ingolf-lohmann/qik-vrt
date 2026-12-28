# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Autonomous node federation, distinct from OIDC id_token verification.

OIDC id_token verification (src/qikvrt_personal_auth.py) checks who a human signed in as.
Node federation here answers a different function: the node authenticates as *itself* to a
token endpoint with its *own* client credential (OAuth client_credentials, private_key_jwt
or an authorized refresh_token) and renews automatically when the token nears expiry --
without a human in the loop, and without ever replaying a human session or token.

An initial interactive authorization may be required once (human). It does not follow that
every later authentication needs a human: that is exactly what this module removes.
"""
from __future__ import annotations

import time
from typing import Any, Callable, Mapping, Protocol

# Grant methods a provider may support for machine/node authentication.
NODE_GRANTS = ("client_credentials", "private_key_jwt", "refresh_token", "urn:ietf:params:oauth:grant-type:token-exchange")


class FederationError(RuntimeError):
    """Fail closed: any malformed or non-authenticated token response is refused."""


class TokenTransport(Protocol):
    def token(self, endpoint: str, fields: Mapping[str, str]) -> Mapping[str, Any]: ...


def provider_capabilities(discovery: Mapping[str, Any]) -> dict[str, Any]:
    """SSO-05: from an OIDC discovery document, report which node-federation methods the
    provider actually advertises. Determines capability; does not assume it."""
    if not isinstance(discovery, Mapping):
        raise FederationError("DISCOVERY_DOCUMENT_INVALID")
    grants = discovery.get("grant_types_supported", [])
    auth_methods = discovery.get("token_endpoint_auth_methods_supported", [])
    if not isinstance(grants, list) or not isinstance(auth_methods, list):
        raise FederationError("DISCOVERY_DOCUMENT_INVALID")
    supported = sorted(set(NODE_GRANTS) & set(grants))
    return {"token_endpoint": discovery.get("token_endpoint"),
            "node_grants_supported": supported,
            "private_key_jwt": "private_key_jwt" in auth_methods,
            "client_secret_methods": sorted(m for m in auth_methods if m.startswith("client_secret")),
            "autonomous_renewal_possible": bool(supported)}


class NodeFederation:
    """Hold and automatically renew a node access token. The credential is the node's own
    (from the sealed 0600 token_file, path B), never a human session."""

    def __init__(self, token_endpoint: str, grant: Mapping[str, str], *,
                 transport: TokenTransport, clock: Callable[[], float] = time.time,
                 skew: float = 30.0) -> None:
        if not (isinstance(token_endpoint, str) and token_endpoint.startswith("https://")):
            raise FederationError("TOKEN_ENDPOINT_MUST_BE_HTTPS")
        if not isinstance(grant, Mapping) or grant.get("grant_type") not in NODE_GRANTS:
            raise FederationError("UNSUPPORTED_NODE_GRANT")
        self.token_endpoint = token_endpoint
        self.grant = dict(grant)
        self.transport = transport
        self.clock = clock
        self.skew = skew
        self._token: str | None = None
        self._expiry: float = 0.0
        self.acquisitions = 0

    def _acquire(self, now: float) -> None:
        fields = dict(self.grant)
        if self.grant["grant_type"] == "refresh_token" and self._token is not None:
            pass  # a provider-issued refresh_token in self.grant is reused as configured
        response = self.transport.token(self.token_endpoint, fields)
        if (not isinstance(response, Mapping)
                or response.get("token_type") not in ("Bearer", "bearer")
                or not isinstance(response.get("access_token"), str)
                or not 32 <= len(response["access_token"]) <= 4096
                or not response["access_token"].isascii()
                or type(response.get("expires_in")) is not int
                or not 0 < response["expires_in"] <= 86400):
            raise FederationError("NODE_TOKEN_RESPONSE_REJECTED")
        self._token = response["access_token"]
        self._expiry = now + response["expires_in"]
        self.acquisitions += 1

    def access_token(self, now: float | None = None) -> str:
        """Return a valid node token, acquiring or renewing autonomously when it is absent
        or within `skew` of expiry. SSO-08: resumption after expiry needs no human."""
        now = self.clock() if now is None else now
        if self._token is None or now >= self._expiry - self.skew:
            self._acquire(now)
        return self._token  # type: ignore[return-value]
