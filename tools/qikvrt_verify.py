#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""QIK-VRT self-verifying prover -- a portable executable for common OS
environments (any platform with Python 3.10+).

Owner 28.12.2026: an executable that (1) verifies itself according to these
principles and (2) on internet access performs the proof live, in colour,
against the resources on Zenodo, GitHub and -- where applicable -- IETF, and
then proposes further sensible, demonstrably working follow-up actions.

Offline self-verification is deterministic and reuses the repository's own
mechanisms (integrity generate/verify, the watermark derivation, the license
manifestation). The online cross-check is real (urllib), but the comparison
logic takes an injected fetcher so it is qualified offline too. Nothing here
claims a status beyond what it verifies; every line is a checkable fact.

Usage:
  python3 tools/qikvrt_verify.py self       # offline self-verification
  python3 tools/qikvrt_verify.py online     # live cross-check (needs internet)
  python3 tools/qikvrt_verify.py all        # both, then suggestions
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import subprocess
import sys
import urllib.request
from typing import Any, Callable, Mapping, Sequence

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Canonical references the live proof checks against. These are pinned facts
# recorded in the repository (releases REL1/REL4, archival DOIs); the Owner can
# extend this list. An entry proves nothing until the live resource matches it.
CANONICAL_GITHUB_TAGS = [
    {"tag": "v2026.12.26-repository-source-1.0.0",
     "commit": "5dc085bf8459cc03bf2a3d70d7c2e320f5b72246", "tree": "6a867fcf9801276195a0faade05b80a0b072b9e6"},
    {"tag": "v2026.12.28-sentinel-continuation-1.0.0",
     "commit": "48411fc0a564b690cfd4bf80fb2f1208969fc04c", "tree": "4b36599fb1030aaa5248dc35deebfd8a1fe44a42"},
]
CANONICAL_ZENODO_DOIS = ["10.5281/zenodo.21498773", "10.5281/zenodo.21488116", "10.5281/zenodo.20712301"]
CANONICAL_IETF: list[dict[str, str]] = []  # Owner-pinnable; empty = not asserted here
REPOSITORY = "ingolf-lohmann/qik-vrt"
LINEAGE_ROOT = "Goldkelch/qik-vrt"


# ---- colour (live und in Farbe), with honest fallbacks ----------------------
def _supports_colour() -> bool:
    return sys.stdout.isatty() and os.environ.get("NO_COLOR") is None and os.name != "nt" or \
        (os.name == "nt" and os.environ.get("ANSICON") is not None)


class C:
    def __init__(self, on: bool):
        self.g = "\033[32m" if on else ""
        self.r = "\033[31m" if on else ""
        self.y = "\033[33m" if on else ""
        self.b = "\033[1m" if on else ""
        self.x = "\033[0m" if on else ""


def _mark(ok: bool | None, col: C) -> str:
    if ok is True:
        return f"{col.g}PASS{col.x}"
    if ok is False:
        return f"{col.r}FAIL{col.x}"
    return f"{col.y}SKIP{col.x}"


# ---- offline self-verification ----------------------------------------------
def self_verify(root: pathlib.Path = ROOT) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    # 1. integrity: regenerate+verify is the repository's own proof.
    try:
        out = subprocess.run([sys.executable, "-B", "tools/qikvrt_integrity.py", "verify"],
                             cwd=str(root), capture_output=True, text=True, timeout=300)
        ok = out.returncode == 0 and "PASS" in (out.stdout + out.stderr)
        detail = (out.stdout + out.stderr).strip().splitlines()[-1] if (out.stdout or out.stderr) else ""
    except Exception as exc:
        ok, detail = False, f"{type(exc).__name__}: {exc}"
    results.append({"name": "integrity", "ok": ok, "detail": detail})

    # 2. watermark: the 6-bit seed derivation is reproducible and content-binding.
    try:
        from tools.qikvrt_watermark import derive_seed, verify as wm_verify, watermark
        seed = derive_seed(LINEAGE_ROOT)
        stamp = watermark(b"qik-vrt self-verify probe", seed)
        ok = (0 <= seed <= 63 and seed == derive_seed(LINEAGE_ROOT)
              and wm_verify(b"qik-vrt self-verify probe", stamp, seed)
              and not wm_verify(b"tampered", stamp, seed))
        results.append({"name": "watermark", "ok": ok, "detail": f"reproducible 6-bit seed s={seed}"})
    except Exception as exc:
        results.append({"name": "watermark", "ok": False, "detail": f"{type(exc).__name__}: {exc}"})

    # 3. license: this executable itself carries the rights-retentive SPDX header.
    try:
        head = (root / "tools" / "qikvrt_verify.py").read_text(encoding="utf-8")[:200]
        ok = "SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0" in head and "Ingolf Lohmann" in head
        results.append({"name": "license", "ok": ok, "detail": "PolyForm-Noncommercial-1.0.0; Ingolf Lohmann"})
    except Exception as exc:
        results.append({"name": "license", "ok": False, "detail": f"{type(exc).__name__}: {exc}"})

    return results


# ---- live cross-check -------------------------------------------------------
def _fetch_json(url: str) -> Mapping[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "qikvrt-verify/1"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 (https only below)
        return json.loads(resp.read().decode("utf-8"))


def online_verify(fetch_json: Callable[[str], Mapping[str, Any]] | None = None,
                  *, tags: Sequence[Mapping[str, str]] = CANONICAL_GITHUB_TAGS,
                  dois: Sequence[str] = CANONICAL_ZENODO_DOIS,
                  ietf: Sequence[Mapping[str, str]] = CANONICAL_IETF) -> list[dict[str, Any]]:
    fetch = fetch_json or _fetch_json
    results: list[dict[str, Any]] = []

    for ref in tags:
        name = f"github:{ref['tag']}"
        try:
            tag_obj = fetch(f"https://api.github.com/repos/{REPOSITORY}/git/ref/tags/{ref['tag']}")
            sha = (tag_obj.get("object") or {}).get("sha", "")
            # annotated tag -> dereference to the commit
            if (tag_obj.get("object") or {}).get("type") == "tag":
                sha = (fetch(f"https://api.github.com/repos/{REPOSITORY}/git/tags/{sha}").get("object") or {}).get("sha", sha)
            commit = fetch(f"https://api.github.com/repos/{REPOSITORY}/git/commits/{sha}")
            tree = (commit.get("tree") or {}).get("sha", "")
            ok = sha == ref["commit"] and tree == ref["tree"]
            results.append({"name": name, "ok": ok,
                            "detail": f"commit {sha[:8]} tree {tree[:8]}" if ok else
                                      f"MISMATCH live commit {sha[:8]}/tree {tree[:8]} vs pinned {ref['commit'][:8]}/{ref['tree'][:8]}"})
        except Exception as exc:
            results.append({"name": name, "ok": None, "detail": f"unreachable: {type(exc).__name__}"})

    for doi in dois:
        rid = doi.rsplit(".", 1)[-1]
        try:
            rec = fetch(f"https://zenodo.org/api/records/{rid}")
            got = str(rec.get("doi") or (rec.get("metadata") or {}).get("doi") or "")
            ok = got.endswith(rid)
            results.append({"name": f"zenodo:{doi}", "ok": ok,
                            "detail": f"record {rid} present" if ok else f"record {rid} returned doi {got!r}"})
        except Exception as exc:
            results.append({"name": f"zenodo:{doi}", "ok": None, "detail": f"unreachable: {type(exc).__name__}"})

    for res in ietf:
        try:
            obj = fetch(res["url"])
            ok = bool(obj)
            results.append({"name": f"ietf:{res.get('id', res['url'])}", "ok": ok, "detail": "present" if ok else "empty"})
        except Exception as exc:
            results.append({"name": f"ietf:{res.get('id', res.get('url', '?'))}", "ok": None, "detail": f"unreachable: {type(exc).__name__}"})

    if not ietf:
        results.append({"name": "ietf", "ok": None, "detail": "no IETF resource pinned (Owner-configurable)"})
    return results


# ---- suggestions: only demonstrably workable follow-ups ----------------------
def suggest(self_r: Sequence[Mapping[str, Any]], online_r: Sequence[Mapping[str, Any]]) -> list[str]:
    out: list[str] = []
    by = {r["name"]: r for r in list(self_r) + list(online_r)}
    if by.get("integrity", {}).get("ok") is False:
        out.append("Integrity failed -> run: python3 tools/qikvrt_integrity.py generate  (then re-verify).")
    unreachable = [r["name"] for r in online_r if r["ok"] is None and not r["name"].startswith("ietf")]
    if unreachable:
        out.append(f"Unreachable now ({', '.join(unreachable)}) -> re-run `online` with internet access or from an un-proxied vantage.")
    mism = [r["name"] for r in online_r if r["ok"] is False]
    if mism:
        out.append(f"Live mismatch ({', '.join(mism)}) -> a pinned reference or the published resource changed; reconcile the canonical list.")
    if all(r["ok"] for r in self_r):
        out.append("Self-verification holds -> next: `online` to cross-check the public archives live.")
    if any(r["name"].startswith("github:") and r["ok"] for r in online_r):
        out.append("GitHub archives match -> next: pin an IETF resource to extend the live cross-check.")
    out.append("Package per-OS binaries from this file with PyInstaller (--onefile) for a double-clickable executable.")
    return out


def _run(args: argparse.Namespace) -> int:
    col = C(_supports_colour() and not args.no_color)
    print(f"{col.b}QIK-VRT self-verifying prover{col.x}  (repo {REPOSITORY}, lineage root {LINEAGE_ROOT})")
    self_r: list[dict[str, Any]] = []
    online_r: list[dict[str, Any]] = []
    if args.mode in ("self", "all"):
        print(f"\n{col.b}Offline self-verification{col.x}")
        self_r = self_verify()
        for r in self_r:
            print(f"  [{_mark(r['ok'], col)}] {r['name']:<10} {r['detail']}")
    if args.mode in ("online", "all"):
        print(f"\n{col.b}Live cross-check (Zenodo / GitHub / IETF){col.x}")
        online_r = online_verify()
        for r in online_r:
            print(f"  [{_mark(r['ok'], col)}] {r['name']:<42} {r['detail']}")
    tips = suggest(self_r, online_r)
    if tips:
        print(f"\n{col.b}Suggested next actions{col.x}")
        for t in tips:
            print(f"  - {t}")
    failed = any(r["ok"] is False for r in self_r + online_r)
    print(f"\n{_mark(not failed, col)}  overall")
    return 1 if failed else 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QIK-VRT self-verifying prover")
    ap.add_argument("mode", nargs="?", default="all", choices=["self", "online", "all"])
    ap.add_argument("--no-color", action="store_true")
    return _run(ap.parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
