#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Additive TEMDD time dimension (Path B): a separate, derived HLC projection.

The canonical event store ``temdd/events.sqlite3`` is NEVER opened for writing
here and its schema is never changed (invariant I1) and its bytes / frontier
stay identical (I2). The hybrid-logical-clock stamp for every event is a pure,
deterministic function of the canonical events: their immutable ``seq`` order
and the durable wall-clock ``recorded_at`` already sealed inside each event
body. Because the projection is fully derived, the canonical store is the sole
authoritative commit coordinator (REUSE_BEFORE_CREATE): there is no second
durable authority to keep atomically in step, so a crash between an event
commit and a time write cannot lose or tear authoritative state -- ``reconcile``
simply rebuilds the projection from the canonical events (I4 atomicity, I5
crash recovery). Determinism over an immutable order makes the result identical
across restarts (I6 monotonicity). Each stamp is bound to a unique event
identity (I3). The time frontier is an independent anchor bound to the same
epoch (I9 / A5b). The projection lives OUTSIDE the sealed state directory, so
it is never part of the sealed self-host artifact; it is rebuilt from the
canonical events after any export/snapshot/restore, which is lossless because
it is derivable (I7).

This module reuses the standalone HLC (tools/qikvrt_hybrid_logical_clock.py,
PR #836) unchanged for the stamping algebra.
"""
from __future__ import annotations

import argparse
import contextlib
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

# Reuse the standalone HLC module (#836) wherever it is importable.
try:
    from tools.qikvrt_hybrid_logical_clock import HybridLogicalClock, Stamp
except ImportError:  # pragma: no cover - import path fallback
    _here = Path(__file__).resolve().parents[1]
    if str(_here / "tools") not in sys.path:
        sys.path.insert(0, str(_here / "tools"))
    from qikvrt_hybrid_logical_clock import HybridLogicalClock, Stamp

TIME_SCHEMA = "qikvrt_temdd_time_dimension_v1"
_EPOCH = re.compile(r"[0-9a-f]{32}\Z")
_STAMP = re.compile(r"[0-9]+\.[0-9]{6}\.[^.\s]+\Z")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def _recorded_ms(recorded_at):
    """Milliseconds of the durable, sealed wall-clock stamp of an event body."""
    if not isinstance(recorded_at, str) or not recorded_at.endswith("Z"):
        raise ValueError("TIME_DIMENSION_EVENT_RECORDED_AT_REQUIRED")
    moment = datetime.fromisoformat(recorded_at.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("TIME_DIMENSION_EVENT_RECORDED_AT_REQUIRED")
    return int(moment.timestamp() * 1000)


def _inbound_stamp(body):
    """Optional remote stamp a producer sealed into the event, for cross-node
    receive-merge. Absent for ordinary local steps. Carried inside the canonical
    event body, so it is itself durable and derivable -- never a second store."""
    payload = body.get("payload")
    if not isinstance(payload, dict):
        return None
    raw = payload.get("hlc_inbound")
    if raw is None:
        return None
    if not isinstance(raw, str) or not _STAMP.fullmatch(raw):
        raise ValueError("TIME_DIMENSION_INBOUND_STAMP_INVALID")
    return Stamp.decode(raw)


class TimeDimension:
    """Derived HLC projection of a canonical TEMDD event store.

    ``events_store`` is the canonical ``temdd/events.sqlite3`` (opened read-only
    only). ``time_dir`` is a directory OUTSIDE the sealed state directory where
    the separate ``event_time.sqlite3`` projection is persisted.
    """

    def __init__(self, events_store, time_dir):
        self.events_store = Path(events_store)
        self.time_dir = Path(time_dir)
        self.store = self.time_dir / "event_time.sqlite3"

    # -- canonical (read-only) ------------------------------------------------
    @contextlib.contextmanager
    def _events(self):
        if self.events_store.is_symlink() or not self.events_store.is_file():
            raise ValueError("TIME_DIMENSION_CANONICAL_STORE_REQUIRED")
        db = sqlite3.connect(self.events_store.absolute().as_uri() + "?mode=ro",
                             uri=True, timeout=5)
        try:
            db.execute("PRAGMA query_only=ON")
            yield db
        finally:
            db.close()

    def _canonical_epoch(self, db):
        meta = dict(db.execute("SELECT key,value FROM meta"))
        epoch = meta.get("epoch", "")
        if not _EPOCH.fullmatch(epoch):
            raise ValueError("TIME_DIMENSION_UNKNOWN_CANONICAL_EPOCH")
        return epoch

    def _derive(self, db):
        """Deterministically derive one HLC stamp per canonical event, in seq
        order, seeded by each event's sealed recorded_at. Pure function of the
        canonical store -- same input bytes always give the same projection."""
        epoch = self._canonical_epoch(db)
        cell = {"pt": 0}
        clock = HybridLogicalClock("ledger:" + epoch[:8], clock=lambda: cell["pt"])
        rows = []
        with contextlib.closing(db.execute(
                "SELECT seq,binding,source,native_id,body,body_digest "
                "FROM events ORDER BY seq")) as cursor:
            for seq, binding, source, native_id, text, body_digest in cursor:
                body = json.loads(text)
                cell["pt"] = _recorded_ms(body["recorded_at"])
                remote = _inbound_stamp(body)
                stamp = clock.recv(remote) if remote is not None else clock.local()
                rows.append((seq, binding, source, native_id, stamp.encode(), body_digest))
        return epoch, rows

    # -- projection (own store, outside the sealed scope) --------------------
    def reconcile(self):
        """Rebuild the derived projection from the canonical events. Idempotent;
        safe to call on every open and after every append. A missing, stale
        (wrong-epoch) or torn projection is simply rebuilt from the canonical
        source of truth."""
        self.time_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self._events() as src:
            epoch, rows = self._derive(src)
        db = sqlite3.connect(self.store, timeout=5)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            with db:
                db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
                db.execute("CREATE TABLE IF NOT EXISTS event_time ("
                           "seq INTEGER PRIMARY KEY, binding TEXT NOT NULL, source TEXT NOT NULL, "
                           "native_id TEXT NOT NULL, hlc TEXT NOT NULL, body_digest TEXT NOT NULL)")
                stored = dict(db.execute("SELECT key,value FROM meta"))
                if stored.get("epoch") not in (None, epoch):
                    db.execute("DELETE FROM event_time")  # different canonical epoch: never carry over
                db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", ("schema", TIME_SCHEMA))
                db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", ("epoch", epoch))
                # Full deterministic rebuild: the derived projection is a pure
                # function of the canonical events, so replacing it wholesale is
                # always consistent and never loses authoritative state.
                db.execute("DELETE FROM event_time")
                db.executemany("INSERT INTO event_time(seq,binding,source,native_id,hlc,body_digest) "
                               "VALUES (?,?,?,?,?,?)", rows)
            return {"epoch": epoch, "events": len(rows)}
        finally:
            db.close()

    def event_hlc(self, seq):
        """The derived HLC of one canonical event, bound to its identity."""
        with self._events() as src:
            epoch, rows = self._derive(src)
        for row_seq, binding, source, native_id, hlc, body_digest in rows:
            if row_seq == seq:
                return {"seq": seq, "binding": binding, "source": source,
                        "native_id": native_id, "hlc": hlc, "body_digest": body_digest}
        return None

    def time_frontier(self):
        """Independent streaming anchor over the derived projection, bound to the
        canonical epoch and to each event's identity + body digest (I3/I9)."""
        with self._events() as src:
            epoch, rows = self._derive(src)
        stream = hashlib.sha256(b'{"schema":' + canonical(TIME_SCHEMA)
                                + b',"epoch":' + canonical(epoch) + b',"time":[')
        separator = b""
        for seq, binding, source, native_id, hlc, body_digest in rows:
            stream.update(separator)
            stream.update(canonical({"seq": seq, "binding": binding, "source": source,
                                     "native_id": native_id, "hlc": hlc,
                                     "body_digest": body_digest}))
            separator = b","
        stream.update(b"]}")
        return stream.hexdigest()

    def evidence_certificate(self, events_frontier):
        """Bind the canonical events frontier and the independent time frontier
        under one epoch -- a shared certificate over two separate stores."""
        if not isinstance(events_frontier, str) or not re.fullmatch(r"[0-9a-f]{64}", events_frontier):
            raise ValueError("TIME_DIMENSION_EVENTS_FRONTIER_REQUIRED")
        with self._events() as src:
            epoch = self._canonical_epoch(src)
        return {"schema": TIME_SCHEMA, "epoch": epoch,
                "events_frontier": events_frontier, "time_frontier": self.time_frontier()}


def _main(argv=None):
    parser = argparse.ArgumentParser(description="Derived TEMDD time dimension (read-only on the canonical store).")
    parser.add_argument("command", choices=("reconcile", "time-frontier", "certificate", "event-hlc"))
    parser.add_argument("--events-store", required=True)
    parser.add_argument("--time-dir", required=True)
    parser.add_argument("--events-frontier")
    parser.add_argument("--seq", type=int)
    args = parser.parse_args(argv)
    td = TimeDimension(args.events_store, args.time_dir)
    if args.command == "reconcile":
        out = td.reconcile()
    elif args.command == "time-frontier":
        out = {"time_frontier": td.time_frontier()}
    elif args.command == "event-hlc":
        if args.seq is None:
            parser.error("--seq required for event-hlc")
        out = {"event": td.event_hlc(args.seq)}
    else:
        if not args.events_frontier:
            parser.error("--events-frontier required for certificate")
        out = td.evidence_certificate(args.events_frontier)
    json.dump(out, sys.stdout, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
