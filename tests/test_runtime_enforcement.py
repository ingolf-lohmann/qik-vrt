import os, sys, importlib.util, copy
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as _s
HERE=os.path.dirname(__file__)
def _load(name, rel):
    spec=importlib.util.spec_from_file_location(name, os.path.join(HERE, rel))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
CC=_load("CC","../src/qikvrt_completion_core.py")
H =_load("H","../src/qikvrt_effect_ack_hardening.py")

res=[]
def ck(n,ok,d=""): res.append(ok); print(("ENFORCED" if ok else "LEAK"),n,d)
def mkkey():
    sk=Ed25519PrivateKey.generate()
    return sk, sk.public_key().public_bytes(_s.Encoding.Raw,_s.PublicFormat.Raw).hex()
def qf_cc(state,voters):
    if not voters or len([v for v in set(voters) if v!=state["authority"]])<2: raise CC.CompletionError("NO_QUORUM")
def qf_h(voters):
    if not voters or len(set(voters))<2: raise ValueError("NO_QUORUM")

# ---- completion_core: valid accepts; every tamper rejected live (acceptance RE-DERIVED) ----
sk,pub=mkkey()
st,out,cert=CC.self_certify(now=100, verifier_id="SV", verifier_pub=pub, verifier_priv=sk,
                            quorum_fn=qf_cc, work_unit="rt-demo")
ck("cc_valid_accepts", out["done"] and CC.verify_completion(st,"rt-demo",now=100) is True)

st_v=copy.deepcopy(st); d0=next(iter(st_v["completion_certificate"]["independent"]))
st_v["completion_certificate"]["independent"][d0]["value"]=0.01
ck("cc_tampered_dimension_rejected", CC.verify_completion(st_v,"rt-demo",now=100) is False, d0)

st_c=copy.deepcopy(st); c0=next(iter(st_c["completion_certificate"]["conjuncts"]))
st_c["completion_certificate"]["conjuncts"][c0]["sig"]="00"*64
ck("cc_tampered_conjunct_rejected", CC.verify_completion(st_c,"rt-demo",now=100) is False, c0)

st_f=copy.deepcopy(st)
st_f["completion_certificate"]={"B":{"E":st["epoch"],"G":0,"W":"rt-demo","P":{}},
    "epoch":st["epoch"],"generation":0,"work_unit":"rt-demo",
    "independent":{"effect_quality":{"verifier":"SV","value":0.99,"sig":"00"*64,"signed_at":100}},
    "conjuncts":{}}
ck("cc_forged_certificate_rejected", CC.verify_completion(st_f,"rt-demo",now=100) is False)
ck("cc_work_unit_reuse_rejected", CC.verify_completion(st,"other-unit",now=100) is False)

# ---- hardening: valid accepts; every tamper raises live ----
sk2,pub2=mkkey()
reg=H.VerifierRegistry(); reg.register_quorum("V1",pub2,authority="PROD",quorum_voters=["X","Y"],quorum_fn=qf_h)
Bid="obj-rt"; Hh="sha256:"+"a"*64
def signed(cert, sk, vid):
    cert["evidence"]={p:{"verifier":vid,"at":100,"sig":sk.sign(H.attestation_message(p,cert,100)).hex()} for p in H.PREDICATES}
    return cert
def strong():
    return signed({"B":Bid,"G":{"s":1},"H":Hh,"R":"r","T":"t","F":{"w":1},
                   "pi":{"policy_id":"P","version":"1","sha256":"c"*64},
                   "tau":{"from":0,"until":1000},"sigma":["V1"],"evidence":{}}, sk2, "V1")
ck("h_valid_accepts", H.verify_effect_done_hardened(strong(),registry=reg,now=100,producer_id="PROD") is True)
def raises(fn, token):
    try: fn(); return False
    except ValueError as e: return token in str(e)
bad=strong(); p0=H.PREDICATES[0]; bad["evidence"][p0]["sig"]="00"*64
ck("h_bad_sig_rejected", raises(lambda:H.verify_effect_done_hardened(bad,registry=reg,now=100,producer_id="PROD"),"INDEPENDENT_VERIFICATION_FAILED"), p0)
ck("h_self_attestation_rejected", raises(lambda:H.verify_effect_done_hardened(strong(),registry=reg,now=100,producer_id="V1"),"PRODUCER_SELF_VERIFICATION"))
ck("h_expired_window_rejected", raises(lambda:H.verify_effect_done_hardened(strong(),registry=reg,now=99999,producer_id="PROD"),"OUTSIDE_VALIDITY_PERIOD"))
# non-quorum key cannot back a DONE even with a valid signature
skx,pubx=mkkey(); reg.register("Vx",pubx)   # permissive, NOT quorum-approved
cx=strong(); cx["sigma"]=["V1","Vx"]; signed(cx, skx, "Vx")
ck("h_non_quorum_key_rejected", raises(lambda:H.verify_effect_done_hardened(cx,registry=reg,now=100,producer_id="PROD"),"NOT_QUORUM_REGISTERED"))

print("RUNTIME_ENFORCEMENT:", sum(res),"/",len(res),"passed  (gates held)")
sys.exit(0 if all(res) and len(res)==10 else 1)
