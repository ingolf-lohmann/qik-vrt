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

# Liveness / arrhythmia verdicts (the "long-term EKG" of the pipeline heartbeat)
L_ALIVE_STABLE = "ALIVE_STABLE"
L_ALIVE_CHRONIC_NONFATAL = "ALIVE_CHRONIC_NONFATAL"
L_BRADYCARDIA_LENGTHENING = "BRADYCARDIA_LENGTHENING"
L_FLATLINE = "FLATLINE"
L_INSUFFICIENT = "INSUFFICIENT_SAMPLES"

DEFAULT_RR_FACTOR = 3.0          # trailing gap > factor * median R-R => flatline
DEFAULT_LENGTHEN_FACTOR = 2.0    # late mean / early mean >= factor => lengthening
DEFAULT_OK_STATUS = "PASS"
DEFAULT_SETTLE_WINDOWS = 3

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


def load_records(series_dir, ts_field=DEFAULT_TS_FIELD, status_field=DEFAULT_STATUS_FIELD):
    """Time-sorted list of {"epoch","name","status"}. Read-only. Fail-closed JSON."""
    if not os.path.isdir(series_dir):
        return [], []
    recs = []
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
        status = obj.get(status_field) if isinstance(obj, dict) else None
        recs.append({"epoch": dt.timestamp(), "name": name, "status": status})
    recs.sort(key=lambda r: r["epoch"])
    return recs, skipped


def liveness(records, as_of=None, rr_factor=DEFAULT_RR_FACTOR,
             lengthen_factor=DEFAULT_LENGTHEN_FACTOR, ok_status=DEFAULT_OK_STATUS):
    """Classify the pipeline "heartbeat" from a self-recorded trace (K7/K8).

    as_of: reference epoch for the trailing gap (staleness). None => use the
    last beat (assesses the trace's internal rhythm only, trailing gap 0).
    Read-only measurement; this never asserts autonomy.
    """
    n = len(records)
    out = {"beats": n}
    if n < MIN_SAMPLES_FOR_DYNAMICS:
        out["verdict"] = L_INSUFFICIENT
        return out
    epochs = [r["epoch"] for r in records]
    iv = intervals(epochs)
    med = _median(iv)
    rr_threshold = rr_factor * med
    last = epochs[-1]
    ref = last if as_of is None else as_of
    trailing_gap = max(0.0, ref - last)

    # Trend: late-interval mean vs early-interval mean (bradycardia/lengthening).
    half = len(iv) // 2
    early = iv[:half] or iv
    late = iv[half:] or iv
    early_mean = sum(early) / len(early)
    late_mean = sum(late) / len(late)
    lengthening_ratio = (late_mean / early_mean) if early_mean > 0 else math.inf

    failing = sum(1 for r in records if r["status"] is not None and r["status"] != ok_status)

    out.update({
        "median_rr_seconds": med,
        "rr_threshold_seconds": rr_threshold,
        "trailing_gap_seconds": trailing_gap,
        "lengthening_ratio": lengthening_ratio,
        "failing_beats": failing,
        "as_of_supplied": as_of is not None,
    })

    if trailing_gap > rr_threshold:
        out["verdict"] = L_FLATLINE
    elif lengthening_ratio >= lengthen_factor:
        out["verdict"] = L_BRADYCARDIA_LENGTHENING
    elif failing > 0:
        out["verdict"] = L_ALIVE_CHRONIC_NONFATAL
    else:
        out["verdict"] = L_ALIVE_STABLE
    return out


def is_settled(records, windows=DEFAULT_SETTLE_WINDOWS, **lv_kwargs):
    """Is the liveness picture no longer changing over the trailing windows?

    Splits the trace into `windows` consecutive equal windows and computes the
    per-window liveness verdict (internal rhythm, as_of=None). Settled when all
    window verdicts are identical and none is INSUFFICIENT. Answers "measured
    long enough for a stable, unchanging picture" (K8).
    """
    n = len(records)
    detail = {"windows": windows}
    if windows < 2 or n < windows * MIN_SAMPLES_FOR_DYNAMICS:
        detail["settled"] = False
        detail["reason"] = "INSUFFICIENT_FOR_WINDOWING"
        detail["window_verdicts"] = []
        return detail
    size = n // windows
    verdicts = []
    for w in range(windows):
        start = w * size
        end = n if w == windows - 1 else (w + 1) * size
        verdicts.append(liveness(records[start:end], as_of=None, **lv_kwargs)["verdict"])
    settled = len(set(verdicts)) == 1 and L_INSUFFICIENT not in verdicts
    detail["settled"] = settled
    detail["window_verdicts"] = verdicts
    return detail


# verdict -> process exit code (verdict-bound, like the diagnose tool)
_EXIT = {
    V_OBSERVABLE: 0,
    V_IRREGULAR: 2,
    V_UNDERSAMPLED: 2,
    V_INSUFFICIENT: 2,
    V_NO_SERIES: 2,
}

_EXIT_LIVENESS = {
    L_ALIVE_STABLE: 0,
    L_ALIVE_CHRONIC_NONFATAL: 0,
    L_BRADYCARDIA_LENGTHENING: 2,
    L_FLATLINE: 2,
    L_INSUFFICIENT: 2,
}


def run(series_dir, ts_field=DEFAULT_TS_FIELD, status_field=DEFAULT_STATUS_FIELD,
        event_period=None, cv_limit=DEFAULT_CV_LIMIT, as_of=None,
        rr_factor=DEFAULT_RR_FACTOR, lengthen_factor=DEFAULT_LENGTHEN_FACTOR,
        ok_status=DEFAULT_OK_STATUS, settle_windows=DEFAULT_SETTLE_WINDOWS):
    times, skipped = load_series(series_dir, ts_field=ts_field)
    report = assess(times, event_period=event_period, cv_limit=cv_limit)
    report["series_dir"] = series_dir
    report["timestamp_field"] = ts_field
    if skipped:
        report["skipped_records"] = len(skipped)

    # Long-term EKG: liveness / arrhythmia + stability of the picture.
    records, _ = load_records(series_dir, ts_field=ts_field, status_field=status_field)
    lv = liveness(records, as_of=as_of, rr_factor=rr_factor,
                  lengthen_factor=lengthen_factor, ok_status=ok_status)
    report["liveness"] = lv
    report["settled"] = is_settled(records, windows=settle_windows,
                                    rr_factor=rr_factor,
                                    lengthen_factor=lengthen_factor,
                                    ok_status=ok_status)

    report["read_only"] = True
    report["proves_autonomy"] = False
    report["note"] = (
        "Measurement only (K7/K8): sampling adequacy + pipeline-heartbeat "
        "liveness. Does not establish absence of principal impulse and does "
        "not certify autonomy."
    )
    return report


def _combined_exit(report):
    a = _EXIT.get(report.get("verdict"), 2)
    lv = _EXIT_LIVENESS.get(report.get("liveness", {}).get("verdict"), 2)
    return max(a, lv)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only continuation sampler + heartbeat EKG (K7/K8).")
    ap.add_argument("--series-dir", default=DEFAULT_SERIES_DIR)
    ap.add_argument("--timestamp-field", default=DEFAULT_TS_FIELD)
    ap.add_argument("--status-field", default=DEFAULT_STATUS_FIELD)
    ap.add_argument("--event-period", type=float, default=None,
                    help="Shortest change timescale to resolve, in seconds (Nyquist target).")
    ap.add_argument("--cv-limit", type=float, default=DEFAULT_CV_LIMIT)
    ap.add_argument("--rr-factor", type=float, default=DEFAULT_RR_FACTOR,
                    help="Flatline when trailing gap exceeds factor * median R-R interval.")
    ap.add_argument("--lengthen-factor", type=float, default=DEFAULT_LENGTHEN_FACTOR)
    ap.add_argument("--ok-status", default=DEFAULT_OK_STATUS)
    ap.add_argument("--as-of", default=None,
                    help="Reference time for staleness: an ISO-8601 instant or 'now'. "
                         "Default: the last recorded beat (internal rhythm only).")
    ap.add_argument("--settle-windows", type=int, default=DEFAULT_SETTLE_WINDOWS)
    args = ap.parse_args(argv)

    as_of = None
    if args.as_of == "now":
        as_of = datetime.now(timezone.utc).timestamp()
    elif args.as_of:
        as_of = _parse_iso8601(args.as_of).timestamp()

    report = run(args.series_dir, ts_field=args.timestamp_field,
                 status_field=args.status_field, event_period=args.event_period,
                 cv_limit=args.cv_limit, as_of=as_of, rr_factor=args.rr_factor,
                 lengthen_factor=args.lengthen_factor, ok_status=args.ok_status,
                 settle_windows=args.settle_windows)
    print(json.dumps(report, indent=2, sort_keys=True))
    return _combined_exit(report)


if __name__ == "__main__":
    sys.exit(main())
