"""Shared QIK-VRT cryptographic primitives.

Single source of the canonical-serialization and Ed25519 signature-verification
routines used by BOTH the EFFECT_ACK hardening layer and the completion core, so
the duplicated _canon / signature-check code no longer lives in two places. The two
acceptance MODELS stay separate (they bind different objects); only their shared
primitives are unified here."""
from __future__ import annotations
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature


def canon(obj) -> bytes:
    """Deterministic canonical JSON bytes: sorted keys, no insignificant whitespace.
    The one serialization both cores sign and hash over."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_sig(pubkey_hex: str, message: bytes, sig_hex: str) -> bool:
    """True iff `sig_hex` is a valid Ed25519 signature by `pubkey_hex` over `message`.
    Never raises on malformed input — returns False."""
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex)).verify(bytes.fromhex(sig_hex), message)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False
