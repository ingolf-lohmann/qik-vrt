# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT EFFECT_ACK hardening layer — enforces the four spec-gap properties
identified in the HEAD 29d7a712 qualification, on top of the base EFFECT_ACK core.

Closes, as executable checks, the gaps between src/qikvrt_effect_ack.py (base)
and the consolidated formal spec:
  (1) predicate evidence-binding   — Verified(A_i) must rest on an evidence entry,
                                      not a producer-set boolean;
  (2) independent verification A7  — each A_i signed by a REGISTERED verifier != producer;
  (3) certificate carries Pi/tau/Sigma (policy digest / validity period / verifier ids);
  (4) time-scoped revocation       — HistoricallyValid =/=> CurrentlyApplicable.

Non-compensable: ANY failing predicate invalidates DONE (conjunction, no averaging).
Reuses Ed25519 (cryptography), consistent with qikvrt_completion_core.py. REUSE_BEFORE_CREATE.
"""
import json, hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# A_i bundle enforced in the core done-path (subset of the consolidated A1..A10
# that is expressible against a single EFFECT_ACK record).
PREDICATES = ("origin", "context", "semantics", "effect", "risk", "responsibility", "policy")

_REQUIRED_CERT_FIELDS = ("H", "B", "G", "R", "T", "F", "pi", "tau", "sigma", "evidence")


def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def predicate_message(predicate: str, cert: dict, at) -> bytes:
    """Canonical message an independent verifier signs to attest predicate A_i at time
    'at'. It binds every certificate field except the evidence itself, so neither
    policy, validity period, verifier set nor signing time can change afterwards."""
    binding = {k: v for k, v in cert.items() if k != "evidence"}
    return _canon({"predicate": predicate, "certificate": binding, "at": at})


def certificate_digest(cert: dict) -> str:
    return hashlib.sha256(_canon(cert)).hexdigest()


class VerifierRegistry:
    """Independent verifiers (Sigma). Revocation is time-scoped: it carries an
    effective_from; whether a revoked key counts as valid is decided against a
    reference time, NOT globally -> HistoricallyValid =/=> CurrentlyApplicable."""
    def __init__(self):
        self._pub = {}       # verifier_id -> raw ed25519 public key hex
        self._revoked = {}   # verifier_id -> effective_from (revocation time)
        self._accepted = {}  # certificate digest -> (first acceptance time, producer_id)

    def register(self, verifier_id: str, pub_hex: str):
        self._pub[verifier_id] = pub_hex

    def register_quorum(self, verifier_id: str, pub_hex: str, *, authority: str, quorum_voters, quorum_fn):
        """Quorum-authorized registration (production path): the writer/authority alone
        CANNOT register an 'independent' verifier. Mirrors completion_core.register_verifier
        so both registries enforce the same anti-puppet guarantee."""
        quorum_fn(quorum_voters)                                  # raises if not a valid quorum
        voters = set(quorum_voters or [])
        if authority in voters and len(voters - {authority}) < 1:
            raise ValueError("WRITER_CANNOT_SELF_REGISTER_VERIFIER")
        if verifier_id == authority:
            raise ValueError("VERIFIER_MUST_DIFFER_FROM_AUTHORITY")
        self._pub[verifier_id] = pub_hex
        return self

    def revoke(self, verifier_id: str, *, effective_from):
        self._revoked[verifier_id] = effective_from

    def record_acceptance(self, cert: dict, *, now, producer_id: str):
        """Verify cert as of now and record its first acceptance. This record, not the
        signer's own 'at', dates a certificate: a revoked key can sign any earlier time.
        'now' must come from the registry operator's clock."""
        verify_effect_done_hardened(cert, registry=self, now=now, producer_id=producer_id)
        self._accepted.setdefault(certificate_digest(cert), (now, producer_id))

    def accepted_at(self, cert: dict):
        return self._accepted.get(certificate_digest(cert), (None, None))[0]

    def is_revoked_at(self, verifier_id: str, at_time) -> bool:
        ef = self._revoked.get(verifier_id)
        return ef is not None and at_time >= ef

    def verify(self, verifier_id: str, message: bytes, sig_hex: str, *, at_time) -> bool:
        if verifier_id not in self._pub:
            return False
        if self.is_revoked_at(verifier_id, at_time):   # time-scoped gate
            return False
        try:
            pk = Ed25519PublicKey.from_public_bytes(bytes.fromhex(self._pub[verifier_id]))
            pk.verify(bytes.fromhex(sig_hex), message)
            return True
        except Exception:
            return False


def _check_structure(cert: dict):
    for f in _REQUIRED_CERT_FIELDS:
        if f not in cert or cert[f] in (None, "", {}, []):
            raise ValueError("MISSING_" + f.upper())      # (3) Pi/tau/Sigma presence
    pi = cert["pi"]
    if not all(k in pi and pi[k] not in (None, "") for k in ("policy_id", "version", "sha256")):
        raise ValueError("POLICY_DIGEST_INCOMPLETE")
    tau = cert["tau"]
    if "from" not in tau or "until" not in tau:
        raise ValueError("VALIDITY_PERIOD_INCOMPLETE")


def verify_effect_done_hardened(cert: dict, *, registry: VerifierRegistry, now, producer_id: str) -> bool:
    """Return True iff cert may ordinarily release as EFFECT_ACK_DONE under the
    hardened rules. Raise ValueError on the FIRST failing conjunct (non-compensable).

    'now' is the reference time for current applicability: a verifier revoked
    with effective_from <= now does not currently support DONE, whenever it signed."""
    _check_structure(cert)

    # (3) tau: current time inside validity period
    t0, t1 = cert["tau"]["from"], cert["tau"]["until"]
    if not (t0 <= now <= t1):
        raise ValueError("OUTSIDE_VALIDITY_PERIOD")

    ev = cert["evidence"]
    for p in PREDICATES:
        # (1) evidence-binding: every A_i needs an evidence entry, not a bare boolean
        if p not in ev or not isinstance(ev[p], dict):
            raise ValueError("PREDICATE_EVIDENCE_ABSENT:" + p)
        entry = ev[p]
        vid = entry.get("verifier")
        if vid is None or "sig" not in entry or "at" not in entry:
            raise ValueError("PREDICATE_EVIDENCE_MALFORMED:" + p)
        # (2) independence A7: verifier must not be the producer
        if vid == producer_id:
            raise ValueError("PRODUCER_SELF_VERIFICATION:" + p)
        if vid not in cert["sigma"]:
            raise ValueError("VERIFIER_NOT_IN_SIGMA:" + p)
        if entry["at"] > now:
            raise ValueError("SIGNED_IN_FUTURE:" + p)
        # (2)+(4) signature by a registered, not-currently-revoked verifier (revocation ref = now)
        msg = predicate_message(p, cert, entry["at"])
        if not registry.verify(vid, msg, entry["sig"], at_time=now):
            raise ValueError("INDEPENDENT_VERIFICATION_FAILED:" + p)
    return True


def is_historically_valid(cert: dict, *, registry: VerifierRegistry) -> bool:
    """Whether this exact certificate was valid WHEN THE REGISTRY ACCEPTED IT, ignoring
    later revocation. Without a recorded acceptance the claim is unproven -> False.
    HistoricallyValid=True with CurrentlyApplicable=False is the intended split."""
    try:
        accepted_at, producer_id = registry._accepted[certificate_digest(cert)]
        return verify_effect_done_hardened(
            cert, registry=registry, now=accepted_at, producer_id=producer_id)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
