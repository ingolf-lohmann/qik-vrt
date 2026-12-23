#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT load & non-functional-requirement (NFR) probe — pre-deploy gate.

This exercises the runnable consolidation engine (tools/qikvrt_reconfiguration_
invariant.py, the Consolidate(Scale(S)) ≡ S model) under load, concurrency and
injected failures, and measures non-functional properties against budgets. It is
the pre-deploy guarantee a DevOps team wants: the behaviour and NFRs are checked
before any deployment, in the repo/CI, deterministically.

Dimensions:
  - throughput   : scale→consolidate cycles per second (performance)
  - scale        : correctness + time bound on a large state (load)
  - concurrency  : many workers, every result lossless (robustness)
  - resilience   : node loss during consolidation is either tolerated
                   (replicated) or DETECTED as CONSERVATION_VIOLATION — never a
                   silent loss (fail-closed guarantee)
  - lossless     : byte-exact state preservation under repeated reconfiguration

Scope: this gates behaviour, performance and resilience *logic* before deploy.
It is not a measurement of real-world availability/MTTR across physical hosts —
that SLO measurement is the operational step (docs/QIKVRT_HOCHVERFUEGBARKEIT_RUNBOOK.md).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import random
import sys
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    "qikvrt_reconfiguration_invariant",
    os.path.join(_HERE, "qikvrt_reconfiguration_invariant.py"))
ri = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ri
_spec.loader.exec_module(ri)

# Conservative budgets for a 2-core workspace (measured headroom ~10x).
BUDGETS = {
    "throughput_min_cycles_per_sec": 300.0,
    "scale_max_seconds": 3.0,
    "scale_elements": 10000,
    "concurrency_workers": 16,
    "concurrency_cycles_each": 50,
    "resilience_trials": 400,
    "lossless_elements": 5000,
    "lossless_cycles": 20,
}


def _state(k, seed=0):
    rng = random.Random(seed)
    return ri.State(
        payload={f"k{i}": f"v{rng.randint(0, 1_000_000)}" for i in range(k)},
        obligations=frozenset((f"eff{i}", 1, f"n{i}") for i in range(min(k, 50))),
    )


def nfr_throughput(cycles=2000, k=50, seed=1):
    rng = random.Random(seed)
    st = _state(k, seed)
    t0 = time.time()
    for _ in range(cycles):
        r = ri.consolidate(ri.scale(st, 5, 2, rng))
        if not r.ok:
            return {"ok": False, "reason": "consolidate failed"}
    dt = time.time() - t0
    cps = cycles / dt if dt > 0 else float("inf")
    return {"ok": cps >= BUDGETS["throughput_min_cycles_per_sec"],
            "cycles": cycles, "seconds": round(dt, 4), "cycles_per_sec": round(cps, 1),
            "budget_min_cps": BUDGETS["throughput_min_cycles_per_sec"]}


def nfr_scale(k=None, seed=2):
    k = k or BUDGETS["scale_elements"]
    rng = random.Random(seed)
    st = _state(k, seed)
    t0 = time.time()
    r = ri.consolidate(ri.scale(st, 5, 2, rng))
    dt = time.time() - t0
    holds = r.ok and r.state.canonical() == st.canonical()
    return {"ok": holds and dt <= BUDGETS["scale_max_seconds"],
            "elements": k, "holds": holds, "seconds": round(dt, 4),
            "budget_max_s": BUDGETS["scale_max_seconds"]}


def nfr_concurrency(workers=None, cycles_each=None, seed=3):
    workers = workers or BUDGETS["concurrency_workers"]
    cycles_each = cycles_each or BUDGETS["concurrency_cycles_each"]
    st = _state(80, seed)
    results = [None] * workers

    def work(idx):
        rng = random.Random(seed + idx)
        ok = True
        for _ in range(cycles_each):
            r = ri.consolidate(ri.scale(st, 6, 3, rng))
            if not (r.ok and r.state.canonical() == st.canonical()):
                ok = False
                break
        results[idx] = ok

    threads = [threading.Thread(target=work, args=(i,)) for i in range(workers)]
    t0 = time.time()
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    dt = time.time() - t0
    return {"ok": all(results), "workers": workers, "cycles_each": cycles_each,
            "all_lossless": all(results), "seconds": round(dt, 4)}


def nfr_resilience(trials=None, seed=4):
    trials = trials or BUDGETS["resilience_trials"]
    rng = random.Random(seed)
    silent_loss = 0
    tolerated = 0
    detected = 0
    for _ in range(trials):
        k = rng.randint(1, 40)
        st = _state(k, rng.randint(0, 9999))
        n = rng.randint(2, 6)
        rf = rng.randint(1, n)
        dist = ri.scale(st, n, rf, rng)
        drop = rng.sample(range(n), rng.randint(0, n - 1))
        res = ri.consolidate(dist, dropped_nodes=drop)
        if res.ok:
            # tolerated -> must be byte-exact
            if res.state.canonical() == st.canonical():
                tolerated += 1
            else:
                silent_loss += 1  # ok but not equal => silent loss (must be 0)
        else:
            # not ok -> must be a detected conservation violation (fail-closed)
            if res.status == ri.CONSERVATION_VIOLATION:
                detected += 1
            else:
                silent_loss += 1
    return {"ok": silent_loss == 0, "trials": trials,
            "tolerated": tolerated, "detected_violation": detected,
            "silent_loss": silent_loss}


def nfr_lossless(k=None, cycles=None, seed=5):
    k = k or BUDGETS["lossless_elements"]
    cycles = cycles or BUDGETS["lossless_cycles"]
    rng = random.Random(seed)
    st = _state(k, seed)
    cur = st
    for _ in range(cycles):
        n = rng.randint(1, 6)
        rf = rng.randint(1, n)
        r = ri.consolidate(ri.scale(cur, n, rf, rng))
        if not r.ok:
            return {"ok": False, "reason": "consolidate failed"}
        cur = r.state
    return {"ok": cur.canonical() == st.canonical(), "elements": k, "cycles": cycles}


def run(quick=False):
    if quick:
        report = {
            "throughput": nfr_throughput(cycles=300),
            "scale": nfr_scale(k=2000),
            "concurrency": nfr_concurrency(workers=4, cycles_each=10),
            "resilience": nfr_resilience(trials=100),
            "lossless": nfr_lossless(k=1000, cycles=5),
        }
    else:
        report = {
            "throughput": nfr_throughput(),
            "scale": nfr_scale(),
            "concurrency": nfr_concurrency(),
            "resilience": nfr_resilience(),
            "lossless": nfr_lossless(),
        }
    report["overall"] = "PASS" if all(v["ok"] for v in report.values()) else "FAIL"
    report["scope_note"] = ("Pre-deploy NFR/load gate over the consolidation engine. "
                            "Not a physical multi-host availability/MTTR measurement "
                            "(operational step).")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Load & NFR pre-deploy gate.")
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(argv)
    report = run(quick=args.quick)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["overall"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
