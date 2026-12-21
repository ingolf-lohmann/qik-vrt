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
def fresh_state(sk_pub_by_vid):
    st={"authority":"W","epoch":E,"generation":G,"verifiers":{},"revoked_verifiers":{},"completed_work_units":{}}
    # register two independent verifiers via quorum (writer cannot self-register)
    for vid,pub in sk_pub_by_vid.items():
        CC.register_verifier(st, vid, pub, {"voters":["X","Y"]}, quorum_fn)
    return st
def build_request(now=100, policy_sha="d"*64, window=(0,1000), signer=None, vid="V1", signed_at=100):
    req={"work_unit":"wu-recon","source_head":"29d7a712","source_tree":"tree-xyz",
         "threshold":0.5,"policy_id":"P1","policy_sha256":policy_sha,
         "validity_window":{"from":window[0],"until":window[1]},"now":now,
         "evidence":{c:True for c in CC.CONJUNCTS}}
    dims={}
    for d in CC.DIMENSIONS:
        cell={"value":0.95,"bound_epoch":E,"bound_generation":G}
        if d in CC.INDEPENDENT:
            cell.update({"verifier":vid,"signed_at":signed_at})
        dims[d]=cell
    req["evidence"]["cei_dimensions"]=dims
    # sign independent dims over canon({dim,value,B}) with B from b_tuple
    tmp=dict(req); B=CC.b_tuple({"authority":"W","epoch":E,"generation":G}, tmp)
    for d in CC.INDEPENDENT:
        msg=CC._canon({"dim":d,"value":dims[d]["value"],"B":B})
        dims[d]["sig"]=signer.sign(msg).hex()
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

print("RECONCILIATION_TEMDD:", sum(res),"/",len(res),"passed")
sys.exit(0 if all(res) and len(res)==6 else 1)
