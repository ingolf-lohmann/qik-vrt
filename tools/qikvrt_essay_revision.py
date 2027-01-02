#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Revision of the reading version of an essay package, shared by the packages (first written for
"Der Geist und die Lichtgeschwindigkeit", Owner 01.01.2027, 22:31 and 22:32 MEZ; generalised 02.01.2027, 00:53 MEZ:
"in diesem Stil und in dieser Qualität" for the other essays).

It works on the built page of the previous version (kept as build/index-<old>.html): the cover no longer runs over
two pages, a table of contents, a glossary in alphabetical order, references that are cited in the text and readable
on paper. It writes index.html, the PDF and LAYOUT_QC.json. Needs google-chrome, pdftotext and pdftoppm (poppler).

A package calls run(config, minutes_word) from its own build/revision.py; the config holds the package's data:
PACKAGE, SOURCE, PDF, VERSION, OLD_VERSION_LINE, TITLE, BYLINE_START, GLOSSARY_NEW, EXISTING_GLOSSARY, SOURCES,
LITERATURE, SOURCE_NOTE, LIT_NOTE, CITES, CHANGES.
"""
from __future__ import annotations

import hashlib
import html
import json
import pathlib
import re
import subprocess
import tempfile

# Set by run() from the package's config.
PACKAGE = SOURCE = PDF = None
VERSION = OLD_VERSION_LINE = TITLE = BYLINE_START = SOURCE_NOTE = LIT_NOTE = CHANGES = ""
GLOSSARY_NEW: list = []
EXISTING_GLOSSARY = 0
SOURCES: list = []
LITERATURE: list = []
CITES: list = []
REVISE = None                       # a package with another page template brings its own revise(minutes_word) -> (page, toc)
COVER_SELECTOR, COVER_TEXT_SELECTOR = ".cover", ".cover .in"
PAGE_2_STARTS = "zusammenfassung"   # what follows the cover
# What a screen must show at once. A poster cover (text laid over one picture) must fit as a whole. A header whose
# picture follows the title block may run on below the fold; there the title block itself must fit.
SCREEN_RULE = "cover_on_one_screen"
SCREEN_RULES = ("cover_on_one_screen", "title_block_on_one_screen")

EXTRA_CSS = '''
/* revision 1.1.0 */
.cover svg{height:min(92vh,46rem,150vw);min-height:min(30rem,150vw)}
/* the words lie over the picture in the same cell: if they ever need more room than the picture, the cover grows and nothing is cut off */
.cover{display:grid}.cover>*{grid-area:1/1}.cover .in{position:relative;left:auto;right:auto;bottom:auto;align-self:end;width:100%;box-sizing:border-box}
@media (max-width:360px){.cover .in{padding:1rem 1rem 1.1rem}.cover h1{font-size:1.72rem;margin-bottom:.6rem}.cover .lead{font-size:1rem;line-height:1.38;margin-bottom:.55rem}.cover .by{font-size:.8rem;line-height:1.35}}
@media (orientation:landscape) and (max-height:540px){.cover svg{height:100vh;min-height:0}.cover .in{padding:.5rem 1.25rem .7rem}.cover .eyebrow{margin-bottom:.3rem}.cover h1{font-size:clamp(1.5rem,9vh,2.3rem);margin-bottom:.35rem}.cover .lead{font-size:.92rem;line-height:1.35;margin-bottom:.35rem}.cover .by{font-size:.74rem}}
.toc{margin:0 0 2.2rem;padding:0 0 .9rem;border-bottom:1px solid var(--rule)}
.toc h3{font:600 .78rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:0 0 .7rem}
.toc ol{list-style:none;margin:0;padding:0;font:400 1rem/1.45 var(--label)}
.toc li{display:flex;gap:.7rem;align-items:baseline;margin:.16rem 0}
.toc .n{color:var(--blue);min-width:1.6rem;font-variant-numeric:tabular-nums}
.toc a{color:inherit;text-decoration:none;flex:1}.toc a:hover{text-decoration:underline}
.toc .pg{display:none;font-variant-numeric:tabular-nums;color:var(--muted)}
h2[id]{scroll-margin-top:1rem}
sup.cite{font:600 .66em/1 var(--label);margin-left:.14em;white-space:nowrap;vertical-align:super}sup.cite a{color:var(--blue);text-decoration:none}
.glossdl{margin:0}.glossdl dt{font:600 1rem/1.3 var(--label);margin:.9rem 0 .15rem}.glossdl dd{margin:0}
ol.refs{list-style:none;margin:0;padding:0}ol.refs li{display:grid;grid-template-columns:2.4rem 1fr;gap:.2rem .4rem;margin:.55rem 0;break-inside:avoid}
ol.refs .k{font:600 .9rem/1.5 var(--label);color:var(--blue)}ol.refs .u{display:block;font:400 .86rem/1.4 var(--label);color:var(--muted);overflow-wrap:anywhere}ol.refs .u a{color:inherit}
@page{@bottom-center{content:counter(page);font:400 9pt/1 "Archivo Narrow",Arial,sans-serif;color:#566070}}
@page:first{@bottom-center{content:none}}
@media print{.toc{break-inside:avoid}.toc .pg{display:inline}.toc a{border-bottom:1px dotted var(--rule)}.glossdl dt{break-after:avoid}.glossdl dd{break-before:avoid}}
'''
# Only for the PDF that this tool prints itself: there the first page has no margin, so the cover may bleed.
PDF_ONLY_CSS = "<style>@page:first{margin:0}@media print{.cover svg{height:297mm}.cover .in{padding:0 18mm 24mm}}</style>"

esc = lambda s: html.escape(s, quote=False)


def once(text: str, old: str, new: str) -> str:
    assert text.count(old) == 1, (old[:70], text.count(old))
    return text.replace(old, new)


def slug(text: str) -> str:
    plain = re.sub(r"<[^>]+>", "", html.unescape(text)).lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        plain = plain.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


def cite(keys: list[str]) -> str:
    return '<sup class="cite">' + " ".join(f'<a href="#ref-{k}">[{k}]</a>' for k in keys) + "</sup>"


def revise(minutes_word: str) -> tuple[str, list[tuple[str, str, str]]]:
    page = SOURCE.read_text(encoding="utf-8")
    # --- the cover: never a page height that only fits when the first page has no margin
    page = once(page, "@page:first{margin:0}", "")
    page = once(page, ".cover svg{height:297mm;min-height:0}", ".cover svg{height:225mm;min-height:0}")
    page = once(page, ".cover .in{padding:0 18mm 24mm;max-width:none}", ".cover .in{padding:0 10mm 12mm;max-width:none}")
    page = once(page, ".cover{break-after:page;", ".cover{break-after:page;break-inside:avoid;")
    page = once(page, "\n</style>\n</head>", EXTRA_CSS + "</style>\n</head>")
    head, body = page.split("<main>", 1)
    # --- references cited where they carry a statement
    for fragment, keys in CITES:
        body = once(body, esc(fragment) + "</p>", esc(fragment) + cite(keys) + "</p>") if body.count(esc(fragment) + "</p>") == 1 \
            else once(body, esc(fragment) + " ", esc(fragment) + cite(keys) + " ")
    # --- the glossary: merged with an existing one or added before the sources, alphabetical
    entries = [(esc(t), esc(d)) for t, d in GLOSSARY_NEW]
    if EXISTING_GLOSSARY:
        start = body.index('<dl class="glossdl">'); end = body.index("</dl>", start) + 5
        found = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", body[start:end])
        assert len(found) == EXISTING_GLOSSARY, len(found)
        entries += found
    else:
        start = end = body.index('<h2 class="plain">Quellen</h2>')
    entries.sort(key=lambda e: slug(e[0]))
    listing = '<dl class="glossdl">' + "".join(f"<dt>{t}</dt><dd>{d}</dd>" for t, d in entries) + "</dl>"
    body = body[:start] + (listing if EXISTING_GLOSSARY else '<h2 class="plain">Glossar</h2>\n' + listing + "\n") + body[end:]
    # --- sources and literature: keyed, with identifiers that can be read on paper
    start = body.index('<h2 class="plain">Quellen</h2>'); end = body.index('<section class="end">')
    refs = ('<h2 class="plain">Quellen</h2>\n<ol class="refs">'
            + "".join(f'<li id="ref-{k}"><span class="k">[{k}]</span><span>{esc(t)}<span class="u"><a href="{u}">{esc(u)}</a></span></span></li>' for k, t, u in SOURCES)
            + f'</ol>\n<p class="note">{esc(SOURCE_NOTE)}</p>\n<h2 class="plain">Literatur</h2>\n<ol class="refs">'
            + "".join(f'<li id="ref-{k}"><span class="k">[{k}]</span><span>{esc(t)}{" *" if ok else ""}'
                      + (f'<span class="u"><a href="{u}">{esc(shown)}</a></span>' if u else "") + "</span></li>" for k, t, shown, u, ok in LITERATURE)
            + f'</ol>\n<p class="note">{esc(LIT_NOTE)}</p>\n')
    body = body[:start] + refs + body[end:]
    # --- the end matter
    body = once(body, esc(OLD_VERSION_LINE) + "</p>", esc(OLD_VERSION_LINE.replace("1.0.0", VERSION)) + f"</p><p><b>Fassung:</b> {esc(CHANGES)}</p>")
    body = re.sub(r"vorgelesen in rund [a-zäöüß…]+ Minuten", f"vorgelesen in rund {minutes_word} Minuten", body, count=1)
    # --- headings get anchors; the table of contents follows the summary
    toc, number = [], 0

    def anchor(match: re.Match[str]) -> str:
        nonlocal number
        plain, text = match.group(1) is not None, match.group(2)
        if not plain:
            number += 1
        ident = ("s%02d-" % number if not plain else "") + slug(text)
        toc.append((ident, "" if plain else "%02d" % number, text))
        return f'<h2{match.group(1) or ""} id="{ident}">{text}</h2>'
    body = re.sub(r'<h2( class="plain")?>(.*?)</h2>', anchor, body)
    body = once(body, '<section class="end"><h3>Angaben zur Veröffentlichung</h3>', '<section class="end" id="angaben"><h3>Angaben zur Veröffentlichung</h3>')
    toc.append(("angaben", "", "Angaben zur Veröffentlichung"))
    nav = ('<nav class="toc" aria-label="Inhalt"><h3>Inhalt</h3><ol>'
           + "".join(f'<li><span class="n">{n}</span><a href="#{i}">{t}</a><span class="pg" data-for="{i}"></span></li>' for i, n, t in toc) + "</ol></nav>")
    cut = body.index("</section>") + len("</section>")
    assert 'class="abstract"' in body[:cut]
    body = body[:cut] + "\n" + nav + body[cut:]
    return head + "<main>" + body, toc


# ---------------------------------------------------------------- printing and looking at the result
def chrome(*arguments: str) -> str:
    done = subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", *arguments],
                          capture_output=True, text=True, timeout=240)
    assert done.returncode == 0, done.stderr[-400:]
    return done.stdout


def print_pdf(page: str, target: pathlib.Path, extra_head: str = "") -> None:
    source = PACKAGE / ".qc-print.html"            # beside the page, so that pictures it loads by relative path are found
    try:
        source.write_text(page.replace("</head>", extra_head + "</head>", 1), encoding="utf-8")
        chrome("--no-pdf-header-footer", "--virtual-time-budget=6000", f"--print-to-pdf={target}", source.as_uri())
    finally:
        source.unlink(missing_ok=True)


def pages_of(pdf: pathlib.Path) -> list[str]:
    count = int(re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout).group(1))
    return [subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), str(pdf), "-"], capture_output=True, text=True, check=True).stdout for n in range(1, count + 1)]


def brightness(pdf: pathlib.Path, page: int, top: float, bottom: float) -> float:
    """Mean grey value (0 black, 255 white) of a horizontal band of one page."""
    raw = subprocess.run(["pdftoppm", "-r", "20", "-gray", "-f", str(page), "-l", str(page), str(pdf)], capture_output=True, check=True).stdout
    header = re.match(rb"P5\s+(\d+)\s+(\d+)\s+(\d+)\s", raw)
    width, height = int(header.group(1)), int(header.group(2))
    pixels = raw[header.end():]
    rows = pixels[int(height * top) * width:int(height * bottom) * width]
    return round(sum(rows) / max(1, len(rows)), 1)


key = lambda s: re.sub(r"[^a-z0-9äöüß]+", "", s.lower())


def cover_check(pdf: pathlib.Path) -> dict:
    """The cover is exactly page 1: title and byline there, nothing of it on page 2, and page 2 starts white."""
    texts = pages_of(pdf)
    first, second = key(texts[0]), key(texts[1])
    return {"pages": len(texts), "title_on_page_1": key(TITLE) in first, "byline_on_page_1": key(BYLINE_START) in first,
            "summary_not_on_page_1": not first.endswith(PAGE_2_STARTS) and first.count(PAGE_2_STARTS) == 0, "byline_on_page_2": key(BYLINE_START) in second,
            "page_2_starts_with_summary": second.startswith(PAGE_2_STARTS), "page_2_top_brightness": brightness(pdf, 2, 0.0, 0.12),
            "cover_pages": 1 if (key(TITLE) in first and key(BYLINE_START) in first and first.count(PAGE_2_STARTS) == 0
                                 and key(BYLINE_START) not in second and second.startswith(PAGE_2_STARTS) and brightness(pdf, 2, 0.0, 0.12) > 200) else 2}


MEASURE = """<script>addEventListener('load',()=>{const c=document.querySelector('COVER'),i=document.querySelector('COVERTEXT');
const r=e=>{const b=e.getBoundingClientRect();return [Math.round(b.top),Math.round(b.bottom)]};
parent.postMessage(JSON.stringify({inner:[innerWidth,innerHeight],cover:r(c),text:r(i)}),'*')});</script>"""
FRAME = """<!DOCTYPE html><html><body style="margin:0"><iframe style="width:%dpx;height:%dpx;border:0" src="page.html"></iframe>
<script>addEventListener('message',e=>{const p=document.createElement('pre');p.id='qc';p.textContent=e.data;document.body.appendChild(p)})</script></body></html>"""


def viewport(page: str, width: int, height: int, visible: int | None = None) -> dict:
    """The page in a frame of exactly this size, as an app shows it. `visible` is what a phone screen shows of a
    frame that is as tall as the page itself; there the cover must still fit one screen."""
    inner, frame = PACKAGE / ".qc-page.html", PACKAGE / ".qc-frame.html"
    try:
        measure = MEASURE.replace("COVERTEXT", COVER_TEXT_SELECTOR).replace("COVER", COVER_SELECTOR)
        inner.write_text(page.replace("</body>", measure + "</body>", 1), encoding="utf-8")
        frame.write_text((FRAME % (width, height)).replace("page.html", inner.name), encoding="utf-8")
        dom = chrome("--window-size=1400,1000", "--allow-file-access-from-files", "--virtual-time-budget=5000", "--dump-dom", frame.as_uri())
    finally:
        inner.unlink(missing_ok=True); frame.unlink(missing_ok=True)
    seen = json.loads(html.unescape(re.search(r'<pre id="qc">(.*?)</pre>', dom, re.S).group(1)))
    assert seen["inner"] == [width, height], seen
    seen["visible_height"] = visible or height
    assert SCREEN_RULE in SCREEN_RULES, SCREEN_RULE
    seen["screen_rule"] = SCREEN_RULE
    whole = seen["cover"][1] if SCREEN_RULE == "cover_on_one_screen" else seen["text"][1]
    seen["fits_one_screen"] = whole <= seen["visible_height"] and seen["text"][0] >= 0 and seen["text"][1] <= seen["cover"][1] + 1
    return seen


def run(config: dict, minutes_word: str) -> int:
    globals().update(config)
    page, toc = (REVISE or revise)(minutes_word)
    assert "297mm" not in page and "@page:first{margin:0}" not in page
    # pass 1: where does every heading land in the PDF this tool prints?
    with tempfile.TemporaryDirectory() as folder:
        draft = pathlib.Path(folder) / "draft.pdf"
        numbered = page
        for _ in range(3):
            print_pdf(numbered, draft, PDF_ONLY_CSS)
            # The PDF itself says on which page every anchor lies (named destinations); no guessing from the text.
            listed = subprocess.run(["pdfinfo", "-dests", str(draft)], capture_output=True, text=True, check=True).stdout
            dests = {name: int(number) for number, name in re.findall(r'^\s*(\d+) \[[^\]]*\] "([^"]+)"$', listed, flags=re.M)}
            where = {ident: dests[ident] for ident, _number, _text in toc}
            again = page
            for ident, number_on_page in where.items():
                again = once(again, f'<span class="pg" data-for="{ident}"></span>', f'<span class="pg" data-for="{ident}">{number_on_page}</span>')
            if again == numbered:
                break
            numbered = again
        else:
            raise SystemExit("TOC_PAGE_NUMBERS_DO_NOT_SETTLE")
    # The page numbers belong to the PDF printed here; the page itself is shipped without them, because another
    # printer may break the pages elsewhere.
    (PACKAGE / "index.html").write_text(page, encoding="utf-8")
    print_pdf(numbered, PDF, PDF_ONLY_CSS)
    qc = {"schema": "qikvrt_publication_layout_qc_v1", "revision": VERSION,
          "subject": {"index_html_sha256": hashlib.sha256(page.encode()).hexdigest(), "pdf_sha256": hashlib.sha256(PDF.read_bytes()).hexdigest()},
          "tools": {"browser": chrome("--version").strip(), "pdf": "poppler pdfinfo, pdftotext, pdftoppm"},
          "pdf": {**cover_check(PDF), "page_1_bottom_brightness": brightness(PDF, 1, 0.9, 1.0), "toc_pages": where},
          "print_conditions": {}, "viewports": {}}
    conditions = {"shipped_page_as_it_is_first_page_with_margins": "",
                  "letter_paper": "<style>@page{size:Letter;margin:17mm 16mm 18mm}</style>",
                  "a4_wide_margins": "<style>@page{size:A4;margin:25mm}</style>",
                  "a5_paper": "<style>@page{size:A5;margin:12mm}</style>"}
    with tempfile.TemporaryDirectory() as folder:
        for name, extra in conditions.items():
            target = pathlib.Path(folder) / (name + ".pdf")
            print_pdf(page, target, extra)
            qc["print_conditions"][name] = cover_check(target)
    for name, (width, height, visible) in {"phone_portrait_390x700": (390, 700, None), "phone_small_320x568": (320, 568, None),
                                           "phone_frame_as_tall_as_the_page_390x3000": (390, 3000, 640), "phone_small_frame_as_tall_as_the_page_320x3000": (320, 3000, 520),
                                           "phone_landscape_844x390": (844, 390, None), "phone_landscape_667x375": (667, 375, None),
                                           "tablet_820x1100": (820, 1100, None)}.items():
        qc["viewports"][name] = viewport(page, width, height, visible)
    qc["verdict"] = {"cover_on_one_page_everywhere": qc["pdf"]["cover_pages"] == 1 and all(c["cover_pages"] == 1 for c in qc["print_conditions"].values()),
                     "cover_fits_one_screen_everywhere": all(v["fits_one_screen"] for v in qc["viewports"].values())}
    (PACKAGE / "LAYOUT_QC.json").write_text(json.dumps(qc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"pdf_pages": qc["pdf"]["pages"], "verdict": qc["verdict"], "toc": where}, ensure_ascii=False))
    return 0 if all(qc["verdict"].values()) else 1

