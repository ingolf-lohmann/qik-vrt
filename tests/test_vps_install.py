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

    def test_the_executor_waits_for_exactly_this_package_on_the_domain(self):
        item = next(i for i in json.loads((ROOT / "docs/QIKVRT_BACKLOG.json").read_text())["items"] if i["id"] == "V1")
        self.assertEqual(item["runner_args"]["manifest_sha256"], self.value("MANIFEST_SHA256"))
        self.assertEqual(item["runner_args"]["source_head"], self.value("SOURCE_HEAD"))
        self.assertIn('"$DOMAIN, www.$DOMAIN {"'.strip('"'), self.text)

    def test_shell_syntax(self):
        subprocess.run(["sh", "-n", str(SCRIPT)], check=True)

    def test_public_surface_is_read_only_and_only_the_edge_has_ports(self):
        self.assertIn("respond @write 405", self.text)
        self.assertEqual(re.findall(r"-p (\S+)", self.text), ['"$HTTP_PORT:80"', '"$HTTPS_PORT:443"'])
        for forbidden in ("--privileged", "docker.sock", "2376", "6080", "--network host"):
            self.assertNotIn(forbidden, self.text)
        self.assertEqual(self.text.count("--cap-drop ALL"), 2)

    def test_the_only_public_write_is_the_signed_executor_dispatch(self):
        # P2, owner authorization 26.12.2026 05:27: exactly one write route, POST only; every other write stays 405.
        route = "/api/mesh-work/executor-dispatch"
        for name, text in (("vps-install.sh", self.text),
                           ("Caddyfile", (ROOT / "deploy/universal-terminal/Caddyfile").read_text(encoding="utf-8"))):
            edge = text[text.index("{$QIKVRT_PUBLIC_HOST}") if "{$QIKVRT_PUBLIC_HOST}" in text else 0:]
            self.assertIn("\t@write {\n\t\tnot method GET HEAD\n\t\tnot path " + route + "\n\t}\n\trespond @write 405", edge, name)
            self.assertIn("\t@dispatch_method {\n\t\tpath " + route + "\n\t\tnot method POST\n\t}\n\trespond @dispatch_method 405", edge, name)
            self.assertEqual(edge.count("not path "), 1, name)          # no second exception
            self.assertLess(edge.index("respond @dispatch_method 405"), edge.index("reverse_proxy"), name)
            self.assertNotIn("/api/mesh-work/batch", edge, name)

    def test_the_dispatch_token_is_passed_as_a_file_never_as_a_value(self):
        text = (ROOT / "docs/monitor/self-host.mjs").read_text(encoding="utf-8")
        self.assertIn("env.QIKVRT_EXECUTOR_DISPATCH_TOKEN_FILE=config.executor_dispatch_token_file", text)
        self.assertNotIn("QIKVRT_EXECUTOR_DISPATCH_TOKEN=", text)

    def test_a_server_restart_keeps_the_old_journal_and_starts_a_new_one(self):
        import os
        import tempfile
        from unittest import mock
        source = self.text.split("start.py\" <<'EOF'\n", 1)[1].split("\nEOF\n", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            source = source.replace("/var/lib/qikvrt", directory)
            base = pathlib.Path(directory)

            def start():
                with mock.patch("os.execv") as run, mock.patch("builtins.print"):
                    exec(compile(source, "start.py", "exec"), {})
                self.assertTrue(run.called)
            start()
            (base / "node/journal").write_text("first")
            start()                                                        # same system start: same journal
            self.assertEqual((base / "node/journal").read_text(), "first")
            (base / "started-on").write_text("another boot")
            start()
            self.assertFalse((base / "node/journal").exists())
            self.assertEqual([p.read_text() for p in (base / "archive").glob("*/journal")], ["first"])
            self.assertEqual(os.stat(base / "node").st_mode & 0o777, 0o700)

    def test_the_older_stack_keeps_its_passwordless_browser_private(self):
        edge = (ROOT / "deploy/universal-terminal/Caddyfile").read_text(encoding="utf-8")
        self.assertIn("respond @operator 403", edge)
        self.assertLess(edge.index("respond @operator 403"), edge.index("reverse_proxy"))


if __name__ == "__main__":
    unittest.main()
