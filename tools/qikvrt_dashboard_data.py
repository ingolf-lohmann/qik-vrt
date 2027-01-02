#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Derive the public Wertzuwachs (value-increment) dashboard data from the actual
repository state, so the product dashboard updates itself with every internal
delivery.

Source of truth is the Lean formalization package: the evidence-classification
labels (`<name>Evidence : EvidenceStatus := .<status>`), the proved
theorems/lemmas, and the axiom-audit declarations. Counts and statuses are read
live from source; per-label pull-request annotations are a static lookup and are
omitted when unknown. No network, stdlib only; safe to run in CI on every push.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PKG = Path("formalization/QIKVRT_SpacetimeBridge_Mathlib_v1/QIKVRTSpacetimeBridgeMathlib")
ALLOWED_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]

EVIDENCE_RE = re.compile(r"def\s+(\w+Evidence)\s*:\s*EvidenceStatus\s*:=\s*\.(\w+)")
DECL_RE = re.compile(r"^(?:theorem|lemma)\s+(\w+)", re.MULTILINE)
AUDIT_RE = re.compile(r"#print\s+axioms\s+[\w.]*\.(\w+)")

# Static annotation: which pull request delivered a given evidence label. A label
# without an entry still appears (counts are live); it just carries no link.
LABEL_PR = {
    "measureVolumeScalingBridgeEvidence": 1109,
    "poissonProbabilityModelNormalizationEvidence": 1110,
    "spatialPoissonRateVolumeScalingEvidence": 1111,
    "poissonFullSupportEvidence": 1116,
}
STATUS_LABEL = {
    "kernelChecked": "kernel-geprüft",
    "openFormalObligation": "offene Verpflichtung",
    "formalizedModelStatement": "formalisierte Modellaussage",
    "interpretiveClaim": "interpretativ",
}


def _source_commit(root: Path) -> str:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return "unknown"


def build(root: Path) -> dict:
    pkg = root / PKG
    evidence: list[dict] = []
    theorems = 0
    lean_files = sorted(pkg.glob("*.lean")) if pkg.is_dir() else []
    for path in lean_files:
        text = path.read_text(encoding="utf-8")
        for name, status in EVIDENCE_RE.findall(text):
            entry = {"name": name, "status": status, "status_label": STATUS_LABEL.get(status, status)}
            if name in LABEL_PR:
                entry["pr"] = LABEL_PR[name]
            evidence.append(entry)
        theorems += len(DECL_RE.findall(text))
    audit = path_text = ""
    audit_file = pkg / "AxiomAudit.lean"
    if audit_file.is_file():
        audit = audit_file.read_text(encoding="utf-8")
    audited = sorted(set(AUDIT_RE.findall(audit)))
    evidence.sort(key=lambda e: (e["status"] != "kernelChecked", e["name"]))
    counts: dict[str, int] = {}
    for e in evidence:
        counts[e["status"]] = counts.get(e["status"], 0) + 1
    return {
        "schema": "qikvrt_wertzuwachs_dashboard_v1",
        "generated_at": _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat(),
        "source_commit": _source_commit(root),
        "repository": "ingolf-lohmann/qik-vrt",
        "package": str(PKG),
        "allowed_axioms": ALLOWED_AXIOMS,
        "counts": counts,
        "kernel_checked": counts.get("kernelChecked", 0),
        "open_obligations": counts.get("openFormalObligation", 0),
        "theorems_in_package": theorems,
        "audited_declarations": len(audited),
        "evidence": evidence,
    }


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]).resolve() if argv else Path.cwd()
    out = root / "docs/wertzuwachs/data.json"
    data = build(root)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} ({data['kernel_checked']} kernel-checked, {data['open_obligations']} open)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
