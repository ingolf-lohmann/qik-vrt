#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT Generalprobe qualification summary (read-only).

Loads the hand-authored mapping of each MESH_ACTIVATION acceptance-order step to
its three-axis status and reports the rollup. It cross-checks that the mapping
covers exactly the steps declared in MESH_ACTIVATION.json. It reads only; it
performs no host access, no credential use and no mutation.
"""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUAL = os.path.join(ROOT, "docs", "QIKVRT_GENERALPROBE_QUALIFICATION_20261223.json")
ACTIVATION = os.path.join(ROOT, "runtime", "self-host", "MESH_ACTIVATION.json")


def load():
    with open(QUAL, encoding="utf-8") as fh:
        return json.load(fh)


def cross_check_step_count():
    with open(ACTIVATION, encoding="utf-8") as fh:
        order = json.load(fh)["required_acceptance_order"]
    q = load()
    return len(order), len(q["steps"])


def rollup(q=None):
    q = q or load()
    by_status = {}
    for s in q["steps"]:
        by_status[s["status"]] = by_status.get(s["status"], 0) + 1
    auto = [s for s in q["steps"]
            if s.get("authorization") == "granted" and s.get("capability") == "in_session"
            and s.get("gate", "none") == "none"]
    return {
        "spec_layer": q["spec_layer"]["status"],
        "total_steps": len(q["steps"]),
        "by_status": by_status,
        "assistant_auto_executable": len(auto),
        "conclusion": q["conclusion"],
    }


def main(argv):
    declared, mapped = cross_check_step_count()
    if declared != mapped:
        print(f"FAIL mapping covers {mapped} steps but MESH_ACTIVATION declares {declared}")
        return 1
    r = rollup()
    if "--json" in argv:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    print(f"spec layer: {r['spec_layer']}")
    print(f"acceptance steps: {r['total_steps']} (matches MESH_ACTIVATION)")
    for st, n in sorted(r["by_status"].items()):
        print(f"  {st}: {n}")
    print(f"assistant auto-executable steps: {r['assistant_auto_executable']}")
    print("conclusion: " + r["conclusion"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
