# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Cryptographic qualification of the OIDC verifier (verify_id_token).

The existing SSO tests mock verify_id_token; this module exercises the real RS256
verification against a self-signed test IdP and proves it fails closed on every tamper.
It provisions NO real credential and signs in no person: the RSA key is generated in
the test, and no owner session or token is read or replayed. This qualifies the SSO
verification core; live provider federation remains a separate, human-gated step.
"""
import hashlib
import unittest
from unittest import mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from src import qikvrt_personal_auth as a

_NOW = 1_780_000_000
_NONCE = "n" * 32
_ACCESS = "SIMULATED_ACCESS_TOKEN"
CONFIG = {"issuer": "https://idp.example.test/", "subject": "node-subject-123",
          "client_id": "qikvrt-node-client", "provider_profile": "oidc_public_v1"}

_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwks():
    numbers = _KEY.public_key().public_numbers()
    to = lambda v: a.b64(v.to_bytes((v.bit_length() + 7) // 8, "big"))
    return {"keys": [{"kid": "k1", "kty": "RSA", "use": "sig", "alg": "RS256",
                      "key_ops": ["verify"], "n": to(numbers.n), "e": to(numbers.e)}]}


def _mint(*, header=None, claims=None, resign=True, break_sig=False):
    h = {"alg": "RS256", "kid": "k1", "typ": "JWT"}
    if header:
        h.update(header)
    at_hash = a.b64(hashlib.sha256(_ACCESS.encode()).digest()[:16])
    c = {"iss": CONFIG["issuer"], "sub": CONFIG["subject"], "aud": CONFIG["client_id"],
         "exp": _NOW + 300, "iat": _NOW, "nonce": _NONCE, "at_hash": at_hash}
    if claims:
        c.update({k: v for k, v in claims.items() if v is not _DROP})
        for k, v in claims.items():
            if v is _DROP:
                c.pop(k, None)
    signing_input = a.b64(a.encoded(h)) + "." + a.b64(a.encoded(c))
    sig = _KEY.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    if break_sig:
        sig = bytes([sig[0] ^ 0x01]) + sig[1:]
    return signing_input + "." + a.b64(sig)


_DROP = object()


class VerifyIdToken(unittest.TestCase):

    def setUp(self):
        # The runtime pins cryptography to exactly 50.0.2; this host has 50.0.1, which
        # performs identical RS256 verification. Neutralise only the version assertion,
        # as the repository's own SSO tests do, so the real verifier runs.
        patcher = mock.patch.object(a, "require_crypto_runtime", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_valid_token_verifies_and_returns_claims(self):
        claims = a.verify_id_token(_mint(), CONFIG, _jwks(), _NONCE, _ACCESS, _NOW)
        self.assertEqual(claims["sub"], CONFIG["subject"])

    def _reject(self, token):
        with self.assertRaises(a.AuthBlock):
            a.verify_id_token(token, CONFIG, _jwks(), _NONCE, _ACCESS, _NOW)

    def test_broken_signature_rejected(self):
        self._reject(_mint(break_sig=True))

    def test_alg_none_rejected(self):
        self._reject(_mint(header={"alg": "none"}))

    def test_unknown_kid_rejected(self):
        self._reject(_mint(header={"kid": "k2"}))

    def test_wrong_issuer_rejected(self):
        self._reject(_mint(claims={"iss": "https://evil.example.test/"}))

    def test_wrong_subject_rejected(self):
        self._reject(_mint(claims={"sub": "someone-else"}))

    def test_wrong_audience_rejected(self):
        self._reject(_mint(claims={"aud": "another-client"}))

    def test_expired_rejected(self):
        self._reject(_mint(claims={"exp": _NOW - 1}))

    def test_future_iat_rejected(self):
        self._reject(_mint(claims={"iat": _NOW + 600}))

    def test_nonce_mismatch_rejected(self):
        self._reject(_mint(claims={"nonce": "m" * 32}))

    def test_at_hash_mismatch_rejected(self):
        self._reject(_mint(claims={"at_hash": a.b64(b"\x00" * 16)}))

    def test_signature_over_tampered_claims_rejected(self):
        # Keep a valid signature over the original body, then swap the body: the
        # signature no longer matches, so verification must fail closed.
        good = _mint()
        head, _, sig = good.split(".")
        forged_body = a.b64(a.encoded({"iss": CONFIG["issuer"], "sub": "attacker",
                                       "aud": CONFIG["client_id"], "exp": _NOW + 300,
                                       "iat": _NOW, "nonce": _NONCE}))
        self._reject(head + "." + forged_body + "." + sig)

    def test_empty_jwks_rejected(self):
        with self.assertRaises(a.AuthBlock):
            a.verify_id_token(_mint(), CONFIG, {"keys": []}, _NONCE, _ACCESS, _NOW)


if __name__ == "__main__":
    unittest.main()
