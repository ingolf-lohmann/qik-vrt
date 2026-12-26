"""Adversarial / property tests: beyond hand-picked cases, randomly forge and tamper
certificates and assert the acceptance gates reject EVERY mutation while accepting the
single valid baseline. Deterministic (seeded) so failures are reproducible."""
import os, sys, importlib.util, copy, random
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization as _s
HERE=os.path.dirname(__file__)
def _load(n,rel):
    sp=importlib.util.spec_from_file_location(n, os.path.join(HERE,rel)); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
CC=_load("CC","../src/qikvrt_completion_core.py")
H =_load("H","../src/qikvrt_effect_ack_hardening.py")

res=[]
def ck(n,ok,d=""): res.append(ok); print(("PASS" if ok else "FAIL"),n,d)
def mkkey():
    sk=Ed25519PrivateKey.generate(); return sk, sk.public_key().public_bytes(_s.Encoding.Raw,_s.PublicFormat.Raw).hex()
def qf_cc(state,voters):
    if not voters or len([v for v in set(voters) if v!=state["authority"]])<2: raise CC.CompletionError("NO_QUORUM")
def qf_h(voters):
    if not voters or len(set(voters))<2: raise ValueError("NO_QUORUM")
def flip_hex(h):
    if not h: return "00"*32
    b=bytearray.fromhex(h); i=random.randrange(len(b)); b[i]^=0x01; return b.hex()

TRIALS=300
rng=random.Random(20261221)
random.seed(20261221)

# ---------- completion_core ----------
sk,pub=mkkey()
base_state,out,_=CC.self_certify(now=100, verifier_id="SV", verifier_pub=pub, verifier_priv=sk,
                                 quorum_fn=qf_cc, work_unit="adv")
ck("cc_baseline_accepts", out["done"] and CC.verify_completion(base_state,"adv",now=100) is True)

def mutate_cc(st):
    cert=st["completion_certificate"]; pools=[]
    for grp in ("independent","attributed_dims","conjuncts"):
        for k in cert.get(grp,{}): pools.append((grp,k))
    kind=rng.choice(["flip_sig","drop_sig","ghost_id","bump_value","work_unit","epoch","now_window"])
    if kind in ("flip_sig","drop_sig","ghost_id","bump_value") and pools:
        grp,k=rng.choice(pools); cell=cert[grp][k]
        if kind=="bump_value" and "value" not in cell:
            kind="flip_sig"   # conjuncts carry no value; fall back to a guaranteed-reject mutation
        if kind=="flip_sig": cell["sig"]=flip_hex(cell.get("sig",""))
        elif kind=="drop_sig": cell["sig"]=""
        elif kind=="ghost_id": cell["verifier" if grp=="independent" else "asserter"]="GHOST_"+str(rng.random())
        elif kind=="bump_value": cell["value"]=0.123456
        return ("adv",100)
    if kind=="work_unit": return ("other-"+str(rng.random()),100)
    if kind=="epoch": st["epoch"]="rogue-epoch"; return ("adv",100)
    return ("adv", 10**9+rng.randint(1,10**6))   # now outside validity_window

leaks=0
for _ in range(TRIALS):
    st=copy.deepcopy(base_state); wu,now=mutate_cc(st)
    if CC.verify_completion(st, wu, now=now) is not False: leaks+=1
ck("cc_all_mutations_rejected", leaks==0, "trials=%d leaks=%d"%(TRIALS,leaks))

# ---------- hardening ----------
sk2,pub2=mkkey()
reg=H.VerifierRegistry(); reg.register_quorum("V1",pub2,authority="PROD",quorum_voters=["X","Y"],quorum_fn=qf_h)
Bid="adv-obj"; Hh="sha256:"+"a"*64
def signed(cert, sk, vid):
    cert["evidence"]={p:{"verifier":vid,"at":100,"sig":sk.sign(H.attestation_message(p,cert,100)).hex()} for p in H.PREDICATES}
    return cert
def strong():
    return signed({"B":Bid,"G":{"s":1},"H":Hh,"R":"r","T":"t","F":{"w":1},
                   "pi":{"policy_id":"P","version":"1","sha256":"c"*64},
                   "tau":{"from":0,"until":1000},"sigma":["V1"],"evidence":{}}, sk2, "V1")
ck("h_baseline_accepts", H.verify_effect_done_hardened(strong(),registry=reg,now=100,producer_id="PROD") is True)

def rejects_h(cert, now=100, producer_id="PROD"):
    try: H.verify_effect_done_hardened(cert, registry=reg, now=now, producer_id=producer_id); return False
    except ValueError: return True

leaks_h=0
for _ in range(TRIALS):
    c=strong(); p=rng.choice(H.PREDICATES); now=100; producer="PROD"
    kind=rng.choice(["flip_sig","drop_entry","ghost_verifier","self_attest","expire","drop_pi","malform"])
    if kind=="flip_sig": c["evidence"][p]["sig"]=flip_hex(c["evidence"][p]["sig"])
    elif kind=="drop_entry": del c["evidence"][p]
    elif kind=="ghost_verifier": c["evidence"][p]["verifier"]="GHOST"
    elif kind=="self_attest": producer="V1"
    elif kind=="expire": now=10**9
    elif kind=="drop_pi": c.pop("pi",None)
    elif kind=="malform": c["evidence"][p].pop("sig",None)
    if not rejects_h(c, now=now, producer_id=producer): leaks_h+=1
ck("h_all_mutations_rejected", leaks_h==0, "trials=%d leaks=%d"%(TRIALS,leaks_h))

print("ADVERSARIAL_PROPERTIES:", sum(res),"/",len(res),"passed")
sys.exit(0 if all(res) and len(res)==4 else 1)
