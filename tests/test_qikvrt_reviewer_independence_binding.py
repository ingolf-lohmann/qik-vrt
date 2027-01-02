# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic), Mirror node.
"""Anchor reviewer independence so no participant can violate it — regardless of
account, gender or nature (male, female, neuter; human, bot, generating instance).

The decision is identity-agnostic: it turns only on the relation reviewer != author,
distinct non-bot identity, APPROVED bound to the exact head, and the generating
instance never producing the judgement. This test locks the decision functions and
the mandated configuration so any weakening fails CI."""
import importlib.util
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("qikvrt_reviewer_mediation", ROOT / "tools/qikvrt_reviewer_mediation.py")
assert SPEC and SPEC.loader
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)

PRINCIPLE = ROOT / "policy/QIKVRT_REVIEWER_INDEPENDENCE_PRINCIPLE_V1.json"
BINDING = ROOT / "policy/QIKVRT_REVIEWER_INDEPENDENCE_UNIVERSAL_BINDING_V1.json"

# Participants across every class. Names carry grammatical gender on purpose, to
# show the rule decides by relation, not by who the participant is.
MALE, FEMALE, NEUTER = "der-autor", "die-pruefende", "das-system"
CHANGE = {"pull_request": 1, "head_sha": "a" * 40, "tree_sha": "b" * 40, "author_login": MALE}


def _review(login, state="APPROVED", bot=False, head="a" * 40):
    return {"user": {"login": login, "type": "Bot" if bot else "User"}, "state": state, "commit_id": head}


class IndependenceBindsEveryParticipant(unittest.TestCase):
    def test_author_is_never_independent_of_its_own_change_any_gender(self):
        for author in (MALE, FEMALE, NEUTER):
            ch = dict(CHANGE, author_login=author)
            self.assertFalse(M.independent(author, ch), author)
            self.assertFalse(M._authenticated_approval(_review(author), [author, "die-andere"], ch), author)

    def test_a_distinct_non_author_is_independent_regardless_of_gender(self):
        for reviewer in (FEMALE, NEUTER, "eine-dritte"):
            self.assertTrue(M.independent(reviewer, CHANGE), reviewer)

    def test_a_bot_is_never_independent_and_never_approves(self):
        self.assertFalse(M.independent("review-bot[bot]", CHANGE))
        self.assertFalse(M._authenticated_approval(_review("review-bot[bot]", bot=True), ["review-bot[bot]"], CHANGE))
        self.assertFalse(M._authenticated_approval(_review("x[bot]"), ["x[bot]"], CHANGE))

    def test_only_an_authorised_independent_approved_at_head_counts(self):
        cand = [FEMALE]
        self.assertTrue(M._authenticated_approval(_review(FEMALE), cand, CHANGE))
        self.assertFalse(M._authenticated_approval(_review(FEMALE, state="COMMENTED"), cand, CHANGE))  # COMMENTED never counts
        self.assertFalse(M._authenticated_approval(_review(FEMALE, head="c" * 40), cand, CHANGE))       # wrong head
        self.assertFalse(M._authenticated_approval(_review("nicht-autorisiert"), cand, CHANGE))          # not authorised


class MandateCannotBeWeakened(unittest.TestCase):
    def test_binding_is_present_and_universal(self):
        b = json.loads(BINDING.read_text(encoding="utf-8"))
        self.assertEqual(b["schema"], "qikvrt_reviewer_independence_universal_binding_v1")
        self.assertIs(b["universality"]["identity_agnostic"], True)
        self.assertEqual(b["binds"], "policy/QIKVRT_REVIEWER_INDEPENDENCE_PRINCIPLE_V1.json")

    def test_principal_review_substitute_stays_removed(self):
        p = json.loads(PRINCIPLE.read_text(encoding="utf-8"))
        cfg = p["mandated_configuration"]
        self.assertIn("REMOVED_AS_REVIEW_SUBSTITUTE", cfg["principal_review"])
        self.assertIs(cfg["executor.may_submit_native_approve"], False)
        self.assertIs(cfg["self_approval_allowed"], False)
        self.assertIs(cfg["independent_native_code_owner_review_required"], True)


if __name__ == "__main__":
    unittest.main()
