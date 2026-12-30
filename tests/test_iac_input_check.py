#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only IaC build-input integrity checker."""
import importlib.util
import os
import tempfile
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOL = os.path.join(_HERE, "..", "tools", "qikvrt_iac_input_check.py")
_spec = importlib.util.spec_from_file_location("qikvrt_iac_input_check", _TOOL)
ic = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ic)

_DF = """FROM debian:bookworm-slim AS b
COPY deploy/x/a.c /src/a.c
COPY src/cloud_transputer/m68k_contract_probe.c /src/p.c
FROM debian:bookworm-slim
COPY . /opt/qikvrt
COPY --from=b /out/bin /usr/local/bin/bin
RUN python3 - <<'PY'\nimport json; json.load(open('/opt/qikvrt/policy/X.json'))\nPY
"""


def _mkrepo(files):
    d = tempfile.mkdtemp()
    for rel in files:
        full = os.path.join(d, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write("x")
    dfdir = os.path.join(d, "deploy", "universal-terminal")
    os.makedirs(dfdir, exist_ok=True)
    with open(os.path.join(dfdir, "Dockerfile"), "w", encoding="utf-8") as fh:
        fh.write(_DF)
    return d


class ParseTests(unittest.TestCase):
    def test_copy_sources_exclude_from_and_dot(self):
        cs, reads = ic.referenced_inputs(_DF)
        self.assertIn("deploy/x/a.c", cs)
        self.assertIn("src/cloud_transputer/m68k_contract_probe.c", cs)
        self.assertNotIn(".", cs)
        self.assertFalse(any(s.startswith("/out") for s in cs))  # --from excluded

    def test_image_reads_mapped_to_repo_relative(self):
        cs, reads = ic.referenced_inputs(_DF)
        self.assertIn("policy/X.json", reads)


class CheckTests(unittest.TestCase):
    def test_all_present_is_ok(self):
        repo = _mkrepo([
            "deploy/x/a.c",
            "src/cloud_transputer/m68k_contract_probe.c",
            "policy/X.json",
        ])
        r = ic.check(repo)
        self.assertEqual(r["verdict"], "OK", r["missing"])
        self.assertEqual(r["missing"], [])

    def test_missing_copy_source_detected(self):
        repo = _mkrepo(["deploy/x/a.c", "policy/X.json"])  # probe.c missing
        r = ic.check(repo)
        self.assertEqual(r["verdict"], "MISSING_INPUTS")
        self.assertIn("src/cloud_transputer/m68k_contract_probe.c", r["missing"])

    def test_missing_image_read_policy_detected(self):
        repo = _mkrepo([
            "deploy/x/a.c",
            "src/cloud_transputer/m68k_contract_probe.c",
        ])  # policy/X.json missing
        r = ic.check(repo)
        self.assertEqual(r["verdict"], "MISSING_INPUTS")
        self.assertIn("policy/X.json", r["missing"])

    def test_runtime_outputs_not_flagged(self):
        # a /opt/qikvrt/runtime/... path is produced in-image, not a repo input
        df = "FROM x\nCOPY . /opt/qikvrt\nRUN ls /opt/qikvrt/runtime/firefox-release/app.ini\n"
        d = tempfile.mkdtemp()
        dfd = os.path.join(d, "deploy", "universal-terminal")
        os.makedirs(dfd)
        with open(os.path.join(dfd, "Dockerfile"), "w", encoding="utf-8") as fh:
            fh.write(df)
        r = ic.check(d)
        self.assertEqual(r["verdict"], "OK", r["missing"])


class RealRepoTests(unittest.TestCase):
    def test_real_universal_terminal_dockerfile_inputs_present(self):
        repo = os.path.join(_HERE, "..")
        df = os.path.join(repo, "deploy", "universal-terminal", "Dockerfile")
        if not os.path.exists(df):
            self.skipTest("universal-terminal Dockerfile not present")
        r = ic.check(repo)
        # After restoration of the two inputs this must be OK.
        self.assertEqual(r["verdict"], "OK", "missing: %s" % r["missing"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
