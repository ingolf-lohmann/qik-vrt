# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
from __future__ import annotations

import json
import copy
import concurrent.futures
import base64
import hashlib
import datetime
import io
import os
import pathlib
import shutil
import subprocess
import tarfile
import tempfile
import textwrap
import threading
import unittest
from unittest import mock

from tools import qikvrt_autonomous_self_heal as controller

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "state/autonomy/AUTONOMOUS_SELF_HEALING_CONTRACT_V1.json"
CONTINUATION = ROOT / ".github/workflows/qikvrt_autonomous_pr_continuation.yml"
VERIFIER = ROOT / ".github/workflows/qikvrt_autonomous_exact_head_verify.yml"


class AutonomousPRContinuationTests(unittest.TestCase):
    def test_actual_qce_shell_preserves_package_inventory_with_space_in_runner_temp(self):
        # This exercises output placement; Lean/kernel acceptance is separate.
        workflow = VERIFIER.read_text()
        block = workflow.split('      - name: Re-execute QCE finite formal model when present', 1)[1]
        block = block.split('      - name:', 1)[0].split('        run: |', 1)[1]
        shell = '\n'.join(line[10:] for line in block.splitlines() if line)
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            package = root / 'package'; package.mkdir()
            runner = root / 'runner temp'; runner.mkdir()
            executables = root / 'bin'; executables.mkdir()
            for name in ('lake', 'lean'):
                path = executables / name
                path.write_text('#!/bin/sh\nexit 0\n'); path.chmod(0o755)
            (package / 'verify_qce_package.py').write_text(
                'import pathlib,sys\n'
                'pathlib.Path(sys.argv[sys.argv.index("--axiom-output")+1]).write_text("audit")\n'
                'print("{}")\n')
            before = sorted(p.name for p in package.iterdir())
            environment = dict(os.environ, PATH=str(executables)+os.pathsep+os.environ['PATH'], RUNNER_TEMP=str(runner))
            patched = subprocess.run(['bash', '-c', shell], cwd=package, env=environment, capture_output=True, text=True)
            self.assertEqual(patched.returncode, 0, patched.stderr)
            self.assertEqual(sorted(p.name for p in package.iterdir()), before)
            self.assertEqual(sorted(p.name for p in runner.iterdir()), ['qce-autonomous-axiom-output.txt', 'qce-autonomous-verification.json'])
            historical = shell.replace('"$RUNNER_TEMP/qce-autonomous-axiom-output.txt"', 'qce-autonomous-axiom-output.txt').replace('"$RUNNER_TEMP/qce-autonomous-verification.json"', 'qce-autonomous-verification.json')
            control = subprocess.run(['bash', '-c', historical], cwd=package, env=environment, capture_output=True, text=True)
            self.assertEqual(control.returncode, 0, control.stderr)
            self.assertNotEqual(sorted(p.name for p in package.iterdir()), before)


    def test_contract_is_opt_in_same_repo_draft_and_one_at_a_time(self) -> None:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        value = contract["pull_request_continuation"]
        self.assertEqual(
            value["opt_in_marker"],
            "<!-- qikvrt-autonomous-self-heal:enabled -->",
        )
        self.assertTrue(value["same_repository_only"])
        self.assertTrue(value["draft_only"])
        self.assertEqual(value["maximum_pull_requests_per_run"], 1)
        self.assertEqual(value["history_rewrite"], "FORBIDDEN")
        self.assertEqual(
            value["automatic_promotion"],
            "TWO_PHASE_EXPECTED_HEAD_BOUND_ONLY",
        )

    def test_continuation_preserves_history_and_never_merges_or_force_pushes(self) -> None:
        source = CONTINUATION.read_text(encoding="utf-8")
        self.assertIn("git merge-tree --write-tree", source)
        self.assertIn('-p "$EXPECTED_HEAD" -p "$live_main"', source)
        self.assertIn("live_head_before_push", source)
        self.assertIn("pr-publish", source)
        self.assertNotIn("git fetch", source)
        self.assertNotIn("git push", source)
        self.assertNotIn("actions/checkout", source)
        self.assertNotIn("git push --force", source)
        self.assertNotIn("git push -f", source)
        self.assertNotIn("gh pr merge", source)
        self.assertNotIn("refs/heads/main\"", source)
        self.assertIn("make test", source)
        self.assertIn("qikvrt_autonomous_exact_head_verify", source)

    def test_only_handler_owned_generated_conflicts_are_auto_resolved(self) -> None:
        source = CONTINUATION.read_text(encoding="utf-8")
        self.assertIn("/tmp/qikvrt-merge-conflicts.txt", source)
        self.assertIn(".allowlisted_handlers[].mutable_paths[]", source)
        self.assertIn("BLOCK: non-allowlisted merge conflicts", source)
        self.assertIn('git checkout "$EXPECTED_HEAD"', source)
        self.assertIn("generated-output reset", source)
        self.assertNotIn("git checkout --theirs", source)
        self.assertNotIn("git merge --abort || true", source)

    def test_continuation_shell_block_is_syntax_valid(self) -> None:
        source = CONTINUATION.read_text(encoding="utf-8")
        blocks = source.split("        run: |\n")[1:]
        for block in blocks:
            script = textwrap.dedent(block.split("\n      - name:", 1)[0])
            completed = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True, check=False)
            self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_single_native_lane_and_new_regressions_are_mandatory(self) -> None:
        source = CONTINUATION.read_text()
        self.assertIn("group: qikvrt-autonomous-pr-continuation-${{ github.repository }}", source)
        self.assertIn("cancel-in-progress: false", source)
        self.assertIn("timeout-minutes: 60", source)
        makefile = (ROOT / "Makefile").read_text()
        self.assertIn("test: autonomous-pr-continuation-test", makefile)
        self.assertIn("tests.test_qikvrt_autonomous_pr_continuation", makefile)

    def test_dispatch_verifier_binds_exact_head_and_posts_a_distinct_status(self) -> None:
        source = VERIFIER.read_text(encoding="utf-8")
        self.assertIn("repository_dispatch", source)
        self.assertIn("qikvrt_autonomous_exact_head_verify", source)
        self.assertIn("test \"$(git rev-parse --verify HEAD^{commit})\" = \"$TARGET_SHA\"", source)
        self.assertIn("make test", source)
        self.assertIn("verify_qce_package.py", source)
        self.assertIn("QIKVRT autonomous exact-head verification", source)
        self.assertNotIn("gh pr merge", source)
        self.assertNotIn("zenodo", source.casefold())
        self.assertNotIn("ietf", source.casefold())

    def test_external_review_and_publication_gates_remain_distinct(self) -> None:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        gates = contract["pull_request_continuation"]["external_gates"]
        self.assertEqual(
            gates,
            [
                "IDENTIFIED_HUMAN_PHYSICS_REVIEW_WHEN_REQUIRED",
                "SEPARATE_EXPLICIT_ZENODO_AUTHORIZATION",
            ],
        )


REPOSITORY = "ingolf-lohmann/qik-vrt"
MAIN = "a" * 40


def pr(number: int, head: str | None = None) -> dict:
    return {"number": number, "state": "open", "draft": True,
            "body": controller.PR_MARKER,
            "head": {"repo": {"full_name": REPOSITORY}, "ref": f"work/pr-{number}",
                     "sha": head or f"{number:040x}"},
            "base": {"repo": {"full_name": REPOSITORY}, "ref": "main", "sha": MAIN}}


class MemoryREST(controller.GitHubREST):
    """Independent REST/Git/atomic-ref fixture; no live writer admission."""
    def __init__(self, prs=None):
        super().__init__(REPOSITORY)
        self.prs = copy.deepcopy(prs or [pr(437), pr(459)])
        self.refs = {"refs/heads/main": {"ref": "refs/heads/main", "object": {"sha": MAIN}}}
        self.comments = {}
        self.statuses = {}
        self.posts = []
        self.failures = {}
        self.rejections = {}
        self.lock = threading.RLock()
        self.barrier = None
        self._reads = 0
        self.commits = {}
        self.atomic_calls = []
        self.workflows = "5" * 40
        self.trees = {}

    def ref(self, ref):
        with self.lock:
            value = copy.deepcopy(self.refs.get(ref))
            if value is None:
                value = next(({"ref": ref, "object": {"sha": item["head"]["sha"]}}
                              for item in self.prs if ref == "refs/heads/" + item["head"]["ref"]), None)
        return value

    def atomic_refs(self, changes, *, operation_id, journal=None):
        if self.barrier:
            self.barrier.wait(timeout=10)
        with self.lock:
            if any((self.ref(change["name"]) or {}).get("object", {}).get("sha", "0" * 40)
                   != change["beforeOid"] for change in changes):
                raise controller.SelfHealBlock("atomic reference CAS conflict")
            self.atomic_calls.append(copy.deepcopy(changes))
            self.posts.append(("GRAPHQL", "updateRefs", copy.deepcopy(changes)))
            for change in changes:
                if change["beforeOid"] == change["afterOid"]:
                    continue
                branch = next((p for p in self.prs if change["name"] == "refs/heads/" + p["head"]["ref"]), None)
                if branch is not None:
                    branch["head"]["sha"] = change["afterOid"]
                else:
                    self.refs[change["name"]] = {"ref": change["name"], "object": {"sha": change["afterOid"]}}

    def pages(self, path):
        with self.lock:
            if path.startswith("pulls?"): return copy.deepcopy(self.prs)
            if path.startswith("git/matching-refs/"):
                prefix = "refs/" + path.removeprefix("git/matching-refs/")
                return copy.deepcopy([v for key, v in self.refs.items() if key.startswith(prefix)])
            if path.startswith("commits/"): return copy.deepcopy(self.statuses.get(path.split('/')[1], []))
            if path.startswith("issues/"): return copy.deepcopy(self.comments.get(int(path.split('/')[1]), []))
        raise AssertionError(path)

    def call(self, method, path, payload=None):
        with self.lock:
            if (method, path) in self.rejections:
                raise controller.SelfHealBlock('REST ' + method + ' ' + path + ': 403; no automatic retry')
            if method == "GET" and path.startswith("actions/runs/"):
                return {"id": int(path.split("/")[-1]), "status": "completed"}
            if method == "GET" and path.startswith("git/commits/"):
                sha = path.split("/")[-1]
                return copy.deepcopy(self.commits.get(sha, {"sha": sha, "tree": {"sha": "d" * 40}, "message": "", "parents": []}))
            if method == "GET" and path.startswith("git/trees/"):
                sha = path.split("/")[-1]
                if sha in self.trees:
                    return copy.deepcopy(self.trees[sha])
                if sha == "6" * 40:
                    return {"sha": sha, "truncated": False,
                            "tree": [{"path": "workflows", "type": "tree", "sha": self.workflows}]}
                return {"sha": sha, "truncated": False, "tree": [{"path": ".github", "type": "tree", "sha": "6" * 40}]}
            if method == "GET" and path.startswith("pulls/"):
                return copy.deepcopy(next(p for p in self.prs if p['number'] == int(path.split('/')[1])))
            if method == "GET" and path.startswith("issues/comments/"):
                return copy.deepcopy(next(c for cs in self.comments.values() for c in cs if c['id'] == int(path.split('/')[-1])))
            if method == "POST" and path == "git/commits":
                sha = hashlib.sha1(json.dumps(payload, sort_keys=True).encode()).hexdigest()
                self.commits[sha] = {"sha": sha, "tree": {"sha": payload["tree"]}, "message": payload["message"],
                                     "parents": [{"sha": parent} for parent in payload["parents"]]}
                result = {"sha": sha}
            elif method == "POST" and path == "git/refs":
                if payload['ref'] in self.refs:
                    raise controller.SelfHealBlock("REST POST git/refs: 422; no automatic retry")
                self.refs[payload['ref']] = {"ref": payload['ref'], "object": {"sha": payload['sha']}}
                result = copy.deepcopy(self.refs[payload['ref']])
            elif method == "POST" and path.startswith("statuses/"):
                result = dict(payload, id=len(self.posts) + 1)
                self.statuses.setdefault(path.split('/')[1], []).append(result)
            elif method == "POST" and path == "dispatches":
                result = None
            elif method == "POST" and path.startswith("issues/"):
                result = dict(payload, id=len(self.posts) + 1, user={"login": "github-actions[bot]"})
                self.comments.setdefault(int(path.split('/')[1]), []).append(result)
            else:
                raise AssertionError((method, path, payload))
            self.posts.append((method, path, copy.deepcopy(payload)))
            if path in self.failures:
                self.failures.pop(path)
                raise controller.SelfHealBlock("ambiguous transport after accepted " + path)
            return result


class AcquireReadbackTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="runner temp ")
        self.addCleanup(temporary.cleanup)
        self.root = pathlib.Path(temporary.name) / "qikvrt-writer-acquire"
        env = mock.patch.dict(os.environ, RUNNER_TEMP=temporary.name, GITHUB_REPOSITORY=REPOSITORY,
                              GITHUB_ACTOR="test", GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1")
        env.start()
        self.addCleanup(env.stop)
        self.api = MemoryREST()
        controller.claim_pr_plan(self.api, controller.observe_pr_plan(self.api), 1)
        self.plan = controller.observe_pr_plan(self.api)
        os.environ["GITHUB_RUN_ID"] = "2"

    def exercise(self, effect, expected, *, unreadable=None, expire=False, confirmed=False):
        api = self.api
        original = api.call
        original_ref = api.ref
        helper = controller._writer_fence()

        def rest(method, path, payload=None):
            if (method, path) == ("GET", ""):
                return {"node_id": "test-repository"}
            return original(method, path, payload)

        def observe(name):
            if unreadable and unreadable in name:
                raise controller.SelfHealBlock("read unavailable")
            return original_ref(name)

        directory = self.root / "acquire-2-2-2"
        stdout = ('{"data":{"updateRefs":{"clientMutationId":"acquire-2-2-2"}}}' if confirmed
                  else '{"errors":[{"message":"ambiguous"}]}')

        def gh(command, **kwargs):
            self.assertEqual(command, ["gh", "api", "graphql", "--input", "-"])
            request = json.loads(kwargs["input"])
            self.assertEqual(request, json.loads((directory / "request.json").read_text()))
            updates = request["variables"]["input"]["refUpdates"]
            self.assertEqual(len(updates), 6)   # main asserted by readback, not a no-op update (26.12.2026)
            for change in updates:
                outcome = effect(change["name"])
                if outcome:
                    sha = outcome if isinstance(outcome, str) else change["afterOid"]
                    api.refs[change["name"]] = {"ref": change["name"], "object": {"sha": sha}}
            reads.reset_mock()
            reads.side_effect = observe
            if expire:
                helper._now = lambda: datetime.datetime.max.replace(tzinfo=datetime.timezone.utc)
            return subprocess.CompletedProcess(command, 0 if confirmed else 1, stdout,
                                               "" if confirmed else "gh: failed")

        with mock.patch.object(controller, "_writer_fence", return_value=helper), \
             mock.patch.object(api, "call", side_effect=rest), \
             mock.patch.object(api, "ref", wraps=api.ref) as reads, \
             mock.patch.object(MemoryREST, "atomic_refs", controller.GitHubREST.atomic_refs), \
             mock.patch.object(controller.subprocess, "run", side_effect=gh) as transport:
            if expected == "CLAIMED":
                result = controller.claim_pr_plan(api, self.plan, 2)
                self.assertEqual(result["state"], "SELECTION_CLAIMED")
                self.assertEqual(result["fencing_epoch"], 2)
            else:
                with self.assertRaisesRegex(controller.SelfHealBlock, expected):
                    controller.claim_pr_plan(api, self.plan, 2)
        transport.assert_called_once()
        prefix = controller.CONTINUATION_REFS
        names = [call.args[0] for call in reads.call_args_list]
        self.assertEqual(names[0], prefix + "control")
        self.assertEqual([name.split("/")[-2] for name in names[1:]], ["epochs", "runs", "turns", "attempts"])
        if confirmed:
            self.assertFalse((directory / "readback.json").exists())
            return
        readback = json.loads((directory / "readback.json").read_text())
        self.assertEqual(readback["state"], expected)
        self.assertFalse(readback["automatic_retry"])
        self.assertEqual(bool(readback["errors"]), bool(unreadable))
        self.assertEqual(names[-1], readback["attempt_ref"])
        self.assertEqual(set(readback["refs_match"]), {"epoch", "run", "turn", "attempt"})
        self.assertEqual(json.loads((directory / "response.json").read_text()),
                         {"returncode": 1, "stdout": stdout, "stderr": "gh: failed", "transport_error": None})

    def test_error_after_effect_recovers_exact_claim(self):
        self.exercise(lambda name: True, "CLAIMED")

    def test_old_control_and_absent_attempt_hold(self):
        self.exercise(lambda name: False, "CLAIM_REJECTED")
        before = list(self.api.posts)
        with self.assertRaisesRegex(controller.SelfHealBlock, "ACQUIRE_JOURNAL_ALREADY_EXISTS"):
            controller.claim_pr_plan(self.api, self.plan, 2)
        self.assertEqual(before, self.api.posts)

    def test_new_control_without_attempt_holds(self):
        self.exercise(lambda name: "/attempts/" not in name, "CLAIM_STATE_INCONSISTENT")

    def test_attempt_without_new_control_holds(self):
        self.exercise(lambda name: "/attempts/" in name, "CLAIM_STATE_INCONSISTENT")

    def test_unavailable_attempt_is_not_rejection(self):
        self.exercise(lambda name: False, "CLAIM_STATE_INCONSISTENT", unreadable="/attempts/")

    def test_control_read_failure_still_checks_attempt(self):
        self.exercise(lambda name: True, "CLAIM_STATE_INCONSISTENT", unreadable="/control")

    def test_exact_but_expired_claim_cannot_continue(self):
        self.exercise(lambda name: True, "WRITER_LEASE_EXPIRED", expire=True)

    # H1: CLAIMED only when control, epoch, run, turn and attempt are all exact.
    WRONG = "f" * 40

    def test_each_missing_created_ref_holds(self):
        for part in ("/control", "/epochs/", "/runs/", "/turns/", "/attempts/"):
            with self.subTest(missing=part):
                self.setUp()
                self.exercise(lambda name, part=part: part not in name, "CLAIM_STATE_INCONSISTENT")

    def test_each_deviating_created_ref_holds(self):
        for part in ("/epochs/", "/runs/", "/turns/", "/attempts/"):
            with self.subTest(deviating=part):
                self.setUp()
                self.exercise(lambda name, part=part: self.WRONG if part in name else True,
                              "CLAIM_STATE_INCONSISTENT")

    def test_missing_run_and_turn_hold(self):
        self.exercise(lambda name: "/runs/" not in name and "/turns/" not in name,
                      "CLAIM_STATE_INCONSISTENT")

    def test_each_unreadable_created_ref_holds(self):
        for part in ("/epochs/", "/runs/", "/turns/"):
            with self.subTest(unreadable=part):
                self.setUp()
                self.exercise(lambda name: True, "CLAIM_STATE_INCONSISTENT", unreadable=part)

    def test_confirmed_mutation_with_missing_epoch_is_not_claimed(self):
        self.exercise(lambda name: "/epochs/" not in name, "CLAIM_STATE_INCONSISTENT", confirmed=True)

    def test_confirmed_exact_mutation_is_claimed(self):
        self.exercise(lambda name: True, "CLAIMED", confirmed=True)

    def test_acquire_journal_upload_precedes_successor(self):
        source = CONTINUATION.read_text()
        after = source.split('id: select', 1)[1].split('      - name: Resume an existing', 1)[0]
        self.assertIn("always() && (steps.select.outcome == 'failure' || steps.select.outputs.found == 'true')", after)
        self.assertIn("path: ${{ runner.temp }}/qikvrt-writer-acquire/", after)
        self.assertIn("actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a", after)


def fenced_fixture(test):
    temporary = tempfile.TemporaryDirectory()
    test.addCleanup(temporary.cleanup)
    environment = mock.patch.dict(os.environ, RUNNER_TEMP=temporary.name)
    environment.start()
    test.addCleanup(environment.stop)
    # These existing fairness/transport tests model independent native runs.
    # Identity rejection itself remains covered by the fence/bootstrap TEMDD.
    helper = controller._writer_fence()
    helper._claim_identity = lambda api, run_id: f"fixture-native-run:{run_id}:1"
    binding = mock.patch.object(controller, "_writer_fence", return_value=helper)
    binding.start()
    test.addCleanup(binding.stop)


class FairSelfHealHandoffIntegrationTests(unittest.TestCase):
    """Exercise both production functions against one persistent REST state.

    Selection turns and self-heal materialization are distinct native lanes.
    Their shared PR/ref inventory must preserve fairness and exactly bounded
    handoffs, including partial failures and later resumption.
    """

    def setUp(self):
        fenced_fixture(self)
        from tools import qikvrt_self_heal_pr_materializer as materializer
        self.materializer = materializer
        fingerprint = "f" * 64
        self.candidate = materializer.Candidate(
            REPOSITORY, MAIN, "b" * 40,
            controller.candidate_identity(MAIN, fingerprint),
            ("SHA256SUMS.txt",), fingerprint)
        self.api = MemoryREST()
        self.candidate_head = "c" * 40
        self.api.refs["refs/heads/" + self.candidate.branch] = {
            "ref": "refs/heads/" + self.candidate.branch,
            "object": {"sha": self.candidate_head}}
        self.materializer_calls = []
        self.create_mode = "ok"
        self.git = mock.Mock(side_effect=AssertionError(
            "An existing branch must not create or rewrite local Git objects"))

    def materializer_api(self, method, path, payload=None):
        from urllib.parse import parse_qs, urlsplit
        prefix = "repos/" + REPOSITORY + "/"
        self.assertTrue(path.startswith(prefix))
        path = path.removeprefix(prefix)
        self.materializer_calls.append((method, path, copy.deepcopy(payload)))
        if method == "GET" and path.startswith("git/ref/"):
            value = self.api.ref("refs/" + path.removeprefix("git/ref/"))
            if value is None:
                raise self.materializer.ApiFailure(404)
            value["object"]["type"] = "commit"
            return value
        if method == "GET" and path.startswith("git/commits/"):
            self.assertEqual(path.split("/")[-1], self.candidate_head)
            return {"sha": self.candidate_head,
                    "tree": {"sha": self.candidate.tree},
                    "parents": [{"sha": MAIN}]}
        if method == "GET" and path.startswith("pulls?"):
            query = parse_qs(urlsplit(path).query)
            self.assertEqual(query["state"], ["all"])
            self.assertNotIn("base", query)
            branch = query["head"][0].split(":", 1)[1]
            return copy.deepcopy([p for p in self.api.prs
                                  if p["head"]["ref"] == branch])
        if method == "POST" and path == "pulls":
            self.api.posts.append((method, path, copy.deepcopy(payload)))
            if self.create_mode == "denied":
                raise self.materializer.ApiFailure(403)
            number = max(p["number"] for p in self.api.prs) + 1
            value = pr(number, self.candidate_head)
            value["head"]["ref"] = payload["head"]
            value["body"] = payload["body"]
            value["draft"] = payload["draft"]
            self.api.prs.append(value)
            if self.create_mode == "lost_after_effect":
                raise self.materializer.ApiFailure(None)
            return copy.deepcopy(value)
        return self.api.call(method, path, payload)

    def materialize(self):
        return self.materializer.materialize(
            self.candidate, self.materializer_api, self.git)

    def claim(self, run):
        return controller.claim_pr_plan(
            self.api, controller.observe_pr_plan(self.api), run)

    def assert_boundaries(self, original):
        self.assertEqual(self.api.prs[:2], original)
        self.assertEqual(self.api.ref("refs/heads/main")["object"]["sha"], MAIN)
        self.assertEqual(self.api.ref("refs/heads/" + self.candidate.branch)
                         ["object"]["sha"], self.candidate_head)
        self.git.assert_not_called()
        self.assertTrue(all(path in ("git/refs", "git/commits", "updateRefs", "pulls")
                            for _, path, _ in self.api.posts))
        for _, path, payload in self.api.posts:
            if path == "git/refs":
                self.assertTrue(payload["ref"].startswith(controller.CONTINUATION_REFS))

    def test_missing_self_heal_pr_then_read_only_resume_preserves_rotation(self):
        original = copy.deepcopy(self.api.prs)
        self.assertEqual(self.claim(1)["selected"]["pull_request"], 437)
        first = self.materialize()
        self.assertEqual(first["state"], "PR_MATERIALIZED")
        # The materializer must not manufacture continuation opt-in.
        self.assertFalse(controller.eligible_pr(self.api.prs[-1], REPOSITORY))
        writes = copy.deepcopy(self.api.posts)
        second = self.materialize()
        self.assertEqual(second["state"], "NOOP")
        self.assertEqual(first["transition_fingerprint"], second["transition_fingerprint"])
        self.assertEqual(self.api.posts, writes)
        self.assertEqual(self.claim(2)["selected"]["pull_request"], 459)
        self.assertEqual(sum(path == "pulls" for _, path, _ in self.api.posts), 1)
        self.assert_boundaries(original)

    def test_denied_materialization_does_not_starve_next_pr_and_can_resume(self):
        original = copy.deepcopy(self.api.prs)
        self.assertEqual(self.claim(10)["selected"]["pull_request"], 437)
        self.create_mode = "denied"
        blocked = self.materialize()
        self.assertEqual(blocked["state"], "HOLD")
        self.assertEqual(blocked["first_blocker"], "PR_WRITER_CAPABILITY_UNAVAILABLE")
        self.assertFalse(blocked["handoff_effect_verified"])
        self.assertEqual(self.claim(11)["selected"]["pull_request"], 459)
        self.create_mode = "ok"
        self.assertEqual(self.materialize()["state"], "PR_MATERIALIZED")
        self.assertEqual(self.materialize()["state"], "NOOP")
        self.assertEqual(len(self.api.prs), 3)
        self.assertEqual(sum(path == "pulls" for _, path, _ in self.api.posts), 2)
        self.assertEqual(self.claim(12)["selected"]["pull_request"], 437)
        self.assert_boundaries(original)

    def test_lost_pr_response_and_replayed_run_cannot_duplicate_effects(self):
        original = copy.deepcopy(self.api.prs)
        plan = controller.observe_pr_plan(self.api)
        self.assertEqual(controller.claim_pr_plan(self.api, plan, 20)["state"],
                         "SELECTION_CLAIMED")
        self.create_mode = "lost_after_effect"
        self.assertEqual(self.materialize()["state"], "PR_MATERIALIZED")
        writes = copy.deepcopy(self.api.posts)
        self.assertEqual(self.materialize()["state"], "NOOP")
        self.assertEqual(controller.claim_pr_plan(self.api, plan, 20)["state"],
                         "DUPLICATE_RUN_NOOP")
        self.assertEqual(self.api.posts, writes)
        self.assertEqual(sum(path == "pulls" for _, path, _ in self.api.posts), 1)
        self.assertEqual(self.claim(21)["selected"]["pull_request"], 459)
        self.assert_boundaries(original)

    def test_existing_opted_in_self_heal_pr_keeps_service_age_after_noop(self):
        self.assertEqual(self.materialize()["state"], "PR_MATERIALIZED")
        # Explicit fixture opt-in represents an independent Owner decision.
        self.api.prs[-1]["body"] += "\n" + controller.PR_MARKER
        selected = []
        for run in range(30, 36):
            selected.append(self.claim(run)["selected"]["pull_request"])
            if selected[-1] == self.api.prs[-1]["number"]:
                writes = copy.deepcopy(self.api.posts)
                metadata = copy.deepcopy(self.api.prs[-1])
                self.assertEqual(self.materialize()["state"], "NOOP")
                self.assertEqual(self.api.prs[-1], metadata)
                self.assertEqual(self.api.posts, writes)
        self.assertEqual(selected, [437, 459, 460] * 2)
        self.assertEqual(sum(path == "pulls" for _, path, _ in self.api.posts), 1)

    def test_shared_main_drift_blocks_both_lanes_without_post_claim_effects(self):
        original = copy.deepcopy(self.api.prs)
        plan = self.claim(40)
        self.api.refs["refs/heads/main"]["object"]["sha"] = "e" * 40
        writes = copy.deepcopy(self.api.posts)
        result = self.materialize()
        self.assertEqual(result["first_blocker"], "BASE_DRIFT")
        self.assertFalse(result["handoff_effect_verified"])
        with self.assertRaisesRegex(controller.SelfHealBlock, "current main changed"):
            controller.handoff_pr(self.api, plan, plan["selected"]["head_sha"])
        self.assertEqual(self.api.posts, writes)
        self.assertEqual(self.api.prs, original)
        self.assertFalse(result["code_owner_approval_verified"])
        self.assertFalse(result["main_activation_verified"])
        self.assertFalse(result["EFFECT_ACK_DONE"])
        self.assertFalse(result["PREDECESSOR_EVIDENCE_TRANSFER"])


class FairContinuationRegressionTests(unittest.TestCase):
    def setUp(self):
        fenced_fixture(self)

    def test_initial_selection_uses_legacy_service_without_touching_459(self):
        api = MemoryREST()
        api.comments[437] = [{"user": {"login": "github-actions[bot]"},
                              "body": controller.CONTINUATION_MARKER + "\nold receipt",
                              "created_at": "2026-10-08T09:26:01Z"}]
        original = copy.deepcopy(api.prs[1])
        plan = controller.observe_pr_plan(api)
        self.assertEqual(plan['selected']['pull_request'], 459)
        self.assertEqual(api.prs[1], original)
        self.assertEqual(api.posts, [])

    def test_many_noops_rotate_all_prs_without_branch_changes_or_handoffs(self):
        api = MemoryREST([pr(500), pr(459), pr(437)])
        selected = []
        for run_id in range(1, 13):
            result = controller.claim_pr_plan(api, controller.observe_pr_plan(api), run_id)
            selected.append(result['selected']['pull_request'])
        self.assertEqual(selected, [437, 459, 500] * 4)
        self.assertTrue(all(path in ('git/commits', 'updateRefs') for _, path, _ in api.posts))
        self.assertTrue(all(change['beforeOid'] == change['afterOid']
                            for changes in api.atomic_calls for change in changes
                            if change['name'].startswith('refs/heads/')))

    def test_noop_cannot_publish_a_successor(self):
        api = MemoryREST()
        plan = controller.observe_pr_plan(api)
        with self.assertRaisesRegex(controller.SelfHealBlock, 'NOOP'):
            controller.export_rest_successor(api, ROOT, plan, plan['selected']['head_sha'])
        self.assertEqual(api.posts, [])

    def test_new_heads_and_updated_at_do_not_reset_fairness(self):
        api = MemoryREST()
        controller.claim_pr_plan(api, controller.observe_pr_plan(api), 100)
        api.prs[0]['head']['sha'] = 'f' * 40
        api.prs[0]['updated_at'] = '2099-01-01T00:00:00Z'
        plan = controller.observe_pr_plan(api)
        self.assertEqual(plan['selected']['pull_request'], 459)
        controller.claim_pr_plan(api, plan, 101)
        self.assertEqual(controller.observe_pr_plan(api)['selected']['pull_request'], 437)

    def test_out_of_order_native_run_ids_still_rotate_by_actual_claim_order(self):
        api = MemoryREST([pr(437), pr(459), pr(500)])
        result = []
        for run_id in [100, 5, 999, 1, 888, 7]:
            plan = controller.claim_pr_plan(api, controller.observe_pr_plan(api), run_id)
            result.append(plan['selected']['pull_request'])
        self.assertEqual(result, [437, 459, 500] * 2)

    def test_changed_head_after_observation_fails_before_any_claim(self):
        api = MemoryREST()
        plan = controller.observe_pr_plan(api)
        api.prs[0]['head']['sha'] = 'e' * 40
        with self.assertRaisesRegex(controller.SelfHealBlock, 'exact head'):
            controller.claim_pr_plan(api, plan, 1)
        self.assertEqual(api.posts, [])

    def test_opt_out_after_observation_fails_before_any_claim(self):
        api = MemoryREST()
        plan = controller.observe_pr_plan(api)
        api.prs[0]['body'] = ''
        with self.assertRaises(controller.SelfHealBlock): controller.claim_pr_plan(api, plan, 1)
        self.assertEqual(api.posts, [])

    def test_ineligible_prs_cannot_enter_the_queue(self):
        for mutation in ('closed', 'ready', 'fork', 'base', 'main_head', 'marker'):
            value = pr(437)
            if mutation == 'closed': value['state'] = 'closed'
            elif mutation == 'ready': value['draft'] = False
            elif mutation == 'fork': value['head']['repo']['full_name'] = 'someone/qik-vrt'
            elif mutation == 'base': value['base']['ref'] = 'develop'
            elif mutation == 'main_head': value['head']['ref'] = 'main'
            else: value['body'] = ''
            self.assertEqual(controller.rank_prs([value], REPOSITORY, [], {}), [])

    def test_legacy_user_text_cannot_forge_native_service_age(self):
        comments = {437: [{'user': {'login': 'someone'}, 'body': controller.CONTINUATION_MARKER + '\n', 'created_at': '2099'}]}
        ranked = controller.rank_prs([pr(459), pr(437)], REPOSITORY, [], comments)
        self.assertEqual([p['pull_request'] for p in ranked], [437, 459])

    def test_malformed_attempt_inventory_fails_closed(self):
        with self.assertRaises(controller.SelfHealBlock):
            controller.rank_prs([pr(437)], REPOSITORY, [{'ref': 'refs/other', 'object': {'sha': MAIN}}], {})

    def test_native_run_rerun_is_noop_even_when_queue_would_rotate(self):
        api = MemoryREST()
        controller.claim_pr_plan(api, controller.observe_pr_plan(api), 1)
        count = len(api.posts)
        result = controller.claim_pr_plan(api, controller.observe_pr_plan(api), 1)
        self.assertEqual(result['state'], 'DUPLICATE_RUN_NOOP')
        self.assertIsNone(result['selected'])
        self.assertEqual(len(api.posts), count)

    def test_parallel_stale_plans_have_one_atomic_turn_winner(self):
        api = MemoryREST()
        plan = controller.observe_pr_plan(api)
        api.barrier = threading.Barrier(2)
        def claim(run_id):
            try: return controller.claim_pr_plan(api, copy.deepcopy(plan), run_id)['state']
            except controller.SelfHealBlock: return 'BLOCK'
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(claim, [1, 2]))
        self.assertEqual(results.count('SELECTION_CLAIMED'), 1)
        self.assertEqual(len(api.pages('git/matching-refs/qikvrt/pr-continuation/attempts/')), 1)
        api.barrier = None
        self.assertEqual(controller.observe_pr_plan(api)['selected']['pull_request'], 459)

    def prepare_handoff(self):
        api = MemoryREST()
        plan = controller.claim_pr_plan(api, controller.observe_pr_plan(api), 1)
        candidate = 'c' * 40
        api.prs[0]['head']['sha'] = candidate
        return api, plan, candidate

    def test_handoff_has_one_status_dispatch_and_comment_on_repeat(self):
        api, plan, candidate = self.prepare_handoff()
        first = controller.handoff_pr(api, plan, candidate)
        count = len(api.posts)
        second = controller.handoff_pr(api, plan, candidate)
        self.assertEqual(first, second)
        self.assertEqual(len(api.posts), count)
        self.assertEqual(first['workflow_admission'], 'UNESTABLISHED')
        self.assertFalse(first['main_activation'])

    def test_ambiguous_dispatch_is_never_replayed_and_does_not_starve_other_pr(self):
        api, plan, candidate = self.prepare_handoff()
        api.failures['dispatches'] = True
        with self.assertRaises(controller.SelfHealBlock): controller.handoff_pr(api, plan, candidate)
        with self.assertRaisesRegex(controller.SelfHealBlock, 'DISPATCH_OUTCOME_UNESTABLISHED'):
            controller.handoff_pr(api, plan, candidate)
        self.assertEqual(sum(path == 'dispatches' for _, path, _ in api.posts), 1)
        self.assertEqual(controller.observe_pr_plan(api)['selected']['pull_request'], 459)

    def test_ambiguous_delivered_comment_is_recovered_by_get_without_duplicate(self):
        api, plan, candidate = self.prepare_handoff()
        api.failures['issues/437/comments'] = True
        with self.assertRaises(controller.SelfHealBlock): controller.handoff_pr(api, plan, candidate)
        self.assertEqual(controller.handoff_pr(api, plan, candidate)['state'], 'HANDOFF_SUBMITTED')
        self.assertEqual(sum(path == 'issues/437/comments' for _, path, _ in api.posts), 1)

    def test_status_outcome_can_be_reobserved_without_duplicate_status(self):
        api, plan, candidate = self.prepare_handoff()
        api.failures['statuses/' + candidate] = True
        with self.assertRaises(controller.SelfHealBlock): controller.handoff_pr(api, plan, candidate)
        controller.handoff_pr(api, plan, candidate)
        self.assertEqual(sum(path.startswith('statuses/') for _, path, _ in api.posts), 1)

    def test_rejected_handoff_cannot_starve_the_next_pr_or_claim_admission(self):
        api, plan, candidate = self.prepare_handoff()
        api.rejections[('POST', 'dispatches')] = True
        with self.assertRaisesRegex(controller.SelfHealBlock, '403'):
            controller.handoff_pr(api, plan, candidate)
        next_plan = controller.claim_pr_plan(api, controller.observe_pr_plan(api), 2)
        self.assertEqual(next_plan['selected']['pull_request'], 459)
        self.assertFalse(any(path == 'dispatches' for _, path, _ in api.posts))

    def test_existing_successor_resumes_handoff_without_another_commit(self):
        api, plan, candidate = self.prepare_handoff()
        selected = plan['selected']
        ref = controller.CONTINUATION_REFS + f"effects/437/{selected['head_sha']}-{MAIN}/successor"
        api.create_once(ref, candidate)
        controller.claim_pr_plan(api, controller.observe_pr_plan(api), 2)  # 459
        resumed = controller.claim_pr_plan(api, controller.observe_pr_plan(api), 3)
        self.assertTrue(resumed['selected']['resume_handoff'])
        self.assertEqual(resumed['selected']['source_head_sha'], selected['head_sha'])
        self.assertEqual(resumed['selected']['head_sha'], candidate)
        self.assertTrue(all(path in ('git/refs', 'git/commits', 'updateRefs') for _, path, _ in api.posts))

    def test_changed_head_before_handoff_has_no_external_effect(self):
        api, plan, candidate = self.prepare_handoff()
        api.prs[0]['head']['sha'] = 'd' * 40
        count = len(api.posts)
        with self.assertRaises(controller.SelfHealBlock): controller.handoff_pr(api, plan, candidate)
        self.assertEqual(len(api.posts), count)

    def test_action_required_is_neither_selected_as_success_nor_approved(self):
        api = MemoryREST()
        api.prs[0]['workflow_conclusion'] = 'action_required'
        plan = controller.observe_pr_plan(api)
        self.assertEqual(plan['selected']['pull_request'], 437)
        controller.claim_pr_plan(api, plan, 1)
        self.assertFalse(any('approve' in path or 'rerun' in path for _, path, _ in api.posts))

    def test_complete_shell_noop_preserves_git_head_and_has_only_rest_gets(self):
        source = CONTINUATION.read_text()
        marker = '      - name: Continue exact draft head through deterministic repairs\n'
        block = source[source.index(marker):].split('        run: |\n', 1)[1].split('\n      - name:', 1)[0]
        script = textwrap.dedent(block)
        with tempfile.TemporaryDirectory() as directory:
            parent = pathlib.Path(directory); root = parent / 'repo'; root.mkdir()
            (root / 'tools').mkdir()
            (root / 'tools/qikvrt_autonomous_self_heal.py').write_text("print('{\"state\":\"NOOP\",\"changed_paths\":[]}')\n")
            def git(*args): return subprocess.check_output(['git', *args], cwd=root, stderr=subprocess.DEVNULL).decode().strip()
            git('init', '-b', 'main'); git('config', 'user.name', 'test'); git('config', 'user.email', 'test@example.invalid')
            git('add', '.'); git('commit', '-m', 'initial'); head = git('rev-parse', 'HEAD')
            runtime = parent / 'runtime'; runtime.mkdir()
            (runtime / 'qikvrt-pr-controller.py').write_text("import sys\nassert sys.argv[1]=='pr-import'\n")
            bindir = parent / 'bin'; bindir.mkdir()
            gh = bindir / 'gh'
            gh.write_text("#!/usr/bin/env python3\nimport os,sys,json\n"
                          "with open(os.environ['REST_CALL_LOG'],'a') as f:f.write(' '.join(sys.argv[1:])+'\\n')\n"
                          "head=os.environ['EXPECTED_HEAD']\n"
                          "print(json.dumps({'merge_base_commit':{'sha':head}}) if any('/compare/' in a for a in sys.argv) else head)\n")
            gh.chmod(0o755)
            env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ['PATH'], RUNNER_TEMP=str(runtime),
                       EXPECTED_HEAD=head, PR_NUMBER='437', BASE_REF='main', HEAD_REF='work/pr-437',
                       GITHUB_REPOSITORY=REPOSITORY, REST_CALL_LOG=str(parent / 'rest.log'))
            script = script.replace('/tmp/qikvrt-', str(runtime / 'qikvrt-'))
            completed = subprocess.run(['bash', '-e'], input=script, cwd=root, env=env,
                                       text=True, capture_output=True, timeout=30)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(git('rev-parse', 'HEAD'), head)
            self.assertEqual(git('rev-list', '--count', 'HEAD'), '1')
            self.assertEqual(git('status', '--porcelain'), '')
            calls = (parent / 'rest.log').read_text()
            self.assertNotIn('POST', calls); self.assertNotIn('PATCH', calls)


def git_bytes(root, *args, data=None, env=None):
    return subprocess.check_output(['git', *args], cwd=root, input=data,
                                   env=env, stderr=subprocess.DEVNULL)


def commit_metadata(root, sha):
    raw = git_bytes(root, 'cat-file', 'commit', sha).decode()
    headers, message = raw.split('\n\n', 1)
    result = {'sha': sha, 'parents': [], 'message': message.removesuffix('\n'), 'verification': {}}
    for line in headers.splitlines():
        if line.startswith('tree '): result['tree'] = {'sha': line.split()[1]}
        elif line.startswith('parent '): result['parents'].append({'sha': line.split()[1]})
        elif line.startswith(('author ', 'committer ')):
            role, identity = line.split(' ', 1)
            name, remainder = identity.rsplit(' <', 1)
            email, stamp, zone = remainder.replace('>', '').split()
            result[role] = {'name': name, 'email': email,
                            'date': datetime.datetime.fromtimestamp(int(stamp), datetime.timezone.utc).isoformat()}
    return result


class GitDataREST(MemoryREST):
    """Compute Git-data responses from independent real Git object/index logic."""
    def __init__(self, root, main, source):
        super().__init__([pr(437, source)])
        self.root = root
        self.refs['refs/heads/main']['object']['sha'] = main
        self.prs[0]['base']['sha'] = main

    def call(self, method, path, payload=None):
        if method == 'GET' and path.startswith('git/commits/'):
            return commit_metadata(self.root, path.split('/')[-1])
        if method == 'GET' and path.startswith('git/trees/'):
            sha = path.split('/')[-1].split('?')[0]
            options = ('-r', '-t') if '?recursive=1' in path else ()
            records = git_bytes(self.root, 'ls-tree', *options, '-z', sha).split(b'\0')
            entries = []
            for record in records:
                if not record: continue
                info, name = record.split(b'\t', 1); mode, kind, identity = info.decode().split()
                entries.append({'path': name.decode(), 'mode': mode, 'type': kind, 'sha': identity})
            return {'sha': sha, 'tree': entries, 'truncated': False}
        if method == 'GET' and path.startswith('git/blobs/'):
            raw = git_bytes(self.root, 'cat-file', 'blob', path.split('/')[-1])
            return {'content': base64.b64encode(raw).decode(), 'encoding': 'base64'}
        if method == 'POST' and path == 'git/blobs':
            sha = git_bytes(self.root, 'hash-object', '-w', '--stdin', data=base64.b64decode(payload['content'])).decode().strip()
            result = {'sha': sha}
        elif method == 'POST' and path == 'git/trees':
            with tempfile.TemporaryDirectory() as directory:
                env = dict(os.environ, GIT_INDEX_FILE=str(pathlib.Path(directory) / 'index'))
                git_bytes(self.root, 'read-tree', payload['base_tree'], env=env)
                entries = []
                for item in payload['tree']:
                    mode, sha = (item['mode'], item['sha']) if item['sha'] else ('0', '0' * 40)
                    entries.append(f"{mode} {sha}\t{item['path']}".encode() + b'\0')
                git_bytes(self.root, 'update-index', '-z', '--index-info', env=env, data=b''.join(entries))
                result = {'sha': git_bytes(self.root, 'write-tree', env=env).decode().strip()}
        elif method == 'POST' and path == 'git/commits':
            headers = ['tree ' + payload['tree'], *['parent ' + p for p in payload['parents']]]
            for role in ('author', 'committer'):
                identity = payload.get(role, {'name': 'native fixture', 'email': 'fixture@example.invalid',
                                              'date': '2026-10-08T12:00:00+00:00'})
                date = datetime.datetime.fromisoformat(identity['date'])
                zone = date.strftime('%z')
                headers.append(f"{role} {identity['name']} <{identity['email']}> {int(date.timestamp())} {zone}")
            # Model GitHub faithfully: the message is stored verbatim, no newline added.
            raw = ('\n'.join(headers) + '\n\n' + payload['message']).encode()
            result = {'sha': git_bytes(self.root, 'hash-object', '-w', '-t', 'commit', '--stdin', data=raw).decode().strip()}
        elif method == 'PATCH' and path.startswith('git/refs/heads/'):
            assert payload['force'] is False
            self.prs[0]['head']['sha'] = payload['sha']
            result = {'object': {'sha': payload['sha']}}
        else:
            return super().call(method, path, payload)
        self.posts.append((method, path, copy.deepcopy(payload)))
        return result


class RESTTransportRegressionTests(unittest.TestCase):
    def setUp(self):
        fenced_fixture(self)
        self.directory = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.directory.name) / 'source'; self.root.mkdir()
        git_bytes(self.root, 'init', '-b', 'main')
        git_bytes(self.root, 'config', 'user.name', 'test'); git_bytes(self.root, 'config', 'user.email', 'test@example.invalid')
        # The REST fixture serves unsigned commit objects; a machine-wide
        # commit.gpgsign=true would add a gpgsig header it cannot reproduce.
        git_bytes(self.root, 'config', 'commit.gpgsign', 'false')
        (self.root / 'file.cmd').write_bytes(b'first\nsecond\n')
        (self.root / 'nested').mkdir(); (self.root / 'nested/run.sh').write_text('#!/bin/sh\nexit 0\n')
        (self.root / 'nested/run.sh').chmod(0o755)
        self.env = dict(os.environ, GIT_AUTHOR_DATE='2026-10-08T12:00:00+0000', GIT_COMMITTER_DATE='2026-10-08T12:00:00+0000')
        self.commit('initial')
        self.initial = git_bytes(self.root, 'rev-parse', 'HEAD').decode().strip()

    def tearDown(self): self.directory.cleanup()

    def commit(self, message):
        git_bytes(self.root, 'add', '.')
        git_bytes(self.root, 'commit', '-m', message, env=self.env)
        return git_bytes(self.root, 'rev-parse', 'HEAD').decode().strip()

    def plan(self, api):
        return controller.claim_pr_plan(api, controller.observe_pr_plan(api), 1)

    def test_rest_snapshot_recovers_raw_archive_bytes_and_executable_modes(self):
        api = GitDataREST(self.root, self.initial, self.initial)
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode='w:gz') as bundle:
            for relative in ('file.cmd', 'nested/run.sh'):
                raw = (self.root / relative).read_bytes()
                if relative == 'file.cmd': raw = raw.replace(b'\n', b'\r\n')
                info = tarfile.TarInfo('archive-root/' + relative); info.size = len(raw); info.mode = 0o644
                bundle.addfile(info, io.BytesIO(raw))
        real_run = subprocess.run
        def archive_run(command, **kwargs):
            if command[0] == 'gh':
                self.assertEqual(command[1:4], ['api', '--method', 'GET'])
                kwargs['stdout'].write(archive.getvalue())
                return subprocess.CompletedProcess(command, 0, stderr=b'')
            return real_run(command, **kwargs)
        target = pathlib.Path(self.directory.name) / 'target'
        with mock.patch.object(controller.subprocess, 'run', side_effect=archive_run):
            controller.import_rest_snapshot(api, target, self.initial, checkout=True)
        self.assertEqual(git_bytes(target, 'rev-parse', 'HEAD').decode().strip(), self.initial)
        self.assertEqual(git_bytes(target, 'rev-parse', 'HEAD^{tree}'), git_bytes(self.root, 'rev-parse', 'HEAD^{tree}'))
        self.assertEqual((target / 'file.cmd').read_bytes(), (self.root / 'file.cmd').read_bytes())
        self.assertTrue((target / 'nested/run.sh').stat().st_mode & 0o111)
        self.assertEqual(git_bytes(target, 'status', '--porcelain'), b'')
        self.assertEqual(api.posts, [])

    def test_non_utc_original_commit_is_recovered_without_rewriting_it(self):
        self.env.update(GIT_AUTHOR_DATE='2026-10-08T15:00:00+0300', GIT_COMMITTER_DATE='2026-10-08T15:00:00+0300')
        (self.root / 'file.cmd').write_text('changed\n'); sha = self.commit('time zone')
        api = GitDataREST(self.root, sha, sha)
        target = pathlib.Path(self.directory.name) / 'other'; target.mkdir(); git_bytes(target, 'init')
        controller.import_rest_commit(api, target, sha)
        self.assertEqual(git_bytes(target, 'cat-file', 'commit', sha), git_bytes(self.root, 'cat-file', 'commit', sha))

    def test_signed_raw_commit_import_preserves_signature_without_claiming_validity(self):
        metadata = commit_metadata(self.root, self.initial)
        unsigned = git_bytes(self.root, 'cat-file', 'commit', self.initial).decode()
        headers, message = unsigned.split('\n\n', 1)
        signature = '-----BEGIN PGP SIGNATURE-----\nfixture bytes\n-----END PGP SIGNATURE-----\n'
        raw = (headers + '\ngpgsig ' + '\n '.join(signature.rstrip('\n').split('\n')) + '\n\n' + message).encode()
        sha = git_bytes(self.root, 'hash-object', '-w', '-t', 'commit', '--stdin', data=raw).decode().strip()
        metadata.update(sha=sha, verification={'payload': unsigned, 'signature': signature, 'verified': False})
        api = GitDataREST(self.root, self.initial, self.initial)
        original_call = api.call
        api.call = lambda method, path, payload=None: metadata if path == 'git/commits/' + sha else original_call(method, path, payload)
        target = pathlib.Path(self.directory.name) / 'signed'; target.mkdir(); git_bytes(target, 'init')
        controller.import_rest_commit(api, target, sha)
        self.assertEqual(git_bytes(target, 'cat-file', 'commit', sha), raw)

    def test_shallow_rest_merge_uses_explicit_common_ancestor_and_two_parents(self):
        (self.root / 'main.txt').write_text('main addition\n'); main = self.commit('main change')
        git_bytes(self.root, 'checkout', '-b', 'work', self.initial)
        (self.root / 'draft.txt').write_text('draft addition\n'); source = self.commit('draft change')
        # Test the actual primitive used by the workflow, even when both source
        # commits are shallow and local ancestry walking cannot supply a base.
        (self.root / '.git/shallow').write_text(main + '\n' + source + '\n' + self.initial + '\n')
        result = git_bytes(self.root, 'merge-tree', '--write-tree', '--name-only', '-z',
                           '--merge-base=' + self.initial, source, main)
        tree = result.split(b'\0', 1)[0].decode()
        successor = git_bytes(self.root, 'commit-tree', tree, '-p', source, '-p', main,
                              '-m', 'merge', env=self.env).decode().strip()
        metadata = commit_metadata(self.root, successor)
        self.assertEqual([p['sha'] for p in metadata['parents']], [source, main])
        self.assertEqual(git_bytes(self.root, 'show', successor + ':main.txt'), b'main addition\n')
        self.assertEqual(git_bytes(self.root, 'show', successor + ':draft.txt'), b'draft addition\n')

    def _successor_case(self):
        (self.root / 'file.cmd').write_text('main\n'); main = self.commit('main change')
        git_bytes(self.root, 'checkout', '-b', 'work', self.initial)
        (self.root / 'new.txt').write_text('draft\n'); source = self.commit('draft change')
        (self.root / 'file.cmd').write_text('main\n'); (self.root / 'nested/run.sh').unlink()
        git_bytes(self.root, 'add', '.')
        tree = git_bytes(self.root, 'write-tree').decode().strip()
        candidate = git_bytes(self.root, 'commit-tree', tree, '-p', source, '-p', main,
                              '-m', 'legitimate successor', env=self.env).decode().strip()
        return main, source, candidate

    def test_lagging_pull_request_head_after_verified_publication_is_not_a_block(self):
        # Run 51236733657: branch and receipt were at the successor while
        # GET pulls/N still reported the source head.
        main, source, candidate = self._successor_case()
        api = GitDataREST(self.root, main, source); plan = self.plan(api)
        real_call = api.call
        def lagging(method, path, payload=None):
            value = real_call(method, path, payload)
            if method == 'GET' and path == f"pulls/{plan['selected']['pull_request']}" and api.atomic_calls:
                value = copy.deepcopy(value); value['head']['sha'] = source
            return value
        api.call = lagging
        controller.export_rest_successor(api, self.root, plan, candidate)
        self.assertEqual(api.ref('refs/heads/work/pr-437')['object']['sha'], candidate)

    def test_post_publication_readback_still_blocks_on_foreign_head_or_moved_main(self):
        main, source, candidate = self._successor_case()
        for mutation in ('foreign_head', 'main_moved', 'receipt_missing'):
            with self.subTest(mutation=mutation):
                api = GitDataREST(self.root, main, source); plan = self.plan(api)
                real_call, real_ref = api.call, api.ref
                def call(method, path, payload=None, real_call=real_call, api=api, plan=plan):
                    value = real_call(method, path, payload)
                    if (mutation == 'foreign_head' and method == 'GET' and api.atomic_calls
                            and path == f"pulls/{plan['selected']['pull_request']}"):
                        value = copy.deepcopy(value); value['head']['sha'] = 'f' * 40
                    return value
                def ref(name, real_ref=real_ref, api=api):
                    if api.atomic_calls and mutation == 'main_moved' and name == 'refs/heads/main':
                        return {'ref': name, 'object': {'sha': 'e' * 40}}
                    if api.atomic_calls and mutation == 'receipt_missing' and '/effects/' in name:
                        return None
                    return real_ref(name)
                api.call, api.ref = call, ref
                with self.assertRaises(controller.SelfHealBlock):
                    controller.export_rest_successor(api, self.root, plan, candidate)

    def test_rest_successor_exports_exact_tree_commit_and_nonforce_ref(self):
        (self.root / 'file.cmd').write_text('main\n'); main = self.commit('main change')
        git_bytes(self.root, 'checkout', '-b', 'work', self.initial)
        (self.root / 'new.txt').write_text('draft\n'); source = self.commit('draft change')
        (self.root / 'file.cmd').write_text('main\n'); (self.root / 'nested/run.sh').unlink()
        git_bytes(self.root, 'add', '.')
        tree = git_bytes(self.root, 'write-tree').decode().strip()
        candidate = git_bytes(self.root, 'commit-tree', tree, '-p', source, '-p', main,
                              '-m', 'legitimate successor', env=self.env).decode().strip()
        api = GitDataREST(self.root, main, source); plan = self.plan(api)
        controller.export_rest_successor(api, self.root, plan, candidate)
        self.assertEqual(api.prs[0]['head']['sha'], candidate)
        patches = [payload for method, _, payload in api.posts if method == 'PATCH']
        self.assertEqual(patches, [])
        publication = api.atomic_calls[-1]
        self.assertIn({'name': 'refs/heads/work/pr-437', 'beforeOid': source, 'afterOid': candidate}, publication)
        self.assertTrue(any(change['name'] == 'refs/qikvrt/pr-continuation/control'
                            and change['beforeOid'] == plan['control_sha'] for change in publication))
        commits = [payload for _, path, payload in api.posts if path == 'git/commits']
        self.assertEqual([commit for commit in commits if commit['parents'] == [source, main]][0]['tree'], tree)
        trees = [payload for _, path, payload in api.posts if path == 'git/trees']
        self.assertTrue(any(item['sha'] is None and item['path'] == 'nested/run.sh' for item in trees[0]['tree']))
        self.assertEqual(git_bytes(self.root, 'rev-parse', candidate + '^{tree}').decode().strip(), tree)

    def test_bad_remote_tree_never_advances_the_branch(self):
        (self.root / 'file.cmd').write_text('candidate\n'); candidate = self.commit('candidate')
        api = GitDataREST(self.root, self.initial, self.initial); plan = self.plan(api)
        real_call = api.call
        def bad_tree(method, path, payload=None):
            if method == 'POST' and path == 'git/trees': return {'sha': 'f' * 40}
            return real_call(method, path, payload)
        api.call = bad_tree
        with self.assertRaisesRegex(controller.SelfHealBlock, 'tree mismatch'):
            controller.export_rest_successor(api, self.root, plan, candidate)
        self.assertEqual(api.prs[0]['head']['sha'], self.initial)
        self.assertFalse(any(method == 'PATCH' for method, _, _ in api.posts))

    def ambiguous_tree_export(self, readback='matching', failure='502'):
        git_bytes(self.root, 'reset', '--hard', self.initial)
        (self.root / 'file.cmd').write_text('candidate\n')
        candidate = self.commit('candidate')
        api = GitDataREST(self.root, self.initial, self.initial)
        plan = self.plan(api)
        api.export_start = len(api.posts)
        original = api.call
        reads = []
        def call(method, path, payload=None):
            if method == 'POST' and path == 'git/trees':
                original(method, path, payload)
                if failure == 'timeout':
                    raise subprocess.TimeoutExpired(['gh', 'api'], 120)
                raise controller.SelfHealBlock(f'REST POST git/trees: {failure}; no automatic retry')
            if method == 'GET' and path.startswith('git/trees/'):
                reads.append(path)
                if readback == 'missing':
                    raise controller.SelfHealBlock('REST GET ' + path + ': 404; no automatic retry')
                result = original(method, path, payload)
                if readback == 'corrupt':
                    result['tree'][0]['sha'] = 'f' * 40
                elif readback == 'truncated':
                    result['truncated'] = True
                return result
            return original(method, path, payload)
        api.call = call
        return api, plan, candidate, reads

    def test_accepted_tree_with_lost_502_response_continues_after_exact_readback(self):
        api, plan, candidate, reads = self.ambiguous_tree_export()
        controller.export_rest_successor(api, self.root, plan, candidate)
        self.assertEqual(api.prs[0]['head']['sha'], candidate)
        tree = git_bytes(self.root, 'rev-parse', candidate + '^{tree}').decode().strip()
        self.assertEqual(reads, ['git/trees/' + tree])
        self.assertEqual(sum(path == 'git/trees' for _, path, _ in api.posts), 1)
        self.assertEqual(sum(method == 'PATCH' for method, _, _ in api.posts), 0)
        self.assertEqual(sum(path == 'updateRefs' for _, path, _ in api.posts[api.export_start:]), 1)

    def test_tree_transport_timeout_uses_one_readback_without_another_post(self):
        api, plan, candidate, reads = self.ambiguous_tree_export(failure='timeout')
        controller.export_rest_successor(api, self.root, plan, candidate)
        self.assertEqual(api.prs[0]['head']['sha'], candidate)
        self.assertEqual(len(reads), 1)
        self.assertEqual(sum(path == 'git/trees' for _, path, _ in api.posts), 1)

    def test_unresolved_tree_response_preserves_head_and_never_reposts(self):
        for response in ('missing', 'corrupt', 'truncated'):
            with self.subTest(response=response):
                api, plan, candidate, reads = self.ambiguous_tree_export(readback=response)
                with self.assertRaisesRegex(controller.SelfHealBlock, 'tree creation unresolved'):
                    controller.export_rest_successor(api, self.root, plan, candidate)
                self.assertEqual(api.prs[0]['head']['sha'], self.initial)
                self.assertEqual(len(reads), 1)
                self.assertEqual(sum(path == 'git/trees' for _, path, _ in api.posts), 1)
                self.assertFalse(any(path in ('git/commits', 'updateRefs') or method == 'PATCH'
                                     for method, path, _ in api.posts[api.export_start:]))

    def test_tree_permission_denial_is_not_reclassified_as_an_ambiguous_ack(self):
        api, plan, candidate, reads = self.ambiguous_tree_export(failure='403')
        with self.assertRaisesRegex(controller.SelfHealBlock, ': 403;'):
            controller.export_rest_successor(api, self.root, plan, candidate)
        self.assertEqual(reads, [])
        self.assertEqual(api.prs[0]['head']['sha'], self.initial)


class SuccessorCheckpointTests(unittest.TestCase):
    """The original failed exporter must not destroy a tested local successor."""

    def checkpoint_script(self):
        source = CONTINUATION.read_text(encoding='utf-8')
        start = '          # BEGIN tested-successor checkpoint\n'
        end = '          # END tested-successor checkpoint\n'
        self.assertIn(start, source, 'tested native work has no pre-publication checkpoint')
        self.assertLess(source.index(start), source.index(' pr-publish '))
        return textwrap.dedent(source.split(start, 1)[1].split(end, 1)[0])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = pathlib.Path(self.temp.name)
        self.root = self.parent / 'source'; self.root.mkdir()
        git_bytes(self.root, 'init', '-b', 'main')
        git_bytes(self.root, 'config', 'user.name', 'test')
        git_bytes(self.root, 'config', 'user.email', 'test@example.invalid')
        (self.root / 'original.txt').write_bytes(b'original\n')
        self.commit('initial')
        self.initial = git_bytes(self.root, 'rev-parse', 'HEAD').decode().strip()
        (self.root / 'main.txt').write_bytes(b'current main\n')
        self.main = self.commit('main addition')
        git_bytes(self.root, 'checkout', '-b', 'work', self.initial)
        (self.root / 'draft.bin').write_bytes(b'original\x00draft\xff\r\n')
        self.draft = self.commit('original draft')
        self.known = self.parent / 'known-parents.bundle'
        git_bytes(self.root, 'bundle', 'create', str(self.known), 'main', 'work')
        git_bytes(self.root, 'merge', '--no-ff', '-m', 'bounded main merge', 'main')
        (self.root / 'generated.txt').write_bytes(b'tested repair\n')
        self.candidate = self.commit('bounded repair')
        self.raw_commit = git_bytes(self.root, 'cat-file', 'commit', self.candidate)
        self.tree = git_bytes(self.root, 'rev-parse', 'HEAD^{tree}').decode().strip()
        (self.root / 'untracked-private-input.txt').write_bytes(b'not a repository source')
        self.runtime = self.parent / 'runtime'; self.runtime.mkdir()
        (self.runtime / 'qikvrt-pr-selection.json').write_text(json.dumps({
            'base_sha': self.main, 'selected': {'head_sha': self.draft, 'pull_request': 459}
        }))
        self.env = dict(os.environ, RUNNER_TEMP=str(self.runtime),
                        EXPECTED_HEAD=self.draft, OBSERVED_BASE=self.main,
                        candidate_head=self.candidate)

    def commit(self, message):
        git_bytes(self.root, 'add', '.')
        git_bytes(self.root, 'commit', '-m', message)
        return git_bytes(self.root, 'rev-parse', 'HEAD').decode().strip()

    def run_checkpoint(self, suffix=''):
        return subprocess.run(['bash', '-euo', 'pipefail'],
            input=self.checkpoint_script() + suffix, cwd=self.root, env=self.env,
            text=True, capture_output=True, timeout=30)

    def assert_recovery_after_source_loss(self):
        result = self.run_checkpoint('\nexit 2 # subsequent publication failed\n')
        self.assertEqual(result.returncode, 2, result.stderr)
        checkpoint = self.runtime / 'qikvrt-pr-successor-checkpoint'
        import hashlib
        for line in (checkpoint / 'SHA256SUMS').read_text().splitlines():
            digest, name = line.split('  ', 1)
            self.assertEqual(hashlib.sha256((checkpoint / name).read_bytes()).hexdigest(), digest)
        self.assertEqual((checkpoint / 'candidate-head.txt').read_text().strip(), self.candidate)
        self.assertEqual((checkpoint / 'candidate-tree.txt').read_text().strip(), self.tree)
        shutil.rmtree(self.root)
        restored = self.parent / 'restored'; restored.mkdir()
        git_bytes(restored, 'init')
        git_bytes(restored, '-c', 'protocol.allow=never', 'bundle', 'unbundle', str(self.known))
        git_bytes(restored, '-c', 'protocol.allow=never', 'bundle', 'unbundle', str(checkpoint / 'candidate.bundle'))
        self.assertEqual(git_bytes(restored, 'cat-file', 'commit', self.candidate), self.raw_commit)
        self.assertEqual(git_bytes(restored, 'rev-parse', self.candidate + '^{tree}').decode().strip(), self.tree)
        self.assertEqual(git_bytes(restored, 'show', self.candidate + ':draft.bin'), b'original\x00draft\xff\r\n')
        self.assertNotIn(b'untracked-private-input', git_bytes(restored, 'ls-tree', '-r', self.candidate))

    def test_checkpoint_recovers_original_successor_after_runner_source_is_lost(self):
        self.assert_recovery_after_source_loss()

    def test_shallow_rest_checkout_retains_the_exact_successor_and_parents(self):
        (self.root / '.git/shallow').write_text(self.main + '\n' + self.draft + '\n' + self.initial + '\n')
        self.assert_recovery_after_source_loss()

    def test_failed_checkpoint_stops_before_any_publication(self):
        (self.runtime / 'qikvrt-pr-successor-checkpoint').mkdir()
        marker = self.parent / 'publication-attempt'
        result = self.run_checkpoint('\nprintf POST > ' + str(marker) + '\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(marker.exists())

    def test_changed_tracked_bytes_are_not_checkpointed_as_the_tested_subject(self):
        (self.root / 'generated.txt').write_bytes(b'not the tested repair\n')
        result = self.run_checkpoint()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.runtime / 'qikvrt-pr-successor-checkpoint/candidate.bundle').exists())

    def test_failed_native_job_still_uploads_only_the_checkpoint_directory(self):
        source = CONTINUATION.read_text(encoding='utf-8')
        marker = '      - name: Retain tested successor after publication failure\n'
        self.assertIn(marker, source)
        step = source.split(marker, 1)[1].split('\n      - name:', 1)[0]
        self.assertIn('if: always()', step)
        self.assertIn('actions/upload-artifact@043fb46d1a93c77aae656e7c1c64a875d1fc6a0a', step)
        self.assertIn('path: ${{ runner.temp }}/qikvrt-pr-successor-checkpoint/', step)
        self.assertIn('if-no-files-found: ignore', step)
        self.assertNotIn('path: ${{ github.workspace }}', step)



class NoContentContinuationTests(unittest.TestCase):
    """An opted-in draft with an empty diff is not continued (24.12.: #459)."""

    def test_draft_with_zero_changed_files_is_excluded_and_reported(self):
        api = MemoryREST([pr(437), pr(459)])
        api.prs[1]["changed_files"] = 0
        api.prs[0]["changed_files"] = 3
        plan = controller.observe_pr_plan(api)
        self.assertEqual(plan["no_content"], [459])
        self.assertEqual([item["pull_request"] for item in plan["ranked"]], [437])

    def test_unknown_or_unreadable_count_keeps_the_candidate(self):
        api = MemoryREST([pr(437), pr(459)])
        api.rejections[("GET", "pulls/459")] = True
        plan = controller.observe_pr_plan(api)
        self.assertEqual(plan["no_content"], [])
        self.assertEqual(sorted(item["pull_request"] for item in plan["ranked"]), [437, 459])

    def test_boolean_is_not_a_count(self):
        api = MemoryREST([pr(459)])
        api.prs[0]["changed_files"] = False
        self.assertEqual(controller.observe_pr_plan(api)["no_content"], [])

if __name__ == "__main__":
    unittest.main()


class CauseBoundDeferralTests(unittest.TestCase):
    """R01-R07: an unclaimable head must not starve other eligible PRs."""

    def setUp(self):
        fenced_fixture(self)
        self.helper = controller._writer_fence()
        self.real_acquire = self.helper.acquire
        self.forbidden = {}          # pull request -> error type written to the journal
        self.acquire_calls = []

        def acquire(api, plan, run_id):
            number = plan["selected"]["pull_request"]
            self.acquire_calls.append(number)
            if number in self.forbidden:
                journal = pathlib.Path(os.environ["RUNNER_TEMP"], "qikvrt-writer-acquire",
                                       f"acquire-{run_id}-1-1")
                journal.mkdir(parents=True)
                (journal / "response.json").write_text(json.dumps({"returncode": 1, "stdout": json.dumps(
                    {"data": {"updateRefs": None}, "errors": [{"type": self.forbidden[number]}]})}))
                (journal / "readback.json").write_text(json.dumps(
                    {"state": "CLAIM_REJECTED", "automatic_retry": False}))
                blocked = self.helper.FenceBlocked("CLAIM_REJECTED")
                blocked.journal = journal
                raise blocked
            return self.real_acquire(api, plan, run_id)
        patcher = mock.patch.object(self.helper, "acquire", side_effect=acquire)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.api = MemoryREST([pr(459), pr(552)])
        self.seed_attempt(self.api)

    @staticmethod
    def seed_attempt(api):
        # 459 was served before; fair rotation therefore selects 552 first.
        name = controller.CONTINUATION_REFS + f"attempts/1-459-{459:040x}-{MAIN}-1"
        api.refs[name] = {"ref": name, "object": {"sha": f"{459:040x}"}}

    def run_once(self, run_id):
        try:
            return controller.claim_pr_plan(self.api, controller.observe_pr_plan(self.api), run_id)
        except controller.SelfHealBlock as exc:
            return {"blocked": str(exc)}

    def deferrals(self):
        return sorted(k for k in self.api.refs if "/deferrals/" in k)

    def test_r01_r02_r03_forbidden_head_is_deferred_and_other_pr_progresses(self):
        self.api.prs = [pr(552), pr(459)]
        self.forbidden[552] = "FORBIDDEN"
        first = self.run_once(10)
        self.assertEqual(first, {"blocked": "CLAIM_REJECTED_FORBIDDEN_DEFERRED"})
        self.assertEqual(self.deferrals(), [controller.CONTINUATION_REFS
                                            + f"deferrals/552/{552:040x}-{'5' * 40}-{controller.revalidation_period()}"])
        second = self.run_once(11)
        self.assertEqual(second["state"], "SELECTION_CLAIMED")
        self.assertEqual(second["selected"]["pull_request"], 459)
        for run_id in range(12, 16):
            self.assertEqual(self.run_once(run_id)["selected"]["pull_request"], 459)
        self.assertEqual(self.acquire_calls.count(552), 1)

    def test_r04_head_change_readmits_without_principal_impulse(self):
        self.forbidden[552] = "FORBIDDEN"
        self.api.prs = [pr(552), pr(459)]
        self.run_once(20)
        self.assertNotIn(552, [c["pull_request"] for c in controller.observe_pr_plan(self.api)["ranked"]])
        self.api.prs[0]["head"]["sha"] = "e" * 40
        del self.forbidden[552]
        ranked = [c["pull_request"] for c in controller.observe_pr_plan(self.api)["ranked"]]
        self.assertIn(552, ranked)

    def test_r04_workflow_change_on_main_readmits(self):
        self.forbidden[552] = "FORBIDDEN"
        self.api.prs = [pr(552)]
        self.run_once(30)
        self.assertIsNone(controller.observe_pr_plan(self.api)["selected"])
        self.api.workflows = "4" * 40
        self.assertEqual(controller.observe_pr_plan(self.api)["selected"]["pull_request"], 552)

    def test_r09_unrelated_main_changes_keep_deferral_and_459_progresses(self):
        self.forbidden[552] = "FORBIDDEN"
        self.api.prs = [pr(552), pr(459)]
        self.run_once(80)
        served = []
        for run_id in range(81, 91):
            # main moves before every run, but its workflow tree does not
            self.api.refs["refs/heads/main"]["object"]["sha"] = f"{run_id:040x}"
            for item in self.api.prs:
                item["base"]["sha"] = f"{run_id:040x}"
            result = self.run_once(run_id)
            served.append(result.get("selected", {}).get("pull_request"))
        self.assertEqual(served, [459] * 10)
        self.assertEqual(self.acquire_calls.count(552), 1)

    def test_r05_deferral_is_durable_state_not_process_memory(self):
        self.forbidden[552] = "FORBIDDEN"
        self.api.prs = [pr(552), pr(459)]
        self.run_once(40)
        fresh = MemoryREST([pr(552), pr(459)])
        fresh.refs = copy.deepcopy(self.api.refs)
        ranked = [c["pull_request"] for c in controller.observe_pr_plan(fresh)["ranked"]]
        self.assertEqual(ranked, [459])

    def test_non_forbidden_rejection_is_not_deferred(self):
        self.forbidden[552] = "STALE_DATA"
        self.api.prs = [pr(552), pr(459)]
        self.assertEqual(self.run_once(50), {"blocked": "CLAIM_REJECTED"})
        self.assertEqual(self.deferrals(), [])

    def test_missing_journal_is_not_deferred(self):
        self.api.prs = [pr(552)]
        with mock.patch.object(self.helper, "acquire", side_effect=self.helper.FenceBlocked("CLAIM_REJECTED")):
            self.assertEqual(self.run_once(60), {"blocked": "CLAIM_REJECTED"})
        self.assertEqual(self.deferrals(), [])

    def test_inconsistent_state_is_never_deferred(self):
        self.api.prs = [pr(552)]
        with mock.patch.object(self.helper, "acquire", side_effect=self.helper.FenceBlocked("CLAIM_STATE_INCONSISTENT")):
            self.assertEqual(self.run_once(70), {"blocked": "CLAIM_STATE_INCONSISTENT"})
        self.assertEqual(self.deferrals(), [])

    def test_malformed_deferral_inventory_blocks(self):
        name = controller.CONTINUATION_REFS + f"deferrals/552/{552:040x}-{'5' * 40}-{controller.revalidation_period()}"
        self.api.refs[name] = {"ref": name, "object": {"sha": "not-a-sha"}}
        with self.assertRaisesRegex(controller.SelfHealBlock, "malformed continuation deferral"):
            controller.observe_pr_plan(self.api)

    def test_r10_only_the_exact_attempt_journal_counts(self):
        self.api.prs = [pr(552)]
        # A FORBIDDEN journal of another attempt of the same run must not count.
        other = pathlib.Path(os.environ["RUNNER_TEMP"], "qikvrt-writer-acquire", "acquire-90-9-9")
        other.mkdir(parents=True)
        (other / "response.json").write_text(json.dumps({"stdout": json.dumps({"errors": [{"type": "FORBIDDEN"}]})}))
        (other / "readback.json").write_text(json.dumps({"state": "CLAIM_REJECTED", "automatic_retry": False}))
        own = pathlib.Path(os.environ["RUNNER_TEMP"], "own")
        own.mkdir()
        (own / "response.json").write_text(json.dumps({"stdout": json.dumps({"errors": [{"type": "STALE"}]})}))
        (own / "readback.json").write_text(json.dumps({"state": "CLAIM_REJECTED", "automatic_retry": False}))
        blocked = self.helper.FenceBlocked("CLAIM_REJECTED")
        blocked.journal = own
        with mock.patch.object(self.helper, "acquire", side_effect=blocked):
            self.assertEqual(self.run_once(90), {"blocked": "CLAIM_REJECTED"})
        self.assertEqual(self.deferrals(), [])

    def test_r10_readback_must_confirm_effect_free_rejection(self):
        self.api.prs = [pr(552)]
        own = pathlib.Path(os.environ["RUNNER_TEMP"], "own2")
        own.mkdir()
        (own / "response.json").write_text(json.dumps({"stdout": json.dumps({"errors": [{"type": "FORBIDDEN"}]})}))
        (own / "readback.json").write_text(json.dumps({"state": "CLAIM_STATE_INCONSISTENT", "automatic_retry": False}))
        blocked = self.helper.FenceBlocked("CLAIM_REJECTED")
        blocked.journal = own
        with mock.patch.object(self.helper, "acquire", side_effect=blocked):
            self.assertEqual(self.run_once(91), {"blocked": "CLAIM_REJECTED"})
        self.assertEqual(self.deferrals(), [])

    def test_r11_incomplete_tree_listing_fails_closed(self):
        self.api.trees["d" * 40] = {"sha": "d" * 40, "truncated": True,
                                    "tree": [{"path": "README", "type": "blob", "sha": "1" * 40}]}
        with self.assertRaisesRegex(controller.SelfHealBlock, "listing incomplete"):
            controller.observe_pr_plan(self.api)
        self.api.trees["d" * 40] = {"sha": "d" * 40}
        with self.assertRaisesRegex(controller.SelfHealBlock, "listing incomplete"):
            controller.observe_pr_plan(self.api)

    def test_r11_truly_absent_workflows_is_an_exact_state(self):
        self.api.trees["d" * 40] = {"sha": "d" * 40, "truncated": False,
                                    "tree": [{"path": "README", "type": "blob", "sha": "1" * 40}]}
        self.assertEqual(controller.observe_pr_plan(self.api)["workflow_tree"], "0" * 40)

    def test_r12_new_revalidation_period_readmits_once(self):
        self.forbidden[552] = "FORBIDDEN"
        self.api.prs = [pr(552), pr(459)]
        week1 = datetime.datetime(2026, 12, 22, tzinfo=datetime.timezone.utc)
        week2 = datetime.datetime(2026, 12, 29, tzinfo=datetime.timezone.utc)
        real = controller.revalidation_period
        with mock.patch.object(controller, "revalidation_period", lambda now=None: real(week1)):
            self.run_once(100)
            self.assertEqual([c["pull_request"] for c in controller.observe_pr_plan(self.api)["ranked"]], [459])
        with mock.patch.object(controller, "revalidation_period", lambda now=None: real(week2)):
            self.assertIn(552, [c["pull_request"] for c in controller.observe_pr_plan(self.api)["ranked"]])


def ready_pr(number: int, head: str | None = None, *, marker: str | None = None) -> dict:
    """A review-ready (non-draft) PR carrying the reconcile opt-in by default."""
    value = pr(number, head)
    value["draft"] = False
    value["body"] = controller.RECONCILE_MARKER if marker is None else marker
    return value


class _ReobserveStub:
    def __init__(self, pull, main_sha):
        self._pull, self._main, self.repository = pull, main_sha, REPOSITORY

    def call(self, method, path):
        return self._pull

    def ref(self, name):
        return {"object": {"sha": self._main}}


class ReadyReconcileAdmission(unittest.TestCase):
    """RC01-RC10: extend the existing control plane to admit review-ready PRs
    for deterministic reconciliation only, without touching the draft path."""

    def test_rc01_draft_processing_unchanged(self):
        self.assertEqual(controller.admission_mode(pr(437), REPOSITORY), "DRAFT_CONTINUATION")
        self.assertTrue(controller.eligible_pr(pr(437), REPOSITORY))
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertIs(contract["pull_request_continuation"]["draft_only"], True)
        self.assertEqual(contract["pull_request_continuation"]["opt_in_marker"], controller.PR_MARKER)

    def test_rc02_ready_pr_with_optin_admitted_for_reconcile(self):
        self.assertEqual(controller.admission_mode(ready_pr(901), REPOSITORY), "READY_RECONCILE")
        self.assertTrue(controller.eligible_pr(ready_pr(901), REPOSITORY))
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        block = contract["ready_pr_reconciliation"]
        self.assertEqual(block["opt_in_marker"], controller.RECONCILE_MARKER)
        self.assertIs(block["reconcile_only"], True)
        self.assertIs(block["never_merges_to_main"], True)
        self.assertIs(block["reconciliation_and_merge_admission_are_distinct"], True)
        self.assertEqual(block["safety_gate_relaxation"], "FORBIDDEN")

    def test_rc03_pr_without_optin_is_not_mutated(self):
        self.assertIsNone(controller.admission_mode(ready_pr(902, marker="no marker"), REPOSITORY))
        draft_no_marker = pr(903); draft_no_marker["body"] = "no marker"
        self.assertIsNone(controller.admission_mode(draft_no_marker, REPOSITORY))
        # a draft carrying only the reconcile marker, or a ready PR carrying only
        # the self-heal marker, is admitted for neither (markers are mode-bound).
        draft_reconcile = pr(904); draft_reconcile["body"] = controller.RECONCILE_MARKER
        self.assertIsNone(controller.admission_mode(draft_reconcile, REPOSITORY))
        ready_selfheal = ready_pr(905, marker=controller.PR_MARKER)
        self.assertIsNone(controller.admission_mode(ready_selfheal, REPOSITORY))

    def test_rc04_stale_head_rejected_by_cas(self):
        selected = {"pull_request": 901, "head_ref": "work/pr-901", "head_sha": "b" * 40}
        plan = {"selected": selected, "base_sha": MAIN}
        api = _ReobserveStub(ready_pr(901, head="c" * 40), MAIN)  # live head moved
        with self.assertRaises(controller.SelfHealBlock):
            controller.reobserve_selection(api, plan, "b" * 40)

    def test_rc05_stale_main_rejected_by_cas(self):
        head = "b" * 40
        selected = {"pull_request": 901, "head_ref": "work/pr-901", "head_sha": head}
        plan = {"selected": selected, "base_sha": MAIN}
        api = _ReobserveStub(ready_pr(901, head=head), "d" * 40)  # live main moved
        with self.assertRaises(controller.SelfHealBlock):
            controller.reobserve_selection(api, plan, head)

    def test_rc06_only_allowlisted_conflicts_resolved(self):
        source = CONTINUATION.read_text(encoding="utf-8")
        self.assertIn(".allowlisted_handlers[].mutable_paths[]", source)
        self.assertIn("BLOCK: non-allowlisted merge conflicts", source)
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        allowlisted = {p for h in contract["allowlisted_handlers"] for p in h["mutable_paths"]}
        for manifest in ("REPOSITORY_FILE_MANIFEST.json", "REPOSITORY_FILE_MANIFEST.json.sha256", "SHA256SUMS.txt"):
            self.assertIn(manifest, allowlisted)

    def test_rc07_single_writer_and_one_pr_per_run(self):
        source = CONTINUATION.read_text(encoding="utf-8")
        self.assertIn("cancel-in-progress: false", source)
        self.assertIn("ATOMIC_REF_CAS_NOT_CONFIRMED", CONTROLLER_SRC)
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(contract["ready_pr_reconciliation"]["maximum_pull_requests_per_run"], 1)
        self.assertIs(contract["ready_pr_reconciliation"]["shared_single_writer_lease_with_continuation"], True)

    def test_rc08_review_requalifies_after_head_change(self):
        head = "e" * 40
        stale = [{"state": "APPROVED", "commit_id": "f" * 40}]
        fresh = [{"state": "APPROVED", "commit_id": head}]
        self.assertTrue(controller.review_requalification_required(stale, head))
        self.assertFalse(controller.review_requalification_required(fresh, head))
        self.assertFalse(controller.review_requalification_required([], head))
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertIs(contract["ready_pr_reconciliation"]["review_requalification_required_after_head_change"], True)
        self.assertIs(contract["ready_pr_reconciliation"]["never_approves_review"], True)

    def test_rc09_quota_interruption_is_resumable(self):
        source = CONTINUATION.read_text(encoding="utf-8")
        self.assertIn("qikvrt_quota_governor.yml", source)
        self.assertIn("pr-resume", source)
        self.assertIn("needs.quota.outputs.admit == 'true'", source)

    def test_rc10_resume_without_external_cognition(self):
        source = CONTINUATION.read_text(encoding="utf-8")
        self.assertIn("workflow_run:", source)  # driven by GitHub's own events
        self.assertNotIn("git push", source)    # never force; never merges to main
        self.assertNotIn("gh pr merge", source)
        # admission is a pure function of observed PR state -- no network, no human.
        self.assertEqual(controller.admission_mode(ready_pr(906), REPOSITORY), "READY_RECONCILE")
        self.assertIs(json.loads(CONTRACT.read_text())["ready_pr_reconciliation"]["never_merges_to_main"], True)


CONTROLLER_SRC = (ROOT / "tools/qikvrt_autonomous_self_heal.py").read_text(encoding="utf-8")


REAL_DELEGATION = json.loads((ROOT / controller.AUTHORITY_DELEGATION_PATH).read_text(encoding="utf-8"))


class ReadyReconcileAuthorityDerivation(unittest.TestCase):
    """AP01-AP27: derive ready-PR reconcile admission from the EXISTING committed
    owner delegation, binding its normative CONTENT (not just identity) and
    failing closed to HOLD whenever the governance that NO_SELF_GRANT depends on
    is not actually enforced (directive #440)."""
    RECON = controller.READY_RECONCILE_OBLIGATION

    def _delegation(self, **over):
        d = json.loads(json.dumps(REAL_DELEGATION))  # deep copy of the real record
        d.update(over)
        return d

    def _req(self, **over):
        r = {"repository": REPOSITORY, "pr": 901, "operation": self.RECON,
             "authorization_source": "VERIFIED_MAIN", "reconcile_writes_pr_branch_only": True,
             "mutates_authorization_path": False,
             "governance_enforced": True, "key_separation_enforced": True}
        r.update(over)
        return r

    def test_ap01_valid_standing_authorization_recognized(self):
        ok, verdict, gates = controller.derive_ready_reconcile_authorization(self._delegation(), [], self._req())
        self.assertEqual((ok, verdict), (True, "ADMISSION_VALID"))
        self.assertTrue(all(gates.values()))

    def test_ap02_missing_authorization_holds(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(None, [], self._req())
        self.assertEqual((ok, verdict), (False, "AUTHORITY_DELEGATION_ABSENT"))

    def test_ap03_tampered_identity_rejected(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(schema="something_else"), [], self._req())
        self.assertEqual((ok, verdict), (False, "AUTHORITY_TRUST_ROOT_NOT_PINNED"))

    def test_ap04_writer_self_grant_branch_discipline(self):
        for req_over in ({"mutates_authorization_path": True}, {"reconcile_writes_pr_branch_only": False}):
            ok, verdict, _ = controller.derive_ready_reconcile_authorization(
                self._delegation(), [], self._req(**req_over))
            self.assertEqual((ok, verdict), (False, "WRITER_SELF_GRANT_FORBIDDEN"))

    def test_ap05_revoked_delegation_rejected(self):
        rev = [{"delegation_id": REAL_DELEGATION["delegation_id"], "state": "REVOKED", "sequence": 2}]
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(self._delegation(), rev, self._req())
        self.assertEqual((ok, verdict), (False, "DELEGATION_REVOKED"))

    def test_ap06_scope_reduced_breaks_content_bind(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(allowed_without_reinteraction=["something_unrelated"]), [], self._req())
        self.assertEqual((ok, verdict), (False, "AUTHORITY_CONTENT_NOT_BOUND"))

    def test_ap07_wrong_obligation_binding_rejected(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(), [], self._req(operation="SOMETHING_ELSE"))
        self.assertEqual((ok, verdict), (False, "OBLIGATION_BINDING_MISMATCH"))

    def test_ap08_inactive_delegation_rejected(self):
        d = self._delegation()
        d["authorization_scope"] = dict(d["authorization_scope"], state="SUSPENDED")
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(d, [], self._req())
        # content digest covers authorization_scope, so a state change trips the bind first
        self.assertIn(verdict, ("AUTHORITY_CONTENT_NOT_BOUND", "DELEGATION_NOT_ACTIVE"))
        self.assertFalse(ok)

    def test_ap09_idempotent(self):
        args = (self._delegation(), [], self._req())
        self.assertEqual(controller.derive_ready_reconcile_authorization(*args),
                         controller.derive_ready_reconcile_authorization(*args))

    def test_ap10_no_repeated_principal_approval_needed(self):
        for _ in range(3):
            ok, _, _ = controller.derive_ready_reconcile_authorization(self._delegation(), [], self._req())
            self.assertTrue(ok)

    def test_ap11_independent_review_remains_mandatory(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))["ready_pr_reconciliation"]
        self.assertIs(c["never_approves_review"], True)
        self.assertIs(c["reconciliation_and_merge_admission_are_distinct"], True)

    def test_ap12_intrinsic_admission_holds_without_delegation(self):
        class _NoDelegationAPI:
            repository = REPOSITORY
            def call(self, method, path):
                raise controller.SelfHealBlock("not found")
        ranked = [{"pull_request": 901, "admission_mode": "READY_RECONCILE", "head_ref": "work/pr-901",
                   "head_sha": "b" * 40, "base_ref": "main", "rank": [0, 0, ""]}]
        kept, verdicts = controller._apply_ready_reconcile_authority(
            _NoDelegationAPI(), ranked, [ready_pr(901)], {901: []}, "main")
        self.assertEqual(kept, [])
        self.assertEqual(verdicts["901"]["verdict"], "AUTHORITY_DELEGATION_ABSENT")

    def test_ap13_writer_trust_root_substitution_rejected(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(delegation_id="WRITER-FORGED", owner={"name": "not-the-owner"}), [], self._req())
        self.assertEqual((ok, verdict), (False, "AUTHORITY_TRUST_ROOT_NOT_PINNED"))

    def test_ap14_authorization_source_must_be_verified_main(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(), [], self._req(authorization_source="PR_BRANCH"))
        self.assertEqual((ok, verdict), (False, "AUTHORITY_SOURCE_NOT_VERIFIED_MAIN"))

    def test_ap15_replay_of_revoked_record_rejected(self):
        rev = [{"delegation_id": REAL_DELEGATION["delegation_id"], "state": "REVOKED",
                "effective_date": "2026-12-01", "sequence": 5}]
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(self._delegation(), rev, self._req())
        self.assertEqual((ok, verdict), (False, "DELEGATION_REVOKED"))

    def test_ap16_existing_principal_identity_reused(self):
        self.assertEqual(controller.AUTHORITY_DELEGATION_PIN["owner_name"], "Ingolf Lohmann")
        self.assertTrue(controller.AUTHORITY_DELEGATION_PATH.startswith("state/authorization/delegations/"))
        self.assertFalse(hasattr(controller, "PRINCIPAL_TRUST_PATH"))

    def test_ap17_real_committed_delegation_validates(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(REAL_DELEGATION, [], self._req())
        self.assertEqual((ok, verdict), (True, "ADMISSION_VALID"))

    def test_ap18_pr_succession_preserves_obligation_identity(self):
        for pr_num in (901, 902, 999):
            ok, _, _ = controller.derive_ready_reconcile_authorization(self._delegation(), [], self._req(pr=pr_num))
            self.assertTrue(ok)

    def test_ap19_verdict_recomputable_from_durable_state(self):
        a = controller.derive_ready_reconcile_authorization(self._delegation(), [], self._req())
        b = controller.derive_ready_reconcile_authorization(self._delegation(), [], self._req())
        self.assertEqual(a, b)

    def test_ap20_intrinsic_admits_only_when_governance_enforced(self):
        class _GovAPI:
            def __init__(self, protected): self.repository = REPOSITORY; self._p = protected
            def call(self, method, path):
                if ("contents/" + controller.AUTHORITY_DELEGATION_PATH) in path:
                    return {"content": base64.b64encode(json.dumps(REAL_DELEGATION).encode()).decode()}
                if ("contents/" + controller.AUTHORITY_DELEGATIONS_DIR) in path:
                    return []
                if path == "branches/main":
                    return {"protected": self._p}
                if path == "branches/main/protection":
                    return {"required_pull_request_reviews": {"required_approving_review_count": 1}}
                if path == "rulesets":
                    return []
                raise controller.SelfHealBlock("not found")
        ranked = [{"pull_request": 901, "admission_mode": "READY_RECONCILE", "head_ref": "work/pr-901",
                   "head_sha": "b" * 40, "base_ref": "main", "rank": [0, 0, ""]}]
        # governance OFF -> HOLD
        kept_off, v_off = controller._apply_ready_reconcile_authority(
            _GovAPI(False), ranked, [ready_pr(901)], {901: []}, "main")
        self.assertEqual(kept_off, [])
        self.assertEqual(v_off["901"]["verdict"], "GOVERNANCE_NOT_ENFORCED")
        # governance ON -> admitted
        kept_on, v_on = controller._apply_ready_reconcile_authority(
            _GovAPI(True), ranked, [ready_pr(901)], {901: []}, "main")
        self.assertEqual([i["pull_request"] for i in kept_on], [901])
        self.assertTrue(v_on["901"]["admitted"])

    def test_ap21_scope_extension_without_id_change_rejected(self):
        extended = self._delegation()
        extended["allowed_without_reinteraction"] = list(extended["allowed_without_reinteraction"]) + ["force_push_or_history_rewrite"]
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(extended, [], self._req())
        self.assertEqual((ok, verdict), (False, "AUTHORITY_CONTENT_NOT_BOUND"))

    def test_ap22_not_authorized_tampered_rejected(self):
        tampered = self._delegation()
        tampered["not_authorized"] = [t for t in tampered["not_authorized"] if t != controller.PROTECTION_FORBIDDEN_TOKEN]
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(tampered, [], self._req())
        self.assertEqual((ok, verdict), (False, "AUTHORITY_CONTENT_NOT_BOUND"))

    def test_ap23_unprotected_main_holds(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(), [], self._req(governance_enforced=False))
        self.assertEqual((ok, verdict), (False, "GOVERNANCE_NOT_ENFORCED"))

    def test_ap24_older_active_cannot_override_newer_revocation(self):
        decisions = [{"delegation_id": REAL_DELEGATION["delegation_id"], "state": "ACTIVE", "sequence": 1},
                     {"delegation_id": REAL_DELEGATION["delegation_id"], "state": "REVOKED", "sequence": 2}]
        self.assertEqual(controller.latest_revocation_state(decisions, REAL_DELEGATION["delegation_id"]), "REVOKED")
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(self._delegation(), decisions, self._req())
        self.assertEqual((ok, verdict), (False, "DELEGATION_REVOKED"))

    def test_ap25_verifier_integrity_rests_on_governance(self):
        # a writer able to change its own verifier is only excluded when governance
        # is enforced; without it, admission holds
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(), [], self._req(governance_enforced=False))
        self.assertEqual((ok, verdict), (False, "GOVERNANCE_NOT_ENFORCED"))

    def test_ap26_shared_authorization_identity_holds(self):
        ok, verdict, _ = controller.derive_ready_reconcile_authorization(
            self._delegation(), [], self._req(key_separation_enforced=False))
        self.assertEqual((ok, verdict), (False, "KEY_SEPARATION_NOT_ENFORCED"))

    def test_ap27_governance_removed_rejected_before_mutation(self):
        # the live governance check is read fresh at admission; if protection is
        # gone the verdict is HOLD before any reconcile write occurs
        class _UnprotectedAPI:
            repository = REPOSITORY
            def call(self, method, path):
                if ("contents/" + controller.AUTHORITY_DELEGATION_PATH) in path:
                    return {"content": base64.b64encode(json.dumps(REAL_DELEGATION).encode()).decode()}
                if ("contents/" + controller.AUTHORITY_DELEGATIONS_DIR) in path:
                    return []
                if path == "branches/main":
                    return {"protected": False}
                if path == "rulesets":
                    return []
                raise controller.SelfHealBlock("not found")
        self.assertFalse(controller.governance_enforced(_UnprotectedAPI()))
