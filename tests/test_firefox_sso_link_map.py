#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Owner, 30.12.2026, 04:02: the Firefox with single sign-on and QIK-VRT as an add-on lies finished in the
repository and only has to be put together. Its parts and the chain that assembles them were there; the
kernel knew none of it. What is bound here: every missing value is an obligation with a binding the kernel
can ask about, the existing chain is reused, and no credential or session reaches a cognition."""
import json
import re
import unittest
from pathlib import Path

from tools import qikvrt_megast_executor as M

B = M.backlog
ROOT = M.ROOT
CHAIN = ("FX1", "FX2", "FX3", "FX4", "FX5")
BINDINGS = {"mozilla-amo-signing-credential": ("needs_extension_signing", "FX1"),
            "oidc-registered-public-client": ("needs_registered_oidc_client", "FX3")}
ASKED = ("codex", "original-linux-user-session")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class LinkMap(unittest.TestCase):
    def setUp(self):
        self.items = {i["id"]: i for i in B.selector.load(str(ROOT / "docs/QIKVRT_BACKLOG.json"))}
        self.registry = json.loads(read("state/autonomy/EXECUTION_CAPABILITIES_V1.json"))
        self.bindings = {b["id"]: b for b in self.registry["bindings"]}

    def test_the_chain_is_an_open_obligation_of_the_kernel(self):
        for name in CHAIN:
            it = self.items[name]
            self.assertEqual((it["status"], it["authorization"], it["gate"]), ("open", "granted", "none"), name)
        self.assertEqual(self.items["FX2"]["blocked_by"], ["FX1"])
        self.assertEqual(self.items["FX4"]["blocked_by"], ["FX3"])
        self.assertEqual(self.items["FX5"]["blocked_by"], ["FX2", "FX4"])
        # an add-on that is only loaded for a session, or a sign-on that is only simulated, accepts nothing
        self.assertIn("temporaer geladenes Add-on zaehlt nicht", self.items["FX2"]["notes"])
        self.assertIn("nachgebildetem Anbieter", self.items["FX3"]["notes"])

    def test_every_missing_value_has_one_binding_and_the_kernel_can_ask_for_it(self):
        establishing = {}
        for b in self.registry["bindings"]:
            establishing.setdefault(b["establishes"], []).append(b["id"])
        for binding, (capability, obligation) in BINDINGS.items():
            self.assertEqual(establishing[capability], [binding])
            self.assertEqual(self.items[obligation]["capability"], capability)
            self.assertIn(binding, self.items[obligation]["notes"])
            holders = {h["node"]: h for h in self.bindings[binding]["holders"]}
            self.assertEqual(holders["github-actions-runner"]["state"], "NOT_HELD")
            self.assertTrue(holders["github-actions-runner"]["evidence"])
            for node in ASKED:
                self.assertEqual((holders[node]["state"], bool(holders[node].get("channel"))), ("UNQUERIED", True), (binding, node))
            self.assertTrue(self.bindings[binding]["peers_enumerated_evidence"])

    def test_the_questions_are_derived_and_published(self):
        wanted = {f"Q:{b}:{n}" for b in BINDINGS for n in ASKED}
        self.assertLessEqual(wanted, {i["id"] for i in M.all_items()})
        published = json.loads(read("state/autonomy/CAPABILITY_QUERIES_V1.json"))
        self.assertEqual(read("state/autonomy/CAPABILITY_QUERIES_V1.json"), M.queries_document())
        self.assertLessEqual({(b, n) for b in BINDINGS for n in ASKED},
                             {(q.get("binding"), q.get("peer")) for q in published["queries"]})

    def test_the_holder_the_kernel_cannot_ask_is_named_and_proves_no_exhaustion(self):
        holders = {h["node"]: h for h in self.bindings["mozilla-amo-signing-credential"]["holders"]}
        profile = holders["owner-device-browser-profile"]
        self.assertEqual((profile["state"], "channel" in profile), ("UNQUERIED", False))
        answered = [dict(h, state="NOT_HELD") if h["node"] in ASKED else h for h in holders.values()]
        state = M.binding_state(dict(self.bindings["mozilla-amo-signing-credential"], holders=answered), M.load_nodes(), {})
        self.assertEqual((state["system_wide"], state["unaskable"]), ("UNKNOWN_SYSTEM_WIDE", ["owner-device-browser-profile"]))

    def test_no_value_and_no_session_reaches_a_cognition(self):
        rule = json.loads(read("policy/QIKVRT_DIGITAL_TWIN_SSO_AUTHORITY_V1.json"))["identity"]
        self.assertEqual(rule["browser_login_automation"], "NOT_AUTHORIZED_AS_SSO_SUBSTITUTE")
        self.assertIs(rule["no_manual_password_collection"], True)
        self.assertIs(rule["no_token_in_repo_or_logs"], True)
        for binding in BINDINGS:
            text = json.dumps(self.bindings[binding], ensure_ascii=False)
            self.assertNotRegex(text, r"eyJ[A-Za-z0-9_-]{10,}|user:[0-9]+:[0-9]+|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
            self.assertTrue(set(k for h in self.bindings[binding]["holders"] for k in h) <= {"node", "state", "evidence", "channel", "comment_channel"})
        self.assertIn("no token, no subject value and no secret is reported", self.bindings["oidc-registered-public-client"]["operation"])
        self.assertIn("geht an keine Kognition", self.bindings["mozilla-amo-signing-credential"]["why"])
        self.assertIn("keine Uebernahme einer Browser- oder Connector-Sitzung", self.items["FX3"]["notes"])

    def test_the_existing_chain_is_reused_and_named_as_it_is(self):
        workflow = read(".github/workflows/qikvrt_ci.yml")
        for part in ("amo_unlisted:", "secrets.AMO_JWT_ISSUER", "secrets.AMO_JWT_SECRET", "amo_sign_unlisted", "amo_expected_head",
                     "Reused S1 + Mozilla Release - Firefox 158 XPI admission", "HOLD_PROTECTED_INPUT_DELIVERY"):
            self.assertIn(part, workflow)
        self.assertIn("distribution/extensions/qikvrt-ai-terminal@goldkelch.local.xpi", read("runtime/self-host/Dockerfile"))
        manifest = json.loads(read("browser/firefox/qikvrt-terminal/manifest.json"))
        self.assertEqual(manifest["browser_specific_settings"]["gecko"]["id"], "qikvrt-ai-terminal@goldkelch.local")
        self.assertIn(f"Version {manifest['version']}", self.items["FX1"]["notes"])
        # the first use the Owner named needs a host the Standard add-on is not admitted to
        self.assertFalse(any("chatgpt.site" in host for host in manifest["host_permissions"]))
        self.assertIn("eigene Freigabe fuer diesen Host", self.items["FX5"]["notes"])

    def test_the_virtual_mega_st_carries_what_needs_no_sign_on_and_the_rehearsal_claims_no_more_than_it_saw(self):
        """Owner, 30.12.2026, 04:43: the virtual Mega ST maps the server side as well as the browser and is usable."""
        folder = ROOT / "evidence/megast-firefox-addon/2026-12-30"
        record = json.loads((folder / "REHEARSAL.json").read_text(encoding="utf-8"))
        import hashlib
        self.assertEqual(record["procedure"]["sha256"], hashlib.sha256((folder / record["procedure"]["file"]).read_bytes()).hexdigest())
        self.assertTrue(record["subject"]["image"].endswith("/" + M.IMAGE_PATH.split("/", 1)[1]) or record["subject"]["image"] == M.IMAGE)
        addon = record["result"]["addon"]
        self.assertEqual((addon["active"], addon["temporary"], addon["signed_state"], addon["version"]), (True, True, 0, "1.2.0"))
        self.assertEqual(record["result"]["prepare"]["commit_disabled"], True)            # without a network it held
        self.assertEqual((record["external_effect"], record["effect_ack_done"], record["predecessor_evidence_transfer"]), ("NONE", False, False))
        self.assertTrue(any("Prepare, DONE and Commit" in line for line in record["not_established"]))
        self.assertTrue(any("this was a session, not the workflow" in line for line in record["not_established"]))
        limits = record["container_limits"]
        self.assertLessEqual({"--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges", "--pids-limit=256"}, set(limits["as_the_executor"]))
        self.assertLessEqual(set(limits["as_the_executor"]) - {"--env=HOME=/tmp"}, set(M.container_command("x" * 12, ROOT, ROOT)))
        it = self.items["FX0"]
        self.assertEqual((it["status"], it["capability"], it["blocked_by"]), ("open", "needs_megast", []))
        self.assertEqual((it["runner_handler"], it["authorization"], it["gate"]), ("firefox_addon_loopback_rehearsal", "granted", "none"))
        for word in ("temporaer", "kein signiertes Add-on", "keine Anmeldung", "external_effects NONE"):
            self.assertIn(word, it["notes"])
        self.assertNotIn("FX0", self.items["FX2"]["blocked_by"] + self.items["FX4"]["blocked_by"])      # it replaces neither
        self.assertIn("FX0", self.items["FX5"]["notes"])
        text = read("docs/QIKVRT_FIREFOX_SSO_LINK_MAP_V1.md")
        for line in ("Er ersetzt die Signatur nicht.", "Er ersetzt die Anmeldung nicht.", "`FX0`"):
            self.assertIn(line, text)

    def test_the_overview_names_every_link_and_accepts_nothing(self):
        text = read("docs/QIKVRT_FIREFOX_SSO_LINK_MAP_V1.md")
        for name in CHAIN + tuple(BINDINGS) + ("linux-host-mtls",):
            self.assertIn(f"`{name}`", text)
        self.assertRegex(text, r"Lauf [0-9]{8,}")
        self.assertIn("Diese Aufstellung nimmt nichts ab", text)
        self.assertNotRegex(text, re.compile(r"EFFECT_ACK_DONE|\bPASS\b"))
        self.assertTrue(Path(ROOT / "docs/terminal/FIREFOX_EFFECT_ACK_TERMINAL_PROXY_V1.md").is_file())


if __name__ == "__main__":
    unittest.main()
