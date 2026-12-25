# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The VPS installer serves exactly the recorded package and exposes nothing but reading."""
import hashlib
import json
import pathlib
import re
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "runtime/self-host/vps-install.sh"


class VpsInstallTests(unittest.TestCase):
    def setUp(self):
        self.text = SCRIPT.read_text(encoding="utf-8")

    def value(self, name):
        return re.search(rf"^{name}=(\S+)$", self.text, re.M)[1]

    def test_pins_are_the_recorded_successor(self):
        raw = (ROOT / "evidence/s1-successor/MANIFEST.f9ce85ab.json").read_bytes()
        self.assertEqual(self.value("MANIFEST_SHA256"), hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.value("SOURCE_HEAD"), json.loads(raw)["source_head"])
        self.assertRegex(self.value("MANIFEST_COMMIT"), r"^[0-9a-f]{40}$")
        for image in ("NODE_IMAGE", "PYTHON_IMAGE", "EDGE_IMAGE"):
            self.assertRegex(self.value(image), r"@sha256:[0-9a-f]{64}$")

    def test_shell_syntax(self):
        subprocess.run(["sh", "-n", str(SCRIPT)], check=True)

    def test_public_surface_is_read_only_and_only_the_edge_has_ports(self):
        self.assertIn("respond @write 405", self.text)
        self.assertEqual(re.findall(r"-p (\S+)", self.text), ['"$HTTP_PORT:80"', '"$HTTPS_PORT:443"'])
        for forbidden in ("--privileged", "docker.sock", "2376", "6080", "--network host"):
            self.assertNotIn(forbidden, self.text)
        self.assertEqual(self.text.count("--cap-drop ALL"), 2)

    def test_the_older_stack_keeps_its_passwordless_browser_private(self):
        edge = (ROOT / "deploy/universal-terminal/Caddyfile").read_text(encoding="utf-8")
        self.assertIn("respond @operator 403", edge)
        self.assertLess(edge.index("respond @operator 403"), edge.index("reverse_proxy"))


if __name__ == "__main__":
    unittest.main()
