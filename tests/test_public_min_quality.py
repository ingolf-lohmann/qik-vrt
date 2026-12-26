#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Minimum quality standard for everything published under raumzeitterminal.de.

Every served HTML page under docs/ (the web root; academic PDFs/sources under
docs/publications are out of scope) must carry a doctype, a charset, a valid
non-empty <html lang="..."> and a non-empty <title>. The landing page
(docs/index.html) must additionally provide the multilingual entry and the
Wikipedia Panpsychism metaphysics hook. See docs/QIKVRT_PUBLIC_MIN_QUALITY_STANDARD.md.
"""
import os
import re
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_DOCS = os.path.join(_REPO, "docs")


def _served_pages():
    out = []
    for dp, _d, fs in os.walk(_DOCS):
        rel = os.path.relpath(dp, _REPO).replace("\\", "/")
        if rel.startswith("docs/publications"):
            continue
        for f in fs:
            if f.endswith(".html"):
                out.append(os.path.join(dp, f))
    return sorted(out)


def _strip_leading_comments(s):
    s = s.lstrip("\ufeff \t\r\n")
    while s.startswith("<!--"):
        end = s.find("-->")
        if end < 0:
            break
        s = s[end + 3:].lstrip(" \t\r\n")
    return s


class TestMinimumQuality(unittest.TestCase):
    def test_every_served_page_meets_minimum(self):
        problems = []
        for p in _served_pages():
            with open(p, encoding="utf-8", errors="replace") as fh:
                s = fh.read()
            rel = os.path.relpath(p, _REPO)
            if not _strip_leading_comments(s).lower().startswith("<!doctype html"):
                problems.append(f"{rel}: missing leading <!doctype html>")
            if not re.search(r"<meta[^>]*charset", s, re.I):
                problems.append(f"{rel}: missing <meta charset>")
            m = re.search(r"<html[^>]*\blang=\"([^\"]+)\"", s, re.I)
            if not m or not m.group(1).strip():
                problems.append(f"{rel}: missing/empty <html lang>")
            t = re.search(r"<title[^>]*>(.*?)</title>", s, re.I | re.S)
            if not t or not t.group(1).strip():
                problems.append(f"{rel}: missing/empty <title>")
        self.assertEqual(problems, [], "minimum-quality violations:\n" + "\n".join(problems))

    # Frozen bytes bound by the service worker; decision PREDECESSOR_BYTES_RESTORED in
    # evidence/publication/succession/LEGAL_NOTICE_SUCCESSION_20261222.json: the notice belongs to a regenerated client.
    FROZEN = {"docs/monitor/offline/index.html"}

    def test_every_served_page_has_press_law_footer(self):
        problems = []
        for p in _served_pages():
            if os.path.relpath(p, _REPO).replace("\\", "/") in self.FROZEN:
                continue
            with open(p, encoding="utf-8", errors="replace") as fh:
                s = fh.read()
            rel = os.path.relpath(p, _REPO)
            if "/impressum/" not in s:
                problems.append(f"{rel}: missing Impressum link (/impressum/)")
            if "/datenschutz/" not in s:
                problems.append(f"{rel}: missing Datenschutz link (/datenschutz/)")
            if "ViSdP" not in s:
                problems.append(f"{rel}: missing press-law responsible (ViSdP)")
            if "by-nc-nd" not in s.lower() and "creativecommons" not in s.lower():
                problems.append(f"{rel}: missing CC BY-NC-ND license reference")
        self.assertEqual(problems, [], "press-law footer violations:\n" + "\n".join(problems))

    def test_impressum_names_responsible_person(self):
        p = os.path.join(_DOCS, "impressum", "index.html")
        self.assertTrue(os.path.exists(p), "Impressum page must exist")
        with open(p, encoding="utf-8") as fh:
            s = fh.read()
        self.assertIn("Ingolf Lohmann", s)
        self.assertIn("18 Abs. 2 MStV", s, "ViSdP legal basis must be cited")
        self.assertIn("5 TMG", s, "Diensteanbieter legal basis must be cited")

    def test_required_legal_pages_exist(self):
        for rel in ("impressum/index.html", "datenschutz/index.html", "barrierefreiheit/index.html"):
            self.assertTrue(os.path.exists(os.path.join(_DOCS, rel)), f"missing required page: {rel}")

    def test_sitemap_and_robots_present(self):
        self.assertTrue(os.path.exists(os.path.join(_DOCS, "sitemap.xml")))
        with open(os.path.join(_DOCS, "robots.txt"), encoding="utf-8") as fh:
            robots = fh.read()
        self.assertIn("Sitemap: https://raumzeitterminal.de/sitemap.xml", robots)

    def test_landing_has_multilingual_entry_and_panpsychism_hook(self):
        p = os.path.join(_DOCS, "index.html")
        with open(p, encoding="utf-8") as fh:
            s = fh.read()
        self.assertIn('data-min-quality="landing-v1"', s, "landing entry marker missing")
        self.assertIn("de.wikipedia.org/wiki/Panpsychismus", s)
        self.assertIn("en.wikipedia.org/wiki/Panpsychism", s)
        self.assertIn("plato.stanford.edu/entries/panpsychism", s)
        # Evidence boundary must accompany the hook.
        self.assertIn("kein Wahrheitsanspruch", s)
        # Multilingual breadth: at least 10 distinct language chips in the entry.
        entry = s.split('data-min-quality="landing-v1"', 1)[1]
        chips = entry.split("</section>", 1)[0].count('class="pill"')
        self.assertGreaterEqual(chips, 10, "multilingual entry should list the interface languages")


if __name__ == "__main__":
    unittest.main()
