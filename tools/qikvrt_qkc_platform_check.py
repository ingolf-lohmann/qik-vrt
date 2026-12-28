#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Commercial use is not licensed without a separate written agreement from the rights holder.
"""Empirical check of the QKC1 C core on the machine this runs on.

Builds src/qkc.c with the platform's own C compiler, codes a fixed input and
requires the exact bytes of the Python specification; then decodes the
specification's output. Prints one JSON line with platform, compiler and hashes.
Exit 0 only if both directions are bit-identical."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
os.environ["QIKVRT_QKC_PURE"] = "1"
import qikvrt_codec as C  # noqa: E402


def compiler() -> list[str]:
    for name in (os.environ.get("CC"), "cc", "gcc", "clang"):
        if name and shutil.which(name):
            return [name]
    raise SystemExit("QKC_PLATFORM_NO_C_COMPILER")


def main() -> int:
    data = (ROOT / "AI").read_bytes()[:20000]
    reference = C.compress(data, order=4)
    cc = compiler()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:  # Windows may still lock qkc.exe
        d = pathlib.Path(d)
        exe = d / ("qkc.exe" if os.name == "nt" else "qkc")
        build = [*cc, "-std=c90", "-pedantic-errors", "-Wall", "-Wextra", "-Werror", "-O2",
                 # the Microsoft C runtime marks the standard fopen deprecated
                 *(["-D_CRT_SECURE_NO_WARNINGS"] if os.name == "nt" else []),
                 "-I" + str(ROOT / "include"), str(ROOT / "src/qkc.c"), str(ROOT / "src/qkc_cli.c"), "-o", str(exe)]
        subprocess.run(build, check=True)
        version = subprocess.run([*cc, "--version"], capture_output=True, text=True).stdout.splitlines()[0]
        target = subprocess.run([*cc, "-dumpmachine"], capture_output=True, text=True).stdout.strip()
        (d / "in").write_bytes(data)
        (d / "ref").write_bytes(reference)
        subprocess.run([str(exe), "compress", str(d / "in"), str(d / "out"), "4"], check=True)
        subprocess.run([str(exe), "decompress", str(d / "ref"), str(d / "back")], check=True)
        out, back = (d / "out").read_bytes(), (d / "back").read_bytes()
    result = {
        "schema": "qikvrt_qkc_platform_check_v1",
        "system": platform.system(), "machine": platform.machine(), "processor": platform.processor(),
        "byteorder": sys.byteorder, "compiler": version, "code_target": target,
        "input_sha256": hashlib.sha256(data).hexdigest(),
        "specification_sha256": hashlib.sha256(reference).hexdigest(),
        "native_sha256": hashlib.sha256(out).hexdigest(),
        "encode_bit_identical": out == reference, "decode_lossless": back == data,
    }
    print("QKC_PLATFORM " + json.dumps(result, sort_keys=True))
    return 0 if result["encode_bit_identical"] and result["decode_lossless"] else 1


if __name__ == "__main__":
    sys.exit(main())
