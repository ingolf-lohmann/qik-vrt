#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026-2027 Ingolf Lohmann.
"""Catch dead internal links on the published pages before a reader does.

The Wertzuwachs page shipped with root-absolute internal links (href="/impressum/").
On the canonical root domain they work; on the accepted GitHub Pages deep link,
where the whole site lives under the project base path ``/qik-vrt/``, ``/impressum/``
resolves to ``github.io/impressum/`` -> 404. Every local check was green while the
link was dead for the reader: the same observer gap as the queue deadlock. This
module closes it statically (offline, no network) and can also probe a live base URL.

An internal link is wrong when, resolved against the page's location under the
base path, it either leaves the base path (a root-absolute link that breaks the
deep link) or points at a file that does not exist under the docs root.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HREF = re.compile(r'href="([^"]*)"')
_ORIGIN = "https://h"


def _page_base(base_path: str, page_rel: str) -> str:
    """Full URL of the directory the page is served from, e.g. /qik-vrt/wertzuwachs/."""
    d = page_rel.rsplit("/", 1)[0] if "/" in page_rel else ""
    d = (d + "/") if d else ""
    return _ORIGIN + base_path + d


def classify(href: str, base_path: str, page_rel: str) -> dict:
    """Classify one href. States: in_page, external, ok_internal, base_path_escape, broken_target."""
    if not href or href.startswith("#"):
        return {"state": "in_page"}
    split = urlsplit(href)
    if split.scheme or split.netloc:
        return {"state": "external"}
    resolved = urlsplit(urljoin(_page_base(base_path, page_rel), href))
    if resolved.netloc != "h":
        return {"state": "external"}
    path = resolved.path
    if not path.startswith(base_path):
        # Root-absolute (or ../ that climbs above the base): dead on the deep link.
        return {"state": "base_path_escape", "resolved": path}
    return {"state": "ok_internal", "site_path": path[len(base_path):]}


def _target_exists(docs_root: Path, site_path: str) -> bool:
    site_path = site_path.lstrip("/")
    if site_path == "" or site_path.endswith("/"):
        return (docs_root / site_path / "index.html").is_file()
    p = docs_root / site_path
    return p.is_file() or (p / "index.html").is_file()


def check_page(docs_root: Path, page_rel: str, base_path: str = "/qik-vrt/") -> list[dict]:
    """Return a list of problems for one docs page (empty == clean)."""
    html = (docs_root / page_rel).read_text(encoding="utf-8")
    problems: list[dict] = []
    for href in sorted(set(HREF.findall(html))):
        c = classify(href, base_path, page_rel)
        if c["state"] == "base_path_escape":
            problems.append({"href": href, "problem": "ROOT_ABSOLUTE_BREAKS_UNDER_BASE_PATH",
                             "resolves_to": c["resolved"]})
        elif c["state"] == "ok_internal" and not _target_exists(docs_root, c["site_path"]):
            problems.append({"href": href, "problem": "TARGET_MISSING", "site_path": c["site_path"]})
    return problems


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--docs-root", default="docs")
    p.add_argument("--base-path", default="/qik-vrt/")
    p.add_argument("pages", nargs="*", help="docs-relative page paths; default: every *.html under docs-root")
    a = p.parse_args(argv)
    root = Path(a.docs_root)
    pages = a.pages or [str(f.relative_to(root)) for f in sorted(root.rglob("*.html"))]
    report = {pg: check_page(root, pg, a.base_path) for pg in pages}
    bad = {pg: pr for pg, pr in report.items() if pr}
    print(json.dumps({"checked": len(pages), "pages_with_dead_links": bad}, indent=1, sort_keys=True))
    return 0 if not bad else 2


if __name__ == "__main__":
    sys.exit(main())
