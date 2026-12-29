#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Check the files of this record against SPECIFICATION_MANIFEST.json.

usage: python3 verify_package.py [directory]     (default: the directory of this script)
Works on the flat file set as downloaded from Zenodo and inside the repository.
Exit 0 only if every listed file is present with its size and SHA-256.
"""
import hashlib
import json
import pathlib
import sys

here = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else __file__).resolve()
here = here if here.is_dir() else here.parent
manifest = json.loads((here / "SPECIFICATION_MANIFEST.json").read_text(encoding="utf-8"))
bad = []
for entry in manifest["files"]:
    flat, inside = here / entry["name"], here.parents[1] / entry["repository_path"]
    path = flat if flat.is_file() else inside
    if not path.is_file():
        bad.append(entry["name"] + ": missing")
        continue
    data = path.read_bytes()
    if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
        bad.append(entry["name"] + ": differs")
print(json.dumps({"files": len(manifest["files"]), "problems": bad}))
sys.exit(1 if bad else 0)
