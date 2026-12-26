# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Read-only, two-source knowledge projection. Never fetch or execute source text."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import time

SCHEMA = "qikvrt-wise-web/1"
CHANNELS = {"REGULAR_WEB", "DARK_WEB"}
CHECKS = {"rights", "license", "privacy", "security", "provenance", "public_release"}
LIMIT = 262144
AUTHORITY = "ingolf-lohmann/qik-vrt"


def require(condition):
    if not condition:
        raise ValueError("WISE_WEB_ADMISSION_REQUIRED")


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def pinned(raw, pin):
    require(len(raw) <= LIMIT and sha256(raw).hexdigest() == pin)
    obj = json.loads(raw.decode("utf-8"))
    require(type(obj) is dict and encode(obj) == raw)  # Reject duplicate keys too.
    return obj


def hex_id(value, size=64):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{%d}" % size, value))


def validate(graph, now):
    require(set(graph) == {"schema", "subject", "issued", "expires", "claims"})
    require(graph["schema"] == SCHEMA)
    issued, expires = graph["issued"], graph["expires"]
    require(type(issued) is type(expires) is int and issued <= now < expires <= issued + 3600)
    subject = graph["subject"]
    require(type(subject) is dict and set(subject) == {
        "repository", "head", "tree", "version", "state_sha256", "receipt_sha256"})
    require(subject["repository"] == AUTHORITY)
    for field in ("head", "tree"):
        hex_id(subject[field], 40)
    for field in ("state_sha256", "receipt_sha256"):
        hex_id(subject[field])
    require(type(subject["version"]) is int and subject["version"] >= 1)
    claims = graph["claims"]
    require(type(claims) is list and 1 <= len(claims) <= 64)
    seen = set()
    for item in claims:
        require(type(item) is dict and set(item) == {"claim", "sources"})
        claim = item["claim"]
        require(isinstance(claim, str) and claim.isprintable() and 1 <= len(claim) <= 400)
        key = " ".join(claim.casefold().split())
        require(key and key not in seen)
        seen.add(key)
        sources = item["sources"]
        require(type(sources) is list and 2 <= len(sources) <= 16)
        hashes, origins, channels = set(), set(), set()
        for row in sources:
            require(type(row) is dict and set(row) == {
                "channel", "origin_sha256", "excerpt_sha256", "observed", "stance"})
            for field, unique in (("origin_sha256", origins), ("excerpt_sha256", hashes)):
                hex_id(row[field])
                require(row[field] not in unique)
                unique.add(row[field])
            require(type(row["observed"]) is int and 0 < row["observed"] <= issued)
            require(row["stance"] in ("SUPPORT", "DISPUTE", "UNCERTAIN"))
            channels.add(row["channel"])
        require(channels == CHANNELS)


def project(raw, approved_sha256, subject):
    """Private Twin-side operation. Pin comes from the independent release review."""
    graph = pinned(raw, approved_sha256)
    require(graph["subject"] == subject)
    checks = graph.pop("checks")
    require(type(checks) is dict and set(checks) == CHECKS and all(v is True for v in checks.values()))
    for item in graph["claims"]:
        for row in item["sources"]:
            excerpt = row.pop("excerpt")
            require(isinstance(excerpt, str) and 1 <= len(excerpt.strip()) <= 4096)
            require(sha256(excerpt.encode()).hexdigest() == row["excerpt_sha256"])
    validate(graph, time.time())
    return encode(graph)


def query(question, tokenize, head):
    """The public container receives only a reviewed projection, never the Twin store."""
    base = dict(schema=SCHEMA, effect_ack_done=False, independently_verified=False,
                published=False, evidence_class="DOCUMENTARY_POSITIONS")
    try:
        folder = Path(os.environ["QIKVRT_WISE_WEB_DIR"])
        require(folder.is_absolute())
        with (folder / "projection.json").open("rb") as stream:
            graph = pinned(stream.read(LIMIT + 1), os.environ["QIKVRT_WISE_WEB_SHA256"])
        validate(graph, time.time())
        subject = graph["subject"]
        require(subject["head"] == head and subject["tree"] == os.environ["QIKVRT_SOURCE_TREE"])
        # Independently maintained read-only current binding. Re-read on every request.
        with (folder / "current.json").open("rb") as stream:
            require(stream.read(1025) == encode(subject))
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return dict(base, status="HOLD_WISE_WEB", claims=[])
    terms = tokenize(question)
    results = []
    for item in graph["claims"]:
        score = len(terms & tokenize(item["claim"]))
        if score:
            stances = {s["stance"] for s in item["sources"]}
            status = ("CONFLICT" if {"SUPPORT", "DISPUTE"} <= stances else
                      "UNCERTAIN" if "UNCERTAIN" in stances else
                      "DISPUTED" if "DISPUTE" in stances else "CONCORDANT")
            results.append((score, dict(item, assessment=status)))
    results.sort(key=lambda pair: -pair[0])
    return dict(base, subject=subject, issued=graph["issued"], expires=graph["expires"],
                status="EVIDENCE_ONLY" if results else "NOT_ENOUGH_EVIDENCE",
                claims=[item for _, item in results[:5]], total_matches=len(results))
