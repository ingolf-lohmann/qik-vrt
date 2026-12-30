# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
from __future__ import annotations

import copy
import base64
import hashlib
import importlib.util
import json
import io
import os
import pathlib
import subprocess
import sys
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock


ROOT = pathlib.Path(__file__).resolve().parents[1]


class ContinuationGraphLearningTests(unittest.TestCase):
    def test_native_completion_receiver_retains_failed_checker_and_original_outcome(self):
        from tools import qikvrt_workflow_executor as executor
        run = {"id": 51, "head_sha": "a" * 40, "path": ".github/workflows/qikvrt_ci.yml",
               "repository": {"full_name": executor.AMO_REPOSITORY},
               "head_repository": {"full_name": executor.AMO_REPOSITORY},
               "status": "completed", "conclusion": "action_required", "event": "pull_request", "run_attempt": 1}
        event = {"action": "completed", "repository": {"full_name": executor.AMO_REPOSITORY}, "workflow_run": run}
        context = {"event": "workflow_run", "repository": executor.AMO_REPOSITORY,
                   "ref": "refs/heads/main", "workflow_ref": executor.AMO_REPOSITORY + "/" + executor.AMO_NATIVE_WORKFLOW + "@refs/heads/main"}
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "event.json"; path.write_text(json.dumps(event))
            with mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(path)}), \
                    mock.patch.object(executor, "amo_context", return_value=context), \
                    mock.patch.object(executor, "_amo_get", side_effect=[run, {"total_count": 0, "jobs": []}]):
                feedback = executor.github_completion_feedback()
        self.assertEqual(feedback["conclusion"], "action_required")
        self.assertEqual(feedback["continuation_graph"]["state"], "UNVERIFIED")
        self.assertTrue(feedback["continuation_graph"]["fallback_retained"])
        self.assertFalse(feedback["continuation_graph"]["ci_verified"])

    def test_only_successful_original_jobs_reorder_siblings_and_never_remove_fallback(self):
        from tools.qikvrt_workflow_executor import continuation_graph, ExecutorBlock
        run = {"id": 51, "head_sha": "a" * 40, "path": ".github/workflows/qikvrt_ci.yml",
               "repository": {"full_name": "ingolf-lohmann/qik-vrt"},
               "head_repository": {"full_name": "ingolf-lohmann/qik-vrt"},
               "status": "completed", "conclusion": "success", "run_attempt": 1}
        jobs = [{"id": 1, "name": "offline_browser (chromium)", "status": "completed", "conclusion": "success",
                 "started_at": "2026-10-29T00:00:00Z", "completed_at": "2026-10-29T00:00:10Z"},
                {"id": 2, "name": "offline_browser (webkit)", "status": "completed", "conclusion": "success",
                 "started_at": "2026-10-29T00:00:00Z", "completed_at": "2026-10-29T00:01:00Z"}]
        initial = continuation_graph(run, jobs)
        self.assertEqual([j["job_id"] for j in initial["sibling_priority"]], [2, 1])
        jobs[0]["completed_at"] = "2026-10-29T00:02:00Z"
        adapted = continuation_graph(run, jobs)
        self.assertEqual([j["job_id"] for j in adapted["sibling_priority"]], [1, 2])
        self.assertEqual([(n["id"], n["requires"]) for n in initial["nodes"]],
                         [(n["id"], n["requires"]) for n in adapted["nodes"]])
        self.assertNotEqual(initial["nodes"][2]["independent_children"], adapted["nodes"][2]["independent_children"])
        self.assertTrue(adapted["nodes"][3]["never_prune"])
        self.assertFalse(adapted["ci_verified"])
        failed = continuation_graph({**run, "conclusion": "failure"}, jobs)
        self.assertFalse(failed["success_learning"]); self.assertEqual(failed["sibling_priority"], [])
        self.assertEqual({n["id"] for n in failed["nodes"]}, {n["id"] for n in initial["nodes"]})
        for changed in ({**run, "head_sha": "wrong"}, {**run, "path": "untrusted.yml"},
                        {**run, "head_repository": {"full_name": "foreign/repo"}}):
            with self.assertRaises(ExecutorBlock): continuation_graph(changed, jobs)
        with self.assertRaises(ExecutorBlock): continuation_graph(run, jobs + [jobs[0]])

CONTRACT = ROOT / "state/autonomy/WORKFLOW_EXECUTOR_MESH_CONTRACT_V1.json"
SELF_HEALING_CONTRACT = ROOT / "state/autonomy/AUTONOMOUS_SELF_HEALING_CONTRACT_V1.json"
NODE_POLICY = ROOT / "registry/NODE_DISCOVERY_POLICY.json"
EXECUTOR_WORKFLOW = ROOT / ".github/workflows/qikvrt_workflow_executor.yml"
WATCHDOG_WORKFLOW = ROOT / ".github/workflows/qikvrt_workflow_executor_watchdog.yml"
LIVE_WATCH = ROOT / ".github/workflows/qikvrt_live_status_watch.yml"

SPEC = importlib.util.spec_from_file_location(
    "qikvrt_workflow_executor",
    ROOT / "tools/qikvrt_workflow_executor.py",
)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class ProtectedHostCompletionFeedbackTests(unittest.TestCase):
    """Keep successful source tests and the actual host-input failure separate."""

    def setUp(self):
        self.run = {"id": 51, "head_sha": "a" * 40, "head_branch": "main",
            "path": MODULE.AMO_CI_WORKFLOW, "repository": {"full_name": MODULE.AMO_REPOSITORY},
            "head_repository": {"full_name": MODULE.AMO_REPOSITORY}, "status": "completed",
            "conclusion": "failure", "event": "push", "run_attempt": 1}
        self.tested = {"schema": "qikvrt-ci-tested-subject/v1", "repository": MODULE.AMO_REPOSITORY,
            "run_id": 51, "run_attempt": 1, "head_sha": "a" * 40, "tree_sha": "b" * 40}
        self.jobs = [{"id": 1, "name": "test", "status": "completed", "conclusion": "success"},
            {"id": 2, "name": "Original Linux host identity and admitted deployment via mutual TLS REST",
             "status": "completed", "conclusion": "failure"}]
        self.bindings = ("QIKVRT_HOST_BINDING", "QIKVRT_HOST_BINDING_SHA256", "QIKVRT_HOST_CA",
                         "QIKVRT_HOST_CERT", "QIKVRT_HOST_KEY")
        self.delivery = {"schema": "qikvrt-protected-host-input-delivery/v1",
            "repository": MODULE.AMO_REPOSITORY, "environment": "qikvrt-production",
            "scope": "JOB_INPUT_PRESENCE_ONLY", "source_head": "a" * 40, "source_tree": "b" * 40,
            "bindings": dict.fromkeys(self.bindings, False), "state": "HOLD_PROTECTED_INPUT_DELIVERY",
            "job_credential_delivery_verified": False, "host_identity_verified": False,
            "effect_ack_done": False}

    def feedback(self, *, delivery="default", tested="default", error=None):
        context = {"event": "workflow_run", "repository": MODULE.AMO_REPOSITORY,
            "ref": "refs/heads/main",
            "workflow_ref": MODULE.AMO_REPOSITORY + "/" + MODULE.AMO_NATIVE_WORKFLOW + "@refs/heads/main"}
        event = {"action": "completed", "repository": {"full_name": MODULE.AMO_REPOSITORY},
                 "workflow_run": self.run}
        def get(root, endpoint, **kwargs):
            self.assertTrue(endpoint.startswith("repos/" + MODULE.AMO_REPOSITORY + "/"))
            if endpoint.endswith("/runs/51"): return self.run
            if endpoint.endswith("/runs/51/jobs?per_page=100"):
                return {"total_count": len(self.jobs), "jobs": self.jobs}
            if endpoint.endswith("/logs"): return b""
            self.fail("unexpected request: " + endpoint)
        def artifact(root, run_id, name, allowed):
            self.assertEqual(run_id, 51)
            if name == "qikvrt-ci-tested-subject-51-1":
                value = self.tested if tested == "default" else tested
                return None if value is None else {"TESTED_SUBJECT.json": json.dumps(value).encode()}
            self.assertEqual(name, "qikvrt-s1-host-start-" + "a" * 40)
            if error is not None: raise error
            value = self.delivery if delivery == "default" else delivery
            return None if value is None else {"host-material-delivery.json":
                value if isinstance(value, bytes) else json.dumps(value).encode()}
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp) / "event.json"; path.write_text(json.dumps(event))
            with mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(path)}), \
                    mock.patch.object(MODULE, "amo_context", return_value=context), \
                    mock.patch.object(MODULE, "_amo_get", side_effect=get), \
                    mock.patch.object(MODULE, "amo_artifact", side_effect=artifact) as read:
                value = MODULE.github_completion_feedback()
        return value, read

    def test_failed_host_run_preserves_successful_tests_without_accepting_whole_ci(self):
        value, read = self.feedback()
        graph = value["continuation_graph"]
        self.assertTrue(graph["source_tests_verified"])
        self.assertEqual(graph["tested_subject"], self.tested)
        self.assertFalse(graph["ci_verified"])
        self.assertEqual(value["conclusion"], "failure")
        host = value["protected_host_handoff"]
        self.assertEqual(host["state"], "HOLD_PROTECTED_INPUT_DELIVERY")
        self.assertTrue(host["target_failure_detected"])
        self.assertEqual(host["missing_bindings"], sorted(self.bindings))
        self.assertEqual(host["run_id"], 51)
        self.assertEqual(host["run_attempt"], 1)
        self.assertEqual(host["job_id"], 2)
        self.assertEqual(host["source_head"], self.tested["head_sha"])
        self.assertEqual(host["source_tree"], self.tested["tree_sha"])
        self.assertEqual(host["scope"], "JOB_INPUT_PRESENCE_ONLY")
        self.assertFalse(host["job_credential_delivery_verified"])
        self.assertFalse(host["host_identity_verified"])
        self.assertFalse(host["effect_ack_done"])
        self.assertFalse(host["retry_original_failed_job"])
        action = host["next_required_readback"]
        self.assertEqual(action["method"], "GET")
        self.assertEqual(action["operation"], "productionEnvironmentReadback")
        self.assertEqual(action["path"], "/repos/ingolf-lohmann/qik-vrt/qikvrt/production-environment")
        self.assertEqual(action["route"], "ORIGINAL_NATIVE_SSO_REST")
        self.assertEqual(action["query"], {"schema": "qikvrt-production-environment-rest/v1",
                                          "request_id": "host-input-51-1"})
        self.assertEqual(read.call_count, 2)

    def test_positive_presence_is_scoped_and_never_inferred_host_acceptance(self):
        delivery = dict(self.delivery, bindings=dict.fromkeys(self.bindings, True),
                        state="PROTECTED_INPUTS_PRESENT")
        value, _ = self.feedback(delivery=delivery)
        host = value["protected_host_handoff"]
        self.assertEqual(host["state"], "PROTECTED_INPUTS_PRESENT")
        self.assertFalse(host["target_failure_detected"])
        self.assertEqual(host["missing_bindings"], [])
        self.assertNotIn("next_required_readback", host)
        self.assertFalse(host["host_identity_verified"])
        self.assertFalse(value["continuation_graph"]["ci_verified"])

    def test_missing_invalid_replayed_or_private_receipt_is_unverified(self):
        cases = [None, b"not-json", dict(self.delivery, source_head="c" * 40),
            dict(self.delivery, source_tree="c" * 40), dict(self.delivery, environment="foreign"),
            dict(self.delivery, repository="foreign/repo"), dict(self.delivery, scope="GLOBAL_ABSENCE"),
            dict(self.delivery, schema="foreign/v1"), dict(self.delivery, host_identity_verified=True),
            dict(self.delivery, bindings={**self.delivery["bindings"], self.bindings[0]: 0}),
            dict(self.delivery, bindings={self.bindings[0]: False}),
            dict(self.delivery, state="PROTECTED_INPUTS_PRESENT"),
            dict(self.delivery, key="PRIVATE_VALUE_MUST_NOT_BE_FORWARDED")]
        for delivery in cases:
            with self.subTest(delivery=delivery):
                value, _ = self.feedback(delivery=delivery)
                host = value["protected_host_handoff"]
                self.assertEqual(host["state"], "UNVERIFIED")
                self.assertFalse(host["target_failure_detected"])
                self.assertNotIn("missing_bindings", host)
                self.assertNotIn("next_required_readback", host)
                self.assertNotIn("PRIVATE_VALUE", json.dumps(value))
                self.assertEqual(value["conclusion"], "failure")

    def test_unavailable_artifact_and_failed_checker_retain_original_failure(self):
        for error in (MODULE.ExecutorBlock("AMO_GITHUB_GET_DENIED_403"),
                      RuntimeError("PRIVATE_CHECKER_ERROR")):
            with self.subTest(error=type(error).__name__):
                value, _ = self.feedback(error=error)
                self.assertEqual(value["protected_host_handoff"]["state"], "UNVERIFIED")
                self.assertTrue(value["continuation_graph"]["source_tests_verified"])
                self.assertEqual(value["conclusion"], "failure")
                self.assertNotIn("PRIVATE_CHECKER_ERROR", json.dumps(value))

    def test_failed_root_test_does_not_read_or_reuse_tested_subject(self):
        self.jobs[0]["conclusion"] = "failure"
        value, read = self.feedback()
        self.assertFalse(value["continuation_graph"]["source_tests_verified"])
        self.assertIsNone(value["continuation_graph"]["tested_subject"])
        self.assertEqual(value["protected_host_handoff"]["state"], "UNVERIFIED")
        self.assertEqual(read.call_count, 0)

    def test_missing_or_wrong_attempt_subject_cannot_accept_host_evidence(self):
        for tested in (None, dict(self.tested, run_id=50), dict(self.tested, run_attempt=2),
                       dict(self.tested, repository="foreign/repo"), dict(self.tested, tree_sha="bad")):
            with self.subTest(tested=tested):
                value, read = self.feedback(tested=tested)
                self.assertFalse(value["continuation_graph"]["source_tests_verified"])
                self.assertEqual(value["protected_host_handoff"]["state"], "UNVERIFIED")
                self.assertEqual(read.call_count, 1)

    def test_ambiguous_host_jobs_and_foreign_branch_remain_unverified(self):
        for changed in ("duplicate", "foreign-branch"):
            with self.subTest(changed=changed):
                original_jobs, original_branch = copy.deepcopy(self.jobs), self.run["head_branch"]
                if changed == "duplicate": self.jobs.append(dict(self.jobs[-1], id=3))
                else: self.run["head_branch"] = "foreign"
                value, read = self.feedback()
                self.assertEqual(value["protected_host_handoff"]["state"], "UNVERIFIED")
                self.assertEqual(read.call_count, 1)
                self.jobs, self.run["head_branch"] = original_jobs, original_branch

    def test_skipped_host_gate_never_requests_protected_restore(self):
        self.jobs[-1]["conclusion"] = "skipped"
        value, read = self.feedback()
        self.assertEqual(value["protected_host_handoff"]["state"], "NOT_EXECUTED")
        self.assertNotIn("next_required_readback", value["protected_host_handoff"])
        self.assertEqual(read.call_count, 1)


def active_role_policy() -> dict:
    return json.loads((ROOT / MODULE.ROLE_POLICY_PATH).read_text(encoding="utf-8"))


def active_governance_policy() -> dict:
    return json.loads((ROOT / MODULE.GOVERNANCE_POLICY_PATH).read_text(encoding="utf-8"))


class WorkflowExecutorMeshContractTests(unittest.TestCase):
    def test_contract_is_authority_first_and_effect_bounded(self) -> None:
        contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(contract["schema"], "qikvrt_workflow_executor_mesh_contract_v1")
        self.assertEqual(contract["authority"]["repository"], "ingolf-lohmann/qik-vrt")
        self.assertEqual(contract["authority"]["mirror_repositories"], ["Goldkelch/qik-vrt"])
        self.assertEqual(contract["authority"]["entrypoint"], "AI")
        self.assertEqual(
            contract["executor"]["single_writer_order"],
            ["AUTHORITY", "MIRROR", "MESH_NODE"],
        )
        self.assertEqual(
            contract["dispatch_policy"]["authorized_workflows"],
            [
                {
                    "workflow_id": "qikvrt_workflow_executor_watchdog.yml",
                    "workflow_path": ".github/workflows/qikvrt_workflow_executor_watchdog.yml",
                    "workflow_name": "QIKVRT workflow executor watchdog",
                    "allowed_events": ["workflow_dispatch"],
                    "external_effect": "NONE",
                    "is_writer": False,
                    "required_artifact_prefix": "qikvrt-workflow-executor-watchdog-",
                }
            ],
        )
        boundaries = contract["boundaries"]
        self.assertEqual(boundaries["direct_repository_mutation"], "FORBIDDEN")
        self.assertFalse(boundaries["watchdog_terminality_is_gate_success"])
        self.assertFalse(boundaries["action_required_is_trusted_execution"])
        self.assertFalse(boundaries["zero_job_is_trusted_execution"])
        continuity = contract["mesh_node_split_acceptance"]
        self.assertEqual(continuity["applies_to"], "EVERY_FUTURE_NODE_ADDED_BY_QUEUE_ROW")
        self.assertEqual(
            continuity["required_acceptance_tests"],
            [
                "tests/test_qikvrt_workflow_executor_mesh_contract.py",
                "tests/test_seed_workflows.py",
            ],
        )
        self.assertEqual(
            continuity["connection_order"],
            [
                "AUTHORITY_CONTRACT_BOUND",
                "NODE_RECEIPT_DECLARED",
                "NODE_STRUCTURAL_ACCEPTANCE",
                "SEED_QUEUE_ACCEPTANCE",
                "WATCHDOG_OBSERVATION",
            ],
        )

    def test_self_healing_and_node_policy_point_to_the_same_continuity_contract(self) -> None:
        self_healing = json.loads(SELF_HEALING_CONTRACT.read_text(encoding="utf-8"))
        bridge = self_healing["workflow_executor_mesh_continuity"]
        self.assertEqual(bridge["contract_path"], CONTRACT.relative_to(ROOT).as_posix())
        self.assertEqual(bridge["controller_path"], "tools/qikvrt_workflow_executor.py")
        self.assertEqual(bridge["external_effect"], "FORBIDDEN")
        policy = json.loads(NODE_POLICY.read_text(encoding="utf-8"))
        future = policy["future_node_split_acceptance"]
        self.assertTrue(policy["future_nodes_added_by_queue_rows"])
        self.assertTrue(future["required_for_queue_rows"])
        self.assertEqual(future["contract_path"], CONTRACT.relative_to(ROOT).as_posix())
        self.assertEqual(
            future["acceptance_test_path"],
            "tests/test_qikvrt_workflow_executor_mesh_contract.py",
        )

    def test_snapshot_binds_every_workflow_to_the_exact_head_and_tree(self) -> None:
        snapshot = MODULE.snapshot(ROOT)
        head = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{commit}"],
            text=True,
        ).strip()
        tree = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "--verify", "HEAD^{tree}"],
            text=True,
        ).strip()
        self.assertEqual(snapshot["head_sha"], head)
        self.assertEqual(snapshot["tree_sha"], tree)
        self.assertRegex(snapshot["workflow_inventory_sha256"], r"^[0-9a-f]{64}$")
        paths = {entry["path"] for entry in snapshot["workflow_inventory"]}
        self.assertIn(".github/workflows/qikvrt_workflow_executor.yml", paths)
        self.assertIn(".github/workflows/qikvrt_workflow_executor_watchdog.yml", paths)
        self.assertEqual(snapshot["workflow_delta"]["state"], "BASELINE_UNAVAILABLE")
        baseline = {"workflow_inventory": [{"path": path, "blob_sha": "0" * 40} for path in paths]}
        delta = MODULE.workflow_delta(snapshot["workflow_inventory"], baseline)
        self.assertEqual(delta["state"], "COMPARED")
        self.assertEqual(delta["added"], [])
        self.assertEqual(delta["removed"], [])
        self.assertEqual(sorted(delta["changed"]), sorted(paths))

    def test_plan_is_exact_head_deduplicated_and_writer_serialized(self) -> None:
        snapshot = MODULE.snapshot(ROOT)
        empty_plan = MODULE.dispatch_plan(snapshot, {"workflow_runs": []}, "main")
        candidate = empty_plan["candidates"][0]
        self.assertEqual(empty_plan["state"], "DISPATCH_CANDIDATE_READY")
        self.assertEqual(candidate["disposition"], "DISPATCH")
        self.assertEqual(candidate["head_sha"], snapshot["head_sha"])
        self.assertEqual(candidate["tree_sha"], snapshot["tree_sha"])
        self.assertRegex(candidate["workflow_blob_sha"], r"^[0-9a-f]{40}$")

        terminal = MODULE.dispatch_plan(
            snapshot,
            {
                "workflow_runs": [
                    {
                        "id": 7,
                        "name": "QIKVRT workflow executor watchdog",
                        "head_sha": snapshot["head_sha"],
                        "status": "completed",
                        "conclusion": "action_required",
                    }
                ]
            },
            "main",
        )
        self.assertEqual(terminal["candidates"][0]["disposition"], "HOLD")
        self.assertEqual(
            terminal["candidates"][0]["first_blocker"],
            "EQUIVALENT_EXACT_HEAD_RUN_REQUIRES_JOB_EVIDENCE",
        )
        writer = MODULE.dispatch_plan(
            snapshot,
            {
                "workflow_runs": [
                    {
                        "id": 8,
                        "name": "QIK-VRT autonomous bounded self-heal",
                        "head_sha": snapshot["head_sha"],
                        "status": "in_progress",
                    }
                ]
            },
            "main",
        )
        self.assertEqual(writer["candidates"][0]["first_blocker"], "COMPETING_WRITER_ACTIVE")

    def test_pending_role_policy_prevents_dispatch(self) -> None:
        snapshot = MODULE.snapshot(ROOT)
        with mock.patch.object(MODULE, "_read_json_file", return_value={"status": "ACTIVE"}):
            value = MODULE.dispatch_plan(snapshot, {"workflow_runs": []}, "main")
        self.assertEqual(value["state"], "HOLD")
        self.assertEqual(value["candidates"][0]["first_blocker"], "CANONICAL_ROLE_POLICY_INVALID")

    def test_dispatch_wrapper_reads_authority_with_the_mandatory_job_token_before_planning(self) -> None:
        step = EXECUTOR_WORKFLOW.read_text().split("      - name: Build exact-head dispatch plan\n", 1)[1].split("\n      - name:", 1)[0]
        self.assertIn("GH_TOKEN: ${{ github.token }}", step)
        self.assertLess(step.index("readback_args=(authority-readback --json)"), step.index("args=(plan"))

    def test_authority_targets_must_agree_and_mirror_is_never_authority(self) -> None:
        contract = MODULE.load_contract(ROOT)
        for change in ("liveness", "mirror"):
            damaged = copy.deepcopy(contract)
            if change == "liveness":
                damaged["reflexive_deadlock_prevention"]["gatewatch"]["node_liveness"]["authority_repository"] = "Goldkelch/qik-vrt"
            else:
                damaged["authority"]["mirror_repositories"].append("INGOLF-LOHMANN/QIK-VRT")
            with self.subTest(change=change), self.assertRaises(MODULE.ExecutorBlock):
                MODULE._validate_contract_shape(damaged, ROOT)

    def test_mirror_receipt_with_equal_head_cannot_supply_authority_continuity(self) -> None:
        receipt = MODULE.build_node_receipt("example/node", "main", ROOT)
        receipt["authority"]["repository"] = "Goldkelch/qik-vrt"
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "authority binding"):
            MODULE.validate_node_receipt(receipt, "example/node", "main", ROOT)


    def test_node_receipt_requires_the_declared_acceptance_order(self) -> None:
        receipt = MODULE.build_node_receipt("example/node", "main", ROOT)
        validation = MODULE.validate_node_receipt(receipt, "example/node", "main", ROOT)
        self.assertEqual(validation["state"], "NODE_SPLIT_CONTINUITY_ACCEPTANCE_READY")
        declaration = {
            "workflow_executor_continuity": {
                "schema": "qikvrt_workflow_executor_mesh_continuity_declaration_v1",
                "receipt_path": "state/autonomy/WORKFLOW_EXECUTOR_MESH_NODE_RECEIPT_V1.json",
                "receipt_url": MODULE.expected_node_receipt_url("example/node", "main"),
                "acceptance_required": True,
            }
        }
        self.assertEqual(
            MODULE.validate_node_continuity_declaration(declaration, "example/node", "main"),
            declaration["workflow_executor_continuity"]["receipt_url"],
        )
        damaged = copy.deepcopy(receipt)
        damaged["acceptance"]["required_tests"] = []
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "acceptance tests"):
            MODULE.validate_node_receipt(damaged, "example/node", "main", ROOT)

    def test_executor_and_watchdogs_cannot_cross_the_effect_boundary(self) -> None:
        executor = EXECUTOR_WORKFLOW.read_text(encoding="utf-8")
        watchdog = WATCHDOG_WORKFLOW.read_text(encoding="utf-8")
        live_watch = LIVE_WATCH.read_text(encoding="utf-8")
        self.assertIn("actions: write", executor)
        self.assertIn("qikvrt_workflow_executor.py", executor)
        self.assertIn("/dispatches", executor)
        self.assertIn("test \"$refreshed_head\" = \"$head\"", executor)
        self.assertNotIn("gh pr merge", executor)
        self.assertNotIn("zenodo", executor.casefold())
        self.assertNotIn("ietf", executor.casefold())
        self.assertIn("contents: read", watchdog)
        self.assertIn("tests.test_qikvrt_workflow_executor_mesh_contract", watchdog)
        self.assertIn("qikvrt-workflow-executor-watchdog-", watchdog)
        self.assertNotIn("/dispatches", watchdog)
        self.assertIn("github.event_name == 'pull_request'", live_watch)

    def test_watchdog_binds_the_literal_pull_request_head(self) -> None:
        watchdog = WATCHDOG_WORKFLOW.read_text(encoding="utf-8")
        exact_event_head = "${{ github.event.pull_request.head.sha || github.sha }}"
        self.assertIn(f"ref: {exact_event_head}", watchdog)
        self.assertIn(f"EXPECTED_HEAD: {exact_event_head}", watchdog)
        self.assertIn('test "$head" = "$EXPECTED_HEAD"', watchdog)
        self.assertIn('snapshot --expect-head "$EXPECTED_HEAD"', watchdog)
        self.assertNotIn('snapshot --expect-head "$head"', watchdog)



class RepositoryRoleResolutionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = pathlib.Path(self.temporary.name)
        paths = [MODULE.ROLE_POLICY_PATH, MODULE.GOVERNANCE_POLICY_PATH,
                 "state/authorization/delegations/OWNER_REQUESTED_REVIEW_AND_ISSUE_LIFECYCLE_V1.json",
                 MODULE.CONTRACT_RELATIVE_PATH,
                 "policy/AI_PERSONAL_WORKING_MEMORY_ORIGIN_AND_ATTRIBUTION_V1.json",
                 "policy/AI_BOOTSTRAP_KNOWLEDGE_CORPUS_V1.json",
                 "policy/QIKVRT_EFFECT_ACK_HTTP_TERMINAL_V1.json",
                 "policy/QIKVRT_ETHICAL_EVOLUTIONARY_DIGITAL_TWIN_MESH_V1.json",
                 "tools/qikvrt_workflow_executor.py",
                 ".github/workflows/qikvrt_workflow_executor.yml",
                 ".github/workflows/qikvrt_reflexive_repository_watchdog.yml"]
        for path in paths:
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / path, target)

    def test_one_normative_policy_resolves_both_roles_and_all_projections(self) -> None:
        self.assertEqual(MODULE.validate_role_projections(self.root), {
            "AUTHORITY": "ingolf-lohmann/qik-vrt", "MIRROR": "Goldkelch/qik-vrt"})

    def test_historical_publication_or_tag_requests_cannot_reassign_live_roles(self) -> None:
        for nested in (False, True):
            binding = {"authority_repository": "Goldkelch/qik-vrt",
                       "mirror_repository": "ingolf-lohmann/qik-vrt"}
            document = {"repository_policy": binding} if nested else binding
            with self.subTest(nested=nested), self.assertRaisesRegex(MODULE.ExecutorBlock, "HISTORICAL_ROLE_REQUEST_NOT_CURRENT"):
                MODULE.validate_request_roles(document, self.root)
            binding.update(authority_repository="ingolf-lohmann/qik-vrt", mirror_repository="Goldkelch/qik-vrt")
            self.assertEqual(MODULE.validate_request_roles(document, self.root)["AUTHORITY"], "ingolf-lohmann/qik-vrt")

    def test_legacy_effect_wrappers_use_the_shared_projection_guard(self) -> None:
        for name in ("qikvrt_zenodo_reserve.yml", "qikvrt_effect_ack_finalize.yml",
                     "qikvrt_status_report_reserve.yml", "qikvrt_status_report_finalize.yml",
                     "qikvrt_formalization_v2_zenodo.yml", "qikvrt_formalization_v2_zenodo_finalize.yml",
                     "qikvrt_repository_mesh_sync_tag.yml", "publish_ontology_difference_article_zenodo_v3.yml"):
            workflow = (ROOT / ".github/workflows" / name).read_text()
            with self.subTest(name=name):
                self.assertIn("roles --projection-file", workflow)
                self.assertLess(workflow.index("roles --projection-file"), workflow.index("urllib.request"))

    def test_issue_autofinish_cannot_be_a_second_authority_or_ungoverned_writer(self) -> None:
        workflow = (ROOT / ".github/workflows/issue-agent-autofinish.yml").read_text()
        self.assertIn("validate_role_projections()", workflow)
        self.assertIn("evaluate_required_review", workflow)
        self.assertIn("qikvrt_expected_head_promotion.yml", workflow)
        self.assertIn("current_main_sha = api.call('GET', 'commits/main')['sha']", workflow)
        self.assertIn("BLOCKED_BASE_DRIFT", workflow)
        self.assertIn("BLOCKED_PROMOTION_MARKER_MISSING", workflow)
        self.assertIn("BLOCKED_REVIEW_GATE", workflow)
        self.assertIn("promotion_marker_present", workflow)
        for forbidden in ("AUTHORITY_REPOSITORY:", "MIRROR_REPOSITORY:", "gh pr merge",
                          "git push", "--force", "gh issue close", "QIKVRT_MESH_TOKEN"):
            self.assertNotIn(forbidden, workflow)

    def test_missing_or_malformed_policy_never_falls_back_to_a_repository_name(self) -> None:
        path = self.root / MODULE.ROLE_POLICY_PATH
        for raw in (b"{", b"[]", b"{}"):
            path.write_bytes(raw)
            with self.subTest(raw=raw), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.load_repository_roles(self.root)
        path.unlink()
        with self.assertRaises(MODULE.ExecutorBlock):
            MODULE.load_repository_roles(self.root)

    def test_conflicting_or_overlapping_role_definitions_are_rejected(self) -> None:
        original = active_role_policy()
        mutations = [("canonical_upstream", "role", "MIRROR"),
                     ("mirror", "repository", "INGOLF-LOHMANN/QIK-VRT"),
                     ("canonical_upstream", "canonical_api_repository", "https://api.github.com/repos/Goldkelch/qik-vrt")]
        for binding, key, value in mutations:
            policy = copy.deepcopy(original)
            policy[binding][key] = value
            with self.subTest(key=key), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.resolve_repository_roles(policy)
        for key in ("selection_rule", "exact_head_contract", "promotion_contract"):
            policy = copy.deepcopy(original)
            policy[key] = []
            with self.subTest(key=key), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.resolve_repository_roles(policy)

    def test_every_live_projection_rejects_a_conflicting_authority(self) -> None:
        for relative, pointer in (
            (MODULE.CONTRACT_RELATIVE_PATH, ("authority", "repository")),
            (MODULE.GOVERNANCE_POLICY_PATH, ("mesh_authority", "authority_repository")),
            ("policy/AI_PERSONAL_WORKING_MEMORY_ORIGIN_AND_ATTRIBUTION_V1.json", ("authority_repository",)),
            ("policy/AI_BOOTSTRAP_KNOWLEDGE_CORPUS_V1.json", ("authority_repository",)),
            ("policy/QIKVRT_EFFECT_ACK_HTTP_TERMINAL_V1.json", ("authority_repository",)),
            ("policy/QIKVRT_ETHICAL_EVOLUTIONARY_DIGITAL_TWIN_MESH_V1.json", ("reciprocal_rest", "authority_repository")),
        ):
            path = self.root / relative
            original = path.read_bytes()
            document = json.loads(original)
            parent = document
            for key in pointer[:-1]:
                parent = parent[key]
            parent[pointer[-1]] = "Goldkelch/qik-vrt"
            path.write_text(json.dumps(document))
            with self.subTest(relative=relative), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.validate_role_projections(self.root)
            path.write_bytes(original)

    def test_unrelated_lifecycle_progress_cannot_admit_an_unchanged_denied_retry(self) -> None:
        before = MODULE.authority_retry_binding(self.root)
        path = self.root / MODULE.CONTRACT_RELATIVE_PATH
        document = json.loads(path.read_bytes())
        document["unrelated_progress_at"] = "2026-10-10T23:59:59Z"
        path.write_text(json.dumps(document))
        self.assertEqual(MODULE.authority_retry_binding(self.root), before)
        with (self.root / ".github/workflows/qikvrt_workflow_executor.yml").open("a") as stream:
            stream.write("\n# changed token/transport carrier\n")
        self.assertNotEqual(MODULE.authority_retry_binding(self.root), before)


class AuthorityReadbackTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = []
        self.head = "a" * 40
        self.tree = "c" * 40
        self.api_root = "https://api.github.com/repos/ingolf-lohmann/qik-vrt/git"
        self.ref = {
            "ref": "refs/heads/main", "url": self.api_root + "/refs/heads/main",
            "object": {"type": "commit", "sha": self.head,
                       "url": self.api_root + "/commits/" + self.head},
        }
        self.policy = active_role_policy()
        self.governance = active_governance_policy()
        self.owner_path = "state/authorization/delegations/OWNER_REQUESTED_REVIEW_AND_ISSUE_LIFECYCLE_V1.json"
        self.owner_bytes = (ROOT / self.owner_path).read_bytes()
        self.codeowners = (ROOT / ".github/CODEOWNERS").read_bytes()
        self.environment = mock.patch.dict(MODULE.os.environ, {"GH_TOKEN": "test-job-token"})
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def get(self, argv, **kwargs):
        self.calls.append(argv)
        self.assertEqual(argv[:6], ["gh", "api", "--hostname", "github.com", "--method", "GET"])
        self.assertTrue(argv[-1].startswith("repos/ingolf-lohmann/qik-vrt/"))
        if "/contents/" in argv[-1]:
            self.assertTrue(argv[-1].endswith("?ref=" + self.head))
            path = argv[-1].split("/contents/", 1)[1].split("?ref=", 1)[0]
            documents = {MODULE.ROLE_POLICY_PATH: json.dumps(self.policy).encode(),
                         MODULE.GOVERNANCE_POLICY_PATH: json.dumps(self.governance).encode(),
                         self.owner_path: self.owner_bytes, ".github/CODEOWNERS": self.codeowners}
            raw = documents[path]
            blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            value = {"path": path, "type": "file", "encoding": "base64", "size": len(raw),
                     "content": base64.b64encode(raw).decode(), "sha": blob,
                     "git_url": self.api_root + "/blobs/" + blob}
        elif "/git/commits/" in argv[-1]:
            value = {"sha": self.head, "tree": {"sha": self.tree,
                     "url": self.api_root + "/trees/" + self.tree}}
        else:
            value = self.ref
        return subprocess.CompletedProcess(argv, 0, json.dumps(value), "")

    def test_exact_authority_main_readback_checks_all_roles_and_reobserves_head(self) -> None:
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            value = MODULE.read_authority_main(ROOT)
        self.assertEqual(value["repository"], "ingolf-lohmann/qik-vrt")
        self.assertEqual(value["main_head"], self.head)
        self.assertEqual(value["main_tree"], self.tree)
        self.assertEqual(value["required_code_owner"], "ingolf-lohmann")
        self.assertEqual(value["state"], "AUTHORITY_MAIN_ROLE_POLICY_REOBSERVED")
        self.assertEqual(len(self.calls), 7)
        self.assertEqual(self.calls[0], self.calls[-1])
        self.assertFalse(value["native_activation_verified"])
        self.assertFalse(any(value["completion_claims"].values()))

    def test_main_owner_bytes_are_independent_of_pr_checkout(self):
        self.owner_bytes += b"\n"
        for key in ("principal_review", "code_owner_review_delegation"):
            self.governance["mesh_authority"][key]["source_sha256"] = hashlib.sha256(self.owner_bytes).hexdigest()
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            value = MODULE.read_authority_main(ROOT)
        blob = hashlib.sha1(f"blob {len(self.owner_bytes)}\0".encode() + self.owner_bytes).hexdigest()
        self.assertEqual(value["owner_record_blob_sha"], blob)

    def test_main_owner_digest_mismatch_cannot_fall_back_to_checkout(self):
        self.owner_bytes += b"\n"
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "PROTECTION_BOUNDARY_INVALID"):
                MODULE.read_authority_main(ROOT)

    def test_main_delegate_digest_checked_separately(self):
        self.governance["mesh_authority"]["code_owner_review_delegation"]["source_sha256"] = "0" * 64
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "CODE_OWNER_POLICY_MISMATCH"):
                MODULE.read_authority_main(ROOT)

    def test_access_denials_have_no_mirror_or_anonymous_fallback(self) -> None:
        for status in (403, 404):
            for denied_call in range(1, 8):
                self.calls = []
                def denied(argv, **kwargs):
                    if len(self.calls) + 1 == denied_call:
                        self.calls.append(argv)
                        return subprocess.CompletedProcess(argv, 1, "", f"gh: Forbidden (HTTP {status})")
                    return self.get(argv, **kwargs)
                with self.subTest(status=status, call=denied_call), mock.patch.object(MODULE.subprocess, "run", side_effect=denied):
                    with self.assertRaisesRegex(MODULE.ExecutorBlock, f"AUTHORITY_READBACK_DENIED HTTP_{status}"):
                        MODULE.read_authority_main(ROOT)
                self.assertEqual(len(self.calls), denied_call)
                self.assertTrue(all("Goldkelch" not in call[-1] for call in self.calls))

    def test_same_denied_read_prerequisites_never_repeat_an_http_request(self) -> None:
        previous = {"retry_binding_sha256": MODULE.authority_retry_binding(ROOT),
                    "first_blocker": "AUTHORITY_READBACK_DENIED HTTP_404",
                    "head_sha": "b" * 40, "observed_at": "2026-10-09T00:00:00Z"}
        with mock.patch.object(MODULE.subprocess, "run") as api:
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "HTTP_404"):
                MODULE.read_authority_main(ROOT, previous)
        api.assert_not_called()

    def test_native_http_envelopes_keep_exact_main_and_policy_readbacks(self) -> None:
        def included(argv, **kwargs):
            response = self.get(argv, **kwargs)
            self.assertIn("--include", argv)
            response.stdout = "HTTP/2.0 200 OK\nX-Ratelimit-Remaining: 41\n\n" + response.stdout
            return response
        with mock.patch.object(MODULE.subprocess, "run", side_effect=included):
            value = MODULE.read_authority_main(ROOT)
        self.assertEqual(value["main_head"], self.head)
        self.assertEqual(value["main_tree"], self.tree)
        self.assertEqual(len(self.calls), 7)

    def test_denial_diagnostic_distinguishes_resource_and_quota_without_secrets(self) -> None:
        resources = ["MAIN_REF", "COMMIT", "ROLE_POLICY", "GOVERNANCE_POLICY", "OWNER_RECORD", "CODEOWNERS", "MAIN_REF"]
        for denied_call, resource in enumerate(resources, 1):
            self.calls = []
            def denied(argv, **kwargs):
                if len(self.calls) + 1 != denied_call:
                    return self.get(argv, **kwargs)
                self.calls.append(argv)
                return subprocess.CompletedProcess(argv, 1,
                    'HTTP/2.0 403 Forbidden\nX-Ratelimit-Remaining: 0\n'
                    'X-Ratelimit-Reset: 1793523623\nRetry-After: 23\n'
                    'Authorization: Bearer private_header\n\n{"message":"private_body"}',
                    "private_stderr HTTP 403")
            with self.subTest(resource=resource), mock.patch.object(MODULE.subprocess, "run", side_effect=denied):
                with self.assertRaises(MODULE.ExecutorBlock) as caught:
                    MODULE.read_authority_main(ROOT)
            self.assertEqual(str(caught.exception), "AUTHORITY_READBACK_DENIED HTTP_403")
            self.assertEqual(caught.exception.readback, {
                "resource": resource, "http_status": 403, "reason": "HTTP_DENIAL",
                "authentication_verified": False, "rate_limit_remaining": 0,
                "rate_limit_reset": 1793523623, "retry_after_seconds": 23,
                "retry_condition": "QUOTA_RESET_AND_FRESH_ORIGINAL_READBACK_REQUIRED"})
            self.assertNotIn("private", json.dumps(caught.exception.readback))
            self.assertEqual(len(self.calls), denied_call)

    def test_403_without_valid_quota_is_not_relabelled_as_rate_limit(self) -> None:
        for header in ("", "X-Ratelimit-Remaining: secret\n",
                       "X-Ratelimit-Remaining: 0\nX-Ratelimit-Remaining: 1\n",
                       "X-Ratelimit-Remaining: 9999999999999\n"):
            response = subprocess.CompletedProcess([], 1, "HTTP/2.0 403 Forbidden\n" + header + "\n{}", "HTTP 403")
            with self.subTest(header=header), mock.patch.object(MODULE.subprocess, "run", return_value=response):
                with self.assertRaises(MODULE.ExecutorBlock) as caught:
                    MODULE.read_authority_main(ROOT)
            diagnostic = caught.exception.readback
            self.assertNotIn("rate_limit_remaining", diagnostic)
            self.assertEqual(diagnostic["retry_condition"], "ORIGINAL_DENIAL_CAUSE_REPAIR_REQUIRED")

    def test_http_denial_cannot_be_accepted_as_successful_cli_json(self) -> None:
        for status in (302, 403, 429, 503):
            response = subprocess.CompletedProcess([], 0, f"HTTP/2.0 {status} Denied\n\n" + json.dumps(self.ref), "")
            with self.subTest(status=status), mock.patch.object(MODULE.subprocess, "run", return_value=response):
                with self.assertRaisesRegex(MODULE.ExecutorBlock, f"AUTHORITY_READBACK_DENIED HTTP_{status}"):
                    MODULE.read_authority_main(ROOT)

    def test_changed_causal_binding_permits_one_fresh_read_sequence(self) -> None:
        previous = {"retry_binding_sha256": "0" * 64,
                    "first_blocker": "AUTHORITY_READBACK_DENIED HTTP_404"}
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            value = MODULE.read_authority_main(ROOT, previous)
        self.assertEqual(value["main_head"], self.head)
        self.assertEqual(len(self.calls), 7)

    def test_http_200_without_main_role_activation_remains_hold(self) -> None:
        # A successful GET of the personal repository cannot activate its old Main policy.
        authority = self.policy["canonical_upstream"]["repository"]
        mirror = self.policy["mirror"]["repository"]
        for key, repository in (("canonical_upstream", mirror), ("mirror", authority)):
            self.policy[key]["repository"] = repository
            self.policy[key]["canonical_https_url"] = f"https://github.com/{repository}.git"
            self.policy[key]["canonical_api_repository"] = f"https://api.github.com/repos/{repository}"
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "AUTHORITY_ROLE_BINDING_NOT_ACTIVE"):
                MODULE.read_authority_main(ROOT)
        self.assertEqual(len(self.calls), 3)

    def test_missing_job_token_never_attempts_a_get(self) -> None:
        with mock.patch.dict(MODULE.os.environ, {"GH_TOKEN": ""}), mock.patch.object(MODULE.subprocess, "run") as api:
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "JOB_TOKEN_REQUIRED"):
                MODULE.read_authority_main(ROOT)
        api.assert_not_called()

    def test_review_cannot_be_removed_without_owner_decision_or_replace_code_owner(self) -> None:
        self.governance["mesh_authority"]["independent_native_code_owner_review_required"] = False
        self.governance["mesh_authority"].pop("principal_review", None)
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "PROTECTION_BOUNDARY_INVALID"):
                MODULE.read_authority_main(ROOT)
        self.governance = active_governance_policy()
        self.codeowners = b"* @Goldkelch\n"
        with mock.patch.object(MODULE.subprocess, "run", side_effect=self.get):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "CODE_OWNER_POLICY_MISMATCH"):
                MODULE.read_authority_main(ROOT)

    def test_timeout_and_invalid_response_are_fail_closed(self) -> None:
        for response in (subprocess.TimeoutExpired("gh", 30), subprocess.CompletedProcess([], 0, "not JSON", "")):
            with self.subTest(response=type(response).__name__), mock.patch.object(MODULE.subprocess, "run", side_effect=response if isinstance(response, Exception) else None, return_value=response):
                with self.assertRaises(MODULE.ExecutorBlock):
                    MODULE.read_authority_main(ROOT)

    def test_policy_blob_commit_identity_and_main_head_drift_are_rejected(self) -> None:
        for fault in ("blob", "head", "ref", "mirror_repository", "commit", "tree", "size", "content_repository"):
            self.calls = []
            def damaged(argv, **kwargs):
                response = self.get(argv, **kwargs)
                value = json.loads(response.stdout)
                if fault == "blob" and "/contents/" in argv[-1]:
                    value["sha"] = "b" * 40
                elif fault == "head" and len(self.calls) == 7:
                    value["object"]["sha"] = "b" * 40
                    value["object"]["url"] = value["object"]["url"].replace(self.head, "b" * 40)
                elif fault == "ref" and "/git/ref/" in argv[-1]:
                    value["ref"] = "refs/heads/mirror"
                elif fault == "mirror_repository" and "/git/ref/" in argv[-1]:
                    value["url"] = value["url"].replace("ingolf-lohmann", "Goldkelch")
                elif fault == "commit" and "/git/commits/" in argv[-1]:
                    value["sha"] = "b" * 40
                elif fault == "tree" and "/git/commits/" in argv[-1]:
                    value["tree"]["url"] = value["tree"]["url"].replace("ingolf-lohmann", "Goldkelch")
                elif fault == "size" and "/contents/" in argv[-1]:
                    value["size"] += 1
                elif fault == "content_repository" and "/contents/" in argv[-1]:
                    value["git_url"] = value["git_url"].replace("ingolf-lohmann", "Goldkelch")
                return subprocess.CompletedProcess(argv, 0, json.dumps(value), "")
            with self.subTest(fault=fault), mock.patch.object(MODULE.subprocess, "run", side_effect=damaged):
                with self.assertRaises(MODULE.ExecutorBlock):
                    MODULE.read_authority_main(ROOT)


class OwnerSigningContinuationTests(unittest.TestCase):
    """Provider fixtures verify routing and failure semantics, never live signing."""

    def setUp(self):
        self.head, self.tree = "a" * 40, "b" * 40
        self.contract = json.loads(CONTRACT.read_bytes())
        self.request = self.contract["owner_authorized_operations"][MODULE.AMO_SCOPE]
        self.package = self.request["unsigned_xpi_sha256"]
        patch = mock.patch.object(MODULE, "load_contract", return_value=self.contract)
        patch.start(); self.addCleanup(patch.stop)
        self.context = {"repository": MODULE.AMO_REPOSITORY, "ref": "refs/heads/main",
            "event": "push", "workflow_ref": f"{MODULE.AMO_REPOSITORY}/{MODULE.AMO_NATIVE_WORKFLOW}@refs/heads/main",
            "head": self.head, "tree": self.tree, "run_id": 500, "run_attempt": 1,
            "issuer_present": True, "secret_present": True, "binding_revision": "initial"}
        self.authority = {"repository": MODULE.AMO_REPOSITORY, "main_head": self.head,
            "main_tree": self.tree, "state": "AUTHORITY_MAIN_ROLE_POLICY_REOBSERVED"}
        self.branch = {"name": "main", "protected": True}
        self.rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 1,
            "require_code_owner_review": True, "dismiss_stale_reviews_on_push": True, "require_last_push_approval": True}},
            {"type": "non_fast_forward"}, {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": True, "required_status_checks": [
                    {"context": "test"}, {"context": "QIKVRT required code-owner review"}]}}]
        self.subject = {"repository": MODULE.AMO_REPOSITORY, "source_head": self.head,
            "source_tree": self.tree, "unsigned_xpi_sha256": self.package}

    def plan(self, previous=None, **overrides):
        context = {**self.context, **overrides}
        authority = {**self.authority, "main_head": context["head"]}
        subject = {**self.subject, "source_head": context["head"]}
        return MODULE.amo_intent(ROOT, context, authority, self.branch, self.rules, subject, previous, True)

    def response(self, target=600):
        return {"workflow_run_id": target,
            "run_url": f"https://api.github.com/repos/{MODULE.AMO_REPOSITORY}/actions/runs/{target}",
            "html_url": f"https://github.com/{MODULE.AMO_REPOSITORY}/actions/runs/{target}"}

    def attempt(self, state="ACCEPTED", readback=False):
        intent = self.plan(readback_only=readback)
        intent["readback_only"] = readback
        receipt = MODULE.amo_dispatch_record(intent, self.response())
        receipt["last_attempt"]["state"] = state
        return receipt

    def provider_run(self, run_id, workflow=None, status="completed", conclusion="success", **changes):
        return {"id": run_id, "path": workflow or MODULE.AMO_CI_WORKFLOW,
            "name": "QIKVRT CI", "repository": {"full_name": MODULE.AMO_REPOSITORY},
            "head_repository": {"full_name": MODULE.AMO_REPOSITORY}, "head_branch": "main",
            "head_sha": self.head, "run_attempt": 1, "event": "workflow_dispatch",
            "created_at": "2026-10-17T00:00:00Z", "status": status, "conclusion": conclusion, **changes}

    def job(self, status="completed", conclusion="success", name="Mozilla AMO unlisted access and exact-source signing"):
        return {"id": 700, "name": name, "status": status, "conclusion": conclusion,
                "steps": [{"number": 1, "name": "Official source-bound unlisted signing and original-byte readback",
                           "status": status, "conclusion": conclusion, "started_at": "2026-10-17T00:00:01Z"}]}

    def original(self, executor=500, signed=True):
        value = {"ACCESS_PREFLIGHT.json": MODULE.canonical_json_bytes({"executor_run_id": executor})}
        if signed:
            raw = b"synthetic original XPI; no real signature claim"
            value.update({"standard-signed.xpi": raw,
                "AMO_SIGNING_RECEIPT.json": MODULE.canonical_json_bytes({
                    "source_head": self.head, "source_tree": self.tree, "unsigned_xpi_sha256": self.package,
                    "signed_original_returned": True, "xpi_sha256": hashlib.sha256(raw).hexdigest(),
                    "xpi_bytes": len(raw)})})
        return value

    def test_exact_protected_main_and_presence_are_required(self):
        self.assertTrue(self.plan()["dispatch"])
        for changes in ({"ref": "refs/heads/feature"}, {"event": "schedule"}, {"run_attempt": 2},
                        {"repository": "Goldkelch/qik-vrt"}, {"workflow_ref": "other"}):
            with self.subTest(changes=changes), self.assertRaises(MODULE.ExecutorBlock):
                self.plan(**changes)
        self.branch["protected"] = False
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "PROTECTION"):
            self.plan()
        self.branch["protected"] = True
        self.rules[0]["parameters"]["dismiss_stale_reviews_on_push"] = False
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "PROTECTION"):
            self.plan()
        self.rules[0]["parameters"]["dismiss_stale_reviews_on_push"] = True
        for key in ("issuer_present", "secret_present"):
            self.assertFalse(self.plan(**{key: False})["dispatch"])
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "HISTORY"):
            MODULE.amo_intent(ROOT, self.context, self.authority, self.branch, self.rules, self.subject, None, False)
        self.subject["unsigned_xpi_sha256"] = "0" * 64
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "PACKAGE_CHANGED"):
            self.plan()

    def test_credential_delivery_is_job_scoped_and_never_global_absence(self):
        for issuer, secret, state in [(True, True, "PAIR_DELIVERED"),
                (True, False, "PARTIAL_PAIR_DELIVERED"),
                (False, True, "PARTIAL_PAIR_DELIVERED"),
                (False, False, "PAIR_NOT_DELIVERED")]:
            value = MODULE.amo_credential_delivery({"issuer_present": issuer, "secret_present": secret})
            self.assertEqual(value["state"], state)
            self.assertEqual(value["scope"], "CURRENT_JOB_SECRET_CONTEXT_ONLY")
            self.assertEqual(value["configuration_status"], "NOT_INSPECTED")
            self.assertFalse(value["credential_values_read"])
            self.assertFalse(value["amo_authentication_verified"])
            self.assertNotIn("credentials_exist", value)
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "PRESENCE_BOOLEAN"):
            MODULE.amo_credential_delivery({"issuer_present": "false", "secret_present": False})

    def test_amo_principal_review_check_does_not_require_an_additional_independent_approval(self):
        rules = [copy.deepcopy(r) for r in self.rules if r["type"] != "pull_request"]
        for check in rules[-1]["parameters"]["required_status_checks"]:
            check["integration_id"] = 15368
        MODULE.amo_native_protection(self.branch, rules)
        rules[-1]["parameters"]["required_status_checks"] = [{"context": "test", "integration_id": 15368}]
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "PROTECTION"):
            MODULE.amo_native_protection(self.branch, rules)

    def test_early_native_hold_retains_observed_credential_delivery(self):
        with mock.patch.object(MODULE, "amo_context", return_value=self.context), \
                mock.patch.object(MODULE, "_git", side_effect=[self.tree, self.head]), \
                mock.patch.object(MODULE, "amo_previous", return_value=(None, True)), \
                mock.patch.object(MODULE, "read_authority_main", return_value=self.authority), \
                mock.patch("tools.qikvrt_self_host.firefox_amo_input", return_value=(b"", self.subject)), \
                mock.patch.object(MODULE, "_amo_get", side_effect=[{"name": "main", "protected": False}, []]):
            value = MODULE.amo_live_plan(ROOT)
        self.assertFalse(value["dispatch"])
        self.assertEqual(value["first_boundary"], "AMO_NATIVE_MAIN_PROTECTION_REQUIRED")
        self.assertEqual(value["credential_delivery"]["state"], "PAIR_DELIVERED")
        self.assertEqual(value["credential_delivery"]["configuration_status"], "NOT_INSPECTED")

    def test_missing_credential_pair_does_not_issue_an_unneeded_writer_inventory(self):
        from tools import qikvrt_self_host as host
        context = {**self.context, "issuer_present": False, "secret_present": False}
        with mock.patch.object(MODULE, "amo_context", return_value=context), \
                mock.patch.object(MODULE, "_git", side_effect=[self.tree, self.head]), \
                mock.patch.object(MODULE, "amo_event", return_value=None), \
                mock.patch.object(MODULE, "amo_previous", return_value=(None, True)), \
                mock.patch.object(MODULE, "read_authority_main", return_value=self.authority), \
                mock.patch.object(host, "firefox_amo_input", return_value=(b"", self.subject)), \
                mock.patch.object(MODULE, "_amo_get", side_effect=[self.branch, self.rules]), \
                mock.patch.object(MODULE, "_amo_competing_writer") as writers:
            value = MODULE.amo_live_plan(ROOT)
        self.assertFalse(value["dispatch"])
        self.assertEqual(value["credential_delivery"]["state"], "PAIR_NOT_DELIVERED")
        writers.assert_not_called()

    def test_actual_ci_preflight_distinguishes_request_and_delivery_without_network(self):
        workflow = (ROOT / MODULE.AMO_CI_WORKFLOW).read_text()
        script = workflow.split("          python3 -B - <<'PYAMO'\n", 1)[1].split("          PYAMO", 1)[0]
        script = "\n".join(line[10:] for line in script.splitlines())
        for issuer, secret in [(False, False), (True, False), (True, True)]:
            with tempfile.TemporaryDirectory() as directory:
                env = {**os.environ, "RUNNER_TEMP": directory, "GITHUB_OUTPUT": directory + "/outputs",
                    "GITHUB_REPOSITORY": MODULE.AMO_REPOSITORY, "SIGN_REQUESTED": "false",
                    "AMO_ISSUER_PRESENT": str(issuer).lower(), "AMO_SECRET_PRESENT": str(secret).lower(),
                    "AMO_EXECUTOR_RUN_ID": "0", "AMO_READBACK_ONLY": "false", "PREVIOUS_RUN_ID": "0"}
                result = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT,
                    env=env, capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
                value = json.loads((pathlib.Path(directory) / "amo-original/ACCESS_PREFLIGHT.json").read_bytes())
                self.assertFalse(value["signing_requested"])
                self.assertEqual(value["first_boundary"], "AMO_SIGNING_NOT_REQUESTED")
                self.assertEqual(value["credential_delivery"]["issuer_present"], issuer)
                self.assertEqual(value["credential_delivery"]["secret_present"], secret)
                self.assertIn("submit=false", (pathlib.Path(directory) / "outputs").read_text())
                self.assertIn("AMO_SUBMISSION_NOT_REQUESTED", result.stdout)

    def owner_ci_fixture(self):
        context = {"repository": MODULE.AMO_REPOSITORY, "event": "push", "actor": "ingolf-lohmann",
            "triggering_actor": "ingolf-lohmann", "ref": "refs/heads/" + MODULE.AMO_OWNER_CI_REF,
            "workflow_ref": f"{MODULE.AMO_REPOSITORY}/{MODULE.AMO_CI_WORKFLOW}@refs/heads/{MODULE.AMO_OWNER_CI_REF}",
            "workflow_sha": self.head, "event_head": self.head, "head": self.head, "tree": self.tree,
            "run_attempt": 1, "test_result": "success", "tested_head": self.head, "tested_tree": self.tree}
        pr = {"number": 523, "state": "open", "merged": False,
            "base": {"ref": "main", "repo": {"full_name": MODULE.AMO_REPOSITORY}},
            "head": {"ref": MODULE.AMO_OWNER_CI_REF, "sha": self.head,
                     "repo": {"full_name": MODULE.AMO_REPOSITORY}}}
        return context, copy.deepcopy(self.subject), pr

    def test_direct_owner_ci_handoff_requires_current_tested_subject_and_keeps_main_gates(self):
        context, subject, pr = self.owner_ci_fixture()
        value = MODULE.amo_owner_ci_admission(ROOT, context, subject, pr)
        self.assertEqual(value["mode"], "DIRECT_OWNER_TESTED_PUSH")
        self.assertEqual(value["source_head"], self.head)
        self.assertFalse(value["independent_approval"])
        self.assertFalse(value["changes_main_admission"])
        self.assertFalse(value["effect_ack_done"])
        self.assertTrue(MODULE.amo_request(ROOT)["requires_native_main_protection"])
        workflow = (ROOT / MODULE.AMO_CI_WORKFLOW).read_text()
        job = workflow.split("\n  amo_unlisted:\n", 1)[1].split("\n  s1_firefox_extension:\n", 1)[0]
        self.assertIn("needs: test", job)
        self.assertIn("AMO_TEST_RESULT: ${{ needs.test.result }}", job)
        self.assertEqual(job.count("executor.amo_validate_owner_ci(Path.cwd())"), 2)
        self.assertIn("previous=executor.amo_signing_predecessor", job)
        for changes in ({"repository": "Goldkelch/qik-vrt"}, {"event": "pull_request"},
                {"event": "workflow_dispatch"}, {"actor": "github-actions[bot]"},
                {"triggering_actor": "different-reviewer"}, {"ref": "refs/heads/main"},
                {"workflow_ref": "other"}, {"workflow_sha": "c" * 40}, {"event_head": "c" * 40},
                {"run_attempt": 2}, {"run_attempt": True}, {"head": "bad"},
                {"test_result": "failure"}, {"test_result": "skipped"},
                {"tested_head": "c" * 40}, {"tested_tree": "c" * 40}):
            with self.subTest(changes=changes), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.amo_owner_ci_admission(ROOT, {**context, **changes}, subject, pr)

    def test_owner_ci_rejects_changed_package_and_foreign_closed_or_stale_pr(self):
        context, subject, pr = self.owner_ci_fixture()
        for changes in ({"repository": "Goldkelch/qik-vrt"}, {"source_head": "c" * 40},
                        {"source_tree": "c" * 40}, {"unsigned_xpi_sha256": "0" * 64}):
            with self.subTest(changes=changes), self.assertRaisesRegex(MODULE.ExecutorBlock, "PACKAGE_CHANGED"):
                MODULE.amo_owner_ci_admission(ROOT, context, {**subject, **changes}, pr)
        for path, value in [("number", 524), ("state", "closed"), ("merged", True),
                ("base.ref", "other"), ("base.repo.full_name", "Goldkelch/qik-vrt"),
                ("head.repo.full_name", "foreign/qik-vrt"), ("head.ref", "main"), ("head.sha", "c" * 40)]:
            broken = copy.deepcopy(pr); target = broken
            parts = path.split(".")
            for part in parts[:-1]:
                target = target[part]
            target[parts[-1]] = value
            with self.subTest(path=path), self.assertRaisesRegex(MODULE.ExecutorBlock, "PR523_HEAD_DRIFT"):
                MODULE.amo_owner_ci_admission(ROOT, context, subject, broken)
        self.contract["owner_ci_handoff"]["enabled"] = False
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "EXACT_OWNER_CI_HANDOFF"):
            MODULE.amo_owner_ci_admission(ROOT, context, subject, pr)

    def test_owner_ci_wrapper_reobserves_native_pr_and_actual_package(self):
        context, subject, pr = self.owner_ci_fixture()
        env = {"GITHUB_REPOSITORY": context["repository"], "GITHUB_EVENT_NAME": context["event"],
            "GITHUB_ACTOR": context["actor"], "GITHUB_TRIGGERING_ACTOR": context["triggering_actor"],
            "GITHUB_REF": context["ref"], "GITHUB_WORKFLOW_REF": context["workflow_ref"],
            "GITHUB_WORKFLOW_SHA": self.head, "GITHUB_SHA": self.head, "GITHUB_RUN_ATTEMPT": "1",
            "AMO_TEST_RESULT": "success", "AMO_TESTED_HEAD": self.head, "AMO_TESTED_TREE": self.tree}
        with mock.patch.object(MODULE, "_git", side_effect=[self.head, self.tree]), \
                mock.patch("tools.qikvrt_self_host.firefox_amo_input", return_value=(b"fixture", subject)) as package, \
                mock.patch.object(MODULE, "_amo_get", return_value=pr) as read:
            value = MODULE.amo_validate_owner_ci(ROOT, env)
        package.assert_called_once_with(ROOT, self.head, self.tree)
        read.assert_called_once_with(ROOT, "repos/ingolf-lohmann/qik-vrt/pulls/523")
        self.assertEqual(value["source_tree"], self.tree)

    def test_actual_ci_owner_handoff_records_exact_request_before_missing_pair_hold(self):
        workflow = (ROOT / MODULE.AMO_CI_WORKFLOW).read_text()
        script = workflow.split("          python3 -B - <<'PYAMO'\n", 1)[1].split("          PYAMO", 1)[0]
        script = "\n".join(line[10:] for line in script.splitlines())
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        tree = subprocess.check_output(["git", "rev-parse", "HEAD^{tree}"], cwd=ROOT, text=True).strip()
        context, subject, pr = self.owner_ci_fixture()
        context.update(head=head, tree=tree, event_head=head, workflow_sha=head, tested_head=head, tested_tree=tree)
        subject.update(source_head=head, source_tree=tree); pr["head"]["sha"] = head
        for issuer, secret, test_result in [(False, False, "success"), (True, False, "success"),
                (True, True, "success"), (True, True, "failure")]:
            fixture_context = {**context, "test_result": test_result}
            prelude = ("import json\nfrom tools import qikvrt_workflow_executor as executor\n"
                "executor.amo_validate_owner_ci=lambda root: executor.amo_owner_ci_admission(root, *json.loads(" +
                repr(json.dumps([fixture_context, subject, pr])) + "))\n")
            with self.subTest(issuer=issuer, secret=secret, test_result=test_result), tempfile.TemporaryDirectory() as directory:
                env = {**os.environ, "RUNNER_TEMP": directory, "GITHUB_OUTPUT": directory + "/outputs",
                    "GITHUB_REPOSITORY": MODULE.AMO_REPOSITORY, "GITHUB_ACTOR": "ingolf-lohmann",
                    "SIGN_REQUESTED": "true", "OWNER_CI_HANDOFF": "true", "EXPECTED_HEAD": head, "EXPECTED_TREE": tree,
                    "AMO_ISSUER_PRESENT": str(issuer).lower(), "AMO_SECRET_PRESENT": str(secret).lower(),
                    "AMO_EXECUTOR_RUN_ID": "0", "AMO_READBACK_ONLY": "false", "PREVIOUS_RUN_ID": "0"}
                result = subprocess.run([sys.executable, "-B", "-c", prelude + script], cwd=ROOT,
                    env=env, capture_output=True, text=True, timeout=20)
                value = json.loads((pathlib.Path(directory) / "amo-original/ACCESS_PREFLIGHT.json").read_bytes())
                self.assertTrue(value["signing_requested"])
                self.assertEqual(value["request_mode"], "DIRECT_OWNER_TESTED_PUSH")
                if test_result != "success":
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(value["first_boundary"], "AMO_SUCCESSFUL_EXACT_SUBJECT_TEST_REQUIRED")
                    self.assertFalse((pathlib.Path(directory) / "outputs").exists())
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(value["owner_ci_handoff"]["source_head"], head)
                    self.assertEqual(value["first_boundary"], None if issuer and secret else
                                     "AMO_CREDENTIAL_PAIR_NOT_DELIVERED_TO_THIS_JOB")
                    self.assertIn("submit=" + str(issuer and secret).lower(),
                                  (pathlib.Path(directory) / "outputs").read_text())

    def signing_history(self, dispatch=(), pushes=(), jobs=None):
        def read(path):
            if "/jobs?" in path:
                return {"jobs": (jobs or {}).get(int(path.split("/")[3]), [])}
            rows = list(pushes if "event=push" in path else dispatch)
            return {"total_count": len(rows), "workflow_runs": rows}
        return read

    def test_signing_journal_includes_owner_push_and_chooses_latest_actual_producer(self):
        dispatch = self.provider_run(600, created_at="2026-10-17T09:35:00Z")
        push = self.provider_run(700, event="push", head_branch=MODULE.AMO_OWNER_CI_REF,
                                 created_at="2026-10-17T09:36:00Z")
        read = self.signing_history([dispatch], [push], {600: [self.job()], 700: [self.job()]})
        self.assertEqual(MODULE.amo_signing_predecessor(ROOT, 800, 1, 0, read), 700)
        self.assertEqual(MODULE.amo_signing_predecessor(ROOT, 800, 1, 700, read), 700)
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "BINDING_MISMATCH"):
            MODULE.amo_signing_predecessor(ROOT, 800, 1, 600, read)
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "NOT_RERUN"):
            MODULE.amo_signing_predecessor(ROOT, 800, 2, 0, read)

    def test_signing_history_ignores_preflight_only_skipped_current_and_pregrant_push(self):
        current = self.provider_run(800, event="push", head_branch=MODULE.AMO_OWNER_CI_REF,
                                    created_at="2026-10-17T09:40:00Z")
        skipped = self.provider_run(700, event="push", head_branch=MODULE.AMO_OWNER_CI_REF,
                                    created_at="2026-10-17T09:36:00Z")
        old = self.provider_run(500, event="push", head_branch=MODULE.AMO_OWNER_CI_REF,
                                created_at="2026-10-17T09:30:00Z")
        job = self.job(); job["steps"][0]["conclusion"] = "skipped"
        read = self.signing_history([], [current, skipped, old], {700: [job], 500: [self.job()]})
        self.assertEqual(MODULE.amo_signing_predecessor(ROOT, 800, 1, 0, read), 0)
        # An actually started ambiguous/failed invocation is still a predecessor.
        job["steps"][0]["conclusion"] = "failure"
        self.assertEqual(MODULE.amo_signing_predecessor(ROOT, 800, 1, 0, read), 700)

    def test_signing_history_fails_closed_on_foreign_and_truncated_inventories(self):
        for changes in ({"repository": {"full_name": "foreign/qik-vrt"}}, {"path": "other.yml"},
                        {"event": "push"}, {"created_at": "bad"}):
            run = self.provider_run(600, **{"created_at": "2026-10-17T09:35:00Z", **changes})
            with self.subTest(changes=changes), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.amo_signing_predecessor(ROOT, 800, 1, 0, self.signing_history([run]))
        run = self.provider_run(600, created_at="2026-10-17T09:35:00Z")
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "JOB_INVENTORY_INCOMPLETE"):
            MODULE.amo_signing_predecessor(ROOT, 800, 1, 0, self.signing_history([run], jobs={600: [self.job()] * 100}))
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "RUN_INVENTORY_INCOMPLETE"):
            MODULE.amo_signing_predecessor(ROOT, 800, 1, 0, self.signing_history([run] * 100))

    def test_unrelated_commits_do_not_retry_failure_or_fabricate_done(self):
        previous = self.attempt("FAILED")
        for head in (self.head, "c" * 40):
            value = self.plan(previous, head=head)
            self.assertEqual(value["state"], "NOOP_UNCHANGED_SIGNING_FAILURE")
            self.assertFalse(value["dispatch"])
            self.assertFalse(value["effect_ack_done"])
        self.assertTrue(self.plan(previous, binding_revision="new-authorized-binding")["dispatch"])

    def test_ambiguous_ack_and_existing_run_never_start_replacement_upload(self):
        intent = self.plan()
        for response in (None, {}, {"workflow_run_id": 600}, {**self.response(), "run_url": "https://foreign.invalid/"}):
            previous = MODULE.amo_dispatch_record(intent, response)
            self.assertEqual(previous["last_attempt"]["state"], "AMBIGUOUS")
            self.assertFalse(self.plan(previous)["dispatch"])
        body = MODULE.amo_dispatch_body(intent, "f" * 64)
        self.assertTrue(body["return_run_details"])
        self.assertEqual(body["ref"], "main")
        self.assertEqual(body["inputs"]["amo_executor_run_id"], "500")

    def test_provider_abort_admits_only_one_independent_readback(self):
        for state in ("ABORTED", "READBACK_PENDING"):
            value = self.plan(self.attempt(state))
            self.assertTrue(value["dispatch"])
            self.assertTrue(value["readback_only"])
            body = MODULE.amo_dispatch_body(value, "f" * 64)
            self.assertTrue(body["inputs"]["amo_readback_only"])
            repeated = self.plan(self.attempt(state, readback=True))
            self.assertFalse(repeated["dispatch"])
            self.assertEqual(repeated["state"], "NOOP_AWAIT_NEW_PROVIDER_EVIDENCE")

    def test_provider_feedback_preserves_abort_status_without_inventing_cause(self):
        for conclusion in ("cancelled", "timed_out", "failure"):
            value = MODULE.amo_feedback(self.provider_run(600, conclusion=conclusion), [self.job(conclusion=conclusion)])
            self.assertEqual(value["conclusion"], conclusion)
            self.assertEqual(value["jobs"][0]["steps"][0]["conclusion"], conclusion)
            self.assertEqual(value["reason"], "NOT_EXPOSED_BY_GITHUB")

    def test_failure_diagnostics_return_codes_and_test_ids_without_private_log_text(self):
        raw = (b'MAKE_TEST_EXIT=2\nFAIL: test_closed_mode (tests.test_provider.NativeTests)\n'
               b'AssertionError: PRIVATE_VALUE_MUST_NOT_BE_RETURNED\n'
               b'Authorization: PRIVATE_AUTH_HEADER_MUST_NOT_BE_RETURNED\n'
               b'ERROR: test_second (tests.test_provider.NativeTests)\n')
        codes = MODULE.github_failure_codes(raw)
        self.assertEqual(codes["make_test_exit_codes"], [2])
        self.assertEqual(codes["failed_tests"], ["tests.test_provider.NativeTests.test_closed_mode",
                                                "tests.test_provider.NativeTests.test_second"])
        self.assertNotIn("PRIVATE_", json.dumps(codes))
        for message, expected in [(b'has exceeded the maximum execution time of 15 minutes', 'GITHUB_JOB_EXECUTION_LIMIT'),
                                  (b'Canceling since a higher priority waiting request exists', 'GITHUB_CONCURRENCY_SUPERSEDED')]:
            self.assertEqual(MODULE.github_failure_codes(message)["provider_reason_code"], expected)
        self.assertNotIn("provider_reason_code", MODULE.github_failure_codes(b'The operation was canceled.'))

    def test_missing_failure_log_keeps_provider_conclusion_without_retry(self):
        feedback = MODULE.amo_feedback(self.provider_run(600, conclusion="cancelled"), [self.job(conclusion="cancelled")])
        with mock.patch.object(MODULE, "_amo_get", side_effect=MODULE.ExecutorBlock("AMO_GITHUB_GET_DENIED_403")) as call:
            value = MODULE.github_failure_feedback(ROOT, feedback)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(value["conclusion"], "cancelled")
        self.assertEqual(value["jobs"][0]["diagnostics"]["state"], "ORIGINAL_LOG_UNAVAILABLE")
        self.assertEqual(feedback["jobs"][0].get("diagnostics"), None)

    def test_original_python312_github_line_keeps_exact_test_identity(self):
        raw = (b'2026-10-16T23:20:03Z FAIL: test_mode (tests.test_provider.NativeTests.test_mode)\n'
               b'2026-10-16T23:20:04Z MAKE_TEST_EXIT=2\n')
        value = MODULE.github_failure_codes(raw)
        self.assertEqual(value["failed_tests"], ["tests.test_provider.NativeTests.test_mode"])
        self.assertEqual(value["make_test_exit_codes"], [2])

    def test_finished_signing_is_read_even_if_entire_workflow_never_returns(self):
        run = self.provider_run(600, status="in_progress", conclusion=None)
        jobs = {"total_count": 2, "jobs": [self.job(), self.job("in_progress", None, "Full test still running")]}
        def get(root, endpoint, **kwargs):
            if endpoint.endswith("/600"): return run
            if endpoint.endswith("/600/jobs?per_page=100"): return jobs
            self.fail("unexpected wait or GET: " + endpoint)
        with mock.patch.object(MODULE, "_amo_get", side_effect=get), mock.patch.object(MODULE, "amo_artifact", return_value=self.original()):
            value = MODULE.amo_reconcile(ROOT, self.attempt())
        self.assertEqual(value["last_attempt"]["state"], "SIGNED")
        self.assertEqual(value["github_feedback"]["status"], "in_progress")
        self.assertEqual(self.plan(value)["state"], "SIGNING_SOURCE_BOUND")
        self.assertFalse(value["public_production_verified"])

    def test_missing_original_on_cancel_is_readback_only_never_age_based_retry(self):
        for conclusion in ("cancelled", "timed_out"):
            def get(root, endpoint, **kwargs):
                if endpoint.endswith("/600"): return self.provider_run(600, conclusion=conclusion)
                return {"total_count": 1, "jobs": [self.job(conclusion=conclusion)]}
            with mock.patch.object(MODULE, "_amo_get", side_effect=get), mock.patch.object(MODULE, "amo_artifact", return_value=None):
                value = MODULE.amo_reconcile(ROOT, self.attempt())
            self.assertEqual(value["last_attempt"]["state"], "ABORTED")
            self.assertTrue(self.plan(value)["readback_only"])

    def test_altered_signed_bytes_or_foreign_caller_fail_closed(self):
        jobs = {"total_count": 1, "jobs": [self.job()]}
        for original in (self.original(executor=999), {**self.original(), "standard-signed.xpi": b"tampered"}):
            with mock.patch.object(MODULE, "amo_run", return_value=self.provider_run(600)), \
                    mock.patch.object(MODULE, "_amo_get", return_value=jobs), \
                    mock.patch.object(MODULE, "amo_artifact", return_value=original):
                with self.assertRaises(MODULE.ExecutorBlock):
                    MODULE.amo_reconcile(ROOT, self.attempt())

    def test_still_running_caller_does_not_block_original_intent_recovery(self):
        intent = self.plan(run_id=499)
        caller = self.provider_run(499, MODULE.AMO_NATIVE_WORKFLOW, "in_progress", None)
        current = self.provider_run(500, MODULE.AMO_NATIVE_WORKFLOW, created_at="2026-10-17T00:00:02Z")
        job = self.job("in_progress", None, MODULE.AMO_JOB)
        job["steps"][0]["name"] = MODULE.AMO_DISPATCH_STEP
        def get(root, endpoint, **kwargs):
            if endpoint.endswith("/500"): return current
            if endpoint.endswith("/499"): return caller
            if "/workflows/" in endpoint: return {"total_count": 2, "workflow_runs": [current, caller]}
            if endpoint.endswith("/499/jobs?per_page=100"): return {"total_count": 1, "jobs": [job]}
            self.fail(endpoint)
        def artifact(root, run_id, name, allowed):
            return {"intent.json": MODULE.canonical_json_bytes(intent)} if name == "qikvrt-amo-intent-499" else None
        with mock.patch.object(MODULE, "_amo_get", side_effect=get), \
                mock.patch.object(MODULE, "amo_artifact", side_effect=artifact), \
                mock.patch.object(MODULE, "amo_reconcile", side_effect=lambda root, value: value):
            receipt, verified = MODULE.amo_previous(ROOT, 500)
        self.assertTrue(verified)
        self.assertEqual(receipt["last_attempt"]["state"], "AMBIGUOUS")
        self.assertEqual(receipt["last_attempt"]["executor_run_id"], 499)

    def test_first_activation_uses_verified_source_boundary_without_scanning_old_jobs(self):
        self.check_pre_activation_boundary()

    def test_changed_pre_activation_contract_cannot_reset_history(self):
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "PRE_ACTIVATION_SOURCE_UNVERIFIED"):
            self.check_pre_activation_boundary(tampered=True)

    def check_pre_activation_boundary(self, tampered=False):
        request = copy.deepcopy(self.request)
        old = MODULE.canonical_json_bytes({"owner_authorized_operations": {}})
        blob = hashlib.sha1(f"blob {len(old)}\0".encode() + old).hexdigest()
        request["pre_activation_main"]["contract_blob"] = blob
        head = request["pre_activation_main"]["head"]
        current = self.provider_run(3000, MODULE.AMO_NATIVE_WORKFLOW, created_at="2026-10-17T00:00:01Z")
        # More historical runs than the normal journal-discovery budget. The
        # actual old source has no such producer, including its reruns.
        old_runs = [self.provider_run(i, MODULE.AMO_NATIVE_WORKFLOW, "in_progress", None,
                    head_sha=head, run_attempt=7) for i in range(2999, 0, -1)]
        source = {"path": MODULE.CONTRACT_RELATIVE_PATH, "type": "file", "encoding": "base64",
                  "size": len(old), "sha": "0" * 40 if tampered else blob,
                  "content": base64.b64encode(old).decode()}
        def get(root, endpoint, **kwargs):
            if endpoint.endswith("/3000"): return current
            if "/workflows/" in endpoint: return {"total_count": len(old_runs), "workflow_runs": old_runs[:MODULE.AMO_RUN_PAGE_SIZE]}
            if endpoint.endswith("/2999"): return old_runs[0]
            if "/contents/" in endpoint: return source
            self.fail("unexpected historical scan or wait: " + endpoint)
        with mock.patch.object(MODULE, "amo_request", return_value=request), \
                mock.patch.object(MODULE, "_amo_get", side_effect=get) as read:
            result, verified = MODULE.amo_previous(ROOT, 3000)
        self.assertIsNone(result)
        self.assertTrue(verified)
        self.assertEqual(read.call_count, 4)

    def test_completed_event_is_checked_against_original_github_run(self):
        with tempfile.TemporaryDirectory() as directory:
            path = pathlib.Path(directory) / "event.json"
            original = self.provider_run(600, conclusion="cancelled")
            event = {"action": "completed", "repository": {"full_name": MODULE.AMO_REPOSITORY}, "workflow_run": original}
            path.write_text(json.dumps(event))
            with mock.patch.dict(os.environ, {"GITHUB_EVENT_PATH": str(path)}), mock.patch.object(MODULE, "amo_run", return_value=original):
                self.assertEqual(MODULE.amo_event(ROOT, {**self.context, "event": "workflow_run"})["conclusion"], "cancelled")
                path.write_text(json.dumps({**event, "workflow_run": {**original, "conclusion": "success"}}))
                with self.assertRaisesRegex(MODULE.ExecutorBlock, "EVENT_MISMATCH"):
                    MODULE.amo_event(ROOT, {**self.context, "event": "workflow_run"})

    def test_bot_delegation_returns_without_caller_completion_or_later_ack(self):
        intent = self.plan()
        raw = MODULE.canonical_json_bytes(intent)
        env = {"AMO_EXECUTOR_RUN_ID": "500", "GITHUB_RUN_ID": "600", "GITHUB_ACTOR": "github-actions[bot]",
            "GITHUB_REPOSITORY": MODULE.AMO_REPOSITORY, "GITHUB_EVENT_NAME": "workflow_dispatch", "GITHUB_REF": "refs/heads/main",
            "GITHUB_WORKFLOW_REF": f"{MODULE.AMO_REPOSITORY}/{MODULE.AMO_CI_WORKFLOW}@refs/heads/main",
            "GITHUB_RUN_ATTEMPT": "1", "GITHUB_SHA": self.head, "EXPECTED_HEAD": self.head, "EXPECTED_TREE": self.tree,
            "AMO_INTENT_SHA256": hashlib.sha256(raw).hexdigest(), "AMO_READBACK_ONLY": "false"}
        job = self.job("in_progress", None, MODULE.AMO_JOB); job["steps"][0]["name"] = MODULE.AMO_DISPATCH_STEP
        def get(root, endpoint, **kwargs):
            if endpoint.endswith("/heads/main"): return {"object": {"sha": self.head}}
            if endpoint.endswith("/rules/branches/main"): return self.rules
            if endpoint.endswith("/branches/main"): return self.branch
            if endpoint.endswith("/500/jobs?per_page=100"): return {"total_count": 1, "jobs": [job]}
            self.fail("unexpected ACK wait: " + endpoint)
        from tools import qikvrt_self_host as host
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(MODULE, "_amo_get", side_effect=get), \
                mock.patch.object(MODULE, "_git", side_effect=lambda root, *args: self.tree if "HEAD^{tree}" in args else self.head), \
                mock.patch.object(MODULE, "read_authority_main", return_value=self.authority), \
                mock.patch.object(MODULE, "amo_run", return_value=self.provider_run(500, MODULE.AMO_NATIVE_WORKFLOW, "in_progress", None)), \
                mock.patch.object(MODULE, "amo_artifact", return_value={"intent.json": raw}) as artifact, \
                mock.patch.object(host, "firefox_amo_input", return_value=(b"", self.subject)):
            MODULE.amo_validate_delegation(ROOT)
            self.assertEqual(artifact.call_count, 1)

    def test_original_artifact_digest_and_closed_inventory_are_enforced(self):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive: archive.writestr("intent.json", b"{}")
        raw = stream.getvalue()
        metadata = {"total_count": 1, "artifacts": [{"id": 800, "name": "expected", "expired": False,
            "workflow_run": {"id": 500}, "size_in_bytes": len(raw), "digest": "sha256:" + hashlib.sha256(raw).hexdigest()}]}
        with mock.patch.object(MODULE, "_amo_get", side_effect=[metadata, raw]):
            self.assertEqual(MODULE.amo_artifact(ROOT, 500, "expected", {"intent.json"}), {"intent.json": b"{}"})
        for allowed, data in ((set(), raw), ({"intent.json"}, raw + b"altered")):
            with mock.patch.object(MODULE, "_amo_get", side_effect=[metadata, data]), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.amo_artifact(ROOT, 500, "expected", allowed)

    def test_lost_dispatch_ack_is_recovered_from_original_ci_backlink(self):
        previous = MODULE.amo_dispatch_record(self.plan(), None)
        def get(root, endpoint, **kwargs):
            if "/workflows/qikvrt_ci.yml/runs?" in endpoint:
                return {"total_count": 1, "workflow_runs": [self.provider_run(600, actor={"login": "github-actions[bot]"})]}
            if "/600/jobs?" in endpoint: return {"total_count": 1, "jobs": [self.job()]}
            self.fail(endpoint)
        def run(root, run_id, workflow): return self.provider_run(run_id, workflow)
        with mock.patch.object(MODULE, "_amo_get", side_effect=get), \
                mock.patch.object(MODULE, "amo_run", side_effect=run), \
                mock.patch.object(MODULE, "amo_artifact", return_value=self.original()):
            result = MODULE.amo_reconcile(ROOT, previous)
        self.assertEqual(result["last_attempt"]["target_run_id"], 600)
        self.assertEqual(result["last_attempt"]["state"], "SIGNED")

    def test_out_of_order_event_keeps_newer_obligation_without_dispatch(self):
        context = {**self.context, "event": "workflow_run"}
        previous = self.attempt()
        previous["last_attempt"]["target_run_id"] = 601
        with mock.patch.object(MODULE, "amo_context", return_value=context), \
                mock.patch.object(MODULE, "_git", side_effect=lambda root, *args: self.tree if "HEAD^{tree}" in args else self.head), \
                mock.patch.object(MODULE, "amo_event", return_value=self.provider_run(600)), \
                mock.patch.object(MODULE, "amo_previous", return_value=(previous, True)):
            result = MODULE.amo_live_plan(ROOT)
        self.assertFalse(result["dispatch"])
        self.assertEqual(result["last_attempt"]["target_run_id"], 601)
        self.assertEqual(result["first_boundary"], "AMO_UNRELATED_OR_SUPERSEDED_COMPLETION_EVENT")

    def test_receiver_cannot_wait_behind_caller_or_poll_for_workflow_return(self):
        workflow = EXECUTOR_WORKFLOW.read_text()
        self.assertNotIn("\nconcurrency:", workflow)
        receiver = workflow.split("  github-run-feedback:\n")[1].split("  owner-firefox-signing:\n")[0]
        self.assertNotIn("    needs:", receiver)
        self.assertNotIn("    concurrency:", receiver)
        self.assertIn('types: [completed]', workflow)
        self.assertIn("format('feedback-{0}', github.event.workflow_run.id)", workflow)
        self.assertNotIn("sleep ", workflow)
        self.assertNotIn("seq 1 12", workflow)
        self.assertIn('return_run_details:true', workflow)


class AMOMetadataPagingTests(unittest.TestCase):
    def test_large_provider_shaped_rows_fit_without_raising_the_byte_limit_or_losing_history(self):
        from urllib.parse import parse_qs
        rows = [{"id": n, "repository": {"description": "x" * 13000}} for n in range(1, 101)]
        oversized = json.dumps({"total_count": 100, "workflow_runs": rows}).encode()
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "AMO_METADATA_CAPACITY_LIMIT"):
            MODULE._amo_object(oversized)
        requested, sizes = [], []
        def get(command, **kwargs):
            self.assertEqual(command[command.index("--method") + 1], "GET")
            query = parse_qs(command[-1].split("?", 1)[1])
            size, page = int(query["per_page"][0]), int(query["page"][0])
            requested.append((size, page))
            raw = json.dumps({"total_count": len(rows), "workflow_runs": rows[(page-1)*size:page*size]}).encode()
            sizes.append(len(raw))
            return subprocess.CompletedProcess(command, 0, raw, b"")
        with mock.patch.dict(os.environ, {"GH_TOKEN": "fixture-only"}), mock.patch.object(MODULE.subprocess, "run", side_effect=get):
            pages = list(MODULE._amo_run_pages(lambda endpoint: MODULE._amo_get(ROOT, endpoint),
                "repos/ingolf-lohmann/qik-vrt/actions/runs?branch=main", "INCOMPLETE"))
        self.assertEqual([r["id"] for page in pages for r in page], list(range(1, 101)))
        self.assertTrue(all(size < 1_048_576 for size in sizes))
        self.assertEqual(MODULE.AMO_RUN_PAGE_SIZE * len(requested), 100)
        self.assertEqual(MODULE.AMO_RUN_HISTORY_BUDGET, 1600)

    def test_partial_api_search_result_cannot_establish_complete_history(self):
        from urllib.parse import parse_qs
        def read(endpoint):
            page = int(parse_qs(endpoint.split("?", 1)[1])["page"][0])
            start = (page-1) * MODULE.AMO_RUN_PAGE_SIZE
            return {"total_count": 1010, "workflow_runs": [{"id": n+1} for n in range(start, min(start+20, 1000))]}
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "INCOMPLETE"):
            list(MODULE._amo_run_pages(read, "runs", "INCOMPLETE"))

    def test_missing_counts_count_drift_duplicate_rows_and_short_pages_fail_closed(self):
        first = [{"id": n} for n in range(1, 21)]
        cases = [
            [{"workflow_runs": []}],
            [{"total_count": True, "workflow_runs": []}],
            [{"total_count": 40, "workflow_runs": first}, {"total_count": 41, "workflow_runs": [{"id": n} for n in range(21, 41)]}],
            [{"total_count": 40, "workflow_runs": first}, {"total_count": 40, "workflow_runs": first}],
            [{"total_count": 30, "workflow_runs": first}, {"total_count": 30, "workflow_runs": []}],
        ]
        for responses in cases:
            with self.subTest(responses=len(responses)), self.assertRaisesRegex(MODULE.ExecutorBlock, "INCOMPLETE"):
                list(MODULE._amo_run_pages(mock.Mock(side_effect=responses), "runs", "INCOMPLETE"))

    def test_active_writer_beyond_first_page_is_observed(self):
        from urllib.parse import parse_qs
        calls = []
        def read(root, endpoint):
            calls.append(endpoint);q = parse_qs(endpoint.split("?", 1)[1]);status = q["status"][0]
            rows = [{"id": n, "status": "queued", "name": "other"} for n in range(1, 21)]
            rows.append({"id": 21, "status": "queued", "name": "existing-writer"})
            if status != "queued": rows = []
            start = (int(q["page"][0])-1)*20
            return {"total_count": len(rows), "workflow_runs": rows[start:start+20]}
        with mock.patch.object(MODULE, "_amo_get", side_effect=read):
            self.assertTrue(MODULE._amo_competing_writer(ROOT, ["existing-writer"]))
        self.assertTrue(any("status=queued" in p and "page=2" in p for p in calls))

    def test_history_budget_exhaustion_never_becomes_no_prior_attempt(self):
        from urllib.parse import parse_qs
        def read(endpoint):
            page = int(parse_qs(endpoint.split("?", 1)[1])["page"][0]);start=(page-1)*20
            return {"total_count": 1601, "workflow_runs": [{"id": n+1} for n in range(start,start+20)]}
        with self.assertRaisesRegex(MODULE.ExecutorBlock, "INCOMPLETE"):
            list(MODULE._amo_run_pages(read, "runs", "INCOMPLETE"))


class WorkspaceTaskIntakeTests(unittest.TestCase):
    """Isolated source/run fixtures; never a claim of productive admission."""

    def setUp(self):
        self.task = {"id": "b50951b4-1194-431b-aa43-d81d262a19d3", "title": "Prüfung äöü",
            "description": "Private task prose must stay out of public artifacts", "status": "open",
            "priority": "high", "cognition": "artificial", "version": 1, "visibility": "shared",
            "createdAt": "2026-11-01T00:00:00.000Z", "updatedAt": "2026-11-01T00:00:00.000Z"}
        self.binding = {"id": self.task["id"], "version": 1, "sha256": MODULE.workspace_task_digest(self.task)}
        self.contract = copy.deepcopy(MODULE.load_contract(ROOT))
        self.contract["workspace_task_intake"]["work_items"] = [{"id": self.task["id"], "min_version": 1}]
        self.pin = hashlib.sha256(CONTRACT.read_bytes()).hexdigest()
        self.identity = {"repository": MODULE.AMO_REPOSITORY, "run_id": 71, "run_attempt": 1,
            "head": "a" * 40, "tree": "b" * 40, "workflow": MODULE.AMO_NATIVE_WORKFLOW,
            "workflow_sha": "a" * 40, "contract_sha256": self.pin, "scope": "VERSIONED_TASK_COORDINATION_ONLY"}
        self.receipt = {"schema": "qikvrt-workspace-task-acceptance/v1", "task_id": self.task["id"],
            "task_version": 1, "task_sha256": self.binding["sha256"], "state": "WORKFLOW_ACCEPTED",
            "authority": self.identity, "independent_readback_required": True,
            "productive_effect_verified": False, "effect_ack_done": False}
        self.response = {"task": self.task, "task_sha256": self.binding["sha256"], "workflowAcceptance": None}
        self.environment = {"GITHUB_EVENT_NAME": "push", "GITHUB_REPOSITORY": MODULE.AMO_REPOSITORY,
            "GITHUB_REF": "refs/heads/main", "GITHUB_SHA": "a" * 40, "GITHUB_RUN_ID": "71",
            "GITHUB_WORKFLOW_REF": MODULE.AMO_REPOSITORY + "/" + MODULE.AMO_NATIVE_WORKFLOW + "@refs/heads/main",
            "ACTIONS_ID_TOKEN_REQUEST_URL": "https://run-actions-1.actions.githubusercontent.com/token?api-version=1",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "native-request-secret"}

    def invoke(self, replies, **changes):
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp)
            with mock.patch.dict(os.environ, {**self.environment, **changes}), \
                    mock.patch.object(MODULE, "load_contract", return_value=self.contract), \
                    mock.patch.object(MODULE, "_git", side_effect=lambda root, *args: "b" * 40 if args[-1] == "HEAD^{tree}" else "a" * 40), \
                    mock.patch.object(MODULE, "read_authority_main", return_value={"main_head": "a" * 40, "main_tree": "b" * 40}), \
                    mock.patch.object(MODULE, "_workspace_http", side_effect=replies) as http:
                try:
                    result = MODULE.workspace_task_intake(path)
                    failure = None
                except MODULE.ExecutorBlock as exc:
                    result, failure = None, str(exc)
                stored = json.loads((path / "acceptance.json").read_bytes())
                return result, failure, http.call_args_list, stored

    def test_native_coordination_acceptance_reads_actual_task_then_persists_then_reads(self):
        result, failure, calls, stored = self.invoke([{"value": "signed.native.jwt"}, self.response,
            {"receipt": self.receipt}, {**self.response, "workflowAcceptance": self.receipt}])
        self.assertIsNone(failure)
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[2].args[2]["task_id"], self.task["id"])
        self.assertEqual(calls[2].args[2]["task_version"], 1)
        self.assertEqual(result["receipts"], [self.receipt])
        self.assertTrue(result["independent_readback_required"])
        self.assertFalse(result["effect_ack_done"])
        text = json.dumps(stored)
        for private in (self.task["description"], "signed.native.jwt", "native-request-secret"):
            self.assertNotIn(private, text)

    def test_client_denial_preserves_bounded_diagnostic_without_requesting_oidc(self):
        diagnostic = {"resource": "MAIN_REF", "http_status": 403,
            "reason": "HTTP_DENIAL", "authentication_verified": False,
            "rate_limit_remaining": 0, "rate_limit_reset": 1793523623,
            "retry_condition": "QUOTA_RESET_AND_FRESH_ORIGINAL_READBACK_REQUIRED"}
        with tempfile.TemporaryDirectory() as temp:
            path = pathlib.Path(temp)
            with mock.patch.dict(os.environ, self.environment), \
                    mock.patch.object(MODULE, "load_contract", return_value=self.contract), \
                    mock.patch.object(MODULE, "_git", side_effect=lambda root, *args: "b" * 40 if args[-1] == "HEAD^{tree}" else "a" * 40), \
                    mock.patch.object(MODULE, "read_authority_main", side_effect=MODULE.ExecutorBlock(
                        "AUTHORITY_READBACK_DENIED HTTP_403", readback=diagnostic)), \
                    mock.patch.object(MODULE, "_workspace_http") as http:
                with self.assertRaisesRegex(MODULE.ExecutorBlock, "AUTHORITY_READBACK_DENIED HTTP_403"):
                    MODULE.workspace_task_intake(path)
            http.assert_not_called()
            stored = json.loads((path / "acceptance.json").read_bytes())
        self.assertEqual(stored["authority_readback"], diagnostic)
        self.assertEqual(stored["state"], "HOLD")
        self.assertEqual(stored["receipts"], [])
        self.assertFalse(stored["effect_ack_done"])
        self.assertNotIn("native-request-secret", json.dumps(stored))

    def test_unredacted_transport_contract_cannot_request_a_workload_token(self):
        for field, value in (("identity_header", "X-QIKVRT-Workflow-Identity"),
                             ("identity_cookie", "foreign-service-cookie")):
            with self.subTest(field=field):
                original = self.contract["workspace_task_intake"][field]
                self.contract["workspace_task_intake"][field] = value
                _, error, calls, stored = self.invoke([])
                self.assertEqual(error, "WORKSPACE_NATIVE_MAIN_ADMISSION_REQUIRED")
                self.assertEqual(calls, [])
                self.assertEqual(stored["receipts"], [])
                self.contract["workspace_task_intake"][field] = original

    def test_ambiguous_acceptance_is_not_retried_and_successor_reads_first(self):
        result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, self.response,
            MODULE.ExecutorBlock("WORKSPACE_READBACK_UNAVAILABLE")])
        self.assertIsNone(result); self.assertEqual(len(calls), 3)
        self.assertEqual(stored["state"], "HOLD")
        self.assertEqual(error, "WORKSPACE_READBACK_UNAVAILABLE")
        result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"},
            {**self.response, "workflowAcceptance": self.receipt},
            {**self.response, "workflowAcceptance": self.receipt}], GITHUB_RUN_ID="72")
        self.assertIsNone(error)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(len(call.args) == 2 for call in calls))
        self.assertEqual(result["receipts"][0]["authority"]["run_id"], 71)
        self.assertEqual(result["observer_run_id"], 72)

    def test_changed_task_and_failed_checker_cannot_become_success(self):
        cases = [{**self.response, "task": {**self.task, "version": 2}},
                 {**self.response, "task": {**self.task, "description": "Changed bytes"}},
                 {**self.response, "task": {**self.task, "visibility": "private"}}]
        for changed in cases:
            with self.subTest(changed=changed):
                result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, changed])
                self.assertIsNone(result); self.assertEqual(len(calls), 2)
                self.assertEqual(stored["state"], "HOLD")
        result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, self.response,
            {"receipt": self.receipt}, {**self.response, "workflowAcceptance": None}])
        self.assertIsNone(result); self.assertEqual(stored["state"], "HOLD")

    def test_replay_wrong_source_and_productive_claims_rejected(self):
        for change in ({"task_version": 2}, {"task_sha256": "f" * 64}, {"effect_ack_done": True},
                       {"productive_effect_verified": True}, {"independent_readback_required": False},
                       {"authority": {**self.identity, "workflow": "foreign.yml"}},
                       {"authority": {**self.identity, "repository": "foreign/repo"}},
                       {"authority": {**self.identity, "head": "unavailable"}},
                       {"authority": {**self.identity, "scope": "EXECUTE_ANY_PROSE"}}):
            with self.subTest(change=change), self.assertRaises(MODULE.ExecutorBlock):
                MODULE.validate_workspace_acceptance({**self.receipt, **change}, self.task, self.binding, self.pin)

    def test_fresh_later_version_gets_its_own_receipt(self):
        later = {**self.task, "version": 4, "description": "Admitted editor continuation, still data only"}
        pin = MODULE.workspace_task_digest(later)
        receipt = {**self.receipt, "task_version": 4, "task_sha256": pin}
        response = {"task": later, "task_sha256": pin, "workflowAcceptance": None}
        result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, response,
            {"receipt": receipt}, {**response, "workflowAcceptance": receipt}])
        self.assertIsNone(error)
        self.assertEqual(calls[2].args[2]["task_version"], 4)
        self.assertEqual(result["receipts"][0]["task_sha256"], pin)
        self.assertFalse(stored["effect_ack_done"])

    def pinned_fixture(self):
        source = copy.deepcopy(MODULE.load_contract(ROOT)["workspace_task_intake"]["work_items"][-1])
        self.assertEqual(source["id"], "24671a11-efdb-5c38-9ad4-b3ff22a93dd8")
        self.assertEqual((source["min_version"], source["exact_version"]), (2, 2))
        self.assertRegex(source["task_sha256"], r"^[0-9a-f]{64}$")
        task = {**self.task, "id": source["id"], "version": 2}
        source["task_sha256"] = MODULE.workspace_task_digest(task)
        receipt = {**self.receipt, "task_id": source["id"], "task_version": 2,
                   "task_sha256": source["task_sha256"]}
        return source, {"task": task, "task_sha256": source["task_sha256"], "workflowAcceptance": None}, receipt

    def test_pinned_intake_preserves_prior_receipt_and_never_claims_holder_delivery(self):
        source, initial, receipt = self.pinned_fixture()
        self.contract["workspace_task_intake"]["work_items"].append(source)
        prior = {**self.response, "workflowAcceptance": self.receipt}
        readback = {**initial, "workflowAcceptance": {**receipt, "detail": self.task["description"]}}
        result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, prior, prior,
                                                   initial, {}, readback])
        self.assertIsNone(error)
        self.assertEqual([c.kwargs["stage"] for c in calls],
                         ["OIDC_TOKEN", "TASK_READ", "TASK_READBACK", "TASK_READ", "TASK_ACCEPT", "TASK_READBACK"])
        self.assertTrue(calls[3].args[0].endswith("/tasks/" + source["id"]))
        self.assertEqual(calls[4].args[2], {"schema": "qikvrt-workspace-task-accept/v1",
            "task_id": source["id"], "task_version": 2, "task_sha256": source["task_sha256"]})
        self.assertEqual(result["receipts"], [self.receipt, receipt])
        pending = stored["holder_requests"][0]
        self.assertEqual(pending["state"], "AWAITING_HOLDER_ACK")
        self.assertFalse(pending["holder_delivery_verified"] or pending["execution_verified"])
        self.assertFalse(stored["effect_ack_done"] or stored["productive_effect_verified"])
        self.assertNotIn(self.task["description"], json.dumps(stored))

    def test_pinned_request_rejects_newer_older_and_rehashed_altered_bytes_before_post(self):
        source, initial, receipt = self.pinned_fixture()
        self.contract["workspace_task_intake"]["work_items"] = [source]
        for change in ({"version": 1}, {"version": 3}, {"description": "changed"}, {"status": "done"}):
            task = {**initial["task"], **change}
            result, error, calls, stored = self.invoke([{"value": "signed.native.jwt"},
                {**initial, "task": task, "task_sha256": MODULE.workspace_task_digest(task)}])
            self.assertIsNone(result)
            self.assertEqual(len(calls), 2)
            self.assertEqual(stored["state"], "HOLD")
            self.assertNotIn("holder_requests", stored)

    def test_partial_or_malformed_pin_is_not_rolling_authority(self):
        source, _, _ = self.pinned_fixture()
        for bad in ({k: v for k, v in source.items() if k != "exact_version"},
                    {k: v for k, v in source.items() if k != "task_sha256"},
                    {**source, "exact_version": True}, {**source, "task_sha256": "bad"},
                    {**source, "min_version": 1}):
            self.contract["workspace_task_intake"]["work_items"] = [bad]
            _, error, calls, _ = self.invoke([{"value": "signed.native.jwt"}])
            self.assertEqual(error, "WORKSPACE_TASK_PIN_INVALID")
            self.assertEqual(len(calls), 1)

    def test_pinned_replay_is_read_only_and_drift_during_readback_holds(self):
        source, initial, receipt = self.pinned_fixture()
        self.contract["workspace_task_intake"]["work_items"] = [source]
        seen = {**initial, "workflowAcceptance": receipt}
        _, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, seen, seen])
        self.assertIsNone(error)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(len(c.args) == 2 for c in calls))
        changed = {**seen, "task": {**initial["task"], "version": 3}}
        _, error, calls, stored = self.invoke([{"value": "signed.native.jwt"}, initial, {}, changed])
        self.assertEqual(error, "WORKSPACE_ACCEPTANCE_INVALID")
        self.assertNotIn("holder_requests", stored)

    def test_wrong_native_context_is_rejected_before_any_network(self):
        for changes in ({"GITHUB_REF": "refs/heads/foreign"}, {"GITHUB_REPOSITORY": "Goldkelch/qik-vrt"},
                        {"ACTIONS_ID_TOKEN_REQUEST_TOKEN": ""}, {"ACTIONS_ID_TOKEN_REQUEST_URL": "https://foreign.test/token"}):
            with self.subTest(changes=changes):
                result, error, calls, stored = self.invoke([], **changes)
                self.assertIsNone(result); self.assertEqual(calls, [])
                self.assertEqual(stored["state"], "HOLD")

    def test_existing_workflow_is_reused_with_job_scoped_identity_permission(self):
        source = EXECUTOR_WORKFLOW.read_text()
        job = source.split("  workspace-task-intake:", 1)[1].split("  owner-reminders:", 1)[0]
        self.assertIn("id-token: write", job)
        self.assertIn("contents: read", job)
        self.assertIn("actions: read", job)
        self.assertNotIn("contents: write", job)
        self.assertNotIn("actions: write", job)
        self.assertIn("workspace-task-intake --output-dir", job)
        self.assertNotIn("secrets.", job)

    def test_workload_header_is_distinct_from_platform_authorization(self):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.status = 200
        response.read.return_value = b'{"ok": true}'
        opener = mock.Mock()
        opener.open.return_value = response
        for url, expected in ((MODULE.WORKSPACE_ORIGIN + "/api/v1/authority/tasks/test", "cookie"),
                              ("https://run-actions-1.actions.githubusercontent.com/token", "authorization")):
            response.geturl.return_value = url
            with mock.patch.object(MODULE.urllib.request, "build_opener", return_value=opener):
                self.assertEqual(MODULE._workspace_http(url, "synthetic-secret", stage="TEST"), {"ok": True})
            headers = {key.lower(): value for key, value in opener.open.call_args.args[0].header_items()}
            self.assertEqual(headers[expected], MODULE.WORKSPACE_IDENTITY_COOKIE + "=synthetic-secret" if expected == "cookie" else "Bearer synthetic-secret")
            self.assertNotIn("authorization" if expected == "cookie" else "cookie", headers)
            self.assertNotIn("x-qikvrt-workflow-identity", headers)

    def test_denial_retains_stage_and_safe_code_without_response_or_token(self):
        url = MODULE.WORKSPACE_ORIGIN + "/api/v1/authority/tasks/test"
        for body, expected in ((b'{"error":{"code":"WRONG_RUN_IDENTITY","message":"synthetic-secret"}}', "WRONG_RUN_IDENTITY"),
                               (b'{"error":{"code":"UNRECOGNIZED_PRIVATE_VALUE"}}', "JSON_DENIAL"),
                               (b'<html>synthetic-secret</html>', "NON_JSON_DENIAL")):
            denial = MODULE.urllib.error.HTTPError(url, 403, "forbidden", {}, io.BytesIO(body))
            opener = mock.Mock();opener.open.side_effect = denial
            with mock.patch.object(MODULE.urllib.request, "build_opener", return_value=opener):
                with self.assertRaises(MODULE.ExecutorBlock) as caught:
                    MODULE._workspace_http(url, "synthetic-secret", stage="TASK_READ")
            self.assertEqual(str(caught.exception), "WORKSPACE_TASK_READ_HTTP_403_" + expected)
            self.assertNotIn("synthetic-secret", str(caught.exception))

    def test_native_denial_retains_only_allowlisted_public_upstream_diagnostics(self):
        url = MODULE.WORKSPACE_ORIGIN + "/api/v1/authority/tasks/test"
        cases = [
            ({"resource": "MAIN_REF", "reason": "HTTP_DENIAL", "status": 403, "rate_limit_remaining": 0}, "_UPSTREAM_MAIN_REF_HTTP_403_RATE_LIMIT_EXHAUSTED"),
            ({"resource": "SOURCE_CONTRACT", "reason": "HTTP_DENIAL", "status": 429, "rate_limit_remaining": 0}, "_UPSTREAM_SOURCE_CONTRACT_HTTP_429_RATE_LIMIT_EXHAUSTED"),
            ({"resource": "WORKFLOW_RUN", "reason": "HTTP_DENIAL", "status": 503, "rate_limit_remaining": 0}, "_UPSTREAM_WORKFLOW_RUN_HTTP_503"),
            ({"resource": "MAIN_REF", "reason": "REQUEST_FAILED", "status": 0}, "_UPSTREAM_MAIN_REF_REQUEST_FAILED"),
            ({"resource": "synthetic-secret", "reason": "HTTP_DENIAL", "status": 403}, ""),
            ({"resource": [], "reason": "HTTP_DENIAL", "status": 403}, ""),
            ({"resource": "MAIN_REF", "reason": "HTTP_DENIAL", "status": True}, ""),
            ({"resource": "MAIN_REF", "reason": "HTTP_DENIAL", "status": 403, "rate_limit_remaining": False}, "_UPSTREAM_MAIN_REF_HTTP_403"),
        ]
        for upstream, expected in cases:
            with self.subTest(upstream=upstream):
                raw = json.dumps({"error": {"code": "AUTHORITY_READBACK_UNAVAILABLE", "message": "synthetic-secret", "readback": dict(upstream, private="synthetic-secret")}}).encode()
                denial = MODULE.urllib.error.HTTPError(url, 503, "unavailable", {}, io.BytesIO(raw))
                opener = mock.Mock(); opener.open.side_effect = denial
                with mock.patch.object(MODULE.urllib.request, "build_opener", return_value=opener):
                    with self.assertRaises(MODULE.ExecutorBlock) as caught:
                        MODULE._workspace_http(url, "synthetic-secret", stage="TASK_READ")
                self.assertEqual(str(caught.exception), "WORKSPACE_TASK_READ_HTTP_503_AUTHORITY_READBACK_UNAVAILABLE" + expected)
                self.assertNotIn("synthetic-secret", str(caught.exception))

    def test_quota_reset_is_sanitized_and_preserved_in_hold(self):
        for stage in ("TASK_READ", "TASK_ACCEPT", "TASK_READBACK"):
            for reset in (1900000000, True, "1900000000", -1, 10**12):
                url = MODULE.WORKSPACE_ORIGIN + "/api/v1/authority/tasks/test"
                raw = json.dumps({"error": {"code": "AUTHORITY_READBACK_UNAVAILABLE", "readback": {
                    "reason": "HTTP_DENIAL", "resource": "MAIN_REF", "status": 403,
                    "rate_limit_remaining": 0, "rate_limit_reset": reset, "private": "do-not-export"}}}).encode()
                opener = mock.Mock()
                opener.open.side_effect = MODULE.urllib.error.HTTPError(url, 503, "", {}, io.BytesIO(raw))
                with mock.patch.object(MODULE.urllib.request, "build_opener", return_value=opener):
                    with self.assertRaises(MODULE.ExecutorBlock) as caught:
                        MODULE._workspace_http(url, "opaque", stage=stage)
                if reset != 1900000000:
                    self.assertIsNone(caught.exception.readback)
                    continue
                _, failure, _, record = self.invoke([{"value": "signed.native.jwt"}, caught.exception])
                self.assertIn("RATE_LIMIT_EXHAUSTED", failure)
                self.assertEqual(record["state"], "HOLD")
                self.assertEqual(record["authority_readback"]["rate_limit_reset"], reset)
                self.assertEqual(record["retry_not_before"], reset + 5)
                self.assertNotIn("do-not-export", json.dumps(record))

    def test_workflow_completion_can_only_resume_once_after_the_reset(self):
        env = dict(self.environment, GITHUB_RUN_ATTEMPT="1", GITHUB_EVENT_NAME="workflow_run")
        hold = {"state": "HOLD", "reset": 100}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, env), \
                mock.patch.object(MODULE, "workspace_checkpoint") as read, \
                mock.patch.object(MODULE, "read_authority_main", return_value={"main_head": "a"*40}) as main, \
                mock.patch("time.time", return_value=104) as clock:
            path = pathlib.Path(tmp)
            read.return_value = None
            self.assertEqual(MODULE.workspace_plan(path), "IDLE")
            read.return_value = hold
            self.assertEqual(MODULE.workspace_plan(path), "WAIT")
            main.assert_not_called()
            self.assertFalse((path / "quota.json").exists())
            clock.return_value = 105
            read.side_effect = [hold, None]
            self.assertEqual(MODULE.workspace_plan(path), "RESUME")
            claim = json.loads((path / "quota.json").read_bytes())
            self.assertEqual((claim["state"], claim["reset"]), ("CLAIM", 100))
            read.side_effect = [hold, claim]
            self.assertEqual(MODULE.workspace_plan(path), "ALREADY_CLAIMED")
            read.side_effect = [{"state": "HOLD", "reset": 200}]
            self.assertEqual(MODULE.workspace_plan(path), "WAIT")
            read.side_effect = [{"state": "CLEAR"}]
            self.assertEqual(MODULE.workspace_plan(path), "IDLE")

    def test_push_respects_server_stop_and_head_drift_does_not_spend_retry(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, self.environment, GITHUB_RUN_ATTEMPT="1"), \
                mock.patch.object(MODULE, "workspace_checkpoint") as read, mock.patch("time.time", return_value=100):
            path = pathlib.Path(tmp)
            read.return_value = None
            self.assertEqual(MODULE.workspace_plan(path), "START")
            read.return_value = {"state": "HOLD", "reset": 101}
            self.assertEqual(MODULE.workspace_plan(path), "WAIT")
            read.return_value = {"state": "HOLD", "reset": 90}
            with mock.patch.object(MODULE, "read_authority_main", return_value={"main_head": "f"*40}):
                with self.assertRaisesRegex(MODULE.ExecutorBlock, "MAIN_CHANGED"):
                    MODULE.workspace_plan(path)
            self.assertFalse((path / "quota.json").exists())

    def test_durable_hold_requires_authenticated_workflow_and_exact_artifact(self):
        name = MODULE.WORKSPACE_CHECKPOINT
        run = {"id": 71, "path": MODULE.AMO_NATIVE_WORKFLOW, "repository": {"full_name": MODULE.AMO_REPOSITORY},
               "head_repository": {"full_name": MODULE.AMO_REPOSITORY}, "head_branch": "main",
               "run_attempt": 1, "event": "push", "head_sha": "a"*40}
        row = dict(schema=name, state="HOLD", reset=100, run_id=71, head="a"*40)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("quota.json", json.dumps(row))
        raw = archive.getvalue()
        artifact = {"name": name, "id": 46, "expired": False, "workflow_run": run,
                    "digest": "sha256:" + hashlib.sha256(raw).hexdigest(), "size_in_bytes": len(raw)}
        listing = {"total_count": 1, "artifacts": [artifact]}
        with mock.patch.object(MODULE, "_amo_get", side_effect=[listing, run, listing, raw]):
            self.assertEqual(MODULE.workspace_checkpoint(ROOT, name), row)
        with mock.patch.object(MODULE, "_amo_get", side_effect=[listing, run, listing, raw + b"x"]):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "DIGEST_MISMATCH"):
                MODULE.workspace_checkpoint(ROOT, name)
        with mock.patch.object(MODULE, "_amo_get", side_effect=[listing, dict(run, path="foreign")]):
            with self.assertRaisesRegex(MODULE.ExecutorBlock, "RUN_IDENTITY_INVALID"):
                MODULE.workspace_checkpoint(ROOT, name)

    def test_incomplete_or_foreign_reservation_cannot_spend_a_retry(self):
        claim = {"reset": 100, "state": "CLAIM", "run_id": 71, "head": "a"*40}
        for row in (None, dict(claim, run_id=72), dict(claim, reset=99), dict(claim, head="b"*40)):
            with mock.patch.object(MODULE, "workspace_checkpoint", return_value=row):
                _, failure, calls, _ = self.invoke([], GITHUB_EVENT_NAME="workflow_run", WORKSPACE_RETRY_RESET="100")
                self.assertEqual(failure, "WORKSPACE_RETRY_RESERVATION_UNVERIFIED")
                self.assertFalse(calls)
        with mock.patch.object(MODULE, "workspace_checkpoint", return_value=claim):
            result, failure, calls, _ = self.invoke([{"value": "signed.native.jwt"}, self.response, {},
                {**self.response, "workflowAcceptance": self.receipt}],
                GITHUB_EVENT_NAME="workflow_run", WORKSPACE_RETRY_RESET="100")
            self.assertIsNone(failure)
            self.assertEqual(len(calls), 4)
            self.assertFalse(result["effect_ack_done"])

    def test_reservation_precedes_retry_without_new_clock_or_job_permissions(self):
        source = EXECUTOR_WORKFLOW.read_text()
        job = source.split("  workspace-task-intake:", 1)[1].split("  owner-reminders:", 1)[0]
        self.assertIn("workflow_run", self.contract["workspace_task_intake"]["allowed_events"])
        self.assertIn("github.event.workflow_run.head_branch == 'main'", job)
        self.assertNotIn("cron:", source)
        self.assertLess(job.index("workspace-intake-plan"), job.index("quota-v1-claim-"))
        self.assertLess(job.index("quota-v1-claim-"), job.index("workspace-task-intake --output-dir"))
        self.assertIn("cancel-in-progress: false", job)

    def test_claim_diagnostics_are_boolean_and_not_authentication(self):
        claims = {"repository": MODULE.AMO_REPOSITORY, "sub": "private-value-never-exported"}
        part = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
        value = MODULE.workspace_declared_claim_diagnostics("header." + part + ".signature", self.environment)
        self.assertFalse(value["authentication_verified"])
        self.assertTrue(value["matches"]["repository"])
        self.assertFalse(value["matches"]["sub"])
        self.assertTrue(all(type(v) is bool for v in value["matches"].values()))
        self.assertNotIn("private-value-never-exported", json.dumps(value))
        for raw in ([], None, 1):
            part = base64.urlsafe_b64encode(json.dumps(raw).encode()).decode().rstrip("=")
            invalid = MODULE.workspace_declared_claim_diagnostics("h." + part + ".s", self.environment)
            self.assertEqual(invalid["state"], "DECLARED_CLAIMS_UNAVAILABLE")
            self.assertFalse(invalid["authentication_verified"])


if __name__ == "__main__":
    unittest.main()
