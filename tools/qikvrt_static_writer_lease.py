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


TRUST_ANCHOR_NAME = "authority-trust-anchor.json"
TRUST_ANCHOR_SCHEMA = "qikvrt_static_authority_trust_anchor_v1"
_HEX64 = __import__("re").compile(r"[0-9a-f]{64}")


ROTATION_SCHEMA = "qikvrt_static_trust_anchor_rotation_v1"


def rotation_message(new_pubkey: str) -> bytes:
    """Canonical bytes the CURRENT trust anchor signs to authorize a rotation (C01)."""
    return _crypto_canon({"schema": ROTATION_SCHEMA, "new_pubkey": new_pubkey})


def set_trust_anchor(store, pubkey: str, *, authorization=None) -> dict:
    """Provision the pinned authority public key into the protected store config
    (owner-only, 0600). The trust anchor is NOT a mutation-request parameter (B01).

    First provisioning (no existing anchor) bootstraps the key. OVERWRITING an existing
    anchor is a cryptographically authorized succession (C01): ``authorization`` must be
    a signature by the CURRENT anchor over ``rotation_message(pubkey)``. Filesystem
    permissions alone do not authorize an authority succession."""
    store = _store(store)
    if not isinstance(pubkey, str) or not _HEX64.fullmatch(pubkey):
        raise FenceBlocked("STATIC_LEASE_TRUST_ANCHOR_INVALID")
    with _locked(store):
        if (store / TRUST_ANCHOR_NAME).exists():
            current = _trust_anchor(store)
            if not isinstance(authorization, dict) or not isinstance(authorization.get("signature"), str):
                raise FenceBlocked("STATIC_LEASE_TRUST_ANCHOR_SUCCESSION_REQUIRED")
            try:
                ok = verify_sig(current, rotation_message(pubkey), authorization["signature"])
            except Exception:  # noqa: BLE001
                ok = False
            if not ok:
                raise FenceBlocked("STATIC_LEASE_TRUST_ANCHOR_SUCCESSION_UNAUTHORIZED")
        _write_json(store / TRUST_ANCHOR_NAME, {"schema": TRUST_ANCHOR_SCHEMA, "pubkey": pubkey})
    return {"schema": TRUST_ANCHOR_SCHEMA, "pubkey": pubkey}


def _trust_anchor(store: pathlib.Path) -> str:
    path = store / TRUST_ANCHOR_NAME
    if not path.exists():
        raise FenceBlocked("STATIC_LEASE_TRUST_ANCHOR_REQUIRED")
    if path.is_symlink() or path.lstat().st_nlink != 1:
        raise FenceBlocked("STATIC_LEASE_TRUST_ANCHOR_PATH_INVALID")
    value = json.loads(path.read_bytes())
    if (not isinstance(value, dict) or value.get("schema") != TRUST_ANCHOR_SCHEMA
            or not isinstance(value.get("pubkey"), str) or not _HEX64.fullmatch(value["pubkey"])):
        raise FenceBlocked("STATIC_LEASE_TRUST_ANCHOR_INVALID")
    return value["pubkey"]


def attestation_message(epoch: int, writer: str, control_sha: str, not_after: str) -> bytes:
    """Canonical bytes the authority signs. Reuses the authority crypto core's
    canonicalization so the signature is over exactly these authenticated fields,
    including the ``not_after`` validity bound (B02)."""
    return _crypto_canon({"schema": AUTHORITY_SCHEMA, "epoch": epoch, "writer": writer,
                          "control_sha": control_sha, "not_after": not_after})


def _attestation(value, pubkey, now):
    """A single-authority attestation. Authenticity is an Ed25519 signature verified
    with the PINNED trust anchor ``pubkey`` (not a self-asserted hash, A01/B01). The
    signed ``not_after`` gives bounded validity (A revoked/superseded attestation is
    rejected once its window passes, B02); full real-time revocation needs the live
    authority and is host-side."""
    if (not isinstance(value, dict) or value.get("schema") != AUTHORITY_SCHEMA
            or type(value.get("epoch")) is not int or value["epoch"] < 1
            or not isinstance(value.get("writer"), str) or not value["writer"]
            or not isinstance(value.get("control_sha"), str)
            or not _HEX40.fullmatch(value["control_sha"])
            or not isinstance(value.get("not_after"), str)
            or not isinstance(value.get("signature"), str) or not value["signature"]):
        raise FenceBlocked("STATIC_LEASE_AUTHORITY_ATTESTATION_INVALID")
    if not isinstance(pubkey, str) or not pubkey:
        raise FenceBlocked("STATIC_LEASE_AUTHORITY_PUBKEY_REQUIRED")
    message = attestation_message(value["epoch"], value["writer"], value["control_sha"], value["not_after"])
    try:
        authentic = verify_sig(pubkey, message, value["signature"])
    except Exception:  # noqa: BLE001 — any malformed key/signature is a failed proof
        authentic = False
    if not authentic:
        raise FenceBlocked("AUTHORITY_SIGNATURE_INVALID")
    if _utc(value["not_after"]) <= now:
        raise FenceBlocked("AUTHORITY_ATTESTATION_EXPIRED")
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


def _write_json(path: pathlib.Path, value) -> None:
    # Atomic replace: temp in the same owner-only dir, fsync file, os.replace, fsync dir.
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(_canon(value))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _write_control(store: pathlib.Path, value) -> None:
    _write_json(store / CONTROL_NAME, value)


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
    _append_chain(store, name, _digest(value))  # C03: tamper-evident chain of new entries
    return _digest(value)


EVIDENCE_SCHEMA = "qikvrt_static_effect_evidence_v1"


def _obligation_key(entry):
    """Obligation identity is (effect_id, generation, nonce) and a causal transition,
    not effect_id alone (B04): an earlier reconciliation cannot mask a later, newly
    arisen obligation that happens to reuse the same effect_id."""
    return (entry.get("effect_id"), entry.get("generation"), entry.get("nonce"))


def _journal_obligations(store: pathlib.Path) -> list:
    """Reconstruct open obligations from the durable journal alone (A06). An effect
    journaled UNCERTAIN with no later reconcile entry for the SAME (effect_id,
    generation, nonce) is an open obligation, even if a crash prevented the control
    record from recording it. A corrupt entry is a non-terminal INTEGRITY_HOLD, never
    silently skipped (B05)."""
    directory = store / JOURNAL_DIR
    if not directory.is_dir():
        return []
    _verify_journal_chain(store)  # C03: tamper-evident integrity before trusting entries
    effects, reconciled = {}, set()
    for path in sorted(directory.glob("*.json")):
        try:
            entry = json.loads(path.read_bytes())
        except (ValueError, OSError) as exc:
            raise FenceBlocked("INTEGRITY_HOLD") from exc  # B05: no silent discard
        _validate_journal_entry(path.name, entry)  # C03: schema + required fields
        name = path.name
        if "-effect-" in name and entry.get("state") == "UNCERTAIN":
            effects[_obligation_key(entry)] = entry
        elif "-reconcile-" in name and entry.get("state") == "RECONCILED":
            reconciled.add(_obligation_key(entry))
    return [entry for key, entry in effects.items() if key not in reconciled]


def _merge_obligations(control_obligations, journal_open):
    """Union by composite key: journal-reconstructed obligations that the control has
    not yet recorded are not lost (A06/B03)."""
    seen = {_obligation_key(o) for o in control_obligations}
    merged = list(control_obligations)
    reconstructed = False
    for entry in journal_open:
        if _obligation_key(entry) not in seen:
            merged.append(entry)
            seen.add(_obligation_key(entry))
            reconstructed = True
    return merged, reconstructed


def _reconcile_evidence(evidence, pubkey):
    """Independent, cryptographically bound effect evidence (B06): a VERIFIED/ABSENT
    resolution must be a readback proof signed by the pinned authority trust anchor,
    not a self-asserted string. The signed host readback that produces this evidence
    is host-side (D07.7); the binding is enforced here."""
    if (not isinstance(evidence, dict) or evidence.get("schema") != EVIDENCE_SCHEMA
            or not isinstance(evidence.get("effect_id"), str)
            or type(evidence.get("generation")) is not int
            or not isinstance(evidence.get("nonce"), str)
            or evidence.get("resolution") not in ("VERIFIED", "ABSENT")
            or not isinstance(evidence.get("observed_sha256"), str)
            or not _HEX64.fullmatch(evidence["observed_sha256"])
            or not isinstance(evidence.get("signature"), str) or not evidence["signature"]):
        raise FenceBlocked("STATIC_LEASE_RECONCILE_EVIDENCE_INVALID")
    message = _crypto_canon({k: evidence[k] for k in
                             ("schema", "effect_id", "generation", "nonce", "resolution", "observed_sha256")})
    try:
        ok = verify_sig(pubkey, message, evidence["signature"])
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        raise FenceBlocked("STATIC_LEASE_RECONCILE_EVIDENCE_UNSIGNED")
    return evidence


def evidence_message(effect_id: str, generation: int, nonce: str, resolution: str, observed_sha256: str) -> bytes:
    """Canonical bytes a host readback signs to resolve an obligation (B06)."""
    return _crypto_canon({"schema": EVIDENCE_SCHEMA, "effect_id": effect_id, "generation": generation,
                          "nonce": nonce, "resolution": resolution, "observed_sha256": observed_sha256})


EFFECT_SCHEMA = "qikvrt_static_effect_intent_v1"
RECONCILE_SCHEMA = "qikvrt_static_reconcile_v1"
CHAIN_NAME = "static-writer-journal-chain.jsonl"

# Required fields per journal entry kind, for the semantic integrity check (C03).
_JOURNAL_REQUIRED = {
    "effect-": ({"schema", "effect_id", "nonce", "state", "epoch", "generation"}, EFFECT_SCHEMA),
    "reconcile-": ({"schema", "effect_id", "generation", "nonce", "state", "resolution", "evidence_sha256"},
                   RECONCILE_SCHEMA),
}


def _validate_journal_entry(name: str, entry) -> None:
    """Semantic integrity (C03): a syntactically valid object is not enough; effect and
    reconcile entries must carry their schema and required fields, or it is an
    INTEGRITY_HOLD rather than a silently tolerated entry."""
    if not isinstance(entry, dict):
        raise FenceBlocked("INTEGRITY_HOLD")
    for marker, (fields, schema) in _JOURNAL_REQUIRED.items():
        if marker in name:
            if set(entry).issuperset(fields) and entry.get("schema") == schema:
                return
            raise FenceBlocked("INTEGRITY_HOLD")
    # acquire/release entries are full control records; a dict with the control schema.
    if entry.get("schema") not in (SCHEMA, EFFECT_SCHEMA, RECONCILE_SCHEMA):
        raise FenceBlocked("INTEGRITY_HOLD")


def _append_chain(store: pathlib.Path, name: str, digest: str) -> None:
    """Tamper-evident append-only chain of (name, digest) over genuinely-new journal
    entries (C03). Entry content stays pure so idempotent replays stay byte-identical;
    the chain, kept separately, lets recovery detect added/removed/edited entries."""
    path = store / CHAIN_NAME
    prev = path.read_bytes() if path.exists() else b""
    line = _canon({"name": name, "digest": digest, "prev": hashlib.sha256(prev).hexdigest()}) + b"\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "ab") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())
    dir_fd = os.open(store, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def _verify_journal_chain(store: pathlib.Path) -> None:
    """Every journal entry file must appear in the chain with a matching digest, and
    every chain record must point at an existing matching file (C03). Any mismatch
    (added, removed, or edited entry) is a non-terminal INTEGRITY_HOLD."""
    directory = store / JOURNAL_DIR
    chain_path = store / CHAIN_NAME
    files = {p.name for p in directory.glob("*.json")} if directory.is_dir() else set()
    chained = {}
    running = b""
    if chain_path.exists():
        for raw in chain_path.read_bytes().splitlines():
            try:
                rec = json.loads(raw)
                if rec.get("prev") != hashlib.sha256(running).hexdigest():
                    raise ValueError("chain link broken")
            except (ValueError, OSError) as exc:
                raise FenceBlocked("INTEGRITY_HOLD") from exc
            chained[rec["name"]] = rec["digest"]
            running += raw + b"\n"
    if set(chained) != files:
        raise FenceBlocked("INTEGRITY_HOLD")  # added or removed entry
    for name, digest in chained.items():
        data = (directory / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise FenceBlocked("INTEGRITY_HOLD")  # edited entry


def _journal_reconciled(store: pathlib.Path) -> set:
    """Composite keys of obligations already RECONCILED, from the durable journal (C04)."""
    directory = store / JOURNAL_DIR
    if not directory.is_dir():
        return set()
    done = set()
    for path in sorted(directory.glob("*.json")):
        if "-reconcile-" in path.name:
            try:
                entry = json.loads(path.read_bytes())
            except (ValueError, OSError) as exc:
                raise FenceBlocked("INTEGRITY_HOLD") from exc
            if entry.get("state") == "RECONCILED":
                done.add(_obligation_key(entry))
    return done


def _token(epoch: int, generation: int, holder: str, acquired_at: str,
           authority_epoch=None, authority_writer=None, authority_control_sha=None) -> str:
    return _digest({"epoch": epoch, "generation": generation, "holder": holder,
                    "acquired_at": acquired_at, "authority_epoch": authority_epoch,
                    "authority_writer": authority_writer,
                    "authority_control_sha": authority_control_sha})


def _expired(control, now) -> bool:
    return _utc(control["expires_at"]) <= now


def acquire(store, holder: str, *, authority=None, require_authority: bool = True,
            lease_seconds: int = DEFAULT_LEASE_SECONDS, now=None) -> dict:
    """Admit at most one writer. Generation strictly increases; epoch increases on
    authorized succession (prior lease released or expired, or a different holder).

    When ``authority`` (a single-authority attestation) is given, the lease binds to
    it: the trust anchor is the PINNED key from the store config (B01, not a request
    parameter), the attestation must be signature-authentic and within its signed
    ``not_after`` window (A01/B02), the holder must be the authority's admitted writer,
    the authority epoch may not regress, and once bound the binding cannot be dropped.
    ``require_authority`` defaults to True (A02); host-local-only mode must opt out."""
    store = _store(store)
    holder = _identity(holder)
    now = now or _now()
    with _locked(store):
        previous = _read_control(store)
        auth_epoch = auth_writer = auth_control_sha = None
        if authority is not None:
            att = _attestation(authority, _trust_anchor(store), now)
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
        # B03: fold durable journal obligations into the new control so an orphaned,
        # not-yet-reconciled obligation survives into admission and blocks mutation.
        obligations, _ = _merge_obligations(list(previous["obligations"]) if previous else [],
                                            _journal_obligations(store))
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


def _verify_locked(store, control, token: str, now, authority) -> dict:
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
        # A03/B02: independently RE-AUTHENTICATE the attestation against the PINNED
        # trust anchor at this execution point, including its not_after window; a mere
        # comparison to the stored attestation is not enough.
        att = _attestation(authority, _trust_anchor(store), now)
        if (att["writer"] != control["authority_writer"] or att["epoch"] != control["authority_epoch"]
                or att["control_sha"] != control.get("authority_control_sha")):
            # The single authority has advanced (succession) or the attestation does
            # not match the admitted control: the held writer is stale -> no effect.
            raise FenceBlocked("AUTHORITY_SUPERSEDED")
    return control


def verify(store, token: str, *, authority=None, now=None) -> dict:
    """The non-bypassable gate. Returns the admitted record, or raises FenceBlocked
    for a stale token, an expired lease, a released lease, or a superseded authority."""
    store = _store(store)
    now = now or _now()
    with _locked(store):
        return _verify_locked(store, _read_control(store), token, now, authority)


def commit_effect(store, token: str, effect_id: str, *, nonce: str,
                  authority=None, now=None) -> dict:
    """Record a productive-effect INTENT under the admitted lease. It is always an
    UNCERTAIN obligation (C02): there is no direct positive-completion path — an effect
    is confirmed VERIFIED/ABSENT only through reconcile() with signed evidence, so the
    evidence requirement cannot be bypassed.

    B03: while ANY obligation is open, no NEW productive mutation is admitted — reconcile
    first. Only the idempotent re-journal of this exact obligation's (effect_id,
    generation, nonce) is permitted (B08). C04: a key that has ALREADY been reconciled
    is not revived — the whole transition is idempotent, not just the journal byte-write.
    A token from a prior generation/epoch is already fenced by _verify_locked.

    The fence is enforced here, at the mutation's linearization point, inside the same
    lock as the journal+control write (not only at a preceding verify)."""
    effect_id = _identity(effect_id)
    nonce = _identity(nonce)
    store = _store(store)
    now = now or _now()
    with _locked(store):
        # flock is not reentrant across file descriptors in one process, so the
        # fence check and the state transition share this one lock.
        control = _verify_locked(store, _read_control(store), token, now, authority)
        obligations, _ = _merge_obligations(control["obligations"], _journal_obligations(store))
        this_key = (effect_id, control["generation"], nonce)
        open_keys = {_obligation_key(o) for o in obligations}
        if this_key in _journal_reconciled(store):
            # C04: a completed obligation is never revived; return the state unchanged.
            return dict(control, obligations=obligations)
        # B03: reconcile open obligations first; only the idempotent re-journal of this
        # exact still-open obligation is allowed while obligations remain open.
        if open_keys and this_key not in open_keys:
            raise FenceBlocked("STATIC_LEASE_RECONCILE_REQUIRED")
        entry = {"schema": EFFECT_SCHEMA, "effect_id": effect_id, "nonce": nonce, "state": "UNCERTAIN",
                 "epoch": control["epoch"], "generation": control["generation"]}
        _journal(store, control["epoch"], control["generation"], "effect-" + nonce, entry)
        if this_key not in open_keys:
            obligations = obligations + [entry]
        record = dict(control, obligations=obligations)
        _write_control(store, record)
        return record


def reconcile(store, token: str, effect_id: str, generation: int, nonce: str, evidence, *,
              authority=None, now=None) -> dict:
    """Resolve ONE open obligation, identified by (effect_id, generation, nonce) (B04),
    with independent cryptographically bound ``evidence`` (B06) — not a self-asserted
    string. ``evidence`` must be signed by the pinned trust anchor and must name exactly
    this obligation. A04: reconciliation enforces the full fence (authority + expiry),
    so a stale/superseded or expired writer cannot resolve an obligation."""
    effect_id = _identity(effect_id)
    nonce = _identity(nonce)
    store = _store(store)
    now = now or _now()
    with _locked(store):
        control = _verify_locked(store, _read_control(store), token, now, authority)
        proof = _reconcile_evidence(evidence, _trust_anchor(store))
        if (proof["effect_id"] != effect_id or proof["generation"] != generation
                or proof["nonce"] != nonce):
            raise FenceBlocked("STATIC_LEASE_RECONCILE_EVIDENCE_MISMATCH")
        key = (effect_id, generation, nonce)
        obligations, _ = _merge_obligations(control["obligations"], _journal_obligations(store))
        if key not in {_obligation_key(o) for o in obligations}:
            raise FenceBlocked("STATIC_LEASE_NO_SUCH_OBLIGATION")
        obligations = [o for o in obligations if _obligation_key(o) != key]
        resolved = {"schema": RECONCILE_SCHEMA, "effect_id": effect_id, "generation": generation,
                    "nonce": nonce, "state": "RECONCILED", "resolution": proof["resolution"],
                    "evidence_sha256": _digest(evidence)}
        _journal(store, control["epoch"], generation, "reconcile-" + _digest(resolved)[:16], resolved)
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
    # Union by composite key of control-recorded and journal-reconstructed obligations
    # (A06/B04): an incomplete transition (journalled but not yet in the control) is
    # not lost, and a reused effect_id does not collapse distinct obligations.
    obligations, reconstructed = _merge_obligations(control["obligations"], journal_open)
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
