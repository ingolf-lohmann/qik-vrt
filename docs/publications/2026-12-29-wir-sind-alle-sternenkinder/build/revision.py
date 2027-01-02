#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Revision 1.1.0 of "Wir sind alle Sternenkinder" (Owner, 02.01.2027, 00:53 MEZ: the other essays "in diesem Stil und
in dieser Qualität"). This page has another template than the two essays of 1 January, so it brings its own revise();
printing, the table of contents with page numbers and the layout check are those of tools/qikvrt_essay_revision.py.

What 1.0.0 already had stays: sources with their DOI written out, a glossary in alphabetical order with links from
the text. What it lacked: a table of contents, the sources cited where they carry a statement, a cover that is
checked to stay on one page.

Usage: revision.py
"""
import html
import json
import importlib.util
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
PACKAGE = HERE.parent
ROOT = PACKAGE.parents[2]
SOURCE = HERE / "index-1.0.0.html"
spec = importlib.util.spec_from_file_location("qikvrt_essay_revision", ROOT / "tools" / "qikvrt_essay_revision.py")
tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
once, esc, slug, cite = tool.once, tool.esc, tool.slug, tool.cite

# where a source is cited: the end of a sentence of the reading version, exactly once in the text
CITES = [
    ("zieht die Erde ihre Bahn um die Sonne.", ["Q2", "Q3"]),
    ("aus einem extrem heißen und dichten Zustand.", ["Q1"]),
    ("aus denen sich Planeten und lebende Organismen bilden konnten.", ["Q4", "Q5"]),
    ("die lange vor der Entstehung des Sonnensystems abliefen.", ["Q6"]),
    ("der Mensch elf Minuten vor Mitternacht.", ["Q7", "Q8"]),
    ("noch von dem eines Menschen unterscheiden?", ["Q9"]),
    (" ausgearbeitet.", ["Q10"]),
    ("neben den Ereignissen, auf die sie vorausweisen.", ["Q11"]),
    ("in der eines das andere bewirken kann.", ["Q12"]),
    ("lässt sich die Geometrie der Raumzeit weitgehend zurückgewinnen.", ["Q13"]),
]
CSS = '''
/* revision 1.1.0 */
.toc{margin:2.2rem 0 0;padding:0 0 .9rem;border-bottom:1px solid var(--rule)}
.toc h3{font:600 .78rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:0 0 .7rem}
.toc ol{list-style:none;margin:0;padding:0;font:400 1rem/1.45 var(--label)}
.toc li{display:flex;gap:.7rem;align-items:baseline;margin:.16rem 0}
.toc a{color:inherit;text-decoration:none;flex:1}.toc a:hover{text-decoration:underline}
.toc .n{display:none}.toc .pg{display:none;font-variant-numeric:tabular-nums;color:var(--muted)}
h2[id]{scroll-margin-top:1rem}
sup.cite{font:600 .66em/1 var(--label);margin-left:.14em;white-space:nowrap;vertical-align:super}sup.cite a{color:var(--blue);text-decoration:none}
ol.refs{list-style:none;margin:0;padding:0}ol.refs li{display:grid;grid-template-columns:2.6rem 1fr;gap:.2rem .4rem;margin:.55rem 0;break-inside:avoid}
ol.refs .k{font:600 .9rem/1.5 var(--label);color:var(--blue)}
@page{@bottom-center{content:counter(page);font:400 9pt/1 "Archivo Narrow",Arial,sans-serif;color:#566070}}
@page:first{@bottom-center{content:none}}
@media (orientation:landscape) and (max-height:540px){.hero-in{padding-top:1rem}.eyebrow{margin-bottom:.6rem}.hero h1{font-size:clamp(1.9rem,15vh,3.4rem);max-width:none}.dek{font-size:1.05rem;margin-top:.6rem;max-width:60ch}.by{margin-top:.7rem;font-size:.78rem}}
/* Print: every measure of the title page is a share of its own width (cqw), so it keeps one shape on every paper.
   That shape is 1 wide to about 1.25 tall; the flattest page tested (Letter with margins) offers 1 to 1.31.
   The paper tone of the screen is not printed: 1.0.0 printed it as a grey box inside white margins, with the text flush against its edge. */
@media print{html,body{background:#fff}.hero{container-type:inline-size;break-after:page;break-inside:avoid}
.hero-in{max-width:none;padding:5cqw 5cqw 0}.hero .eyebrow{font-size:1.7cqw;margin-bottom:3cqw}.hero h1{font-size:10.5cqw;max-width:none}
.hero .dek{font-size:3cqw;max-width:34ch;margin-top:2.6cqw}.hero .by{font-size:1.75cqw;margin-top:2.6cqw}
.hero img{width:100%;max-width:none;height:62cqw;object-fit:cover;margin-top:3cqw}.hero figcaption{max-width:none;font-size:1.6cqw;padding:1.6cqw 5cqw 2.6cqw}
.toc{break-inside:avoid;margin-top:0}.toc .pg{display:inline}.toc a{border-bottom:1px dotted var(--rule)}}
'''
CHANGES = ("Fassung 1.1.0 vom 2. Januar 2027: Inhaltsverzeichnis; die Quellen sind im Text an den Stellen zitiert, die sie belegen; die Titelseite ist darauf geprüft, "
           "in jedem Druck auf einer Seite zu bleiben; der Druck läuft auf weißem Papier statt auf einem grauen Kasten; Hörfassung neu gesprochen und Satz für Satz maschinell zurückgehört. "
           "Fassung 1.2.0 vom 2. Januar 2027: Text unverändert; die Hörfassung ist erneut gesprochen, schwierige Sätze mehrfach, und wieder Satz für Satz zurückgehört.")


def revise(_minutes_word: str):
    page = SOURCE.read_text(encoding="utf-8")
    # the page carries its styles in the body; the rules of this revision follow them, so that they prevail
    page = once(page, '<header class="hero">', "<style>" + CSS + '</style>\n<header class="hero">')
    head, body = page.split("<body", 1)
    # the length of the sound track as it now is
    audio = PACKAGE / "AUDIO_QC.json"
    if audio.exists():
        minutes = round(json.loads(audio.read_text(encoding="utf-8"))["subject"]["seconds"] / 60)
        body = once(body, "Zur Hörfassung (34 Minuten)", f"Zur Hörfassung ({minutes} Minuten)")
    for fragment, keys in CITES:
        body = once(body, esc(fragment), esc(fragment) + cite(keys))
    # --- the sources: keyed; an address is written out where only a short form was shown
    start = body.index('<ol class="src">'); end = body.index("</ol>", start) + 5
    items = re.findall(r"<li>(.*?)</li>", body[start:end], flags=re.S)
    assert len(items) == 13, len(items)

    def written_out(match):
        link, shown = match.group(1), match.group(2)
        return match.group(0) if shown.startswith(("doi:", "https://", "arXiv:")) else f'<a href="{link}">{esc(html.unescape(link))}</a>'
    items = [re.sub(r'<a href="([^"]+)">(.*?)</a>', written_out, item) for item in items]
    refs = '<ol class="refs">' + "".join(f'<li id="ref-Q{n}"><span class="k">[Q{n}]</span><span>{item}</span></li>' for n, item in enumerate(items, 1)) + "</ol>"
    body = body[:start] + refs + body[end:]
    # --- the end matter
    body = once(body, "Die sieben Grafiken hat Claude nach den genannten Quellen gezeichnet.</p>",
                f"Die sieben Grafiken hat Claude nach den genannten Quellen gezeichnet.</p><p>{esc(CHANGES)}</p>")
    # --- headings get anchors; the table of contents follows the cover
    toc = []

    def anchor(match):
        attributes, text = match.group(1), match.group(2)
        known = re.search(r'\sid="([^"]+)"', attributes)
        ident = known.group(1) if known else "s-" + slug(text)
        assert ident not in [i for i, _n, _t in toc], ident
        toc.append((ident, "", re.sub(r"<[^>]+>", "", text)))
        return match.group(0) if known else f'<h2{attributes} id="{ident}">{text}</h2>'
    body = re.sub(r"<h2([^>]*)>(.*?)</h2>", anchor, body, flags=re.S)
    nav = ('<div class="col"><nav class="toc" aria-label="Inhalt"><h3>Inhalt</h3><ol>'
           + "".join(f'<li><span class="n">{n}</span><a href="#{i}">{t}</a><span class="pg" data-for="{i}"></span></li>' for i, n, t in toc) + "</ol></nav></div>")
    body = once(body, "</header>", "</header>" + nav)
    return head + "<body" + body, toc


CONFIG = dict(
    PACKAGE=PACKAGE, SOURCE=SOURCE, PDF=PACKAGE / "Wir_sind_alle_Sternenkinder_2026-12-29.pdf", VERSION="1.2.0", TITLE="Wir sind alle Sternenkinder",
    BYLINE_START="Von Ingolf Lohmann", REVISE=revise, COVER_SELECTOR=".hero", COVER_TEXT_SELECTOR=".hero-in", PAGE_2_STARTS="inhalt",
    # the PDF printed here is A4 with this page's own margins: there the photograph is shown whole and the title page fills the sheet
    PDF_ONLY_CSS="<style>@media print{.hero{min-height:264mm}.hero img{height:75cqw}}</style>", SCREEN_RULE="title_block_on_one_screen",
)

if __name__ == "__main__":
    sys.exit(tool.run(CONFIG, ""))
