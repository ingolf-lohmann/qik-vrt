#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Revision 1.1.0 of the reading version (Owner, 01.01.2027, 22:31 and 22:32 MEZ): the cover no longer runs over
two pages, a table of contents, a fuller glossary in alphabetical order, and references that are cited in the
text and readable on paper.

The sources of version 1.0.0 were not delivered with the package, so this tool works on the built page: it reads
`index.html` of 1.0.0 (kept as `build/index-1.0.0.html`), applies the changes below and writes `index.html`, the
PDF and `LAYOUT_QC.json`. Needs google-chrome, pdftotext and pdftoppm (poppler). Standard library otherwise.

Usage: revise.py [minutes-of-the-listening-version]
"""
from __future__ import annotations

import hashlib
import html
import json
import pathlib
import re
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
PACKAGE = HERE.parent
SOURCE = HERE / "index-1.0.0.html"
PDF = PACKAGE / "Der_Geist_und_die_Lichtgeschwindigkeit_2027-01-01.pdf"
VERSION = "1.2.0"
TITLE = "Der Geist und die Lichtgeschwindigkeit"
BYLINE_START = "Idee und Thesen: Ingolf Lohmann."

# ---------------------------------------------------------------- content added by this revision
GLOSSARY_NEW = [
    ("Beweisprüfer", "Ein Programm, das jeden Schritt eines mathematischen Beweises mechanisch nachprüft. Es bestätigt die Folgerichtigkeit, nicht die Wahrheit der Voraussetzungen."),
    ("Datenhorizont", "Die Grenze dessen, was einen Beobachter bis jetzt als Signal erreichen konnte. Er wächst höchstens mit Lichtgeschwindigkeit."),
    ("Erkenntnishorizont", "Die Reichweite dessen, worüber wir begründete Aussagen machen. Der Text fasst ihn genauer als Inferenzhorizont und trennt ihn vom Datenhorizont."),
    ("Gewährleistungsgrad", "Das Maß, in dem eine Aussage durch Beobachtung gedeckt ist. Er nimmt mit der kausalen Entfernung von der Evidenz ab; der Text nennt das Gewährleistungsgefälle."),
    ("Inferenzhorizont", "Das Gebiet, über das ein System überhaupt Aussagen bildet. Sein Wachstum ist eine Rate und keine Bewegung; die Lichtgeschwindigkeit begrenzt es nicht."),
    ("Kosmischer Mikrowellenhintergrund", "Das Nachglühen des frühen Kosmos: Licht, das rund 380 000 Jahre nach dem Urknall frei wurde und uns heute als schwache Mikrowellenstrahlung erreicht."),
    ("Lichtjahr", "Die Strecke, die das Licht im leeren Raum in einem Jahr zurücklegt, rund 9,5 Billionen Kilometer. Ein Längenmaß, keine Zeit."),
    ("QIK-VRT", "Softwareprojekt von Ingolf Lohmann: eine durchgängig deterministische Rechenwelt, deren Verhalten von außen gemessen wird. Sie macht keine Aussage über die Natur."),
]
SOURCES = [
    ("Q1", "QIK-VRT, Arbeitsauftrag #1082: die maschinell geprüfte Beweiskette zur Erfassung; die Sätze PCI_T20 bis PCI_T24 (Erreichen ist nicht Erfassen) im Hauptstand, Stand 1. Januar 2027.",
     "https://github.com/ingolf-lohmann/qik-vrt/issues/1082"),
    ("Q2", "QIK-VRT, Physik-Release vom 22. Dezember 2026: die virtuelle, von außen gemessene Rechenwelt (Anspruch A1) und der ausdrückliche Verzicht auf jede Aussage über die Natur.",
     "https://github.com/ingolf-lohmann/qik-vrt/blob/main/docs/QIKVRT_PHYSICS_RELEASE_20261222.md"),
]
# key, entry, shown identifier, link, checked against a register or archive page on 01.01.2027
LITERATURE = [
    ("L1", "Einstein, A. (1905): Zur Elektrodynamik bewegter Körper. Annalen der Physik 322 (10) [4. Folge, Band 17], 891–921.", "doi:10.1002/andp.19053221004", "https://doi.org/10.1002/andp.19053221004", True),
    ("L2", "Minkowski, H. (1909): Raum und Zeit. Physikalische Zeitschrift 10, 104–111.", "", "", False),
    ("L3", "Penzias, A. A.; Wilson, R. W. (1965): A Measurement of Excess Antenna Temperature at 4080 Mc/s. The Astrophysical Journal 142, 419.", "doi:10.1086/148307", "https://doi.org/10.1086/148307", True),
    ("L4", "Davis, T. M.; Lineweaver, C. H. (2004): Expanding Confusion: Common Misconceptions of Cosmological Horizons and the Superluminal Expansion of the Universe. Publications of the Astronomical Society of Australia 21 (1), 97–109.", "doi:10.1071/AS03040", "https://doi.org/10.1071/AS03040", True),
    ("L5", "Gott, J. R. III; Jurić, M.; Schlegel, D. u. a. (2005): A Map of the Universe. The Astrophysical Journal 624 (2), 463–484. Vorabdruck: arXiv:astro-ph/0310571.", "doi:10.1086/428890", "https://doi.org/10.1086/428890", True),
    ("L6", "Planck Collaboration (2020): Planck 2018 results. VI. Cosmological parameters. Astronomy & Astrophysics 641, A6.", "doi:10.1051/0004-6361/201833910", "https://doi.org/10.1051/0004-6361/201833910", True),
]
SOURCE_NOTE = ("Abgerufen wurden beide Seiten am 1. Januar 2027. Der Radius des beobachtbaren Universums [L5], das Alter des Kosmos und das Freiwerden des ältesten Lichts [L6], "
               "dessen Entdeckung [L3] und die überlichtschnelle Raumausdehnung [L4] sind durch die aufgeführte Fachliteratur gedeckt. Die Aussagen zum Inneren Schwarzer Löcher und zum "
               "kosmologischen Prinzip sowie die Wegmarken der letzten Grafik (Jupitermonde 1610, Milchstraße, andere Galaxien) sind Lehrbuchwissen aus dem Gedächtnis des Sprachmodells und "
               "wurden für diesen Text nicht einzeln nachgeschlagen.")
LIT_NOTE = ("Stern: Zeitschrift, Band, Seiten und DOI wurden am 1. Januar 2027 gegen Verlags-, Register- oder Archivseiten geprüft; gelesen wurden die Arbeiten dafür nicht. "
            "Die Angabe ohne Stern [L2] stammt aus dem Gedächtnis des Sprachmodells. Die Kennungen in eckigen Klammern stehen im Text an der Stelle, die sie belegen.")
# where a reference is cited: the end of a sentence of the reading version, exactly once in the text
CITES = [
    ("Lichtjahren angeben.", ["L5"]),
    ("für jede Wirkung erklärte.", ["L1"]),
    ("dass dies die Relativitätstheorie nicht verletzt.", ["L4"]),
    ("bei ihm anzukommen.", ["L2"]),
    ("den niemand je unmittelbar sehen wird.", ["L3", "L6"]),
    ("maschinell bewiesen wurde.", ["Q1"]),
    ("weil man dort die kausale Struktur selbst in der Hand hat.", ["Q2"]),
]
CHANGES = ("Änderungen gegenüber 1.0.0: Die Titelseite bleibt in jedem Druck auf einer Seite; Inhaltsverzeichnis; Glossar erweitert und alphabetisch; "
           "Literaturverweise im Text, mit sichtbaren Kennungen; Hörfassung neu gesprochen und Satz für Satz maschinell zurückgehört. "
           "Fassung 1.2.0 vom 2. Januar 2027: Das Glossar nennt die Zahl der Sätze, auf die sich der Text beruft (sieben); die Hörfassung nannte dort fünf. "
           "Die Hörfassung ist erneut gesprochen, schwierige Sätze bis zu neunmal, und mit den unveränderten Dateien der Erkennung zurückgehört.")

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
.glossdl dt{margin-top:.9rem}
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
    # --- the glossary: merged, alphabetical
    start = body.index('<dl class="glossdl">'); end = body.index("</dl>", start) + 5
    entries = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", body[start:end])
    assert len(entries) == 10, len(entries)
    entries += [(esc(t), esc(d)) for t, d in GLOSSARY_NEW]
    entries.sort(key=lambda e: slug(e[0]))
    body = body[:start] + '<dl class="glossdl">' + "".join(f"<dt>{t}</dt><dd>{d}</dd>" for t, d in entries) + "</dl>" + body[end:]
    # --- sources and literature: keyed, with identifiers that can be read on paper
    start = body.index('<h2 class="plain">Quellen</h2>'); end = body.index('<section class="end">')
    refs = ('<h2 class="plain">Quellen</h2>\n<ol class="refs">'
            + "".join(f'<li id="ref-{k}"><span class="k">[{k}]</span><span>{esc(t)}<span class="u"><a href="{u}">{esc(u)}</a></span></span></li>' for k, t, u in SOURCES)
            + f'</ol>\n<p class="note">{esc(SOURCE_NOTE)}</p>\n<h2 class="plain">Literatur</h2>\n<ol class="refs">'
            + "".join(f'<li id="ref-{k}"><span class="k">[{k}]</span><span>{esc(t)}{" *" if ok else ""}'
                      + (f'<span class="u"><a href="{u}">{esc(shown)}</a></span>' if u else "") + "</span></li>" for k, t, shown, u, ok in LITERATURE)
            + f'</ol>\n<p class="note">{esc(LIT_NOTE)}</p>\n')
    body = body[:start] + refs + body[end:]
    # --- 1.2.0: the glossary says how many theorems the text relies on
    body = once(body, "bewiesen in den Sätzen PCI_T20 bis PCI_T24.", "bewiesen in sieben Sätzen, PCI_T20 bis PCI_T24 mit T20a und T22a.")
    # --- the end matter
    body = once(body, "Essay, Version 1.0.0 vom 1. Januar 2027.</p>", f"Essay, Version {VERSION} vom 1. Januar 2027.</p><p><b>Fassung:</b> {esc(CHANGES)}</p>")
    body = re.sub(r"vorgelesen in rund [a-zäöüß]+ Minuten", f"vorgelesen in rund {minutes_word} Minuten", body, count=1)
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
    with tempfile.TemporaryDirectory() as folder:
        source = pathlib.Path(folder) / "page.html"
        source.write_text(page.replace("</head>", extra_head + "</head>", 1), encoding="utf-8")
        chrome("--no-pdf-header-footer", "--virtual-time-budget=6000", f"--print-to-pdf={target}", source.as_uri())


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
            "summary_not_on_page_1": "zusammenfassung" not in first, "byline_on_page_2": key(BYLINE_START) in second,
            "page_2_starts_with_summary": second.startswith("zusammenfassung"), "page_2_top_brightness": brightness(pdf, 2, 0.0, 0.12),
            "cover_pages": 1 if (key(TITLE) in first and key(BYLINE_START) in first and "zusammenfassung" not in first
                                 and key(BYLINE_START) not in second and second.startswith("zusammenfassung") and brightness(pdf, 2, 0.0, 0.12) > 200) else 2}


MEASURE = """<script>addEventListener('load',()=>{const c=document.querySelector('.cover'),i=c.querySelector('.in');
const r=e=>{const b=e.getBoundingClientRect();return [Math.round(b.top),Math.round(b.bottom)]};
parent.postMessage(JSON.stringify({inner:[innerWidth,innerHeight],cover:r(c),text:r(i)}),'*')});</script>"""
FRAME = """<!DOCTYPE html><html><body style="margin:0"><iframe style="width:%dpx;height:%dpx;border:0" src="page.html"></iframe>
<script>addEventListener('message',e=>{const p=document.createElement('pre');p.id='qc';p.textContent=e.data;document.body.appendChild(p)})</script></body></html>"""


def viewport(page: str, width: int, height: int, visible: int | None = None) -> dict:
    """The page in a frame of exactly this size, as an app shows it. `visible` is what a phone screen shows of a
    frame that is as tall as the page itself; there the cover must still fit one screen."""
    with tempfile.TemporaryDirectory() as folder:
        (pathlib.Path(folder) / "page.html").write_text(page.replace("</body>", MEASURE + "</body>", 1), encoding="utf-8")
        frame = pathlib.Path(folder) / "frame.html"
        frame.write_text(FRAME % (width, height), encoding="utf-8")
        dom = chrome("--window-size=1400,1000", "--allow-file-access-from-files", "--virtual-time-budget=5000", "--dump-dom", frame.as_uri())
    seen = json.loads(html.unescape(re.search(r'<pre id="qc">(.*?)</pre>', dom, re.S).group(1)))
    assert seen["inner"] == [width, height], seen
    seen["visible_height"] = visible or height
    seen["fits_one_screen"] = seen["cover"][1] <= seen["visible_height"] and seen["text"][0] >= 0 and seen["text"][1] <= seen["cover"][1] + 1
    return seen


def main() -> int:
    minutes_word = sys.argv[1] if len(sys.argv) > 1 else "elf"
    page, toc = revise(minutes_word)
    assert "297mm" not in page and "@page:first{margin:0}" not in page
    # pass 1: where does every heading land in the PDF this tool prints?
    with tempfile.TemporaryDirectory() as folder:
        draft = pathlib.Path(folder) / "draft.pdf"
        numbered = page
        for _ in range(3):
            print_pdf(numbered, draft, PDF_ONLY_CSS)
            raw = pages_of(draft)
            lines = [[key(line) for line in text.splitlines()] for text in raw]
            where = {}
            for ident, number, text in toc:
                needle = key(html.unescape(re.sub(r"<[^>]+>", "", text)))
                # a heading is a line of its own; only a long one may be broken over two lines ("Fachliteratur" is no heading)
                where[ident] = next(n for n in range(3, len(raw) + 1)
                                    if needle in lines[n - 1] or (len(needle) > 30 and needle in key(raw[n - 1])))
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


if __name__ == "__main__":
    sys.exit(main())
