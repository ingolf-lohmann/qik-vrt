# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Autonomous node federation, distinct from OIDC id_token verification and from the local
mesh terminal HMAC grant.

Enforced separations and effect discipline (review findings):
  * OAuth grant type (NODE_GRANTS) != client-authentication method (CLIENT_AUTH_METHODS).
  * Refresh-token rotation is persisted through a durable 0600 store, so a new process
    instance resumes with the latest credential (survives process loss).
  * client_secret_basic is sent as an HTTP Basic Authorization header, not in the body;
    the client_assertion jti is a fresh random nonce (unique under concurrency).
  * Provider binding is authoritative: the token_endpoint comes from the issuer's own
    discovery metadata, and credential origin is verifiable (never the mesh HMAC store).
  * Acquiring a token is NOT the federation effect. Effect DONE requires an independent
    authority readback (EFFECT_ACK_DONE); a local roundtrip is EFFECT_ACK_CONTINUE only.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol
from urllib.parse import urlsplit

NODE_GRANTS = ("client_credentials", "refresh_token",
               "urn:ietf:params:oauth:grant-type:token-exchange")
CLIENT_AUTH_METHODS = ("client_secret_basic", "client_secret_post", "private_key_jwt")
MESH_TERMINAL_PURPOSE = "qikvrt-mesh-terminal-hmac"
FEDERATION_ORIGIN = "federation_secret_store"  # credential provenance; never the mesh store


class FederationError(RuntimeError):
    """Fail closed: malformed response, untrusted endpoint, misused or mis-origined credential."""


class TokenTransport(Protocol):
    def token(self, endpoint: str, fields: Mapping[str, str],
              headers: Mapping[str, str] | None = None) -> Mapping[str, Any]: ...


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def provider_capabilities(discovery: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(discovery, Mapping):
        raise FederationError("DISCOVERY_DOCUMENT_INVALID")
    grants = discovery.get("grant_types_supported", [])
    auth_methods = discovery.get("token_endpoint_auth_methods_supported", [])
    if not isinstance(grants, list) or not isinstance(auth_methods, list):
        raise FederationError("DISCOVERY_DOCUMENT_INVALID")
    return {"token_endpoint": discovery.get("token_endpoint"),
            "node_grants_supported": sorted(set(NODE_GRANTS) & set(grants)),
            "client_auth_supported": sorted(set(CLIENT_AUTH_METHODS) & set(auth_methods)),
            "private_key_jwt": "private_key_jwt" in auth_methods,
            "autonomous_renewal_possible": bool(set(NODE_GRANTS) & set(grants))
                                           and bool(set(CLIENT_AUTH_METHODS) & set(auth_methods))}


class RefreshStore:
    """Durable, owner-only (0600) store for the current refresh token, so a NEW process
    instance resumes with the rotated credential after the original instance is lost."""

    def __init__(self, path: str | os.PathLike) -> None:
        self.path = Path(path)

    def load(self) -> str | None:
        if not self.path.exists():
            return None
        if stat.S_IMODE(self.path.stat().st_mode) != 0o600:
            raise FederationError("REFRESH_STORE_MUST_BE_0600")
        token = self.path.read_text().strip()
        return token or None

    def save(self, token: str) -> None:
        tmp = self.path.with_suffix(self.path.suffix + f".{os.getpid()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, token.encode("ascii"))
        finally:
            os.close(fd)
        os.replace(tmp, self.path)  # atomic, durable adoption of the rotated credential


@dataclass(frozen=True)
class TrustBinding:
    issuer: str
    token_endpoint: str
    client_id: str
    purpose: str

    def __post_init__(self) -> None:
        iss, tok = urlsplit(self.issuer), urlsplit(self.token_endpoint)
        if iss.scheme != "https" or tok.scheme != "https" or not iss.netloc or not tok.netloc:
            raise FederationError("TRUST_BINDING_REQUIRES_HTTPS")
        if tok.netloc != iss.netloc:
            raise FederationError("TOKEN_ENDPOINT_NOT_IN_ISSUER_AUTHORITY")
        if not self.client_id or not self.purpose:
            raise FederationError("TRUST_BINDING_INCOMPLETE")
        if self.purpose == MESH_TERMINAL_PURPOSE:
            raise FederationError("MESH_TERMINAL_HMAC_IS_NOT_AN_OAUTH_CREDENTIAL")

    @classmethod
    def from_discovery(cls, issuer: str, discovery: Mapping[str, Any], client_id: str,
                       purpose: str) -> "TrustBinding":
        """Authoritative binding: the token_endpoint is taken from the issuer's own
        discovery metadata, not asserted by the caller, and the issuer must match."""
        if not isinstance(discovery, Mapping) or discovery.get("issuer") != issuer:
            raise FederationError("DISCOVERY_ISSUER_MISMATCH")
        endpoint = discovery.get("token_endpoint")
        if not isinstance(endpoint, str):
            raise FederationError("DISCOVERY_TOKEN_ENDPOINT_MISSING")
        return cls(issuer=issuer, token_endpoint=endpoint, client_id=client_id, purpose=purpose)


@dataclass(frozen=True)
class ClientCredential:
    method: str
    purpose: str
    origin: str = FEDERATION_ORIGIN
    secret: str = ""
    signing_key: Any = None

    def __post_init__(self) -> None:
        if self.method not in CLIENT_AUTH_METHODS:
            raise FederationError("UNSUPPORTED_CLIENT_AUTH_METHOD")
        if self.purpose == MESH_TERMINAL_PURPOSE:
            raise FederationError("MESH_TERMINAL_HMAC_IS_NOT_AN_OAUTH_CREDENTIAL")
        if self.origin != FEDERATION_ORIGIN:
            # Verifiable provenance: a mesh-store (HMAC) secret cannot be configured here.
            raise FederationError("CREDENTIAL_ORIGIN_NOT_FEDERATION_STORE")


class NodeFederation:
    def __init__(self, binding: TrustBinding, credential: ClientCredential, *,
                 grant_type: str, transport: TokenTransport,
                 refresh_store: RefreshStore | None = None, refresh_token: str | None = None,
                 clock: Callable[[], float] = time.time, skew: float = 30.0) -> None:
        if grant_type not in NODE_GRANTS:
            raise FederationError("UNSUPPORTED_NODE_GRANT")
        if credential.purpose != binding.purpose:
            raise FederationError("CREDENTIAL_PURPOSE_NOT_BOUND_TO_ISSUER")
        self.binding = binding
        self.credential = credential
        self.grant_type = grant_type
        self.transport = transport
        self.refresh_store = refresh_store
        self.clock = clock
        self.skew = skew
        # Reconstruct the rotated refresh token from the durable store after process loss.
        stored = refresh_store.load() if refresh_store is not None else None
        self._refresh_token = stored or refresh_token
        if grant_type == "refresh_token" and not self._refresh_token:
            raise FederationError("REFRESH_GRANT_REQUIRES_INITIAL_REFRESH_TOKEN")
        self._token: str | None = None
        self._expiry: float = 0.0
        self.acquisitions = 0

    def _client_assertion(self, now: float) -> dict[str, str]:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        header = {"alg": "RS256", "typ": "JWT"}
        claims = {"iss": self.binding.client_id, "sub": self.binding.client_id,
                  "aud": self.binding.token_endpoint, "iat": int(now), "exp": int(now) + 300,
                  "jti": secrets.token_urlsafe(24)}  # fresh random nonce, unique under concurrency
        signing_input = _b64(json.dumps(header).encode()) + "." + _b64(json.dumps(claims).encode())
        sig = self.credential.signing_key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
        return {"client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                "client_assertion": signing_input + "." + _b64(sig)}

    def _request(self, now: float) -> tuple[dict[str, str], dict[str, str]]:
        fields = {"grant_type": self.grant_type, "client_id": self.binding.client_id}
        headers: dict[str, str] = {}
        if self.grant_type == "refresh_token":
            fields["refresh_token"] = self._refresh_token  # type: ignore[assignment]
        if self.credential.method == "private_key_jwt":
            fields.update(self._client_assertion(now))
        elif self.credential.method == "client_secret_basic":
            raw = f"{self.binding.client_id}:{self.credential.secret}".encode("ascii")
            headers["Authorization"] = "Basic " + base64.b64encode(raw).decode("ascii")
            fields.pop("client_id", None)  # conveyed in the Basic header, not the body
        else:  # client_secret_post
            fields["client_secret"] = self.credential.secret
        return fields, headers

    def _acquire(self, now: float) -> None:
        fields, headers = self._request(now)
        response = self.transport.token(self.binding.token_endpoint, fields, headers or None)
        if (not isinstance(response, Mapping)
                or response.get("token_type") not in ("Bearer", "bearer")
                or not isinstance(response.get("access_token"), str)
                or not 32 <= len(response["access_token"]) <= 4096
                or not response["access_token"].isascii()
                or type(response.get("expires_in")) is not int
                or not 0 < response["expires_in"] <= 86400):
            raise FederationError("NODE_TOKEN_RESPONSE_REJECTED")
        rotated = response.get("refresh_token")
        if rotated is not None:
            if not isinstance(rotated, str) or not 20 <= len(rotated) <= 4096:
                raise FederationError("ROTATED_REFRESH_TOKEN_REJECTED")
            self._refresh_token = rotated
            self.grant_type = "refresh_token"
            if self.refresh_store is not None:
                self.refresh_store.save(rotated)  # persist rotation durably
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


def effect_is_done(receipt: Mapping[str, Any]) -> bool:
    """Effect DONE only on an independently verified authority effect. Token acquisition or
    a local EFFECT_ACK_CONTINUE roundtrip is NOT done."""
    return (isinstance(receipt, Mapping)
            and receipt.get("EFFECT_ACK_DONE") is True
            and receipt.get("public_readback_verified") is True
            and receipt.get("authority_effect") is True)
