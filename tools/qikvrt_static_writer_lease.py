#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Host-local persistent, generation-fenced single-writer lease for the static path.

The static deployment path is host-local (SSH to the existing IONOS origin), not a
GitHub ref, so the GitHub-ref CAS of ``qikvrt_writer_fence`` cannot fence it
directly. This module REUSES that core's authority model rather than creating a
second one: it imports ``FenceBlocked`` (same exception/authority, never auto-retry)
and mirrors the control-record + monotonic ``fencing_epoch`` + lease-expiry + stale
-token semantics, persisted host-locally with an atomic control file (temp +
``os.replace`` + ``fsync``), an exclusive ``flock``, and an append-only immutable
journal (write-once; conflicting rewrite is refused).

Guaranteed properties (see tests/test_static_writer_lease.py):
  Persistenz        control record + journal survive process/host restarts.
  Monotonie         generation strictly increases; epoch increases on authorized
                    succession (new holder after release/expiry).
  Fencing           a stale (lower epoch/generation) or expired token cannot pass
                    ``verify`` -> no productive effect.
  Atomarität        admission, state transition and journal are coupled under one
                    flock; the control file is replaced atomically.
  Reconciliation    an UNCERTAIN effect blocks re-execution until ``reconcile``.
  Kontinuität       open effect obligations survive lease loss and succession.
  Nichtumgehbarkeit ``verify`` is the only way to obtain an admitted record; the
                    productive write path must route every effect through it.
  Invariant         for all t: |AdmittedWriters(t)| <= 1.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import pathlib
import stat
import sys

# Reuse the existing fencing authority: same exception, same time semantics.
_TOOLS = pathlib.Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))
from qikvrt_writer_fence import FenceBlocked, _now, _utc, SCHEMA as AUTHORITY_SCHEMA  # noqa: E402
# Reuse the existing Ed25519 attestation verification (no second crypto core).
_SRC = _TOOLS.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))
from qikvrt_crypto_core import verify_sig, canon as _crypto_canon  # noqa: E402

SCHEMA = "qikvrt_static_writer_control_v1"
JOURNAL_SCHEMA = "qikvrt_static_writer_journal_v1"
DEFAULT_LEASE_SECONDS = 3600
CONTROL_NAME = "static-writer-control.json"
LOCK_NAME = "static-writer.lock"
JOURNAL_DIR = "static-writer-journal"
_ID = __import__("re").compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")


def _canon(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode()


def _digest(value) -> str:
    return hashlib.sha256(_canon(value)).hexdigest()


def _identity(value: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise FenceBlocked("STATIC_LEASE_IDENTITY_INVALID")
    return value


_HEX40 = __import__("re").compile(r"[0-9a-f]{40}")


def attestation_message(epoch: int, writer: str, control_sha: str) -> bytes:
    """Canonical bytes the authority signs. Reuses the authority crypto core's
    canonicalization so the signature is over exactly these authenticated fields."""
    return _crypto_canon({"schema": AUTHORITY_SCHEMA, "epoch": epoch,
                          "writer": writer, "control_sha": control_sha})


def _attestation(value, pubkey):
    """A single-authority attestation. Authenticity is established by an Ed25519
    signature (verified with the pinned authority public key ``pubkey``), NOT by a
    self-asserted hash: HashMatch does not imply Authentic (review A01). ``control_sha``
    binds the attestation to a specific authority control; ``pubkey`` is the trust
    anchor, supplied out of band, never taken from the attestation itself."""
    if (not isinstance(value, dict) or value.get("schema") != AUTHORITY_SCHEMA
            or type(value.get("epoch")) is not int or value["epoch"] < 1
            or not isinstance(value.get("writer"), str) or not value["writer"]
            or not isinstance(value.get("control_sha"), str)
            or not _HEX40.fullmatch(value["control_sha"])
            or not isinstance(value.get("signature"), str) or not value["signature"]):
        raise FenceBlocked("STATIC_LEASE_AUTHORITY_ATTESTATION_INVALID")
    if not isinstance(pubkey, str) or not pubkey:
        raise FenceBlocked("STATIC_LEASE_AUTHORITY_PUBKEY_REQUIRED")
    message = attestation_message(value["epoch"], value["writer"], value["control_sha"])
    try:
        authentic = verify_sig(pubkey, message, value["signature"])
    except Exception:  # noqa: BLE001 — any malformed key/signature is a failed proof
        authentic = False
    if not authentic:
        raise FenceBlocked("AUTHORITY_SIGNATURE_INVALID")
    return value


def _store(path: pathlib.Path) -> pathlib.Path:
    path = pathlib.Path(path)
    if not path.is_absolute() or ".." in path.parts or any(p.is_symlink() for p in (path, *path.parents)):
        raise FenceBlocked("STATIC_LEASE_STORE_PATH_INVALID")
    info = path.lstat()
    if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700 or not stat.S_ISDIR(info.st_mode):
        raise FenceBlocked("STATIC_LEASE_STORE_OWNER_ONLY_REQUIRED")
    return path


@contextlib.contextmanager
def _locked(store: pathlib.Path):
    path = store / LOCK_NAME
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _read_control(store: pathlib.Path):
    path = store / CONTROL_NAME
    if not path.exists():
        return None
    if path.is_symlink() or path.lstat().st_nlink != 1:
        raise FenceBlocked("STATIC_LEASE_CONTROL_PATH_INVALID")
    value = json.loads(path.read_bytes())
    if (not isinstance(value, dict) or value.get("schema") != SCHEMA
            or type(value.get("epoch")) is not int or value["epoch"] < 1
            or type(value.get("generation")) is not int or value["generation"] < 1
            or value.get("state") not in ("CLAIMED", "RELEASED")
            or not isinstance(value.get("holder"), str) or not value["holder"]
            or not isinstance(value.get("expires_at"), str)
            or not isinstance(value.get("fencing_token"), str)
            or not isinstance(value.get("obligations"), list)
            or not (value.get("authority_epoch") is None or (type(value["authority_epoch"]) is int and value["authority_epoch"] >= 1))
            or not (value.get("authority_writer") is None or isinstance(value["authority_writer"], str))
            or not (value.get("authority_control_sha") is None or (isinstance(value.get("authority_control_sha"), str) and _HEX40.fullmatch(value["authority_control_sha"])))):
        raise FenceBlocked("STATIC_LEASE_CONTROL_FIELDS_INVALID")
    _utc(value["expires_at"])
    if value["fencing_token"] != _token(value["epoch"], value["generation"], value["holder"],
                                        value["acquired_at"], value.get("authority_epoch"),
                                        value.get("authority_writer"), value.get("authority_control_sha")):
        raise FenceBlocked("STATIC_LEASE_CONTROL_TOKEN_DRIFT")
    return value


def _write_control(store: pathlib.Path, value) -> None:
    # Atomic replace: temp in the same owner-only dir, fsync, os.replace, fsync dir.
    tmp = store / (CONTROL_NAME + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(_canon(value))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, store / CONTROL_NAME)
    dir_fd = os.open(store, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _journal(store: pathlib.Path, epoch: int, generation: int, stage: str, value) -> str:
    directory = store / JOURNAL_DIR
    directory.mkdir(mode=0o700, exist_ok=True)
    name = f"{epoch:012d}-{generation:012d}-{stage}.json"
    path = directory / name
    data = _canon(value)
    if path.exists():
        if path.read_bytes() != data:
            raise FenceBlocked("STATIC_LEASE_JOURNAL_CONFLICT")
        return _digest(value)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    # A06: fsync the journal directory so the entry survives a crash even if the
    # control-record write that follows does not complete.
    dir_fd = os.open(directory, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return _digest(value)


def _journal_obligations(store: pathlib.Path) -> list:
    """Reconstruct open obligations from the durable journal alone (A06). An effect
    journaled UNCERTAIN with no later matching reconcile entry is an open obligation,
    even if a crash prevented the control record from recording it."""
    directory = store / JOURNAL_DIR
    if not directory.is_dir():
        return []
    effects, reconciled = {}, set()
    for path in sorted(directory.glob("*.json")):
        try:
            entry = json.loads(path.read_bytes())
        except (ValueError, OSError):
            continue
        name = path.name
        if "-effect-" in name and entry.get("state") == "UNCERTAIN":
            effects[entry.get("effect_id")] = entry
        elif "-reconcile-" in name and entry.get("state") == "RECONCILED":
            reconciled.add(entry.get("effect_id"))
    return [entry for eid, entry in effects.items() if eid not in reconciled]


def _token(epoch: int, generation: int, holder: str, acquired_at: str,
           authority_epoch=None, authority_writer=None, authority_control_sha=None) -> str:
    return _digest({"epoch": epoch, "generation": generation, "holder": holder,
                    "acquired_at": acquired_at, "authority_epoch": authority_epoch,
                    "authority_writer": authority_writer,
                    "authority_control_sha": authority_control_sha})


def _expired(control, now) -> bool:
    return _utc(control["expires_at"]) <= now


def acquire(store, holder: str, *, authority=None, authority_pubkey=None, require_authority: bool = True,
            lease_seconds: int = DEFAULT_LEASE_SECONDS, now=None) -> dict:
    """Admit at most one writer. Generation strictly increases; epoch increases on
    authorized succession (prior lease released or expired, or a different holder).

    When ``authority`` (a single-authority attestation) is given, the lease binds to
    it: the holder must be the authority's admitted writer, the authority epoch may
    not regress, and once bound the binding cannot be dropped. This forbids a second
    authority and ties the host-local lease to the global single-writer admission."""
    store = _store(store)
    holder = _identity(holder)
    now = now or _now()
    with _locked(store):
        previous = _read_control(store)
        auth_epoch = auth_writer = auth_control_sha = None
        if authority is not None:
            att = _attestation(authority, authority_pubkey)
            auth_epoch, auth_writer, auth_control_sha = att["epoch"], att["writer"], att["control_sha"]
            if holder != auth_writer:
                raise FenceBlocked("AUTHORITY_WRITER_MISMATCH")
            if previous is not None and previous.get("authority_epoch") is not None and auth_epoch < previous["authority_epoch"]:
                raise FenceBlocked("AUTHORITY_EPOCH_REGRESSION")
        elif require_authority:
            # Strict non-bypassability / partition: no fresh authority -> no admission.
            raise FenceBlocked("AUTHORITY_ATTESTATION_REQUIRED")
        elif previous is not None and previous.get("authority_epoch") is not None:
            raise FenceBlocked("AUTHORITY_ATTESTATION_REQUIRED")
        if previous is not None and previous["state"] == "CLAIMED" and not _expired(previous, now):
            if previous["holder"] != holder:
                raise FenceBlocked("ACTIVE_EXCLUSIVE_WRITER_LEASE")
            epoch = previous["epoch"]                      # renewal within the live lease
        else:
            epoch = (previous["epoch"] + 1) if previous else 1   # authorized succession
        generation = (previous["generation"] + 1) if previous else 1
        obligations = list(previous["obligations"]) if previous else []
        acquired_at = now.isoformat()
        expires_at = (now + __import__("datetime").timedelta(seconds=int(lease_seconds))).isoformat()
        token = _token(epoch, generation, holder, acquired_at, auth_epoch, auth_writer, auth_control_sha)
        record = {"schema": SCHEMA, "state": "CLAIMED", "epoch": epoch, "generation": generation,
                  "holder": holder, "acquired_at": acquired_at, "expires_at": expires_at,
                  "fencing_token": token, "prev_digest": _digest(previous) if previous else None,
                  "authority_epoch": auth_epoch, "authority_writer": auth_writer,
                  "authority_control_sha": auth_control_sha, "obligations": obligations}
        _journal(store, epoch, generation, "acquire", record)
        _write_control(store, record)
        return record


def _verify_locked(control, token: str, now, authority, authority_pubkey) -> dict:
    """Pure fence check against an already-read control (one lock, one point)."""
    if control is None:
        raise FenceBlocked("STATIC_LEASE_NO_CONTROL")
    if control["state"] != "CLAIMED":
        raise FenceBlocked("STATIC_LEASE_NOT_HELD")
    if control["fencing_token"] != token:
        raise FenceBlocked("STALE_FENCING_TOKEN")
    if _expired(control, now):
        raise FenceBlocked("WRITER_LEASE_EXPIRED")
    if control.get("authority_epoch") is not None:
        if authority is None:
            raise FenceBlocked("AUTHORITY_ATTESTATION_REQUIRED")
        # A03: independently RE-AUTHENTICATE the attestation at this execution point
        # (signature check), not merely compare it to the stored one.
        att = _attestation(authority, authority_pubkey)
        if (att["writer"] != control["authority_writer"] or att["epoch"] != control["authority_epoch"]
                or att["control_sha"] != control.get("authority_control_sha")):
            # The single authority has advanced (succession) or the attestation does
            # not match the admitted control (authenticity/freshness): the held writer
            # is stale at the authority level -> no productive effect.
            raise FenceBlocked("AUTHORITY_SUPERSEDED")
    return control


def verify(store, token: str, *, authority=None, authority_pubkey=None, now=None) -> dict:
    """The non-bypassable gate. Returns the admitted record, or raises FenceBlocked
    for a stale token, an expired lease, a released lease, or a superseded authority."""
    store = _store(store)
    now = now or _now()
    with _locked(store):
        return _verify_locked(_read_control(store), token, now, authority, authority_pubkey)


def commit_effect(store, token: str, effect_id: str, outcome: str, *, nonce: str,
                  authority=None, authority_pubkey=None, now=None) -> dict:
    """Record a productive effect under the admitted lease. ``outcome`` is one of
    VERIFIED or UNCERTAIN; UNCERTAIN registers an obligation that fences re-execution.

    ``nonce`` gives replay protection: a replayed (nonce, effect_id) under a token is
    idempotent (maps to the same immutable journal entry) and can never legitimize a
    second, different productive effect; a nonce reused with different content is
    rejected. A token from a prior generation/epoch is already fenced by _verify_locked.

    The fence is enforced here, at the mutation's linearization point, inside the
    same lock as the journal+control write (not only at a preceding verify)."""
    if outcome not in ("VERIFIED", "UNCERTAIN"):
        raise FenceBlocked("STATIC_LEASE_OUTCOME_INVALID")
    effect_id = _identity(effect_id)
    nonce = _identity(nonce)
    store = _store(store)
    now = now or _now()
    with _locked(store):
        # flock is not reentrant across file descriptors in one process, so the
        # fence check and the state transition share this one lock.
        control = _verify_locked(_read_control(store), token, now, authority, authority_pubkey)
        if any(o["effect_id"] == effect_id and o["state"] == "UNCERTAIN" for o in control["obligations"]):
            raise FenceBlocked("STATIC_LEASE_RECONCILE_REQUIRED")
        # A05: the keyed entry is deterministic (no timestamp), so a time-shifted
        # identical replay is byte-identical and idempotent, not a spurious conflict.
        entry = {"effect_id": effect_id, "nonce": nonce, "state": outcome,
                 "epoch": control["epoch"], "generation": control["generation"]}
        # The nonce keys the immutable journal entry: an identical replay is idempotent;
        # the same nonce with different content is a replay/divergence and is refused.
        _journal(store, control["epoch"], control["generation"], "effect-" + nonce, entry)
        obligations = [o for o in control["obligations"] if o["effect_id"] != effect_id]
        if outcome == "UNCERTAIN":
            obligations.append(entry)
        record = dict(control, obligations=obligations)
        _write_control(store, record)
        return record


def reconcile(store, token: str, effect_id: str, verified_outcome: str, *,
              authority=None, authority_pubkey=None, now=None) -> dict:
    """Resolve an UNCERTAIN obligation after an independent re-check, before any
    re-execution. ``verified_outcome`` is VERIFIED (effect happened) or ABSENT.

    A04: reconciliation enforces the full fence (authority binding + lease expiry),
    not only a token match, so a stale/superseded or expired writer cannot resolve
    an obligation."""
    if verified_outcome not in ("VERIFIED", "ABSENT"):
        raise FenceBlocked("STATIC_LEASE_RECONCILE_OUTCOME_INVALID")
    effect_id = _identity(effect_id)
    store = _store(store)
    now = now or _now()
    with _locked(store):
        control = _verify_locked(_read_control(store), token, now, authority, authority_pubkey)
        obligations = [o for o in control["obligations"] if o["effect_id"] != effect_id]
        resolved = {"effect_id": effect_id, "state": "RECONCILED", "resolution": verified_outcome}
        _journal(store, control["epoch"], control["generation"],
                 "reconcile-" + _digest(resolved)[:16], resolved)
        record = dict(control, obligations=obligations)
        _write_control(store, record)
        return record


def release(store, token: str, *, now=None) -> dict:
    store = _store(store)
    now = now or _now()
    with _locked(store):
        control = _read_control(store)
        if control is None or control["fencing_token"] != token:
            raise FenceBlocked("STALE_FENCING_TOKEN")
        record = dict(control, state="RELEASED")
        _journal(store, control["epoch"], control["generation"], "release", record)
        _write_control(store, record)
        return record


def recover(store, *, now=None) -> dict:
    """Crash-recovery entry point (D07.4). Surfaces open obligations that MUST be
    reconciled by an independent host readback before any re-execution. Deterministic:
    it performs no mutation and no auto-retry; the caller reconciles each obligation."""
    store = _store(store)
    now = now or _now()
    with _locked(store):
        control = _read_control(store)
        journal_open = _journal_obligations(store)
    if control is None:
        # A journal may hold obligations from a crash before the first control write.
        return {"state": "NO_LEASE", "open_obligations": journal_open,
                "requires_reconcile": bool(journal_open), "expired": False,
                "reconstructed_from_journal": bool(journal_open)}
    # Union of control-recorded and journal-reconstructed obligations (A06): an
    # incomplete transition (journalled but not yet in the control) is not lost.
    by_id = {o["effect_id"]: o for o in control["obligations"]}
    reconstructed = False
    for entry in journal_open:
        if entry.get("effect_id") not in by_id:
            by_id[entry["effect_id"]] = entry
            reconstructed = True
    obligations = list(by_id.values())
    return {"state": control["state"], "epoch": control["epoch"], "generation": control["generation"],
            "open_obligations": obligations, "requires_reconcile": bool(obligations),
            "expired": control["state"] == "CLAIMED" and _expired(control, now),
            "reconstructed_from_journal": reconstructed}


def session_status(store, *, now=None) -> dict:
    """Read-only lease status for diagnosis (ties D05: expired held lease)."""
    store = _store(store)
    now = now or _now()
    with _locked(store):
        control = _read_control(store)
    if control is None:
        return {"state": "NO_LEASE", "open_obligations": 0}
    if control["state"] == "CLAIMED" and _expired(control, now):
        return {"state": "HOLD_SESSION_EXPIRED", "epoch": control["epoch"],
                "generation": control["generation"], "open_obligations": len(control["obligations"])}
    return {"state": control["state"], "epoch": control["epoch"],
            "generation": control["generation"], "open_obligations": len(control["obligations"])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("status",))
    parser.add_argument("--store", type=pathlib.Path, required=True)
    args = parser.parse_args()
    try:
        result = session_status(args.store)
    except FenceBlocked as exc:
        result = {"state": "HOLD", "reason": str(exc)}
    json.dump(result, sys.stdout, ensure_ascii=False, sort_keys=True)
    sys.stdout.write("\n")
    return 0 if result.get("state") in ("NO_LEASE", "CLAIMED", "RELEASED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
