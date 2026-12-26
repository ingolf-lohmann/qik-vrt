#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests binding the Wise Web entry specification to the real repository.

Ensures the declared multilingual set matches the Firefox gateway's actual
locale catalogs, that Wikipedia/arXiv are the declared external surfaces, that
the Panpsychism Wikipedia entry hook is present and well-formed, and that every
onward-connection target actually exists in the repository.
"""
import json
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_SPEC = os.path.join(_REPO, "deploy", "universal-terminal", "wise_web_entry_surfaces.json")
_LOCALES = os.path.join(_REPO, "runtime", "self-host", "original-firefox", "_locales")


def _norm(code):
    # _locales dir names use pt_BR / zh_CN; BCP-47 uses pt-BR / zh-CN.
    return code.replace("_", "-")


class TestWiseWebEntrySpec(unittest.TestCase):
    def setUp(self):
        with open(_SPEC, encoding="utf-8") as fh:
            self.spec = json.load(fh)

    def test_knowledge_projection_follows_mesh_policy(self):
        from runtime.public_qa import wise_web
        spec = self.spec["knowledge_projection"]
        with open(os.path.join(_REPO, spec["policy"]), encoding="utf-8") as fh:
            policy = json.load(fh)
        self.assertEqual(spec["schema"], wise_web.SCHEMA)
        self.assertEqual(set(spec["channels_per_claim"]), wise_web.CHANNELS)
        self.assertEqual(policy["reciprocal_rest"]["authority_repository"], wise_web.AUTHORITY)
        self.assertTrue(policy["ethics"]["external_content_requires_explicit_admission"])
        self.assertFalse(policy["growth"]["arbitrary_web_ingestion"])
        self.assertFalse(spec["arbitrary_web_ingestion"])
        self.assertFalse(spec["transport_ack_is_effect_ack"])

    def test_languages_match_firefox_locale_catalogs(self):
        declared = set(self.spec["i18n"]["languages"])
        actual = {_norm(d) for d in os.listdir(_LOCALES)
                  if os.path.isdir(os.path.join(_LOCALES, d))}
        self.assertEqual(declared, actual,
                         "declared i18n languages must match the gateway's _locales catalogs")

    def test_default_language_and_rtl_are_in_set(self):
        langs = set(self.spec["i18n"]["languages"])
        self.assertIn(self.spec["i18n"]["default_language"], langs)
        for r in self.spec["i18n"]["rtl_languages"]:
            self.assertIn(r, langs)

    def test_external_surfaces_are_wikipedia_and_arxiv(self):
        ids = {s["id"] for s in self.spec["external_delivery_surfaces"]["surfaces"]}
        self.assertEqual(ids, {"wikipedia", "arxiv"})

    def test_panpsychism_entry_hook_wellformed(self):
        me = self.spec["metaphysical_entry"]
        self.assertEqual(me["kind"], "metaphysics_hook")
        for url in me["wikipedia"].values():
            self.assertTrue(url.startswith("https://"))
            self.assertIn("wikipedia.org", url)
            self.assertIn("anpsych", url)  # Panpsychism / Panpsychismus
        self.assertTrue(me["evidence_boundary"], "the hook must carry an evidence boundary")

    def test_onward_connection_targets_exist(self):
        oc = self.spec["metaphysical_entry"]["onward_connection"]
        self.assertGreaterEqual(len(oc), 2)
        for item in oc:
            p = os.path.join(_REPO, item["repo_path"])
            self.assertTrue(os.path.exists(p), f"onward-connection target missing: {item['repo_path']}")


if __name__ == "__main__":
    unittest.main()
