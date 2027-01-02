# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""FX0: the add-on reaches the loopback bridge, and the handler claims no more than the bridge itself shows."""
from __future__ import annotations

import io
import json
import os
import pathlib
import re
import sys
import unittest
import zipfile
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import qikvrt_backlog_executor as backlog  # noqa: E402
from tools import qikvrt_firefox_addon_rehearsal as R  # noqa: E402
from tools import qikvrt_megast_executor as megast  # noqa: E402

HANDLER = "firefox_addon_loopback_rehearsal"


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


class TheBreakOfThe30thOfDecemberStaysClosed(unittest.TestCase):
    """Measured on 01.01.2027 in the image, Firefox 162.0.2: a host permission with a port grants nothing."""

    def test_no_host_permission_carries_a_port_and_loopback_is_granted(self):
        manifest = json.loads(read(R.SOURCE + "/manifest.json"))
        self.assertFalse([h for h in manifest["host_permissions"] if re.search(r":[0-9]+/", h)])
        self.assertLessEqual({"http://127.0.0.1/*", "http://localhost/*"}, set(manifest["host_permissions"]))
        self.assertFalse(manifest.get("optional_host_permissions"))

    def test_the_port_stays_bound_where_firefox_honours_it(self):
        background = read(R.SOURCE + "/background.js")
        allowed = re.search(r"ALLOWED_BACKENDS\s*=\s*new Set\(\[([^\]]*)\]\)", background)
        self.assertIsNotNone(allowed)
        self.assertEqual(sorted(re.findall(r'"([^"]+)"', allowed.group(1))),
                         ["http://127.0.0.1:8771", "http://localhost:8771"])
        self.assertEqual((R.HOST, R.PORT), ("127.0.0.1", 8771))

    def test_the_version_differs_from_the_copy_in_the_image_that_cannot_reach_the_bridge(self):
        version = tuple(int(part) for part in json.loads(read(R.SOURCE + "/manifest.json"))["version"].split("."))
        self.assertGreater(version, (1, 2, 0))


class TheHandlerIsBoundAndClaimsNoMore(unittest.TestCase):
    def test_it_is_an_admitted_read_only_handler_of_the_core_and_fx0_names_it(self):
        self.assertIn(HANDLER, backlog.HANDLERS)
        items = {it["id"]: it for it in megast.all_items(ROOT)}
        fx0 = items["FX0"]
        self.assertEqual(fx0["runner_handler"], HANDLER)
        self.assertTrue(backlog.runner_executable(fx0))
        self.assertNotIn(HANDLER, megast.EFFECT_HANDLERS)       # it changes nothing outside itself
        self.assertNotIn(HANDLER, megast.MACHINE_BOUND)         # the claim can look itself, with its own Firefox

    def test_the_package_is_the_seven_standard_files_and_deterministic(self):
        records = R.source_records(ROOT)
        self.assertEqual(tuple(records), R.FILES)
        first, second = R.package(records), R.package(records)
        self.assertEqual(first, second)
        with zipfile.ZipFile(io.BytesIO(first)) as archive:
            self.assertEqual(tuple(archive.namelist()), R.FILES)
            self.assertEqual(archive.read("manifest.json"), records["manifest.json"])
        changed = dict(records, **{"manifest.json": records["manifest.json"] + b" "})
        self.assertNotEqual(R.source_sha256(records), R.source_sha256(changed))

    def test_without_a_firefox_it_is_an_attempt_and_starts_nothing(self):
        with mock.patch.object(R, "firefox_binary", return_value=None), \
                mock.patch.object(R.subprocess, "Popen", side_effect=AssertionError("nothing may start")):
            result = backlog.HANDLERS[HANDLER]({}, {"root": ROOT})
        self.assertEqual((result["state"], result["cause"]), ("ATTEMPTED", "FIREFOX_NOT_PRESENT"))
        self.assertNotIn("commit", result["findings"])

    def test_no_value_of_the_surrounding_job_reaches_bridge_or_browser(self):
        seen = []

        def refuse(command, **options):
            seen.append(options.get("env"))
            raise OSError("stop after the first start")
        secrets = {"GH_TOKEN": "x", "GITHUB_TOKEN": "x", "ZENODO_ACCESS_TOKEN": "x", "AMO_JWT_SECRET": "x"}
        with mock.patch.dict(os.environ, secrets), mock.patch.object(R, "firefox_binary", return_value="/bin/true"), \
                mock.patch.object(R.subprocess, "Popen", side_effect=refuse):
            with self.assertRaises(OSError):
                R.rehearse(ROOT)
        self.assertEqual(len(seen), 1)
        self.assertFalse(set(seen[0]) & set(secrets))
        self.assertFalse([name for name in seen[0] if re.search(r"TOKEN|SECRET|KEY|PASSWORD", name)])

    def test_done_needs_the_bridge_itself_and_exactly_one_local_input(self):
        source = read("tools/qikvrt_firefox_addon_rehearsal.py")
        done = source.index('"state": "DONE"')
        decided = source.rindex("accepted = (", 0, done)
        for condition in ('after.get("events") == 1', 'after.get("external_effects") == "NONE"',
                          'last.get("kind") == "TERMINAL_INPUT_ACCEPTED"', 'last.get("external_effect") == "NONE"',
                          'last.get("text") == TEXT'):
            self.assertIn(condition, source[decided:done])
        self.assertEqual(source.count('"state": "DONE"'), 1)
        self.assertNotIn("EFFECT_ACK_DONE", source)             # the page's wording is quoted in findings, never claimed

    def test_the_verifier_compares_what_does_not_depend_on_the_browser_build(self):
        receipt = {"state": "DONE", "cause": "ADDON_LOOPBACK_TERMINAL_INPUT_READ_BACK",
                   "findings": {"addon": R.ADDON, "addon_version": "1.2.1", "addon_source_sha256": "a" * 64,
                                "prepare": "PREPARED_DONE", "commit": "TERMINAL_INPUT_ACCEPTED", "events": 1,
                                "event_kind": "TERMINAL_INPUT_ACCEPTED", "external_effects": "NONE",
                                "firefox": "Mozilla Firefox 162.0.2"}}
        item = {"runner_handler": HANDLER}
        other_build = {**receipt, "findings": {**receipt["findings"], "firefox": "Mozilla Firefox 170.0"}}
        with mock.patch.dict(backlog.HANDLERS, {HANDLER: lambda item, ctx: other_build}):
            self.assertTrue(backlog.reobserve(item, receipt, {})["same"])
        for key in R.COMPARED:
            differing = {**receipt, "findings": {**receipt["findings"], key: "other"}}
            with self.subTest(key=key), mock.patch.dict(backlog.HANDLERS, {HANDLER: lambda item, ctx, d=differing: d}):
                self.assertFalse(backlog.reobserve(item, receipt, {})["same"])
        held = {"state": "ATTEMPTED", "cause": "PREPARE_NOT_REACHED", "findings": receipt["findings"]}
        with mock.patch.dict(backlog.HANDLERS, {HANDLER: lambda item, ctx: held}):
            self.assertFalse(backlog.reobserve(item, receipt, {})["same"])


class WhereAFirefoxIsPresent(unittest.TestCase):
    """The real browser. By default this reports and decides nothing, so a runner without a usable Firefox
    never turns the pipeline red; QIKVRT_FX0_REQUIRE=1 makes it decide (used inside the image)."""

    def test_the_real_add_on_against_the_real_bridge(self):
        if R.firefox_binary() is None:
            self.skipTest("no Firefox on this machine")
        result = R.rehearse(ROOT)
        print("FX0_REAL_BROWSER " + json.dumps({"state": result["state"], "cause": result["cause"],
                                                "findings": result["findings"]}, sort_keys=True), file=sys.stderr)
        self.assertIn(result["state"], ("DONE", "ATTEMPTED"))
        self.assertLess(len(json.dumps(result["findings"])), megast.FINDINGS_LIMIT)
        if os.environ.get("QIKVRT_FX0_REQUIRE") == "1":
            self.assertEqual((result["state"], result["cause"]), ("DONE", "ADDON_LOOPBACK_TERMINAL_INPUT_READ_BACK"))


if __name__ == "__main__":
    unittest.main()
