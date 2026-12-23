#!/usr/bin/env python3
"""Cumulative QIK-VRT hardening regression. Runs every hardening/reconciliation
suite in one pass so each step reuses prior verification instead of re-proving it
by hand. Exit 0 iff all suites pass."""
import os, subprocess, sys, re
HERE=os.path.dirname(os.path.abspath(__file__))
SUITES=["test_effect_ack_hardening_temdd.py","test_reconciliation_temdd.py","test_runtime_enforcement.py","test_adversarial_properties.py","test_shared_core.py"]
total_pass=total=0; failed=[]
for s in SUITES:
    p=os.path.join(HERE,s)
    r=subprocess.run([sys.executable,p],capture_output=True,text=True)
    tail=(r.stdout+r.stderr).strip().splitlines()[-1] if (r.stdout+r.stderr).strip() else ""
    m=re.search(r":\s*(\d+)\s*/\s*(\d+)\s*passed",tail)
    pa,to=(int(m.group(1)),int(m.group(2))) if m else (0,0)
    total_pass+=pa; total+=to
    print(f"{'OK ' if r.returncode==0 else 'FAIL'} {s}: {tail}")
    if r.returncode!=0: failed.append(s)
print(f"CUMULATIVE_HARDENING: {total_pass} / {total} passed across {len(SUITES)} suites")
sys.exit(1 if failed else 0)
