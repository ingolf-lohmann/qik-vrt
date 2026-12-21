# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT reconciled completion core (HEAD 29d7a712 integration).

Folds the three primitives the base completion core lacked — found in the
spec-vs-source qualification — into one acceptance standard, removing the
competing-cores duplication:

  * Pi: policy digest now carries policy_sha256 (not only policy_id);
  * tau de-collision: the CEI acceptance threshold (a number) is P.cei_threshold;
    the validity TIME window is P.validity_window = {from, until} — distinct fields;
  * time-scoped revocation: revoked_verifiers maps verifier_id -> effective_from, so
    HistoricallyValid (valid at signing time) =/=> CurrentlyApplicable (valid at now).

Kept from the prior hardened core: cryptographic non-circularity (Ed25519),
quorum-gated verifier registration (the writer cannot self-register a puppet
verifier), evidence binding to B=(W,E,G,H,T,R,P) and epoch/generation fencing,
and acceptance RE-DERIVED from the certificate (never a trusted boolean).

Recursive self-application: self_certify() runs this very acceptance standard on
the work-unit of its own reconciliation and mints a certificate that
verify_completion re-derives. The standard must pass its own bar."""
from __future__ import annotations
import copy, json, hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey, Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature

DIMENSIONS = ("causality", "epistemic_integrity", "continuity", "self_correction",
              "effect_quality", "substitutability", "safety", "human_benefit")
INDEPENDENT = ("effect_quality", "substitutability", "human_benefit")
CONJUNCTS = ("root_cause_eliminated", "all_obligations_fulfilled", "intrinsic_continuation_verified",
             "safety_verified", "integrity_verified", "eap_verified", "emp_verified")

class CompletionError(ValueError): pass

def _canon(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()

def evidence_root(cei_dimensions: dict) -> str:
    stripped = {d: ({k: v for k, v in cell.items() if k != "sig"} if isinstance(cell, dict) else cell)
                for d, cell in cei_dimensions.items()}
    return hashlib.sha256(_canon(stripped)).hexdigest()

def b_tuple(state: dict, request: dict) -> dict:
    """B = (W, E, G, H, T, R, P). P (=Pi) now = cei_threshold + policy_id + policy_sha256
    + validity_window. tau-collision removed: threshold and time-window are separate."""
    return {
        "W": request["work_unit"],
        "E": state["epoch"],
        "G": state.get("generation", 0),
        "H": request["source_head"],
        "T": request["source_tree"],
        "R": evidence_root(request["evidence"]["cei_dimensions"]),
        "P": {"cei_threshold": request["threshold"],
              "policy_id": request.get("policy_id"),
              "policy_sha256": request.get("policy_sha256"),
              "validity_window": request.get("validity_window")},
    }

def _verify_sig(pubkey_hex: str, message: bytes, sig_hex: str) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex)).verify(bytes.fromhex(sig_hex), message)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False

def register_verifier(state: dict, verifier_id: str, pubkey_hex: str, quorum_cert: dict, quorum_fn) -> dict:
    """Quorum-authorized registration. The writer alone CANNOT register a verifier."""
    quorum_fn(state, quorum_cert.get("voters"))
    voters = set(quorum_cert.get("voters", []))
    if state["authority"] in voters and len(voters - {state["authority"]}) < 1:
        raise CompletionError("WRITER_CANNOT_SELF_REGISTER_VERIFIER")
    if verifier_id == state["authority"]:
        raise CompletionError("VERIFIER_MUST_DIFFER_FROM_AUTHORITY")
    state.setdefault("verifiers", {})[verifier_id] = pubkey_hex
    return state

def _in_unit_interval(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0.0 <= value <= 1.0

def _derive(state: dict, epoch, generation, B: dict, conjuncts: dict, dims: dict, now) -> tuple:
    """Single derivation used for minting AND for verification: (cei, reasons).
    With now=None only the time-dependent checks (window, revocation, future
    signatures) are skipped; every other gate always applies."""
    reasons = []; P = B["P"]
    if not P.get("policy_sha256"):
        reasons.append("POLICY_SHA256_MISSING")                       # (Pi)
    vw = P.get("validity_window") or {}
    if "from" not in vw or "until" not in vw:
        reasons.append("VALIDITY_WINDOW_INCOMPLETE")                  # (tau)
    elif now is not None and not (vw["from"] <= now <= vw["until"]):
        reasons.append("OUTSIDE_VALIDITY_WINDOW")
    if not _in_unit_interval(P.get("cei_threshold")):
        reasons.append("THRESHOLD_INVALID")
    if B["E"] != epoch or B["G"] != generation:
        reasons.append("BINDING_STALE")
    if B["R"] != evidence_root(dims):
        reasons.append("EVIDENCE_ROOT_MISMATCH")
    for c in CONJUNCTS:
        if conjuncts.get(c) is not True:
            reasons.append("CONJUNCT_FALSE:" + c)
    prod = 1.0; complete = True
    for d in DIMENSIONS:
        reason = _dimension_defect(state, epoch, generation, B, d, dims.get(d), now)
        if reason:
            reasons.append(reason + ":" + d); complete = False
        else:
            prod *= float(dims[d]["value"])
    cei = prod ** (1.0 / len(DIMENSIONS)) if complete else None
    if cei is not None and _in_unit_interval(P.get("cei_threshold")) and cei < P["cei_threshold"]:
        reasons.append("CEI_BELOW_THRESHOLD")
    return cei, reasons

def _dimension_defect(state: dict, epoch, generation, B: dict, d: str, cell, now):
    """Return the first defect of one CEI dimension, or None."""
    if not isinstance(cell, dict) or cell.get("value") is None:
        return "UNMEASURED"
    if cell.get("bound_epoch") != epoch or cell.get("bound_generation") != generation:
        return "STALE_OR_UNBOUND"
    if not _in_unit_interval(cell["value"]):
        return "OUT_OF_RANGE"
    if d not in INDEPENDENT:
        return None
    vid = cell.get("verifier"); pub = state.get("verifiers", {}).get(vid)
    if vid is None or vid == state["authority"] or pub is None:
        return "CIRCULAR_OR_UNREGISTERED"
    if "signed_at" not in cell:
        return "SIGNED_AT_MISSING"
    if now is not None:
        if cell["signed_at"] > now:
            return "SIGNED_IN_FUTURE"
        eff = state.get("revoked_verifiers", {}).get(vid)
        if eff is not None and now >= eff:                            # time-scoped (current)
            return "VERIFIER_REVOKED"
    # signed_at is covered by the signature through B["R"] = evidence_root(dims)
    if not _verify_sig(pub, _canon({"dim": d, "value": cell["value"], "B": B}), cell.get("sig", "")):
        return "BAD_SIGNATURE"
    return None

def _certificate_digest(cert: dict) -> str:
    return hashlib.sha256(_canon(cert)).hexdigest()

def _certificate_holds(state: dict, cert, now) -> bool:
    """Re-derive acceptance from the certificate's own evidence. Malformed -> False."""
    try:
        cei, reasons = _derive(state, cert["epoch"], cert["generation"], cert["B"],
                               cert["evidence"]["conjuncts"], cert["evidence"]["cei_dimensions"], now)
        return not reasons and cert["cei"] == cei and cert["work_unit"] == cert["B"]["W"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return False

def manifest_completion(state: dict, request: dict) -> tuple:
    """Mint a completion certificate iff all gates pass (atomic+fenced caller).
    The certificate carries the full evidence so that acceptance can be re-derived.
    No mutation on failure."""
    B = b_tuple(state, request); ev = request["evidence"]
    epoch, generation, now = state["epoch"], state.get("generation", 0), request.get("now")
    cei, reasons = _derive(state, epoch, generation, B, ev, ev["cei_dimensions"], now)
    if now is None:
        reasons.append("OUTSIDE_VALIDITY_WINDOW")
    if reasons:
        return state, {"done": False, "cei": cei, "reasons": reasons}
    cert = copy.deepcopy({
        "B": B, "cei": cei, "epoch": epoch, "generation": generation,
        "work_unit": request["work_unit"],
        "evidence": {"conjuncts": {c: ev[c] for c in CONJUNCTS},
                     "cei_dimensions": ev["cei_dimensions"]}})
    state["completion_certificate"] = cert
    state.setdefault("completed_work_units", {})[request["work_unit"]] = {
        "epoch": epoch, "generation": generation,
        "accepted_at": now, "certificate_sha256": _certificate_digest(cert)}
    return state, {"done": True, "cei": cei, "reasons": []}

def is_historically_completed(state: dict, work_unit: str) -> bool:
    return work_unit in state.get("completed_work_units", {})

def is_historically_valid(state: dict) -> bool:
    """Was this exact certificate valid WHEN IT WAS ACCEPTED, ignoring later revocation?
    The reference time is the recorded acceptance in completed_work_units, not the
    signer's own signed_at: the holder of a revoked key can sign any earlier time.
    HistoricallyValid=True with CurrentlyApplicable=False is the intended split."""
    cert = state.get("completion_certificate")
    try:
        record = state.get("completed_work_units", {}).get(cert["work_unit"])
        if record is None or record["certificate_sha256"] != _certificate_digest(cert):
            return False
        accepted_at = record["accepted_at"]
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    return accepted_at is not None and _certificate_holds(state, cert, accepted_at)

def verify_completion(state: dict, work_unit: str | None = None, now=None) -> bool:
    """Acceptance RE-DERIVED from the certificate: evidence root, every conjunct, every
    CEI dimension, all independent signatures and the CEI itself. With now given, also
    enforces current applicability (validity window, revocation as of now)."""
    cert = state.get("completion_certificate")
    if not isinstance(cert, dict):
        return False
    if cert.get("epoch") != state["epoch"] or cert.get("generation") != state.get("generation", 0):
        return False
    if work_unit is not None and cert.get("work_unit") != work_unit:
        return False
    return _certificate_holds(state, cert, now)

def self_certify(*, now, verifier_id, verifier_pub, verifier_priv, quorum_fn, work_unit,
                 authority="W", epoch="epoch-self", generation=0):
    """Recursive self-application: run the acceptance standard on the work-unit of this
    reconciliation itself. Returns (state, outcome, certificate)."""
    state = {"authority": authority, "epoch": epoch, "generation": generation,
             "verifiers": {}, "revoked_verifiers": {}, "completed_work_units": {}}
    register_verifier(state, verifier_id, verifier_pub, {"voters": ["Q1", "Q2"]}, quorum_fn)
    request = {"work_unit": work_unit, "source_head": "self", "source_tree": "self",
               "threshold": 0.5, "policy_id": "SELF", "policy_sha256": "e" * 64,
               "validity_window": {"from": 0, "until": 10 ** 9}, "now": now,
               "evidence": {c: True for c in CONJUNCTS}}
    dims = {}
    for d in DIMENSIONS:
        cell = {"value": 0.99, "bound_epoch": epoch, "bound_generation": generation}
        if d in INDEPENDENT:
            cell.update({"verifier": verifier_id, "signed_at": now})
        dims[d] = cell
    request["evidence"]["cei_dimensions"] = dims
    B = b_tuple(state, request)
    for d in INDEPENDENT:
        msg = _canon({"dim": d, "value": dims[d]["value"], "B": B})
        dims[d]["sig"] = verifier_priv.sign(msg).hex()
    state, out = manifest_completion(state, request)
    return state, out, state.get("completion_certificate")
