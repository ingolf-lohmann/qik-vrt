#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Re-run the successor module PCI_T08 against the unchanged core, its audit and its negative.
Usage: verify_separation.py --lean /path/to/lean
The core package and its receipt are checked by verify_package.py; this script changes neither."""
import argparse, json, os, pathlib, subprocess, tempfile
D = pathlib.Path(__file__).resolve().parent
def main():
    a = argparse.ArgumentParser(); a.add_argument("--lean", required=True); a = a.parse_args()
    with tempfile.TemporaryDirectory() as t:
        run = lambda *x: subprocess.run([a.lean, *x], cwd=D, capture_output=True, text=True, env={**os.environ, "LEAN_PATH": t})
        assert "4.19.0" in run("--version").stdout
        for module in ("PlanckCausalInformation", "PlanckCausalInformationSeparation"):
            built = run("-o", f"{t}/{module}.olean", module + ".lean")
            assert built.returncode == 0 and "sorry" not in built.stdout, built.stdout
        ax = run("PlanckCausalInformationSeparationAxiomAudit.lean"); assert ax.returncode == 0, ax.stdout
        assert ax.stdout == (D / "separation-axiom-output.txt").read_text() and "sorryAx" not in ax.stdout, ax.stdout
        negatives = sorted((D / "negative-separation").glob("*.lean")); assert negatives
        for f in negatives:
            q = run("negative-separation/" + f.name)
            assert q.returncode != 0 and "proved that the proposition" in q.stdout, (f.name, q.stdout)
    m = json.loads((D / "CLAIM_MATRIX_SEPARATION.json").read_text()); src = (D / "PlanckCausalInformationSeparation.lean").read_text()
    ids = [c["claim_id"] for c in m["claims"]]; assert len(set(ids)) == len(ids) == m["claim_count"]
    core = {c["claim_id"] for c in json.loads((D / "CLAIM_MATRIX.json").read_text())["claims"]}; assert not core & set(ids)
    for c in m["claims"]:
        if c["classification"] == "FORMAL_PROVED":
            assert c["proof_refs"] and all("theorem " + x.split("#")[1] in src for x in c["proof_refs"])
    print("OK", len(ids), "successor claims;", len(negatives), "negatives rejected")
main()
