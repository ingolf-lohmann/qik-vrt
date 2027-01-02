#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: OpenAI Codex.
"""OCI extension of the existing S1 launcher; no scheduler or Mesh controller.

Local Docker is used only for build witnesses. Production control uses the
existing host's mutually authenticated HTTPS Docker Engine REST API. There are
no DNS, registrar, credential-store, purchase or destructive cutover operations.
"""
from __future__ import annotations

import hashlib
import datetime as dt
import gzip
import base64
import http.client
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import ssl
import stat
import subprocess
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
import io
import ipaddress

REPOSITORY = "ingolf-lohmann/qik-vrt"
IMAGE = "ghcr.io/ingolf-lohmann/qik-vrt-s1"
ORIGIN = "https://raumzeitterminal.de"
ENVIRONMENT = "qikvrt-production"
ARTIFACT_PART_BYTES = 256 * 1024 * 1024
ARTIFACT_MAX_BYTES = 4 * ARTIFACT_PART_BYTES


def _artifact_pin(value):
    require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value),
            "EXACT_ARTIFACT_SHA256_REQUIRED")
    return value


def _artifact_open(path):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid(),
                "OWNER_REGULAR_ARTIFACT_REQUIRED")
        return os.fdopen(descriptor, "rb"), info
    except BaseException:
        os.close(descriptor)
        raise


def _artifact_sync(directory):
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def artifact_split(archive, output, expected_sha256, *, part_bytes=ARTIFACT_PART_BYTES):
    """Transport the original pinned bytes below the connector's ZIP limit.

    This never imports, executes, signs or admits the image. PARTS.json is the
    completion marker; a failed export removes only its new output directory.
    """
    expected_sha256 = _artifact_pin(expected_sha256)
    require(type(part_bytes) is int and 1 <= part_bytes <= ARTIFACT_PART_BYTES,
            "BOUNDED_ARTIFACT_PART_SIZE_REQUIRED")
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink(), "CREATE_ONLY_ARTIFACT_PARTS_REQUIRED")
    source, before = _artifact_open(archive)
    created = False
    try:
        with source:
            require(0 < before.st_size <= ARTIFACT_MAX_BYTES, "BOUNDED_ARTIFACT_ARCHIVE_REQUIRED")
            require((before.st_size + part_bytes - 1) // part_bytes <= 4,
                    "AT_MOST_FOUR_ARTIFACT_PARTS_REQUIRED")
            output.mkdir(mode=0o700)
            created = True
            total = hashlib.sha256()
            parts = []
            remaining = before.st_size
            while remaining:
                size = min(part_bytes, remaining)
                name = "artifact.part-%03d" % len(parts)
                part_hash = hashlib.sha256()
                with (output / name).open("xb") as destination:
                    outstanding = size
                    while outstanding:
                        raw = source.read(min(1024 * 1024, outstanding))
                        require(bool(raw), "ARTIFACT_CHANGED_DURING_SPLIT")
                        total.update(raw); part_hash.update(raw)
                        destination.write(raw); outstanding -= len(raw)
                    destination.flush(); os.fsync(destination.fileno())
                (output / name).chmod(0o600)
                parts.append({"index": len(parts), "name": name, "bytes": size,
                              "sha256": part_hash.hexdigest()})
                remaining -= size
            after = os.fstat(source.fileno())
            require(not source.read(1) and (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                    (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "ARTIFACT_CHANGED_DURING_SPLIT")
            require(total.hexdigest() == expected_sha256, "ORIGINAL_ARTIFACT_SHA256_MISMATCH")
        manifest = {"schema": "qikvrt-container-artifact-parts/v1", "archive_bytes": before.st_size,
                    "archive_sha256": expected_sha256, "part_bytes": part_bytes, "parts": parts}
        raw = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
        with (output / "PARTS.json").open("xb") as destination:
            destination.write(raw); destination.flush(); os.fsync(destination.fileno())
        (output / "PARTS.json").chmod(0o600)
        _artifact_sync(output)
        _artifact_sync(output.parent)
        return {"state": "ORIGINAL_ARTIFACT_SPLIT_VERIFIED", "archive_bytes": before.st_size,
                "archive_sha256": expected_sha256, "parts_manifest_sha256": sha(raw),
                "part_count": len(parts), "part_bytes": part_bytes,
                "image_imported": False, "extension_activation_verified": False,
                "public_production_verified": False}
    except BaseException:
        if created:
            shutil.rmtree(output)
        raise


def artifact_join(parts_directory, output, manifest_sha256, archive_sha256):
    """Independently re-read every part; publish one create-only exact archive."""
    manifest_sha256, archive_sha256 = _artifact_pin(manifest_sha256), _artifact_pin(archive_sha256)
    directory = Path(parts_directory).absolute()
    require(not directory.is_symlink() and directory.is_dir(), "REGULAR_ARTIFACT_PART_DIRECTORY_REQUIRED")
    source, _ = _artifact_open(directory / "PARTS.json")
    with source:
        raw = source.read(32769)
    require(len(raw) <= 32768 and sha(raw) == manifest_sha256, "ARTIFACT_PART_MANIFEST_MISMATCH")
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "DUPLICATE_ARTIFACT_MANIFEST_MEMBER")
            result[key] = value
        return result
    manifest = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(manifest, dict) and set(manifest) ==
            {"schema", "archive_bytes", "archive_sha256", "part_bytes", "parts"} and
            manifest["schema"] == "qikvrt-container-artifact-parts/v1", "EXACT_ARTIFACT_PART_MANIFEST_REQUIRED")
    size, part_bytes, parts = manifest["archive_bytes"], manifest["part_bytes"], manifest["parts"]
    require(type(size) is int and 0 < size <= ARTIFACT_MAX_BYTES and type(part_bytes) is int and
            1 <= part_bytes <= ARTIFACT_PART_BYTES and isinstance(parts, list) and
            1 <= len(parts) <= 4 and len(parts) == (size + part_bytes - 1) // part_bytes and
            manifest["archive_sha256"] == archive_sha256, "BOUNDED_EXACT_ARTIFACT_PARTS_REQUIRED")
    for index, part in enumerate(parts):
        require(isinstance(part, dict) and set(part) == {"index", "name", "bytes", "sha256"} and
                type(part["index"]) is int and part["index"] == index and
                part["name"] == "artifact.part-%03d" % index and type(part["bytes"]) is int and
                part["bytes"] == min(part_bytes, size - index * part_bytes), "EXACT_ORDERED_ARTIFACT_PART_REQUIRED")
        _artifact_pin(part["sha256"])
    output = Path(output).absolute()
    require(not output.exists() and not output.is_symlink() and directory not in output.parents,
            "SEPARATE_CREATE_ONLY_ARTIFACT_REQUIRED")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix=".qikvrt-artifact-", dir=output.parent, delete=False) as destination:
            temporary = Path(destination.name)
            total = hashlib.sha256()
            for part in parts:
                source, before = _artifact_open(directory / part["name"])
                with source:
                    require(before.st_size == part["bytes"], "ARTIFACT_PART_SIZE_MISMATCH")
                    part_hash = hashlib.sha256()
                    remaining = part["bytes"]
                    while remaining:
                        raw = source.read(min(1024 * 1024, remaining))
                        require(bool(raw), "ARTIFACT_PART_CHANGED_DURING_READ")
                        part_hash.update(raw); total.update(raw); destination.write(raw)
                        remaining -= len(raw)
                    after = os.fstat(source.fileno())
                    require(not source.read(1) and (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                            (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "ARTIFACT_PART_CHANGED_DURING_READ")
                    require(part_hash.hexdigest() == part["sha256"], "ARTIFACT_PART_SHA256_MISMATCH")
            require(total.hexdigest() == archive_sha256, "ORIGINAL_ARTIFACT_SHA256_MISMATCH")
            destination.flush(); os.fsync(destination.fileno())
        # link is atomic and refuses an existing destination, including a race.
        os.link(temporary, output, follow_symlinks=False)
        _artifact_sync(output.parent)
        check, observed = _artifact_open(output)
        with check:
            require(observed.st_size == size and hashlib.file_digest(check, "sha256").hexdigest() == archive_sha256,
                    "RESTORED_ARTIFACT_READBACK_MISMATCH")
        return {"state": "ORIGINAL_ARTIFACT_REASSEMBLED_VERIFIED", "archive_bytes": size,
                "archive_sha256": archive_sha256, "parts_manifest_sha256": manifest_sha256,
                "part_count": len(parts), "image_imported": False,
                "extension_activation_verified": False, "public_production_verified": False}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, code):
    if not condition:
        raise ValueError(code)


def frozen_apt_guard(phase, lock_path, evidence_path):
    """Check the original eight build packages; never fetch or install them.

    APT retains its Debian-keyring signature and package-hash verification.
    A live signed index is only transport: its selected package set must match
    the frozen versions, names, sizes and SHA-256 values before downloading.
    Verify the downloaded bytes independently before the no-download install.
    """
    lock = json.loads(Path(lock_path).read_bytes())
    require(lock.get("schema") == "qikvrt-frozen-build-apt/v1", "FROZEN_APT_LOCK_REQUIRED")
    packages = lock.get("packages")
    origins = {"debian": "https://deb.debian.org/debian",
               "debian-security": "https://deb.debian.org/debian-security"}
    require(lock.get("origins") == origins and isinstance(packages, list) and len(packages) == 8,
            "FROZEN_APT_PACKAGE_SET_REQUIRED")
    by_hash = {}
    for package in packages:
        require(isinstance(package, dict) and
                isinstance(package.get("name"), str) and
                re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", package["name"]) and
                isinstance(package.get("version"), str) and
                re.fullmatch(r"[A-Za-z0-9.+:~_-]+", package["version"]) and
                package.get("archive") in origins and
                isinstance(package.get("filename"), str) and
                re.fullmatch(r"pool/[A-Za-z0-9.+_/-]+\.deb", package["filename"]) and
                ".." not in Path(package["filename"]).parts and
                type(package.get("bytes")) is int and 0 < package["bytes"] <= 16 * 1024**2 and
                isinstance(package.get("sha256"), str) and
                re.fullmatch(r"[a-f0-9]{64}", package["sha256"]), "FROZEN_APT_LOCK_INVALID")
        require(package["sha256"] not in by_hash, "FROZEN_APT_DUPLICATE_PACKAGE")
        by_hash[package["sha256"]] = package
    require(len({p["name"] for p in packages}) == 8, "FROZEN_APT_DUPLICATE_PACKAGE")
    seen = set()
    if phase == "plan":
        raw = Path(evidence_path).read_bytes()
        require(len(raw) <= 64 * 1024, "FROZEN_APT_PLAN_TOO_LARGE")
        for line in raw.decode().splitlines():
            if not line.startswith("'"):
                continue  # APT's ordinary, non-executable explanatory output.
            fields = shlex.split(line)
            require(len(fields) == 4 and re.fullmatch(r"SHA256:[a-f0-9]{64}", fields[3]),
                    "FROZEN_APT_STRONG_HASH_REQUIRED")
            digest = fields[3][7:]
            require(digest in by_hash and digest not in seen, "FROZEN_APT_PLAN_DRIFT")
            package = by_hash[digest]
            url = urllib.parse.urlsplit(fields[0])
            expected = origins[package["archive"]] + "/" + package["filename"]
            require(url.scheme == "https" and url.netloc == "deb.debian.org" and
                    not url.query and not url.fragment and
                    urllib.parse.unquote(fields[0]) == expected and
                    fields[2] == str(package["bytes"]) and
                    re.fullmatch(r"[A-Za-z0-9.+%:~_-]+\.deb", fields[1]),
                    "FROZEN_APT_PLAN_DRIFT")
            seen.add(digest)
    elif phase == "archives":
        for path in Path(evidence_path).glob("*.deb"):
            require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 16 * 1024**2,
                    "FROZEN_APT_REGULAR_ARCHIVE_REQUIRED")
            raw = path.read_bytes()
            digest = sha(raw)
            require(digest in by_hash and digest not in seen and
                    len(raw) == by_hash[digest]["bytes"], "FROZEN_APT_ARCHIVE_MISMATCH")
            seen.add(digest)
    elif phase == "installed":
        names = sorted(p["name"] for p in packages)
        raw = subprocess.check_output(["dpkg-query", "-W", "-f=${Package}\t${Version}\n", *names], timeout=15)
        actual = dict(line.split("\t", 1) for line in raw.decode().splitlines())
        require(actual == {p["name"]: p["version"] for p in packages}, "FROZEN_APT_INSTALLED_VERSION_DRIFT")
        seen = set(by_hash)
    else:
        raise ValueError("FROZEN_APT_PHASE_INVALID")
    require(seen == set(by_hash), "FROZEN_APT_PACKAGE_SET_INCOMPLETE")
    return {"schema": "qikvrt-frozen-build-apt-guard/v1", "state": "EXACT_FROZEN_BUILD_PACKAGES_VERIFIED",
            "phase": phase, "lock_sha256": sha(Path(lock_path).read_bytes()),
            "packages": [{k: p[k] for k in ("name", "version", "bytes", "sha256")} for p in packages],
            "apt_signature_and_hash_verification_required": True, "effect_ack_done": False}


def write_receipt(path, result, *, create_only=False):
    # Receipts contain public source/image/operation identities, never config
    # bytes, auth headers, tokens, client certificates or daemon responses.
    result = {"schema": "qikvrt-s1-container-receipt/v1", **result,
              "effect_ack_done": False, "ordinary_release": False}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x" if create_only else "w", encoding="utf-8") as output:
        output.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
    return result


def command(*argv, input=None):
    return subprocess.check_output(list(argv), input=input, timeout=240,
                                   stderr=subprocess.PIPE)


def tool_pin(root):
    """Bind the cached helper to reviewed official bytes, never a moving tag."""
    pin = json.loads((root / "evidence/self_host/SKOPEO_CARRIER_READBACK_20261026.json").read_bytes())
    index = pin["index_original_utf8"].encode()
    manifest = pin["platform_manifest_original_utf8"].encode()
    config = pin["config_original_utf8"].encode()
    require(pin["repository"] == "quay.io/skopeo/stable" and
            pin["resolved_index_digest"] == "sha256:" + sha(index) and
            pin["resolved_platform_digest"] == "sha256:" + sha(manifest) and
            pin["config_sha256"] == "sha256:" + sha(config), "TOOL_SOURCE_PIN_MISMATCH")
    selected = [m for m in json.loads(index)["manifests"]
                if m.get("platform") == {"os": "linux", "architecture": "amd64"}]
    require(len(selected) == 1 and selected[0]["digest"] == pin["resolved_platform_digest"] and
            selected[0]["size"] == len(manifest), "TOOL_PLATFORM_PIN_MISMATCH")
    require(json.loads(manifest)["config"] == {"mediaType": "application/vnd.oci.image.config.v1+json",
            "digest": pin["config_sha256"], "size": len(config)}, "TOOL_CONFIG_PIN_MISMATCH")
    cfg = json.loads(config)
    require(cfg["os"] == "linux" and cfg["architecture"] == "amd64" and
            cfg["config"]["Entrypoint"] == ["/usr/bin/skopeo"] and
            cfg["config"]["Labels"]["org.opencontainers.image.version"] == pin["version"],
            "TOOL_IDENTITY_MISMATCH")
    rows = [line.split("\t") for line in (root / "runtime/toolchains/TOOLCHAIN.lock.tsv").read_text().splitlines()
            if line.startswith("skopeo\t")]
    require(len(rows) == 1 and rows[0][3:5] == [pin["repository"], pin["resolved_platform_digest"][7:]],
            "TOOL_LOCK_PIN_MISMATCH")
    return pin


def tool_archive(path, pin, output=None):
    """Check config and ordered uncompressed layer hashes before Docker import.

    A cache is an untrusted transport. Export only its verified minimal Docker
    graph, with no archive-supplied tags, paths, links or extra daemon metadata.
    The official config digest commits to every ordered rootfs diff_id.
    """
    stream, info = _artifact_open(path)
    created = False
    destination = None
    try:
        require(0 < info.st_size <= ARTIFACT_MAX_BYTES, "TOOL_ARCHIVE_SIZE_INVALID")
        with stream, tarfile.open(fileobj=stream, mode="r:") as source:
            members = source.getmembers()
            names = [m.name for m in members]
            require(len(members) <= 4096 and len(set(names)) == len(names) and all(
                (m.isfile() or m.isdir()) and not m.name.startswith("/") and
                all(p not in ("", ".", "..") for p in m.name.rstrip("/").split("/")) and
                not any(ord(ch) < 32 for ch in m.name) for m in members), "TOOL_ARCHIVE_MEMBER_INVALID")
            by_name = {m.name: m for m in members}
            def read_small(name):
                require(isinstance(name, str) and name in by_name and by_name[name].isfile() and
                        by_name[name].size <= 1024**2, "TOOL_METADATA_INVALID")
                return source.extractfile(by_name[name]).read()
            manifest = json.loads(read_small("manifest.json"))
            require(isinstance(manifest, list) and len(manifest) == 1, "TOOL_SINGLE_IMAGE_REQUIRED")
            config = read_small(manifest[0]["Config"])
            require("sha256:" + sha(config) == pin["config_sha256"], "TOOL_CONFIG_DIGEST_MISMATCH")
            cfg = json.loads(config)
            layers = manifest[0]["Layers"]
            diff_ids = cfg["rootfs"]["diff_ids"]
            require(cfg["rootfs"]["type"] == "layers" and isinstance(layers, list) and
                    0 < len(layers) == len(diff_ids) <= 128 and len(set(layers)) == len(layers) and
                    all(isinstance(d, str) and re.fullmatch(r"sha256:[a-f0-9]{64}", d) for d in diff_ids),
                    "TOOL_LAYER_GRAPH_INVALID")
            canonical_config = pin["config_sha256"][7:] + ".json"
            canonical_layers = [f"layer-{i:05d}.tar" for i in range(len(layers))]
            canonical_manifest = [{"Config": canonical_config, "RepoTags": None, "Layers": canonical_layers}]
            if output is None:
                require(set(names) == {"manifest.json", canonical_config, *canonical_layers} and
                        manifest == canonical_manifest, "TOOL_CANONICAL_ARCHIVE_REQUIRED")
            else:
                destination = Path(output).open("xb")
                created = True
            with tarfile.open(fileobj=destination, mode="w", format=tarfile.USTAR_FORMAT) if destination else tempfile.TemporaryFile() as target:
                def add(name, data, size):
                    if destination:
                        member = tarfile.TarInfo(name)
                        member.size, member.mode = size, 0o644
                        target.addfile(member, data)
                raw_manifest = json.dumps(canonical_manifest, sort_keys=True, separators=(",", ":")).encode()
                add("manifest.json", io.BytesIO(raw_manifest), len(raw_manifest))
                add(canonical_config, io.BytesIO(config), len(config))
                total = 0
                for name, canonical, diff_id in zip(layers, canonical_layers, diff_ids):
                    require(isinstance(name, str) and name in by_name and by_name[name].isfile(),
                            "TOOL_LAYER_MEMBER_INVALID")
                    with source.extractfile(by_name[name]) as layer, tempfile.TemporaryFile() as spool:
                        compressed = layer.read(2) == b"\x1f\x8b"
                        layer.seek(0)
                        reader = gzip.GzipFile(fileobj=layer) if compressed else layer
                        digest = hashlib.sha256()
                        size = 0
                        for block in iter(lambda: reader.read(1024**2), b""):
                            total += len(block); size += len(block)
                            require(total <= ARTIFACT_MAX_BYTES, "TOOL_LAYER_SIZE_LIMIT")
                            digest.update(block)
                            if destination: spool.write(block)
                        require("sha256:" + digest.hexdigest() == diff_id, "TOOL_LAYER_DIGEST_MISMATCH")
                        spool.seek(0)
                        add(canonical, spool, size)
            if destination:
                destination.close()
                destination = None
                require(Path(output).stat().st_size <= ARTIFACT_MAX_BYTES, "TOOL_ARCHIVE_SIZE_INVALID")
        return {"tool_image_id": pin["config_sha256"], "ordered_diff_ids_verified": True,
                "diff_ids": diff_ids, "public_production_verified": False}
    except BaseException:
        if destination: destination.close()
        if created: Path(output).unlink()
        raise


def tool_prepare(root, output, archive=None):
    """Restore verified repo cache first; pull the exact official pin only on miss."""
    pin = tool_pin(root)
    cache_name = "qikvrt-skopeo-" + pin["resolved_platform_digest"][7:]
    output.mkdir(mode=0o700)  # create only; never replace an earlier receipt
    canonical = output / "skopeo-loader.docker.tar"
    origin = "EXPLICIT_VERIFIED_ARCHIVE"
    with tempfile.TemporaryDirectory() as temporary:
        source = Path(temporary) / "source.docker.tar"
        if archive is not None:
            tool_archive(archive, pin)
            source = archive
        else:
            token = os.environ.get("GITHUB_TOKEN")
            require(bool(token) and os.environ.get("GITHUB_REPOSITORY") == REPOSITORY,
                    "TOOL_CACHE_REPOSITORY_BINDING_REQUIRED")
            collection = json.loads(get("https://api.github.com/repos/" + REPOSITORY +
                "/actions/artifacts?name=" + cache_name + "&per_page=100", token))
            candidates = [a for a in collection["artifacts"] if a["name"] == cache_name and not a["expired"]]
            if candidates:
                selected = max(candidates, key=lambda a: a["id"])
                zipped = Path(temporary) / "tool.zip"
                require(0 < selected["size_in_bytes"] <= ARTIFACT_MAX_BYTES, "TOOL_CACHE_SIZE_INVALID")
                actions_archive_download(selected["id"], selected["size_in_bytes"], zipped, token)
                with zipfile.ZipFile(zipped) as package:
                    require(package.namelist() == [canonical.name], "TOOL_CACHE_ZIP_MEMBER_INVALID")
                    entry = package.getinfo(canonical.name)
                    require(0 < entry.file_size <= ARTIFACT_MAX_BYTES, "TOOL_CACHE_SIZE_INVALID")
                    with package.open(entry) as incoming, source.open("xb") as outgoing:
                        shutil.copyfileobj(incoming, outgoing, 1024**2)
                tool_archive(source, pin)  # a corrupt cache is a failure, never a pull fallback
                origin = "VERIFIED_REPOSITORY_ARTIFACT"
            else:
                command("docker", "pull", pin["repository"] + "@" + pin["resolved_platform_digest"])
                command("docker", "save", "--output", str(source), pin["repository"] + "@" + pin["resolved_platform_digest"])
                origin = "EXACT_OFFICIAL_PIN_CACHE_MISS"
        result = tool_archive(source, pin, canonical)
    command("docker", "load", "--input", str(canonical))
    inspected = json.loads(command("docker", "image", "inspect", pin["config_sha256"]))[0]
    require(inspected["Id"] == pin["config_sha256"] and inspected["Os"] == "linux" and
            inspected["Architecture"] == "amd64" and inspected["RootFS"]["Layers"] == result["diff_ids"],
            "TOOL_LOADED_IMAGE_MISMATCH")
    version = command("docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true", pin["config_sha256"], "--version").decode().strip()
    # Upstream createApp appends " commit: <vcs.revision>" for Git builds:
    # https://github.com/podman-container-tools/skopeo/blob/main/cmd/skopeo/main.go
    # The reviewed release remains exact; executable identity is still bound
    # to the verified config and every ordered filesystem layer above.
    matched = re.fullmatch("skopeo version " + re.escape(pin["version"]) +
                           r"(?: commit: (?P<commit>[a-f0-9]{40}))?", version)
    executable_commit = matched.group("commit") if matched else None
    write_receipt(output / "version-check.json", {
        "state": "TOOL_EXECUTABLE_VERSION_VERIFIED" if matched else "HOLD_TOOL_EXECUTABLE_VERSION_MISMATCH",
        "tool_image_id": pin["config_sha256"], "expected_version": pin["version"],
        "observed_version": version[:256], "observed_version_sha256": sha(version.encode()),
        "version_matches_reviewed_release": matched is not None,
        "executable_commit": executable_commit, "ordered_diff_ids_verified": True})
    require(matched is not None, "TOOL_EXECUTABLE_VERSION_MISMATCH")
    return {**result, "state": "VERIFIED_TOOL_IMAGE_READY", "cache_name": cache_name,
            "origin": origin, "version": version, "executable_commit": executable_commit,
            "official_manifest": pin["resolved_platform_digest"],
            "runtime_smoke_verified": False}


def context(root, output):
    """Export tracked source and credential-free Git objects into a new context."""
    root, output = Path(root).resolve(), Path(output).absolute()
    require(not output.exists() and not (output == root or root in output.parents),
            "SEPARATE_CREATE_ONLY_BUILD_CONTEXT_REQUIRED")
    head = command("git", "-C", str(root), "rev-parse", "HEAD").decode().strip()
    tree = command("git", "-C", str(root), "rev-parse", "HEAD^{tree}").decode().strip()
    command("git", "-C", str(root), "diff", "--quiet", "HEAD", "--")
    epoch = int(command("git", "-C", str(root), "show", "-s", "--format=%ct", "HEAD"))
    output.mkdir(parents=True)
    rows = command("git", "-C", str(root), "ls-tree", "-r", "-z", "HEAD").split(b"\0")
    for row in rows:
        if not row:
            continue
        metadata, name = row.split(b"\t", 1)
        mode, kind, blob = metadata.decode().split()
        path = name.decode()
        require(kind == "blob" and mode in ("100644", "100755") and
                not Path(path).is_absolute() and ".." not in Path(path).parts,
                "REGULAR_TRACKED_BUILD_INPUT_REQUIRED")
        raw = command("git", "-C", str(root), "cat-file", "blob", blob)
        require(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == blob,
                "BUILD_SOURCE_BLOB_MISMATCH")
        dest = output / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        dest.chmod(0o755 if mode == "100755" else 0o644)
        os.utime(dest, (epoch, epoch))
    gitdir = Path(command("git", "-C", str(root), "rev-parse", "--absolute-git-dir").decode().strip())
    require(not (gitdir / "objects/info/alternates").exists(), "SELF_CONTAINED_GIT_OBJECTS_REQUIRED")
    (output / ".git").mkdir()
    shutil.copytree(gitdir / "objects", output / ".git/objects")
    (output / ".git/HEAD").write_text(head + "\n")
    (output / ".git/shallow").write_text(head + "\n")
    (output / ".git/config").write_text("[core]\nrepositoryformatversion=0\nbare=false\nfilemode=true\nautocrlf=false\n")
    (output / ".git/refs").mkdir()
    command("git", "-C", str(output), "read-tree", "HEAD")
    command("git", "-C", str(output), "diff", "--quiet", "HEAD", "--")
    return {"state": "SEALED_BUILD_CONTEXT", "source_head": head, "source_tree": tree,
            "source_date_epoch": epoch, "credential_material_included": False}


def restore_artifact_package(package, expected, head, tree):
    """Verify downloaded bytes before restoring manifest-bound file modes.

    Archive extraction can normalize permissions. No missing, extra, changed
    or linked file is repaired or accepted by this mode restoration.
    """
    package = Path(package)
    require(package.is_dir() and not package.is_symlink()
            and not any(p.is_symlink() for p in package.parents), "ARTIFACT_PACKAGE_DIRECTORY_REQUIRED")
    manifest = package / "MANIFEST.json"
    require(manifest.is_file() and not manifest.is_symlink(), "ARTIFACT_PACKAGE_MANIFEST_REQUIRED")
    raw = manifest.read_bytes()
    require(sha(raw) == _artifact_pin(expected), "ARTIFACT_PACKAGE_MANIFEST_PIN_MISMATCH")
    value = json.loads(raw)
    require(value.get("schema") == "qikvrt-self-host-package/v1" and value.get("effect_ack_done") is False
            and value.get("source_head") == head and value.get("source_tree") == tree,
            "ARTIFACT_PACKAGE_SOURCE_MISMATCH")
    files = value.get("files")
    require(isinstance(files, dict) and files, "ARTIFACT_PACKAGE_INVENTORY_REQUIRED")
    require(not any(p.is_symlink() for p in package.rglob("*")), "ARTIFACT_PACKAGE_LINK_FORBIDDEN")
    actual = {p.relative_to(package).as_posix() for p in package.rglob("*") if p.is_file()}
    require(actual == set(files) | {"MANIFEST.json"}, "ARTIFACT_PACKAGE_INVENTORY_MISMATCH")
    modes = []
    for name, entry in files.items():
        path = Path(name)
        require(not path.is_absolute() and ".." not in path.parts and path.as_posix() == name
                and isinstance(entry, dict) and entry.get("mode") in ("100644", "100755"),
                "ARTIFACT_PACKAGE_ENTRY_INVALID")
        target = package / path
        raw = target.read_bytes()
        require(type(entry.get("bytes")) is int and len(raw) == entry["bytes"]
                and sha(raw) == _artifact_pin(entry.get("sha256")), "ARTIFACT_PACKAGE_BYTES_MISMATCH")
        modes.append((target, 0o755 if entry["mode"] == "100755" else 0o644))
    # Validate the complete byte inventory before changing any permissions.
    for target, mode in modes:
        target.chmod(mode)
        require(stat.S_IMODE(target.stat().st_mode) == mode, "ARTIFACT_PACKAGE_MODE_RESTORE_FAILED")
    return {"state": "ARTIFACT_PACKAGE_BYTES_AND_MODES_VERIFIED", "source_head": head,
            "source_tree": tree, "manifest_sha256": expected, "files_verified": len(files),
            "public_production_verified": False, "effect_ack_done": False}


def oci(path, head, tree):
    """Check every referenced OCI blob, image platform and exact source labels."""
    with tarfile.open(path, "r:*") as archive:
        members = archive.getmembers()
        require(all(m.isfile() or m.isdir() for m in members), "OCI_REGULAR_ENTRIES_REQUIRED")
        names = [m.name.removeprefix("./") for m in members if m.isfile()]
        require(len(names) == len(set(names)), "OCI_DUPLICATE_PATH")
        entries = {m.name.removeprefix("./"): m for m in members if m.isfile()}
        def read(name):
            require(name in entries and entries[name].size <= 2 * 1024**3, "OCI_BLOB_MISSING_OR_TOO_LARGE")
            return archive.extractfile(entries[name]).read()
        def blob(descriptor):
            digest = descriptor.get("digest", "")
            require(re.fullmatch(r"sha256:[a-f0-9]{64}", digest), "OCI_DIGEST_REQUIRED")
            raw = read("blobs/sha256/" + digest[7:])
            require(len(raw) == descriptor.get("size") and sha(raw) == digest[7:], "OCI_BLOB_INTEGRITY_MISMATCH")
            return raw
        require(json.loads(read("oci-layout"))["imageLayoutVersion"] == "1.0.0", "OCI_LAYOUT_REQUIRED")
        index = json.loads(read("index.json"))
        require(len(index.get("manifests", [])) == 1, "SINGLE_TESTED_LINUX_IMAGE_REQUIRED")
        descriptor = index["manifests"][0]
        manifest = json.loads(blob(descriptor))
        config = json.loads(blob(manifest["config"]))
        for layer in manifest["layers"]:
            blob(layer)
        require(config.get("os") == "linux" and config.get("architecture") == "amd64", "LINUX_AMD64_REQUIRED")
        labels = config["config"].get("Labels", {})
        require(labels.get("org.opencontainers.image.revision") == head and
                labels.get("de.qikvrt.source-tree") == tree, "OCI_SOURCE_BINDING_MISMATCH")
        require(config["config"].get("User") == "10001:10001", "UNPRIVILEGED_IMAGE_REQUIRED")
        return {"state": "OCI_BYTES_VERIFIED", "source_head": head, "source_tree": tree,
                "image_digest": descriptor["digest"], "config_digest": manifest["config"]["digest"],
                "layers": manifest["layers"], "diff_ids": config.get("rootfs", {}).get("diff_ids", []),
                "image_config_digest": manifest["config"]["digest"],
                "layer_digests": [layer["digest"] for layer in manifest["layers"]],
                "rootfs_diff_ids": config.get("rootfs", {}).get("diff_ids", []),
                "created": config.get("created"),
                "history_created": [item.get("created") for item in config.get("history", [])],
                "oci_archive_sha256": sha(Path(path).read_bytes())}


def durable_release_asset(expected, release):
    """Accept only the separately SHA-256-pinned draft release; no earlier PASS."""
    digest = _artifact_pin(expected.get("archive_sha256"))
    tag = "qikvrt-pr494-candidate-sha256-" + digest
    require(expected.get("release_tag") == tag and
            expected.get("release_asset_name") == "qikvrt-pr494-successor-" + digest[:8] + ".zip" and
            expected.get("candidate_state") == "INTEGRITY_VERIFIED_NOT_PRODUCTION_ADMITTED",
            "DURABLE_CARRIER_EXPLICIT_SOURCE_REQUIRED")
    require(isinstance(release, dict) and release.get("tag_name") == tag and
            release.get("target_commitish") == expected["source_head"] and
            release.get("draft") is False and release.get("prerelease") is True,
            "DURABLE_CARRIER_RELEASE_IDENTITY_MISMATCH")
    assets = release.get("assets")
    require(isinstance(assets, list) and len(assets) == 1 and isinstance(assets[0], dict),
            "DURABLE_CARRIER_SINGLE_ASSET_REQUIRED")
    asset = assets[0]
    require(asset.get("name") == expected["release_asset_name"] and
            type(asset.get("id")) is int and asset["id"] > 0 and
            type(asset.get("size")) is int and asset["size"] == expected["archive_bytes"] and
            asset.get("digest") == "sha256:" + digest and asset.get("state") == "uploaded",
            "DURABLE_CARRIER_RELEASE_ASSET_PIN_MISMATCH")
    return asset["id"]


def durable_release_download(expected, path, token):
    """Read only an exact Release asset; never forward GitHub API credentials."""
    require(expected["repository"] == REPOSITORY and
            os.environ.get("GITHUB_REPOSITORY") == REPOSITORY and
            isinstance(token, str) and bool(token), "DURABLE_CARRIER_AUTHORITY_REQUIRED")
    tag = expected.get("release_tag")
    require(isinstance(tag, str) and
            re.fullmatch(r"qikvrt-pr494-candidate-sha256-[a-f0-9]{64}", tag),
            "DURABLE_CARRIER_TAG_INVALID")
    url = "https://api.github.com/repos/" + REPOSITORY + "/releases/tags/" + tag
    metadata = json.loads(get(url, token))
    asset_id = durable_release_asset(expected, metadata)
    endpoint = "https://api.github.com/repos/" + REPOSITORY + "/releases/assets/" + str(asset_id)
    request = urllib.request.Request(endpoint, headers={
        "Authorization": "Bearer " + token, "Accept": "application/octet-stream",
        "X-GitHub-Api-Version": "2022-11-28"})
    class CaptureRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    target = Path(path)
    require(not target.exists(), "CREATE_ONLY_DURABLE_CARRIER_ARCHIVE_REQUIRED")
    complete = False
    try:
        try:
            source = urllib.request.build_opener(CaptureRedirect()).open(request, timeout=30)
        except urllib.error.HTTPError as response:
            require(response.code == 302, "DURABLE_CARRIER_ASSET_REDIRECT_REQUIRED")
            location = response.headers.get("Location", "")
            parsed = urllib.parse.urlsplit(location)
            require(parsed.scheme == "https" and parsed.hostname and
                    not parsed.username and not parsed.password and
                    parsed.hostname.endswith((".blob.core.windows.net",
                        ".actions.githubusercontent.com", ".githubusercontent.com",
                        ".s3.amazonaws.com")), "DURABLE_CARRIER_SIGNED_BLOB_ORIGIN_REQUIRED")
            source = urllib.request.build_opener(NoRedirect()).open(location, timeout=90)
        with source, target.open("xb") as output:
            remaining = expected["archive_bytes"]
            require(type(remaining) is int and 0 < remaining <= ARTIFACT_MAX_BYTES,
                    "DURABLE_CARRIER_SIZE_REQUIRED")
            hasher = hashlib.sha256()
            while remaining:
                raw = source.read(min(1024 ** 2, remaining))
                require(bool(raw), "DURABLE_CARRIER_TRUNCATED")
                output.write(raw); hasher.update(raw); remaining -= len(raw)
            require(not source.read(1), "DURABLE_CARRIER_EXTRA_BYTES")
        require(hasher.hexdigest() == _artifact_pin(expected["archive_sha256"]),
                "DURABLE_CARRIER_SHA256_MISMATCH")
        complete = True
    except (OSError, urllib.error.URLError):
        raise ValueError("DURABLE_CARRIER_READ_NOT_ADMITTED") from None
    finally:
        if not complete:
            target.unlink(missing_ok=True)


def carrier_download(expected, path):
    """Read exact owner-admitted dependency bytes; never silently substitute."""
    require(expected["repository"] == REPOSITORY and
            os.environ.get("GITHUB_REPOSITORY") == REPOSITORY, "CARRIER_AUTHORITY_REQUIRED")
    token = os.environ.get("GITHUB_TOKEN")
    require(bool(token), "ACTIONS_READ_BINDING_REQUIRED")
    if "release_tag" in expected or "release_asset_name" in expected:
        return durable_release_download(expected, path, token)
    base = "https://api.github.com/repos/" + REPOSITORY + "/actions/artifacts/" + str(expected["artifact_id"])
    metadata = json.loads(get(base, token))
    require(metadata.get("expired") is False and
            metadata.get("size_in_bytes") == expected["archive_bytes"] and
            metadata.get("digest") == "sha256:" + expected["archive_sha256"] and
            metadata.get("workflow_run", {}).get("id") == expected["run_id"] and
            metadata.get("workflow_run", {}).get("head_sha") == expected["source_head"],
            "ORIGINAL_CARRIER_ARTIFACT_BINDING_MISMATCH_OR_EXPIRED")
    actions_archive_download(expected["artifact_id"], expected["archive_bytes"], path, token)


def actions_archive_download(artifact_id, archive_bytes, path, token):
    """Original Actions transport; signed blob GET never receives API auth."""
    require(isinstance(artifact_id, int) and artifact_id > 0 and
            isinstance(archive_bytes, int) and 0 < archive_bytes <= ARTIFACT_MAX_BYTES,
            "BOUNDED_ACTIONS_ARCHIVE_REQUIRED")
    base = "https://api.github.com/repos/" + REPOSITORY + "/actions/artifacts/" + str(artifact_id)
    class CaptureRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    request = urllib.request.Request(base + "/zip", headers={"Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        try:
            urllib.request.build_opener(CaptureRedirect()).open(request, timeout=30)
        except urllib.error.HTTPError as response:
            require(response.code == 302, "ORIGINAL_ACTIONS_ARCHIVE_REDIRECT_REQUIRED")
            location = response.headers.get("Location", "")
        else:
            raise ValueError("ORIGINAL_ACTIONS_ARCHIVE_REDIRECT_REQUIRED")
        target = urllib.parse.urlsplit(location)
        require(target.scheme == "https" and target.hostname and not target.username and
                target.hostname.endswith((".blob.core.windows.net", ".actions.githubusercontent.com",
                                          ".githubusercontent.com", ".s3.amazonaws.com")),
                "ORIGINAL_ACTIONS_BLOB_ORIGIN_REQUIRED")
        # Signed location stays in memory. No Authorization header on this GET.
        with urllib.request.build_opener(NoRedirect()).open(location, timeout=90) as response, Path(path).open("xb") as output:
            remaining = archive_bytes
            while remaining:
                raw = response.read(min(1024**2, remaining))
                require(bool(raw), "CARRIER_ARCHIVE_TRUNCATED")
                output.write(raw); remaining -= len(raw)
            require(not response.read(1), "CARRIER_ARCHIVE_TOO_LARGE")
    except (OSError, urllib.error.URLError):
        raise ValueError("PINNED_CARRIER_FETCH_NOT_ADMITTED") from None


def carrier_import(expected, path, output):
    """Verify original ZIP, sealed source and every image blob; copy OCI bytes."""
    require(expected.get("schema") == "qikvrt-s1-frozen-container-carrier/v1" and
            expected.get("repository") == REPOSITORY, "FROZEN_CARRIER_CONTRACT_REQUIRED")
    path, output = Path(path), Path(output)
    require(not output.exists(), "CREATE_ONLY_CARRIER_OUTPUT_REQUIRED")
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    require(path.stat().st_size == expected["archive_bytes"] and
            digest == expected["archive_sha256"], "ORIGINAL_CARRIER_ZIP_INTEGRITY_MISMATCH")
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(names) == len(set(names)) and all("/" not in n and "\\" not in n for n in names),
                "REGULAR_UNIQUE_DELIVERY_FILES_REQUIRED")
        raw_delivery = archive.read("DELIVERY.json")
        require(sha(raw_delivery) == expected["delivery_sha256"], "CARRIER_DELIVERY_PIN_MISMATCH")
        delivery = json.loads(raw_delivery)
        require(delivery["schema"] == "qikvrt-firefox-runtime-delivery/v1" and
                delivery["source_head"] == expected["source_head"] and
                delivery["source_tree"] == expected["source_tree"] and
                delivery["runtime_image_id"] == expected["image_config_digest"] and
                delivery["manifest_sha256"] == expected["package_manifest_sha256"] and
                (delivery["os"], delivery["architecture"]) == ("linux", "amd64") and
                set(names) == set(delivery["files"]) | {"DELIVERY.json"}, "CARRIER_DELIVERY_SOURCE_MISMATCH")
        for name, pin in delivery["files"].items():
            with archive.open(name) as source:
                actual = hashlib.file_digest(source, "sha256").hexdigest()
            require(archive.getinfo(name).file_size == pin["bytes"] and actual == pin["sha256"],
                    "CARRIER_DELIVERY_FILE_INTEGRITY_MISMATCH")
        with tarfile.open(fileobj=io.BytesIO(archive.read("package.tar")), mode="r:") as package:
            entries = package.getmembers()
            require(all(e.isfile() and not Path(e.name).is_absolute() and ".." not in Path(e.name).parts
                        for e in entries) and len(entries) == len({e.name for e in entries}),
                    "REGULAR_SEALED_PACKAGE_REQUIRED")
            manifest_raw = package.extractfile("MANIFEST.json").read()
            require(sha(manifest_raw) == expected["package_manifest_sha256"], "CARRIER_PACKAGE_PIN_MISMATCH")
            manifest = json.loads(manifest_raw)
            require((manifest["source_head"], manifest["source_tree"], manifest["source_repository"]) ==
                    (expected["source_head"], expected["source_tree"], REPOSITORY) and
                    "browser_runtime" in manifest and
                    set(e.name for e in entries) == set(manifest["files"]) | {"MANIFEST.json"},
                    "CARRIER_SEALED_SOURCE_MISMATCH")
            for name, pin in manifest["files"].items():
                entry = package.getmember(name)
                raw = package.extractfile(entry).read()
                require(len(raw) == pin["bytes"] and sha(raw) == pin["sha256"] and
                        entry.mode == (0o755 if pin["mode"] == "100755" else 0o644),
                        "CARRIER_SEALED_FILE_INTEGRITY_MISMATCH")
        output.mkdir(parents=True)
        sizes, seen = {}, set()
        with archive.open("runtime-image.tar.gz") as compressed, tarfile.open(fileobj=compressed, mode="r|gz") as image:
            for entry in image:
                name = entry.name.removeprefix("./")
                require(name not in seen and (entry.isfile() or entry.isdir()) and
                        not Path(name).is_absolute() and ".." not in Path(name).parts and
                        entry.size <= 2 * 1024**3, "REGULAR_BOUNDED_CARRIER_IMAGE_REQUIRED")
                seen.add(name)
                if not entry.isfile():
                    continue
                require(name in ("index.json", "oci-layout", "manifest.json", "repositories") or
                        re.fullmatch(r"blobs/sha256/[a-f0-9]{64}", name), "CARRIER_IMAGE_PATH_REFUSED")
                if name in ("manifest.json", "repositories"):
                    continue
                dest = output / name; dest.parent.mkdir(parents=True, exist_ok=True)
                hasher = hashlib.sha256()
                with image.extractfile(entry) as source, dest.open("xb") as target:
                    while raw := source.read(1024**2):
                        hasher.update(raw); target.write(raw)
                sizes[name] = entry.size
                if name.startswith("blobs/"):
                    require(hasher.hexdigest() == name.rsplit("/", 1)[-1], "CARRIER_IMAGE_BLOB_MISMATCH")
        require(json.loads((output / "oci-layout").read_bytes())["imageLayoutVersion"] == "1.0.0",
                "CARRIER_OCI_LAYOUT_REQUIRED")
        index = json.loads((output / "index.json").read_bytes())
        require(len(index["manifests"]) == 1 and
                index["manifests"][0]["digest"] == expected["oci_manifest_digest"], "CARRIER_MANIFEST_PIN_MISMATCH")
        def descriptor(value):
            name = "blobs/sha256/" + value["digest"].removeprefix("sha256:")
            require(name in sizes and sizes[name] == value["size"], "CARRIER_DESCRIPTOR_BINDING_MISMATCH")
            return output / name
        image_manifest = json.loads(descriptor(index["manifests"][0]).read_bytes())
        config = json.loads(descriptor(image_manifest["config"]).read_bytes())
        require(image_manifest["config"]["digest"] == expected["image_config_digest"] and
                (config["os"], config["architecture"]) == ("linux", "amd64") and
                config["rootfs"]["diff_ids"] == [layer["digest"] for layer in image_manifest["layers"]],
                "CARRIER_CONFIG_OR_ORDERED_DIFFID_MISMATCH")
        for layer in image_manifest["layers"]:
            require(layer["mediaType"] == "application/vnd.oci.image.layer.v1.tar", "ORIGINAL_UNCOMPRESSED_CARRIER_LAYER_REQUIRED")
            descriptor(layer)
        return {"state": "ORIGINAL_FROZEN_CARRIER_VERIFIED", "scope": "DEPENDENCY_IMAGE_ONLY",
                "artifact_id": expected["artifact_id"], "run_id": expected["run_id"],
                "predecessor_source_head": expected["source_head"], "predecessor_source_tree": expected["source_tree"],
                "archive_bytes": expected["archive_bytes"], "archive_sha256": digest,
                "image_digest": expected["oci_manifest_digest"], "image_config_digest": expected["image_config_digest"],
                "ordered_layers": len(image_manifest["layers"]), "sealed_files_verified": len(manifest["files"]),
                "predecessor_acceptance_transferred": False, "public_production_verified": False}


def carrier_archive_config(expected, layer_digest):
    require(expected.get("schema") == "qikvrt-s1-frozen-container-carrier/v1" and
            expected.get("repository") == REPOSITORY and
            re.fullmatch(r"[a-f0-9]{64}", expected.get("archive_sha256", "")) and
            type(expected.get("archive_bytes")) is int and
            0 < expected["archive_bytes"] <= 2 * 1024**3,
            "FROZEN_CARRIER_ARCHIVE_CONTRACT_REQUIRED")
    return {"architecture": "amd64", "os": "linux", "created": "1970-01-01T00:00:00Z",
            "config": {"User": "10001:10001", "Labels": {
                "org.opencontainers.image.revision": expected["source_head"],
                "de.qikvrt.source-tree": expected["source_tree"],
                "de.qikvrt.original-archive-sha256": expected["archive_sha256"],
                "de.qikvrt.original-artifact-id": str(expected["artifact_id"])}},
            "rootfs": {"type": "layers", "diff_ids": [layer_digest]}}


def carrier_archive(expected, path, output):
    """Encapsulate the unchanged original ZIP using the existing OCI publisher."""
    path, output = Path(path), Path(output)
    carrier_archive_config(expected, "sha256:" + "0" * 64)
    require(not output.exists(), "CREATE_ONLY_CARRIER_ARCHIVE_REQUIRED")
    require(path.is_file() and not path.is_symlink() and
            path.stat().st_size == expected["archive_bytes"], "ORIGINAL_CARRIER_ZIP_INTEGRITY_MISMATCH")
    def encoded(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    def entry(name, size):
        item = tarfile.TarInfo(name); item.size = size; item.mode = 0o444
        return item
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        layer = Path(tmp) / "layer.tar"
        with path.open("rb") as source:
            require(hashlib.file_digest(source, "sha256").hexdigest() == expected["archive_sha256"],
                    "ORIGINAL_CARRIER_ZIP_INTEGRITY_MISMATCH")
            source.seek(0)
            with tarfile.open(layer, "w", format=tarfile.USTAR_FORMAT) as archive:
                archive.addfile(entry("original-delivery.zip", expected["archive_bytes"]), source)
        with layer.open("rb") as source:
            layer_digest = "sha256:" + hashlib.file_digest(source, "sha256").hexdigest()
        config = encoded(carrier_archive_config(expected, layer_digest))
        config_digest = "sha256:" + sha(config)
        manifest = encoded({"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
            "config": {"mediaType": "application/vnd.oci.image.config.v1+json",
                       "digest": config_digest, "size": len(config)},
            "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar",
                        "digest": layer_digest, "size": layer.stat().st_size}]})
        manifest_digest = "sha256:" + sha(manifest)
        blobs = {"oci-layout": encoded({"imageLayoutVersion": "1.0.0"}),
                 "index.json": encoded({"schemaVersion": 2, "manifests": [{
                     "mediaType": "application/vnd.oci.image.manifest.v1+json",
                     "digest": manifest_digest, "size": len(manifest)}]}),
                 "blobs/sha256/" + config_digest[7:]: config,
                 "blobs/sha256/" + manifest_digest[7:]: manifest}
        with output.open("xb") as target, tarfile.open(fileobj=target, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            for name, raw in sorted(blobs.items()):
                archive.addfile(entry(name, len(raw)), io.BytesIO(raw))
            with layer.open("rb") as source:
                archive.addfile(entry("blobs/sha256/" + layer_digest[7:], layer.stat().st_size), source)
    return carrier_archive_check(expected, output)


def carrier_archive_check(expected, path):
    """Independently read OCI transport and recover/hash the exact original ZIP."""
    carrier_archive_config(expected, "sha256:" + "0" * 64)
    with tarfile.open(path, "r:*") as archive:
        members = archive.getmembers()
        require(all(e.isfile() or e.isdir() for e in members), "ARCHIVE_OCI_REGULAR_ENTRIES_REQUIRED")
        entries = {e.name.removeprefix("./"): e for e in members if e.isfile()}
        require(len(entries) == sum(e.isfile() for e in members), "ARCHIVE_OCI_DUPLICATE_PATH")
        def small(name):
            require(name in entries and entries[name].size <= 1024**2, "ARCHIVE_OCI_METADATA_REQUIRED")
            return archive.extractfile(entries[name]).read()
        def descriptor(value):
            digest = value.get("digest", "")
            require(re.fullmatch(r"sha256:[a-f0-9]{64}", digest), "ARCHIVE_OCI_DIGEST_REQUIRED")
            name = "blobs/sha256/" + digest[7:]
            require(name in entries and entries[name].size == value.get("size") and
                    entries[name].size <= expected["archive_bytes"] + 1024**2,
                    "ARCHIVE_OCI_DESCRIPTOR_MISMATCH")
            with archive.extractfile(entries[name]) as source:
                require(hashlib.file_digest(source, "sha256").hexdigest() == digest[7:],
                        "ARCHIVE_OCI_BLOB_INTEGRITY_MISMATCH")
            return name
        require(json.loads(small("oci-layout")) == {"imageLayoutVersion": "1.0.0"}, "ARCHIVE_OCI_LAYOUT_REQUIRED")
        index = json.loads(small("index.json"))
        require(index.get("schemaVersion") == 2 and len(index.get("manifests", [])) == 1,
                "SINGLE_ORIGINAL_ARCHIVE_REQUIRED")
        manifest_descriptor = index["manifests"][0]
        manifest_name = descriptor(manifest_descriptor)
        manifest = json.loads(small(manifest_name))
        require(manifest.get("schemaVersion") == 2 and
                manifest.get("mediaType") == "application/vnd.oci.image.manifest.v1+json" and
                manifest_descriptor.get("mediaType") == manifest["mediaType"] and
                len(manifest.get("layers", [])) == 1, "ORIGINAL_ARCHIVE_IMAGE_REQUIRED")
        layer = manifest["layers"][0]
        require(layer.get("mediaType") == "application/vnd.oci.image.layer.v1.tar" and
                manifest["config"].get("mediaType") == "application/vnd.oci.image.config.v1+json",
                "ORIGINAL_ARCHIVE_MEDIA_TYPE_REQUIRED")
        config_name, layer_name = descriptor(manifest["config"]), descriptor(layer)
        require(set(entries) == {"oci-layout", "index.json", manifest_name, config_name, layer_name},
                "ORIGINAL_ARCHIVE_FILESET_REQUIRED")
        require(json.loads(small(config_name)) == carrier_archive_config(expected, layer["digest"]),
                "ORIGINAL_ARCHIVE_SOURCE_BINDING_MISMATCH")
        with archive.extractfile(entries[layer_name]) as source, tarfile.open(fileobj=source, mode="r|") as payload:
            item = payload.next()
            require(item is not None and item.isfile() and item.name == "original-delivery.zip" and
                    item.size == expected["archive_bytes"] and item.mode == 0o444 and
                    item.uid == item.gid == item.mtime == 0,
                    "SINGLE_PINNED_ORIGINAL_ZIP_REQUIRED")
            with payload.extractfile(item) as original:
                require(hashlib.file_digest(original, "sha256").hexdigest() == expected["archive_sha256"],
                        "ORIGINAL_CARRIER_ZIP_INTEGRITY_MISMATCH")
            require(payload.next() is None, "SINGLE_PINNED_ORIGINAL_ZIP_REQUIRED")
    return {"state": "ORIGINAL_ARCHIVE_OCI_BYTE_READBACK_VERIFIED",
            "scope": "ORIGINAL_ARCHIVE_BYTES_ONLY", "image_digest": manifest_descriptor["digest"],
            "archive_bytes": expected["archive_bytes"], "archive_sha256": expected["archive_sha256"],
            "artifact_id": expected["artifact_id"], "source_head": expected["source_head"],
            "source_tree": expected["source_tree"], "predecessor_acceptance_transferred": False,
            "public_production_verified": False, "durable_ci_source_activated": False}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("REDIRECT_FORBIDDEN")


def get(url, token=None):
    headers = {"Accept": "application/json", "User-Agent": "QIKVRT-S1-REST"}
    if token:
        require(url.startswith("https://api.github.com/"), "GITHUB_CREDENTIAL_ORIGIN_MISMATCH")
        headers["Authorization"] = "Bearer " + token
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(urllib.request.Request(url, headers=headers), timeout=20) as response:
        require(response.status == 200, "READBACK_HTTP_200_REQUIRED")
        raw = response.read(16 * 1024**2 + 1)
        require(len(raw) <= 16 * 1024**2, "BOUNDED_READBACK_REQUIRED")
        return raw


def pages(path, token):
    result = []
    for page in range(1, 101):
        values = json.loads(get("https://api.github.com/repos/" + REPOSITORY + path +
                                ("&" if "?" in path else "?") + "per_page=100&page=" + str(page), token))
        require(isinstance(values, list), "COMPLETE_GITHUB_COLLECTION_REQUIRED")
        result.extend(values)
        if len(values) < 100:
            return result
    raise ValueError("GITHUB_COLLECTION_BOUND_EXCEEDED")


def production_gate(head):
    """Fresh native governance; caller must already be on trusted main."""
    from tools.qikvrt_required_review_gate import evaluate_required_review, resolve_required_code_owner
    token = os.environ.get("GITHUB_TOKEN")
    require(token and os.environ.get("GITHUB_REPOSITORY") == REPOSITORY and
            os.environ.get("GITHUB_REF") == "refs/heads/main", "TRUSTED_MAIN_PRODUCTION_REQUIRED")
    base = "https://api.github.com/repos/" + REPOSITORY
    current = json.loads(get(base + "/branches/main", token))
    require(current["commit"]["sha"] == head and current.get("protected") is True,
            "PROTECTED_EXACT_MAIN_REQUIRED")
    environment = json.loads(get(base + "/environments/" + ENVIRONMENT, token))
    reviewers = [r for r in environment.get("protection_rules", [])
                 if r.get("type") == "required_reviewers" and r.get("reviewers") and r.get("prevent_self_review") is True]
    require(reviewers, "INDEPENDENT_PROTECTED_PRODUCTION_ENVIRONMENT_REQUIRED")
    rules = json.loads(get(base + "/rules/branches/main", token))
    require(any(r.get("type") == "required_status_checks" and
                {"test", "QIKVRT required code-owner review"} <=
                {c.get("context") for c in r.get("parameters", {}).get("required_status_checks", [])}
                for r in rules), "EXISTING_REQUIRED_CHECKS_NOT_ENFORCED")
    # Reuse the existing exact-head run folding. The owning CI is necessarily
    # still executing; its test/container jobs are mandatory `needs` gates.
    # Every other applicable current-head workflow must already be terminal.
    from tools.qikvrt_expected_head_promotion import collapse_latest_runs
    runs = []
    for page in range(1, 101):
        response = json.loads(get(base + "/actions/runs?head_sha=" + head +
                                  "&per_page=100&page=" + str(page), token))
        batch = response.get("workflow_runs")
        require(isinstance(batch, list), "EXACT_HEAD_WORKFLOW_INVENTORY_REQUIRED")
        runs.extend(batch)
        if len(batch) < 100:
            break
    else:
        raise ValueError("EXACT_HEAD_WORKFLOW_INVENTORY_INCOMPLETE")
    require(any(str(r.get("id")) == os.environ.get("GITHUB_RUN_ID") and r.get("head_sha") == head
                for r in runs), "OWNING_EXACT_HEAD_CI_NOT_OBSERVED")
    for name, run in collapse_latest_runs(runs).items():
        if str(run.get("id")) == os.environ.get("GITHUB_RUN_ID"):
            continue
        require(run.get("head_sha") == head and run.get("status") == "completed" and
                run.get("conclusion") in ("success", "skipped"),
                "OTHER_APPLICABLE_EXACT_HEAD_WORKFLOW_NOT_GREEN")
    prs = pages("/commits/" + head + "/pulls", token)
    for pr in prs:
        if not pr.get("merged_at") or pr.get("base", {}).get("ref") != "main":
            continue
        live = json.loads(get(base + "/pulls/" + str(pr["number"]), token))
        if live.get("merge_commit_sha") != head and live.get("head", {}).get("sha") != head:
            continue
        reviews = pages("/pulls/" + str(pr["number"]) + "/reviews", token)
        reviewer = resolve_required_code_owner(REPOSITORY, pr_author=live["user"]["login"])
        decision = evaluate_required_review(live, rules, reviews, required_code_owner=reviewer)
        if decision["gate_state"] == "success":
            require(json.loads(get(base + "/branches/main", token))["commit"]["sha"] == head,
                    "MAIN_DRIFT_AFTER_ADMISSION")
            return {"state": "PRODUCTION_GOVERNANCE_ADMITTED", "source_head": head,
                    "review_id": decision["review_id"], "pr_number": pr["number"], "environment": ENVIRONMENT}
    raise ValueError("EXACT_MERGED_PR_OWNER_REVIEW_REQUIRED")


def binding(raw, pin, image):
    require(sha(raw) == pin, "INDEPENDENT_DEPLOYMENT_BINDING_PIN_REQUIRED")
    value = json.loads(raw)
    fields = {"schema", "repository", "origin", "docker_api", "daemon_id", "container_name",
              "state_volume", "config_directory", "config_sha256", "node_id", "manifest_sha256",
              "loopback_port", "source_head", "source_tree", "image_digest"}
    require(set(value) == fields and value["schema"] == "qikvrt-s1-linux-host-binding/v1" and
            value["repository"] == REPOSITORY and value["origin"] == ORIGIN,
            "EXACT_OWNER_HOST_BINDING_REQUIRED")
    url = urllib.parse.urlsplit(value["docker_api"])
    require(url.scheme == "https" and url.hostname and not url.username and not url.password and
            url.path in ("", "/") and not url.query and not url.fragment, "MUTUAL_TLS_REST_ORIGIN_REQUIRED")
    require(image == IMAGE + "@" + value["image_digest"] and
            re.fullmatch(r"sha256:[a-f0-9]{64}", value["image_digest"]), "EXACT_VERSIONED_IMAGE_REQUIRED")
    for key in ("source_head", "source_tree"):
        require(re.fullmatch(r"[a-f0-9]{40}", value[key]), "EXACT_SOURCE_REQUIRED")
    for key in ("config_sha256", "manifest_sha256"):
        require(re.fullmatch(r"[a-f0-9]{64}", value[key]), "EXACT_RUNTIME_PINS_REQUIRED")
    for key in ("container_name", "state_volume", "node_id", "daemon_id"):
        require(re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}", value[key]), "BOUNDED_HOST_IDENTITY_REQUIRED")
    directory = Path(value["config_directory"])
    require(directory.is_absolute() and str(directory).startswith("/etc/qikvrt/") and
            ".." not in directory.parts, "EXISTING_PRIVATE_HOST_CONFIGURATION_REQUIRED")
    require(type(value["loopback_port"]) is int and 1024 <= value["loopback_port"] <= 65535,
            "LOOPBACK_ROUTING_PORT_REQUIRED")
    return value


class Engine:
    def __init__(self, origin, ca, cert, key):
        for path in (ca, cert, key):
            require(Path(path).is_file() and not Path(path).is_symlink() and
                    Path(path).stat().st_mode & 0o777 == 0o600, "OWNER_ONLY_MTLS_FILES_REQUIRED")
        self.context = ssl.create_default_context(cafile=str(ca))
        self.context.load_cert_chain(str(cert), str(key))
        self.origin = urllib.parse.urlsplit(origin)

    def call(self, method, path, value=None, *, binary=False):
        connection = http.client.HTTPSConnection(self.origin.hostname, self.origin.port or 443,
                                                 context=self.context, timeout=120)
        try:
            body = json.dumps(value).encode() if value is not None else None
            headers = {"Content-Type": "application/json"}
            if method == "POST" and path.startswith("/v1.45/images/create?"):
                # Only the admitted owner daemon receives a short-lived,
                # package-read credential through Docker's native pull API.
                token = os.environ.get("GITHUB_TOKEN")
                if token:
                    auth = {"username": os.environ["GITHUB_ACTOR"], "password": token, "serveraddress": "ghcr.io"}
                    headers["X-Registry-Auth"] = base64.b64encode(json.dumps(auth).encode()).decode()
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(32 * 1024**2 + 1)
            require(len(raw) <= 32 * 1024**2, "BOUNDED_ENGINE_RESPONSE_REQUIRED")
            require(200 <= response.status < 300, "ENGINE_REST_HTTP_" + str(response.status))
            return json.loads(raw) if raw and not binary and not path.startswith("/v1.45/images/create?") else raw
        finally:
            connection.close()


def container_request(value, image):
    """One admitted specification for initial creation and unchanged recovery."""
    return {"Image": image, "User": "10001:10001",
        "Cmd": ["--config", "/run/qikvrt/config.json", "--manifest-sha256", value["manifest_sha256"]],
        "Labels": {"de.qikvrt.repository": REPOSITORY,
                   "de.qikvrt.binding-sha256": sha(json.dumps(value, sort_keys=True).encode())},
        "ExposedPorts": {"8080/tcp": {}},
        "HostConfig": {"ReadonlyRootfs": True, "CapDrop": ["ALL"],
            "SecurityOpt": ["no-new-privileges:true"], "Init": True,
            "RestartPolicy": {"Name": "unless-stopped"}, "ShmSize": 256 * 1024**2,
            "Tmpfs": {"/tmp": "rw,noexec,nosuid,size=768m,mode=1777"},
            "PortBindings": {"8080/tcp": [{"HostIp": "127.0.0.1", "HostPort": str(value["loopback_port"])}]},
            "Mounts": [{"Type": "volume", "Source": value["state_volume"], "Target": "/var/lib/qikvrt/node"},
                       {"Type": "bind", "Source": value["config_directory"], "Target": "/run/qikvrt", "ReadOnly": True}]}}


def existing_container(live, identifier, value, request):
    """Read-only admission of the same container; never inspect profile bytes."""
    config, host = live.get("Config", {}), live.get("HostConfig", {})
    require(live.get("Id") == identifier and
            all(config.get(key) == request[key] for key in ("Image", "User", "Cmd")) and
            all(config.get("Labels", {}).get(key) == pin for key, pin in request["Labels"].items()),
            "EXISTING_NODE_REPLACEMENT_REQUIRES_S1_MIGRATION")
    require(all(host.get(key) == expected for key, expected in request["HostConfig"].items()
                if key not in ("Mounts", "RestartPolicy")) and
            host.get("RestartPolicy", {}).get("Name") == "unless-stopped" and
            not host.get("Privileged") and host.get("NetworkMode", "default") in ("default", "bridge"),
            "EXISTING_CONTAINER_SECURITY_ROUTING_OR_RESTART_DRIFT")
    mounts = live.get("Mounts", [])
    require(len(mounts) == 2 and
            sum(m.get("Type") == "volume" and m.get("Name") == value["state_volume"] and
                m.get("Destination") == "/var/lib/qikvrt/node" and m.get("RW") is True for m in mounts) == 1 and
            sum(m.get("Type") == "bind" and m.get("Source") == value["config_directory"] and
                m.get("Destination") == "/run/qikvrt" and m.get("RW") is False for m in mounts) == 1,
            "EXISTING_PRIVATE_VOLUME_OR_CONFIGURATION_MOUNT_DRIFT")
    state = live.get("State", {})
    require(not any(state.get(key) for key in ("Paused", "Dead", "Restarting")) and
            ((state.get("Running") is True and state.get("Status") == "running") or
             (state.get("Running") is False and state.get("Status") in ("created", "exited"))),
            "EXISTING_CONTAINER_NOT_RESUMABLE")


def authenticated_linux_host(value, info):
    require(isinstance(info, dict) and info.get("OSType") == "linux" and
            info.get("ID") == value["daemon_id"], "AUTHENTICATED_LINUX_HOST_MISMATCH")


def host_identity(value, binding_sha256, engine):
    """One fixed mTLS GET; target pins are not installed-package evidence."""
    raw = engine.call("GET", "/v1.45/info", binary=True)
    authenticated_linux_host(value, json.loads(raw))
    return {"state": "AUTHENTICATED_LINUX_HOST_IDENTITY_VERIFIED",
            "scope": "HOST_IDENTITY_ONLY", "observed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "binding_sha256": binding_sha256, "daemon_id": value["daemon_id"], "os_type": "linux",
            "source_head": value["source_head"], "source_tree": value["source_tree"],
            "image_digest": value["image_digest"], "manifest_sha256": value["manifest_sha256"],
            "daemon_info_sha256": sha(raw), "checker_sha256": sha(Path(__file__).read_bytes()),
            "host_identity_verified": True, "host_package_verified": False,
            "public_production_verified": False}


def deploy(value, image, engine):
    """Create-only initial delivery, or resume the exact existing container."""
    info = engine.call("GET", "/v1.45/info")
    authenticated_linux_host(value, info)
    volume = engine.call("GET", "/v1.45/volumes/" + value["state_volume"])
    require(volume.get("Driver") == "local" and volume.get("Scope") == "local" and
            volume.get("Labels", {}).get("de.qikvrt.repository") == REPOSITORY and
            not volume.get("Options"), "EXISTING_PERSISTENT_OWNER_VOLUME_REQUIRED")
    existing = engine.call("GET", "/v1.45/containers/json?all=true&filters=" +
                           urllib.parse.quote(json.dumps({"name": ["^/" + value["container_name"] + "$"]})))
    require(len(existing) <= 1, "SINGLE_EXISTING_NODE_REQUIRED")
    request = container_request(value, image)
    if existing:
        identifier = existing[0]["Id"]
        require(re.fullmatch(r"[a-f0-9]{64}", identifier), "ENGINE_CONTAINER_ID_REQUIRED")
        live = engine.call("GET", "/v1.45/containers/" + identifier + "/json")
        require(live.get("Config", {}).get("Image") == image and
                live["Config"].get("Labels", {}).get("de.qikvrt.binding-sha256") == sha(json.dumps(value, sort_keys=True).encode()),
                "EXISTING_NODE_REPLACEMENT_REQUIRES_S1_MIGRATION")
        existing_container(live, identifier, value, request)
    else:
        engine.call("POST", "/v1.45/images/create?fromImage=" + urllib.parse.quote(image, safe=""))
    observed = engine.call("GET", "/v1.45/images/" + urllib.parse.quote(image, safe="") + "/json")
    require(image in observed.get("RepoDigests", []), "REMOTE_IMAGE_DIGEST_MISMATCH")
    labels = observed.get("Config", {}).get("Labels", {})
    require(labels.get("org.opencontainers.image.revision") == value["source_head"] and
            labels.get("de.qikvrt.source-tree") == value["source_tree"], "REMOTE_SOURCE_BINDING_MISMATCH")
    # Historical images have the Firefox-only contract. Native delivery must
    # declare its profile on the exact admitted image, never infer it from a
    # missing signing credential or silently change the private host config.
    profile = labels.get("de.qikvrt.terminal-profile", "firefox")
    require(profile in ("temdd", "firefox"), "DECLARED_IMAGE_TERMINAL_PROFILE_REQUIRED")
    if not existing:
        try:
            created = engine.call("POST", "/v1.45/containers/create?name=" + value["container_name"], request)
            identifier = created["Id"]
        except Exception:
            # An ambiguous create is read back once. It is never issued again.
            found = engine.call("GET", "/v1.45/containers/json?all=true&filters=" +
                                urllib.parse.quote(json.dumps({"name": ["^/" + value["container_name"] + "$"]})))
            require(len(found) == 1, "AMBIGUOUS_CREATE_REQUIRES_READBACK")
            identifier = found[0]["Id"]
            check = engine.call("GET", "/v1.45/containers/" + identifier + "/json")
            require(check.get("Config", {}).get("Labels") == request["Labels"] and
                    check.get("Config", {}).get("Image") == image, "AMBIGUOUS_CREATE_SUBJECT_MISMATCH")
    require(re.fullmatch(r"[a-f0-9]{64}", identifier), "ENGINE_CONTAINER_ID_REQUIRED")
    config_archive = engine.call("GET", "/v1.45/containers/" + identifier +
                                 "/archive?path=/run/qikvrt/config.json", binary=True)
    import io
    with tarfile.open(fileobj=io.BytesIO(config_archive), mode="r:*") as exported:
        files = [m for m in exported.getmembers() if m.isfile()]
        require(len(files) == 1 and files[0].uid == 10001 and files[0].gid == 10001 and
                files[0].mode == 0o600 and files[0].size < 65536, "PRIVATE_HOST_CONFIG_OWNERSHIP_REQUIRED")
        config_raw = exported.extractfile(files[0]).read()
    require(sha(config_raw) == value["config_sha256"], "HOST_CONFIG_DIGEST_MISMATCH")
    config = json.loads(config_raw)
    require(all(config.get(key) == value[key] for key in ("source_head", "source_tree", "node_id")) and
            config.get("source_repository") == REPOSITORY and config.get("host") == "0.0.0.0" and
            config.get("port") == 8080 and config.get("state_dir") == "/var/lib/qikvrt/node" and
            config.get("adapter") == "none" and config.get("terminal_profile") == profile,
            "HOST_NATIVE_CONFIGURATION_MISMATCH")
    package_archive = engine.call("GET", "/v1.45/containers/" + identifier +
                                  "/archive?path=/opt/qikvrt/MANIFEST.json", binary=True)
    with tarfile.open(fileobj=io.BytesIO(package_archive), mode="r:*") as exported:
        files = [m for m in exported.getmembers() if m.isfile()]
        require(len(files) == 1 and sha(exported.extractfile(files[0]).read()) == value["manifest_sha256"],
                "HOST_IMAGE_MANIFEST_PIN_MISMATCH")
    if existing:
        # Reobserve immediately before the sole effect. A concurrent start is
        # NOOP; changed storage/security is HOLD, never an update or recreation.
        live = engine.call("GET", "/v1.45/containers/" + identifier + "/json")
        existing_container(live, identifier, value, request)
        if live["State"]["Running"] is True:
            return {"state": "EXACT_EXISTING_CONTAINER_NOOP", "container_id": identifier,
                    **value, "terminal_profile": profile}
    try:
        engine.call("POST", "/v1.45/containers/" + identifier + "/start")
    except Exception:
        pass  # Only the authoritative GET below can establish start success.
    live = engine.call("GET", "/v1.45/containers/" + identifier + "/json")
    require(live.get("State", {}).get("Running") is True, "CONTAINER_START_NOT_OBSERVED")
    if existing:
        existing_container(live, identifier, value, request)
    waited, gap = 0, 1  # widening wait; last probe after 60 s
    while True:
        live = engine.call("GET", "/v1.45/containers/" + identifier + "/json")
        if existing:
            existing_container(live, identifier, value, request)
        state = live.get("State", {})
        require(state.get("Running") is True, "DEPLOYED_CONTAINER_EXITED")
        if state.get("Health", {}).get("Status") == "healthy":
            break
        require(state.get("Health", {}).get("Status") != "unhealthy", "DEPLOYED_CONTAINER_UNHEALTHY")
        if waited >= 60:
            raise ValueError("DEPLOYED_CONTAINER_HEALTH_NOT_OBSERVED")
        gap = min(gap, 60 - waited)
        time.sleep(gap)
        waited, gap = waited + gap, gap * 2
    result = "EXACT_EXISTING_CONTAINER_RESUMED_PENDING_PUBLIC_ACCEPTANCE" if existing else "CONTAINER_STARTED_PENDING_PUBLIC_ACCEPTANCE"
    return {"state": result, "container_id": identifier, **value, "terminal_profile": profile}


def public_readback(value, package):
    require(value["origin"] == ORIGIN, "EXACT_PRODUCT_ORIGIN_REQUIRED")
    observed = {}
    # Reuse the original observation GET before validating fresh durable state.
    for path in ("/api/activity", "/health", "/api/runtime", "/api/terminal", "/AI/"):
        raw = get(ORIGIN + path)
        observed[path] = {"status": 200, "sha256": sha(raw), "bytes": len(raw)}
        if path == "/api/runtime":
            runtime = json.loads(raw)
            require(all(runtime.get(key) == value[key] for key in
                        ("source_head", "source_tree", "manifest_sha256", "config_sha256", "node_id")),
                    "PUBLIC_RUNTIME_BINDING_MISMATCH")
            require(runtime.get("terminal_profile") == value.get("terminal_profile", "firefox"),
                    "PUBLIC_TERMINAL_PROFILE_MISMATCH")
        if path == "/api/terminal":
            terminal = json.loads(raw)
            require(terminal.get("state") == "NATIVE_TEMDD_READY" and
                    terminal.get("manifest_sha256") == value["manifest_sha256"], "PUBLIC_NATIVE_TERMINAL_NOT_READY")
    original = command("node", str(Path(package) / "tools/qikvrt_mesh_monitor_readback.mjs"),
                       "--self-host", str(package), ORIGIN, value["manifest_sha256"],
                       value["config_sha256"], value["node_id"], "none")
    return {"state": "EXACT_PUBLIC_CONTAINER_DELIVERY_VERIFIED", "source_head": value["source_head"],
            "source_tree": value["source_tree"], "image_digest": value["image_digest"],
            "origin": ORIGIN, "tls_hostname_validation": True, "http_readbacks": observed,
            "original_independent_readback_sha256": sha(original), "physical_iphone_verified": False,
            "native_multi_node_acceptance": False,
            "terminal_profile": value.get("terminal_profile", "firefox"),
            "firefox_acceptance_in_scope": value.get("terminal_profile", "firefox") == "firefox"}


def smoke_origin(inspected, network):
    """Use the running fixture's isolated bridge address, never a public route."""
    require(inspected.get("State", {}).get("Running") is True, "SMOKE_CONTAINER_EXITED")
    require(inspected.get("HostConfig", {}).get("NetworkMode") == network,
            "EXACT_INTERNAL_FIXTURE_NETWORK_REQUIRED")
    address = inspected.get("NetworkSettings", {}).get("Networks", {}).get(network, {}).get("IPAddress", "")
    try:
        value = ipaddress.IPv4Address(address)
    except ipaddress.AddressValueError:
        raise ValueError("INTERNAL_FIXTURE_IPV4_REQUIRED") from None
    require(any(value in ipaddress.IPv4Network(block) for block in
                ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")),
            "PRIVATE_INTERNAL_FIXTURE_ADDRESS_REQUIRED")
    return "http://" + str(value) + ":8080"



def firefox_image_admission(image, output):
    """Actual final-image minimum, signed Standard payload and restart gate."""
    output=Path(output).absolute();output.mkdir(parents=True,exist_ok=True)
    evidence=output/'firefox-extension';evidence.mkdir(mode=0o777);evidence.chmod(0o777)
    xpi='/usr/lib/firefox/distribution/extensions/qikvrt-ai-terminal@goldkelch.local.xpi'
    command('docker','run','--rm','--init','--network','none','--user','10001:10001','--read-only',
        '--env','HOME=/tmp','--cap-drop','ALL','--security-opt','no-new-privileges:true','--shm-size','256m',
        '--tmpfs','/tmp:rw,nosuid,size=768m,mode=1777',
        '--mount','type=bind,source='+str(evidence)+',target=/evidence',
        '--entrypoint','python3',image,'-B','/opt/qikvrt/tools/qikvrt_self_host.py',
        'firefox-extension-check','--extension-xpi',xpi,'--firefox-package','firefox','--output','/evidence')
    from tools import qikvrt_self_host as host
    result=json.loads((evidence/'extension-installation.json').read_bytes())
    require(result.get('strict_min_version')=='158.0' and host.firefox_release_minimum_satisfied(result.get('firefox_version_output','')),
        'FINAL_IMAGE_FIREFOX_BELOW_OWNER_MINIMUM')
    phases=result.get('profiles',{}).get('default_signing_policy',[])
    require(result.get('state')=='EXTENSION_ACTIVATION_AND_RESTART_VERIFIED' and
        result.get('signed_production_package_verified') is True and
        result.get('extension_activation_verified') is True and len(phases)==2 and
        all(host.firefox_production_extension_accepted(phase) for phase in phases),
        'FINAL_IMAGE_MOZILLA_SIGNED_ACTIVATION_REQUIRED')
    raw=command('docker','run','--rm','--network','none','--entrypoint','cat',image,xpi)
    require(sha(raw)==result.get('xpi_sha256'),'FINAL_IMAGE_SIGNED_XPI_READBACK_MISMATCH')
    return result

def smoke(image, output, terminal_profile="firefox"):
    """Real unprivileged container, independent S1 readback and durable restart."""
    output = Path(output).absolute()
    output.mkdir(parents=True, exist_ok=True)
    require(terminal_profile in ("temdd", "firefox"), "NATIVE_CONTAINER_PROFILE_REQUIRED")
    if terminal_profile == "firefox":
        firefox_image_admission(image, output)
    name = "qikvrt-s1-smoke-" + uuid.uuid4().hex[:16]
    config_volume, state_volume, network = name + "-config", name + "-state", name + "-net"
    manifest = json.loads(command("docker", "run", "--rm", "--network", "none", "--entrypoint", "cat", image,
                                  "/opt/qikvrt/MANIFEST.json"))
    pin = sha(command("docker", "run", "--rm", "--network", "none", "--entrypoint", "cat", image,
                      "/opt/qikvrt/MANIFEST.json"))
    if terminal_profile == "temdd":
        labels = json.loads(command("docker", "image", "inspect", "--format", "{{json .Config.Labels}}", image))
        require(labels.get("de.qikvrt.terminal-profile") == "temdd" and
                manifest.get("native_terminal_daemon_included") is True and
                "browser_runtime" not in manifest, "EXACT_NATIVE_ONLY_IMAGE_REQUIRED")
    config = {"schema": "qikvrt-self-host-config/v1", "node_id": "ci:s1-container", "adapter": "none",
              "source_head": manifest["source_head"], "source_tree": manifest["source_tree"],
              "source_repository": REPOSITORY, "state_dir": "/var/lib/qikvrt/node", "host": "0.0.0.0",
              "port": 8080, "terminal_port": 8771, "terminal_profile": terminal_profile, "subject_pr": 523,
              "terminal_token_file": "/run/qikvrt/terminal.token"}
    if terminal_profile == "firefox":
        config.update(browser_password_file="/run/qikvrt/browser.password",
                      novnc_port=6080, vnc_port=5900, display=":99")
    config_raw = json.dumps(config, sort_keys=True).encode()
    setup = ("import os,pathlib,secrets; p=pathlib.Path('/conf'); "
             "(p/'config.json').write_bytes(" + repr(config_raw) + "); "
             "(p/'terminal.token').write_text(secrets.token_hex(32)); " +
             ("(p/'browser.password').write_text(secrets.token_hex(4)); " if terminal_profile == "firefox" else "") +
             "[(os.chown(str(f),10001,10001),f.chmod(0o600)) for f in p.iterdir()]; "
             "os.chown('/state',10001,10001); os.chmod('/state',0o700)")
    try:
        command("docker", "volume", "create", config_volume)
        command("docker", "volume", "create", state_volume)
        command("docker", "network", "create", "--internal", network)
        command("docker", "run", "--rm", "--network", "none", "--user", "0:0", "--entrypoint", "python3",
                "--mount", "type=volume,source=" + config_volume + ",target=/conf",
                "--mount", "type=volume,source=" + state_volume + ",target=/state", image, "-c", setup)
        command("docker", "run", "-d", "--name", name, "--init", "--network", network,
                "--user", "10001:10001", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                "--shm-size", "256m", "--tmpfs", "/tmp:rw,noexec,nosuid,size=768m,mode=1777",
                "--mount", "type=volume,source=" + config_volume + ",target=/run/qikvrt,readonly",
                "--mount", "type=volume,source=" + state_volume + ",target=/var/lib/qikvrt/node",
                image, "--config", "/run/qikvrt/config.json", "--manifest-sha256", pin)
        inspected = json.loads(command("docker", "inspect", name))[0]
        write_receipt(output / "smoke-fixture-network.json", {
            "state":"ISOLATED_FIXTURE_NETWORK_OBSERVED", "running":inspected.get("State", {}).get("Running"),
            "network_mode":inspected.get("HostConfig", {}).get("NetworkMode"),
            "ports":inspected.get("NetworkSettings", {}).get("Ports"),
            "networks":{key:{"IPAddress":value.get("IPAddress")} for key,value in
                        inspected.get("NetworkSettings", {}).get("Networks", {}).items()},
            "scope":"DISPOSABLE_CI_FIXTURE_ONLY", "public_production_verified":False})
        origin = smoke_origin(inspected, network)
        def ready():
            waited, gap = 0, 1  # widening wait; last probe after 60 s
            while True:
                state = json.loads(command("docker", "inspect", name))[0]["State"]
                require(state.get("Running"), "SMOKE_CONTAINER_EXITED")
                try:
                    terminal = json.loads(get(origin + "/api/terminal"))
                    if terminal.get("state") == "NATIVE_TEMDD_READY":
                        return terminal
                except (OSError, ValueError):
                    pass
                if waited >= 60:
                    raise ValueError("SMOKE_READINESS_TIMEOUT")
                gap = min(gap, 60 - waited)
                time.sleep(gap)
                waited, gap = waited + gap, gap * 2
        before = ready()
        observation = get(origin + "/api/activity")
        observed = json.loads(observation)
        require(observed.get("replication", {}).get("source_head") == manifest["source_head"] and
                observed.get("replication", {}).get("source_tree") == manifest["source_tree"],
                "INITIAL_OBSERVATION_SOURCE_BINDING_REQUIRED")
        (output / "smoke-initial-observation.json").write_bytes(observation)
        package = output / "public-package"
        command("docker", "cp", name + ":/opt/qikvrt", str(package))
        def readback(phase):
            try:
                original = command("node", str(package / "tools/qikvrt_mesh_monitor_readback.mjs"), "--self-host",
                                   str(package), origin, pin, sha(config_raw), config["node_id"], "none")
            except subprocess.CalledProcessError as error:
                # This disposable fixture contains synthetic configuration only.
                (output / ("smoke-readback-" + phase + ".stdout")).write_bytes((error.output or b"")[-30000:])
                (output / ("smoke-readback-" + phase + ".stderr")).write_bytes((error.stderr or b"")[-30000:])
                raise
            (output / ("smoke-readback-" + phase + ".stdout")).write_bytes(original[-30000:])
            return original
        first = readback("before-restart")
        require(b'data-qikvrt-source="node"' in get(origin + "/AI/"), "ACTUAL_TERMINAL_ENTRY_REQUIRED")
        command("docker", "restart", name)
        after = ready()
        second = readback("after-restart")
        require(before["ledger_id"] == after["ledger_id"], "DURABLE_LEDGER_ID_RESTART_MISMATCH")
        return {"state": "CONTAINER_SMOKE_AND_RESTART_VERIFIED", "source_head": manifest["source_head"],
                "source_tree": manifest["source_tree"], "manifest_sha256": pin, "image": image,
                "before_readback_sha256": sha(first), "after_readback_sha256": sha(second),
                "ledger_identity_preserved": True, "existing_native_event_restart_tests_required": True,
                "terminal_profile": terminal_profile, "firefox_acceptance_in_scope": terminal_profile == "firefox",
                "public_production_verified": False}
    except Exception:
        # Synthetic CI fixture only; no production logs/state are captured.
        logs = subprocess.run(["docker", "logs", name], capture_output=True, timeout=30)
        (output / "smoke-fixture-failure.log").write_bytes((logs.stdout + logs.stderr)[-30000:])
        raise
    finally:
        # Delete only this invocation's disposable fixture resources.
        for argv in (("docker", "rm", "-f", name), ("docker", "network", "rm", network),
                     ("docker", "volume", "rm", config_volume, state_volume)):
            subprocess.run(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)


def execute(args):
    operation = args.operation.removeprefix("container-")
    if operation == "tool-prepare":
        result = tool_prepare(args.root, args.output, args.tool_archive)
    elif operation == "artifact-split":
        result = artifact_split(args.carrier_archive, args.output, args.transport_sha256)
    elif operation == "artifact-join":
        result = artifact_join(args.root, args.output, args.manifest_sha256, args.transport_sha256)
    elif operation == "context":
        result = context(args.root, args.output)
    elif operation == "carrier":
        expected = json.loads((args.root / "runtime/self-host/CONTAINER_CARRIER.json").read_bytes())
        with tempfile.TemporaryDirectory() as temporary:
            archive = args.carrier_archive or Path(temporary) / "original-delivery.zip"
            if not args.carrier_archive:
                # Retention-independent source first: a committed parts directory is
                # reassembled to the exact pinned ZIP and gated by the same
                # archive_sha256 pin (artifact_join re-reads and re-verifies every
                # part and the total). This removes the dependency on a GitHub
                # Actions artifact that expires after its retention window. Only if
                # no committed parts exist do we fall back to the original REST
                # download. Either way carrier_import below re-verifies every pin.
                committed_parts = args.root / "runtime/self-host/carrier-parts"
                if (committed_parts / "PARTS.json").is_file():
                    artifact_join(committed_parts, archive,
                                  sha((committed_parts / "PARTS.json").read_bytes()),
                                  expected["archive_sha256"])
                else:
                    try:
                        carrier_download(expected, archive)
                    except (OSError, ValueError) as exc:
                        # The pinned original artifact is gone/expired (e.g. HTTP 404)
                        # and no committed parts are present. Fail with an actionable
                        # HOLD instead of an opaque transport error, without touching
                        # any integrity pin.
                        raise ValueError(
                            "ORIGINAL_CARRIER_UNAVAILABLE_REPRODUCE_AND_REPIN: pinned "
                            "artifact_id=%s run_id=%s is not retrievable; commit "
                            "runtime/self-host/carrier-parts/ (container-artifact-split of the "
                            "%d-byte ZIP sha256:%s) for a retention-independent source, or "
                            "re-produce the carrier and re-pin runtime/self-host/CONTAINER_CARRIER.json"
                            % (expected["artifact_id"], expected["run_id"],
                               expected["archive_bytes"], expected["archive_sha256"])) from exc
            result = carrier_import(expected, archive, args.output)
            if getattr(args, "carrier_oci_archive", None):
                result["original_archive_oci"] = carrier_archive(expected, archive, args.carrier_oci_archive)
    elif operation == "carrier-archive-check":
        expected = json.loads((args.root / "runtime/self-host/CONTAINER_CARRIER.json").read_bytes())
        result = carrier_archive_check(expected, args.oci_archive)
    elif operation == "oci-check":
        result = oci(args.oci_archive, args.expected_head, args.expected_tree)
        if args.second_oci_archive:
            second = oci(args.second_oci_archive, args.expected_head, args.expected_tree)
            result["independent_rebuild_digest_equal"] = result["image_digest"] == second["image_digest"]
            result["independent_rebuild"] = second
            if not result["independent_rebuild_digest_equal"]:
                result["state"] = "HOLD_INDEPENDENT_OCI_REBUILD_DIGEST_MISMATCH"
                result["cause"] = "INDEPENDENT_OCI_REBUILD_DIGEST_MISMATCH"
                first = dict(result)
                result["first_build"], result["second_build"] = first, second
                result["differing_fields"] = sorted(key for key in second if first.get(key) != second[key])
                result["public_production_verified"] = False
                write_receipt(args.receipt, result)
                raise ValueError("INDEPENDENT_OCI_REBUILD_DIGEST_MISMATCH")
    elif operation == "smoke":
        result = smoke(args.image, args.output, getattr(args, "terminal_profile", "firefox"))
    elif operation == "production-gate":
        result = production_gate(args.expected_head)
    elif operation == "host-identity":
        require(args.production_binding is not None and args.receipt is not None,
                "PRIVATE_HOST_BINDING_AND_NEW_RECEIPT_REQUIRED")
        require(not os.path.lexists(args.receipt), "CREATE_ONLY_HOST_IDENTITY_RECEIPT_REQUIRED")
        value = binding(args.production_binding.read_bytes(), args.binding_sha256, args.image)
        require(re.fullmatch(r"[a-f0-9]{40}", args.expected_head or "") and
                re.fullmatch(r"[a-f0-9]{40}", args.expected_tree or "") and
                re.fullmatch(r"[a-f0-9]{64}", args.manifest_sha256 or ""),
                "INDEPENDENT_HOST_IDENTITY_TARGET_REQUIRED")
        require((value["source_head"], value["source_tree"], value["manifest_sha256"]) ==
                (args.expected_head, args.expected_tree, args.manifest_sha256),
                "HOST_IDENTITY_TARGET_MISMATCH")
        result = host_identity(value, args.binding_sha256,
                               Engine(value["docker_api"], args.ca_file, args.cert_file, args.key_file))
    elif operation == "deploy":
        value = binding(args.production_binding.read_bytes(), args.binding_sha256, args.image)
        production_gate(value["source_head"])
        result = deploy(value, args.image, Engine(value["docker_api"], args.ca_file, args.cert_file, args.key_file))
    elif operation == "readback":
        result = public_readback(json.loads(args.production_binding.read_bytes()), args.root)
    else:
        raise ValueError("UNKNOWN_CONTAINER_OPERATION")
    return write_receipt(args.receipt, result, create_only=operation == "host-identity")


