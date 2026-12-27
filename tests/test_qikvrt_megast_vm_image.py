# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""The virtual Mega ST machine image keeps the Transputer's own guarantees (Issue #765, 27.12.2026)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "deploy/vm/build-megast-image.sh").read_text(encoding="utf-8")
EVIDENCE = json.loads((ROOT / "evidence/vm/megast_image_e59d200b9481.json").read_text(encoding="utf-8"))


class MegaStImage(unittest.TestCase):
    def test_the_image_binds_the_exact_repository_subject(self):
        self.assertIn('[ "$(git -C "$ROOTFS/opt/qikvrt" rev-parse \'HEAD^{tree}\')" = "$TREE" ]', SCRIPT)

    def test_each_boot_owns_its_journal_and_never_reuses_a_sealed_one(self):
        self.assertIn("--state-dir /var/lib/qikvrt/boots/%b", SCRIPT)
        self.assertNotIn("--state-dir /var/lib/qikvrt/state ", SCRIPT)

    def test_no_password_and_no_open_port(self):
        self.assertIn("passwd -l root", SCRIPT)
        self.assertIn("serve --host 127.0.0.1", SCRIPT)
        self.assertNotIn("openssh-server", SCRIPT)

    def test_evidence_records_two_passing_boots_and_what_is_not_proven(self):
        q = EVIDENCE["qualification"]
        for boot in ("boot_1", "boot_2"):
            self.assertTrue(any(line.startswith("QIKVRT_READINESS=PASS head=e59d200b") for line in q[boot]))
        vbox = EVIDENCE["virtualbox_qualification"]
        self.assertTrue(vbox["virtualbox"].startswith("7."))
        self.assertEqual(sum(line.startswith("QIKVRT_READINESS=PASS") for line in vbox["readiness"]), 2)
        self.assertIs(EVIDENCE["done"], False)

    def test_virtualbox_itself_boots_the_image_twice(self):
        # Owner 27.12.2026 18:16: QEMU alone is not the test; the OVA is imported into VirtualBox
        flow = (ROOT / ".github/workflows/qikvrt_megast_vm_image.yml").read_text(encoding="utf-8")
        self.assertIn("deploy/vm/virtualbox-boot-test.sh", flow)
        test = (ROOT / "deploy/vm/virtualbox-boot-test.sh").read_text(encoding="utf-8")
        self.assertIn('VBoxManage import "$OVA"', test)
        self.assertIn("grep -c '^QIKVRT_READINESS=PASS' \"$OUT/readiness.txt\")\" -eq 2", test)


if __name__ == "__main__":
    unittest.main()
