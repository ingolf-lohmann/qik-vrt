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
import os, sys, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from qikvrt_crypto_core import canon as _canon, verify_sig as _verify_sig   # shared primitives (dedup)

DIMENSIONS = ("causality", "epistemic_integrity", "continuity", "self_correction",
              "effect_quality", "substitutability", "safety", "human_benefit")
INDEPENDENT = ("effect_quality", "substitutability", "human_benefit")
CONJUNCTS = ("root_cause_eliminated", "all_obligations_fulfilled", "intrinsic_continuation_verified",
             "safety_verified", "integrity_verified", "eap_verified", "emp_verified")

class CompletionError(ValueError): pass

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

def register_asserter(state: dict, asserter_id: str, pubkey_hex: str) -> dict:
    """Attribution registry for claim authorship (the CONJUNCTS). Unlike a verifier this MAY
    be the authority itself \u2014 self-attestation of one's own claims is allowed \u2014 but the key
    MUST be registered, so every asserted claim is traceable to a named, signing origin.
    This is the 'no anonymous prophet' rule: a claim with no registered, signing author is
    not accepted. No quorum is required (attribution, not independence)."""
    state.setdefault("asserters", {})[asserter_id] = pubkey_hex
    return state

def conjunct_message(c: str, B: dict) -> bytes:
    """Canonical message an asserter signs to attribute the boolean claim `c` (bound to B)."""
    return _canon({"conjunct": c, "value": True, "B": B})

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
    conj_store = {}
    for c in CONJUNCTS:
        cell = ev.get(c)
        # (C) each conjunct must be a SIGNED, attributed claim, not a bare boolean
        if not isinstance(cell, dict) or cell.get("value") is not True:
            reasons.append("CONJUNCT_UNSIGNED_OR_FALSE:" + c); continue
        aid = cell.get("asserter"); apub = state.get("asserters", {}).get(aid)
        if aid is None or apub is None:
            reasons.append("CONJUNCT_ASSERTER_UNREGISTERED:" + c); continue   # untraceable claim
        if "sig" not in cell or "at" not in cell:
            reasons.append("CONJUNCT_ATTRIBUTION_MALFORMED:" + c); continue
        eff = state.get("revoked_asserters", {}).get(aid)
        if eff is not None and now is not None and now >= eff:                 # time-scoped (current)
            reasons.append("CONJUNCT_ASSERTER_REVOKED:" + c); continue
        if not _verify_sig(apub, conjunct_message(c, B), cell.get("sig", "")):
            reasons.append("CONJUNCT_BAD_SIGNATURE:" + c); continue
        conj_store[c] = {"asserter": aid, "sig": cell["sig"], "at": cell["at"]}
    dims = ev["cei_dimensions"]; scores = {}; indep_store = {}; attr_store = {}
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
        else:
            # (C, extended) a non-independent dimension is not independently verified, but it must
            # still be a SIGNED claim attributed to a registered asserter (traceable, tamper-evident).
            # No unsigned value survives in the certificate.
            aid = cell.get("asserter"); apub = state.get("asserters", {}).get(aid)
            if aid is None or apub is None:
                reasons.append("DIM_ASSERTER_UNREGISTERED:" + d); scores[d] = None; continue
            if "sig" not in cell or "signed_at" not in cell:
                reasons.append("DIM_ATTRIBUTION_MALFORMED:" + d); scores[d] = None; continue
            eff = state.get("revoked_asserters", {}).get(aid)
            if eff is not None and now is not None and now >= eff:        # time-scoped (current)
                reasons.append("DIM_ASSERTER_REVOKED:" + d); scores[d] = None; continue
            msg = _canon({"dim": d, "value": cell["value"], "B": B})
            if not _verify_sig(apub, msg, cell.get("sig", "")):
                reasons.append("DIM_BAD_SIGNATURE:" + d); scores[d] = None; continue
            attr_store[d] = {"asserter": aid, "value": cell["value"], "sig": cell["sig"], "signed_at": cell["signed_at"]}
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
            "work_unit": request["work_unit"], "independent": indep_store,
            "attributed_dims": attr_store, "conjuncts": conj_store}
    # Stage both results under the caller's fence. Discovery failure must never
    # leave a certificate or a completed work unit behind.
    name, digest = request["work_unit"], certificate_digest(cert)
    completed = dict(state.get("completed_work_units", {}))
    if completed.get(name, {}).get("certificate_sha256") != digest:
        completed[name] = {"epoch": state["epoch"], "generation": state.get("generation", 0),
                           "accepted_at": now, "certificate_sha256": digest}
    candidate = dict(state, completion_certificate=cert, completed_work_units=completed)
    if not verify_completion(candidate, name, now):
        return state, {"done": False, "cei": cei, "reasons": ["CERTIFICATE_RECHECK_FAILED"]}
    scans = dict(state.get("completion_discoveries", {}))
    if digest not in scans:
        scans[digest] = discover_after_certificate(candidate, cert)
    scan = scans[digest]
    if (not isinstance(scan, dict) or scan.get("cause") != digest or scan.get("work_unit") != name
            or scan.get("grants_execution") is not False):
        raise CompletionError("INVALID_COMPLETION_DISCOVERY")
    state.update(completion_certificate=cert, completed_work_units=completed, completion_discoveries=scans)
    return state, {"done": True, "cei": cei, "reasons": [], "discovery": digest}


def discover_after_certificate(state: dict, cert: dict) -> dict:
    """Evaluate the caller's catalog, never a request-supplied authorization.
    Historical completions are causal inputs only. No result grants execution."""
    catalog = state.get("evolution_catalog", {})
    completed = state["completed_work_units"]
    if not isinstance(catalog, dict):
        raise CompletionError("INVALID_EVOLUTION_CATALOG")
    found = {"obligation": [], "possibility": []}
    waiting = {}
    if not all(isinstance(key, str) and key for key in catalog):
        raise CompletionError("INVALID_EVOLUTION_ID")
    for key, rule in sorted(catalog.items()):
        if (not isinstance(rule, dict) or rule.get("kind") not in found
                or not isinstance(rule.get("requires"), list)
                or not all(isinstance(dep, str) for dep in rule["requires"])):
            raise CompletionError("INVALID_EVOLUTION_RULE")
        if key in completed:
            continue
        missing = sorted(set(rule["requires"]) - completed.keys())
        if missing:
            waiting[key] = missing
        else:
            found[rule["kind"]].append(key)
    return {"cause": certificate_digest(cert), "work_unit": cert["work_unit"],
            "catalog_sha256": hashlib.sha256(_canon(catalog)).hexdigest(),
            "completed_sha256": hashlib.sha256(_canon(completed)).hexdigest(),
            "found": found, "waiting": waiting, "grants_execution": False}

def certificate_digest(cert: dict) -> str:
    return hashlib.sha256(_canon(cert)).hexdigest()

def _accepted_at(state: dict, cert: dict):
    """The recorded acceptance time of exactly this certificate, or None. This record,
    not a signer's own signed_at, dates a certificate: a revoked key can sign any time."""
    record = state.get("completed_work_units", {}).get(cert["work_unit"])
    if not isinstance(record, dict) or record.get("certificate_sha256") != certificate_digest(cert):
        return None
    return record.get("accepted_at")

def is_historically_completed(state: dict, work_unit: str) -> bool:
    return work_unit in state.get("completed_work_units", {})

def _signatures_historically_valid(state: dict) -> bool:
    """Were the certificate's independent attestations valid AT THEIR SIGNING TIME,
    ignoring later revocation? HistoricallyValid=True with CurrentlyApplicable=False
    (verify_completion with a later now) is the intended representable split."""
    cert = state.get("completion_certificate")
    if not isinstance(cert, dict):
        return False
    accepted = _accepted_at(state, cert)
    if accepted is None:
        return False
    B = cert.get("B", {})
    for d, cell in cert.get("independent", {}).items():
        vid = cell["verifier"]; pub = state.get("verifiers", {}).get(vid)
        if pub is None:
            return False
        eff = state.get("revoked_verifiers", {}).get(vid)
        if cell["signed_at"] > accepted or (eff is not None and accepted >= eff):   # already revoked when signed
            return False
        msg = _canon({"dim": d, "value": cell["value"], "B": B})
        if not _verify_sig(pub, msg, cell["sig"]):
            return False
    for c, cell in cert.get("conjuncts", {}).items():
        aid = cell["asserter"]; apub = state.get("asserters", {}).get(aid)
        if apub is None:
            return False
        eff = state.get("revoked_asserters", {}).get(aid)
        if cell["at"] > accepted or (eff is not None and accepted >= eff):        # asserter already revoked when signed
            return False
        if not _verify_sig(apub, conjunct_message(c, B), cell["sig"]):
            return False
    for d, cell in cert.get("attributed_dims", {}).items():
        aid = cell["asserter"]; apub = state.get("asserters", {}).get(aid)
        if apub is None:
            return False
        eff = state.get("revoked_asserters", {}).get(aid)
        if cell["signed_at"] > accepted or (eff is not None and accepted >= eff):
            return False
        if not _verify_sig(apub, _canon({"dim": d, "value": cell["value"], "B": B}), cell["sig"]):
            return False
    return True

def _signatures_currently_valid(state: dict, work_unit: str | None = None, now=None) -> bool:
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
    for c, cell in cert.get("conjuncts", {}).items():
        aid = cell["asserter"]; apub = state.get("asserters", {}).get(aid)
        if apub is None:
            return False
        if not _verify_sig(apub, conjunct_message(c, B), cell["sig"]):
            return False
        if now is not None:
            eff = state.get("revoked_asserters", {}).get(aid)
            if eff is not None and now >= eff:
                return False
    for d, cell in cert.get("attributed_dims", {}).items():
        aid = cell["asserter"]; apub = state.get("asserters", {}).get(aid)
        if apub is None:
            return False
        if not _verify_sig(apub, _canon({"dim": d, "value": cell["value"], "B": B}), cell["sig"]):
            return False
        if now is not None:
            eff = state.get("revoked_asserters", {}).get(aid)
            if eff is not None and now >= eff:
                return False
    return True

def _certificate_complete(cert) -> bool:
    """Every required attestation is present exactly once and the CEI re-derives from the
    signed values; a certificate cannot pass by omitting parts or by re-scoring."""
    independent, conjuncts, attributed = cert["independent"], cert["conjuncts"], cert["attributed_dims"]
    if (set(independent) != set(INDEPENDENT) or set(conjuncts) != set(CONJUNCTS)
            or set(attributed) != set(DIMENSIONS) - set(INDEPENDENT)):
        return False
    prod = 1.0
    for d in DIMENSIONS:
        value = (independent if d in INDEPENDENT else attributed)[d]["value"]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not 0.0 <= value <= 1.0:
            return False
        prod *= float(value)
    cei = prod ** (1.0 / len(DIMENSIONS))
    threshold = cert["B"]["P"]["cei_threshold"]
    if not isinstance(threshold, (int, float)) or isinstance(threshold, bool) or not 0.0 <= threshold <= 1.0:
        return False
    return cert["cei"] == cei and cei >= threshold

def _checked(check, state, *args, **kwargs) -> bool:
    cert = state.get("completion_certificate")
    try:
        return isinstance(cert, dict) and _certificate_complete(cert) and check(state, *args, **kwargs)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False

def is_historically_valid(state: dict) -> bool:
    """Were all required attestations of a complete certificate valid when signed,
    ignoring later revocation? HistoricallyValid=True with CurrentlyApplicable=False
    (verify_completion with a later now) is the intended representable split."""
    return _checked(_signatures_historically_valid, state)

def verify_completion(state: dict, work_unit: str | None = None, now=None) -> bool:
    """Acceptance re-derived from a complete certificate: all required attestations, their
    signatures, the CEI and its threshold. With now given, also current applicability."""
    return _checked(_signatures_currently_valid, state, work_unit, now)

def self_certify(*, now, verifier_id, verifier_pub, verifier_priv, quorum_fn, work_unit,
                 authority="W", epoch="epoch-self", generation=0):
    """Recursive self-application: run the acceptance standard on the work-unit of this
    reconciliation itself. Returns (state, outcome, certificate)."""
    from cryptography.hazmat.primitives import serialization as _ser
    state = {"authority": authority, "epoch": epoch, "generation": generation,
             "verifiers": {}, "asserters": {}, "revoked_verifiers": {}, "revoked_asserters": {},
             "completed_work_units": {}}
    register_verifier(state, verifier_id, verifier_pub, {"voters": ["Q1", "Q2"]}, quorum_fn)
    # the authority self-attests its own conjunct claims, but with a registered (traceable) key
    asserter_sk = Ed25519PrivateKey.generate()
    asserter_pub = asserter_sk.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw).hex()
    register_asserter(state, authority, asserter_pub)
    request = {"work_unit": work_unit, "source_head": "self", "source_tree": "self",
               "threshold": 0.5, "policy_id": "SELF", "policy_sha256": "e" * 64,
               "validity_window": {"from": 0, "until": 10 ** 9}, "now": now,
               "evidence": {c: {"value": True, "asserter": authority, "at": now} for c in CONJUNCTS}}
    dims = {}
    for d in DIMENSIONS:
        cell = {"value": 0.99, "bound_epoch": epoch, "bound_generation": generation}
        if d in INDEPENDENT:
            cell.update({"verifier": verifier_id, "signed_at": now})
        else:
            cell.update({"asserter": authority, "signed_at": now})   # traceable self-attestation
        dims[d] = cell
    request["evidence"]["cei_dimensions"] = dims
    B = b_tuple(state, request)
    for d in [x for x in DIMENSIONS if x not in INDEPENDENT]:
        dims[d]["sig"] = asserter_sk.sign(_canon({"dim": d, "value": dims[d]["value"], "B": B})).hex()
    for d in INDEPENDENT:
        msg = _canon({"dim": d, "value": dims[d]["value"], "B": B})
        dims[d]["sig"] = verifier_priv.sign(msg).hex()
    for c in CONJUNCTS:
        request["evidence"][c]["sig"] = asserter_sk.sign(conjunct_message(c, B)).hex()
    state, out = manifest_completion(state, request)
    return state, out, state.get("completion_certificate")
