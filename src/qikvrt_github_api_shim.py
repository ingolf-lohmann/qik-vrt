#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
from __future__ import annotations

import json
import errno
import base64
import hashlib
import hmac
import os
import re
import ssl
import sys
import tempfile
import tarfile
import threading
import time
from contextlib import ExitStack
import zlib
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from qikvrt_api_handler import HandlerConfig, decode_secret_material, run_handler, read_ingested_artifact, safe_id, require_sha
from qikvrt_effect_ack import EffectState
import qikvrt_mcp_adapter as read_mcp
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from qikvrt_api_client import API_CONTRACT_VERSION, read_regular_file
import qikvrt_api_client as authority_client
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.qikvrt_api_client import NoRedirectHandler, MAX_RESPONSE_BYTES
from tools.qikvrt_authority_transition import AuthorityControlPlane, TransitionError, ProjectCapabilityRequired, decode
from tools import qikvrt_mesh_recovery as recovery
from tools.qikvrt_seed_common import canonical_json_bytes, parse_json_bytes, SeedError

REPOSITORY_COMPONENT = r"([A-Za-z0-9_.-]{1,100})"
DISPATCH_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/actions/workflows/qikvrt_mesh_api\.yml/dispatches$")
REPO_DISPATCH_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/dispatches$")
READBACK_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/artifacts/([A-Za-z0-9_.=-]{{1,128}})/readback$")
RULESET_REST_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/ruleset-authority$")
STATIC_REST_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/static-delivery$")
CONTINUATION_REST_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/continuation$")
PRODUCTION_ENVIRONMENT_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/production-environment$")
PUBLICATION_REST_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/publication$")
MCP_VERSIONS = ("2025-11-25", "2026-07-28")
MCP_MAX_PAYLOAD_BYTES = 256 * 1024
MCP_SOURCE_PATHS = ("scripts/qikvrt_api_client.py", "src/qikvrt_api_handler.py",
                    "src/qikvrt_effect_ack.py", "src/qikvrt_github_api_shim.py",
                    "src/qikvrt_mcp_adapter.py", "api/qikvrt_github_api.openapi.yaml")
AUTHORITY_EFFECT_RE = re.compile(rf"^/repos/{REPOSITORY_COMPONENT}/{REPOSITORY_COMPONENT}/qikvrt/authority/effects$")
# Current independently established connection scope. No authority-root access
# can be inferred from lineage or an environment variable.
PROVIDER_REPOSITORY = "ingolf-lohmann/qik-vrt"
MAX_REQUEST_BYTES = 1024 * 1024
PROJECT_PACK_MAX_BYTES = 64 * 1024 * 1024
_RATE_LOCK = threading.Lock()
_RATE_WINDOWS: dict[str, tuple[int, int]] = {}


def mcp_implementation_binding() -> dict:
    root = Path(__file__).resolve().parents[1]
    digests = {path: hashlib.sha256(read_regular_file(root / path, max_bytes=1024 * 1024)).hexdigest()
               for path in MCP_SOURCE_PATHS}
    encoded = json.dumps(digests, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"sha256": hashlib.sha256(encoded).hexdigest(), "files": digests,
            "api_contract_version": API_CONTRACT_VERSION,
            "scope": "runtime-source-bytes; remote HEAD/TREE must be independently read"}


MCP_BOOT_BINDING = mcp_implementation_binding()


STATIC_REST_SCHEMA = "qikvrt-static-delivery-rest/v1"
STATIC_SOURCE_PATHS = (*MCP_SOURCE_PATHS, "tools/qikvrt_self_host.py",
                       "tools/qikvrt_self_host_provider.py", "tools/qikvrt_subprocess.py",
                       "tools/qikvrt_required_review_gate.py", "tools/qikvrt_workflow_executor.py",
                       "policy/CANONICAL_UPSTREAM_REMOTE_V1.json",
                       "policy/REQUESTED_REVIEW_AND_ISSUE_LIFECYCLE_V1.json",
                       "state/authorization/delegations/OWNER_REQUESTED_REVIEW_AND_ISSUE_LIFECYCLE_V1.json")


def static_implementation_binding() -> str:
    root = Path(__file__).resolve().parents[1]
    hashes = {p: hashlib.sha256(read_regular_file(root / p, max_bytes=1024 * 1024)).hexdigest()
              for p in STATIC_SOURCE_PATHS}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


STATIC_BOOT_BINDING = static_implementation_binding()


def _mcp_scopes() -> set[str]:
    return set(os.environ.get("QIKVRT_MCP_DATA_SCOPES", os.environ.get("QIKVRT_MCP_SCOPES", "")).split()) & {"ingest", "readback"}


def _mcp_configuration_valid() -> bool:
    enabled = os.environ.get("QIKVRT_MCP_ENABLED", "0")
    scopes = set(os.environ.get("QIKVRT_MCP_SCOPES", "").split())
    read_scopes = set(os.environ.get("QIKVRT_MCP_READ_SCOPES", "").split())
    data_scopes = set(os.environ.get("QIKVRT_MCP_DATA_SCOPES", "").split())
    return (enabled in {"0", "1"}
            and scopes <= {"ingest", "readback"} | set(read_mcp.SCOPES.values())
            and read_scopes <= set(read_mcp.SCOPES.values()) | {"artifact:read"}
            and data_scopes <= {"ingest", "readback"})


def _mcp_tools(scopes: set[str] | None = None) -> list[dict]:
    common = {
        "repository": {"type": "string"},
        "artifact_id": {"type": "string", "pattern": "^[A-Za-z0-9_.=-]{1,128}$"},
        "request_id": {"type": "string", "pattern": "^[A-Za-z0-9_.=-]{1,128}$"},
        "expected_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        "api_contract_version": {"type": "string", "const": API_CONTRACT_VERSION},
        "expected_implementation_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
    }
    result = []
    for scope in sorted(_mcp_scopes() if scopes is None else scopes):
        properties = dict(common)
        if scope == "ingest":
            properties.update({"payload_b64": {"type": "string", "maxLength": 4 * ((MCP_MAX_PAYLOAD_BYTES + 2) // 3)},
                               "effect_accepted": {"type": "boolean", "const": True}})
        result.append({
            "name": f"qikvrt_{scope}",
            "description": ("Store opaque bytes only after explicit scoped acceptance; stable request_id is idempotent."
                            if scope == "ingest" else "Read committed ingest bytes and provenance without mutation."),
            "inputSchema": {"type": "object", "properties": properties,
                            "required": list(properties), "additionalProperties": False},
            "annotations": {"readOnlyHint": scope == "readback", "destructiveHint": False,
                            "idempotentHint": True, "openWorldHint": False},
        })
    return result


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON number is not permitted: {value}")


def _parse_expiry(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is None:
        return None
    return value.astimezone(timezone.utc)

def _api_credential_valid() -> bool:
    token = os.environ.get("QIKVRT_API_TOKEN", "")
    expiry = _parse_expiry(os.environ.get("QIKVRT_API_TOKEN_EXPIRES_UTC", ""))
    try:
        decode_secret_material(token, field="QIKVRT_API_TOKEN")
    except ValueError:
        return False
    return bool(expiry is not None and expiry > datetime.now(timezone.utc))


def _attestation_configuration_valid() -> bool:
    secret = os.environ.get("QIKVRT_REMOTE_ATTESTATION_SECRET", "")
    signer = os.environ.get("QIKVRT_TRUSTED_ATTESTATION_SIGNER", "").strip()
    if not secret and not signer:
        return True
    if not secret or not signer or len(signer) > 256:
        return False
    try:
        secret_material = decode_secret_material(
            secret, field="QIKVRT_REMOTE_ATTESTATION_SECRET"
        )
        token_material = decode_secret_material(
            os.environ.get("QIKVRT_API_TOKEN", ""), field="QIKVRT_API_TOKEN"
        )
    except ValueError:
        return False
    return not hmac.compare_digest(secret_material, token_material)


def _security_configuration_valid() -> bool:
    repository = os.environ.get("QIKVRT_ALLOWED_REPOSITORY", "")
    principal = os.environ.get("QIKVRT_API_PRINCIPAL", "").strip()
    try:
        socket_timeout = float(os.environ.get("QIKVRT_SOCKET_TIMEOUT_SECONDS", "10"))
        rate_limit = int(os.environ.get("QIKVRT_RATE_LIMIT_PER_MINUTE", "120"))
    except ValueError:
        return False
    return bool(
        _api_credential_valid()
        and _attestation_configuration_valid()
        and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repository)
        and principal
        and len(principal) <= 256
        and 0.1 <= socket_timeout <= 120
        and 1 <= rate_limit <= 100_000
    )


class GitHubAuthorityProvider:
    """Extend the existing authenticated shim; no second executor or token cache.

    Native CAS remains absent -> create-only ref. Twin receipts and explicitly
    admitted project creation use this same control plane and durable journal.
    GitHub REST ref PATCH has no expected-old-SHA field;
    ref update/delete, PR and other mutations are denied, not emulated by GET
    then an unconditional write. Independent bearer writers remain unfenced.
    """

    def __init__(self, control_plane: AuthorityControlPlane, repository: str, *, project_fixture: bool = False):
        if repository != PROVIDER_REPOSITORY:
            raise TransitionError("no separately established provider capability")
        self.cp = control_plane
        self.repository = repository
        self._project_fixture = project_fixture

    @staticmethod
    def _credential() -> str:
        token = os.environ.get("GITHUB_TOKEN", "")
        expiry = _parse_expiry(os.environ.get("QIKVRT_GITHUB_TOKEN_EXPIRES_UTC", ""))
        if (len(token) < 20 or any(c.isspace() for c in token) or expiry is None
                or expiry <= datetime.now(timezone.utc)
                or hmac.compare_digest(token, os.environ.get("QIKVRT_API_TOKEN", ""))):
            raise TransitionError("usable distinct short-lived provider capability required")
        return token

    def _request(self, method: str, suffix: str, payload: dict | None = None,
                 *, admission: tuple | None = None, project_path: str | None = None) -> tuple[int, dict]:
        """Reuse the client no-redirect/bounded-response contract and token path."""
        token = self._credential()
        if project_path is not None:
            self._project_transport_guard(method, project_path, payload, admission)
        elif method not in {"GET", "POST"} or not re.fullmatch(
                r"(?:git/(?:refs|blobs|trees|commits|ref/heads/[A-Za-z0-9/_-]+|(?:commits|blobs|trees)/[0-9a-f]{40})|pulls/[1-9][0-9]*)", suffix):
            raise TransitionError("unsupported provider endpoint")
        if project_path is None and method == "POST" and suffix not in {"git/refs", "git/blobs", "git/trees", "git/commits"}:
            raise TransitionError("provider mutation outside create-only object/ref contract")
        if project_path is None and method == "POST":
            if admission is None or len(admission) != 4:
                raise TransitionError("provider mutation requires locked fresh admission")
            db, writer, permit, document = admission
            state = self.cp.provider_admission(db, writer, permit, self.repository)
            row = db.execute("SELECT status, document FROM provider_effects WHERE id=?",
                             (document["effect_id"],)).fetchone()
            if (row != ("PENDING", canonical_json_bytes(document))
                    or document["binding"] != state["binding"] or document["permit"] != permit
                    or document["repository"] != self.repository):
                raise TransitionError("provider mutation escaped bound durable intent")
            if document["operation"] == "persist_twin_transition":
                self._validate_twin_document(document)
                if (suffix, payload) not in [(o["endpoint"], o["payload"]) for o in document["objects"]]:
                    raise TransitionError("provider mutation escaped exact twin object intent")
            elif (document["operation"] != "create_ref" or suffix != "git/refs"
                    or document["ref"] != self.ref_name(permit, document["effect_id"])
                    or payload != {"ref": document["ref"], "sha": state["binding"]["head"]}):
                raise TransitionError("provider mutation outside original create-ref intent")
        url = "https://api.github.com/" + (project_path if project_path is not None else f"repos/{self.repository}/{suffix}")
        status, raw = self._raw_provider_request(url, method,
            None if payload is None else canonical_json_bytes(payload), "application/json", "application/vnd.github+json",
            admission=admission, project_path=project_path, native_suffix=suffix)
        if status not in {200, 201}:
            return status, {}
        try:
            value = parse_json_bytes(raw, "provider response")
        except (ValueError, TypeError, SeedError) as exc:
            raise TransitionError("invalid provider JSON") from exc
        if not isinstance(value, dict):
            raise TransitionError("invalid provider object")
        return status, value

    def _raw_provider_request(self, url: str, method: str, data: bytes | None,
                              content_type: str, accept: str, *, git_auth: bool = False,
                              maximum: int = MAX_RESPONSE_BYTES, admission: tuple | None = None,
                              project_path: str | None = None, native_suffix: str = "") -> tuple[int, bytes]:
        """Enforce admission again at the actual wire boundary, including direct calls."""
        if project_path is not None:
            payload = parse_json_bytes(data, "project payload") if data is not None and not git_auth else data
            self._project_transport_guard(method, project_path, payload, admission)
            expected_url = ("https://github.com/" if git_auth else "https://api.github.com/") + project_path
        else:
            expected_url = f"https://api.github.com/repos/{self.repository}/{native_suffix}"
            if git_auth or not re.fullmatch(r"(?:git/(?:refs|blobs|trees|commits|ref/heads/[A-Za-z0-9/_-]+|(?:commits|blobs|trees)/[0-9a-f]{40})|pulls/[1-9][0-9]*)", native_suffix):
                raise TransitionError("unbound provider wire endpoint")
            if method == "POST":
                if admission is None or len(admission) != 4:
                    raise TransitionError("provider wire mutation requires admission")
                db, writer, permit, doc = admission
                state = self.cp.provider_admission(db, writer, permit, self.repository)
                row = db.execute("SELECT status, document FROM provider_effects WHERE id=?", (doc["effect_id"],)).fetchone()
                if row != ("PENDING", canonical_json_bytes(doc)) or doc["permit"] != permit or doc["binding"] != state["binding"] or doc["repository"] != self.repository:
                    raise TransitionError("provider wire intent mismatch")
                payload = parse_json_bytes(data, "wire payload")
                if doc["operation"] == "persist_twin_transition":
                    self._validate_twin_document(doc)
                    if (native_suffix, payload) not in [(o["endpoint"], o["payload"]) for o in doc["objects"]]:
                        raise TransitionError("provider wire object mismatch")
                elif doc["operation"] != "create_ref" or native_suffix != "git/refs" or doc["ref"] != self.ref_name(permit, doc["effect_id"]) or payload != {"ref": doc["ref"], "sha": state["binding"]["head"]}:
                    raise TransitionError("provider wire CAS mismatch")
        if method not in {"GET", "POST"} or url != expected_url or maximum > PROJECT_PACK_MAX_BYTES:
            raise TransitionError("provider wire origin/method/capacity mismatch")
        token = self._credential()
        authorization = ("Basic " + base64.b64encode(("x-access-token:" + token).encode()).decode()) if git_auth else "Bearer " + token
        request = urllib.request.Request(url, method=method, data=data, headers={
                "Accept": accept, "Authorization": authorization,
                "X-GitHub-Api-Version": "2022-11-28", "Content-Type": content_type,
                "User-Agent": "qikvrt-authority-api-shim"})
        try:
            response = urllib.request.build_opener(NoRedirectHandler()).open(request, timeout=10)
        except urllib.error.HTTPError as exc:
            response = exc
        except (OSError, urllib.error.URLError) as exc:
            raise TransitionError("provider transport outcome requires readback") from exc
        try:
            status = response.status
            if response.geturl() != url:
                raise TransitionError("provider origin changed")
            raw = response.read(maximum + 1)
        finally:
            response.close()
        if len(raw) > maximum or token.encode() in raw or authorization.encode() in raw:
            raise TransitionError("invalid provider response boundary")
        # Error bodies are neither reflected nor persisted.
        if status not in {200, 201}:
            return status, b""
        return status, raw

    @staticmethod
    def ref_name(permit: dict, effect_id: str) -> str:
        return (f"refs/heads/work/qikvrt-recovery/{permit['control_plane_epoch']}/"
                f"{permit['authority_epoch']}/{permit['node_id']}/{permit['fence']}/"
                + recovery.digest(effect_id.encode()))

    @staticmethod
    def _journal(db) -> None:
        # Additive migration of the existing private control plane. Ordinary
        # operations still never recreate a missing database/state/epoch.
        db.execute("""CREATE TABLE IF NOT EXISTS provider_effects (
            id TEXT PRIMARY KEY, document BLOB NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('PREPARED','PENDING','VERIFIED','REJECTED')),
            receipt BLOB)""")

    def _read_effect(self, document: dict) -> bool:
        status, observed = self._request("GET", "git/ref/" + document["ref"].removeprefix("refs/"))
        if status == 404:
            return False
        if (status != 200 or not isinstance(observed.get("object"), dict)
                or observed.get("ref") != document["ref"]
                or observed.get("object", {}).get("type") != "commit"
                or observed.get("object", {}).get("sha") != document["sha"]):
            raise TransitionError("provider CAS conflict or ref readback mismatch")
        status, commit = self._request("GET", "git/commits/" + document["sha"])
        if (status != 200 or not isinstance(commit.get("tree"), dict)
                or commit.get("sha") != document["sha"]
                or commit.get("tree", {}).get("sha") != document["binding"]["tree"]):
            raise TransitionError("provider HEAD/TREE readback mismatch")
        return True

    def execute(self, token: str, permit: dict, operation: dict) -> dict:
        if operation.get("operation") in {"manifest_project", "readback_project"}:
            recovery.exact(operation, {"operation", "effect_id", "project_plan", "project_plan_sha256", "checkpoint"}, "project operation")
            return self.manifest_project(token, permit, operation)
        if operation.get("operation") == "persist_twin_transition":
            recovery.exact(operation, {"operation", "effect_id", "api_result"}, "twin provider operation")
            return self.persist_twin_transition(token, permit, operation["effect_id"], operation["api_result"])
        recovery.exact(operation, {"operation", "effect_id"}, "provider operation")
        if operation["operation"] != "create_ref":
            raise TransitionError("provider operation lacks a native CAS/readback contract")
        effect_id = operation["effect_id"]
        if (not isinstance(effect_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", effect_id)):
            raise TransitionError("invalid provider idempotency key")
        # Persist intent BEFORE any outbound request. Crash or ambiguity then
        # leaves an explicit PENDING fence, rather than losing an effect record.
        with self.cp.transaction() as db:
            state = self.cp.provider_admission(db, token, permit, self.repository)
            document = {"schema": "qikvrt_github_fenced_ref_intent_v1",
                "repository": self.repository, "permit": permit, "binding": state["binding"],
                "operation": "create_ref", "effect_id": effect_id,
                "ref": self.ref_name(permit, effect_id), "sha": state["binding"]["head"]}
            self._journal(db)
            prior = db.execute("SELECT document FROM provider_effects WHERE id=?", (effect_id,)).fetchone()
            if prior is not None:
                if decode(prior[0]) != document:
                    raise TransitionError("provider idempotency key binding conflict")
            else:
                if db.execute("SELECT 1 FROM provider_effects WHERE status IN ('PREPARED','PENDING') LIMIT 1").fetchone():
                    raise TransitionError("unresolved provider effect blocks new mutations")
                db.execute("INSERT INTO provider_effects VALUES (?, ?, 'PREPARED', NULL)",
                           (effect_id, canonical_json_bytes(document)))
                state["revision"] += 1
                self.cp.store(db, state)
        # Separate durable dispatch admission. PREPARED cannot be mistaken for
        # an attempted effect after restart. PENDING means GET-only recovery.
        dispatch = False
        rejected = False
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            journal_status = db.execute("SELECT status FROM provider_effects WHERE id=?", (effect_id,)).fetchone()[0]
            if journal_status == "REJECTED":
                raise TransitionError("provider effect was rejected; key remains consumed")
            if journal_status == "PREPARED":
                status, _ = self._request("GET", "git/ref/" + document["ref"].removeprefix("refs/"))
                if status == 200:
                    rejected = True
                elif status != 404:
                    raise TransitionError("provider preflight could not establish absent ref")
                else:
                    status, commit = self._request("GET", "git/commits/" + document["sha"])
                    if (status != 200 or not isinstance(commit.get("tree"), dict)
                            or commit.get("sha") != document["sha"]
                            or commit.get("tree", {}).get("sha") != document["binding"]["tree"]):
                        rejected = True
                db.execute("UPDATE provider_effects SET status=? WHERE id=?",
                           ("REJECTED" if rejected else "PENDING", effect_id))
                dispatch = not rejected
        if rejected:
            raise TransitionError("provider CAS conflict or accepted HEAD/TREE mismatch")
        # Hold the SAME takeover lock for fresh permit, CAS and real readback.
        # No observation -> unlocked POST window and no in-process-only mutex.
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            if dispatch:
                # Last fresh admission immediately before the ONLY mutation.
                self.cp.provider_admission(db, token, permit, self.repository)
                status, _ = self._request("POST", "git/refs",
                    {"ref": document["ref"], "sha": document["sha"]},
                    admission=(db, token, permit, document))
                if status in {409, 422}:
                    # A definite native CAS rejection is never laundered into
                    # our receipt by a matching competing writer's later GET.
                    rejected = True
                    db.execute("UPDATE provider_effects SET status='REJECTED' WHERE id=?", (effect_id,))
                elif status != 201:
                    raise TransitionError("provider create outcome requires GET reconciliation")
            if not rejected and not self._read_effect(document):
                raise TransitionError("provider effect not freshly observed; mutation not retried")
            if not rejected:
                receipt = {"schema": "qikvrt_github_fenced_ref_readback_v1",
                    **{k: document[k] for k in ("repository", "permit", "binding", "effect_id", "ref", "sha")},
                    "fresh_provider_readback": True, "replayed": prior is not None,
                    "observed_utc": datetime.now(timezone.utc).isoformat(),
                    "provider_authority_fencing_verified": False,
                    "effect_scope": "BROKER_MEDIATED_CREATE_ONLY_GITHUB_REF",
                    "effect_ack_done": False}
                db.execute("UPDATE provider_effects SET status='VERIFIED', receipt=? WHERE id=?",
                           (canonical_json_bytes(receipt), effect_id))
        if rejected:
            raise TransitionError("provider CAS conflict: native create was rejected")
        # Durable receipt is read separately; never infer it from POST success.
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            observed = db.execute("SELECT status, receipt FROM provider_effects WHERE id=?", (effect_id,)).fetchone()
            if observed != ("VERIFIED", canonical_json_bytes(receipt)):
                raise TransitionError("provider ledger readback mismatch")
        return receipt


    @staticmethod
    def _packet(raw: bytes) -> bytes:
        if len(raw) > 65516:
            raise TransitionError("project Git packet capacity exceeded")
        return f"{len(raw) + 4:04x}".encode() + raw

    @staticmethod
    def _packets(raw: bytes) -> tuple[list[bytes], bytes]:
        lines = []
        while raw:
            if len(raw) < 4 or not re.fullmatch(b"[0-9a-f]{4}", raw[:4]):
                raise TransitionError("invalid project Git packet framing")
            size = int(raw[:4], 16)
            if size == 0:
                return lines, raw[4:]
            if not 4 <= size <= len(raw):
                raise TransitionError("truncated project Git packet")
            lines.append(raw[4:size])
            raw = raw[size:]
        raise TransitionError("missing project Git flush packet")

    @classmethod
    def _advertised_refs(cls, raw: bytes, service: str) -> tuple[dict, set]:
        header, rest = cls._packets(raw)
        if header != [("# service=" + service + "\n").encode()]:
            raise TransitionError("project Git service origin mismatch")
        lines, tail = cls._packets(rest)
        if tail or not lines:
            raise TransitionError("invalid project Git advertisement")
        first, separator, capabilities = lines[0].rstrip(b"\n").partition(b"\0")
        if not separator:
            raise TransitionError("project Git capabilities missing")
        lines[0] = first
        refs = {}
        try:
            for line in lines:
                oid, name = line.rstrip(b"\n").decode("ascii").split(" ")
                if not recovery.HEX160.fullmatch(oid):
                    raise ValueError()
                if name == "capabilities^{}" and oid == "0" * 40:
                    continue
                if name == "HEAD" or name.endswith("^{}"):
                    continue
                if not name.startswith(("refs/heads/", "refs/tags/")) or name in refs:
                    raise ValueError()
                refs[name] = oid
            return refs, set(capabilities.decode("ascii").split())
        except (ValueError, UnicodeError) as exc:
            raise TransitionError("invalid or unsupported project ref inventory") from exc

    @classmethod
    def _seed_wire(cls, refs: dict, pack: bytes) -> bytes:
        commands = []
        for index, (ref, oid) in enumerate(sorted(refs.items())):
            capabilities = b"\0report-status atomic" if index == 0 else b""
            commands.append(cls._packet(("0" * 40 + " " + oid + " " + ref).encode() + capabilities + b"\n"))
        return b"".join(commands) + b"0000" + pack

    @classmethod
    def _fetch_wire(cls, refs: dict) -> bytes:
        return b"".join(cls._packet(("want " + oid + "\n").encode()) for oid in sorted(set(refs.values()))) + b"0000" + cls._packet(b"done\n")

    @classmethod
    def _write_object(cls, repository: Path, kind: str, raw: bytes) -> str:
        oid = cls._git_object(kind, raw)
        destination = repository / "objects" / oid[:2] / oid[2:]
        destination.parent.mkdir(exist_ok=True)
        data = zlib.compress(kind.encode() + b" " + str(len(raw)).encode() + b"\0" + raw)
        if not destination.exists():
            destination.write_bytes(data)
        return oid

    @classmethod
    def _write_tree(cls, repository: Path, files: dict[str, tuple[bytes, str]]) -> str:
        tree = {}
        for path, (raw, mode) in files.items():
            parts = recovery.safe_path(path).split("/")
            branch = tree
            for part in parts[:-1]:
                branch = branch.setdefault(part, {})
            branch[parts[-1]] = (cls._write_object(repository, "blob", raw), mode)
        def write(branch):
            raw = b""
            for name, item in sorted(branch.items(), key=lambda pair: pair[0] + ("/" if isinstance(pair[1], dict) else "")):
                oid, mode = (write(item), "40000") if isinstance(item, dict) else item
                raw += mode.encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)
            return cls._write_object(repository, "tree", raw)
        return write(tree)

    @staticmethod
    def _project_identity(plan: dict) -> dict:
        return {"schema": "qikvrt_project_seed_identity_v1", "root_repository": recovery.ROOT_REPOSITORY,
                "repository": plan["target_repository"], "node_id": plan["new_node_id"],
                "parent_repository": plan["parent_repository"], "parent_node_id": plan["parent_node_id"],
                "source_checkpoint_sha256": plan["source_checkpoint_sha256"], "lineage": plan["lineage"],
                "role": "MIRROR", "writer_enabled": False, "runtime_rebinding_required": True,
                "live_runtime_verified": False, "full_node_admitted": False, "effect_ack_done": False}

    @classmethod
    def _project_seed(cls, package: Path, plan: dict, plan_sha: str, manifest: dict) -> dict:
        """Offline preparation only. Preserve source refs and add one seed commit."""
        git = manifest["plan"]["git"]
        seed_ref = "refs/heads/work/qikvrt-project-seed/" + plan["new_node_id"]
        if (git["head_ref"] != "refs/heads/main" or seed_ref in git["refs"]
                or len(git["refs"]) > 1024
                or any(not ref.startswith(("refs/heads/", "refs/tags/")) for ref in git["refs"])):
            raise TransitionError("PROJECT_V1_REF_CAPACITY_OR_NAMESPACE_UNSUPPORTED")
        recovery.validate_scheduler(package / "payload", manifest["plan"])
        asset = next(a for a in manifest["plan"]["assets"] if a["category"] == "scheduler")
        scheduler = recovery.load_json(package / "payload" / asset["path"], asset["sha256"])
        for schedule in scheduler["schedules"]:
            schedule["owner_node_id"] = plan["new_node_id"]
        descriptor = {"schema": "qikvrt_project_seed_descriptor_v1", "project_plan_sha256": plan_sha,
                      "identity": cls._project_identity(plan), "scheduler": scheduler,
                      "scheduler_provider_reconciliation_required": True}
        files = {"QIKVRT_PROJECT_SEED.json": (canonical_json_bytes(descriptor), "100644")}
        for path in sorted(recovery.inventory_files(package)):
            mode = next((a["mode"] for a in manifest["plan"]["assets"] if path == "payload/" + a["path"]), 0o644)
            files["checkpoint/" + path] = (recovery.read_file(package / path, PROJECT_PACK_MAX_BYTES), "100755" if mode == 0o755 else "100644")
        if sum(len(raw) for raw, _ in files.values()) > PROJECT_PACK_MAX_BYTES:
            raise TransitionError("PROJECT_V1_SEED_CAPACITY_EXCEEDED")
        with tempfile.TemporaryDirectory(prefix="qikvrt-project-seed-") as directory:
            repository = Path(directory) / "seed.git"
            recovery.restore_git(package.resolve(), repository, git)
            tree = cls._write_tree(repository, files)
            stamp = manifest["plan"]["checkpoint_utc"]
            seconds = int(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
            identity = f"QIK-VRT project broker <qikvrt-project@example.invalid> {seconds} +0000"
            commit_raw = f"tree {tree}\nparent {git['head']}\nauthor {identity}\ncommitter {identity}\n\nqikvrt: project seed {plan_sha}\n".encode()
            commit = cls._write_object(repository, "commit", commit_raw)
            recovery.git_command(repository, "update-ref", seed_ref, commit, "0" * 40)
            prefix = Path(directory) / "seed-pack"
            name = recovery.git_command(repository, "pack-objects", "--threads=1", "--window=0", "--all", str(prefix))
            pack = recovery.read_file(Path(str(prefix) + "-" + name + ".pack"), PROJECT_PACK_MAX_BYTES)
        refs = {**git["refs"], seed_ref: commit}
        wire = cls._seed_wire(refs, pack)
        if len(wire) > PROJECT_PACK_MAX_BYTES:
            raise TransitionError("PROJECT_V1_SEED_CAPACITY_EXCEEDED")
        return {"ref": seed_ref, "commit": commit, "tree": tree, "refs": refs,
                "descriptor": descriptor, "wire": wire, "wire_sha256": recovery.digest(wire), "wire_bytes": len(wire)}

    @classmethod
    def _registration_objects(cls, registration: dict) -> list[dict]:
        raw = canonical_json_bytes(registration)
        blob = cls._git_object("blob", raw)
        filename = "QIKVRT_PROJECT_REGISTRATION.json"
        tree = cls._git_object("tree", b"100644 " + filename.encode() + b"\0" + bytes.fromhex(blob))
        stamp = registration["project_plan"]["checkpoint_utc"]
        seconds = int(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
        identity = {"name": "QIK-VRT project broker", "email": "qikvrt-project@example.invalid", "date": stamp}
        message = "qikvrt: root project registration " + registration["project_plan_sha256"] + "\n"
        commit_raw = f"tree {tree}\nauthor {identity['name']} <{identity['email']}> {seconds} +0000\ncommitter {identity['name']} <{identity['email']}> {seconds} +0000\n\n{message}".encode()
        commit = cls._git_object("commit", commit_raw)
        return [
            {"endpoint": "git/blobs", "sha": blob, "payload": {"content": base64.b64encode(raw).decode(), "encoding": "base64"}},
            {"endpoint": "git/trees", "sha": tree, "payload": {"tree": [{"path": filename, "mode": "100644", "type": "blob", "sha": blob}]}},
            {"endpoint": "git/commits", "sha": commit, "payload": {"message": message, "tree": tree, "parents": [], "author": identity, "committer": identity}},
            {"endpoint": "git/refs", "sha": commit, "payload": {"ref": registration["root_ref"], "sha": commit}},
        ]

    def _project_admit(self, db, token: str, permit: dict, doc: dict) -> dict:
        self._validate_project_document(doc)
        return self.cp.project_admission(db, token, permit, doc["project_plan"], doc["project_plan_sha256"],
                                         recovery.digest(self._credential().encode()), doc["effect_id"])

    @classmethod
    def _validate_project_document(cls, doc: dict) -> None:
        recovery.exact(doc, {"schema", "operation", "effect_id", "repository", "permit", "binding", "project_plan",
            "project_plan_sha256", "registration", "root_ref", "root_objects", "repository_payload", "seed_refs",
            "seed_descriptor", "seed_wire_sha256", "seed_wire_bytes", "steps"}, "project durable intent")
        plan = doc["project_plan"]
        root_ref = "refs/heads/work/qikvrt-project-register/" + recovery.digest(plan["target_repository"].casefold().encode())
        seed_ref = "refs/heads/work/qikvrt-project-seed/" + plan["new_node_id"]
        registration = doc["registration"]
        recovery.exact(registration, {"schema", "root_repository", "root_ref", "project_plan", "project_plan_sha256",
            "permit", "source_binding", "seed_ref", "seed_commit", "seed_tree", "runtime_rebinding_required", "effect_ack_done"}, "root registration")
        expected = {"schema": "qikvrt_root_project_registration_v1", "root_repository": recovery.ROOT_REPOSITORY,
                    "root_ref": root_ref, "project_plan": plan, "project_plan_sha256": doc["project_plan_sha256"],
                    "permit": doc["permit"], "source_binding": doc["binding"], "seed_ref": seed_ref,
                    "seed_commit": registration["seed_commit"], "seed_tree": registration["seed_tree"],
                    "runtime_rebinding_required": True, "effect_ack_done": False}
        for field in ("seed_commit", "seed_tree"):
            if not isinstance(registration[field], str) or not recovery.HEX160.fullmatch(registration[field]):
                raise TransitionError("invalid project seed object identity")
        objects = cls._registration_objects(expected)
        payload = {"name": plan["target_repository"].split("/")[1], "private": True, "auto_init": False,
                   "description": "QIKVRT project intent " + recovery.digest((doc["effect_id"] + "\0" + doc["project_plan_sha256"]).encode()),
                   "has_issues": False, "has_projects": False, "has_wiki": False}
        steps = [{"kind": "root", "path": "repos/" + recovery.ROOT_REPOSITORY + "/" + obj["endpoint"], "payload": obj["payload"], "sha": obj["sha"]} for obj in objects]
        steps += [{"kind": "repository", "path": "orgs/Goldkelch/repos", "payload": payload},
                  {"kind": "seed", "path": plan["target_repository"] + ".git/git-receive-pack"}]
        if (doc["schema"] != "qikvrt_fenced_project_intent_v1" or doc["operation"] != "manifest_project"
                or doc["repository"] != PROVIDER_REPOSITORY or not doc["effect_id"].startswith("project:")
                or recovery.digest(canonical_json_bytes(plan)) != doc["project_plan_sha256"]
                or registration != expected or doc["root_ref"] != root_ref or doc["root_objects"] != objects
                or doc["repository_payload"] != payload or doc["steps"] != steps
                or doc["seed_refs"] != {**plan["source_git"]["refs"], seed_ref: registration["seed_commit"]}
                or doc["seed_descriptor"].get("identity") != cls._project_identity(plan)
                or type(doc["seed_wire_bytes"]) is not int or not 0 < doc["seed_wire_bytes"] <= PROJECT_PACK_MAX_BYTES):
            raise TransitionError("PROJECT_DURABLE_INTENT_CONTRACT_MISMATCH")
        recovery.require_digest(doc["seed_wire_sha256"])

    def _project_transport_guard(self, method: str, path: str, payload, admission: tuple | None) -> None:
        if admission is None or len(admission) != 4:
            raise TransitionError("project transport requires locked admission")
        db, token, permit, doc = admission
        state = self._project_admit(db, token, permit, doc)
        row = db.execute("SELECT status, document FROM provider_effects WHERE id=?", (doc["effect_id"],)).fetchone()
        if (row is None or row[0] not in {"PREPARED", "PENDING", "VERIFIED"}
                or row[1] != canonical_json_bytes(doc) or doc["permit"] != permit
                or doc["binding"] != state["binding"] or doc["operation"] != "manifest_project"):
            raise TransitionError("project transport escaped durable intent")
        root, target = recovery.ROOT_REPOSITORY, doc["project_plan"]["target_repository"]
        gets = {"repos/" + root, "repos/" + target,
                f"repos/{self.repository}/git/commits/{state['binding']['head']}",
                f"repos/{root}/git/ref/{doc['root_ref'].removeprefix('refs/')}",
                *(f"repos/{root}/{o['endpoint']}/{o['sha']}" for o in doc["root_objects"][:3]),
                target + ".git/info/refs?service=git-receive-pack", target + ".git/info/refs?service=git-upload-pack"}
        if method == "GET" and payload is None and path in gets:
            return
        if method == "POST" and path == target + ".git/git-upload-pack" and payload == self._fetch_wire(doc["seed_refs"]):
            return  # Native read-only fetch, never a repository mutation.
        if row[0] != "PENDING":
            raise TransitionError("project mutation lacks durable PENDING admission")
        for index, step in enumerate(doc["steps"]):
            if path != step["path"] or method != "POST":
                continue
            pending = db.execute("SELECT status FROM provider_project_steps WHERE effect_id=? AND step=?",
                                 (doc["effect_id"], index)).fetchone()
            if pending != ("PENDING",):
                break
            if step["kind"] == "seed":
                if isinstance(payload, bytes) and len(payload) == doc["seed_wire_bytes"] and recovery.digest(payload) == doc["seed_wire_sha256"]:
                    return
            elif payload == step["payload"]:
                return
        raise TransitionError("project mutation outside exact create-only step")

    def _git_request(self, method: str, service: str, data: bytes | None, *, admission: tuple) -> bytes:
        target = admission[3]["project_plan"]["target_repository"]
        path = target + ".git/" + ("info/refs?service=" + service if method == "GET" else service)
        self._project_transport_guard(method, path, data, admission)
        status, raw = self._raw_provider_request("https://github.com/" + path, method, data,
            "application/x-" + service + "-request", "application/x-" + service + ("-advertisement" if method == "GET" else "-result"),
            git_auth=True, maximum=PROJECT_PACK_MAX_BYTES, admission=admission, project_path=path)
        if status != 200:
            raise TransitionError("PROJECT_GIT_OUTCOME_READBACK_ONLY")
        return raw

    @staticmethod
    def _project_hold(reason: str) -> dict:
        return {"schema": "qikvrt_project_manifestation_result_v1", "state": "HOLD", "reason": reason,
                "remote_repository_created": False, "remote_repository_creation_verified": False,
                "external_effect_observation": "NOT_ESTABLISHED_NO_COMPLETION_CLAIM",
                "root_registration_verified": False,
                "full_node_admitted": False, "effect_ack_done": False}

    def _project_request(self, db, token, permit, doc, method, path, payload=None):
        return self._request(method, "", payload, project_path=path, admission=(db, token, permit, doc))

    def _read_registration(self, db, token, permit, doc) -> None:
        prefix = "repos/" + recovery.ROOT_REPOSITORY + "/"
        objects = doc["root_objects"]
        status, ref = self._project_request(db, token, permit, doc, "GET", prefix + "git/ref/" + doc["root_ref"].removeprefix("refs/"))
        if (status != 200 or ref.get("ref") != doc["root_ref"] or not isinstance(ref.get("object"), dict)
                or ref["object"].get("type") != "commit" or ref["object"].get("sha") != objects[2]["sha"]):
            raise TransitionError("ROOT_REGISTER_REF_READBACK_MISMATCH")
        for obj in objects[:3]:
            status, observed = self._project_request(db, token, permit, doc, "GET", prefix + obj["endpoint"] + "/" + obj["sha"])
            if status != 200 or observed.get("sha") != obj["sha"]:
                raise TransitionError("ROOT_REGISTER_OBJECT_READBACK_MISMATCH")
            if obj["endpoint"] == "git/commits":
                if observed.get("tree", {}).get("sha") != objects[1]["sha"] or observed.get("parents") != []:
                    raise TransitionError("ROOT_REGISTER_COMMIT_READBACK_MISMATCH")
            elif obj["endpoint"] == "git/trees":
                entries = [{k: entry.get(k) for k in ("path", "mode", "type", "sha")} for entry in observed.get("tree", [])]
                if observed.get("truncated") is not False or entries != obj["payload"]["tree"]:
                    raise TransitionError("ROOT_REGISTER_TREE_READBACK_MISMATCH")
            else:
                try:
                    raw = base64.b64decode("".join(observed.get("content", "").split()), validate=True)
                except (ValueError, TypeError) as exc:
                    raise TransitionError("ROOT_REGISTER_BYTE_READBACK_MISMATCH") from exc
                if observed.get("encoding") != "base64" or observed.get("size") != len(raw) or raw != canonical_json_bytes(doc["registration"]):
                    raise TransitionError("ROOT_REGISTER_BYTE_READBACK_MISMATCH")

    def _project_repository(self, db, token, permit, doc, *, seeded=False) -> dict:
        target = doc["project_plan"]["target_repository"]
        status, repository = self._project_request(db, token, permit, doc, "GET", "repos/" + target)
        if (status != 200 or repository.get("full_name") != target or repository.get("private") is not True
                or repository.get("owner", {}).get("login") != "Goldkelch"
                or repository.get("owner", {}).get("type") != "Organization"
                or type(repository.get("id")) is not int or repository["id"] <= 0
                or repository.get("description") != doc["repository_payload"]["description"]
                or (seeded and repository.get("default_branch") != "main")):
            raise TransitionError("PROJECT_REPOSITORY_READBACK_MISMATCH")
        return repository

    def manifest_project(self, token: str, permit: dict, operation: dict) -> dict:
        """Finite create-only saga in the existing broker. Replay is readback-only."""
        effect_id = operation["effect_id"]
        if not isinstance(effect_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", effect_id):
            raise TransitionError("invalid project effect ID")
        key = "project:" + effect_id
        plan, plan_sha = operation["project_plan"], operation["project_plan_sha256"]
        if not isinstance(plan, dict):
            raise TransitionError("project plan must be an object")
        try:
            with self.cp.transaction() as db:
                state = self.cp.provider_admission(db, token, permit, self.repository)
                try:
                    credential_sha = recovery.digest(self._credential().encode())
                except TransitionError as exc:
                    raise ProjectCapabilityRequired("GOLDKELCH_CREATE_CAPABILITY_REQUIRED") from exc
                self.cp.project_admission(db, token, permit, plan, plan_sha, credential_sha, key)
                self._journal(db)
                prior = db.execute("SELECT document FROM provider_effects WHERE id=?", (key,)).fetchone()
                if prior and (decode(prior[0]).get("project_plan_sha256") != plan_sha or decode(prior[0]).get("permit") != permit):
                    raise TransitionError("PROJECT_REPLAY_SUBJECT_MISMATCH")
                if prior and operation["operation"] != "readback_project":
                    return self._project_hold("PROJECT_REPLAY_READBACK_ONLY")
                if operation["operation"] == "readback_project":
                    if not prior:
                        return self._project_hold("PROJECT_INTENT_MISSING")
                elif db.execute("SELECT 1 FROM provider_effects WHERE status IN ('PREPARED','PENDING') LIMIT 1").fetchone():
                    return self._project_hold("UNRESOLVED_INTENT_READBACK_ONLY")
            package = Path(operation["checkpoint"])
            if not package.is_absolute():
                raise TransitionError("absolute private checkpoint path required")
            manifest = recovery.verify_project_plan(package, plan["source_checkpoint_sha256"], plan, plan_sha)
            binding = state["binding"]
            if (plan["parent_repository"] != self.repository or plan["parent_node_id"] != binding["node_id"]
                    or plan["source_checkpoint_sha256"] != binding["manifest_sha256"]
                    or any(manifest["plan"]["git"][k] != binding[k] for k in ("head", "tree"))):
                raise TransitionError("PROJECT_PARENT_CHECKPOINT_LINEAGE_MISMATCH")
            if operation["operation"] == "readback_project":
                return self._recover_project(token, permit, key, plan, plan_sha, manifest)
            seed = self._project_seed(package, plan, plan_sha, manifest)
            root_ref = "refs/heads/work/qikvrt-project-register/" + recovery.digest(plan["target_repository"].casefold().encode())
            registration = {"schema": "qikvrt_root_project_registration_v1", "root_repository": recovery.ROOT_REPOSITORY,
                            "root_ref": root_ref, "project_plan": plan, "project_plan_sha256": plan_sha,
                            "permit": permit, "source_binding": binding,
                            "seed_ref": seed["ref"], "seed_commit": seed["commit"], "seed_tree": seed["tree"],
                            "runtime_rebinding_required": True, "effect_ack_done": False}
            objects = self._registration_objects(registration)
            repository_payload = {"name": plan["target_repository"].split("/")[1], "private": True, "auto_init": False,
                                  "description": "QIKVRT project intent " + recovery.digest((key + "\0" + plan_sha).encode()),
                                  "has_issues": False, "has_projects": False, "has_wiki": False}
            steps = [{"kind": "root", "path": "repos/" + recovery.ROOT_REPOSITORY + "/" + o["endpoint"], "payload": o["payload"], "sha": o["sha"]} for o in objects]
            steps += [{"kind": "repository", "path": "orgs/Goldkelch/repos", "payload": repository_payload},
                      {"kind": "seed", "path": plan["target_repository"] + ".git/git-receive-pack"}]
            doc = {"schema": "qikvrt_fenced_project_intent_v1", "operation": "manifest_project", "effect_id": key,
                   "repository": self.repository, "permit": permit, "binding": binding,
                   "project_plan": plan, "project_plan_sha256": plan_sha, "registration": registration,
                   "root_ref": root_ref, "root_objects": objects, "repository_payload": repository_payload,
                   "seed_refs": seed["refs"], "seed_descriptor": seed["descriptor"],
                   "seed_wire_sha256": seed["wire_sha256"], "seed_wire_bytes": seed["wire_bytes"], "steps": steps}
            with self.cp.transaction() as db:
                self._project_admit(db, token, permit, doc)
                if db.execute("SELECT 1 FROM provider_effects WHERE id=? OR status IN ('PREPARED','PENDING') LIMIT 1", (key,)).fetchone():
                    return self._project_hold("CONCURRENT_PROJECT_INTENT_READBACK_ONLY")
                db.execute("CREATE TABLE IF NOT EXISTS provider_project_steps (effect_id TEXT NOT NULL, step INTEGER NOT NULL, status TEXT NOT NULL, PRIMARY KEY(effect_id, step))")
                db.execute("INSERT INTO provider_effects VALUES (?, ?, 'PREPARED', NULL)", (key, canonical_json_bytes(doc)))
                db.executemany("INSERT INTO provider_project_steps VALUES (?, ?, 'PREPARED')", [(key, i) for i in range(len(steps))])
                db.execute("UPDATE provider_project_grants SET consumed_effect_id=? WHERE target=? AND consumed_effect_id IS NULL", (key, plan["target_repository"].casefold()))
                state = self.cp.state(db)
                state["revision"] += 1
                self.cp.store(db, state)
            with self.cp.transaction() as db:
                self._project_admit(db, token, permit, doc)
                status, root = self._project_request(db, token, permit, doc, "GET", "repos/" + recovery.ROOT_REPOSITORY)
                if status != 200 or root.get("full_name") != recovery.ROOT_REPOSITORY or root.get("permissions", {}).get("push") is not True:
                    return self._project_hold("GOLDKELCH_ROOT_CONTENTS_ADMISSION_REQUIRED")
                for path in ("repos/" + plan["target_repository"], "repos/" + recovery.ROOT_REPOSITORY + "/git/ref/" + root_ref.removeprefix("refs/")):
                    status, _ = self._project_request(db, token, permit, doc, "GET", path)
                    if status == 200:
                        db.execute("UPDATE provider_effects SET status='REJECTED' WHERE id=?", (key,))
                        return self._project_hold("PROJECT_NAME_OR_ROOT_REGISTRATION_COLLISION")
                    if status != 404:
                        return self._project_hold("PROJECT_ABSENCE_NOT_ESTABLISHED")
                status, source = self._project_request(db, token, permit, doc, "GET", f"repos/{self.repository}/git/commits/{binding['head']}")
                if status != 200 or source.get("sha") != binding["head"] or source.get("tree", {}).get("sha") != binding["tree"]:
                    return self._project_hold("PROJECT_SOURCE_HEAD_TREE_READBACK_MISMATCH")
                db.execute("UPDATE provider_effects SET status='PENDING' WHERE id=?", (key,))
            for index, step in enumerate(steps):
                with self.cp.transaction() as db:
                    self._project_admit(db, token, permit, doc)
                    if db.execute("SELECT status FROM provider_project_steps WHERE effect_id=? AND step=?", (key, index)).fetchone() != ("PREPARED",):
                        raise TransitionError("PROJECT_STEP_ALREADY_DISPATCHED")
                    db.execute("UPDATE provider_project_steps SET status='PENDING' WHERE effect_id=? AND step=?", (key, index))
                with self.cp.transaction() as db:
                    self._project_admit(db, token, permit, doc)
                    if step["kind"] == "seed":
                        self._read_registration(db, token, permit, doc)
                        self._project_repository(db, token, permit, doc)
                        advertised = self._git_request("GET", "git-receive-pack", None, admission=(db, token, permit, doc))
                        refs, capabilities = self._advertised_refs(advertised, "git-receive-pack")
                        if refs or not {"atomic", "report-status"}.issubset(capabilities):
                            raise TransitionError("PROJECT_SEED_NOT_EMPTY_OR_ATOMIC_CREATE_UNAVAILABLE")
                        raw = self._git_request("POST", "git-receive-pack", seed["wire"], admission=(db, token, permit, doc))
                        lines, tail = self._packets(raw)
                        if tail or lines != [b"unpack ok\n", *[("ok " + ref + "\n").encode() for ref in sorted(seed["refs"])]]:
                            raise TransitionError("PROJECT_ATOMIC_SEED_OUTCOME_READBACK_ONLY")
                    else:
                        if step["kind"] == "repository":
                            self._read_registration(db, token, permit, doc)
                        status, observed = self._project_request(db, token, permit, doc, "POST", step["path"], step["payload"])
                        if status in {401, 403, 409, 422}:
                            db.execute("UPDATE provider_effects SET status='REJECTED' WHERE id=?", (key,))
                            db.execute("UPDATE provider_project_steps SET status='REJECTED' WHERE effect_id=? AND step=?", (key, index))
                            return self._project_hold("PROJECT_NATIVE_CREATE_REJECTED_READBACK_ONLY")
                        if status != 201 or (step["kind"] == "root" and step["path"].endswith(("/blobs", "/trees", "/commits")) and observed.get("sha") != step["sha"]):
                            raise TransitionError("PROJECT_CREATE_OUTCOME_READBACK_ONLY")
                        if step["kind"] == "repository":
                            fresh = self._project_repository(db, token, permit, doc)
                            if observed.get("id") != fresh["id"]:
                                raise TransitionError("PROJECT_CREATED_REPOSITORY_ID_MISMATCH")
                    db.execute("UPDATE provider_project_steps SET status='VERIFIED' WHERE effect_id=? AND step=?", (key, index))
            return self._recover_project(token, permit, key, plan, plan_sha, manifest)
        except ProjectCapabilityRequired as exc:
            return self._project_hold(str(exc))

    def _read_project_seed(self, db, token, permit, doc, manifest) -> None:
        advertised = self._git_request("GET", "git-upload-pack", None, admission=(db, token, permit, doc))
        refs, _ = self._advertised_refs(advertised, "git-upload-pack")
        if refs != doc["seed_refs"]:
            raise TransitionError("PROJECT_SEED_REF_READBACK_MISMATCH")
        raw = self._git_request("POST", "git-upload-pack", self._fetch_wire(refs), admission=(db, token, permit, doc))
        nak = self._packet(b"NAK\n")
        if not raw.startswith(nak + b"PACK"):
            raise TransitionError("PROJECT_SEED_PACK_READBACK_MISMATCH")
        with tempfile.TemporaryDirectory(prefix="qikvrt-project-readback-") as directory:
            base = Path(directory)
            repository = base / "readback.git"
            recovery.git_command(base, "init", "--bare", "--object-format=sha1", str(repository))
            pack = base / "readback.pack"
            pack.write_bytes(raw[len(nak):])
            recovery.git_command(repository, "index-pack", str(pack))
            # Install the independently fetched pack, never reuse seed/source objects.
            (repository / "objects" / "pack").mkdir(exist_ok=True)
            for file in (pack, pack.with_suffix(".idx")):
                file.rename(repository / "objects" / "pack" / file.name)
            for ref, oid in refs.items():
                recovery.git_command(repository, "update-ref", ref, oid, "0" * 40)
            recovery.git_command(repository, "symbolic-ref", "HEAD", manifest["plan"]["git"]["head_ref"])
            recovery.git_command(repository, "fsck", "--full", "--strict")
            actual = recovery.git_snapshot(repository, manifest["plan"]["git"]["required_objects"])
            expected = {**manifest["plan"]["git"], "refs": dict(sorted(refs.items()))}
            if actual != expected:
                raise TransitionError("PROJECT_HISTORY_HEAD_TREE_READBACK_MISMATCH")
            seed = doc["registration"]
            parents = recovery.git_command(repository, "rev-list", "--parents", "-n", "1", seed["seed_commit"]).split()
            if parents != [seed["seed_commit"], doc["binding"]["head"]] or recovery.git_command(repository, "rev-parse", seed["seed_commit"] + "^{tree}") != seed["seed_tree"]:
                raise TransitionError("PROJECT_SEED_PARENT_TREE_READBACK_MISMATCH")
            archive = base / "seed.tar"
            recovery.git_command(repository, "archive", "--format=tar", "--output=" + str(archive), seed["seed_commit"])
            if archive.stat().st_size > PROJECT_PACK_MAX_BYTES:
                raise TransitionError("PROJECT_READBACK_CAPACITY_EXCEEDED")
            received = {}
            with tarfile.open(archive) as tar:
                for member in tar.getmembers():
                    if member.isdir():
                        continue
                    if not member.isfile() or member.size > PROJECT_PACK_MAX_BYTES:
                        raise TransitionError("PROJECT_SEED_UNSAFE_READBACK")
                    name = recovery.safe_path(member.name)
                    if name in received:
                        raise TransitionError("PROJECT_SEED_DUPLICATE_READBACK")
                    received[name] = tar.extractfile(member).read(PROJECT_PACK_MAX_BYTES + 1)
            checkpoint = base / "checkpoint"
            checkpoint.mkdir(mode=0o700)
            expected_paths = {"checkpoint/manifest.json", "checkpoint/signature.bin", "checkpoint/repository.bundle", "QIKVRT_PROJECT_SEED.json"}
            modes = {"manifest.json": 0o644, "signature.bin": 0o644, "repository.bundle": 0o600}
            for asset in manifest["plan"]["assets"]:
                name = "payload/" + asset["path"]
                modes[name] = asset["mode"]
                expected_paths.add("checkpoint/" + name)
            if set(received) != expected_paths or received["QIKVRT_PROJECT_SEED.json"] != canonical_json_bytes(doc["seed_descriptor"]):
                raise TransitionError("PROJECT_SEED_BYTES_OR_IDENTITY_READBACK_MISMATCH")
            for name, mode in modes.items():
                destination = checkpoint / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(received["checkpoint/" + name])
                destination.chmod(mode)
            recovery.verify_checkpoint(checkpoint, doc["project_plan"]["source_checkpoint_sha256"])

    def _recover_project(self, token, permit, key, plan, plan_sha, manifest) -> dict:
        with self.cp.transaction() as db:
            row = db.execute("SELECT status, document, receipt FROM provider_effects WHERE id=?", (key,)).fetchone()
            if row is None or row[0] not in {"PENDING", "VERIFIED"}:
                return self._project_hold("PROJECT_INTENT_NOT_DISPATCHED_OR_REJECTED")
            doc = decode(row[1])
            self._project_admit(db, token, permit, doc)
            if doc["project_plan"] != plan or doc["project_plan_sha256"] != plan_sha or doc["permit"] != permit:
                raise TransitionError("PROJECT_READBACK_SUBJECT_MISMATCH")
            steps = db.execute("SELECT step, status FROM provider_project_steps WHERE effect_id=? ORDER BY step", (key,)).fetchall()
            if len(steps) != len(doc["steps"]) or any(i != index or status not in {"PENDING", "VERIFIED"} for index, (i, status) in enumerate(steps)):
                return self._project_hold("PARTIAL_PROJECT_INTENT_READBACK_ONLY")
            self._read_registration(db, token, permit, doc)
            repository = self._project_repository(db, token, permit, doc, seeded=True)
            self._read_project_seed(db, token, permit, doc, manifest)
            self._read_registration(db, token, permit, doc)
            fresh = self._project_repository(db, token, permit, doc, seeded=True)
            if repository["id"] != fresh["id"]:
                raise TransitionError("PROJECT_REPOSITORY_ID_READBACK_DRIFT")
            final_refs, _ = self._advertised_refs(self._git_request("GET", "git-upload-pack", None,
                admission=(db, token, permit, doc)), "git-upload-pack")
            if final_refs != doc["seed_refs"]:
                raise TransitionError("PROJECT_FINAL_REF_READBACK_DRIFT")
            live = (not self._project_fixture and getattr(self._request, "__func__", None) is _LIVE_PROVIDER_REQUEST
                    and getattr(self._git_request, "__func__", None) is _LIVE_PROJECT_GIT_REQUEST
                    and getattr(self._raw_provider_request, "__func__", None) is _LIVE_RAW_PROVIDER_REQUEST
                    and urllib.request.build_opener is _LIVE_HTTP_OPENER)
            receipt = {"schema": "qikvrt_project_manifestation_readback_v1", "effect_id": key, "permit": permit,
                       "project_plan_sha256": plan_sha, "target_repository": plan["target_repository"],
                       "root_ref": doc["root_ref"], "root_commit": doc["root_objects"][2]["sha"],
                       "seed_ref": doc["registration"]["seed_ref"], "seed_commit": doc["registration"]["seed_commit"],
                       "repository_id": repository["id"], "source_checkpoint_sha256": plan["source_checkpoint_sha256"],
                       "observed_utc": datetime.now(timezone.utc).isoformat(),
                       "evidence_class": "LIVE_PROVIDER_READBACK" if live else "LOCAL_PROVIDER_FIXTURE_READBACK",
                       "remote_repository_created": live, "root_registration_verified": live,
                       "fresh_provider_readback": live, "fresh_fixture_readback": not live,
                       "history_and_checkpoint_bytes_verified": True, "runtime_rebinding_required": True,
                       "live_runtime_verified": False, "full_node_admitted": False, "effect_ack_done": False,
                       "state": "HOLD_NEW_NODE_RUNTIME_REBINDING_AND_SEED_ACCEPTANCE" if live else "HOLD_PRODUCTIVE_PROJECT_ACCEPTANCE"}
            if row[0] == "VERIFIED":
                previous = decode(row[2])
                if (not isinstance(previous, dict) or set(previous) != set(receipt)
                        or {k: v for k, v in previous.items() if k != "observed_utc"} != {k: v for k, v in receipt.items() if k != "observed_utc"}):
                    raise TransitionError("PROJECT_DURABLE_RECEIPT_MISMATCH")
            db.execute("UPDATE provider_effects SET status='VERIFIED', receipt=? WHERE id=?", (canonical_json_bytes(receipt), key))
        with self.cp.transaction() as db:
            self._project_admit(db, token, permit, doc)
            observed = db.execute("SELECT status, document, receipt FROM provider_effects WHERE id=?", (key,)).fetchone()
            if observed != ("VERIFIED", canonical_json_bytes(doc), canonical_json_bytes(receipt)):
                raise TransitionError("PROJECT_DURABLE_LEDGER_READBACK_MISMATCH")
        return receipt

    @staticmethod
    def _twin_result(result: dict) -> tuple[dict, dict, dict]:
        """Reconstruct the bounded effect; client booleans are not proof."""
        from dataclasses import asdict
        from src.qikvrt_siemens_reference_integration import TwinState, prepare, commit_simulated, reobserve, digest
        recovery.exact(result, {"schema", "binding", "request", "before_state", "response", "effect_ack_done"}, "API result")
        if result["schema"] != "qikvrt_reflexive_twin_effect_v1" or result["effect_ack_done"] is not False:
            raise TransitionError("invalid API effect scope")
        binding = result["binding"]
        recovery.exact(binding, {"repository", "pr", "head", "tree", "effect_id", "expected_predecessor_effect_id", "expected_state_sha256"}, "API binding")
        if (binding["repository"] != PROVIDER_REPOSITORY or type(binding["pr"]) is not int or binding["pr"] < 1
                or not all(isinstance(binding[k], str) and re.fullmatch(r"[0-9a-f]{40}", binding[k]) for k in ("head", "tree"))
                or not isinstance(binding["effect_id"], str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", binding["effect_id"])
                or (binding["expected_predecessor_effect_id"] is not None and
                    (not isinstance(binding["expected_predecessor_effect_id"], str) or
                     not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", binding["expected_predecessor_effect_id"])))):
            raise TransitionError("invalid exact API subject")
        request = result["request"]
        recovery.exact(request, {"expected_version", "target_velocity_mps", "binding"}, "API request")
        if request["binding"] != binding or type(request["expected_version"]) is not int:
            raise TransitionError("request/result binding mismatch")
        before = result["before_state"]
        recovery.exact(before, {"twin_id", "version", "position_m", "velocity_mps", "temperature_c"}, "before twin")
        if (not isinstance(before["twin_id"], str) or not 1 <= len(before["twin_id"]) <= 128
                or type(before["version"]) is not int or before["version"] < 0
                or any(type(before[k]) not in (int, float) for k in ("position_m", "velocity_mps", "temperature_c"))
                or type(request["target_velocity_mps"]) not in (int, float)):
            raise TransitionError("invalid twin state")
        canonical_json_bytes(before)  # Reject non-finite values.
        state = TwinState.from_dict(before)
        if request["expected_version"] != state.version or binding["expected_state_sha256"] != digest(before):
            raise TransitionError("STALE_EXACT_TWIN_STATE")
        prepared = prepare(state, target_velocity_mps=request["target_velocity_mps"])
        after, effect = commit_simulated(state, prepared)
        response = {"prepared": prepared, "effect": effect, "receipt": reobserve(state, after, effect), "state": asdict(after)}
        if canonical_json_bytes(result["response"]) != canonical_json_bytes(response) or response["receipt"]["effect_ack"] is not True:
            raise TransitionError("API response/receipt reconstruction mismatch")
        return binding, before, response["state"]

    def _twin_source(self, binding: dict) -> None:
        status, pr = self._request("GET", "pulls/" + str(binding["pr"]))
        if (status != 200 or not isinstance(pr.get("head"), dict)
                or not isinstance(pr["head"].get("repo"), dict)
                or pr.get("number") != binding["pr"] or pr.get("state") != "open"
                or pr.get("head", {}).get("sha") != binding["head"]
                or pr.get("head", {}).get("repo", {}).get("full_name") != self.repository):
            raise TransitionError("STALE_REPOSITORY_PR_HEAD")
        status, commit = self._request("GET", "git/commits/" + binding["head"])
        if (status != 200 or not isinstance(commit.get("tree"), dict)
                or commit.get("sha") != binding["head"] or commit["tree"].get("sha") != binding["tree"]):
            raise TransitionError("STALE_REPOSITORY_TREE")

    @staticmethod
    def _git_object(kind: str, raw: bytes) -> str:
        return hashlib.sha1(kind.encode() + b" " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

    @classmethod
    def _twin_objects(cls, result: dict, predecessor_commit: str | None, stamp: str) -> tuple[str, list[dict]]:
        """Immutable content-addressed objects; only the final ref is a CAS."""
        binding, before, after = cls._twin_result(result)
        raw = canonical_json_bytes(result)
        blob = cls._git_object("blob", raw)
        filename = "QIKVRT_API_EFFECT.json"
        tree_raw = b"100644 " + filename.encode() + b"\0" + bytes.fromhex(blob)
        tree = cls._git_object("tree", tree_raw)
        parents = [binding["head"]]
        if predecessor_commit and predecessor_commit not in parents:
            parents.append(predecessor_commit)
        seconds = int(datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
        identity = {"name": "QIK-VRT API broker", "email": "qikvrt-api@example.invalid", "date": stamp}
        message = "qikvrt: reflexive twin effect " + recovery.digest(raw) + "\n"
        commit_raw = ("tree " + tree + "\n" + "".join("parent " + p + "\n" for p in parents)
                      + f"author {identity['name']} <{identity['email']}> {seconds} +0000\n"
                      + f"committer {identity['name']} <{identity['email']}> {seconds} +0000\n\n" + message).encode()
        commit = cls._git_object("commit", commit_raw)
        twin_key = recovery.digest((binding["repository"] + "\0" + before["twin_id"]).encode())
        ref = f"refs/heads/work/qikvrt-twin-effects/{twin_key}/{after['version']}"
        objects = [
            {"endpoint": "git/blobs", "sha": blob, "payload": {"content": base64.b64encode(raw).decode(), "encoding": "base64"}},
            {"endpoint": "git/trees", "sha": tree, "payload": {"tree": [{"path": filename, "mode": "100644", "type": "blob", "sha": blob}]}},
            {"endpoint": "git/commits", "sha": commit, "payload": {"message": message, "tree": tree, "parents": parents, "author": identity, "committer": identity}},
            {"endpoint": "git/refs", "sha": commit, "payload": {"ref": ref, "sha": commit}},
        ]
        return ref, objects

    @classmethod
    def _validate_twin_document(cls, doc: dict) -> None:
        recovery.exact(doc, {"schema", "repository", "permit", "binding", "operation", "effect_id", "api_result", "predecessor_commit", "created_utc", "ref", "objects"}, "twin intent")
        binding, _, _ = cls._twin_result(doc["api_result"])
        ref, objects = cls._twin_objects(doc["api_result"], doc["predecessor_commit"], doc["created_utc"])
        if (doc["schema"] != "qikvrt_github_fenced_twin_intent_v1" or doc["operation"] != "persist_twin_transition"
                or doc["repository"] != binding["repository"] or doc["effect_id"] != "twin:" + binding["effect_id"]
                or doc["binding"]["head"] != binding["head"] or doc["binding"]["tree"] != binding["tree"]
                or doc["ref"] != ref or doc["objects"] != objects):
            raise TransitionError("twin durable intent binding mismatch")

    @staticmethod
    def _twin_journal(db) -> None:
        GitHubAuthorityProvider._journal(db)
        db.execute("""CREATE TABLE IF NOT EXISTS twin_effect_heads (
            twin_id TEXT PRIMARY KEY, version INTEGER NOT NULL, state_sha256 TEXT NOT NULL,
            effect_id TEXT, commit_sha TEXT)""")

    @staticmethod
    def _twin_predecessor(db, binding: dict, before: dict) -> str | None:
        row = db.execute("SELECT version, state_sha256, effect_id, commit_sha FROM twin_effect_heads WHERE twin_id=?", (before["twin_id"],)).fetchone()
        expected = (before["version"], binding["expected_state_sha256"], binding["expected_predecessor_effect_id"])
        if row is None:
            if binding["expected_predecessor_effect_id"] is not None:
                raise TransitionError("EXPECTED_PREDECESSOR_MISSING")
            return None
        if row[:3] != expected:
            raise TransitionError("STALE_TWIN_PREDECESSOR_CAS")
        return row[3]

    def persist_twin_transition(self, token: str, permit: dict, effect_id: str, result: dict) -> dict:
        binding, before, _ = self._twin_result(result)
        if effect_id != binding["effect_id"]:
            raise TransitionError("effect ID/result mismatch")
        key = "twin:" + effect_id
        # Reuse the same durable journal, takeover lock and capability issuer.
        with self.cp.transaction() as db:
            state = self.cp.provider_admission(db, token, permit, self.repository)
            if state["binding"]["head"] != binding["head"] or state["binding"]["tree"] != binding["tree"]:
                raise TransitionError("STALE_AUTHORITY_HEAD_TREE")
            self._twin_journal(db)
            if db.execute("SELECT 1 FROM provider_effects WHERE id=?", (key,)).fetchone():
                raise TransitionError("EFFECT_ID_ALREADY_CONSUMED_READBACK_ONLY")
            if db.execute("SELECT 1 FROM provider_effects WHERE status IN ('PREPARED','PENDING') LIMIT 1").fetchone():
                raise TransitionError("UNRESOLVED_INTENT_READBACK_ONLY")
            predecessor = self._twin_predecessor(db, binding, before)
            self._twin_source(binding)
            if predecessor:
                self._read_twin_predecessor(db, before["twin_id"], binding)
            stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            ref, objects = self._twin_objects(result, predecessor, stamp)
            doc = {"schema": "qikvrt_github_fenced_twin_intent_v1", "repository": self.repository,
                   "permit": permit, "binding": state["binding"], "operation": "persist_twin_transition",
                   "effect_id": key, "api_result": result, "predecessor_commit": predecessor,
                   "created_utc": stamp, "ref": ref, "objects": objects}
            status, _ = self._request("GET", "git/ref/" + ref.removeprefix("refs/"))
            if status != 404:
                raise TransitionError("NATIVE_TWIN_REF_CAS_NOT_ABSENT")
            db.execute("INSERT INTO provider_effects VALUES (?, ?, 'PREPARED', NULL)", (key, canonical_json_bytes(doc)))
            state["revision"] += 1
            self.cp.store(db, state)
        # Commit PENDING before any POST. All uncertain outcomes are GET-only.
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            row = db.execute("SELECT status FROM provider_effects WHERE id=?", (key,)).fetchone()
            if row != ("PREPARED",):
                raise TransitionError("TWIN_INTENT_NOT_PREPARED")
            self._twin_predecessor(db, binding, before)
            db.execute("UPDATE provider_effects SET status='PENDING' WHERE id=?", (key,))
        rejected = False
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            self._twin_source(binding)
            for obj in objects:
                self.cp.provider_admission(db, token, permit, self.repository)
                if obj["endpoint"] == "git/refs":
                    self._twin_source(binding)
                status, observed = self._request("POST", obj["endpoint"], obj["payload"], admission=(db, token, permit, doc))
                if obj["endpoint"] == "git/refs" and status in {409, 422}:
                    db.execute("UPDATE provider_effects SET status='REJECTED' WHERE id=?", (key,))
                    rejected = True
                    break
                if status != 201 or (obj["endpoint"] != "git/refs" and observed.get("sha") != obj["sha"]):
                    raise TransitionError("TWIN_TRANSPORT_OUTCOME_READBACK_ONLY")
        if rejected:
            raise TransitionError("NATIVE_TWIN_REF_CAS_REJECTED")
        return self.recover_twin_transition(token, permit, effect_id)

    def _read_twin_document(self, doc: dict) -> bytes:
        self._validate_twin_document(doc)
        binding, _, _ = self._twin_result(doc["api_result"])
        self._twin_source(binding)
        blob, tree, commit, _ = doc["objects"]
        status, observed = self._request("GET", "git/ref/" + doc["ref"].removeprefix("refs/"))
        if (status != 200 or observed.get("ref") != doc["ref"] or observed.get("object", {}).get("type") != "commit"
                or observed.get("object", {}).get("sha") != commit["sha"]):
            raise TransitionError("REPOSITORY_REF_READBACK_MISMATCH")
        status, observed = self._request("GET", "git/commits/" + commit["sha"])
        if (status != 200 or observed.get("sha") != commit["sha"] or observed.get("tree", {}).get("sha") != tree["sha"]
                or [p.get("sha") for p in observed.get("parents", [])] != commit["payload"]["parents"]):
            raise TransitionError("REPOSITORY_COMMIT_READBACK_MISMATCH")
        status, observed = self._request("GET", "git/trees/" + tree["sha"])
        entries = [{k: e.get(k) for k in ("path", "mode", "type", "sha")} for e in observed.get("tree", [])]
        if status != 200 or observed.get("sha") != tree["sha"] or observed.get("truncated") is not False or entries != tree["payload"]["tree"]:
            raise TransitionError("REPOSITORY_TREE_READBACK_MISMATCH")
        status, observed = self._request("GET", "git/blobs/" + blob["sha"])
        try:
            raw = base64.b64decode("".join(observed.get("content", "").split()), validate=True)
        except (ValueError, TypeError):
            raise TransitionError("REPOSITORY_BYTE_READBACK_MISMATCH") from None
        if (status != 200 or observed.get("encoding") != "base64" or observed.get("sha") != blob["sha"]
                or observed.get("size") != len(raw) or raw != canonical_json_bytes(doc["api_result"])
                or self._git_object("blob", raw) != blob["sha"]):
            raise TransitionError("REPOSITORY_BYTE_READBACK_MISMATCH")
        self._twin_source(binding)
        return raw

    def _read_twin_predecessor(self, db, twin_id: str, binding: dict) -> None:
        key = "twin:" + binding["expected_predecessor_effect_id"]
        row = db.execute("SELECT status, document FROM provider_effects WHERE id=?", (key,)).fetchone()
        if row is None or row[0] != "VERIFIED":
            raise TransitionError("PREDECESSOR_NOT_VERIFIED")
        doc = decode(row[1])
        _, _, after = self._twin_result(doc["api_result"])
        if after["twin_id"] != twin_id or doc["api_result"]["response"]["receipt"]["after_state_sha256"] != binding["expected_state_sha256"]:
            raise TransitionError("PREDECESSOR_STATE_BINDING_MISMATCH")
        self._read_twin_document(doc)  # Reobserve bytes; no inherited proof.

    def recover_twin_transition(self, token: str, permit: dict, effect_id: str) -> dict:
        if not isinstance(effect_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", effect_id):
            raise TransitionError("invalid effect ID")
        key = "twin:" + effect_id
        with self.cp.transaction() as db:
            state = self.cp.provider_admission(db, token, permit, self.repository)
            self._twin_journal(db)
            row = db.execute("SELECT status, document FROM provider_effects WHERE id=?", (key,)).fetchone()
            if row is None or row[0] not in {"PENDING", "VERIFIED"}:
                raise TransitionError("TWIN_EFFECT_MISSING_OR_REJECTED")
            doc = decode(row[1])
            if doc.get("permit") != permit or doc.get("binding") != state["binding"]:
                raise TransitionError("RECOVERY_PERMIT_SUBJECT_MISMATCH")
            raw = self._read_twin_document(doc)
            binding, before, after = self._twin_result(doc["api_result"])
            if row[0] != "VERIFIED":
                self._twin_predecessor(db, binding, before)
                db.execute("INSERT INTO twin_effect_heads VALUES (?, ?, ?, ?, ?) ON CONFLICT(twin_id) DO UPDATE SET version=excluded.version, state_sha256=excluded.state_sha256, effect_id=excluded.effect_id, commit_sha=excluded.commit_sha",
                           (before["twin_id"], after["version"], doc["api_result"]["response"]["receipt"]["after_state_sha256"], effect_id, doc["objects"][2]["sha"]))
                state["revision"] += 1
                self.cp.store(db, state)
            receipt = {"schema": "qikvrt_github_reflexive_twin_readback_v1", "binding": binding,
                       "ref": doc["ref"], "commit": doc["objects"][2]["sha"], "tree": doc["objects"][1]["sha"],
                       "blob": doc["objects"][0]["sha"], "api_result_sha256": recovery.digest(raw),
                       "fresh_provider_readback": True, "fresh_byte_readback": True,
                       "effect_scope": "BROKER_CREATE_ONLY_REFLEXIVE_TWIN_RECEIPT",
                       "effect_ack_done": False, "provider_authority_fencing_verified": False}
            if row[0] == "VERIFIED":
                prior = db.execute("SELECT receipt FROM provider_effects WHERE id=?", (key,)).fetchone()[0]
                if prior != canonical_json_bytes(receipt):
                    raise TransitionError("TWIN_LEDGER_RECEIPT_MISMATCH")
            else:
                db.execute("UPDATE provider_effects SET status='VERIFIED', receipt=? WHERE id=?", (canonical_json_bytes(receipt), key))
        # Separate durable ledger byte-readback after the final commit.
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            observed = db.execute("SELECT status, document, receipt FROM provider_effects WHERE id=?", (key,)).fetchone()
            if observed != ("VERIFIED", canonical_json_bytes(doc), canonical_json_bytes(receipt)):
                raise TransitionError("TWIN_LEDGER_READBACK_MISMATCH")
        return {"api_result": doc["api_result"], "api_result_bytes_b64": base64.b64encode(raw).decode(), "repository_receipt": receipt,
                "repository_effect_verified": True, "effect_ack_done": False, "effect_state": "EFFECT_ACK_CONTINUE"}

    def twin_intent_status(self, token: str, permit: dict, effect_id: str) -> str | None:
        """Authenticated durable admission observation, never a retry issuer."""
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            self._twin_journal(db)
            row = db.execute("SELECT status FROM provider_effects WHERE id=?", ("twin:" + effect_id,)).fetchone()
            return row[0] if row else None

    def latest_twin_effect(self, token: str, permit: dict, twin_id: str) -> str | None:
        """Select a durable cursor; the caller must freshly recover its bytes."""
        with self.cp.transaction() as db:
            self.cp.provider_admission(db, token, permit, self.repository)
            self._twin_journal(db)
            row = db.execute("SELECT effect_id FROM twin_effect_heads WHERE twin_id=?", (twin_id,)).fetchone()
            return row[0] if row else None



_LIVE_PROVIDER_REQUEST = GitHubAuthorityProvider._request
_LIVE_PROJECT_GIT_REQUEST = GitHubAuthorityProvider._git_request
_LIVE_RAW_PROVIDER_REQUEST = GitHubAuthorityProvider._raw_provider_request
_LIVE_HTTP_OPENER = urllib.request.build_opener


class QikvrtGitHubApiShim(BaseHTTPRequestHandler):
    server_version = "QIKVRTGitHubApiShim/2.1"

    def setup(self) -> None:
        super().setup()
        try:
            timeout = float(os.environ.get("QIKVRT_SOCKET_TIMEOUT_SECONDS", "10"))
        except ValueError:
            timeout = 10.0
        self.connection.settimeout(timeout if 0.1 <= timeout <= 120 else 10.0)

    def _send_json(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        if self.headers.get("Transfer-Encoding") is not None:
            raise ValueError("Transfer-Encoding is not supported")
        lengths = self.headers.get_all("Content-Length", failobj=[])
        if len(lengths) != 1:
            raise ValueError("exactly one Content-Length header is required")
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            raise ValueError("Content-Type must be application/json")
        try:
            n = int(self.headers.get("Content-Length", "0") or "0")
        except ValueError as exc:
            raise ValueError("invalid Content-Length") from exc
        if n <= 0:
            raise ValueError("JSON request body is required")
        if n > MAX_REQUEST_BYTES:
            raise ValueError("request too large")
        raw = self.rfile.read(n)
        if len(raw) != n:
            raise ValueError("incomplete request body")
        try:
            body = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=_unique_json_object,
                parse_constant=_reject_json_constant,
            )
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError("malformed UTF-8 JSON request") from exc
        if not isinstance(body, dict):
            raise ValueError("JSON request body must be an object")
        return body

    def _read_body(self) -> dict:
        # Original OIDC handler, reusing this adapter's strict JSON framing.
        return self._read_json()

    def _production_environment_rest(self, *, write: bool, publication: bool = False) -> None:
        from tools.qikvrt_authority_credentials import (production_environment, publication_handoff,
            ProductionBlock, PRODUCTION_SCHEMA, PUBLICATION_REST_SCHEMA)
        enabled = "QIKVRT_PUBLICATION_REST_ENABLED" if publication else "QIKVRT_PRODUCTION_ENVIRONMENT_ENABLED"
        route = PUBLICATION_REST_RE if publication else PRODUCTION_ENVIRONMENT_RE
        schema = PUBLICATION_REST_SCHEMA if publication else PRODUCTION_SCHEMA
        operation = publication_handoff if publication else production_environment
        if os.environ.get(enabled) != "1":
            return self._send_json(404, {"state": "HOLD", "reason":
                "PUBLICATION_REST_NOT_ENABLED" if publication else "PRODUCTION_ENVIRONMENT_NOT_ENABLED"})
        if not self._rate_allowed():
            return self._send_json(429, {"state": "HOLD", "reason": "LOCAL_RATE_LIMIT"})
        try:
            parsed = urlparse(self.path)
            match = route.fullmatch(parsed.path)
            if not match or "/".join(match.groups()) != "ingolf-lohmann/qik-vrt" or parsed.params or parsed.fragment:
                raise ProductionBlock("EXACT_AUTHORITY_PRODUCTION_ROUTE_REQUIRED")
            runtime = getattr(self.server, "authority_sso", None)
            if runtime is None:
                raise ProductionBlock("ORIGINAL_NATIVE_SSO_RUNTIME_REQUIRED")
            host = f"127.0.0.1:{self.server.server_port}"
            if (self.server.server_address[0] != "127.0.0.1" or self.headers.get("Host") != host
                    or self.headers.get("Sec-Fetch-Site") == "cross-site"
                    or (self.headers.get("Origin") and self.headers.get("Origin") != "http://" + host)
                    or (write and self.headers.get("Origin") != "http://" + host)):
                raise ProductionBlock("EXACT_NATIVE_SSO_ORIGIN_REQUIRED")
            supplied = self.headers.get("Authorization", "")
            bearer = supplied.removeprefix("Bearer ") if supplied.startswith("Bearer ") else ""
            if write:
                if parsed.query:
                    raise ProductionBlock("PRODUCTION_WRITE_QUERY_FORBIDDEN")
                request = self._read_json()
            else:
                if len(parsed.query) > 2048:
                    raise ProductionBlock("BOUNDED_PRODUCTION_READBACK_REQUIRED")
                fields = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True, max_num_fields=4)
                if any(len(v) != 1 for v in fields.values()):
                    raise ProductionBlock("SINGLE_VALUED_PRODUCTION_QUERY_REQUIRED")
                request = {k: v[0] for k, v in fields.items()}
            result = operation(runtime.personal_auth, bearer, request, os.environ, write=write)
            return self._send_json(200, result)
        except ProductionBlock as exc:
            return self._send_json(409, {"schema": schema, "state": "HOLD", "reason": str(exc), "effect_ack_done": False})
        except Exception:
            return self._send_json(409, {"schema": schema, "state": "HOLD", "reason": "PRODUCTION_SSO_OR_BINDING_UNAVAILABLE", "effect_ack_done": False})

    def _authorized(self) -> bool:
        token = os.environ.get("QIKVRT_API_TOKEN", "")
        if not _api_credential_valid():
            return False
        supplied = self.headers.get("Authorization", "")
        return hmac.compare_digest(supplied.encode("utf-8"), f"Bearer {token}".encode("utf-8"))

    def _rate_allowed(self) -> bool:
        try:
            limit = int(os.environ.get("QIKVRT_RATE_LIMIT_PER_MINUTE", "120"))
        except ValueError:
            return False
        if not 1 <= limit <= 100_000:
            return False
        identity = self.client_address[0]
        window = int(time.time() // 60)
        with _RATE_LOCK:
            if len(_RATE_WINDOWS) > 4096:
                stale = [key for key, (seen_window, _) in _RATE_WINDOWS.items() if seen_window != window]
                for key in stale:
                    _RATE_WINDOWS.pop(key, None)
            prior_window, count = _RATE_WINDOWS.get(identity, (window, 0))
            if prior_window != window:
                prior_window, count = window, 0
            count += 1
            _RATE_WINDOWS[identity] = (prior_window, count)
            return count <= limit

    @staticmethod
    def _boolean(raw: object, *, field: str) -> bool:
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, str) and raw.lower() in ("true", "false"):
            return raw.lower() == "true"
        raise ValueError(f"{field} must be true or false")

    def _ruleset_rest(self, *, write: bool) -> None:
        """Reuse the original fixed-writer controller behind explicit admission.

        The caller's REST credential never becomes a GitHub credential. Only
        the existing protected resolver supplies it; URL/ref/code are fixed.
        """
        if os.environ.get("QIKVRT_RULESET_AUTHORITY_ENABLED", "0") != "1":
            self._send_json(404, {"status": "BLOCK", "reason": "Ruleset REST not admitted"})
            return
        if not self._rate_allowed():
            self._send_json(429, {"status": "BLOCK", "reason": "rate limit exceeded"})
            return
        if not self._authorized():
            self._send_json(401, {"status": "BLOCK", "reason": "unauthorized"})
            return
        try:
            parsed = urlparse(self.path)
            match = RULESET_REST_RE.fullmatch(parsed.path)
            repository = "/".join(match.groups()) if match else ""
            if (repository != authority_client.RULESET_REPOSITORY
                    or os.environ.get("QIKVRT_ALLOWED_REPOSITORY") != repository):
                self._send_json(403, {"status": "BLOCK", "reason": "Authority repository required"})
                return
            from tools.qikvrt_required_review_gate import resolve_required_code_owner
            if os.environ.get("QIKVRT_API_PRINCIPAL", "").strip() != resolve_required_code_owner(repository):
                self._send_json(403, {"status": "BLOCK", "reason": "Bound Owner principal required"})
                return
            if parsed.params or parsed.fragment or len(parsed.query) > 4096:
                raise ValueError("bounded exact REST path required")
            common = {"request_id", "expected_main_sha", "writer_version"}
            if write:
                if parsed.query:
                    raise ValueError("dispatch query is forbidden")
                value = self._read_json()
                if (set(value) != common | {"schema", "effect_accepted"}
                        or value.get("schema") != "qikvrt-ruleset-authority-rest/v1"
                        or value.get("effect_accepted") is not True):
                    raise ValueError("exact scoped Ruleset acceptance required")
            else:
                query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                if set(query) not in (common, common | {"run_id"}) or any(len(v) != 1 for v in query.values()):
                    raise ValueError("exact single-valued readback parameters required")
                value = {key: values[0] for key, values in query.items()}
                if "run_id" in value and not re.fullmatch(r"[1-9][0-9]{0,31}", value["run_id"]):
                    raise ValueError("positive original run ID required")
            if (not isinstance(value["request_id"], str)
                    or not authority_client.SAFE_ID.fullmatch(value["request_id"])
                    or not isinstance(value["expected_main_sha"], str)
                    or not authority_client.SHA1_HEX.fullmatch(value["expected_main_sha"])
                    or not isinstance(value["writer_version"], str)
                    or value["writer_version"] not in authority_client.RULESET_WRITER_VERSIONS):
                raise ValueError("exact request, Main and reviewed writer bindings required")
            from tools.qikvrt_authority_credentials import credential
            protected = {key: os.environ.get(key, "") for key in (
                "QIKVRT_RULESET_ADMIN_TOKEN", "QIKVRT_GITHUB_ADMIN_TOKEN",
                "QIKVRT_MESH_TOKEN", "QIKVRT_AUTHORITY_APP_TOKEN")}
            token, reference, _presence = credential(protected)
            if (not token or len(token) > 4096
                    or any(ord(c) < 33 or ord(c) > 126 for c in token)
                    or hmac.compare_digest(token, os.environ.get("QIKVRT_API_TOKEN", ""))):
                self._send_json(503, {"status": "BLOCK", "reason": "Protected Authority credential binding unavailable"})
                return
            state = Path(os.environ.get("QIKVRT_API_CLIENT_STATE_DIR",
                str(Path(os.environ.get("QIKVRT_REPO_ROOT", os.getcwd())) / ".qikvrt/api-client")))
            args = SimpleNamespace(operation="ruleset_authority_dispatch" if write else "ruleset_authority_readback",
                owner="ingolf-lohmann", repo="qik-vrt", ref="main", base_url="https://api.github.com",
                artifact_id="qikvrt_artifact", expected_main_sha=value["expected_main_sha"],
                ruleset_writer_version=value["writer_version"], request_id=value["request_id"],
                ruleset_run_id=None if write else value.get("run_id"),
                state_dir=str(state / "ruleset-authority-server"), retry_evidence_file=None)
            receipt = None
            if not write and args.ruleset_run_id is None:
                run_id, receipt = authority_client.recorded_ruleset_run(args)
                args.ruleset_run_id = str(run_id) if run_id is not None else None
            code, receipt = authority_client.ruleset_authority_result(args, token) if receipt is None else (20, receipt)
            receipt["authority_credential_reference"] = reference
            self._send_json(200 if code == 0 else 202 if code == 20 else 409, {
                "schema": "qikvrt-ruleset-authority-rest/v1", "api_contract_version": API_CONTRACT_VERSION,
                "status": "CONTINUE" if code in (0, 20) else "BLOCK", "handler_result": receipt,
                "ordinary_release": False, "effect_ack_done": False})
        except FileNotFoundError:
            self._send_json(404, {"status": "BLOCK", "reason": "Original Ruleset attempt unavailable"})
        except (ValueError, TypeError, KeyError, UnicodeError):
            self._send_json(400, {"status": "BLOCK", "reason": "Invalid exact Ruleset REST request"})
        except Exception:
            self._send_json(503, {"status": "BLOCK", "reason": "Ruleset REST unavailable; read back before retry"})

    def _continuation_rest(self, *, write: bool) -> None:
        """Fixed Owner-bound REST facade; GraphQL remains the admitted fallback."""
        if os.environ.get("QIKVRT_CONTINUATION_ENABLED", "0") != "1":
            self._send_json(404, {"status": "BLOCK", "reason": "Continuation REST not admitted"})
            return
        if not self._rate_allowed():
            self._send_json(429, {"status": "BLOCK", "reason": "rate limit exceeded"})
            return
        if not self._authorized():
            self._send_json(401, {"status": "BLOCK", "reason": "unauthorized"})
            return
        try:
            parsed = urlparse(self.path)
            match = CONTINUATION_REST_RE.fullmatch(parsed.path)
            repository = "/".join(match.groups()) if match else ""
            if (repository != authority_client.RULESET_REPOSITORY
                    or os.environ.get("QIKVRT_ALLOWED_REPOSITORY") != repository
                    or os.environ.get("QIKVRT_API_PRINCIPAL") != "ingolf-lohmann"):
                self._send_json(403, {"status": "BLOCK", "reason": "Bound Authority Owner required"})
                return
            fields = {"request_id", "pull_request", "expected_main_sha", "expected_head", "expected_tree", "ci_run_id"}
            if parsed.params or parsed.fragment or len(parsed.query) > 4096:
                raise ValueError("bounded exact REST path required")
            if write:
                value = self._read_json()
                if (parsed.query or set(value) != fields | {"schema", "effect_accepted"}
                        or value.get("schema") != "qikvrt-continuation-rest/v1"
                        or value.get("effect_accepted") is not True):
                    raise ValueError("exact readiness acceptance required")
            else:
                query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                if set(query) != fields or any(len(v) != 1 for v in query.values()):
                    raise ValueError("exact single-valued readback parameters required")
                value = {k: v[0] for k, v in query.items()}
            if (not isinstance(value["request_id"], str)
                    or not authority_client.SAFE_ID.fullmatch(value["request_id"])
                    or any(not isinstance(value[k], str) or not authority_client.SHA1_HEX.fullmatch(value[k])
                           for k in ("expected_main_sha", "expected_head", "expected_tree"))
                    or any(isinstance(value[k], bool) or not re.fullmatch(r"[1-9][0-9]{0,15}", str(value[k]))
                           for k in ("pull_request", "ci_run_id"))):
                raise ValueError("exact source and original run required")
            from tools.qikvrt_authority_credentials import credential
            protected = {k: os.environ.get(k, "") for k in (
                "QIKVRT_RULESET_ADMIN_TOKEN", "QIKVRT_GITHUB_ADMIN_TOKEN",
                "QIKVRT_MESH_TOKEN", "QIKVRT_AUTHORITY_APP_TOKEN")}
            token, reference, _presence = credential(protected)
            if (not token or len(token) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in token)
                    or hmac.compare_digest(token, os.environ.get("QIKVRT_API_TOKEN", ""))):
                self._send_json(503, {"status": "BLOCK", "reason": "Protected Authority credential binding unavailable"})
                return
            state = Path(os.environ.get("QIKVRT_API_CLIENT_STATE_DIR",
                str(Path(os.environ.get("QIKVRT_REPO_ROOT", os.getcwd())) / ".qikvrt/api-client")))
            args = SimpleNamespace(**{k: value[k] for k in fields}, owner="ingolf-lohmann", repo="qik-vrt",
                ref="main", base_url="https://api.github.com", artifact_id="pr-ready",
                operation="continuation_ready", state_dir=str(state / "continuation-server"), retry_evidence_file=None)
            args.pull_request, args.ci_run_id = int(args.pull_request), int(args.ci_run_id)
            result = authority_client.continuation_result(args, token, write=write)
            result["authority_credential_reference"] = reference
            self._send_json(200 if result["ready_verified"] or not write else 202,
                            {"status": "CONTINUE", "handler_result": result,
                             "effect_ack_done": False, "ordinary_release": False})
        except (ValueError, TypeError, KeyError, UnicodeError):
            self._send_json(409, {"status": "BLOCK", "reason": "Continuation request or exact evidence rejected"})
        except Exception:
            self._send_json(503, {"status": "BLOCK", "reason": "Continuation unavailable; read back before retry"})

    def _static_rest(self, *, write: bool) -> None:
        """Expose the original S1 static controller; never accept caller paths or keys."""
        if os.environ.get("QIKVRT_STATIC_DELIVERY_ENABLED", "0") != "1":
            self._send_json(404, {"status": "BLOCK", "reason": "Static REST not admitted"})
            return
        if not self._rate_allowed():
            self._send_json(429, {"status": "BLOCK", "reason": "rate limit exceeded"})
            return
        if any(len(self.headers.get_all(h, [])) > 1 for h in ("Authorization", "Host", "Content-Type")):
            self._send_json(400, {"status": "BLOCK", "reason": "duplicate security header"})
            return
        if not self._authorized():
            self._send_json(401, {"status": "BLOCK", "reason": "unauthorized"})
            return
        try:
            parsed = urlparse(self.path)
            match = STATIC_REST_RE.fullmatch(parsed.path)
            repository = "/".join(match.groups()) if match else ""
            from tools.qikvrt_required_review_gate import resolve_required_code_owner
            if (repository != "ingolf-lohmann/qik-vrt"
                    or os.environ.get("QIKVRT_ALLOWED_REPOSITORY") != repository
                    or os.environ.get("QIKVRT_API_PRINCIPAL", "").strip() != resolve_required_code_owner(repository)):
                self._send_json(403, {"status": "BLOCK", "reason": "Bound Authority Owner required"})
                return
            if parsed.params or parsed.fragment or len(parsed.query) > 2048:
                raise ValueError()
            if static_implementation_binding() != STATIC_BOOT_BINDING:
                self._send_json(503, {"status": "BLOCK", "reason": "Static implementation changed; restart reviewed source"})
                return
            common = {"schema", "mode", "request_id", "expected_implementation_sha256",
                      "binding_sha256", "static_file_sha256"}
            if write:
                if parsed.query:
                    raise ValueError()
                value = self._read_json()
                if (set(value) != common | {"expected_static_sha256", "effect_accepted"}
                        or value.get("mode") != "upload" or value.get("effect_accepted") is not True):
                    raise ValueError()
                prior = value["expected_static_sha256"]
                if prior != "ABSENT" and (not isinstance(prior, str) or not re.fullmatch(r"[0-9a-f]{64}", prior)):
                    raise ValueError()
            else:
                query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
                if set(query) != common or any(len(v) != 1 for v in query.values()):
                    raise ValueError()
                value = {k: v[0] for k, v in query.items()}
                if value["mode"] not in {"readback", "reconcile", "public-readback"}:
                    raise ValueError()
            if (value.get("schema") != STATIC_REST_SCHEMA
                    or not isinstance(value["request_id"], str)
                    or not authority_client.SAFE_ID.fullmatch(value["request_id"])
                    or any(not isinstance(value[k], str) or not re.fullmatch(r"[0-9a-f]{64}", value[k])
                           for k in ("expected_implementation_sha256", "binding_sha256", "static_file_sha256"))):
                raise ValueError()
            if value["expected_implementation_sha256"] != STATIC_BOOT_BINDING:
                self._send_json(409, {"status": "BLOCK", "reason": "Static implementation pin mismatch"})
                return
            # Server-side protected configuration only. Never serialize its paths, host or private backups.
            binding_pin = os.environ.get("QIKVRT_STATIC_BINDING_SHA256", "")
            page_pin = os.environ.get("QIKVRT_STATIC_FILE_SHA256", "")
            if (binding_pin != value["binding_sha256"] or page_pin != value["static_file_sha256"]):
                self._send_json(409, {"status": "BLOCK", "reason": "Static target/source pin mismatch"})
                return
            from tools import qikvrt_self_host_provider as provider
            args = SimpleNamespace(operation="host-static-" + value["mode"],
                production_binding=Path(os.environ["QIKVRT_STATIC_BINDING_FILE"]),
                binding_sha256=binding_pin, static_file_sha256=page_pin,
                static_file=Path(os.environ["QIKVRT_STATIC_FILE"]),
                provider_receipts=Path(os.environ["QIKVRT_STATIC_RECEIPTS_DIR"]),
                host_operation_id=value["request_id"],
                expected_static_sha256=value.get("expected_static_sha256"))
            result = provider.static_execute(args)
            ok = result.get("state") in {"FILE_BYTES_VERIFIED", "PUBLIC_STATIC_BYTES_VERIFIED"}
            if value["mode"] == "readback":
                ok = True  # Original controller validated the actual SSH read, including ABSENT.
            self._send_json(200 if ok else 409, {
                "schema": STATIC_REST_SCHEMA, "mode": value["mode"], "request_id": value["request_id"],
                "implementation_sha256": STATIC_BOOT_BINDING, "binding_sha256": binding_pin,
                "static_file_sha256": page_pin, "status": "VERIFIED" if ok else "BLOCK",
                "handler_result": result, "effect_ack_done": False})
        except (ValueError, TypeError, UnicodeError):
            self._send_json(409 if write else 400, {"status": "BLOCK", "reason": "Static request refused; use original request readback before retry"})
        except Exception:
            self._send_json(503, {"status": "BLOCK", "reason": "Static result unavailable; use original request readback before retry"})

    def _mcp_guard(self) -> bool:
        if not _mcp_configuration_valid():
            self._send_json(503, {"status": "BLOCK", "reason": "invalid service configuration"})
            return False
        for header in ("Host", "Origin", "Authorization", "Accept", "Content-Type",
                       "MCP-Protocol-Version", "Mcp-Method", "Mcp-Name"):
            if len(self.headers.get_all(header, [])) > 1:
                self._send_json(400, {"status": "BLOCK", "reason": "duplicate security or routing header"})
                return False
        hosts = set(os.environ.get("QIKVRT_MCP_HOSTS", "").split())
        if not hosts and self.server.server_address[0] == "127.0.0.1":
            hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if self.headers.get("Host", "") not in hosts:
            self._send_json(403, {"status": "BLOCK", "reason": "Host outside the configured scope"})
            return False
        origins = set(os.environ.get("QIKVRT_MCP_ORIGINS", "").split())
        origins |= set(os.environ.get("QIKVRT_MCP_ALLOWED_ORIGINS", "").split())
        if self.server.server_address[0] == "127.0.0.1":
            origins |= {f"http://{host}" for host in hosts}
        if "Origin" in self.headers and self.headers["Origin"] not in origins:
            self._send_json(403, {"status": "BLOCK", "reason": "Origin outside the configured scope"})
            return False
        if not self._rate_allowed():
            self._send_json(429, {"status": "BLOCK", "reason": "rate limit exceeded"})
            return False
        self._mcp_read_config = None
        self._mcp_data_identity = False
        # Credential domains never inherit each other's tools or scopes.
        supplied = self.headers.get("Authorization", "").encode("utf-8")
        try:
            config = read_mcp.configuration()
            evidence_identity = hmac.compare_digest(supplied, ("Bearer " + config["token"]).encode("utf-8"))
        except (ValueError, TypeError, UnicodeError):
            config, evidence_identity = None, False
        # A present read key may never alias the data or attestation key,
        # including alternate encodings of the same secret material.
        read_key = os.environ.get("QIKVRT_MCP_TOKEN", "")
        if read_key:
            try:
                read_mcp.separate_read_credential()
            except (ValueError, TypeError, UnicodeError):
                self._send_json(401, {"status": "BLOCK", "reason": "invalid read credential"})
                return False
        if evidence_identity:
            self._mcp_read_config = config
        elif self._authorized():
            if not _security_configuration_valid():
                self._send_json(503, {"status": "BLOCK", "reason": "invalid service configuration"})
                return False
            self._mcp_data_identity = True
        else:
            self._send_json(401, {"status": "BLOCK", "reason": "unauthorized"})
            return False
        return True

    def _mcp_cfg(self, arguments: dict, *, write: bool) -> HandlerConfig:
        common = {"repository", "artifact_id", "request_id", "expected_sha256",
                  "api_contract_version", "expected_implementation_sha256"}
        required = common | ({"payload_b64", "effect_accepted"} if write else set())
        if not self._mcp_data_identity and (write or not self._mcp_readback_permitted()):
            raise ValueError("data credential required")
        if not isinstance(arguments, dict) or set(arguments) != required:
            raise ValueError("exact tool argument fields are required")
        if any(not isinstance(arguments[key], str) for key in required - {"effect_accepted"}):
            raise ValueError("tool string arguments are required")
        if arguments["api_contract_version"] != API_CONTRACT_VERSION:
            raise ValueError("REST contract version mismatch")
        binding = mcp_implementation_binding()
        if binding != MCP_BOOT_BINDING or arguments["expected_implementation_sha256"] != binding["sha256"]:
            raise ValueError("implementation source binding mismatch")
        if arguments["repository"] != os.environ.get("QIKVRT_ALLOWED_REPOSITORY"):
            raise ValueError("repository outside the credential scope")
        safe_id(arguments["artifact_id"])
        safe_id(arguments["request_id"], field="request_id")
        require_sha(arguments["expected_sha256"])
        if write:
            if arguments["effect_accepted"] is not True:
                raise ValueError("explicit scoped effect acceptance is required")
            encoded = arguments["payload_b64"]
            if len(encoded) > 4 * ((MCP_MAX_PAYLOAD_BYTES + 2) // 3):
                raise ValueError("MCP payload exceeds 256 KiB")
            payload = base64.b64decode(encoded, validate=True)
            if (len(payload) > MCP_MAX_PAYLOAD_BYTES
                    or base64.b64encode(payload).decode("ascii") != encoded
                    or hashlib.sha256(payload).hexdigest() != arguments["expected_sha256"]):
                raise ValueError("MCP payload byte binding mismatch")
        return HandlerConfig(
            root=Path(os.environ.get("QIKVRT_REPO_ROOT", os.getcwd())),
            operation="ingest" if write else "verify",
            artifact_id=arguments["artifact_id"], payload_b64=arguments.get("payload_b64", ""),
            expected_sha256=arguments["expected_sha256"], dry_run=not write,
            repository=arguments["repository"], run_id="mcp-rest-shim",
            request_id=arguments["request_id"], effect_accepted=write,
            responsibility_owner=(self._mcp_read_config["principal"] if self._mcp_read_config
                                  else os.environ["QIKVRT_API_PRINCIPAL"].strip()), origin_authenticated=True,
            trusted_attestation_secret=os.environ.get("QIKVRT_REMOTE_ATTESTATION_SECRET", ""),
            trusted_attestation_signer=os.environ.get("QIKVRT_TRUSTED_ATTESTATION_SIGNER", "").strip(),
        )

    def _mcp_readback_permitted(self) -> bool:
        return ("artifact:read" in self._mcp_read_config["scopes"] if self._mcp_read_config
                else self._mcp_data_identity and "readback" in _mcp_scopes())

    def _artifact_readback(self) -> None:
        if not self._mcp_guard():
            return
        if not self._mcp_readback_permitted():
            self._send_json(403, {"status": "BLOCK", "reason": "readback permission required"})
            return
        try:
            parsed = urlparse(self.path)
            match = READBACK_RE.fullmatch(parsed.path)
            query = parse_qs(parsed.query, strict_parsing=True)
            if (set(query) != {"request_id", "expected_sha256", "api_contract_version", "expected_implementation_sha256"}
                    or parsed.params or parsed.fragment or any(len(values) != 1 for values in query.values())):
                raise ValueError("invalid readback locator")
            arguments = {key: values[0] for key, values in query.items()}
            arguments.update({"repository": f"{match.group(1)}/{match.group(2)}", "artifact_id": match.group(3)})
            cfg = self._mcp_cfg(arguments, write=False)
            payload, proof = read_ingested_artifact(cfg, max_bytes=MCP_MAX_PAYLOAD_BYTES)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-QIKVRT-Readback-SHA256", proof["sha256"])
            self.end_headers()
            self.wfile.write(payload)
        except Exception:
            self._send_json(409, {"status": "BLOCK", "reason": "readback binding or committed evidence unavailable"})

    def _mcp_post(self) -> None:
        if not self._mcp_guard():
            return
        identifier = None
        version = self.headers.get("MCP-Protocol-Version", "")
        supported_versions = read_mcp.VERSIONS if self._mcp_read_config else MCP_VERSIONS
        def error(status: int, code: int, message: str, data=None) -> None:
            body = {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}
            if data is not None:
                body["error"]["data"] = data
            self._send_json(status, body)
        def reply(result: dict) -> None:
            if version == "2026-07-28":
                result["resultType"] = "complete"
            self._send_json(200, {"jsonrpc": "2.0", "id": identifier, "result": result})
        try:
            accept = {item.split(";", 1)[0].strip() for item in self.headers.get("Accept", "").split(",")}
            if not {"application/json", "text/event-stream"} <= accept:
                error(406, -32600, "Accept must include JSON and event-stream")
                return
            body = self._read_json()
            if (body.get("jsonrpc") != "2.0" or set(body) - {"jsonrpc", "id", "method", "params"}
                    or not isinstance(body.get("method"), str) or not isinstance(body.get("params", {}), dict)):
                raise ValueError("invalid JSON-RPC request")
            identifier = body.get("id")
            if "id" in body and (type(identifier) not in (str, int) or isinstance(identifier, str) and not 0 < len(identifier) <= 128):
                raise ValueError("invalid JSON-RPC id")
            method = body["method"]
            params = body.get("params", {})
            if method == "initialize":
                version = params.get("protocolVersion", "")
                if (set(params) != {"protocolVersion", "capabilities", "clientInfo"}
                        or not isinstance(params["capabilities"], dict) or not isinstance(params["clientInfo"], dict)):
                    raise ValueError("invalid initialization")
                if self.headers.get("MCP-Protocol-Version") not in (None, version):
                    error(400, -32020, "HeaderMismatch")
                    return
            if version not in supported_versions:
                error(400, -32022, "Unsupported protocol version", {"supported": list(supported_versions)})
                return
            body_meta = params.get("_meta", {})
            if (isinstance(body_meta, dict) and "io.modelcontextprotocol/protocolVersion" in body_meta
                    and body_meta["io.modelcontextprotocol/protocolVersion"] != version):
                error(400, -32020, "HeaderMismatch")
                return
            if version == "2026-07-28":
                meta = params.get("_meta", {})
                info = meta.get("io.modelcontextprotocol/clientInfo", {}) if isinstance(meta, dict) else {}
                if (not isinstance(meta, dict) or meta.get("io.modelcontextprotocol/protocolVersion") != version
                        or self.headers.get("Mcp-Method") != method):
                    error(400, -32020, "HeaderMismatch")
                    return
                if (not isinstance(info, dict) or not all(isinstance(info.get(k), str) and 0 < len(info[k]) <= 256 for k in ("name", "version"))
                        or not isinstance(meta.get("io.modelcontextprotocol/clientCapabilities"), dict)):
                    raise ValueError("required per-request client metadata missing")
                if method == "tools/call":
                    name_header = self.headers.get("Mcp-Name", "")
                    if name_header.startswith("=?base64?") and name_header.endswith("?="):
                        name_header = base64.b64decode(name_header[9:-2], validate=True).decode("utf-8")
                    if name_header != params.get("name"):
                        error(400, -32020, "HeaderMismatch")
                        return
            if "id" not in body:
                if method == "notifications/initialized" and version != "2026-07-28" and not params:
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    return
                raise ValueError("effectful notifications are forbidden")
            server_info = {"name": "QIKVRT-REST-MCP", "version": "1.1.0"}
            if method == "initialize" and version != "2026-07-28":
                reply({"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": server_info,
                       "_meta": {"qikvrt/implementation": MCP_BOOT_BINDING}})
            elif method == "server/discover" and version == "2026-07-28" and set(params) == {"_meta"}:
                reply({"supportedVersions": list(supported_versions), "capabilities": {"tools": {}},
                       "_meta": {"io.modelcontextprotocol/serverInfo": server_info, "qikvrt/implementation": MCP_BOOT_BINDING},
                       "cacheScope": "private", "ttlMs": 0})
            elif method in {"tools/list", "ping"}:
                if set(params) - {"_meta"}:
                    raise ValueError("unexpected method parameters")
                evidence_tools = read_mcp.tools(self._mcp_read_config) if self._mcp_read_config else []
                data_tools = (_mcp_tools({"readback"}) if self._mcp_readback_permitted() else []) if self._mcp_read_config else _mcp_tools()
                reply({"tools": evidence_tools + data_tools}
                      if method == "tools/list" else {})
            elif method == "tools/call":
                if set(params) - {"name", "arguments", "_meta"} or not {"name", "arguments"} <= set(params):
                    raise ValueError("exact call parameters are required")
                name = params["name"]
                if not isinstance(name, str):
                    raise ValueError("tool name must be a string")
                if self._mcp_read_config and name != "qikvrt_readback":
                    if name in {"qikvrt_ingest", "qikvrt_readback"}:
                        error(403, -32001, "Data credential required")
                        return
                    if mcp_implementation_binding() != MCP_BOOT_BINDING:
                        raise ValueError("implementation source binding mismatch")
                    reply(read_mcp.call_tool(self._mcp_read_config, name, params["arguments"]))
                    return
                if name in read_mcp.SCOPES:
                    error(403, -32001, "Evidence read credential required")
                    return
                if name not in {"qikvrt_ingest", "qikvrt_readback"}:
                    error(200, -32602, "Unknown tool")
                    return
                scope = name.removeprefix("qikvrt_")
                if (scope == "readback" and not self._mcp_readback_permitted()
                        or scope == "ingest" and (not self._mcp_data_identity or scope not in _mcp_scopes())):
                    error(403, -32001, "Required permission unavailable")
                    return
                cfg = self._mcp_cfg(params["arguments"], write=scope == "ingest")
                if scope == "ingest":
                    result = run_handler(cfg)
                else:
                    payload, result = read_ingested_artifact(cfg, max_bytes=MCP_MAX_PAYLOAD_BYTES)
                    result["payload_b64"] = base64.b64encode(payload).decode("ascii")
                wrapped = {"api_contract_version": API_CONTRACT_VERSION,
                           "implementation": MCP_BOOT_BINDING, "handler_result": result,
                           "effect_state": EffectState.EFFECT_ACK_CONTINUE.value, "ordinary_release": False,
                           "claude_connector_execution_verified": False}
                is_error = not (result.get("readback_verified") or result.get("effect_state") == EffectState.EFFECT_ACK_DONE.value)
                reply({"content": [{"type": "text", "text": json.dumps(wrapped, ensure_ascii=False, sort_keys=True)}],
                       "structuredContent": wrapped, "isError": is_error})
            else:
                error(404 if version == "2026-07-28" else 200, -32601, "Method not found")
        except (ValueError, UnicodeError):
            error(400, -32602, "Invalid request or exact version/source/effect binding")
        except Exception:
            error(200, -32603, "Committed evidence unavailable; reobserve before any mutation")

    def do_GET(self):
        if PUBLICATION_REST_RE.fullmatch(urlparse(self.path).path):
            return self._production_environment_rest(write=False, publication=True)
        if STATIC_REST_RE.fullmatch(urlparse(self.path).path):
            return self._static_rest(write=False)
        if PRODUCTION_ENVIRONMENT_RE.fullmatch(urlparse(self.path).path):
            return self._production_environment_rest(write=False)
        if CONTINUATION_REST_RE.fullmatch(urlparse(self.path).path):
            self._continuation_rest(write=False)
            return
        if RULESET_REST_RE.fullmatch(urlparse(self.path).path):
            self._ruleset_rest(write=False)
            return
        if self.path == "/mcp" and os.environ.get("QIKVRT_MCP_ENABLED") == "1":
            if self._mcp_guard():
                self._send_json(405, {"status": "BLOCK", "reason": "MCP uses POST; no SSE stream"})
            return
        if READBACK_RE.match(urlparse(self.path).path) and os.environ.get("QIKVRT_MCP_ENABLED") == "1":
            self._artifact_readback()
            return
        if self.path == "/health":
            valid = _security_configuration_valid()
            attestation_configured = bool(
                os.environ.get("QIKVRT_REMOTE_ATTESTATION_SECRET", "")
                and os.environ.get("QIKVRT_TRUSTED_ATTESTATION_SIGNER", "").strip()
            )
            self._send_json(
                200 if valid else 503,
                {
                    "status": "ALIVE" if valid else "BLOCK",
                    "service": "QIKVRT GitHub-Compatible REST API Shim",
                    "tcpip": True,
                    "github_compatible_dispatch": True,
                    "configuration_valid": valid,
                    "authentication_configured": _api_credential_valid(),
                    "remote_attestation_configured": attestation_configured,
                },
            )
            return
        self._send_json(404, {"status": "BLOCK", "reason": "not found"})

    def do_DELETE(self):
        if self.path == "/mcp" and read_mcp.enabled():
            if self._mcp_guard():
                self._send_json(405, {"status": "BLOCK", "reason": "no protocol sessions"})
            return
        self._send_json(404, {"status": "BLOCK", "reason": "not found"})

    def do_POST(self):
        if PUBLICATION_REST_RE.fullmatch(urlparse(self.path).path):
            return self._production_environment_rest(write=True, publication=True)
        if STATIC_REST_RE.fullmatch(urlparse(self.path).path):
            return self._static_rest(write=True)
        if PRODUCTION_ENVIRONMENT_RE.fullmatch(urlparse(self.path).path):
            return self._production_environment_rest(write=True)
        if CONTINUATION_REST_RE.fullmatch(urlparse(self.path).path):
            self._continuation_rest(write=True)
            return
        if RULESET_REST_RE.fullmatch(urlparse(self.path).path):
            self._ruleset_rest(write=True)
            return
        if self.path == "/mcp":
            if read_mcp.enabled():
                self._mcp_post()
            else:
                self._send_json(404, {"status": "BLOCK", "reason": "MCP disabled"})
            return
        if not self._rate_allowed():
            self._send_json(429, {"status": "BLOCK", "reason": "rate limit exceeded"})
            return
        if not self._authorized():
            self._send_json(401, {"status": "BLOCK", "reason": "unauthorized"})
            return
        parsed = urlparse(self.path)
        if parsed.query or parsed.params or parsed.fragment:
            self._send_json(404, {"status": "BLOCK", "reason": "unknown endpoint"})
            return
        m = DISPATCH_RE.match(parsed.path)
        mr = REPO_DISPATCH_RE.match(parsed.path)
        ma = AUTHORITY_EFFECT_RE.match(parsed.path)
        if ma:
            try:
                body = self._read_json()
                recovery.exact(body, {"writer_capability", "permit", "operation"}, "provider request")
                repository = f"{ma.group(1)}/{ma.group(2)}"
                if repository != os.environ.get("QIKVRT_ALLOWED_REPOSITORY", ""):
                    raise TransitionError("repository outside authenticated shim scope")
                path = os.environ.get("QIKVRT_AUTHORITY_CONTROL_PLANE", "")
                if not path or not Path(path).is_absolute():
                    raise TransitionError("existing absolute private control-plane path required")
                adapter = GitHubAuthorityProvider(AuthorityControlPlane(Path(path)), repository)
                result = adapter.execute(body["writer_capability"], body["permit"], body["operation"])
                self._send_json(200, {"status": "HOLD" if result.get("state", "").startswith("HOLD") else "CONTINUE", "provider_result": result})
            except (ValueError, TypeError, OSError, RuntimeError):
                # Capabilities and provider error bodies must never be echoed.
                self._send_json(409, {"status": "BLOCK", "effect_ack_done": False})
            return
        if not (m or mr):
            self._send_json(404, {"status": "BLOCK", "reason": "unknown endpoint"})
            return
        try:
            body = self._read_json()
            if m:
                unknown = set(body) - {"ref", "inputs", "return_run_details"}
                if unknown:
                    raise ValueError(f"unknown workflow dispatch fields: {sorted(unknown)}")
                if "return_run_details" in body and type(body["return_run_details"]) is not bool:
                    raise ValueError("return_run_details must be boolean")
                owner, repo = m.group(1), m.group(2)
                ref = body.get("ref")
                if not isinstance(ref, str) or not ref.strip() or len(ref) > 255:
                    raise ValueError("workflow dispatch ref is required")
                inputs = body.get("inputs", {})
            else:
                unknown = set(body) - {"event_type", "client_payload"}
                if unknown:
                    raise ValueError(f"unknown repository dispatch fields: {sorted(unknown)}")
                owner, repo = mr.group(1), mr.group(2)
                if body.get("event_type") != "qikvrt_mesh_api":
                    raise ValueError("unsupported repository_dispatch event_type")
                inputs = body.get("client_payload", {}) if isinstance(body.get("client_payload", {}), dict) else {}
            if not isinstance(inputs, dict):
                raise ValueError("dispatch inputs must be an object")
            required_inputs = {
                "operation", "artifact_id", "dry_run", "request_id", "effect_accepted",
            }
            missing_inputs = required_inputs - set(inputs)
            if missing_inputs:
                raise ValueError(f"missing dispatch inputs: {sorted(missing_inputs)}")
            allowed_inputs = {
                "operation", "artifact_id", "payload_b64", "expected_sha256",
                "dry_run", "request_id", "effect_accepted",
                "responsibility_owner", "state_run_id", "remote_evidence_b64",
            }
            unknown_inputs = set(inputs) - allowed_inputs
            if unknown_inputs:
                raise ValueError(f"unknown dispatch inputs: {sorted(unknown_inputs)}")
            request_id = str(inputs.get("request_id", "") or self.headers.get("X-QIKVRT-Request-ID", "")).strip()
            if not request_id:
                raise ValueError("request_id is required")
            requested_repository = f"{owner}/{repo}"
            allowed_repository = os.environ.get("QIKVRT_ALLOWED_REPOSITORY", "")
            if not hmac.compare_digest(requested_repository, allowed_repository):
                raise ValueError("repository is outside this credential scope")
            principal = os.environ.get("QIKVRT_API_PRINCIPAL", "").strip()
            supplied_owner = str(inputs.get("responsibility_owner", "")).strip()
            if supplied_owner and supplied_owner != principal:
                raise ValueError("responsibility_owner must match the authenticated principal")
            cfg = HandlerConfig(
                root=Path(os.environ.get("QIKVRT_REPO_ROOT", os.getcwd())),
                operation=str(inputs.get("operation", "")),
                artifact_id=str(inputs.get("artifact_id", "")),
                payload_b64=str(inputs.get("payload_b64", "")),
                expected_sha256=str(inputs.get("expected_sha256", "")),
                dry_run=self._boolean(inputs.get("dry_run", "true"), field="dry_run"),
                repository=requested_repository,
                run_id="local-tcpip-shim",
                request_id=request_id,
                effect_accepted=self._boolean(inputs.get("effect_accepted", "false"), field="effect_accepted"),
                responsibility_owner=principal,
                origin_authenticated=True,
                remote_evidence_b64=str(inputs.get("remote_evidence_b64", "")),
                trusted_attestation_secret=os.environ.get("QIKVRT_REMOTE_ATTESTATION_SECRET", ""),
                trusted_attestation_signer=os.environ.get("QIKVRT_TRUSTED_ATTESTATION_SIGNER", "").strip(),
            )
            result = run_handler(cfg)
            effect_state = result.get("effect_state")
            status = {
                EffectState.EFFECT_ACK_DONE.value: 202,
                EffectState.EFFECT_ACK_CONTINUE.value: 202,
                EffectState.EFFECT_NACK.value: 422,
                EffectState.EFFECT_ACK_ISOLATE.value: 423,
                EffectState.EFFECT_ACK_BLOCK.value: 409,
            }.get(effect_state, 500)
            response_status = {
                EffectState.EFFECT_ACK_DONE.value: "ACCEPTED",
                EffectState.EFFECT_ACK_CONTINUE.value: "CONTINUE",
                EffectState.EFFECT_NACK.value: "NACK",
                EffectState.EFFECT_ACK_ISOLATE.value: "ISOLATE",
                EffectState.EFFECT_ACK_BLOCK.value: "BLOCK",
            }.get(effect_state, "INTERNAL_ERROR")
            self._send_json(status, {"status": response_status, "handler_result": result})
        except (ValueError, UnicodeError) as exc:
            self._send_json(400, {"status": "BLOCK", "reason": str(exc)})
        except Exception as exc:
            if os.environ.get("QIKVRT_API_LOG", "0") == "1":
                print(f"QIK-VRT adapter internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
            self._send_json(500, {"status": "BLOCK", "reason": "internal adapter error"})

    def log_message(self, fmt, *args):
        if os.environ.get("QIKVRT_API_LOG", "0") == "1":
            super().log_message(fmt, *args)

def authority_sso_handler(stack, host, port):
    """Attach the original OS-store/OIDC lifecycle to this same listener.

    The existing Personal profile and writer fence are reused. No model key,
    browser cookie import, provider password or new OAuth client is needed.
    """
    flags = [os.environ.get(name, "0") for name in
             ("QIKVRT_PRODUCTION_ENVIRONMENT_ENABLED", "QIKVRT_PUBLICATION_REST_ENABLED")]
    if flags == ["0", "0"]:
        return QikvrtGitHubApiShim, None
    if any(flag not in {"0", "1"} for flag in flags) or host != "127.0.0.1":
        raise ValueError("EXACT_NATIVE_SSO_LOOPBACK_REQUIRED")
    from qikvrt_personal_auth import OSSecretStore, PersonalAuth, load_config
    from qikvrt_personal_assistant import personal_handler
    state_dir = os.environ.get("QIKVRT_SSO_STATE_DIR", "")
    config_path = os.environ.get("QIKVRT_SSO_AUTH_CONFIG", "")
    profile = os.environ.get("QIKVRT_SSO_PROFILE", "openai")
    if not state_dir or not config_path or profile not in {"openai", "gemini"}:
        raise ValueError("ORIGINAL_REGISTERED_SSO_PROFILE_REQUIRED")
    config = load_config(config_path, f"http://127.0.0.1:{port}")
    store = OSSecretStore(state_dir, profile)
    stack.enter_context(store.provision_lock(state_dir))
    auth = PersonalAuth(store, config)
    # Optional provider consent uses the existing locked SSO session.
    # No GitHub credential is ever used as a Zenodo credential.
    grant = None
    grant_path = os.environ.get("QIKVRT_ZENODO_GRANT_CONFIG")
    if grant_path:
        from qikvrt_delegated_grant import ZENODO_PROFILE, DelegatedGrant, load_config as load_grant
        grant_config = load_grant(Path(grant_path), f"http://127.0.0.1:{port}")
        grant = DelegatedGrant(OSSecretStore(state_dir, ZENODO_PROFILE), grant_config)
    runtime = SimpleNamespace(personal_auth=auth, lock=auth.lock, native_terminal=None,
                              auth_receipt=None, zenodo_grant=grant)
    return personal_handler(QikvrtGitHubApiShim, runtime, auth_only=True), runtime


def main() -> int:
    host = os.environ.get("QIKVRT_API_HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("QIKVRT_API_PORT", "8766"))
    except ValueError:
        print("BLOCK QIKVRT_API_PORT must be an integer", file=sys.stderr)
        return 2
    if not 1 <= port <= 65535:
        print("BLOCK QIKVRT_API_PORT must be between 1 and 65535", file=sys.stderr)
        return 2
    try:
        decode_secret_material(
            os.environ.get("QIKVRT_API_TOKEN", ""),
            field="QIKVRT_API_TOKEN",
        )
    except ValueError as exc:
        print(f"BLOCK {exc}", file=sys.stderr)
        return 2
    allowed_repository = os.environ.get("QIKVRT_ALLOWED_REPOSITORY", "")
    principal = os.environ.get("QIKVRT_API_PRINCIPAL", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", allowed_repository):
        print("BLOCK QIKVRT_ALLOWED_REPOSITORY must be an exact owner/repo scope", file=sys.stderr)
        return 2
    if not principal or len(principal) > 256:
        print("BLOCK QIKVRT_API_PRINCIPAL must identify the authenticated responsibility owner", file=sys.stderr)
        return 2
    expiry = _parse_expiry(os.environ.get("QIKVRT_API_TOKEN_EXPIRES_UTC", ""))
    if expiry is None or expiry <= datetime.now(timezone.utc):
        print("BLOCK QIKVRT_API_TOKEN_EXPIRES_UTC must be a future timezone-aware timestamp", file=sys.stderr)
        return 2
    if not _attestation_configuration_valid():
        print(
            "BLOCK remote attestation requires a signer plus a canonical b64url secret decoding to 32--128 bytes",
            file=sys.stderr,
        )
        return 2
    try:
        socket_timeout = float(os.environ.get("QIKVRT_SOCKET_TIMEOUT_SECONDS", "10"))
        rate_limit = int(os.environ.get("QIKVRT_RATE_LIMIT_PER_MINUTE", "120"))
    except ValueError:
        print("BLOCK socket timeout and rate limit must be numeric", file=sys.stderr)
        return 2
    if not 0.1 <= socket_timeout <= 120:
        print("BLOCK QIKVRT_SOCKET_TIMEOUT_SECONDS must be between 0.1 and 120", file=sys.stderr)
        return 2
    if not 1 <= rate_limit <= 100_000:
        print("BLOCK QIKVRT_RATE_LIMIT_PER_MINUTE must be between 1 and 100000", file=sys.stderr)
        return 2
    if not _mcp_configuration_valid():
        print("BLOCK invalid MCP enable flag or scope allowlist", file=sys.stderr)
        return 2
    if host != "127.0.0.1" and os.environ.get("QIKVRT_ALLOW_NON_LOOPBACK") != "1":
        print("BLOCK non-loopback requires QIKVRT_ALLOW_NON_LOOPBACK=1", file=sys.stderr)
        return 2
    stack = ExitStack()
    try:
        handler, authority_sso = authority_sso_handler(stack, host, port)
    except Exception:
        stack.close()
        print("BLOCK original SSO profile/store/writer unavailable", file=sys.stderr)
        return 2
    try:
        server = ThreadingHTTPServer((host, port), handler)
        server.authority_sso = authority_sso
    except Exception as exc:
        stack.close()
        reason = {errno.EADDRINUSE: "NATIVE_LISTENER_ADDRESS_IN_USE",
                  errno.EACCES: "NATIVE_LISTENER_PERMISSION_DENIED",
                  errno.EPERM: "NATIVE_LISTENER_PERMISSION_DENIED"}.get(
                      exc.errno if isinstance(exc, OSError) else None, "NATIVE_LISTENER_UNAVAILABLE")
        print("BLOCK " + reason, file=sys.stderr)
        return 2
    if host != "127.0.0.1":
        cert_file = os.environ.get("QIKVRT_TLS_CERT_FILE", "")
        key_file = os.environ.get("QIKVRT_TLS_KEY_FILE", "")
        if not cert_file or not key_file:
            print("BLOCK non-loopback service requires QIKVRT_TLS_CERT_FILE and QIKVRT_TLS_KEY_FILE", file=sys.stderr)
            server.server_close()
            stack.close()
            return 2
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(certfile=cert_file, keyfile=key_file)
            server.socket = context.wrap_socket(server.socket, server_side=True)
        except Exception:
            server.server_close()
            stack.close()
            print("BLOCK NATIVE_TLS_CONFIGURATION_UNAVAILABLE", file=sys.stderr)
            return 2
    print(json.dumps({"status": "PASS", "listening": f"{host}:{port}"}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        stack.close()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
