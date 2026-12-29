# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""The CD1 proof sources are the pinned ones and the workflow checks exactly them. No Lean runs here."""
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "docs/proofs/capability-delegation-2026-12-29"


class CapabilityDelegationProofTests(unittest.TestCase):
    def test_sources_match_their_pins_and_nothing_is_unpinned(self):
        pins = dict(reversed(line.split("  ", 1)) for line in (PROOF / "SOURCES.sha256").read_text().splitlines())
        sources = {p.relative_to(PROOF).as_posix() for p in PROOF.rglob("*.lean")}
        self.assertEqual(set(pins), sources)
        for name, digest in pins.items():
            self.assertEqual(hashlib.sha256((PROOF / name).read_bytes()).hexdigest(), digest, name)

    def test_no_proof_is_admitted_unfinished_and_no_axiom_is_declared(self):
        text = (PROOF / "CapabilityDelegation.lean").read_text()
        self.assertIsNone(re.search(r"\b(sorry|axiom|admit|unsafe|native_decide|opaque)\b", text))
        self.assertNotIn("handOver", text)      # the excluded step exists only in the false control

    def test_the_workflow_checks_this_directory_with_the_locked_lean_at_the_exact_head(self):
        workflow = (ROOT / ".github/workflows/qikvrt_capability_delegation_lean.yml").read_text()
        self.assertIn("docs/proofs/capability-delegation-2026-12-29/**", workflow)
        self.assertIn("6fe3ce97a58f44e2b3567d455b994eacec5bfe9ae7774f2a573444480ba813fe", workflow)
        self.assertIn('test "$(git rev-parse HEAD)" = "$EXPECTED"', workflow)
        self.assertIn("sh docs/proofs/capability-delegation-2026-12-29/verify.sh", workflow)
        self.assertNotIn("secrets.", workflow)

    def test_the_description_claims_a_model_and_not_the_executor(self):
        readme = (PROOF / "README.md").read_text()
        self.assertIn("EFFECT_ACK_DONE = false", readme)
        self.assertIn("beschrieben, nicht bewiesen", readme)


if __name__ == "__main__":
    unittest.main()
