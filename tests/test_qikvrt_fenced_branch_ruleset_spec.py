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

    def test_same_account_sessions_cannot_bypass(self):
        # only GitHub Actions (the fenced workflow) bypasses always; the Owner role, under which
        # every session pushes, bypasses only by merging a pull request
        bypass = {(b["actor_type"], b["actor_id"]): b["bypass_mode"] for b in RULESET["bypass_actors"]}
        self.assertEqual(bypass, {("Integration", 15368): "always", ("RepositoryRole", 5): "pull_request"})

    def test_the_gap_and_its_carrier_are_recorded(self):
        self.assertIn("SPEC_NOT_LIVE", SPEC["live_readback_20261226T0055Z"]["finding"])
        self.assertEqual(SPEC["apply"]["state"], "PENDING")


if __name__ == "__main__":
    unittest.main()
