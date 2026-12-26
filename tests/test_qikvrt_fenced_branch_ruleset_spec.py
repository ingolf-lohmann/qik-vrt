# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""The declared ruleset that makes the fenced request the only update path (Owner 26.12.2026)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "state/autonomy/FENCED_BRANCH_RULESET_V1.json").read_text(encoding="utf-8"))
RULESET = SPEC["ruleset"]


class FencedBranchRulesetSpec(unittest.TestCase):
    def test_every_existing_branch_except_main_and_requests_is_covered(self):
        ref = RULESET["conditions"]["ref_name"]
        self.assertEqual(ref["include"], ["~ALL"])
        self.assertEqual(sorted(ref["exclude"]), ["refs/heads/main", "refs/heads/qikvrt-request/**"])
        self.assertEqual(RULESET["enforcement"], "active")

    def test_direct_update_deletion_and_force_push_are_rejected(self):
        types = {r["type"]: r for r in RULESET["rules"]}
        self.assertEqual(set(types), {"update", "deletion", "non_fast_forward"})
        self.assertFalse(types["update"]["parameters"]["update_allows_fetch_and_merge"])

    def test_neither_sessions_nor_arbitrary_workflows_bypass(self):
        # Owner 26.12.2026 01:55: no blanket GitHub Actions bypass (integration 15368 = every
        # GITHUB_TOKEN); only the dedicated writer App, and the Owner role only by PR merge
        bypass = {(b["actor_type"], str(b["actor_id"])): b["bypass_mode"] for b in RULESET["bypass_actors"]}
        self.assertNotIn(("Integration", "15368"), bypass)
        self.assertEqual(bypass.get(("RepositoryRole", "5")), "pull_request")
        apps = [k for k in bypass if k[0] == "Integration"]
        self.assertEqual(len(apps), 1)
        self.assertEqual(bypass[apps[0]], "always")

    def test_only_the_fenced_workflow_can_reach_the_writer_identity(self):
        users = sorted(p.name for p in (ROOT / ".github/workflows").glob("*.yml")
                       if any(s in p.read_text(encoding="utf-8") for s in SPEC["writer_identity"]["secrets"]))
        self.assertIn(users, ([], ["qikvrt_fenced_branch_request.yml"]))

    def test_the_gap_and_its_carrier_are_recorded(self):
        self.assertIn("SPEC_NOT_LIVE", SPEC["live_readback_20261226T0055Z"]["finding"])
        self.assertEqual(SPEC["apply"]["state"], "PENDING")
        self.assertEqual(len(SPEC["live_acceptance_required"]), 6)


if __name__ == "__main__":
    unittest.main()
