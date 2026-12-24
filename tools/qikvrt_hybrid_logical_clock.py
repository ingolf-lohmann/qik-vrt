#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT Hybrid Logical Clock (HLC) for mesh-wide causal time ordering.

Perfect physical simultaneity across hosts is unattainable, so the mesh orders
events with a Hybrid Logical Clock (Kulkarni et al., 2014): each timestamp
carries a physical component `l` (ms, kept close to wall-clock) and a logical
counter `c`, plus the node id. This yields a single total order that is
consistent with causality (if event a happened-before b, then hlc(a) < hlc(b)),
while `l` stays within a bounded skew of real time so timestamps remain humanly
meaningful. It complements, and does not replace, physical clock discipline
(NTP/chrony/PTP) on the hosts.

Pure standard library; the physical clock is injectable for deterministic tests.
This module only computes timestamps; it performs no I/O, host access or mutation.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

DEFAULT_MAX_SKEW_MS = 250  # suspected drift threshold vs a peer / wall-clock


def _now_ms():
    return int(time.time() * 1000)


@dataclass(order=True)
class Stamp:
    """A totally ordered HLC timestamp. Order is (l, c, node)."""
    l: int
    c: int
    node: str

    def encode(self) -> str:
        return f"{self.l}.{self.c:06d}.{self.node}"

    @staticmethod
    def decode(s: str) -> "Stamp":
        l, c, node = s.split(".", 2)
        return Stamp(int(l), int(c), node)

    def as_dict(self) -> dict:
        return {"l": self.l, "c": self.c, "node": self.node, "encoded": self.encode()}


class HybridLogicalClock:
    def __init__(self, node: str, clock=_now_ms, max_skew_ms: int = DEFAULT_MAX_SKEW_MS):
        if not node:
            raise ValueError("node id required")
        self.node = node
        self._clock = clock
        self.max_skew_ms = max_skew_ms
        self.l = 0
        self.c = 0
        self.max_drift_ms = 0  # largest observed (l - physical), i.e. how far ahead of wall-clock

    def _track_drift(self, pt):
        self.max_drift_ms = max(self.max_drift_ms, self.l - pt)

    def local(self) -> Stamp:
        """Stamp a local step (and a send)."""
        pt = self._clock()
        l_new = max(self.l, pt)
        self.c = self.c + 1 if l_new == self.l else 0
        self.l = l_new
        self._track_drift(pt)
        return Stamp(self.l, self.c, self.node)

    # Alias: sending an event is just a local event whose stamp travels with it.
    send = local

    def recv(self, remote: Stamp) -> Stamp:
        """Merge a received remote stamp and stamp the receive event."""
        pt = self._clock()
        l_new = max(self.l, remote.l, pt)
        if l_new == self.l == remote.l:
            self.c = max(self.c, remote.c) + 1
        elif l_new == self.l:
            self.c += 1
        elif l_new == remote.l:
            self.c = remote.c + 1
        else:
            self.c = 0
        self.l = l_new
        self._track_drift(pt)
        return Stamp(self.l, self.c, self.node)

    def drift_suspect(self, remote: Stamp) -> bool:
        """True if a peer's physical component is implausibly ahead of ours -> physical
        clock discipline (NTP/chrony/PTP) is needed; the logical order still holds."""
        return (remote.l - self._clock()) > self.max_skew_ms


def total_order(stamps):
    """Return stamps in the mesh-wide total causal order."""
    return sorted(stamps)


if __name__ == "__main__":
    import json
    import sys
    # Demo / self-describe (no I/O beyond stdout).
    a = HybridLogicalClock("nodeA")
    b = HybridLogicalClock("nodeB")
    s1 = a.local()
    s2 = b.recv(s1)       # causally after s1
    s3 = a.local()
    ordered = [s.encode() for s in total_order([s3, s2, s1])]
    print(json.dumps({"s1": s1.as_dict(), "s2_after_recv": s2.as_dict(),
                      "s3": s3.as_dict(), "total_order": ordered,
                      "causal_ok": s1 < s2}, indent=2))
    sys.exit(0)
