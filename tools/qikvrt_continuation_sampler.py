#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT continuation sampler — read-only dynamics/Nyquist analyzer.

Scope and honesty boundary
--------------------------
This tool realizes the MEASUREMENT side of acceptance criteria K7
(non-perturbing observability) and K8 (dynamics by adequate sampling). It
reconstructs a time series of continuation evidence from already-persisted,
immutable, self-recorded records (the "redundant imprint", in the sense of
Zurek's Quantum Darwinism) and evaluates whether the sampling resolves the
relevant event frequency under the Shannon/Nyquist theorem.

It is strictly read-only: it never writes, never mutates repository state,
never contacts the network, and triggers no workflow or agent. Reading these
records therefore does not perturb the system (K7).

It does NOT prove autonomy. It cannot establish the premise (no principal
impulse); it only measures whether an observed series is sampled densely and
regularly enough to describe a dynamic rather than a single snapshot. The
acceptance verdict remains a human/independent judgement over the evidence;
this tool emits facts, not the verdict "passed".
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone

DEFAULT_SERIES_DIR = "evidence/seed_dashboard/runs"
DEFAULT_TS_FIELD = "generated_utc"
DEFAULT_STATUS_FIELD = "status"

# Verdicts
V_OBSERVABLE = "OBSERVABLE_DYNAMICS"
V_UNDERSAMPLED = "UNDERSAMPLED_ALIASING_RISK"
V_IRREGULAR = "IRREGULAR_SAMPLING"
V_INSUFFICIENT = "INSUFFICIENT_SAMPLES"
V_NO_SERIES = "NO_SERIES"

# A snapshot (fewer than this many samples) cannot describe a dynamic.
MIN_SAMPLES_FOR_DYNAMICS = 3
# Max coefficient of variation of intervals still called "regular enough".
DEFAULT_CV_LIMIT = 0.75


def _parse_iso8601(text):
    """Parse an ISO-8601 timestamp, tolerating a trailing 'Z'. UTC-aware."""
    if not isinstance(text, str) or not text:
        raise ValueError("timestamp missing or not a string")
    t = text.strip()
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_series(series_dir, ts_field=DEFAULT_TS_FIELD):
    """Return a time-sorted list of (epoch_seconds, record_name) from a dir.

    Read-only. Records without a parseable timestamp field are skipped and
    reported separately; a corrupt JSON file is a fail-closed error.
    """
    if not os.path.isdir(series_dir):
        return [], []
    times = []
    skipped = []
    for name in sorted(os.listdir(series_dir)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(series_dir, name)
        if not os.path.isfile(path):
            continue
        with open(path, "r", encoding="utf-8") as fh:
            obj = json.load(fh)  # fail-closed on corrupt JSON
        raw = obj.get(ts_field) if isinstance(obj, dict) else None
        try:
            dt = _parse_iso8601(raw)
        except (ValueError, TypeError):
            skipped.append(name)
            continue
        times.append((dt.timestamp(), name))
    times.sort(key=lambda x: x[0])
    return times, skipped


def intervals(epochs):
    """Consecutive inter-sample intervals in seconds (non-negative)."""
    return [b - a for a, b in zip(epochs, epochs[1:])]


def _median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def assess(times, event_period=None, cv_limit=DEFAULT_CV_LIMIT):
    """Evaluate sampling adequacy. Pure function over a loaded series.

    event_period: shortest change timescale (seconds) to resolve. If given,
    Nyquist requires the coarsest gap <= event_period / 2.
    """
    n = len(times)
    result = {"samples": n}
    if n == 0:
        result["verdict"] = V_NO_SERIES
        return result
    epochs = [e for e, _ in times]
    result["span_seconds"] = epochs[-1] - epochs[0]
    if n < MIN_SAMPLES_FOR_DYNAMICS:
        result["verdict"] = V_INSUFFICIENT
        result["needed_samples"] = MIN_SAMPLES_FOR_DYNAMICS
        return result

    iv = intervals(epochs)
    max_gap = max(iv)
    min_gap = min(iv)
    mean_gap = sum(iv) / len(iv)
    med_gap = _median(iv)
    # population standard deviation of intervals
    var = sum((x - mean_gap) ** 2 for x in iv) / len(iv)
    std = math.sqrt(var)
    cv = (std / mean_gap) if mean_gap > 0 else math.inf

    result.update(
        {
            "min_interval_seconds": min_gap,
            "max_interval_seconds": max_gap,
            "mean_interval_seconds": mean_gap,
            "median_interval_seconds": med_gap,
            "interval_cv": cv,
            # Highest frequency resolvable given the COARSEST gap (Nyquist).
            "nyquist_frequency_hz": (1.0 / (2.0 * max_gap)) if max_gap > 0 else math.inf,
        }
    )

    if event_period is not None:
        if event_period <= 0:
            raise ValueError("event_period must be positive")
        required_max = event_period / 2.0
        result["event_period_seconds"] = event_period
        result["required_max_interval_seconds"] = required_max
        if max_gap <= required_max:
            result["verdict"] = V_OBSERVABLE
        else:
            result["verdict"] = V_UNDERSAMPLED
        return result

    # No target period: can only judge regularity (aliasing risk).
    result["cv_limit"] = cv_limit
    result["verdict"] = V_OBSERVABLE if cv <= cv_limit else V_IRREGULAR
    return result


# verdict -> process exit code (verdict-bound, like the diagnose tool)
_EXIT = {
    V_OBSERVABLE: 0,
    V_IRREGULAR: 2,
    V_UNDERSAMPLED: 2,
    V_INSUFFICIENT: 2,
    V_NO_SERIES: 2,
}


def run(series_dir, ts_field=DEFAULT_TS_FIELD, event_period=None,
        cv_limit=DEFAULT_CV_LIMIT):
    times, skipped = load_series(series_dir, ts_field=ts_field)
    report = assess(times, event_period=event_period, cv_limit=cv_limit)
    report["series_dir"] = series_dir
    report["timestamp_field"] = ts_field
    if skipped:
        report["skipped_records"] = len(skipped)
    report["read_only"] = True
    report["proves_autonomy"] = False
    report["note"] = (
        "Measurement of sampling adequacy only (K7/K8). Does not establish "
        "absence of principal impulse and does not certify autonomy."
    )
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only continuation dynamics sampler (K7/K8).")
    ap.add_argument("--series-dir", default=DEFAULT_SERIES_DIR)
    ap.add_argument("--timestamp-field", default=DEFAULT_TS_FIELD)
    ap.add_argument("--event-period", type=float, default=None,
                    help="Shortest change timescale to resolve, in seconds (Nyquist target).")
    ap.add_argument("--cv-limit", type=float, default=DEFAULT_CV_LIMIT)
    args = ap.parse_args(argv)
    report = run(args.series_dir, ts_field=args.timestamp_field,
                 event_period=args.event_period, cv_limit=args.cv_limit)
    print(json.dumps(report, indent=2, sort_keys=True))
    return _EXIT.get(report.get("verdict"), 2)


if __name__ == "__main__":
    sys.exit(main())
