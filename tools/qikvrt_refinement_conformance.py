#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT refinement-conformance harness for α ∘ δ_phys = δ_virt ∘ α.

Scope and honesty boundary
--------------------------
This harness qualifies the *comparison method* for the semantic-equivalence
obligation named in the architecture overview (§1): for each specified MC68000
operation, applying the physical transition then the abstraction α must equal
applying α then the virtual transition — the commuting square.

It is pluggable: `delta_phys`, `delta_virt` and `alpha` are injected. In
production, `delta_phys` is a trusted MC68000 oracle (real hardware traces or an
independent, trusted emulator) and `delta_virt` is the production virtual-Mega-ST
adapter. The *proof* is only discharged when the harness runs against those real
artifacts — a human-authorized step on the build host. This file ships a small,
well-defined MC68000 subset with two independent reference implementations so the
harness logic itself is tested (it must report EQUIVALENT when two correct
implementations agree, and DIVERGENCE when one is wrong). It emits facts, never
a DONE, and is fail-closed when an oracle is absent.
"""
from __future__ import annotations

import argparse
import json
import random
import sys

MASK = 0xFFFFFFFF
SIGN = 0x80000000

EQUIVALENT = "EQUIVALENT"
DIVERGENCE = "DIVERGENCE"
ORACLE_UNAVAILABLE = "ORACLE_UNAVAILABLE"
EMPTY_CORPUS = "EMPTY_CORPUS"


def _mask(v):
    return v & MASK


def _flags_logic(res):
    return {"N": 1 if res & SIGN else 0, "Z": 1 if res == 0 else 0, "V": 0, "C": 0}


def new_state(regs=None, flags=None):
    s = {"D": [0] * 8, "flags": {"N": 0, "Z": 0, "V": 0, "C": 0}}
    if regs:
        for i, v in enumerate(regs):
            s["D"][i] = _mask(v)
    if flags:
        s["flags"].update(flags)
    return s


def _copy(s):
    return {"D": list(s["D"]), "flags": dict(s["flags"])}


# ---- Implementation A (reference): direct 32-bit semantics ----
def delta_ref(state, instr):
    s = _copy(state)
    op = instr[0]
    D = s["D"]
    f = s["flags"]
    if op == "MOVE":
        v = D[instr[1]]
        D[instr[2]] = v
        f.update(_flags_logic(v))
    elif op == "MOVEQ":
        imm = instr[1] & 0xFF
        v = _mask(imm - 0x100) if imm & 0x80 else imm
        D[instr[2]] = v
        f.update(_flags_logic(v))
    elif op == "CLR":
        D[instr[1]] = 0
        f.update({"N": 0, "Z": 1, "V": 0, "C": 0})
    elif op in ("AND", "OR"):
        a, b = D[instr[2]], D[instr[1]]
        v = (a & b) if op == "AND" else (a | b)
        D[instr[2]] = v
        f.update(_flags_logic(v))
    elif op in ("ADD", "SUB"):
        a, b = D[instr[2]], D[instr[1]]
        raw = a + b if op == "ADD" else a - b
        v = _mask(raw)
        carry = 1 if (raw > MASK or raw < 0) else 0
        sa, sb, sv = a & SIGN, b & SIGN, v & SIGN
        if op == "ADD":
            overflow = 1 if (sa == sb and sv != sa) else 0
        else:
            overflow = 1 if (sa != sb and sv != sa) else 0
        D[instr[2]] = v
        f.update({"N": 1 if sv else 0, "Z": 1 if v == 0 else 0, "V": overflow, "C": carry})
    else:
        raise ValueError("unsupported op: %r" % (op,))
    return s


# ---- Implementation B (independent virtual): compute in Python big-int, then mask ----
def delta_virt(state, instr):
    s = _copy(state)
    op = instr[0]
    D = s["D"]

    def setflags(value, v=0, c=0):
        s["flags"] = {"N": 1 if (value & SIGN) else 0, "Z": 1 if value == 0 else 0, "V": v, "C": c}

    if op == "MOVE":
        D[instr[2]] = D[instr[1]]
        setflags(D[instr[2]])
    elif op == "MOVEQ":
        imm = instr[1] & 0xFF
        D[instr[2]] = ((imm - 0x100) & MASK) if (imm & 0x80) else imm
        setflags(D[instr[2]])
    elif op == "CLR":
        D[instr[1]] = 0
        s["flags"] = {"N": 0, "Z": 1, "V": 0, "C": 0}
    elif op == "AND":
        D[instr[2]] = D[instr[2]] & D[instr[1]]
        setflags(D[instr[2]])
    elif op == "OR":
        D[instr[2]] = D[instr[2]] | D[instr[1]]
        setflags(D[instr[2]])
    elif op in ("ADD", "SUB"):
        a, b = D[instr[2]], D[instr[1]]
        total = (a + b) if op == "ADD" else (a - b)
        v = total & MASK
        c = 1 if (total < 0 or total > MASK) else 0
        sa, sb, sv = (a >> 31) & 1, (b >> 31) & 1, (v >> 31) & 1
        ov = (1 if (sa == sb and sv != sa) else 0) if op == "ADD" else (1 if (sa != sb and sv != sa) else 0)
        D[instr[2]] = v
        setflags(v, v=ov, c=c)
    else:
        raise ValueError("unsupported op: %r" % (op,))
    return s


def alpha_identity(state):
    """Abstraction α. Identity over the modelled contract state (pluggable)."""
    return _copy(state)


def _eq(a, b):
    return a["D"] == b["D"] and a["flags"] == b["flags"]


def verify_refinement(cases, delta_phys, delta_virt_fn, alpha):
    """Check α(δ_phys(s,u)) == δ_virt(α(s),u) for every (s,u) in cases."""
    if delta_phys is None or delta_virt_fn is None:
        return {"verdict": ORACLE_UNAVAILABLE, "checked": 0,
                "reason": "a transition function (oracle or virtual) was not provided"}
    if not cases:
        return {"verdict": EMPTY_CORPUS, "checked": 0}
    checked = 0
    for state, instr in cases:
        left = alpha(delta_phys(state, instr))
        right = delta_virt_fn(alpha(state), instr)
        checked += 1
        if not _eq(left, right):
            return {"verdict": DIVERGENCE, "checked": checked,
                    "first_mismatch": {"instr": list(instr),
                                       "alpha_delta_phys": left, "delta_virt_alpha": right}}
    return {"verdict": EQUIVALENT, "checked": checked}


_OPS2 = ("MOVE", "ADD", "SUB", "AND", "OR")


def generate_corpus(n=400, seed=68000):
    rng = random.Random(seed)
    cases = []
    edge = [0, 1, 0x7FFFFFFF, 0x80000000, MASK, 0x12345678]
    for _ in range(n):
        regs = [rng.choice(edge) if rng.random() < 0.5 else rng.randint(0, MASK) for _ in range(8)]
        st = new_state(regs)
        r = rng.random()
        if r < 0.7:
            cases.append((st, (rng.choice(_OPS2), rng.randint(0, 7), rng.randint(0, 7))))
        elif r < 0.85:
            cases.append((st, ("MOVEQ", rng.randint(0, 255), rng.randint(0, 7))))
        else:
            cases.append((st, ("CLR", rng.randint(0, 7))))
    return cases


def run(seed=68000, n=400):
    cases = generate_corpus(n=n, seed=seed)
    report = verify_refinement(cases, delta_ref, delta_virt, alpha_identity)
    report.update({
        "operation_subset": list(_OPS2) + ["MOVEQ", "CLR"],
        "note": ("Self-test over two independent subset implementations. Discharges "
                 "the production refinement obligation only when run with a trusted "
                 "MC68000 oracle as delta_phys and the production virtual adapter as "
                 "delta_virt. Emits facts, not DONE."),
        "proves_production_refinement": False,
    })
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Refinement-conformance harness (self-test).")
    ap.add_argument("--seed", type=int, default=68000)
    ap.add_argument("--cases", type=int, default=400)
    args = ap.parse_args(argv)
    report = run(seed=args.seed, n=args.cases)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == EQUIVALENT else 2


if __name__ == "__main__":
    sys.exit(main())
