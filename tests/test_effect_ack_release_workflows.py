#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Offline structural regression tests for EFFECT_ACK release workflows."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import re
import subprocess
import tempfile
import textwrap
import unittest
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]
RESERVE = ROOT / ".github/workflows/qikvrt_zenodo_reserve.yml"
FINALIZE = ROOT / ".github/workflows/qikvrt_effect_ack_finalize.yml"
GENERAL_CI = ROOT / ".github/workflows/qikvrt_ci.yml"
ADAPTIVE_RUNTIME = ROOT / ".github/workflows/qikvrt_adaptive_runtime.yml"
MARKER = ROOT / "release/effect-ack-universality-request.json"
SCHEMA = ROOT / "policy/qikvrt-effect-ack-release-request.schema.json"
MARKER_PATH = "release/effect-ack-universality-request.json"
RESERVE_BRANCH = "automation/effect-ack-universality-reserve-20260722"
FINALIZE_BRANCH = "automation/effect-ack-universality-finalize-20260722"


def run_git(root: pathlib.Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-C", os.fspath(root), *arguments],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout.strip()


def embedded_python_for_step(workflow: str, step_name: str) -> str:
    start = workflow.index(f"      - name: {step_name}")
    end = workflow.index("\n      - name:", start + 1)
    block = workflow[start:end]
    match = re.search(r"python -B - <<'PY'\n(.*?)\n\s*PY(?:\n|$)", block, re.S)
    if match is None:
        raise AssertionError(f"workflow step has no embedded Python: {step_name}")
    lines = match.group(1).splitlines()
    indentation = min(
        len(line) - len(line.lstrip()) for line in lines if line.strip()
    )
    return "\n".join(
        line[indentation:] if line.strip() else "" for line in lines
    )


class EffectAckReleaseWorkflowTests(unittest.TestCase):
    maxDiff = None

    def test_inert_marker_binds_schema_and_canonical_payload(self) -> None:
        marker = json.loads(MARKER.read_text(encoding="utf-8"))
        json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(marker["state"], "inactive")
        self.assertEqual(marker["confirm"], "NOT_AUTHORIZED")
        self.assertEqual(marker["release"]["expected_source_commit"], "0" * 40)
        self.assertEqual(marker["release"]["expected_source_tree"], "0" * 40)
        self.assertEqual(
            marker["schema_sha256"], hashlib.sha256(SCHEMA.read_bytes()).hexdigest()
        )
        supplied = marker.pop("authorization_payload_sha256")
        canonical = json.dumps(
            marker, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
        self.assertEqual(supplied, hashlib.sha256(canonical).hexdigest())

    def test_exact_branch_filters_and_no_interactive_or_main_trigger(self) -> None:
        reserve = RESERVE.read_text(encoding="utf-8")
        finalize = FINALIZE.read_text(encoding="utf-8")
        self.assertIn(f"      - {RESERVE_BRANCH}\n", reserve)
        self.assertNotIn(FINALIZE_BRANCH, reserve.split("permissions:", 1)[0])
        self.assertIn(f"      - {FINALIZE_BRANCH}\n", finalize)
        self.assertNotIn(RESERVE_BRANCH, finalize.split("permissions:", 1)[0])
        for text in (reserve, finalize):
            trigger = text.split("permissions:", 1)[0]
            self.assertNotRegex(trigger, r"(?m)^\s*- main\s*$")
            self.assertNotIn("workflow_dispatch", text)
            self.assertNotIn("repository_dispatch", text)
            self.assertNotRegex(text, r"(?m)^\s*environment\s*:")

        general_ci = GENERAL_CI.read_text(encoding="utf-8")
        self.assertIn(f"      - {RESERVE_BRANCH}\n", general_ci)
        self.assertIn(f"      - {FINALIZE_BRANCH}\n", general_ci)

    def test_effect_boundaries_and_secret_wiring(self) -> None:
        for path in (RESERVE, FINALIZE):
            text = path.read_text(encoding="utf-8")
            lowered = text.lower()
            self.assertNotIn("datatracker.ietf.org", lowered)
            self.assertNotIn("gh release", lowered)
            self.assertNotIn("--token", lowered)
            secret_expressions = re.findall(
                r"\$\{\{\s*secrets\.[A-Za-z0-9_]+\s*\}\}", text
            )
            self.assertTrue(secret_expressions)
            self.assertEqual(
                set(secret_expressions), {"${{ secrets.ZENODO_ACCESS_TOKEN }}"}
            )
        reserve = RESERVE.read_text(encoding="utf-8")
        finalize = FINALIZE.read_text(encoding="utf-8")
        self.assertIn('release_path = "/releases/tags/"', finalize)
        self.assertIn('api("GET", release_path, missing_ok=True)', finalize)
        self.assertIn('"github_release_object_absence_verified": True', finalize)
        self.assertNotRegex(
            finalize,
            r'api\("(?:POST|PATCH|PUT|DELETE)",\s*(?:release_path|"/releases)',
        )
        self.assertIn(
            ".qikvrt/release/effect-ack-universality/zenodo-reservation.json",
            reserve,
        )
        self.assertIn(
            ".qikvrt/release/effect-ack-universality/zenodo-finalization.json",
            finalize,
        )
        self.assertIn("tools/qikvrt_build_zenodo_manifest.py", finalize)
        self.assertIn(
            "--manifest .qikvrt/release/effect-ack-universality/zenodo-final-manifest.json",
            finalize,
        )
        self.assertIn("--source-commit \"$SOURCE_COMMIT\"", finalize)
        self.assertIn("--source-tree \"$SOURCE_TREE\"", finalize)
        self.assertNotRegex(reserve, r"runner\.temp[^\n]*zenodo-reservation")
        self.assertNotRegex(finalize, r"runner\.temp[^\n]*zenodo-finalization")

    def test_finalize_binds_reserved_software_doi_before_publication(self) -> None:
        finalize = FINALIZE.read_text(encoding="utf-8")
        build = finalize.index(
            "Build deterministic exact-tree software archive and final manifest"
        )
        bind = finalize.index(
            "Bind reserved software DOI into transient metadata and revalidate"
        )
        publish = finalize.index(
            "Finalize both Zenodo depositions through the hash-bound client"
        )
        self.assertLess(build, bind)
        self.assertLess(bind, publish)
        block = finalize[bind:publish]
        self.assertIn(
            'reserved_doi = manifest.get("reserved_dois", {}).get("software")',
            block,
        )
        self.assertIn(
            'reservation.get("software", {}).get("doi") != reserved_doi',
            block,
        )
        self.assertIn('if metadata.get("doi") is not None:', block)
        self.assertIn('prefix = "Reserved DOI for this software version:"', block)
        self.assertIn("normalized = validate_manifest(manifest, root, final=True)", block)
        self.assertIn("verified = verify_manifest_files(", block)
        self.assertIn("_validate_final_dois(normalized, reservation, verified)", block)
        self.assertNotIn("10.5281/zenodo.", block)

    def test_reserved_software_doi_binding_executes_idempotently_and_fail_closed(
        self,
    ) -> None:
        step = "Bind reserved software DOI into transient metadata and revalidate"
        source = embedded_python_for_step(
            FINALIZE.read_text(encoding="utf-8"), step
        )
        doi = "10.5281/zenodo.12345678"
        sentence = f"Reserved DOI for this software version: {doi}."
        with tempfile.TemporaryDirectory(prefix="qikvrt-doi-binding-") as raw:
            root = pathlib.Path(raw)
            manifest_path = root / "manifest.json"
            reservation_path = root / "reservation.json"
            manifest = {
                "reserved_dois": {"software": doi},
                "software": {"metadata": {"notes": "Bounded release metadata."}},
            }
            reservation = {"software": {"doi": doi}}
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            reservation_path.write_text(json.dumps(reservation), encoding="utf-8")

            def validate(value, repository_root, *, final):
                self.assertIsInstance(repository_root, pathlib.Path)
                self.assertTrue(final)
                return value

            def verify(value, repository_root, token):
                self.assertEqual(value["software"]["metadata"]["notes"].count(sentence), 1)
                self.assertIsInstance(repository_root, pathlib.Path)
                self.assertEqual(token, "qikvrt-no-secret-local-validation-sentinel")
                return {}

            def validate_dois(value, reservation_value, verified):
                self.assertEqual(value["reserved_dois"]["software"], doi)
                self.assertEqual(reservation_value["software"]["doi"], doi)
                self.assertEqual(verified, {})

            environment = {
                "FINAL_MANIFEST": os.fspath(manifest_path),
                "RESERVATION_RESULT": os.fspath(reservation_path),
            }
            with mock.patch.dict(os.environ, environment), mock.patch.multiple(
                "tools.qikvrt_zenodo_actions",
                validate_manifest=validate,
                verify_manifest_files=verify,
                _validate_final_dois=validate_dois,
            ):
                exec(compile(source, f"{FINALIZE}:{step}", "exec"), {})
                exec(compile(source, f"{FINALIZE}:{step}", "exec"), {})

                enriched = json.loads(manifest_path.read_text(encoding="utf-8"))
                self.assertEqual(
                    enriched["software"]["metadata"]["notes"].count(sentence), 1
                )
                enriched["software"]["metadata"]["notes"] = (
                    "Reserved DOI for this software version: 10.5281/zenodo.87654321."
                )
                manifest_path.write_text(json.dumps(enriched), encoding="utf-8")
                with self.assertRaisesRegex(SystemExit, "conflicting self-DOI"):
                    exec(compile(source, f"{FINALIZE}:{step}", "exec"), {})

    def test_state_branch_reads_single_ref_and_patches_plural_refs(self) -> None:
        finalize = FINALIZE.read_text(encoding="utf-8")
        self.assertEqual(
            finalize.count('get_ref_path = "/git/ref/" + encoded_ref'), 2
        )
        self.assertEqual(
            finalize.count('update_ref_path = "/git/refs/" + encoded_ref'), 2
        )
        self.assertEqual(
            finalize.count('ref = api("GET", get_ref_path, missing_ok=True)'), 2
        )
        self.assertEqual(
            finalize.count(
                'api("PATCH", update_ref_path, {"sha": commit, "force": False})'
            ),
            2,
        )
        self.assertNotIn('api("PATCH", get_ref_path', finalize)
        self.assertNotIn('api("PATCH", ref_path', finalize)

    def test_workflows_pin_external_actions_by_full_sha(self) -> None:
        for path in (RESERVE, FINALIZE, ADAPTIVE_RUNTIME):
            text = path.read_text(encoding="utf-8")
            uses = re.findall(r"(?m)^\s*uses:\s*([^\s#]+)", text)
            self.assertTrue(uses)
            for reference in uses:
                self.assertRegex(reference, r"^[^@]+@[0-9a-f]{40}$")

    def test_adaptive_runtime_exact_renderer_capability_is_fail_closed(self) -> None:
        text = ADAPTIVE_RUNTIME.read_text(encoding="utf-8")
        self.assertEqual(text.count("exact_renderer_optional: false"), 2)
        self.assertEqual(text.count("exact_renderer_optional: true"), 4)
        self.assertEqual(text.count("id: renderer-python"), 2)
        self.assertEqual(
            text.count("continue-on-error: ${{ matrix.exact_renderer_optional }}"),
            2,
        )
        self.assertGreaterEqual(
            text.count("steps.renderer-python.outcome == 'success'"), 12
        )
        self.assertGreaterEqual(
            text.count("steps.renderer-python.outcome == 'failure'"), 8
        )
        self.assertIn(
            "Revalidate exact POSIX renderer before cache publication", text
        )
        self.assertIn(
            "Revalidate exact Windows renderer before cache publication", text
        )
        self.assertIn("qikvrt-runtime-v4-py-3.12.13-success-", text)
        self.assertIn("qikvrt-runtime-v4-py-3.12.13-unavailable-", text)
        self.assertIn("path: .qikvrt/toolchains/gh", text)
        self.assertNotIn("restore-keys:", text)
        self.assertNotIn("enableCrossOsArchive: true", text)
        exact_restore = text[
            text.index("Restore exact renderer and GH cache") :
            text.index("Restore GH-only cache without exact renderer")
        ]
        exact_save = text[
            text.index("Save verified exact renderer and GH cache") :
            text.index("Save verified GH-only cache without exact renderer")
        ]
        for cache_step in (exact_restore, exact_save):
            self.assertIn(
                ".qikvrt/toolchains/xml2rfc/3.34.0/"
                "python-3.12.13/*/wheelhouse",
                cache_step,
            )
            self.assertNotIn("/venv", cache_step)
            self.assertNotIn("\\venv", cache_step)
        self.assertIn(
            'renderer=".qikvrt/toolchains/xml2rfc/3.34.0/'
            'python-3.12.13/$renderer_platform/venv/bin/xml2rfc"',
            text,
        )
        self.assertIn(
            "'.qikvrt\\toolchains\\xml2rfc\\3.34.0\\python-3.12.13\\"
            "windows-amd64\\venv\\Scripts\\xml2rfc.exe'",
            text,
        )
        exact_save = text.index("Save verified exact renderer and GH cache")
        posix_recheck = text.index(
            "Revalidate exact POSIX renderer before cache publication"
        )
        windows_recheck = text.index(
            "Revalidate exact Windows renderer before cache publication"
        )
        self.assertLess(posix_recheck, exact_save)
        self.assertLess(windows_recheck, exact_save)
        posix_bootstrap = (ROOT / "tools/bootstrap-gh.sh").read_text(
            encoding="utf-8"
        )
        windows_bootstrap = (ROOT / "tools/bootstrap-gh.ps1").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("gh version $VERSION (2026-07-02)", posix_bootstrap)
        self.assertNotIn("gh version $Version (2026-07-02)", windows_bootstrap)
        self.assertIn("^gh version 2\\.96\\.0", posix_bootstrap)
        self.assertIn("[regex]::Escape($Version)", windows_bootstrap)
        self.assertNotIn(
            '"gh_${Version}_windows_${Arch}\\bin\\gh.exe"',
            windows_bootstrap,
        )
        self.assertIn("Join-Path $verifyDir 'bin\\gh.exe'", windows_bootstrap)
        self.assertIn("Join-Path $ExtractDir 'bin\\gh.exe'", windows_bootstrap)

    def test_embedded_python_is_syntactically_valid(self) -> None:
        pattern = re.compile(r"python -B - <<'PY'\n(.*?)\n\s*PY(?:\n|$)", re.S)
        for path in (RESERVE, FINALIZE):
            blocks = pattern.findall(path.read_text(encoding="utf-8"))
            self.assertTrue(blocks)
            for index, block in enumerate(blocks, 1):
                lines = block.splitlines()
                indentation = min(
                    len(line) - len(line.lstrip()) for line in lines if line.strip()
                )
                source = "\n".join(
                    line[indentation:] if line.strip() else "" for line in lines
                )
                compile(source, f"{path}:embedded-python-{index}", "exec")

    def test_two_commit_parent_tree_fixture(self) -> None:
        """Prove the selector is parent A, not authorization marker HEAD B."""
        with tempfile.TemporaryDirectory(prefix="qikvrt-release-workflow-") as raw:
            repository = pathlib.Path(raw)
            run_git(repository, "init", "-q")
            # No detached writer may outlive this short-lived Git fixture.
            run_git(repository, "config", "maintenance.auto", "false")
            run_git(repository, "config", "maintenance.autoDetach", "false")
            run_git(repository, "config", "gc.auto", "0")
            run_git(repository, "config", "gc.autoDetach", "false")
            run_git(repository, "config", "user.name", "QIK-VRT fixture")
            run_git(repository, "config", "user.email", "fixture@example.invalid")
            marker_path = repository / MARKER_PATH
            marker_path.parent.mkdir(parents=True)
            inert = json.loads(MARKER.read_text(encoding="utf-8"))
            marker_path.write_text(
                json.dumps(inert, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            run_git(repository, "add", MARKER_PATH)
            run_git(repository, "commit", "-q", "-m", "candidate A with inert marker")
            source_commit = run_git(repository, "rev-parse", "HEAD")
            source_tree = run_git(repository, "show", "-s", "--format=%T", "HEAD")

            active = copy.deepcopy(inert)
            active["state"] = "reserve"
            active["confirm"] = "RESERVE_ZENODO_DRAFT_ONLY_NO_PUBLISH"
            active["release"]["expected_source_commit"] = source_commit
            active["release"]["expected_source_tree"] = source_tree
            active["authorization_payload_sha256"] = "0" * 64
            projection = copy.deepcopy(active)
            projection.pop("authorization_payload_sha256")
            active["authorization_payload_sha256"] = hashlib.sha256(
                json.dumps(
                    projection,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            marker_path.write_text(
                json.dumps(active, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            run_git(repository, "add", MARKER_PATH)
            run_git(repository, "commit", "-q", "-m", "marker-only authorization B")

            self.assertEqual(run_git(repository, "rev-parse", "HEAD^"), source_commit)
            self.assertEqual(
                run_git(repository, "show", "-s", "--format=%T", "HEAD^"),
                source_tree,
            )
            self.assertNotEqual(
                run_git(repository, "show", "-s", "--format=%T", "HEAD"),
                source_tree,
            )
            self.assertEqual(
                run_git(
                    repository,
                    "diff-tree",
                    "--no-commit-id",
                    "--name-only",
                    "-r",
                    "HEAD^",
                    "HEAD",
                ).splitlines(),
                [MARKER_PATH],
            )
            for path in (RESERVE, FINALIZE):
                text = path.read_text(encoding="utf-8")
                self.assertIn('["git", "show", "-s", "--format=%T", "HEAD^"]', text)
                self.assertNotIn('["git", "rev-parse", "HEAD^{tree}"]', text)

    def test_two_commit_fixture_cannot_outlive_its_temporary_repository(self) -> None:
        """Host maintenance settings must not leave a writer racing cleanup."""
        with tempfile.TemporaryDirectory(prefix="qikvrt-release-maintenance-") as raw:
            root = pathlib.Path(raw)
            config = root / "global.gitconfig"
            config.write_text(
                "[gc]\n\tauto = 1\n\tautoDetach = true\n"
                "[maintenance]\n\tauto = true\n\tautoDetach = true\n",
                encoding="utf-8",
            )
            trace = root / "trace.jsonl"
            with mock.patch.dict(os.environ, {
                "GIT_CONFIG_GLOBAL": os.fspath(config),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_COUNT": "0",
                "GIT_TRACE2_EVENT": os.fspath(trace),
            }):
                self.test_two_commit_parent_tree_fixture()
            events = [json.loads(line) for line in trace.read_text().splitlines()]
            self.assertTrue(any(event.get("event") == "start" for event in events))
            automatic_writers = [
                event["argv"] for event in events
                if event.get("event") == "child_start"
                and "--auto" in event.get("argv", [])
                and any(command in event["argv"] for command in ("maintenance", "gc"))
            ]
            self.assertEqual(automatic_writers, [])


class GeneralCITerminalDispositionTests(unittest.TestCase):
    """Execute the real terminal step; a skipped writer is not a failed test."""

    SCOPE = (
        "github.event_name == 'pull_request' && "
        "github.event.pull_request.head.repo.full_name == github.repository"
    )
    STEP = "      - name: Enforce terminal tested-fixpoint disposition\n"

    def run_terminal(self, required: str, full_test: str, fixpoint: str):
        block = GENERAL_CI.read_text(encoding="utf-8").split(self.STEP, 1)[1]
        block = block.split("\n      - name:", 1)[0]
        # A later independent job is not part of this terminal shell step.
        # Keep the original failure/success cases on the exact step bytes.
        block = re.split(r"\n  [A-Za-z_][\w-]*:\n", block, maxsplit=1)[0]
        metadata, script = block.split("        run: |\n", 1)
        values = {
            self.SCOPE: required,
            "steps.full_test.outcome": full_test,
            "steps.fixpoint.outcome": fixpoint,
        }

        def render(text: str) -> str:
            return re.sub(
                r"\$\{\{\s*(.*?)\s*\}\}",
                lambda match: values[match.group(1)],
                text,
            )

        environment = {"PATH": os.environ["PATH"]}
        for name, value in re.findall(
            r"^          ([A-Z_]+): (.+)$", metadata, re.MULTILINE
        ):
            environment[name] = render(value)
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-c", render(textwrap.dedent(script))],
            env=environment,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )

    def test_push_dispatch_and_fork_pr_accept_successful_exact_checkout(self):
        # These events all exclude the writer under the scope checked below.
        for event, head_repository in (
            ("push", ""),
            ("workflow_dispatch", ""),
            ("pull_request", "contributor/qik-vrt"),
        ):
            with self.subTest(event=event, head_repository=head_repository):
                required = str(
                    event == "pull_request"
                    and head_repository == "ingolf-lohmann/qik-vrt"
                ).lower()
                self.assertEqual(required, "false")
                result = self.run_terminal(required, "success", "skipped")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("QIKVRT_TERMINAL_DISPOSITION PASS", result.stdout)

    def test_real_make_failure_remains_failure_in_both_paths(self):
        workflow = GENERAL_CI.read_text(encoding="utf-8")

        def script_for(name):
            block = workflow.split("      - name: " + name + "\n", 1)[1]
            block = block.split("\n      - ", 1)[0]
            return textwrap.dedent(block.split("        run: |\n", 1)[1])

        full_script = script_for(
            "Full compile, launcher, protocol, handler, security and TCP/IP tests"
        )
        fixpoint_script = script_for("Same-writer successor re-entry to tested fixpoint")
        with tempfile.TemporaryDirectory(prefix="qikvrt-ci-real-failure-") as raw:
            root = pathlib.Path(raw) / "source"
            root.mkdir()
            remote = pathlib.Path(raw) / "remote.git"
            run_git(pathlib.Path(raw), "init", "--bare", os.fspath(remote))
            run_git(root, "init")
            run_git(root, "config", "user.name", "CI regression")
            run_git(root, "config", "user.email", "ci-regression@example.invalid")
            (root / "Makefile").write_text("test:\n\t@exit 17\n", encoding="utf-8")
            (root / "REPOSITORY_FILE_MANIFEST.json").write_text(
                '{"files": []}\n', encoding="utf-8"
            )
            (root / "tools").mkdir()
            # Successful integrity generation must not hide a real test failure.
            (root / "tools/qikvrt_integrity.py").write_text(
                'MANIFEST_NAME = "REPOSITORY_FILE_MANIFEST.json"\n'
                'def build_outputs():\n'
                '    return None, None, None, {"files": []}\n',
                encoding="utf-8",
            )
            run_git(root, "add", ".")
            run_git(root, "commit", "-m", "test fixture")
            subject = run_git(root, "rev-parse", "HEAD")
            run_git(root, "remote", "add", "origin", os.fspath(remote))
            run_git(root, "push", "origin", "HEAD:refs/heads/fixture")
            environment = dict(
                os.environ, EXPECTED_HEAD=subject, TARGET_REF="fixture", MAX_SUCCESSORS="4",
            )
            full_result = subprocess.run(
                ["bash", "-c", full_script], cwd=root, env=environment,
                text=True, capture_output=True, timeout=20, check=False,
            )
            self.assertEqual(full_result.returncode, 2, full_result.stdout + full_result.stderr)
            self.assertIn("MAKE_TEST_EXIT=2", full_result.stdout)
            fixpoint_result = subprocess.run(
                ["bash", "-c", fixpoint_script], cwd=root, env=environment,
                text=True, capture_output=True, timeout=20, check=False,
            )
            self.assertNotEqual(fixpoint_result.returncode, 0)
            self.assertNotIn("QIKVRT_FIXPOINT_REACHED", fixpoint_result.stdout)
            self.assertEqual(run_git(root, "rev-parse", "HEAD"), subject)
            self.assertEqual(run_git(remote, "rev-parse", "refs/heads/fixture"), subject)
            full_outcome = "success" if full_result.returncode == 0 else "failure"
            fixpoint_outcome = "success" if fixpoint_result.returncode == 0 else "failure"
            for required, outcome in (("false", "skipped"), ("true", fixpoint_outcome)):
                with self.subTest(fixpoint_required=required):
                    terminal = self.run_terminal(required, full_outcome, outcome)
                    self.assertNotEqual(terminal.returncode, 0)
                    self.assertNotIn("QIKVRT_TERMINAL_DISPOSITION PASS", terminal.stdout)

    def test_non_writer_test_failures_cannot_be_hidden_by_continue_on_error(self):
        for outcome in ("failure", "cancelled", "skipped", "", "unknown"):
            with self.subTest(outcome=outcome):
                result = self.run_terminal("false", outcome, "skipped")
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("QIKVRT_TERMINAL_DISPOSITION PASS", result.stdout)

    def test_same_repository_pr_requires_completed_fixpoint(self):
        for outcome in ("failure", "cancelled", "skipped", "", "unknown"):
            with self.subTest(outcome=outcome):
                result = self.run_terminal("true", "success", outcome)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("QIKVRT_TERMINAL_DISPOSITION PASS", result.stdout)

    def test_retested_successor_may_recover_failed_predecessor(self):
        result = self.run_terminal("true", "failure", "success")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("QIKVRT_TERMINAL_DISPOSITION PASS", result.stdout)

    def test_non_writer_rejects_unexpected_writer_execution(self):
        for outcome in ("success", "failure", "cancelled", "", "unknown"):
            with self.subTest(outcome=outcome):
                result = self.run_terminal("false", "success", outcome)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("QIKVRT_TERMINAL_DISPOSITION PASS", result.stdout)

    def test_invalid_scope_is_not_success(self):
        for required in ("", "unknown"):
            with self.subTest(required=required):
                self.assertNotEqual(
                    self.run_terminal(required, "success", "success").returncode, 0
                )

    def test_terminal_gate_uses_the_actual_writer_scope_and_raw_outcomes(self):
        workflow = GENERAL_CI.read_text(encoding="utf-8")
        writer = workflow.split("        id: fixpoint\n", 1)[1].split(
            "        env:\n", 1
        )[0]
        terminal = workflow.split(self.STEP, 1)[1]
        self.assertIn("if: always() && " + self.SCOPE, writer)
        self.assertIn("if: always()", terminal)
        self.assertNotIn("continue-on-error:", terminal)
        self.assertIn("FIXPOINT_REQUIRED: ${{ " + self.SCOPE + " }}", terminal)
        self.assertIn("FULL_TEST_OUTCOME: ${{ steps.full_test.outcome }}", terminal)
        self.assertIn("FIXPOINT_OUTCOME: ${{ steps.fixpoint.outcome }}", terminal)
        self.assertNotIn(".conclusion", terminal)

    def test_offline_browser_runner_paths_are_bound_inside_steps(self):
        workflow = GENERAL_CI.read_text(encoding="utf-8")
        browser = workflow.split("\n  offline_browser:\n", 1)[1]
        job_metadata, steps = browser.split("    steps:\n", 1)
        self.assertNotRegex(job_metadata, r"\$\{\{\s*runner\.")
        evidence_binding = "QIKVRT_OFFLINE_EVIDENCE_DIR: ${{ runner.temp }}/offline-${{ matrix.engine }}"
        self.assertEqual(steps.count(evidence_binding), 5)
        self.assertIn("if: matrix.engine == 'chromium'", steps)
        self.assertIn("if: matrix.engine == 'webkit'", steps)
        self.assertIn("playwright install --with-deps chromium", steps)
        self.assertIn("sudo -n timeout --signal=TERM --kill-after=30s 12m", steps)
        self.assertIn("playwright/cli.js install-deps webkit", steps)
        self.assertIn("playwright install webkit", steps)
        self.assertIn("timeout --signal=TERM --kill-after=30s 12m", steps)
        self.assertIn("timeout --signal=TERM --kill-after=30s 8m", steps)
        self.assertIn("INSTALL_PHASE_SYSTEM_DEPS.txt", steps)
        self.assertIn("INSTALL_PHASE_BROWSER.txt", steps)
        self.assertIn("INSTALL_PHASE*.txt", steps)
        self.assertIn("APT_DIAGNOSIS.json", steps)
        self.assertIn("if: ${{ !cancelled() && matrix.engine == 'webkit' }}", steps)
        self.assertIn('exit "$status"', steps)
        self.assertNotIn("continue-on-error:", browser)


class GeneralCITestedSubjectTests(unittest.TestCase):
    """Execute the production handoff against real predecessor/successor Git objects."""

    STEP = "      - name: Bind the committed subject actually accepted by the complete test gate\n"

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="qikvrt-ci-subject-")
        self.addCleanup(self.temporary.cleanup)
        self.base = pathlib.Path(self.temporary.name)
        self.root = self.base / "source"
        self.root.mkdir()
        self.remote = self.base / "remote.git"
        run_git(self.base, "init", "--bare", os.fspath(self.remote))
        run_git(self.root, "init")
        run_git(self.root, "config", "user.name", "CI subject regression")
        run_git(self.root, "config", "user.email", "ci-subject@example.invalid")
        (self.root / "source.txt").write_text("original source\n")
        (self.root / "REPOSITORY_FILE_MANIFEST.json").write_text("predecessor\n")
        run_git(self.root, "add", ".")
        run_git(self.root, "commit", "-m", "predecessor")
        self.predecessor = run_git(self.root, "rev-parse", "HEAD")
        run_git(self.root, "remote", "add", "origin", os.fspath(self.remote))
        run_git(self.root, "push", "origin", "HEAD:refs/heads/fixture")
        self.output = self.base / "output"

    def successor(self, path="REPOSITORY_FILE_MANIFEST.json", *, push=True):
        (self.root / path).write_text("successor\n")
        run_git(self.root, "add", path)
        run_git(self.root, "commit", "-m", "successor")
        if push:
            run_git(self.root, "push", "origin", "HEAD:refs/heads/fixture")
        return run_git(self.root, "rev-parse", "HEAD")

    def bind(self, *, required="true", expected=None):
        block = GENERAL_CI.read_text().split(self.STEP, 1)[1]
        block = block.split("\n  offline_browser:\n", 1)[0]
        block = block.split("\n      - name: ", 1)[0]
        script = textwrap.dedent(block.split("        run: |\n", 1)[1])
        return subprocess.run(
            ["bash", "--noprofile", "--norc", "-c", script],
            cwd=self.root,
            env=dict(os.environ, EXPECTED_HEAD=expected or self.predecessor,
                     FIXPOINT_REQUIRED=required, TARGET_REF="fixture",
                     GITHUB_REPOSITORY="ingolf-lohmann/qik-vrt", GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1",
                     GITHUB_OUTPUT=os.fspath(self.output)),
            text=True, capture_output=True, timeout=10, check=False,
        )

    def test_integrity_successor_is_the_bound_downstream_subject(self):
        successor = self.successor()
        result = self.bind()
        self.assertEqual(result.returncode, 0, result.stderr)
        values = dict(line.split("=", 1) for line in self.output.read_text().splitlines())
        self.assertEqual(values, {"head": successor,
                                 "tree": run_git(self.root, "rev-parse", "HEAD^{tree}")})
        self.assertNotEqual(values["head"], self.predecessor)
        receipt = json.loads((self.root / ".qikvrt/ci-tested-subject/TESTED_SUBJECT.json").read_bytes())
        self.assertEqual(receipt["head_sha"], values["head"])
        self.assertEqual(receipt["tree_sha"], values["tree"])
        self.assertEqual(receipt["run_id"], 1)
        workflow = GENERAL_CI.read_text()
        self.assertIn("tested_head: ${{ steps.tested_subject.outputs.head }}", workflow)
        self.assertIn("tested_tree: ${{ steps.tested_subject.outputs.tree }}", workflow)
        for job, following in (("offline_browser", "amo_unlisted"),
                               ("amo_unlisted", "s1_firefox_extension"),
                               ("container", "container_publish")):
            with self.subTest(job=job):
                block = workflow.split("\n  " + job + ":\n", 1)[1]
                block = block.split("\n  " + following + ":\n", 1)[0]
                self.assertRegex(block, r"needs: (?:test|\[test,)")
                self.assertIn("ref: ${{ needs.test.outputs.tested_head }}", block)
                self.assertNotIn("ref: ${{ github.event", block)
                self.assertIn('test "$(git rev-parse --verify HEAD^{commit})" = "$EXPECTED_HEAD"', block)
                self.assertIn('test "$(git rev-parse --verify HEAD^{tree})" = "$EXPECTED_TREE"', block)

    def test_only_a_run_that_may_sign_shares_the_signing_place(self):
        block = GENERAL_CI.read_text().split("\n  amo_unlisted:\n", 1)[1].split("\n  s1_firefox_extension:\n", 1)[0]
        group = next(line for line in block.splitlines() if line.strip().startswith("group:"))
        self.assertIn("inputs.amo_sign_unlisted", group)
        self.assertIn("refs/heads/integration/515-519-521-522-20261012-eceb9b63", group)
        self.assertIn("&& 'standard-1.1.0' || format('run-{0}', github.run_id)", group)

    def test_successful_complete_gate_reuse_requires_the_same_clean_subject_and_checker(self):
        # Execute the actual production branch against real Git refs. The
        # controlled integrity checker exercises its success/failure boundary;
        # this fixture is not a claim that the repository suite ran here.
        checker = self.root / "tools/qikvrt_integrity.py"
        checker.parent.mkdir()
        checker.write_text("import os,sys\nsys.exit(0 if os.environ.get('FIXTURE_INTEGRITY') == 'valid' else 1)\n")
        run_git(self.root, "add", "."); run_git(self.root, "commit", "-m", "Controlled checker fixture")
        head = run_git(self.root, "rev-parse", "HEAD")
        tree = run_git(self.root, "rev-parse", "HEAD^{tree}")
        run_git(self.root, "push", "origin", "HEAD:refs/heads/fixture")
        block = GENERAL_CI.read_text().split('      - name: Same-writer successor re-entry to tested fixpoint\n', 1)[1]
        script = textwrap.dedent(block.split('        run: |\n', 1)[1].split('\n      - name: ', 1)[0])
        script = script.split('for iteration in $(seq 0 "$MAX_SUCCESSORS"); do', 1)[0] + '\necho ORIGINAL_FALLBACK_RETAINED\n'
        env = dict(os.environ, EXPECTED_HEAD=head, TARGET_REF="fixture", INITIAL_FULL_TEST_OUTCOME="success",
                   INITIAL_TESTED_HEAD=head, INITIAL_TESTED_TREE=tree, FIXTURE_INTEGRITY="valid")
        def invoke(changes=None):
            return subprocess.run(["bash", "--noprofile", "--norc", "-c", script], cwd=self.root,
                env={**env, **(changes or {})}, text=True, capture_output=True, timeout=10)
        result = invoke(); self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('scope=INITIAL_EXACT_COMPLETE_GATE_REUSED', result.stdout)
        self.assertNotIn('ORIGINAL_FALLBACK_RETAINED', result.stdout)
        for change in ({'INITIAL_FULL_TEST_OUTCOME': 'failure'}, {'INITIAL_TESTED_HEAD': 'f' * 40},
                       {'INITIAL_TESTED_TREE': 'f' * 40}, {'FIXTURE_INTEGRITY': 'invalid'}):
            with self.subTest(change=change):
                result = invoke(change)
                self.assertIn('ORIGINAL_FALLBACK_RETAINED', result.stdout)
                self.assertNotIn('scope=INITIAL_EXACT_COMPLETE_GATE_REUSED', result.stdout)
        (self.root / 'untracked.py').write_text('extra source\n')
        self.assertIn('ORIGINAL_FALLBACK_RETAINED', invoke().stdout)
        (self.root / 'untracked.py').unlink()
        (self.root / 'source.txt').write_text('changed source\n')
        self.assertIn('ORIGINAL_FALLBACK_RETAINED', invoke().stdout)

    def test_non_writer_binds_only_the_literal_event_checkout(self):
        self.assertEqual(self.bind(required="false").returncode, 0)
        self.assertIn("head=" + self.predecessor, self.output.read_text())
        self.output.unlink()
        self.successor()
        self.assertNotEqual(self.bind(required="false").returncode, 0)
        self.assertFalse(self.output.exists())

    def test_source_change_cannot_pass_as_integrity_only_reentry(self):
        self.successor("source.txt")
        self.assertNotEqual(self.bind().returncode, 0)
        self.assertFalse(self.output.exists())

    def test_unread_back_successor_and_dirty_worktree_are_rejected(self):
        self.successor(push=False)
        self.assertNotEqual(self.bind().returncode, 0)
        self.assertFalse(self.output.exists())
        run_git(self.root, "push", "origin", "HEAD:refs/heads/fixture")
        (self.root / "source.txt").write_text("uncommitted change\n")
        self.assertNotEqual(self.bind().returncode, 0)
        self.assertFalse(self.output.exists())

    def test_unrelated_predecessor_and_unknown_scope_are_rejected(self):
        run_git(self.root, "checkout", "--orphan", "unrelated")
        run_git(self.root, "commit", "-m", "unrelated root")
        self.assertNotEqual(self.bind().returncode, 0)
        self.assertNotEqual(self.bind(required="unknown").returncode, 0)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
