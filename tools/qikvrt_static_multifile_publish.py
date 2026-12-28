#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Multi-file static publish adapter for the existing IONOS origin (A07 / Stage 2).

Extends the single-file ``STATIC_REMOTE`` protocol to a whole site tree, reusing its
safety discipline (absolute symlink-free webroot, per-file content CAS on an expected
predecessor, exclusive flock, atomic staged replace + fsync) and generalising it to
arbitrary-depth relative paths with per-component symlink/traversal rejection.

Every productive mutation is routed through the generation-fenced lease
(qikvrt_static_writer_lease): verify -> commit_effect(intent) -> host write -> signed
readback evidence -> reconcile. No second authority or control plane: the lease is the
authority, this module only moves bytes through the admitted, fenced path.

The remote script is plain Python run on the host over SSH in production; the SAME
script is run locally against a temporary webroot in tests, so its enforcement logic
(path safety, CAS, atomicity, rejection) is qualified without a host. The real host
end-to-end and the receiver-side signed evidence remain host-side (D07.7)."""
from __future__ import annotations

import base64
import hashlib
import importlib
import json
import pathlib
import subprocess
import sys

_TOOLS = pathlib.Path(__file__).resolve().parent
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))

READBACK_SCHEMA = "qikvrt-static-multifile-readback/v1"
DEFAULT_LIMIT = 16 * 1024 * 1024          # per-file byte cap
DEFAULT_TOTAL = 128 * 1024 * 1024         # whole-batch byte cap

# Remote payload is data, never shell source. It arrives on STDIN (A07.5: no argv
# ARG_MAX ceiling), invoked as: python3 -I -c SCRIPT  < payload.json
REMOTE_MULTIFILE = r'''
import base64,fcntl,hashlib,json,os,secrets,stat,sys
r=json.load(sys.stdin)
LIMIT=int(r.get("limit",16777216))
root=r["webroot"]
if not os.path.isabs(root) or root=="/" or ".." in root.split("/"):
    raise ValueError("UNSAFE_WEBROOT")
p="/"
for part in root.split("/"):
    if not part: continue
    p=os.path.join(p,part)
    if stat.S_ISLNK(os.lstat(p).st_mode): raise ValueError("SYMLINK_WEBROOT")
rootfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
root_id={"device":os.fstat(rootfd).st_dev,"inode":os.fstat(rootfd).st_ino}
def comps(relpath):
    if not isinstance(relpath,str) or not relpath or relpath.startswith("/"):
        raise ValueError("UNSAFE_RELPATH")
    parts=relpath.split("/")
    for part in parts:
        if part in ("",".","..") or "\x00" in part or "\n" in part:
            raise ValueError("UNSAFE_RELPATH")
    return parts[:-1],parts[-1]
def open_dir(dirparts,create):
    cur=os.open(".",os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=rootfd)
    try:
        for part in dirparts:
            if create:
                try: os.mkdir(part,0o755,dir_fd=cur)
                except FileExistsError: pass
            nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=cur)
            os.close(cur);cur=nxt
        return cur
    except Exception:
        os.close(cur);raise
def observe(dfd,name):
    try: f=os.open(name,os.O_RDONLY|os.O_NOFOLLOW,dir_fd=dfd)
    except FileNotFoundError: return {"sha256":None,"bytes":0}
    with os.fdopen(f,"rb") as s:
        b=os.fstat(s.fileno())
        if not stat.S_ISREG(b.st_mode) or b.st_nlink!=1 or b.st_size>LIMIT: raise ValueError("UNSAFE_OR_LARGE_FILE")
        body=s.read(LIMIT+1);a=os.fstat(s.fileno())
        if len(body)>LIMIT or any(getattr(b,k)!=getattr(a,k) for k in ("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns")):
            raise ValueError("FILE_CHANGED_DURING_READ")
    return {"sha256":hashlib.sha256(body).hexdigest(),"bytes":len(body)}
effects={}
def final_observe():
    out={}
    for entry in r["files"]:
        dirparts,name=comps(entry["relpath"])
        try: dfd=open_dir(dirparts,False)
        except FileNotFoundError: out[entry["relpath"]]={"sha256":None,"bytes":0};continue
        try: out[entry["relpath"]]=observe(dfd,name)
        finally: os.close(dfd)
    return out
if r["mode"]=="install":
    if r.get("root_identity")!=root_id: raise ValueError("WEBROOT_IDENTITY_CHANGED")
    lock=os.open(".qikvrt-static.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600,dir_fd=rootfd)
    try:
        info=os.fstat(lock)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.geteuid(): raise ValueError("UNSAFE_STATIC_LOCK")
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for entry in r["files"]:
            dirparts,name=comps(entry["relpath"])
            content=base64.b64decode(entry["body"],validate=True)
            if len(content)>LIMIT or hashlib.sha256(content).hexdigest()!=entry["sha256"]: raise ValueError("STATIC_PAYLOAD_MISMATCH")
            dfd=open_dir(dirparts,True)
            try:
                cur=observe(dfd,name)
                if cur["sha256"]==entry["sha256"]:
                    effects[entry["relpath"]]="ALREADY_PRESENT";continue
                if cur["sha256"]!=entry.get("expected_previous_sha256"): raise ValueError("STATIC_PREDECESSOR_CHANGED")
                stage=".qikvrt-"+secrets.token_hex(16)
                fd=os.open(stage,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=dfd)
                try:
                    with os.fdopen(fd,"wb") as out:
                        out.write(content);out.flush();os.fchmod(out.fileno(),0o644);os.fsync(out.fileno())
                    if observe(dfd,name)["sha256"]!=cur["sha256"]: raise ValueError("STATIC_PREDECESSOR_CHANGED")
                    if cur["sha256"] is None:
                        os.link(stage,name,src_dir_fd=dfd,dst_dir_fd=dfd,follow_symlinks=False)
                    else:
                        os.replace(stage,name,src_dir_fd=dfd,dst_dir_fd=dfd)
                    os.fsync(dfd);effects[entry["relpath"]]="INSTALLED"
                finally:
                    try: os.unlink(stage,dir_fd=dfd)
                    except FileNotFoundError: pass
            finally:
                os.close(dfd)
        files=final_observe()   # A07.3: observed whole-state is taken UNDER the lock
    finally:
        os.close(lock)
elif r["mode"]=="readback":
    files=final_observe()
else:
    raise ValueError("STATIC_MODE_INVALID")
print(json.dumps({"schema":"qikvrt-static-multifile-readback/v1","root_identity":root_id,
                  "files":files,"effects":effects,"fencing_token":r.get("fencing_token")},sort_keys=True))
os.close(rootfd)
'''


def _lease():
    return importlib.import_module("qikvrt_static_writer_lease")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _key(relpath: str) -> str:
    return "f-" + hashlib.sha256(relpath.encode()).hexdigest()[:24]


def build_manifest(source_dir, limit: int = DEFAULT_LIMIT, total: int = DEFAULT_TOTAL) -> list:
    """Deterministic publish set: every regular file under source_dir, as webroot-
    relative POSIX paths, sorted, with size and sha256. Rejects symlinks, oversize
    files, and an oversize batch before any mutation."""
    base = pathlib.Path(source_dir).resolve()
    entries, running = [], 0
    for path in sorted(base.rglob("*")):
        if path.is_symlink():
            raise ValueError("MULTIFILE_SYMLINK_IN_SOURCE:" + str(path.relative_to(base)))
        if not path.is_file():
            continue
        data = path.read_bytes()
        if len(data) > limit:
            raise ValueError("MULTIFILE_FILE_TOO_LARGE:" + str(path.relative_to(base)))
        running += len(data)
        if running > total:
            raise ValueError("MULTIFILE_BATCH_TOO_LARGE")
        entries.append({"relpath": path.relative_to(base).as_posix(),
                        "sha256": _sha(data), "size": len(data), "abspath": str(path)})
    return entries


def run_remote_local(payload: dict, python: str = sys.executable) -> dict:
    """Run the SAME remote script locally (sandbox qualification), passing the payload
    on STDIN (A07.5, no argv ceiling). ``payload['webroot']`` must be an existing
    absolute dir. Returns the parsed readback JSON."""
    proc = subprocess.run([python, "-I", "-c", REMOTE_MULTIFILE], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=120)
    if proc.returncode != 0:
        tail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else "REMOTE_FAILED"
        raise RuntimeError("REMOTE_FAILED:" + tail)
    return json.loads(proc.stdout)


def _readback_payload(webroot, entries, limit):
    return {"mode": "readback", "webroot": webroot, "limit": limit,
            "files": [{"relpath": e["relpath"]} for e in entries]}


def _install_payload(webroot, root_identity, entries, previous, limit, fencing_token=None):
    files = []
    for e in entries:
        body = pathlib.Path(e["abspath"]).read_bytes()
        files.append({"relpath": e["relpath"], "sha256": e["sha256"],
                      "expected_previous_sha256": previous.get(e["relpath"]),
                      "body": base64.b64encode(body).decode()})
    return {"mode": "install", "webroot": webroot, "root_identity": root_identity,
            "limit": limit, "fencing_token": fencing_token, "files": files}


def publish(store, token, source_dir, webroot, *, run_remote, sign_evidence,
            authority=None, limit: int = DEFAULT_LIMIT, now=None):
    """Publish a tree through the fenced lease.

    run_remote(payload)->dict performs the host side (SSH in production; a local
    sandbox in tests). sign_evidence(effect_id, generation, nonce, resolution,
    observed_sha256)->signature is the host readback signer (host-side in production).

    Flow per file: register an UNCERTAIN intent under the lease, perform the batch
    host write, then resolve each intent with signed readback evidence. An interruption
    after intents leaves open obligations that recover()+reconcile settle; a stale or
    superseded token is fenced at commit_effect, so no write is admitted."""
    lease = _lease()
    entries = build_manifest(source_dir, limit=limit)
    # The publish is ONE fenced mutation (one lease obligation); per-file atomicity and
    # CAS are enforced by the remote. This honours the lease's reconcile-first rule
    # (at most one open obligation), while the remote still binds each file by content.
    manifest_digest = _sha(json.dumps([[e["relpath"], e["sha256"]] for e in entries],
                                      sort_keys=True).encode())
    effect_id = "batch-" + manifest_digest[:24]
    nonce = manifest_digest[:24]
    # verify() fences a stale/superseded/expired token BEFORE any host write.
    generation = lease.verify(store, token, authority=authority, now=now)["generation"]
    control = lease.commit_effect(store, token, effect_id, nonce=nonce, authority=authority, now=now)  # intent
    if (effect_id, generation, nonce) not in {(o["effect_id"], o["generation"], o["nonce"])
                                              for o in control["obligations"]}:
        # Already reconciled under this generation (C04): identical republish is a no-op.
        return {"schema": "qikvrt-static-multifile-publish/v1", "generation": generation,
                "resolution": "ALREADY_RECONCILED", "files": [], "open_obligations": []}
    # Observe current remote state (expected predecessors), then install atomically.
    rb = run_remote(_readback_payload(webroot, entries, limit))
    previous = {k: v.get("sha256") for k, v in rb.get("files", {}).items()}
    result = run_remote(_install_payload(webroot, rb.get("root_identity"), entries, previous,
                                         limit, fencing_token=token))
    observed = result.get("files", {})
    files = [{"relpath": e["relpath"], "installed": observed.get(e["relpath"], {}).get("sha256") == e["sha256"],
              "effect": result.get("effects", {}).get(e["relpath"], "NONE")} for e in entries]
    if not all(f["installed"] for f in files):
        # A partial/diverged install is NOT an absence of effect: do not reconcile it
        # with a misleading VERIFIED/ABSENT. Leave the obligation open so recover()
        # surfaces it and a fenced re-run converges or an operator inspects it.
        raise RuntimeError("MULTIFILE_INSTALL_INCOMPLETE:" +
                           ",".join(f["relpath"] for f in files if not f["installed"]))
    resolution = "VERIFIED"
    observed_digest = _sha(json.dumps(observed, sort_keys=True).encode())
    signature = sign_evidence(effect_id, generation, nonce, resolution, observed_digest)
    evidence = {"schema": lease.EVIDENCE_SCHEMA, "effect_id": effect_id, "generation": generation,
                "nonce": nonce, "resolution": resolution, "observed_sha256": observed_digest,
                "signature": signature}
    lease.reconcile(store, token, effect_id, generation, nonce, evidence, authority=authority, now=now)
    return {"schema": "qikvrt-static-multifile-publish/v1", "generation": generation,
            "resolution": resolution, "files": files,
            "open_obligations": lease.recover(store, now=now)["open_obligations"]}
