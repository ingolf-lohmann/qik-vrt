#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT IaC build-input integrity checker — read-only, fail-closed.

Why
---
The universal-terminal Dockerfile builds the runnable virtual Mega ST / MC68000
runtime and the Firefox gateway ("Wise Web"). A build input referenced by the
Dockerfile but absent from the repository tree breaks `docker build` silently
on the VPS — exactly the "lost build input" that was found on 2026-12-22
(src/cloud_transputer/m68k_contract_probe.c and
policy/QIKVRT_CLOUD_TRANSPUTER_V1.json, present at commit d003251a, missing from
main). This tool catches that class statically.

What it checks
--------------
1. COPY sources (excluding `COPY --from=` stage copies and the whole-context
   `.`): each build-context path must exist in the repository.
2. In-image repo reads: any path under the image repo root (default
   `/opt/qikvrt/`, established by `COPY . /opt/qikvrt`) referenced anywhere in
   the Dockerfile must exist in the repository, mapped back to a repo-relative
   path. This catches files read by RUN steps (e.g. the validated policy JSON).

It is strictly read-only: it parses text and stats files. It never builds,
runs, or writes. Passing it does NOT prove the image builds or runs — it proves
the referenced inputs are present. Exit 0 = all inputs present, 2 = missing.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

DEFAULT_DOCKERFILE = "deploy/universal-terminal/Dockerfile"
DEFAULT_IMAGE_ROOT = "/opt/qikvrt"

_COPY_FLAG = re.compile(r"^--(from|chown|chmod|link)\b")


def _tokenize_copy(line):
    """Return the source tokens of a COPY instruction (exclude flags + dest).

    Supports `COPY a b c dest` and ignores `COPY --from=...` entirely (handled
    by the caller). JSON-array form `COPY ["a","dest"]` is parsed too.
    """
    rest = line[len("COPY"):].strip()
    if rest.startswith("["):
        try:
            arr = json.loads(rest)
        except ValueError:
            return []
        parts = [str(x) for x in arr]
    else:
        parts = rest.split()
    parts = [p for p in parts if not _COPY_FLAG.match(p)]
    if len(parts) < 2:
        return []
    return parts[:-1]  # all but destination


def referenced_inputs(dockerfile_text, image_root=DEFAULT_IMAGE_ROOT):
    """Return (copy_sources, image_reads) as sorted lists of repo-relative paths.

    copy_sources: build-context paths from COPY (not --from, not the bare `.`).
    image_reads: paths under image_root referenced anywhere, mapped to
    repo-relative (image_root stripped).
    """
    copy_sources = set()
    # Join line continuations so a COPY spanning backslash-newlines is one line.
    joined = re.sub(r"\\\s*\n", " ", dockerfile_text)
    for raw in joined.splitlines():
        line = raw.strip()
        if not line.upper().startswith("COPY"):
            continue
        if re.match(r"COPY\s+--from=", line):
            continue
        for src in _tokenize_copy(line):
            if src in (".", "./") or src.startswith("/"):
                continue  # whole-context or absolute dest-like; not a file check
            copy_sources.add(src.lstrip("./"))

    image_reads = set()
    root = image_root.rstrip("/") + "/"
    for m in re.finditer(re.escape(root) + r"([A-Za-z0-9_][A-Za-z0-9_./-]*\.[A-Za-z0-9]+)", dockerfile_text):
        rel = m.group(1)
        # ignore paths created at build time under runtime/ outputs
        image_reads.add(rel)
    return sorted(copy_sources), sorted(image_reads)


def check(repo_root, dockerfile_rel=DEFAULT_DOCKERFILE, image_root=DEFAULT_IMAGE_ROOT):
    dockerfile_path = os.path.join(repo_root, dockerfile_rel)
    with open(dockerfile_path, "r", encoding="utf-8") as fh:
        text = fh.read()
    copy_sources, image_reads = referenced_inputs(text, image_root=image_root)

    results = []
    missing = []
    for rel in copy_sources:
        present = os.path.exists(os.path.join(repo_root, rel))
        results.append({"kind": "copy_source", "path": rel, "present": present})
        if not present:
            missing.append(rel)
    for rel in image_reads:
        full = os.path.join(repo_root, rel)
        present = os.path.exists(full)
        # Only flag as missing if it is a tracked-source-looking path that the
        # build reads; build-time outputs under runtime/ are produced in-image.
        results.append({"kind": "image_read", "path": rel, "present": present})
        if not present and not rel.startswith("runtime/"):
            missing.append(rel)

    verdict = "OK" if not missing else "MISSING_INPUTS"
    return {
        "dockerfile": dockerfile_rel,
        "image_root": image_root,
        "verdict": verdict,
        "missing": sorted(set(missing)),
        "checked": results,
        "read_only": True,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only IaC build-input integrity checker.")
    ap.add_argument("--repo-root", default=os.getcwd())
    ap.add_argument("--dockerfile", default=DEFAULT_DOCKERFILE)
    ap.add_argument("--image-root", default=DEFAULT_IMAGE_ROOT)
    args = ap.parse_args(argv)
    report = check(args.repo_root, dockerfile_rel=args.dockerfile, image_root=args.image_root)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "OK" else 2


if __name__ == "__main__":
    sys.exit(main())
