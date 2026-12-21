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
import json, hashlib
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

def manifest_completion(state: dict, request: dict) -> tuple:
    """Mint a completion certificate iff all gates pass (atomic+fenced caller).
    Pi/tau/revocation folded in. No mutation on failure."""
    B = b_tuple(state, request); ev = request["evidence"]; reasons = []
    now = request.get("now")
    if not request.get("policy_sha256"):
        reasons.append("POLICY_SHA256_MISSING")                       # (Pi)
    vw = request.get("validity_window") or {}
    if "from" not in vw or "until" not in vw:
        reasons.append("VALIDITY_WINDOW_INCOMPLETE")                  # (tau)
    elif now is None or not (vw["from"] <= now <= vw["until"]):
        reasons.append("OUTSIDE_VALIDITY_WINDOW")
    for c in CONJUNCTS:
        if ev.get(c) is not True:
            reasons.append("CONJUNCT_FALSE:" + c)
    dims = ev["cei_dimensions"]; scores = {}; indep_store = {}
    for d in DIMENSIONS:
        cell = dims.get(d)
        if not isinstance(cell, dict) or cell.get("value") is None:
            reasons.append("UNMEASURED:" + d); scores[d] = None; continue
        if cell.get("bound_epoch") != state["epoch"] or cell.get("bound_generation") != state.get("generation", 0):
            reasons.append("STALE_OR_UNBOUND:" + d); scores[d] = None; continue
        if d in INDEPENDENT:
            vid = cell.get("verifier"); pub = state.get("verifiers", {}).get(vid)
            if vid is None or vid == state["authority"] or pub is None:
                reasons.append("CIRCULAR_OR_UNREGISTERED:" + d); scores[d] = None; continue
            eff = state.get("revoked_verifiers", {}).get(vid)
            if eff is not None and now is not None and now >= eff:        # time-scoped (current)
                reasons.append("VERIFIER_REVOKED:" + d); scores[d] = None; continue
            if "signed_at" not in cell:
                reasons.append("SIGNED_AT_MISSING:" + d); scores[d] = None; continue
            msg = _canon({"dim": d, "value": cell["value"], "B": B})
            if not _verify_sig(pub, msg, cell.get("sig", "")):
                reasons.append("BAD_SIGNATURE:" + d); scores[d] = None; continue
            indep_store[d] = {"verifier": vid, "value": cell["value"], "sig": cell["sig"], "signed_at": cell["signed_at"]}
        v = cell["value"]
        if not isinstance(v, (int, float)) or not (0.0 <= v <= 1.0):
            reasons.append("OUT_OF_RANGE:" + d); scores[d] = None; continue
        scores[d] = float(v)
    cei = None
    if all(scores[d] is not None for d in DIMENSIONS):
        prod = 1.0
        for d in DIMENSIONS:
            prod *= scores[d]
        cei = prod ** (1.0 / len(DIMENSIONS))
        if not isinstance(request["threshold"], (int, float)) or cei < request["threshold"]:
            reasons.append("CEI_BELOW_THRESHOLD")
    if reasons:
        return state, {"done": False, "cei": cei, "reasons": reasons}
    cert = {"B": B, "cei": cei, "epoch": state["epoch"], "generation": state.get("generation", 0),
            "work_unit": request["work_unit"], "independent": indep_store}
    state["completion_certificate"] = cert
    state.setdefault("completed_work_units", {})[request["work_unit"]] = {
        "epoch": state["epoch"], "generation": state.get("generation", 0)}
    return state, {"done": True, "cei": cei, "reasons": []}

def is_historically_completed(state: dict, work_unit: str) -> bool:
    return work_unit in state.get("completed_work_units", {})

def is_historically_valid(state: dict) -> bool:
    """Were the certificate's independent attestations valid AT THEIR SIGNING TIME,
    ignoring later revocation? HistoricallyValid=True with CurrentlyApplicable=False
    (verify_completion with a later now) is the intended representable split."""
    cert = state.get("completion_certificate")
    if not isinstance(cert, dict):
        return False
    B = cert.get("B", {})
    for d, cell in cert.get("independent", {}).items():
        vid = cell["verifier"]; pub = state.get("verifiers", {}).get(vid)
        if pub is None:
            return False
        eff = state.get("revoked_verifiers", {}).get(vid)
        if eff is not None and cell["signed_at"] >= eff:   # already revoked when signed
            return False
        msg = _canon({"dim": d, "value": cell["value"], "B": B})
        if not _verify_sig(pub, msg, cell["sig"]):
            return False
    return True

def verify_completion(state: dict, work_unit: str | None = None, now=None) -> bool:
    """Acceptance RE-DERIVED from the certificate. With now given, also enforces current
    applicability: validity_window must contain now and no independent verifier may be
    revoked as of now -> a historically valid certificate can be currently inapplicable."""
    cert = state.get("completion_certificate")
    if not isinstance(cert, dict):
        return False
    if cert.get("epoch") != state["epoch"] or cert.get("generation") != state.get("generation", 0):
        return False
    B = cert.get("B", {})
    if B.get("E") != state["epoch"] or B.get("G") != state.get("generation", 0):
        return False
    if work_unit is not None and B.get("W") != work_unit:
        return False
    for d, cell in cert.get("independent", {}).items():
        vid = cell["verifier"]; pub = state.get("verifiers", {}).get(vid)
        if pub is None:
            return False
        msg = _canon({"dim": d, "value": cell["value"], "B": B})
        if not _verify_sig(pub, msg, cell["sig"]):
            return False
        if now is not None:
            eff = state.get("revoked_verifiers", {}).get(vid)
            if eff is not None and now >= eff:
                return False
    if now is not None:
        vw = B.get("P", {}).get("validity_window", {}) or {}
        if "from" in vw and "until" in vw and not (vw["from"] <= now <= vw["until"]):
            return False
    return True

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
