# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The specifications of EAP and EMP as persisted: exact bytes, well-formed sources, a manifest that holds."""
import hashlib
import json
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "release/eap-emp-specification-2026-12-28"
EAP = EMP = ROOT / "external/ietf"
# SHA-256 of the IETF archive copies of revision -03, read on 2026-12-28 (.txt also on 2026-08-02 and 2026-10-15).
# The archive's .html is not byte-stable and therefore no part of the record.
IETF = {"draft-lohmann-qikvrt-effect-ack-03.txt": "999ab5f255804de1f41fb7074f29032ab4a2203df2156ae609fb6cefd16f41b0",
        "draft-lohmann-qikvrt-effect-ack-03.xml": "fc9da2859b1d6fc685c4bb796274b06fe87879ae761003b8a78a4bba5e7d720b"}


class Specifications(unittest.TestCase):
    def test_the_eap_files_are_the_bytes_of_the_ietf_archive(self):
        for name, digest in IETF.items():
            self.assertEqual(hashlib.sha256((EAP / name).read_bytes()).hexdigest(), digest, name)
        earlier = json.loads((ROOT / "docs/publications/2026-07-31-survival-anschlussfaehigsten/maximality-2026-10-15/IETF_ALL_REVISIONS_READBACK.json").read_text())
        self.assertEqual(next(r["sha256"] for r in earlier if r["name"].endswith("effect-ack-03")), IETF["draft-lohmann-qikvrt-effect-ack-03.txt"])

    def test_the_emp_source_is_a_draft_of_the_same_form_and_says_what_it_is_not(self):
        root = ET.parse(EMP / "draft-lohmann-qikvrt-effect-management-00.xml").getroot()
        eap = ET.parse(EAP / "draft-lohmann-qikvrt-effect-ack-03.xml").getroot()
        self.assertEqual(root.get("docName"), "draft-lohmann-qikvrt-effect-management-00")
        for attribute in ("version", "ipr", "category", "submissionType"):
            self.assertEqual(root.get(attribute), eap.get(attribute), attribute)
        self.assertEqual(root.find("front/author").get("fullname"), eap.find("front/author").get("fullname"))
        text = (EMP / "draft-lohmann-qikvrt-effect-management-00.txt").read_text()
        self.assertIn("has not been submitted to the IETF Datatracker", " ".join(text.split()))
        for number in range(1, 11):
            self.assertIn(f"EMP-{number}:", text)
        for violation in ("EPOCH_NOT_SUCCESSIVE", "DONE_WITHOUT_VALID_EAP", "EXECUTED_AFTER_FULFILMENT", "FULFILLED_TWICE", "FULFILMENT_WITHDRAWN"):
            self.assertIn(violation, text)

    def test_the_specification_names_only_what_the_implementation_has(self):
        text = (EMP / "draft-lohmann-qikvrt-effect-management-00.txt").read_text()
        ledger = (ROOT / "tools/qikvrt_megast_effect_management.py").read_text()
        for violation in ("EPOCH_NOT_SUCCESSIVE", "EPOCH_WENT_BACK", "DONE_WITHOUT_VALID_EAP", "EXECUTED_AFTER_FULFILMENT",
                          "FULFILLED_TWICE", "FULFILMENT_WITHDRAWN", "INVALID_COMPLETION_DISCOVERY"):
            self.assertIn(violation, text)
            self.assertIn(f'"{violation}"', ledger)
        for path in ("tools/qikvrt_megast_executor.py", "tools/qikvrt_megast_effect_management.py", "src/qikvrt_effect_ack.py",
                     "docs/QIKVRT_BACKLOG.json", "tests/test_causal_blocker_isolation.py", "tests/test_event_driven_continuation.py"):
            self.assertIn(path.split("/")[-1], text.replace("\n", "").replace("   ", ""))
            self.assertTrue((ROOT / path).is_file(), path)

    def test_the_manifest_holds_in_the_repository_and_as_a_flat_download(self):
        done = subprocess.run([sys.executable, "-I", str(RELEASE / "verify_package.py")], capture_output=True, text=True)
        self.assertEqual((done.returncode, json.loads(done.stdout)["problems"]), (0, []), done.stdout)
        manifest = json.loads((RELEASE / "SPECIFICATION_MANIFEST.json").read_text())
        names = [f["name"] for f in manifest["files"]]
        self.assertEqual(len(names), len(set(names)))      # Zenodo stores a flat file set
        self.assertFalse([n for n in names if n.endswith(".html")])
        candidate = json.loads((EMP / "draft-lohmann-qikvrt-effect-management-00.CANDIDATE.json").read_text())
        self.assertEqual((candidate["submitted"], candidate["state"]), (False, "CANDIDATE_NOT_SUBMITTED"))
        for kind, artifact in candidate["artifacts"].items():
            self.assertEqual(hashlib.sha256((EMP / artifact["filename"]).read_bytes()).hexdigest(), artifact["sha256"], kind)
        for name, digest in IETF.items():
            self.assertEqual(next(f["sha256"] for f in manifest["files"] if f["name"] == name), digest)

    def test_every_statement_is_classified_and_the_open_ones_are_open(self):
        matrix = json.loads((RELEASE / "CLAIM_MATRIX.json").read_text())
        self.assertEqual(matrix["claim_count"], len(matrix["claims"]))
        known = json.dumps([json.loads((RELEASE / f).read_text()) for f in ("EVIDENCE_READBACK.json", "SOURCE_EVIDENCE_BINDINGS.json")])
        for claim in matrix["claims"]:
            self.assertIn(claim["classification"], {"SOURCE_BOUND", "NORMATIVE", "EMPIRICALLY_EVIDENCED", "OPEN"})
            self.assertNotEqual(claim["classification"], "FORMAL_PROVED")     # nothing here is a proved theorem
            for source in claim["sources"]:
                self.assertIn(f'"{source}"', known, claim["claim_id"])
        self.assertTrue(any(c["classification"] == "OPEN" for c in matrix["claims"]))


if __name__ == "__main__":
    unittest.main()
