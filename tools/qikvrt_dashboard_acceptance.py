#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Prove, durably and on an open-ended schedule, that the Wertzuwachs dashboard
not only produces the value but reflects it as suitable evidence and keeps it
available at its external acceptance boundary.

This probes the published deep link, checks that it serves the specified page
(HTTP 200 and the specified title marker — not merely any response), reads the
machine-checked metrics the dashboard reports, and classifies delivery liveness
(local data present is not acceptance; only the served page is). It writes an
anchored evidence record and appends to an evidence log, so the value increment
is reflected as verifiable, available evidence over indefinite time. Stdlib
only; the liveness detector is used when present, else a direct verdict.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

DEEP_LINK = "https://ingolf-lohmann.github.io/qik-vrt/wertzuwachs/"
SPEC_MARKER = "Wertzuwachs wird"  # the specified page title; its presence proves the spec is served
DATA_REL = "docs/wertzuwachs/data.json"
LATEST_REL = "docs/wertzuwachs/acceptance.json"  # Pages-served, so the dashboard can reflect it
LOG_REL = "evidence/dashboard/ACCEPTANCE_LOG.jsonl"  # durable append-only evidence trail

ACCEPTED = "ACCEPTED"
VIOLATION = "DELIVERY_LIVENESS_VIOLATION"
PROGRESSING = "PROGRESSING"


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _source_commit(root: Path) -> str:
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"


def probe(url: str = DEEP_LINK, *, timeout: float = 15.0) -> dict:
    """Probe the external acceptance boundary: HTTP status and whether the served
    page carries the specified marker. Network failure is an honest negative."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "qikvrt-dashboard-acceptance"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https host)
            status = resp.status
            body = resp.read(200_000).decode("utf-8", "replace")
        return {"http_status": status, "serves_spec": status == 200 and SPEC_MARKER in body}
    except urllib.error.HTTPError as exc:
        return {"http_status": exc.code, "serves_spec": False}
    except Exception as exc:
        return {"http_status": 0, "serves_spec": False, "error": type(exc).__name__}


def _metrics(root: Path) -> dict:
    try:
        d = json.loads((root / DATA_REL).read_text(encoding="utf-8"))
        return {k: d.get(k) for k in ("kernel_checked", "theorems_in_package", "open_obligations")}
    except Exception:
        return {}


def _history_signals(root: Path, limit: int = 12) -> list[str]:
    path = root / LOG_REL
    if not path.is_file():
        return []
    signals = []
    for line in path.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            signals.append(json.loads(line))
        except Exception:
            continue
    return signals


def classify(root: Path, serves_spec: bool, http_status: int) -> dict:
    """Acceptance verdict. Uses the delivery-liveness detector when available so a
    persistently unavailable deep link — even with local data present — registers
    as a violation, not as silence."""
    signal = f"HTTP {http_status}" + ("+spec" if serves_spec else "")
    if serves_spec:
        return {"state": ACCEPTED, "reason": "deep link serves the specified page", "acceptance_signal": signal}
    sys.path.insert(0, str(root / "tools"))
    try:
        import qikvrt_delivery_liveness as L  # type: ignore
    except Exception:
        return {"state": PROGRESSING if http_status == 0 else VIOLATION,
                "reason": "deep link does not serve the specified page (liveness detector absent)",
                "acceptance_signal": signal}
    prior = _history_signals(root)
    obs = [L.Observation(at=s.get("checked_at", ""), accepted=bool(s.get("serves_spec")),
                         acceptance_signal=s.get("acceptance_signal", ""), local_green=True)
           for s in prior]
    obs.append(L.Observation(at=_now(), accepted=False, acceptance_signal=signal, local_green=True))
    r = L.evaluate(obs, min_stall=3)
    return {"state": r["state"], "reason": r["reason"], "acceptance_signal": signal,
            "stalled": r.get("stalled")}


def build_record(root: Path) -> dict:
    p = probe()
    verdict = classify(root, p.get("serves_spec", False), p.get("http_status", 0))
    return {
        "schema": "qikvrt_dashboard_acceptance_v1",
        "checked_at": _now(),
        "source_commit": _source_commit(root),
        "deep_link": DEEP_LINK,
        "http_status": p.get("http_status"),
        "serves_spec": p.get("serves_spec", False),
        "metrics": _metrics(root),
        "verdict": verdict["state"],
        "reason": verdict["reason"],
        "acceptance_signal": verdict["acceptance_signal"],
        "note": "Local data is not acceptance; only the served page is. "
                "Availability is re-verified on an open-ended schedule.",
    }


def write_evidence(root: Path, record: dict) -> bool:
    """Persist the evidence. Append to the log only on state change to keep the
    durable record meaningful and low-noise; always refresh the LATEST pointer."""
    (root / LATEST_REL).parent.mkdir(parents=True, exist_ok=True)
    log = root / LOG_REL
    log.parent.mkdir(parents=True, exist_ok=True)
    last = None
    if log.is_file():
        lines = log.read_text(encoding="utf-8").splitlines()
        if lines:
            try:
                last = json.loads(lines[-1])
            except Exception:
                last = None
    changed = not last or (last.get("verdict") != record["verdict"] or last.get("http_status") != record["http_status"])
    (root / LATEST_REL).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if changed:
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return changed


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    root = Path(argv[0]).resolve() if argv else Path.cwd()
    record = build_record(root)
    changed = write_evidence(root, record)
    print(json.dumps(record, ensure_ascii=False))
    print(f"verdict={record['verdict']} changed={changed}")
    return 0 if record["verdict"] == ACCEPTED else 1


if __name__ == "__main__":
    raise SystemExit(main())
