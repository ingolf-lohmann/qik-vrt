# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
import importlib.util
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "qikvrt_link_integrity", ROOT / "tools/qikvrt_link_integrity.py"
)
assert SPEC and SPEC.loader
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)

DOCS = ROOT / "docs"
# Pages this repository is free to change (never the byte-pinned published artifacts
# under publications/monitor/news/terminal). These must stay free of dead internal links.
MUTABLE_PAGES = [
    "index.html",
    "404.html",
    "impressum/index.html",
    "datenschutz/index.html",
    "barrierefreiheit/index.html",
    "fragen/index.html",
    "wertzuwachs/index.html",
    "qikvrt_mesh_dashboard.html",
]


class LinkClassifyTests(unittest.TestCase):
    def test_root_absolute_internal_is_flagged(self):
        # /impressum/ on the deep link resolves off the /qik-vrt/ base -> dead.
        self.assertEqual(
            M.classify("/impressum/", "/qik-vrt/", "wertzuwachs/index.html")["state"],
            "base_path_escape",
        )

    def test_relative_on_a_subpage_stays_inside_the_base(self):
        self.assertEqual(
            M.classify("../impressum/", "/qik-vrt/", "wertzuwachs/index.html")["state"],
            "ok_internal",
        )

    def test_root_level_page_dir_is_not_the_filename(self):
        # Regression: a page at the docs root (no slash in its path) must be treated
        # as living in the root directory, not in a directory named after the file.
        r = M.classify("impressum/", "/qik-vrt/", "index.html")
        self.assertEqual(r["state"], "ok_internal")
        self.assertEqual(r["site_path"], "impressum/")

    def test_external_and_in_page_are_left_alone(self):
        self.assertEqual(M.classify("https://example.org/x", "/qik-vrt/", "index.html")["state"], "external")
        self.assertEqual(M.classify("#main", "/qik-vrt/", "index.html")["state"], "in_page")


class LiveDocsLinkTests(unittest.TestCase):
    def test_mutable_pages_have_no_dead_internal_links(self):
        offenders = {}
        for page in MUTABLE_PAGES:
            if (DOCS / page).is_file():
                problems = M.check_page(DOCS, page, "/qik-vrt/")
                if problems:
                    offenders[page] = problems
        self.assertEqual(offenders, {}, f"dead internal links found: {offenders}")


if __name__ == "__main__":
    unittest.main()
