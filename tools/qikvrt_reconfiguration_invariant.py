#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT reconfiguration invariant — executable model of Consolidate(Scale(S)) ≡ S.

Scope and honesty boundary
--------------------------
This models, and property-tests, the information-conservation invariant named in
the QIK-VRT architecture overview: for any admissible reconfiguration of the
processing structure (Scale to N(t) nodes, then Consolidate), the full relevant
state S is preserved — not only payload, but machine state, open obligations,
causal dependencies and effect evidences.

This is a LOCAL qualification of the invariant over an abstract model. It is not
a proof of the production system, of the 68000 refinement, or of any physical
correspondence. It establishes: (a) admissible, possibly-replicated
reconfiguration preserves S exactly (order-independent); (b) replicated state
survives node loss; (c) a lossy reconfiguration (unique element on a dropped
node) is DETECTED as a conservation violation and never silently accepted.

Conservation is checked against a manifest of per-element digests (hashes of the
canonical element bytes) — a checksum manifest, not the data itself — so
consolidation cannot "cheat" by already knowing S.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field


def _canon(obj) -> bytes:
    """Deterministic canonical JSON bytes."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _digest(element) -> str:
    return hashlib.sha256(_canon(list(element))).hexdigest()


@dataclass(frozen=True)
class State:
    """Full relevant system state. All relational parts are order-independent sets."""
    payload: dict = field(default_factory=dict)            # key -> value (str)
    machine_state: dict = field(default_factory=dict)      # key -> JSON-able value
    obligations: frozenset = field(default_factory=frozenset)   # (effect_id, generation, nonce)
    causal_edges: frozenset = field(default_factory=frozenset)  # (src, dst)
    evidences: frozenset = field(default_factory=frozenset)     # (key, sha256hex)

    def canonical(self) -> bytes:
        return _canon(
            {
                "payload": sorted(self.payload.items()),
                "machine_state": sorted((k, _canon(v).decode()) for k, v in self.machine_state.items()),
                "obligations": sorted(list(o) for o in self.obligations),
                "causal_edges": sorted(list(e) for e in self.causal_edges),
                "evidences": sorted(list(x) for x in self.evidences),
            }
        )

    def digest(self) -> str:
        return hashlib.sha256(self.canonical()).hexdigest()


def elements(state: State):
    """Decompose S into a set of tagged, hashable, de-duplicated elements."""
    els = set()
    for k, v in state.payload.items():
        els.add(("payload", k, v))
    for k, v in state.machine_state.items():
        els.add(("machine", k, _canon(v).decode()))
    for o in state.obligations:
        els.add(("obl", tuple(o)))
    for e in state.causal_edges:
        els.add(("edge", tuple(e)))
    for x in state.evidences:
        els.add(("evid", tuple(x)))
    return els


def from_elements(els) -> State:
    """Reassemble a State from a set of tagged elements."""
    payload, machine = {}, {}
    obligations, edges, evid = set(), set(), set()
    for el in els:
        tag = el[0]
        if tag == "payload":
            payload[el[1]] = el[2]
        elif tag == "machine":
            machine[el[1]] = json.loads(el[2])
        elif tag == "obl":
            obligations.add(tuple(el[1]))
        elif tag == "edge":
            edges.add(tuple(el[1]))
        elif tag == "evid":
            evid.add(tuple(el[1]))
        else:
            raise ValueError("unknown element tag: %r" % (tag,))
    return State(payload, machine, frozenset(obligations), frozenset(edges), frozenset(evid))


OK = "OK"
CONSERVATION_VIOLATION = "CONSERVATION_VIOLATION"


@dataclass(frozen=True)
class Distributed:
    shards: dict          # node_id -> list[element]
    manifest: frozenset   # per-element digests (checksum manifest, not the data)
    num_nodes: int


@dataclass(frozen=True)
class ConsolidationResult:
    state: State
    ok: bool
    status: str
    missing: int


def scale(state: State, num_nodes: int, replication_factor: int, rng) -> Distributed:
    """Distribute S across num_nodes with each element on `replication_factor`
    distinct nodes (admissible by construction). Deterministic given rng."""
    if num_nodes < 1:
        raise ValueError("num_nodes must be >= 1")
    if not (1 <= replication_factor <= num_nodes):
        raise ValueError("replication_factor must be in 1..num_nodes")
    els = list(elements(state))
    shards = {n: [] for n in range(num_nodes)}
    for el in els:
        targets = rng.sample(range(num_nodes), replication_factor)
        for n in targets:
            shards[n].append(el)
    manifest = frozenset(_digest(e) for e in els)
    return Distributed(shards=shards, manifest=manifest, num_nodes=num_nodes)


def scale_with_assignment(state: State, assignment: dict, num_nodes: int) -> Distributed:
    """Explicit assignment: element -> iterable of node_ids. For targeted tests.
    An element assigned to no node models a lossy (inadmissible) placement."""
    els = list(elements(state))
    shards = {n: [] for n in range(num_nodes)}
    for el in els:
        for n in assignment.get(el, ()):  # missing -> placed nowhere (loss)
            shards[n].append(el)
    manifest = frozenset(_digest(e) for e in els)
    return Distributed(shards=shards, manifest=manifest, num_nodes=num_nodes)


def consolidate(dist: Distributed, dropped_nodes=()) -> ConsolidationResult:
    """Merge surviving shards (set union = dedup) and verify conservation against
    the manifest. Fail-closed: any manifest element not recovered is a violation."""
    dropped = set(dropped_nodes)
    recovered = set()
    for node, shard in dist.shards.items():
        if node in dropped:
            continue
        recovered.update(shard)
    recovered_digests = {_digest(e) for e in recovered}
    missing = dist.manifest - recovered_digests
    state2 = from_elements(recovered)
    ok = not missing
    return ConsolidationResult(
        state=state2,
        ok=ok,
        status=OK if ok else CONSERVATION_VIOLATION,
        missing=len(missing),
    )


def invariant_holds(state: State, num_nodes: int, replication_factor: int, rng,
                    dropped_nodes=()) -> bool:
    """Consolidate(Scale(S)) == S (canonically) AND conservation verified."""
    dist = scale(state, num_nodes, replication_factor, rng)
    res = consolidate(dist, dropped_nodes=dropped_nodes)
    return res.ok and res.state.canonical() == state.canonical()


def _self_check(trials=200, seed=20261222):
    """Runnable demonstration: random admissible reconfigurations preserve S."""
    import random
    rng = random.Random(seed)
    ok = 0
    for _ in range(trials):
        n = rng.randint(1, 6)
        rf = rng.randint(1, n)
        st = _random_state(rng)
        if invariant_holds(st, n, rf, rng):
            ok += 1
    return ok, trials


def _random_state(rng):
    payload = {f"k{i}": f"v{rng.randint(0, 999)}" for i in range(rng.randint(0, 5))}
    machine = {f"reg{i}": rng.randint(0, 2**16) for i in range(rng.randint(0, 4))}
    obls = frozenset(
        (f"eff{rng.randint(0, 9)}", rng.randint(1, 5), f"nonce{rng.randint(0, 99)}")
        for _ in range(rng.randint(0, 5))
    )
    nodes = [f"ev{i}" for i in range(rng.randint(2, 6))]
    edges = frozenset(
        (rng.choice(nodes), rng.choice(nodes)) for _ in range(rng.randint(0, 5))
    )
    evid = frozenset(
        (f"key{rng.randint(0, 9)}", hashlib.sha256(str(rng.random()).encode()).hexdigest())
        for _ in range(rng.randint(0, 4))
    )
    return State(payload, machine, obls, edges, evid)


def main(argv=None):
    ok, trials = _self_check()
    print(json.dumps({
        "model": "qikvrt_reconfiguration_invariant",
        "invariant": "Consolidate(Scale(S)) == S",
        "trials": trials,
        "held": ok,
        "all_held": ok == trials,
        "scope": "local model qualification only; not a production, refinement, or physical proof",
    }, indent=2, sort_keys=True))
    return 0 if ok == trials else 1


if __name__ == "__main__":
    import sys
    sys.exit(main())
