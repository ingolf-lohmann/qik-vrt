# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Cryptographic qualification of the OIDC verifier (verify_id_token).

The existing SSO tests mock verify_id_token; this module exercises the real RS256
verification against a self-signed test IdP under the PINNED cryptography runtime, with
no neutralisation of require_crypto_runtime (SSO-02), an explicit rejection of a deviating
runtime (SSO-03), and cause isolation per negative case (SSO-04): every negative starts
from a token that verifies and changes exactly one field, so the single change is the
proven cause.

It provisions NO real credential and signs in no person: the RSA key is generated in the
test; no owner session or token is read or replayed. This qualifies the verification core;
live provider federation and autonomous renewal are separate obligations (SSO-05..08).
"""
import hashlib
import unittest
from unittest import mock

import cryptography
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from src import qikvrt_personal_auth as a

_PINNED = "50.0.2"
_NOW = 1_780_000_000
_NONCE = "n" * 32
_ACCESS = "SIMULATED_ACCESS_TOKEN"
CONFIG = {"issuer": "https://idp.example.test/", "subject": "node-subject-123",
          "client_id": "qikvrt-node-client", "provider_profile": "oidc_public_v1"}

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_DROP = object()


def _jwks():
    numbers = _KEY.public_key().public_numbers()
    to = lambda v: a.b64(v.to_bytes((v.bit_length() + 7) // 8, "big"))
    return {"keys": [{"kid": "k1", "kty": "RSA", "use": "sig", "alg": "RS256",
                      "key_ops": ["verify"], "n": to(numbers.n), "e": to(numbers.e)}]}


def _mint(*, header=None, claims=None, break_sig=False):
    h = {"alg": "RS256", "kid": "k1", "typ": "JWT"}
    if header:
        h.update(header)
    at_hash = a.b64(hashlib.sha256(_ACCESS.encode()).digest()[:16])
    c = {"iss": CONFIG["issuer"], "sub": CONFIG["subject"], "aud": CONFIG["client_id"],
         "exp": _NOW + 300, "iat": _NOW, "nonce": _NONCE, "at_hash": at_hash}
    if claims:
        for k, v in claims.items():
            if v is _DROP:
                c.pop(k, None)
            else:
                c[k] = v
    signing_input = a.b64(a.encoded(h)) + "." + a.b64(a.encoded(c))
    sig = _KEY.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    if break_sig:
        sig = bytes([sig[0] ^ 0x01]) + sig[1:]
    return signing_input + "." + a.b64(sig)


@unittest.skipUnless(cryptography.__version__ == _PINNED,
                     f"pinned cryptography {_PINNED} absent (SSO-01); never neutralised")
class VerifyIdTokenPinnedRuntime(unittest.TestCase):
    """SSO-02: runs under the real pinned runtime, require_crypto_runtime NOT patched."""

    def _verify(self, token):
        return a.verify_id_token(token, CONFIG, _jwks(), _NONCE, _ACCESS, _NOW)

    def test_valid_token_verifies_and_returns_claims(self):
        self.assertEqual(self._verify(_mint())["sub"], CONFIG["subject"])

    def _isolated_cause(self, **override):
        # SSO-04: the un-mutated baseline verifies; the single change is the sole cause.
        self.assertEqual(self._verify(_mint())["sub"], CONFIG["subject"])
        with self.assertRaises(a.AuthBlock):
            self._verify(_mint(**override))

    def test_broken_signature(self):
        self._isolated_cause(break_sig=True)

    def test_alg_none(self):
        self._isolated_cause(header={"alg": "none"})

    def test_unknown_kid(self):
        self._isolated_cause(header={"kid": "k2"})

    def test_wrong_issuer(self):
        self._isolated_cause(claims={"iss": "https://evil.example.test/"})

    def test_wrong_subject(self):
        self._isolated_cause(claims={"sub": "someone-else"})

    def test_wrong_audience(self):
        self._isolated_cause(claims={"aud": "another-client"})

    def test_expired(self):
        self._isolated_cause(claims={"exp": _NOW - 1})

    def test_future_iat(self):
        self._isolated_cause(claims={"iat": _NOW + 600})

    def test_nonce_mismatch(self):
        self._isolated_cause(claims={"nonce": "m" * 32})

    def test_at_hash_mismatch(self):
        self._isolated_cause(claims={"at_hash": a.b64(b"\x00" * 16)})

    def test_body_swapped_under_valid_signature(self):
        good = _mint()
        head, _, sig = good.split(".")
        forged = a.b64(a.encoded({"iss": CONFIG["issuer"], "sub": "attacker",
                                  "aud": CONFIG["client_id"], "exp": _NOW + 300,
                                  "iat": _NOW, "nonce": _NONCE}))
        with self.assertRaises(a.AuthBlock):
            self._verify(head + "." + forged + "." + sig)

    def test_empty_jwks(self):
        with self.assertRaises(a.AuthBlock):
            a.verify_id_token(_mint(), CONFIG, {"keys": []}, _NONCE, _ACCESS, _NOW)


class CryptoRuntimePin(unittest.TestCase):
    """SSO-03: a deviating cryptography runtime is explicitly rejected, never neutralised."""

    def test_pinned_runtime_is_accepted(self):
        if cryptography.__version__ != _PINNED:
            self.skipTest(f"pinned {_PINNED} absent")
        self.assertIsNone(a.require_crypto_runtime())

    def test_deviating_runtime_is_rejected(self):
        with mock.patch.object(cryptography, "__version__", "50.0.1"):
            with self.assertRaises(a.AuthBlock):
                a.require_crypto_runtime()


if __name__ == "__main__":
    unittest.main()
