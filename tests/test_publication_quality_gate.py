# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Quality gate for essay packages (Owner, 01.01.2027, 22:31 to 22:45 MEZ).

What the owner found in "Der Geist und die Lichtgeschwindigkeit" after it had passed a check: the cover ran over two
pages, there was no table of contents, the references were not usable, and the sound track could not be understood
in places. None of it may pass a check again. Every essay package under docs/publications therefore either carries
the evidence below, bound to its exact bytes, or stands in EXEMPT with the reason why it does not yet.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PUBLICATIONS = ROOT / "docs" / "publications"

# Packages that were built before this rule. They are not claimed to meet it. Nothing may be added here to let a
# new package through: a new package has to carry its evidence.
EXEMPT: dict[str, str] = {}      # empty since 02.01.2027: all three essay packages carry their evidence
# What one screen must show. A poster cover (text over one picture) must fit as a whole; where the picture follows the
# title block, the title block must fit. Which of the two a package is held to is written into its LAYOUT_QC.json.
SCREEN_RULES = {"cover_on_one_screen": "cover", "title_block_on_one_screen": "text"}
PRINT_CONDITIONS = {"shipped_page_as_it_is_first_page_with_margins", "letter_paper", "a4_wide_margins", "a5_paper"}
MIN_GLOSSARY = 12
MAX_DIFFERING_WORDS_PERCENT = 2.0


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slug(text: str) -> str:
    plain = re.sub(r"<[^>]+>", "", text).lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        plain = plain.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def content(page: str) -> str:
    """The page below its head: <main> where the template has one, the body otherwise."""
    return page.split("<main>", 1)[1] if "<main>" in page else page.split("<body", 1)[1]


def essay_packages() -> list[pathlib.Path]:
    found = []
    for manifest in sorted(PUBLICATIONS.glob("*/PACKAGE_MANIFEST.json")):
        if json.loads(manifest.read_text(encoding="utf-8")).get("schema") == "qikvrt_essay_package_manifest_v1":
            found.append(manifest.parent)
    return found


class EveryEssayPackageIsCheckedOrNamed(unittest.TestCase):
    def test_no_package_is_outside_the_gate(self):
        names = {p.name for p in essay_packages()}
        self.assertTrue(names, "no essay package found: the gate would check nothing")
        self.assertLessEqual(set(EXEMPT), names)                       # an exemption for something that is gone is removed
        self.assertTrue(names - set(EXEMPT), "every package is exempt: the gate would check nothing")
        for reason in EXEMPT.values():
            self.assertGreater(len(reason), 40)


class Layout(unittest.TestCase):
    def packages(self):
        for package in essay_packages():
            if package.name not in EXEMPT:
                yield package, (package / "index.html").read_text(encoding="utf-8")

    def test_the_cover_cannot_run_over_two_pages(self):
        for package, page in self.packages():
            with self.subTest(package=package.name):
                css = "".join(re.findall(r"<style[^>]*>(.*?)</style>", page, flags=re.S))
                self.assertNotIn("@page:first{margin:0}", css.replace(" ", ""))       # a cover that only fits without a margin
                self.assertNotIn("297mm", css)                                       # a cover as high as the sheet
                self.assertRegex(css, r"\.(?:cover|hero)\{[^}]*break-inside:avoid")     # the title page of either template
                qc = json.loads((package / "LAYOUT_QC.json").read_text(encoding="utf-8"))
                self.assertEqual(qc["schema"], "qikvrt_publication_layout_qc_v1")
                self.assertEqual(qc["subject"]["index_html_sha256"], sha256(package / "index.html"))
                pdfs = sorted(package.glob("*.pdf"))
                self.assertEqual(len(pdfs), 1)
                self.assertEqual(qc["subject"]["pdf_sha256"], sha256(pdfs[0]))
                self.assertEqual(qc["pdf"]["cover_pages"], 1)
                self.assertLessEqual(PRINT_CONDITIONS, set(qc["print_conditions"]))
                for name, seen in qc["print_conditions"].items():
                    self.assertEqual((name, seen["cover_pages"], seen["byline_on_page_2"]), (name, 1, False))
                    self.assertGreater(seen["page_2_top_brightness"], 200, name)     # nothing of a dark cover on page 2
                self.assertGreaterEqual(len(qc["viewports"]), 6)
                self.assertTrue(any("landscape" in name for name in qc["viewports"]))
                self.assertTrue(any("as_tall_as_the_page" in name for name in qc["viewports"]))
                for name, seen in qc["viewports"].items():
                    self.assertTrue(seen["fits_one_screen"], name)
                    rule = seen.get("screen_rule", "cover_on_one_screen")           # records written before the second rule existed
                    self.assertLessEqual(seen[SCREEN_RULES[rule]][1], seen["visible_height"], name)   # the measured edge, not only the flag
                    self.assertGreaterEqual(seen["text"][0], 0, name)                 # the title is never cut off at the top
                self.assertEqual(qc["verdict"], {"cover_on_one_page_everywhere": True, "cover_fits_one_screen_everywhere": True})

    def test_there_is_a_table_of_contents_and_it_names_every_heading_in_order(self):
        for package, page in self.packages():
            with self.subTest(package=package.name):
                body = content(page)
                nav = re.search(r'<nav class="toc"[^>]*>(.*?)</nav>', body, flags=re.S)
                self.assertIsNotNone(nav)
                self.assertLess(body.index('<nav class="toc"'), body.index("<h2"))     # before the first section
                listed = re.findall(r'<a href="#([^"]+)">', nav.group(1))
                headings = re.findall(r'<h2[^>]*\sid="([^"]+)"', body)
                self.assertEqual(len(re.findall(r"<h2[\s>]", body)), len(headings))   # no heading without an anchor
                self.assertEqual(listed[:len(headings)], headings)
                for target in listed:
                    self.assertEqual(body.count(f'id="{target}"'), 1, target)
                qc = json.loads((package / "LAYOUT_QC.json").read_text(encoding="utf-8"))
                self.assertEqual(set(qc["pdf"]["toc_pages"]), set(listed))            # the PDF names a page for each of them
                pages = [qc["pdf"]["toc_pages"][t] for t in listed]
                self.assertEqual(pages, sorted(pages))

    def test_there_is_a_glossary_in_alphabetical_order(self):
        for package, page in self.packages():
            with self.subTest(package=package.name):
                glossary = re.search(r'<dl class="(?:glossdl|glo)">(.*?)</dl>', page, flags=re.S)
                self.assertIsNotNone(glossary)
                entries = re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd>(.*?)</dd>", glossary.group(1), flags=re.S)
                self.assertGreaterEqual(len(entries), MIN_GLOSSARY)
                order = [slug(term) for term, _ in entries]
                self.assertEqual(order, sorted(order))
                self.assertEqual(len(order), len(set(order)))
                for term, definition in entries:
                    self.assertGreater(len(definition), 30, term)
                self.assertIn("Glossar", re.search(r'<nav class="toc"[^>]*>(.*?)</nav>', page, flags=re.S).group(1))

    def test_every_reference_is_cited_and_every_citation_resolves_and_can_be_read_on_paper(self):
        for package, page in self.packages():
            with self.subTest(package=package.name):
                body = content(page)
                entries = re.findall(r'<li id="ref-([A-Z][0-9]+)">(.*?)</li>', body, flags=re.S)
                self.assertGreaterEqual(len(entries), 4)
                keys = [k for k, _ in entries]
                self.assertEqual(len(keys), len(set(keys)))
                text = re.sub(r'<ol class="refs">.*?</ol>', "", body, flags=re.S)
                cited = set(re.findall(r'<sup class="cite">.*?</sup>', text, flags=re.S) and re.findall(r'href="#ref-([A-Z][0-9]+)"', text))
                self.assertEqual(cited, set(keys))                                   # none uncited, none dangling
                for key, entry in entries:
                    for link, shown in re.findall(r'<a href="([^"]+)">(.*?)</a>', entry):
                        self.assertNotIn(shown.strip(), ("Link", "DOI", "hier"), key)  # on paper a link is only what is printed
                        self.assertTrue(shown.startswith(("doi:", "https://", "arXiv:")), key)
                        if shown.startswith("doi:"):
                            self.assertEqual(link, "https://doi.org/" + shown[4:], key)
                        if shown.startswith("https://"):
                            self.assertEqual(link, shown.replace("&amp;", "&"), key)


class SoundTrack(unittest.TestCase):
    def test_the_track_was_heard_again_sentence_by_sentence_and_is_bound_to_its_bytes(self):
        checked = 0
        for package in essay_packages():
            if package.name in EXEMPT or not (package / "hoerfassung.mp3").exists():
                continue
            checked += 1
            with self.subTest(package=package.name):
                qc = json.loads((package / "AUDIO_QC.json").read_text(encoding="utf-8"))
                self.assertEqual(qc["schema"], "qikvrt_publication_audio_qc_v1")
                self.assertEqual(qc["subject"]["mp3_sha256"], sha256(package / "hoerfassung.mp3"))
                self.assertEqual(qc["subject"]["spoken_text_sha256"], sha256(package / "hoerfassung.md"))
                self.assertEqual(qc["coverage"]["sentences_heard"], qc["coverage"]["sentences"])      # all of it, no sample
                self.assertGreater(qc["coverage"]["sentences"], 20)
                self.assertLessEqual(qc["result"]["differing_words_percent"], MAX_DIFFERING_WORDS_PERCENT)
                self.assertEqual(len(qc["result"]["differences"]), qc["result"]["sentences_with_a_difference"])
                for difference in qc["result"]["differences"]:
                    self.assertTrue({"at_seconds", "meant", "heard"} <= set(difference))
                self.assertIn("kein Mensch", " ".join(qc["not_established"]))             # a machine heard it, no person
        self.assertGreater(checked, 0)


class WhyAPackageWasRevisedStandsInThePackage(unittest.TestCase):
    """Owner, 02.01.2027, 12:10 and 12:25 MEZ: it must not matter which session or which cognition proposed a
    revision; reasons that are not in the repository are a gap, to be closed by technology. A session had proposed
    to rework two essays, the Owner agreed, and the session that received his answer could not know why."""

    def test_every_version_names_its_order_and_its_reasons(self):
        for package in essay_packages():
            with self.subTest(package=package.name):
                log = json.loads((package / "REVISION_LOG.json").read_text(encoding="utf-8"))
                self.assertEqual(log["schema"], "qikvrt_essay_revision_log_v1")
                self.assertEqual(log["package"], package.name)
                versions = [r["version"] for r in log["revisions"]]
                self.assertEqual(versions, sorted(versions, key=lambda v: tuple(map(int, v.split(".")))))
                manifest = json.loads((package / "PACKAGE_MANIFEST.json").read_text(encoding="utf-8"))
                self.assertEqual(versions[-1], manifest.get("revision", "1.0.0"))          # the version that is shipped has its reasons
                for revision in log["revisions"]:
                    self.assertTrue(revision["order"]["when"] and revision["order"]["by"])
                    self.assertTrue(revision["reasons"])
                    for reason in revision["reasons"]:
                        self.assertGreater(len(reason["reason"]), 10)
                        self.assertGreater(len(reason["evidence"]), 10)                     # where another reader finds it

    def test_a_proposal_carries_its_reasons_or_is_named_as_a_gap(self):
        for package in essay_packages():
            with self.subTest(package=package.name):
                log = json.loads((package / "REVISION_LOG.json").read_text(encoding="utf-8"))
                self.assertIn("bevor er dem Owner vorgelegt wird", log["rule"])
                answered = {r["order"].get("answers_proposal") for r in log["revisions"]} - {None}
                known = {p["id"] for p in log["open_proposals"]}
                self.assertLessEqual(answered, known)                                       # an order that answers a proposal finds it here
                for proposal in log["open_proposals"]:
                    self.assertTrue(proposal["raised"]["when"] and proposal["raised"]["by"] and proposal["proposal"] and proposal["state"])
                    self.assertTrue(proposal["reasons"])
                    if any("NICHT ÜBERLIEFERT" in r["reason"] for r in proposal["reasons"]):
                        self.assertGreater(len(proposal.get("gap", "")), 40)               # lost reasons are said to be lost, not invented


if __name__ == "__main__":
    unittest.main()
