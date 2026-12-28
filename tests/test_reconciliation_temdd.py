import os, sys, importlib.util
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as _s
HERE=os.path.dirname(__file__)
spec=importlib.util.spec_from_file_location("CC", os.path.join(HERE,"..","src","qikvrt_completion_core.py"))
CC=importlib.util.module_from_spec(spec); spec.loader.exec_module(CC)

res=[]
def check(n,ok,d=""): res.append(ok); print(("PASS" if ok else "FAIL"),n,d)
def mkkey():
    sk=Ed25519PrivateKey.generate()
    pub=sk.public_key().public_bytes(_s.Encoding.Raw,_s.PublicFormat.Raw).hex()
    return sk,pub
def quorum_fn(state, voters):
    if not voters or len(set(voters)-{state["authority"]})<2: raise CC.CompletionError("NO_QUORUM")

E,G="epoch-1",0
ASK,APUB=mkkey()   # authority's asserter keypair (traceable self-attestation of conjuncts)
def fresh_state(sk_pub_by_vid):
    st={"authority":"W","epoch":E,"generation":G,"verifiers":{},"asserters":{},
        "revoked_verifiers":{},"revoked_asserters":{},"completed_work_units":{}}
    # register two independent verifiers via quorum (writer cannot self-register)
    for vid,pub in sk_pub_by_vid.items():
        CC.register_verifier(st, vid, pub, {"voters":["X","Y"]}, quorum_fn)
    CC.register_asserter(st, "W", APUB)   # authority may self-attest conjuncts, but traceably
    return st
def build_request(now=100, policy_sha="d"*64, window=(0,1000), signer=None, vid="V1", signed_at=100,
                  conj_asserter="W", conj_signer=None):
    req={"work_unit":"wu-recon","source_head":"29d7a712","source_tree":"tree-xyz",
         "threshold":0.5,"policy_id":"P1","policy_sha256":policy_sha,
         "validity_window":{"from":window[0],"until":window[1]},"now":now,
         "evidence":{c:{"value":True,"asserter":conj_asserter,"at":signed_at} for c in CC.CONJUNCTS}}
    dims={}
    for d in CC.DIMENSIONS:
        cell={"value":0.95,"bound_epoch":E,"bound_generation":G}
        if d in CC.INDEPENDENT:
            cell.update({"verifier":vid,"signed_at":signed_at})
        else:
            cell.update({"asserter":"W","signed_at":signed_at})   # traceable, signed below
        dims[d]=cell
    req["evidence"]["cei_dimensions"]=dims
    # sign independent dims over canon({dim,value,B}) with B from b_tuple
    tmp=dict(req); B=CC.b_tuple({"authority":"W","epoch":E,"generation":G}, tmp)
    for d in CC.INDEPENDENT:
        msg=CC._canon({"dim":d,"value":dims[d]["value"],"B":B})
        dims[d]["sig"]=signer.sign(msg).hex()
    for d in [x for x in CC.DIMENSIONS if x not in CC.INDEPENDENT]:
        dims[d]["sig"]=ASK.sign(CC._canon({"dim":d,"value":dims[d]["value"],"B":B})).hex()
    cs=conj_signer or ASK
    for c in CC.CONJUNCTS:
        req["evidence"][c]["sig"]=cs.sign(CC.conjunct_message(c,B)).hex()
    return req,B

# 1) policy_sha256 required in B/P
try:
    sk,pub=mkkey(); st=fresh_state({"V1":pub})
    req,B=build_request(signer=sk)
    assert "policy_sha256" in B["P"] and B["P"]["policy_sha256"]==req["policy_sha256"]
    bad=dict(req); bad["policy_sha256"]=""
    _,out=CC.manifest_completion(fresh_state({"V1":pub}), bad)
    rej=out["done"] is False and any("POLICY_SHA256" in r for r in out["reasons"])
    _,ok=CC.manifest_completion(st, req)
    check("policy_sha256_in_B", rej and ok["done"] is True, "rej=%s done=%s"%(rej,ok["done"]))
except Exception as e: import traceback;traceback.print_exc();check("policy_sha256_in_B",False)

# 2) validity_window tau: now outside -> reject; inside -> ok
try:
    sk,pub=mkkey()
    req_out,_=build_request(now=2000, signer=sk)   # now beyond until=1000
    _,o1=CC.manifest_completion(fresh_state({"V1":pub}), req_out)
    out_rej=o1["done"] is False and any("VALIDITY_WINDOW" in r for r in o1["reasons"])
    req_in,_=build_request(now=100, signer=sk)
    _,o2=CC.manifest_completion(fresh_state({"V1":pub}), req_in)
    check("validity_window_tau", out_rej and o2["done"] is True, "out_rej=%s in_done=%s"%(out_rej,o2["done"]))
except Exception as e: import traceback;traceback.print_exc();check("validity_window_tau",False)

# 3) tau de-collision: cei_threshold (number) AND validity_window (dict) are distinct fields
try:
    sk,pub=mkkey(); req,B=build_request(signer=sk)
    P=B["P"]
    ok=isinstance(P.get("cei_threshold"),(int,float)) and isinstance(P.get("validity_window"),dict) and "tau" not in P
    check("tau_decollision", ok, "P_keys=%s"%sorted(P.keys()))
except Exception as e: import traceback;traceback.print_exc();check("tau_decollision",False)

# 4) time-scoped revocation in core: signed-before-revoke stays historically valid, currently inapplicable
try:
    sk,pub=mkkey(); st=fresh_state({"V1":pub})
    req,_=build_request(now=100, signer=sk, signed_at=100)
    st2,out=CC.manifest_completion(st, req); assert out["done"], out["reasons"]
    hist=CC.is_historically_valid(st2)                      # True (signed at 100)
    st2["revoked_verifiers"]={"V1":150}                     # revoke effective_from=150
    cur=CC.verify_completion(st2, "wu-recon", now=200)      # current, after revoke -> False
    hist_after=CC.is_historically_valid(st2)                # still True (valid at signing)
    check("time_scoped_revocation_core", hist is True and cur is False and hist_after is True,
          "hist=%s cur=%s hist_after=%s"%(hist,cur,hist_after))
except Exception as e: import traceback;traceback.print_exc();check("time_scoped_revocation_core",False)

# 5) recursive self-application: the core certifies its OWN reconciliation work-unit
try:
    sk,pub=mkkey()
    st,out,cert = CC.self_certify(now=100, verifier_id="SELFV", verifier_pub=pub, verifier_priv=sk,
                                  quorum_fn=quorum_fn, work_unit="reconcile-completion-core")
    done=out["done"] is True
    vok=CC.verify_completion(st, "reconcile-completion-core", now=100) is True
    wrong=CC.verify_completion(st, "some-other-unit", now=100) is False   # cert not reusable
    check("recursive_self_application", done and vok and wrong, "done=%s vok=%s wrong=%s"%(done,vok,wrong))
except Exception as e: import traceback;traceback.print_exc();check("recursive_self_application",False)

# 6) both registries enforce the same anti-puppet guarantee
try:
    import importlib.util as _u
    hs=_u.spec_from_file_location("HH", os.path.join(HERE,"..","src","qikvrt_effect_ack_hardening.py"))
    # fall back to local hardening copy if ../src not present (scratch run)
    import os as _os
    hp = os.path.join(HERE,"..","src","qikvrt_effect_ack_hardening.py")
    if not _os.path.exists(hp): hp = "/home/claude/s1harden/qikvrt_effect_ack_hardening.py"
    hs=_u.spec_from_file_location("HH", hp); HH=_u.module_from_spec(hs); hs.loader.exec_module(HH)
    def qf(voters):
        if not voters or len([v for v in set(voters) if v!="W"])<2: raise ValueError("NO_QUORUM")
    reg=HH.VerifierRegistry()
    writer_rej=False
    try: reg.register_quorum("W","aa"*32, authority="W", quorum_voters=["W"], quorum_fn=qf)
    except ValueError: writer_rej=True
    sk2,pub2=mkkey()
    reg.register_quorum("V9", pub2, authority="W", quorum_voters=["X","Y"], quorum_fn=qf)
    ok=("V9" in reg._pub)
    check("registries_agree_anti_puppet", writer_rej and ok, "writer_rej=%s reg_ok=%s"%(writer_rej,ok))
except Exception as e: import traceback;traceback.print_exc();check("registries_agree_anti_puppet",False)

# 7) conjunct requires a SIGNED, attributed claim (bare boolean rejected; signed accepted)
try:
    sk,pub=mkkey()
    req,_=build_request(signer=sk)                       # signed conjuncts (default asserter W)
    _,ok=CC.manifest_completion(fresh_state({"V1":pub}), req)
    bare,_=build_request(signer=sk)
    for c in CC.CONJUNCTS: bare["evidence"][c]=True       # strip attribution -> bare boolean
    _,o=CC.manifest_completion(fresh_state({"V1":pub}), bare)
    bare_rej=o["done"] is False and any("CONJUNCT_UNSIGNED_OR_FALSE" in r for r in o["reasons"])
    check("conjunct_requires_signed_attribution", ok["done"] is True and bare_rej, "signed_done=%s bare_rej=%s"%(ok["done"],bare_rej))
except Exception as e: import traceback;traceback.print_exc();check("conjunct_requires_signed_attribution",False)

# 8) attribution is traceable in the cert, and a tampered conjunct signature is rejected on re-derivation
try:
    sk,pub=mkkey(); st=fresh_state({"V1":pub})
    req,_=build_request(signer=sk)
    st2,out=CC.manifest_completion(st, req); assert out["done"], out["reasons"]
    traceable=all(st2["completion_certificate"]["conjuncts"][c]["asserter"]=="W" for c in CC.CONJUNCTS)
    import copy as _c; st_t=_c.deepcopy(st2)
    c0=CC.CONJUNCTS[0]; st_t["completion_certificate"]["conjuncts"][c0]["sig"]="00"*64
    tamper_rej=CC.verify_completion(st_t,"wu-recon",now=100) is False
    check("conjunct_attribution_traceable", traceable and tamper_rej, "traceable=%s tamper_rej=%s"%(traceable,tamper_rej))
except Exception as e: import traceback;traceback.print_exc();check("conjunct_attribution_traceable",False)

# 9) a claim signed by an UNREGISTERED asserter (anonymous prophet) is rejected
try:
    sk,pub=mkkey(); rogue,_=mkkey()
    st=fresh_state({"V1":pub})
    # sign conjuncts with a rogue key whose id is not registered as an asserter
    req,_=build_request(signer=sk, conj_asserter="PROPHET", conj_signer=rogue)
    _,o=CC.manifest_completion(st, req)
    rej=o["done"] is False and any("CONJUNCT_ASSERTER_UNREGISTERED" in r for r in o["reasons"])
    check("unregistered_asserter_rejected", rej, "reasons~%s"%[r for r in o["reasons"] if "CONJUNCT" in r][:1])
except Exception as e: import traceback;traceback.print_exc();check("unregistered_asserter_rejected",False)

# 10) every non-independent dimension must be a SIGNED, attributed claim (no unsigned value survives)
try:
    sk,pub=mkkey(); st=fresh_state({"V1":pub})
    req,_=build_request(signer=sk)
    st2,out=CC.manifest_completion(st, req); assert out["done"], out["reasons"]
    nonindep=[d for d in CC.DIMENSIONS if d not in CC.INDEPENDENT]
    attributed=all(d in st2["completion_certificate"]["attributed_dims"] for d in nonindep)
    bad,_=build_request(signer=sk)
    d0=nonindep[0]; bad["evidence"]["cei_dimensions"][d0]={"value":0.95,"bound_epoch":E,"bound_generation":G}  # strip attribution
    _,o=CC.manifest_completion(fresh_state({"V1":pub}), bad)
    unsigned_rej=o["done"] is False and any(("DIM_ASSERTER_UNREGISTERED" in r or "DIM_ATTRIBUTION_MALFORMED" in r) for r in o["reasons"])
    check("non_independent_dim_requires_signed_attribution", attributed and unsigned_rej, "attributed=%s unsigned_rej=%s"%(attributed,unsigned_rej))
except Exception as e: import traceback;traceback.print_exc();check("non_independent_dim_requires_signed_attribution",False)

# 11) a non-independent dimension signed by an UNREGISTERED asserter is rejected
try:
    sk,pub=mkkey(); rogue,_=mkkey(); st=fresh_state({"V1":pub})
    req,B=build_request(signer=sk)
    nonindep=[d for d in CC.DIMENSIONS if d not in CC.INDEPENDENT]; d0=nonindep[0]
    cell=req["evidence"]["cei_dimensions"][d0]
    cell["asserter"]="GHOST"; cell["sig"]=rogue.sign(CC._canon({"dim":d0,"value":cell["value"],"B":B})).hex()
    _,o=CC.manifest_completion(st, req)
    rej=o["done"] is False and any("DIM_ASSERTER_UNREGISTERED:"+d0 in r for r in o["reasons"])
    check("non_independent_dim_unregistered_asserter_rejected", rej, "reasons~%s"%[r for r in o["reasons"] if "DIM_" in r][:1])
except Exception as e: import traceback;traceback.print_exc();check("non_independent_dim_unregistered_asserter_rejected",False)

print("RECONCILIATION_TEMDD:", sum(res),"/",len(res),"passed")
sys.exit(0 if all(res) and len(res)==11 else 1)
