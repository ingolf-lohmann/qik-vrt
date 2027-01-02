#!/usr/bin/env python3
"""Checks the binding module (issue 1082, item 5) with core Lean 4.19.0: the kernel sources at their bound
digests, the two predecessor modules, this module, its axiom audit and its negative.
Usage: verify_binding.py --lean /path/to/lean"""
import argparse, hashlib, json, os, pathlib, subprocess, tempfile
D = pathlib.Path(__file__).resolve().parent
ROOT = D.parents[2]
BASE = ROOT / "docs/publications/2026-12-21-planck-causal-information"
PREDECESSORS = ("PlanckCausalInformationSeparation", "PlanckCausalInformationCapture")
def main():
    a = argparse.ArgumentParser(); a.add_argument("--lean", required=True); a = a.parse_args()
    m = json.loads((D / "CLAIM_MATRIX_BINDING.json").read_text(encoding="utf-8"))
    kernel = json.loads((BASE / "CLAIM_MATRIX_CAPTURE.json").read_text(encoding="utf-8"))["kernel_sources"]
    for k in kernel:
        assert hashlib.sha256((ROOT / k["path"]).read_bytes()).hexdigest() == k["sha256"], k["path"]
    for name, digest in m["predecessor_sha256"].items():
        assert hashlib.sha256((BASE / (name + ".lean")).read_bytes()).hexdigest() == digest, name
    with tempfile.TemporaryDirectory() as t:
        run = lambda *x, cwd=D: subprocess.run([a.lean, *x], cwd=cwd, capture_output=True, text=True, env={**os.environ, "LEAN_PATH": t})
        assert "4.19.0" in run("--version").stdout
        chain = ([(k["module"], ROOT / k["path"]) for k in kernel] + [(x, BASE / (x + ".lean")) for x in PREDECESSORS]
                 + [("PlanckCausalInformationBinding", D / "PlanckCausalInformationBinding.lean")])
        for module, source in chain:
            out = pathlib.Path(t, *module.split(".")).with_suffix(".olean"); out.parent.mkdir(parents=True, exist_ok=True)
            built = run("-o", str(out), source.name, cwd=source.parent)
            assert built.returncode == 0 and "sorry" not in built.stdout, (module, built.stdout, built.stderr)
        ax = run("PlanckCausalInformationBindingAxiomAudit.lean"); assert ax.returncode == 0, ax.stdout
        assert ax.stdout == (D / "binding-axiom-output.txt").read_text(encoding="utf-8") and "sorryAx" not in ax.stdout, ax.stdout
        negatives = sorted((D / "negative-binding").glob("*.lean")); assert negatives
        for f in negatives:
            q = run("negative-binding/" + f.name)
            assert q.returncode != 0 and "proved that the proposition" in q.stdout, (f.name, q.stdout)
    src = (D / "PlanckCausalInformationBinding.lean").read_text(encoding="utf-8")
    assert not any(w in src.split("-/", 1)[1] for w in ("sorry", "admit", "\naxiom "))
    ids = [c["claim_id"] for c in m["claims"]]; assert len(set(ids)) == len(ids) == m["claim_count"]
    for c in m["claims"]:
        assert c["classification"] == "FORMAL_PROVED" and all("theorem " + x.split("#")[1] in src for x in c["proof_refs"]), c["claim_id"]
    print("OK", len(ids), "binding claims;", len(negatives), "negatives rejected;", len(kernel), "kernel sources bound")
main()
