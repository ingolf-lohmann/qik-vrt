#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Re-run the second successor module (PCI_T09 to PCI_T12) against the formal kernel it reads,
its audit and its negatives. Usage: verify_capture.py --lean /path/to/lean
The kernel sources under formalization/QIKVRT_Formalization_v2.0 are read at the hashes bound in
CLAIM_MATRIX_CAPTURE.json and not changed; neither are the core package and the first successor."""
import argparse, hashlib, json, os, pathlib, subprocess, tempfile
D = pathlib.Path(__file__).resolve().parent
ROOT = D.parents[2]
OWN = ("PlanckCausalInformationSeparation", "PlanckCausalInformationCapture")
def main():
    a = argparse.ArgumentParser(); a.add_argument("--lean", required=True); a = a.parse_args()
    m = json.loads((D / "CLAIM_MATRIX_CAPTURE.json").read_text())
    for k in m["kernel_sources"]:
        assert hashlib.sha256((ROOT / k["path"]).read_bytes()).hexdigest() == k["sha256"], k["path"]
    with tempfile.TemporaryDirectory() as t:
        run = lambda *x, cwd=D: subprocess.run([a.lean, *x], cwd=cwd, capture_output=True, text=True, env={**os.environ, "LEAN_PATH": t})
        assert "4.19.0" in run("--version").stdout
        for module, source in [(k["module"], ROOT / k["path"]) for k in m["kernel_sources"]] + [(x, D / (x + ".lean")) for x in OWN]:
            out = pathlib.Path(t, *module.split(".")).with_suffix(".olean"); out.parent.mkdir(parents=True, exist_ok=True)
            built = run("-o", str(out), source.name, cwd=source.parent)
            assert built.returncode == 0 and "sorry" not in built.stdout, (module, built.stdout, built.stderr)
        ax = run("PlanckCausalInformationCaptureAxiomAudit.lean"); assert ax.returncode == 0, ax.stdout
        assert ax.stdout == (D / "capture-axiom-output.txt").read_text() and "sorryAx" not in ax.stdout, ax.stdout
        negatives = sorted((D / "negative-capture").glob("*.lean")); assert negatives
        for f in negatives:
            q = run("negative-capture/" + f.name)
            assert q.returncode != 0 and "proved that the proposition" in q.stdout, (f.name, q.stdout)
    src = (D / "PlanckCausalInformationCapture.lean").read_text()
    ids = [c["claim_id"] for c in m["claims"]]; assert len(set(ids)) == len(ids) == m["claim_count"]
    earlier = {c["claim_id"] for n in ("CLAIM_MATRIX.json", "CLAIM_MATRIX_SEPARATION.json") for c in json.loads((D / n).read_text())["claims"]}
    assert not earlier & set(ids)
    for c in m["claims"]:
        if c["classification"] == "FORMAL_PROVED":
            assert c["proof_refs"] and all("theorem " + x.split("#")[1] in src for x in c["proof_refs"])
    print("OK", len(ids), "capture claims;", len(negatives), "negatives rejected;", len(m["kernel_sources"]), "kernel sources bound")
main()
