#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Werkstattstand vom 29.12.2026: erwartet die Arbeitsordner site/, hsite/ und fonts/ neben sich (siehe README.md).
"""Packages the article and listening version as self-contained files (fonts embedded, no third-party requests)."""
import base64, re, sys, urllib.request, hashlib
from pathlib import Path
ROOT = Path(__file__).parent
OUT = Path(sys.argv[1])
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"}

def get(url):
    cache = ROOT / "fonts" / hashlib.sha1(url.encode()).hexdigest()
    if not cache.exists():
        cache.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read())
    return cache.read_bytes()

def embed_fonts(html):
    m = re.search(r'<link rel="preconnect"[^>]*>\s*<link href="(https://fonts\.googleapis\.com/[^"]+)" rel="stylesheet">', html)
    css = get(m.group(1).replace("&amp;", "&")).decode()
    faces = []
    for comment, block in re.findall(r"/\* ([a-z-]+) \*/\s*(@font-face \{[^}]+\})", css):
        if comment != "latin":
            continue
        url = re.search(r"url\((https://[^)]+\.woff2)\)", block).group(1)
        data = base64.b64encode(get(url)).decode()
        faces.append(block.replace(url, f"data:font/woff2;base64,{data}"))
    assert faces
    return html.replace(m.group(0), "<style>\n" + "\n".join(faces) + "\n</style>"), len(faces)

PRINT = """<style>
@media print{@page{size:A4;margin:16mm 14mm}body{font-size:10.5pt}
.year{font-size:4.4rem;height:auto;margin-bottom:.2rem}.dia,.photo,.pull,.duo .photo{break-inside:avoid}h2,.year{break-after:avoid}.sec{margin-top:2.2rem}
.hero,.photo,.duo{-webkit-print-color-adjust:exact;print-color-adjust:exact}a{text-decoration:none}}
</style>
</head>"""

for src, dst in ((ROOT / "site/index.html", "index.html"), (ROOT / "hsite/index.html", "hoerfassung.html")):
    html = src.read_text(encoding="utf-8")
    html = re.sub(r'<meta name="claude:search"[^>]*>\n', "", html)
    html, n = embed_fonts(html)
    assert "fonts.googleapis" not in html and "gstatic" not in html
    html = html.replace("</head>", PRINT, 1)
    if dst == "index.html":
        html = html.replace('<p class="by">', '<p class="by" style="margin-bottom:.5rem">', 1).replace(
            "Lesezeit etwa 13 Minuten</p>", 'Lesezeit etwa 13 Minuten</p>\n<p class="by" style="margin-top:0"><a href="hoerfassung.html">Zur Hörfassung (34 Minuten)</a></p>', 1)
    else:
        html = html.replace('<p class="eyebrow">Hörfassung</p>', '<p class="eyebrow">Hörfassung · <a href="index.html" style="color:inherit">zur Lesefassung</a></p>', 1)
    (OUT / dst).write_text(html, encoding="utf-8")
    print(dst, len(html.encode()), "fonts", n)
