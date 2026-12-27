#!/usr/bin/env python3
# SPDX-License-Identifier: CC-BY-NC-ND-4.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT PDF link conformance checker (read-only, stdlib-only).

Convention (docs/QIKVRT_PDF_LINK_CONVENTION.md): every external URL that a
published LaTeX source (.tex) references via \\href or \\url MUST be present as
a real clickable /Link -> /URI annotation in the sibling compiled .pdf, so that
a reader clicking the reference lands on that URL in a browser.

This module reads only. It never compiles, edits or writes documents. It uses
only the Python standard library (re, zlib) so it runs in CI without extra
packages: PDF cross-reference/object streams are usually Flate-compressed, so
the extractor inflates every stream and scans the inflated bytes for /URI.

Exit code 0 = all referenced URLs are clickable in their PDF; 1 = a gap.
"""
from __future__ import annotations

import os
import re
import sys
import zlib

# Directory tree whose .tex/.pdf pairs are governed by the convention.
DEFAULT_ROOTS = ("docs/publications",)

_HREF_RE = re.compile(r"\\href\s*\{([^}]*)\}")
_URL_RE = re.compile(r"\\url\s*\{([^}]*)\}")
_STREAM_RE = re.compile(rb"stream\r?\n")
_URI_KEY_RE = re.compile(rb"/URI\s*")
# LaTeX escapes of special characters that occur inside URL arguments; the
# backslash is typographic only and is not part of the address.
_TEX_URL_ESCAPE_RE = re.compile(r"\\([&%#_~${}])")
_HTTP_RE = re.compile(r"^https?://", re.IGNORECASE)
# LaTeX macro parameters (#1..#9) appear inside \newcommand bodies such as
# \newcommand{\doi}[1]{\href{https://doi.org/#1}{doi:#1}}; they are templates,
# not real URLs, and must not be mistaken for a referenced address.
_MACRO_PARAM_RE = re.compile(r"#[1-9]")


def tex_referenced_urls(tex_path: str) -> list[str]:
    """Return the external http(s) URLs a .tex references via \\href/\\url."""
    with open(tex_path, "r", encoding="utf-8") as fh:
        src = fh.read()
    urls: list[str] = []
    for target in _HREF_RE.findall(src) + _URL_RE.findall(src):
        target = _TEX_URL_ESCAPE_RE.sub(r"\1", target.strip())
        if _HTTP_RE.match(target) and not _MACRO_PARAM_RE.search(target):
            urls.append(target)
    # Stable de-duplication.
    seen: set[str] = set()
    out: list[str] = []
    for u in urls:
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def _read_pdf_string(buf: bytes, i: int) -> str | None:
    """Parse a PDF literal string beginning at buf[i] == b'(' per PDF 32000.

    Handles escaped parentheses (\\( \\)), escaped backslash (\\\\),
    backslash line-continuations, and balanced unescaped parentheses. Returns
    the decoded text, or None if buf[i] is not the start of a literal string.
    """
    if i >= len(buf) or buf[i:i + 1] != b"(":
        return None
    out = bytearray()
    depth = 1
    j = i + 1
    n = len(buf)
    while j < n:
        c = buf[j]
        if c == 0x5C:  # backslash
            if j + 1 >= n:
                break
            nxt = buf[j + 1]
            if nxt in (0x28, 0x29, 0x5C):  # ( ) \
                out.append(nxt)
                j += 2
                continue
            if nxt in (0x0A, 0x0D):  # line continuation
                j += 2
                continue
            # Other escapes (\n, \t, octal, ...) are irrelevant to URL text.
            out.append(nxt)
            j += 2
            continue
        if c == 0x28:  # nested (
            depth += 1
            out.append(c)
            j += 1
            continue
        if c == 0x29:  # )
            depth -= 1
            if depth == 0:
                return out.decode("latin1")
            out.append(c)
            j += 1
            continue
        out.append(c)
        j += 1
    return out.decode("latin1")


def pdf_link_uris(pdf_path: str) -> set[str]:
    """Return the set of /URI targets of link annotations in the PDF.

    Scans both raw bytes and every inflatable (FlateDecode) stream, so it works
    for modern PDFs that pack annotations into compressed object streams.
    """
    with open(pdf_path, "rb") as fh:
        data = fh.read()
    found: set[str] = set()

    def _collect(buf: bytes) -> None:
        for m in _URI_KEY_RE.finditer(buf):
            s = _read_pdf_string(buf, m.end())
            if s is not None:
                found.add(s)

    _collect(data)
    for m in _STREAM_RE.finditer(data):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        chunk = data[start:end]
        for candidate in (chunk, chunk.rstrip(b"\r\n")):
            try:
                _collect(zlib.decompress(candidate))
            except zlib.error:
                continue
            else:
                break
    return found


def check_pair(tex_path: str) -> list[str]:
    """Return a list of problems for one .tex and its sibling .pdf (empty = ok)."""
    problems: list[str] = []
    urls = tex_referenced_urls(tex_path)
    if not urls:
        return problems  # Nothing to guarantee.
    pdf_path = tex_path[:-4] + ".pdf"
    if not os.path.exists(pdf_path):
        # The convention binds the delivered PDF artifact. A .tex without a
        # sibling PDF (e.g. an \input sub-file of a multi-file manuscript, or a
        # source kept without an in-repo compiled PDF) has no PDF to govern and
        # is out of scope here, not a violation.
        return problems
    present = pdf_link_uris(pdf_path)
    for u in urls:
        if u not in present:
            problems.append(f"{pdf_path}: URL not clickable (missing /Link->/URI): {u}")
    return problems


def iter_tex(roots: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for root in roots:
        if not os.path.isdir(root):
            continue
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if name.endswith(".tex"):
                    out.append(os.path.join(dirpath, name))
    return sorted(out)


def main(argv: list[str]) -> int:
    roots = tuple(argv[1:]) if len(argv) > 1 else DEFAULT_ROOTS
    tex_files = iter_tex(roots)
    all_problems: list[str] = []
    checked = 0
    for tex in tex_files:
        probs = check_pair(tex)
        pdf_path = tex[:-4] + ".pdf"
        if tex_referenced_urls(tex) and os.path.exists(pdf_path):
            checked += 1
        all_problems.extend(probs)
    if all_problems:
        for p in all_problems:
            print("FAIL " + p)
        print(f"PDF link check: {len(all_problems)} problem(s) across {checked} linked document(s)")
        return 1
    print(f"PASS PDF link check: {checked} linked document(s), all referenced URLs clickable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
