import os, sys, importlib.util, time
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as _s
sys.path.insert(0, os.path.dirname(__file__))
spec=importlib.util.spec_from_file_location("H", os.path.join(os.path.dirname(__file__),"..","src","qikvrt_effect_ack_hardening.py"))
H=importlib.util.module_from_spec(spec); spec.loader.exec_module(H)

res=[]
def check(n,ok,d=""): res.append(ok); print(("PASS" if ok else "FAIL"),n,d)

def mkkey():
    sk=Ed25519PrivateKey.generate()
    pub=sk.public_key().public_bytes(_s.Encoding.Raw,_s.PublicFormat.Raw).hex()
    return sk, pub

def qf(voters):
    if not voters or len(set(voters))<2: raise ValueError("NO_QUORUM")

def reg_quorum(pub, vid="V1"):
    r=H.VerifierRegistry()
    r.register_quorum(vid, pub, authority="PROD", quorum_voters=["X","Y"], quorum_fn=qf)
    return r

B="obj-42"; Hh="sha256:"+"a"*64
def sign_predicates(sk, preds, at, vid="V1"):
    return ("SIGN", sk, preds, at, vid)          # signed by base_cert over the finished certificate
def base_cert(ev, now=100):
    signing = isinstance(ev, tuple) and ev[0] == "SIGN"
    cert={"B":B,"G":{"scope":"full"},"H":Hh,"R":"sha256:"+"b"*64,"T":"trust-root-X",
          "F":{"writer":"W","epoch":1,"generation":0},
          "pi":{"policy_id":"P1","version":"1","sha256":"c"*64},
          "tau":{"from":0,"until":1000},"sigma":[ev[4] if signing else "V1"],"evidence":{} if signing else ev}
    if signing:
        _, sk, preds, at, vid = ev
        cert["evidence"]={p:{"verifier":vid,"at":at,"sig":sk.sign(H.attestation_message(p,cert,at)).hex()} for p in preds}
    return cert

# 1) predicate evidence binding: bare booleans must be REJECTED; signed evidence accepted
try:
    sk,pub=mkkey(); reg=reg_quorum(pub)
    weak=base_cert({"origin":True,"semantics":True,"policy":True})   # producer booleans, no evidence
    rejected=False
    try: H.verify_effect_done_hardened(weak, registry=reg, now=100, producer_id="PROD")
    except ValueError: rejected=True
    strong=base_cert(sign_predicates(sk, H.PREDICATES, at=100))
    ok=H.verify_effect_done_hardened(strong, registry=reg, now=100, producer_id="PROD")
    check("predicate_evidence_binding", rejected and ok is True, "weak_rejected=%s"%rejected)
except Exception as e: import traceback; traceback.print_exc(); check("predicate_evidence_binding",False)

# 2) independent verification: producer-signed evidence REJECTED (producer==verifier)
try:
    sk,pub=mkkey(); reg=reg_quorum(pub)
    ev=sign_predicates(sk, H.PREDICATES, at=100)
    cert=base_cert(ev)
    self_rej=False
    try: H.verify_effect_done_hardened(cert, registry=reg, now=100, producer_id="V1")  # producer IS the verifier
    except ValueError: self_rej=True
    indep_ok=H.verify_effect_done_hardened(cert, registry=reg, now=100, producer_id="PROD")
    check("independent_verification_required", self_rej and indep_ok is True, "self_rejected=%s"%self_rej)
except Exception as e: import traceback; traceback.print_exc(); check("independent_verification_required",False)

# 3) certificate must carry Pi, tau, Sigma
try:
    sk,pub=mkkey(); reg=reg_quorum(pub)
    ev=sign_predicates(sk, H.PREDICATES, at=100)
    missing=base_cert(ev); del missing["pi"]
    rej=False
    try: H.verify_effect_done_hardened(missing, registry=reg, now=100, producer_id="PROD")
    except ValueError as e: rej="MISSING_PI" in str(e) or "PI" in str(e)
    full=base_cert(ev); ok=H.verify_effect_done_hardened(full, registry=reg, now=100, producer_id="PROD")
    check("certificate_carries_pi_tau_sigma", rej and ok is True, "missing_pi_rejected=%s"%rej)
except Exception as e: import traceback; traceback.print_exc(); check("certificate_carries_pi_tau_sigma",False)

# 4) time-scoped revocation: sig before effective_from stays historically valid; at/after is not currently applicable
try:
    sk,pub=mkkey(); reg=reg_quorum(pub)
    ev_hist=sign_predicates(sk, H.PREDICATES, at=100)   # signed and ACCEPTED before revocation
    cert_hist=base_cert(ev_hist)
    reg.record_acceptance(cert_hist, now=100, producer_id="PROD")   # dated by the registry, not by 'at'
    reg.revoke("V1", effective_from=150)
    hist_valid=H.is_historically_valid(cert_hist, registry=reg)                      # True
    cur_rej=False
    try: H.verify_effect_done_hardened(cert_hist, registry=reg, now=200, producer_id="PROD")  # current check after revoke
    except ValueError: cur_rej=True
    ev_new=sign_predicates(sk, H.PREDICATES, at=200)    # signed AFTER revocation
    cert_new=base_cert(ev_new); new_rej=False
    try: H.verify_effect_done_hardened(cert_new, registry=reg, now=200, producer_id="PROD")
    except ValueError: new_rej=True
    check("time_scoped_revocation", hist_valid is True and cur_rej and new_rej,
          "hist_valid=%s cur_rej=%s new_rej=%s"%(hist_valid,cur_rej,new_rej))
except Exception as e: import traceback; traceback.print_exc(); check("time_scoped_revocation",False)

# 5) provenance: a key added via plain register() (NOT quorum-approved) cannot back a DONE
try:
    sk,pub=mkkey()
    reg=H.VerifierRegistry(); reg.register("Vplain", pub)   # permissive path, no quorum
    ev=sign_predicates(sk, H.PREDICATES, at=100, vid="Vplain")
    cert=base_cert(ev)
    plain_rej=False
    try: H.verify_effect_done_hardened(cert, registry=reg, now=100, producer_id="PROD")
    except ValueError as e: plain_rej=("NOT_QUORUM_REGISTERED" in str(e))
    # and once the SAME id is quorum-approved, it passes
    reg.register_quorum("Vplain", pub, authority="PROD", quorum_voters=["X","Y"], quorum_fn=qf)
    now_ok=H.verify_effect_done_hardened(cert, registry=reg, now=100, producer_id="PROD")
    check("non_quorum_register_rejected_in_done_path", plain_rej and now_ok is True, "plain_rej=%s"%plain_rej)
except Exception as e: import traceback; traceback.print_exc(); check("non_quorum_register_rejected_in_done_path",False)

print("EFFECT_ACK_HARDENING_TEMDD:", sum(res), "/", len(res), "passed")
sys.exit(0 if all(res) and len(res)==5 else 1)
