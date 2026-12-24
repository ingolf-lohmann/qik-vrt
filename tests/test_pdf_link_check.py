#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""Tests for the read-only PDF link conformance checker.

Covers the extractor (LaTeX escapes, macro-parameter rejection, PDF literal
string parsing with escaped parentheses) and the repository-wide guarantee that
every published PDF under docs/publications/ has its referenced URLs clickable.
"""
import importlib.util
import os
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, ".."))
_TOOL = os.path.join(_REPO, "tools", "qikvrt_pdf_link_check.py")
_spec = importlib.util.spec_from_file_location("qikvrt_pdf_link_check", _TOOL)
plc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plc)


class TestTexExtraction(unittest.TestCase):
    def test_href_and_url_http_only(self):
        src = r"see \href{https://example.org/a}{A} and \url{http://x.test} and \href{mailto:x@y}{m}"
        p = os.path.join(self._tmp(), "d.tex")
        open(p, "w", encoding="utf-8").write(src)
        self.assertEqual(
            plc.tex_referenced_urls(p),
            ["https://example.org/a", "http://x.test"],
        )

    def test_latex_escapes_are_stripped(self):
        src = r"\href{https://h.test/c?basepage=1\&hitpage=1\#f}{x}"
        p = os.path.join(self._tmp(), "e.tex")
        open(p, "w", encoding="utf-8").write(src)
        self.assertEqual(
            plc.tex_referenced_urls(p),
            ["https://h.test/c?basepage=1&hitpage=1#f"],
        )

    def test_macro_parameter_is_not_a_url(self):
        src = r"\newcommand{\doi}[1]{\href{https://doi.org/#1}{doi:#1}}"
        p = os.path.join(self._tmp(), "m.tex")
        open(p, "w", encoding="utf-8").write(src)
        self.assertEqual(plc.tex_referenced_urls(p), [])

    def _tmp(self):
        import tempfile
        if not getattr(self, "_d", None):
            self._d = tempfile.mkdtemp()
        return self._d


class TestPdfStringParsing(unittest.TestCase):
    def test_escaped_parentheses_in_uri(self):
        buf = b"/URI (https://doi.org/10.1016/0375-9601\\(83\\)90713-2)"
        self.assertEqual(
            plc._read_pdf_string(buf, buf.index(b"(")),
            "https://doi.org/10.1016/0375-9601(83)90713-2",
        )

    def test_literal_ampersand(self):
        s = plc._read_pdf_string(b"(https://h.test/c?a=1&b=2)", 0)
        self.assertEqual(s, "https://h.test/c?a=1&b=2")

    def test_balanced_inner_parens(self):
        s = plc._read_pdf_string(b"(a(b)c)", 0)
        self.assertEqual(s, "a(b)c")


class TestRepositoryConformance(unittest.TestCase):
    def test_all_published_pdfs_have_clickable_urls(self):
        cwd = os.getcwd()
        os.chdir(_REPO)
        try:
            rc = plc.main(["qikvrt_pdf_link_check.py", "docs/publications"])
        finally:
            os.chdir(cwd)
        self.assertEqual(rc, 0, "a published PDF has a referenced URL that is not clickable")

    def test_superdeterminism_doc_specifically(self):
        tex = os.path.join(
            _REPO, "docs", "publications",
            "2026-12-22-superdeterminism-virtuell-physisch",
            "Superdeterminismus_Virtuell_vs_Physisch_2026-12-22.tex",
        )
        self.assertTrue(os.path.exists(tex))
        self.assertEqual(plc.check_pair(tex), [])
        urls = plc.tex_referenced_urls(tex)
        self.assertIn("https://www.nobelprize.org/prizes/physics/2026/", urls)
        self.assertTrue(any("zenodo.22907018" in u for u in urls))


if __name__ == "__main__":
    unittest.main()
