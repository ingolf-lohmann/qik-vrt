"""Proves #4 dedup: both cores use the SAME shared primitive objects (not two copies),
and those objects come from the single qikvrt_crypto_core module."""
import os, importlib.util
HERE=os.path.dirname(__file__)
def _load(n,rel):
    sp=importlib.util.spec_from_file_location(n, os.path.join(HERE,rel)); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); return m
CC=_load("CC","../src/qikvrt_completion_core.py")
H =_load("H","../src/qikvrt_effect_ack_hardening.py")
res=[]
def ck(n,ok): res.append(ok); print(("PASS" if ok else "FAIL"),n)
ck("canon_is_single_impl", CC._canon is H._canon)
ck("verify_sig_is_single_impl", CC._verify_sig is H._verify_sig)
ck("sourced_from_crypto_core", CC._canon.__module__=="qikvrt_crypto_core" and CC._verify_sig.__module__=="qikvrt_crypto_core")
print("SHARED_CORE:", sum(res),"/",len(res),"passed")
import sys; sys.exit(0 if all(res) and len(res)==3 else 1)
