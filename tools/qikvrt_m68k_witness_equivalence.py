#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Program-level refinement witness: host vs MC68000 (qemu-m68k) equivalence.

This binds the refinement obligation (architecture §1) to the repository's own
executable witness, src/cloud_transputer/m68k_contract_probe.c. The same C90
program is built for the host and for m68k (run under qemu-m68k, as the
universal-terminal Dockerfile does). Under the abstraction α (drop the
`ARCH=...` banner line) the contract outputs and the exit code must be identical:

    α(run_host(probe))  ==  α(run_m68k(probe))   and   both exit 0

This is the concrete, program-behaviour form of α ∘ δ_phys = δ_virt ∘ α for the
MC68000-visible QIK-VRT boundary (D0 codes, effect-ack codes, register D4,
overlay banks). It is fail-closed: if the m68k cross-compiler or qemu-m68k is not
present, it reports M68K_TOOLCHAIN_UNAVAILABLE and makes no equivalence claim —
the m68k leg then runs where the toolchain exists (the Dockerfile / CI / VPS).
It emits facts, not a DONE.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

PROBE = "src/cloud_transputer/m68k_contract_probe.c"
CFLAGS = ["-std=c90", "-pedantic-errors", "-Wall", "-Wextra", "-Werror", "-O2"]

EQUIVALENT = "EQUIVALENT"
DIVERGENCE = "DIVERGENCE"
M68K_TOOLCHAIN_UNAVAILABLE = "M68K_TOOLCHAIN_UNAVAILABLE"
HOST_TOOLCHAIN_UNAVAILABLE = "HOST_TOOLCHAIN_UNAVAILABLE"
BUILD_FAILED = "BUILD_FAILED"


def project(output):
    """Abstraction α: the contract lines, with the arch-dependent banner removed."""
    return [ln for ln in output.splitlines() if ln and not ln.startswith("ARCH=")]


def _run(path, runner=None):
    cmd = ([runner, path] if runner else [path])
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    return p.stdout, p.returncode


def build_host(src, workdir, cc="gcc"):
    if shutil.which(cc) is None:
        return None
    out = os.path.join(workdir, "probe_host")
    r = subprocess.run([cc] + CFLAGS + [src, "-o", out],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
    if r.returncode != 0:
        return ("BUILD", r.stdout)
    return out


def build_m68k(src, workdir, cc="m68k-linux-gnu-gcc"):
    if shutil.which(cc) is None:
        return None
    out = os.path.join(workdir, "probe_m68k")
    r = subprocess.run([cc, "-m68000", "-static"] + CFLAGS + [src, "-o", out],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=180)
    if r.returncode != 0:
        return ("BUILD", r.stdout)
    return out


def compare(host_out, host_rc, m68k_out, m68k_rc):
    """Pure equivalence verdict over two captured runs."""
    ph, pm = project(host_out), project(m68k_out)
    if host_rc != 0 or m68k_rc != 0:
        return {"verdict": DIVERGENCE, "reason": "nonzero exit",
                "host_rc": host_rc, "m68k_rc": m68k_rc}
    if ph != pm:
        return {"verdict": DIVERGENCE, "reason": "contract output differs",
                "host_contract": ph, "m68k_contract": pm}
    return {"verdict": EQUIVALENT, "contract_lines": len(ph), "host_rc": host_rc, "m68k_rc": m68k_rc}


def run(src=PROBE, cc_host="gcc", cc_m68k="m68k-linux-gnu-gcc", runner="qemu-m68k"):
    report = {"witness": src, "alpha": "drop ARCH= banner line",
              "proves_production_refinement": False,
              "note": ("Program-level host/m68k equivalence of the repository witness. "
                       "The m68k leg requires the cross-compiler and qemu-m68k (present "
                       "in the universal-terminal image). Emits facts, not DONE.")}
    with tempfile.TemporaryDirectory() as d:
        hb = build_host(src, d, cc=cc_host)
        if hb is None:
            report["verdict"] = HOST_TOOLCHAIN_UNAVAILABLE
            return report
        if isinstance(hb, tuple):
            report["verdict"] = BUILD_FAILED
            report["stage"] = "host"
            report["log_tail"] = hb[1][-500:]
            return report
        host_out, host_rc = _run(hb)
        report["host"] = {"rc": host_rc, "contract": project(host_out)}

        mb = build_m68k(src, d, cc=cc_m68k)
        if mb is None or shutil.which(runner) is None:
            report["verdict"] = M68K_TOOLCHAIN_UNAVAILABLE
            report["missing"] = [t for t in (cc_m68k, runner) if shutil.which(t) is None]
            return report
        if isinstance(mb, tuple):
            report["verdict"] = BUILD_FAILED
            report["stage"] = "m68k"
            report["log_tail"] = mb[1][-500:]
            return report
        m68k_out, m68k_rc = _run(mb, runner=runner)
        report["m68k"] = {"rc": m68k_rc, "contract": project(m68k_out)}
        report.update(compare(host_out, host_rc, m68k_out, m68k_rc))
    return report


_EXIT = {EQUIVALENT: 0, DIVERGENCE: 2, M68K_TOOLCHAIN_UNAVAILABLE: 2,
         HOST_TOOLCHAIN_UNAVAILABLE: 2, BUILD_FAILED: 2}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Host/m68k witness equivalence (refinement §1).")
    ap.add_argument("--src", default=PROBE)
    ap.add_argument("--cc-host", default="gcc")
    ap.add_argument("--cc-m68k", default="m68k-linux-gnu-gcc")
    ap.add_argument("--runner", default="qemu-m68k")
    args = ap.parse_args(argv)
    report = run(src=args.src, cc_host=args.cc_host, cc_m68k=args.cc_m68k, runner=args.runner)
    print(json.dumps(report, indent=2, sort_keys=True))
    return _EXIT.get(report.get("verdict"), 2)


if __name__ == "__main__":
    sys.exit(main())
