#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Release chain of an essay package for a new version of an already described publication.

The claims of the publication are unchanged; its files are new. The chain of the earlier version is the template:
every identity in it is read again from the bytes that now lie in the package.

candidate   after the exact candidate was returned to the author: return receipt, package manifest, machine proof
            bundle. Ends with the verdict of tools/qikvrt_zenodo_machine_proof.py.
authorize   after the author's decision that followed the return: decision provenance, owner authorization and
            publish request, bound to the commit that holds the candidate. Ends with the verdict of load_manifest
            of tools/qikvrt_zenodo_publish.py.

Nothing here talks to Zenodo. The authorization is single use; the publisher consumes it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import secrets
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EVIDENCE_OF_THIS_VERSION = {"LAYOUT_QC.json": "EVIDENCE", "AUDIO_QC.json": "EVIDENCE", "README.md": "OTHER"}


def blob(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def identity(relative: str, sha1_key: str) -> dict:
    data = (ROOT / relative).read_bytes()
    return {"path": relative, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), sha1_key: blob(data)}


def load(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path: pathlib.Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def candidate(package: str, channel: str, returned_at: str) -> int:
    folder = ROOT / package
    receipt = load(folder / "PREPUBLICATION_RETURN_RECEIPT.json")
    receipt["candidate_files"] = [identity(item["path"], "git_blob_sha1") for item in receipt["candidate_files"]]
    receipt["return"]["return_channel"] = channel
    receipt["return"]["returned_at"] = returned_at
    dump(folder / "PREPUBLICATION_RETURN_RECEIPT.json", receipt)
    manifest = load(folder / "PACKAGE_MANIFEST.json")
    for entry in manifest["files"]:
        data = (folder / entry["name"]).read_bytes()
        entry["bytes"], entry["sha256"] = len(data), hashlib.sha256(data).hexdigest()
    dump(folder / "PACKAGE_MANIFEST.json", manifest)
    bundle = load(folder / "MACHINE_PROOF_BUNDLE.json")
    for item in bundle["candidate"]["files"]:
        item.update(identity(item["path"], "git_blob_sha1"))
    listed = {item["path"] for item in bundle["artifacts"]}
    for name, kind in EVIDENCE_OF_THIS_VERSION.items():
        if f"{package}/{name}" not in listed and (folder / name).is_file():
            bundle["artifacts"].append({"path": f"{package}/{name}", "sha256": "", "git_blob_sha1": "", "kind": kind})
    for item in bundle["artifacts"]:
        fresh = identity(item["path"], "git_blob_sha1")
        item["sha256"], item["git_blob_sha1"] = fresh["sha256"], fresh["git_blob_sha1"]
    dump(folder / "MACHINE_PROOF_BUNDLE.json", bundle)
    done = subprocess.run([sys.executable, "-B", "tools/qikvrt_zenodo_machine_proof.py", "--proof-bundle", f"{package}/MACHINE_PROOF_BUNDLE.json"],
                          cwd=ROOT, capture_output=True, text=True)
    print((done.stdout + done.stderr).strip())
    return done.returncode


def authorize(package: str, source_head: str, authorization_id: str, authorized_at: str, messages: list, basis: str) -> int:
    from tools import qikvrt_zenodo_publish as publisher
    folder = ROOT / package
    old = load(folder / "OWNER_ZENODO_AUTHORIZATION.json")
    bundle = load(folder / "MACHINE_PROOF_BUNDLE.json")
    metadata = publisher._validate_metadata(load(folder / "ZENODO_METADATA.json"))
    metadata_sha256 = hashlib.sha256(publisher.zenodo._json_bytes(metadata)).hexdigest()
    receipt = identity(f"{package}/PREPUBLICATION_RETURN_RECEIPT.json", "git_blob_sha")
    proof = identity(f"{package}/MACHINE_PROOF_BUNDLE.json", "git_blob_sha")
    uploads = [item["path"] for item in bundle["candidate"]["files"]] + [item["path"] for item in bundle["artifacts"]] + [proof["path"]]
    statement = publisher._canonical_authorization_statement(authorization_id, old["publication_id"], receipt["sha256"], metadata_sha256, proof["sha256"])
    provenance = load(folder / "OWNER_DECISION_PROVENANCE.json")
    provenance.update({"source_head": source_head, "owner_messages": messages, "grant_recorded_at": authorized_at, "normalized_decision": statement, "basis": basis})
    dump(folder / "OWNER_DECISION_PROVENANCE.json", provenance)
    provenance_sha256 = hashlib.sha256((folder / "OWNER_DECISION_PROVENANCE.json").read_bytes()).hexdigest()
    new = dict(old)
    new.update({
        "authorization_id": authorization_id, "nonce": secrets.token_hex(32), "source_head": source_head,
        "candidate_return_receipt": receipt, "canonical_metadata_sha256": metadata_sha256,
        "uploads": [{"path": p, "name": pathlib.PurePosixPath(p).name, **{k: v for k, v in identity(p, "git_blob_sha").items() if k != "path"}} for p in uploads],
        "machine_proof": proof,
        "authorization_event": {**old["authorization_event"], "channel": f"CHAT_OWNER_ACK_NORMALIZED;OWNER_DECISION_PROVENANCE.json#sha256={provenance_sha256}",
                                "authorized_at": authorized_at, "exact_statement": statement, "statement_sha256": hashlib.sha256(statement.encode()).hexdigest(),
                                "candidate_return_receipt_sha256": receipt["sha256"]},
    })
    dump(folder / "OWNER_ZENODO_AUTHORIZATION.json", new)
    request = load(folder / "publish-request.json")
    request.update({
        "source_head": source_head, "metadata": load(folder / "ZENODO_METADATA.json"),
        "files": [{"path": u["path"], "name": u["name"], "git_blob_sha": u["git_blob_sha"]} for u in new["uploads"]],
        "machine_proof": {**request["machine_proof"], "path": proof["path"], "git_blob_sha": proof["git_blob_sha"]},
        "owner_authorization": identity(f"{package}/OWNER_ZENODO_AUTHORIZATION.json", "git_blob_sha"),
    })
    dump(folder / "publish-request.json", request)
    try:
        loaded = publisher.load_manifest(folder / "publish-request.json", ROOT)
    except Exception as error:                                   # the publisher's own refusal, shown as it is
        print(f"BLOCK: {type(error).__name__}: {error}")
        return 2
    print(json.dumps({"publish_request": "accepted by load_manifest", "authorization_id": authorization_id, "files": len(loaded["files"]),
                      "statement_sha256": new["authorization_event"]["statement_sha256"]}, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("candidate")
    first.add_argument("package"); first.add_argument("--channel", required=True); first.add_argument("--returned-at", required=True)
    second = commands.add_parser("authorize")
    second.add_argument("package"); second.add_argument("--source-head", required=True); second.add_argument("--authorization-id", required=True)
    second.add_argument("--authorized-at", required=True); second.add_argument("--messages", required=True, type=pathlib.Path); second.add_argument("--basis", required=True)
    args = parser.parse_args(argv)
    if args.command == "candidate":
        return candidate(args.package.rstrip("/"), args.channel, args.returned_at)
    return authorize(args.package.rstrip("/"), args.source_head, args.authorization_id, args.authorized_at, json.loads(args.messages.read_text(encoding="utf-8")), args.basis)


if __name__ == "__main__":
    sys.exit(main())
