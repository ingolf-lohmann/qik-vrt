# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Local qualification of the EU AI Act conformance monitor + dossier generator.
Offline: python3 -B -m unittest tests.test_qikvrt_eu_ai_act_monitor
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.qikvrt_eu_ai_act_monitor import (  # noqa: E402
    adaptation_obligation, detect_change, handle_regulation_monitor, pin_digests,
    render_dossier, unreachable_sources,
)

FRAMEWORK = json.loads((ROOT / "policy/QIKVRT_EU_AI_ACT_CONTINUOUS_CONFORMANCE_V1.json").read_text())
SOURCES = FRAMEWORK["regulation_baseline"]["sources"]


def fetch_const(mapping):
    return lambda url: mapping.get(url, b"")


class PinAndDetect(unittest.TestCase):
    def test_pin_is_deterministic_and_per_source(self):
        urls = {s["authoritative"]: f"body-{s['id']}".encode() for s in SOURCES}
        p1 = pin_digests(SOURCES, fetch_const(urls))
        p2 = pin_digests(SOURCES, fetch_const(urls))
        self.assertEqual(p1, p2)
        self.assertEqual(len({v for v in p1.values()}), len(SOURCES))  # distinct bodies -> distinct pins

    def test_unfetchable_source_is_empty_not_skipped(self):
        p = pin_digests(SOURCES, lambda url: b"")
        self.assertEqual(set(p), {s["id"] for s in SOURCES})
        self.assertEqual(unreachable_sources(p), sorted(s["id"] for s in SOURCES))

    def test_detect_change_reports_only_real_rule_changes(self):
        prev = {"REG_2024_1689": "a", "REG_2026_1744": "b"}
        now = {"REG_2024_1689": "a", "REG_2026_1744": "c"}
        self.assertEqual(detect_change(prev, now), ["REG_2026_1744"])

    def test_empty_current_is_not_a_change(self):
        prev = {"REG_2024_1689": "a"}
        now = {"REG_2024_1689": ""}
        self.assertEqual(detect_change(prev, now), [])


class AdaptationObligation(unittest.TestCase):
    def test_obligation_carries_from_to_and_resumption(self):
        o = adaptation_obligation(["REG_2026_1744"], "2026-12-28",
                                  previous={"REG_2026_1744": "old"}, current={"REG_2026_1744": "new"})
        self.assertEqual(o["changed_sources"], ["REG_2026_1744"])
        self.assertEqual(o["from_digests"], {"REG_2026_1744": "old"})
        self.assertEqual(o["to_digests"], {"REG_2026_1744": "new"})
        self.assertTrue(o["resumption_event"])
        self.assertEqual(len(o["obligation_sha256"]), 64)


class Dossier(unittest.TestCase):
    def test_render_is_reproducible_byte_identical(self):
        urls = {s["authoritative"]: f"body-{s['id']}".encode() for s in SOURCES}
        pinned = pin_digests(SOURCES, fetch_const(urls))
        self.assertEqual(render_dossier(FRAMEWORK, pinned), render_dossier(FRAMEWORK, pinned))

    def test_dossier_is_traceable_and_non_claiming(self):
        doc = render_dossier(FRAMEWORK, {})
        self.assertIn("Not** a conformance determination", doc)
        self.assertIn("Regulation (EU) 2024/1689", doc)
        self.assertIn("Regulation (EU) 2026/1744", doc)
        self.assertIn("CC-8", doc)                      # independent assessment criterion present
        self.assertIn("UNPINNED", doc)                  # empty pins shown honestly


class MonitorHandler(unittest.TestCase):
    def _item(self, previous):
        return {"id": "CONF:monitor", "runner_handler": "regulation_monitor",
                "runner_args": {"sources": SOURCES, "pinned_baseline": previous}}

    def test_no_access_keeps_obligation_open(self):
        r = handle_regulation_monitor(self._item({}), {})
        self.assertEqual(r["state"], "ATTEMPTED")
        self.assertEqual(r["cause"], "REGULATION_SOURCE_ACCESS_UNAVAILABLE")

    def test_unchanged_baseline_is_done(self):
        urls = {s["authoritative"]: f"body-{s['id']}".encode() for s in SOURCES}
        pinned = pin_digests(SOURCES, fetch_const(urls))
        r = handle_regulation_monitor(self._item(pinned), {"fetch": fetch_const(urls)})
        self.assertEqual(r["state"], "DONE")
        self.assertEqual(r["cause"], "BASELINE_UNCHANGED_CONFORMANCE_BASELINE_HELD")

    def test_detected_change_raises_adaptation_not_done(self):
        urls_old = {s["authoritative"]: f"old-{s['id']}".encode() for s in SOURCES}
        urls_new = dict(urls_old)
        urls_new[SOURCES[0]["authoritative"]] = b"amended-text"
        pinned_old = pin_digests(SOURCES, fetch_const(urls_old))
        r = handle_regulation_monitor(self._item(pinned_old), {"fetch": fetch_const(urls_new),
                                                               "observed_at": "2026-12-28"})
        self.assertEqual(r["state"], "ATTEMPTED")
        self.assertEqual(r["cause"], "REGULATION_CHANGE_DETECTED")
        self.assertIn(SOURCES[0]["id"], r["findings"]["adaptation"]["changed_sources"])


if __name__ == "__main__":
    unittest.main()
