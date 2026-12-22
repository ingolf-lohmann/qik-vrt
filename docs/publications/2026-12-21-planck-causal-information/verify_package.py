#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Recompute numbers, re-run the Lean core and negatives, check the claim matrix.
Usage: verify_package.py --lean /path/to/lean [--receipt OUT.json]"""
import argparse, hashlib, json, math, os, pathlib, subprocess, tempfile
D = pathlib.Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256((D / p).read_bytes()).hexdigest()
def numbers():
    h, G, c, k = 1.054571817e-34, 6.67430e-11, 299792458.0, 1.380649e-23
    l = math.sqrt(h*G/c**3); t = l/c; E = h/t; ln2 = math.log(2)
    x = 1.602176634e-7/E
    Emax = l*c**4/(2*G); T = h*c/(math.pi*k*l); cap = math.pi/ln2
    got = {"length_m": l, "time_s": t, "energy_max_J": Emax, "capacity_bit": cap,
           "throughput_bit_s": cap/(2*t), "ml_rate_s": 2*Emax/(math.pi*h),
           "tick_rate_s": 1/(2*t), "erasable_bit": Emax/(k*T*ln2),
           "power_W": Emax/(2*t), "tick_shift_1TeV": x*x/6, "landauer_300K_J": k*300*ln2}
    want = {"length_m": 1.62e-35, "time_s": 5.39e-44, "energy_max_J": 9.78e8, "capacity_bit": 4.53,
            "throughput_bit_s": 4.20e43, "ml_rate_s": 5.90e42, "tick_rate_s": 9.27e42, "erasable_bit": 2.27,
            "power_W": 9.07e51, "tick_shift_1TeV": 1.1e-33, "landauer_300K_J": 2.87e-21}
    for n in want: assert abs(got[n]/want[n]-1) < 0.02, (n, got[n])
    assert abs(got["erasable_bit"]/cap - 0.5) < 1e-12
    return got
def main():
    a = argparse.ArgumentParser(); a.add_argument("--lean", required=True); a.add_argument("--receipt")
    a = a.parse_args(); r = {"numbers": numbers()}
    with tempfile.TemporaryDirectory() as t:
        run = lambda *x: subprocess.run([a.lean, *x], cwd=D, capture_output=True, text=True, env={**os.environ, "LEAN_PATH": t})
        ver = run("--version").stdout.strip(); assert "4.19.0" in ver
        core = run("-o", t+"/PlanckCausalInformation.olean", "PlanckCausalInformation.lean")
        assert core.returncode == 0 and "sorry" not in core.stdout, core.stdout
        ax = run("PlanckCausalInformationAxiomAudit.lean"); assert ax.returncode == 0, ax.stdout
        assert ax.stdout == (D/"axiom-output.txt").read_text() and "sorryAx" not in ax.stdout
        neg = {}
        for f in sorted((D/"negative").glob("*.lean")):
            q = run("negative/"+f.name); assert q.returncode != 0 and "proved that the proposition" in q.stdout
            neg[f.name] = "REJECTED"
    m = json.loads((D/"CLAIM_MATRIX.json").read_text()); src = (D/"PlanckCausalInformation.lean").read_text()
    ids = [c["claim_id"] for c in m["claims"]]; assert len(set(ids)) == len(ids) == m["claim_count"]
    for c in m["claims"]:
        if c["classification"] == "FORMAL_PROVED":
            assert c["proof_refs"] and all("theorem "+x.split("#")[1] in src for x in c["proof_refs"])
    r.update({"schema": "qikvrt_planck_causal_information_kernel_receipt_v1", "result": "KERNEL_ACCEPTED", "scope": "FINITE_ALGEBRAIC_AND_ORDER_MODEL_ONLY",
      "lean_version": ver, "lean_binary_sha256": hashlib.sha256(pathlib.Path(a.lean).read_bytes()).hexdigest(),
      "sources": {p: sha(p) for p in ("PlanckCausalInformation.lean", "PlanckCausalInformationAxiomAudit.lean", "axiom-output.txt")},
      "negative_tests": neg, "executed_at_location": "Claude chat session container (Linux x86_64)", "executed_by": "Claude (Anthropic)",
      "independent_reproduction": False, "empirical_confirmation": False})
    if a.receipt: (D/a.receipt).write_text(json.dumps(r, indent=2, ensure_ascii=False)+"\n")
    print("OK", len(ids), "claims;", len(neg), "negatives rejected")
main()
