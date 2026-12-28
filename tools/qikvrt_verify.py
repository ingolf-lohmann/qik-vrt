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
  python3 tools/qikvrt_verify.py megast-full --tos etos192de.img --outdir ../st-run
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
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


# ---- native runtime concretisation (Mega ST and other architectures) --------
# The same C90 witness is compiled per architecture and run (under an emulator
# where needed); it witnesses the reproducible 6-bit watermark seed natively.
WITNESS = "src/cloud_transputer/m68k_watermark_witness.c"
CFLAGS = ["-std=c90", "-pedantic-errors", "-Wall", "-Wextra", "-Werror", "-O2"]
# Scope is stated honestly: user-mode ISA emulation (qemu-user) runs a Linux
# process for another CPU; it proves the MC68000/PowerPC/SPARC INSTRUCTION SET,
# NOT a full machine with its operating system (a full Mega ST system with TOS,
# or Solaris on SPARC, is a separate, heavier proof -- see MEGAST_FULL_SYSTEM).
NATIVE_TARGETS = [
    {"name": "megast-m68k", "cc": ["m68k-linux-gnu-gcc", "-m68000", "-static"], "run": ["qemu-m68k"],
     "arch": "MC68000_FAMILY", "scope": "MC68000 ISA (user-mode qemu); full Mega ST+TOS system = separate proof"},
    {"name": "powerpc", "cc": ["powerpc-linux-gnu-gcc", "-static"], "run": ["qemu-ppc"],
     "arch": "NON_M68K", "scope": "PowerPC ISA (user-mode qemu)"},
    {"name": "sparc64", "cc": ["sparc64-linux-gnu-gcc", "-static"], "run": ["qemu-sparc64"],
     "arch": "NON_M68K", "scope": "SPARC V9 ISA (user-mode qemu); NOT Solaris OS"},
    {"name": "native", "cc": ["cc"], "run": [], "arch": None, "scope": "this host natively"},
]
_SEED_RE = re.compile(r"WATERMARK_SEED_6BIT=(\d+)")


def _toolchain_present(target: Mapping[str, Any]) -> bool:
    bins = [target["cc"][0]] + ([target["run"][0]] if target["run"] else [])
    return all(shutil.which(b) for b in bins)


def _build_run(target: Mapping[str, Any], root: pathlib.Path) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as folder:
        out = str(pathlib.Path(folder) / "witness")
        b = subprocess.run([*target["cc"], *CFLAGS, str(root / WITNESS), "-o", out],
                           capture_output=True, text=True, timeout=180)
        if b.returncode:
            return False, "BUILD_FAILED: " + b.stderr[-200:]
        r = subprocess.run([*target["run"], out], capture_output=True, text=True, timeout=60)
        return r.returncode == 0, r.stdout


def native_verify(build_run: Callable[[Mapping[str, Any], pathlib.Path], tuple[bool, str]] | None = None,
                  *, targets: Sequence[Mapping[str, Any]] = NATIVE_TARGETS, only: str | None = None,
                  root: pathlib.Path = ROOT) -> list[dict[str, Any]]:
    """Build and run the witness on each target; PASS iff it ran and the natively
    witnessed 6-bit seed equals the reproducible Python derivation. Missing
    toolchain is SKIP, never a false PASS."""
    runner = build_run or _build_run
    try:
        from tools.qikvrt_watermark import derive_seed
        expected = derive_seed(LINEAGE_ROOT)
    except Exception as exc:
        return [{"name": "native", "ok": False, "detail": f"seed derivation failed: {exc}"}]
    results: list[dict[str, Any]] = []
    for t in targets:
        if only and t["name"] != only:
            continue
        if build_run is None and not _toolchain_present(t):
            results.append({"name": f"run:{t['name']}", "ok": None, "detail": f"toolchain absent ({t['cc'][0]})"})
            continue
        try:
            ran, output = runner(t, root)
        except Exception as exc:
            results.append({"name": f"run:{t['name']}", "ok": None, "detail": f"unavailable: {type(exc).__name__}"})
            continue
        m = _SEED_RE.search(output or "")
        seed = int(m.group(1)) if m else None
        arch_ok = (t["arch"] is None) or (f"ARCH={t['arch']}" in (output or ""))
        ok = bool(ran and seed == expected and arch_ok)
        results.append({"name": f"run:{t['name']}", "ok": ok,
                        "detail": f"independently derived seed s={seed} == python {expected}; {t.get('scope','')}" if ok
                                  else f"seed={seed} expected={expected} ran={ran} arch_ok={arch_ok}"})
    return results


# ---- installer: make the verifier available across target platforms ---------
# The verifier is also an installer: on each target platform it detects the
# package manager and provisions exactly what a verification tier needs, so the
# native and full-system proofs can run there. It plans by default and only
# changes the system with explicit --apply (the user runs it on their own host).
_PKG_MANAGERS = ["apt-get", "brew", "dnf", "pacman", "pkg", "winget", "choco"]
COMPONENTS: dict[str, dict[str, Any]] = {
    "qemu-user":      {"bins": ["qemu-m68k"], "pkgs": {"apt-get": "qemu-user", "brew": "qemu", "dnf": "qemu-user", "pacman": "qemu-user-static", "pkg": "qemu"}},
    "cross-m68k":     {"bins": ["m68k-linux-gnu-gcc"], "pkgs": {"apt-get": "gcc-m68k-linux-gnu"}},
    "cross-powerpc":  {"bins": ["powerpc-linux-gnu-gcc"], "pkgs": {"apt-get": "gcc-powerpc-linux-gnu"}},
    "cross-sparc64":  {"bins": ["sparc64-linux-gnu-gcc"], "pkgs": {"apt-get": "gcc-sparc64-linux-gnu"}},
    "hatari":         {"bins": ["hatari"], "pkgs": {"apt-get": "hatari", "brew": "hatari", "dnf": "hatari", "pacman": "hatari"}},
    "mtools":         {"bins": ["mformat", "mmd", "mcopy", "mtype"], "pkgs": {"apt-get": "mtools", "brew": "mtools", "dnf": "mtools", "pacman": "mtools"}},
}
TIERS: dict[str, list[str]] = {
    "self": [],                                                     # only Python; always available
    "native": ["qemu-user", "cross-m68k", "cross-powerpc", "cross-sparc64"],
    "megast-full": ["hatari", "cross-m68k", "mtools"],  # + etos192de.img
}


def detect_platform() -> dict[str, Any]:
    pm = next((m for m in _PKG_MANAGERS if shutil.which(m)), None)
    return {"system": platform.system(), "machine": platform.machine(),
            "python": platform.python_version(), "pkg_manager": pm}


def provision_plan(tier: str, plat: Mapping[str, Any]) -> list[dict[str, Any]]:
    pm = plat.get("pkg_manager")
    plan: list[dict[str, Any]] = []
    for comp in TIERS.get(tier, []):
        spec = COMPONENTS[comp]
        present = all(shutil.which(b) for b in spec["bins"])
        pkg = spec["pkgs"].get(pm) if pm else None
        if present:
            cmd = None
        elif pkg and pm == "apt-get":
            cmd = f"sudo apt-get install -y {pkg}"
        elif pkg:
            cmd = f"{pm} install {pkg}"
        else:
            cmd = f"manual: no packaged install known for {comp} on {plat.get('system')}/{pm or 'no-pkg-manager'}"
        plan.append({"component": comp, "present": present, "install": cmd})
    return plan


def install(tier: str = "native", apply: bool = False, plat: Mapping[str, Any] | None = None) -> int:
    plat = plat or detect_platform()
    col = C(_supports_colour())
    print(f"{col.b}QIK-VRT verifier/installer{col.x}  host={plat['system']}/{plat['machine']} "
          f"python={plat['python']} pkg={plat['pkg_manager'] or 'none'}")
    tiers = ["native", "megast-full"] if tier == "all" else [tier]
    missing_applied_ok = True
    for tr in tiers:
        print(f"\n{col.b}tier {tr}{col.x}")
        for row in provision_plan(tr, plat):
            if row["present"]:
                print(f"  [{col.g}have{col.x}] {row['component']}")
                continue
            print(f"  [{col.y}need{col.x}] {row['component']:<14} -> {row['install']}")
            if apply and isinstance(row["install"], str) and row["install"].startswith("sudo apt-get"):
                r = subprocess.run(row["install"].split(), capture_output=True, text=True)
                ok = r.returncode == 0 and all(shutil.which(b) for b in COMPONENTS[row["component"]]["bins"])
                print(f"        {'applied: ' + _mark(ok, col)}")
                missing_applied_ok = missing_applied_ok and ok
            elif apply:
                print(f"        {col.y}not auto-applied here{col.x} (run the command yourself on {plat['system']})")
    if "megast-full" in tiers:
        from tools.qikvrt_megast import ROM_SHA256, ROM_URL
        print(f"\n  EmuTOS 1.4: extract etos192de.img from {ROM_URL}\n  SHA-256 {ROM_SHA256}")
    return 0 if (not apply or missing_applied_ok) else 1


# ---- universal on-demand package/build management ---------------------------
# From the Linux base (cross toolchains) and the Mega ST base, any target is
# provided on demand: ensure its toolchain, build the native witness, verify it.
BUILD_TARGETS: dict[str, dict[str, Any]] = {
    "linux-x86_64":        {"cc": ["cc"], "flags": [], "run": [], "pkg": None, "ext": ""},
    "linux-x86_64-static": {"cc": ["cc"], "flags": ["-static"], "run": [], "pkg": None, "ext": ""},
    "linux-aarch64":       {"cc": ["aarch64-linux-gnu-gcc"], "flags": ["-static"], "run": ["qemu-aarch64"], "pkg": "gcc-aarch64-linux-gnu", "ext": ""},
    "linux-riscv64":       {"cc": ["riscv64-linux-gnu-gcc"], "flags": ["-static"], "run": ["qemu-riscv64"], "pkg": "gcc-riscv64-linux-gnu", "ext": ""},
    "linux-armhf":         {"cc": ["arm-linux-gnueabihf-gcc"], "flags": ["-static"], "run": ["qemu-arm"], "pkg": "gcc-arm-linux-gnueabihf", "ext": ""},
    "linux-mips":          {"cc": ["mips-linux-gnu-gcc"], "flags": ["-static"], "run": ["qemu-mips"], "pkg": "gcc-mips-linux-gnu", "ext": ""},
    "linux-s390x":         {"cc": ["s390x-linux-gnu-gcc"], "flags": ["-static"], "run": ["qemu-s390x"], "pkg": "gcc-s390x-linux-gnu", "ext": ""},
    "windows-x86_64":      {"cc": ["x86_64-w64-mingw32-gcc"], "flags": [], "run": [], "pkg": "gcc-mingw-w64-x86-64", "ext": ".exe"},
    "megast-m68k":         {"cc": ["m68k-linux-gnu-gcc"], "flags": ["-m68000", "-static"], "run": ["qemu-m68k"], "pkg": "gcc-m68k-linux-gnu", "ext": ""},
    "powerpc":             {"cc": ["powerpc-linux-gnu-gcc"], "flags": ["-static"], "run": ["qemu-ppc"], "pkg": "gcc-powerpc-linux-gnu", "ext": ""},
    "sparc64":             {"cc": ["sparc64-linux-gnu-gcc"], "flags": ["-static"], "run": ["qemu-sparc64"], "pkg": "gcc-sparc64-linux-gnu", "ext": ""},
    "macos-x86_64":        {"cc": ["clang"], "flags": [], "run": [], "pkg": None, "ext": "", "needs_sdk": "Apple SDK/osxcross -- build on a Mac; not producible here"},
}


def provide(target: str, outdir: pathlib.Path, *, apply_install: bool = False, root: pathlib.Path = ROOT) -> dict[str, Any]:
    """On-demand: ensure the target's toolchain, build the native witness, verify
    it. The universal package manager's unit of work for one target."""
    t = BUILD_TARGETS.get(target)
    if t is None:
        return {"target": target, "ok": False, "detail": "unknown target"}
    if t.get("needs_sdk"):
        return {"target": target, "ok": None, "detail": t["needs_sdk"]}
    if not shutil.which(t["cc"][0]):
        if apply_install and t.get("pkg") and shutil.which("apt-get"):
            subprocess.run(["sudo", "apt-get", "install", "-y", t["pkg"]], capture_output=True, text=True)
        if not shutil.which(t["cc"][0]):
            cmd = f"sudo apt-get install -y {t['pkg']}" if t.get("pkg") else "install the target toolchain"
            return {"target": target, "ok": None, "detail": f"toolchain absent -> {cmd}"}
    outdir.mkdir(parents=True, exist_ok=True)
    artifact = outdir / f"qikvrt-verify-{target}{t['ext']}"
    b = subprocess.run([*t["cc"], *CFLAGS, *t["flags"], str(root / WITNESS), "-o", str(artifact)],
                       capture_output=True, text=True, timeout=180)
    if b.returncode:
        return {"target": target, "ok": False, "detail": "BUILD_FAILED: " + b.stderr[-160:]}
    try:
        from tools.qikvrt_watermark import derive_seed
        expected = derive_seed(LINEAGE_ROOT)
    except Exception as exc:
        return {"target": target, "ok": False, "detail": f"seed derivation failed: {exc}"}
    if not t["run"]:
        return {"target": target, "ok": True, "detail": f"built {artifact.name} (runs natively on target)", "artifact": str(artifact)}
    if not shutil.which(t["run"][0]):
        return {"target": target, "ok": True, "detail": f"built {artifact.name}; runner {t['run'][0]} absent to execute here", "artifact": str(artifact)}
    r = subprocess.run([*t["run"], str(artifact)], capture_output=True, text=True, timeout=60)
    m = _SEED_RE.search(r.stdout or "")
    seed = int(m.group(1)) if m else None
    ok = r.returncode == 0 and seed == expected
    return {"target": target, "ok": ok, "artifact": str(artifact),
            "detail": f"built + ran; seed s={seed} == {expected}" if ok else f"ran seed={seed} expected={expected} rc={r.returncode}"}


def provide_main(targets: Sequence[str], outdir: pathlib.Path, apply_install: bool) -> int:
    col = C(_supports_colour())
    if not targets or targets == ["list"]:
        print(f"{col.b}available targets (universal on-demand build){col.x}")
        for name in BUILD_TARGETS:
            print(f"  - {name}")
        return 0
    names = list(BUILD_TARGETS) if targets == ["all"] else targets
    worst = 0
    print(f"{col.b}provide on demand{col.x} -> {outdir}")
    for name in names:
        res = provide(name, outdir, apply_install=apply_install)
        print(f"  [{_mark(res['ok'], col)}] {name:<22} {res['detail']}")
        if res["ok"] is False:
            worst = max(worst, 1)
    return worst


# ---- suggestions: only demonstrably workable follow-ups ----------------------
def suggest(self_r: Sequence[Mapping[str, Any]], online_r: Sequence[Mapping[str, Any]]) -> list[str]:
    out: list[str] = []
    by = {r["name"]: r for r in list(self_r) + list(online_r)}
    if by.get("integrity", {}).get("ok") is False:
        out.append("Integrity failed -> run: python3 tools/qikvrt_integrity.py generate  (then re-verify).")
    unreachable = [r["name"] for r in online_r if r["ok"] is None and not r["name"].startswith(("ietf", "run:"))]
    if unreachable:
        out.append(f"Unreachable now ({', '.join(unreachable)}) -> re-run `online` with internet access or from an un-proxied vantage.")
    absent = [r["name"].split(":", 1)[-1] for r in online_r if r["ok"] is None and r["name"].startswith("run:")]
    if absent:
        out.append(f"Runtime toolchain absent ({', '.join(absent)}) -> install the cross-gcc + qemu for that target to witness the seed natively there.")
    if any(r["name"].startswith("run:") and r["ok"] for r in online_r):
        out.append("Native witness holds -> the same C90 source concretises to further targets (add the target's cc+runner).")
    mism = [r["name"] for r in online_r if r["ok"] is False]
    if mism:
        out.append(f"Live mismatch ({', '.join(mism)}) -> a pinned reference or the published resource changed; reconcile the canonical list.")
    if self_r and all(r["ok"] for r in self_r):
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
    native_r: list[dict[str, Any]] = []
    if args.mode in ("megast", "native", "all"):
        only = "megast-m68k" if args.mode == "megast" else None
        label = "Mega ST MC68000 ISA (user-mode qemu)" if args.mode == "megast" else "MC68000 / PowerPC / SPARC ISA (user-mode qemu) + host"
        print(f"\n{col.b}Runtime concretisation \u2014 {label}{col.x}")
        native_r = native_verify(only=only)
        for r in native_r:
            print(f"  [{_mark(r['ok'], col)}] {r['name']:<24} {r['detail']}")
    online_r = list(online_r) + native_r
    tips = suggest(self_r, online_r)
    if tips:
        print(f"\n{col.b}Suggested next actions{col.x}")
        for t in tips:
            print(f"  - {t}")
    all_r = list(self_r) + list(online_r)
    definite_fail = any(r["ok"] is False for r in all_r)
    definite_pass = any(r["ok"] is True for r in all_r)
    skipped = sum(1 for r in all_r if r["ok"] is None)
    if definite_fail:
        print(f"\n{col.r}FAIL{col.x}  overall")
        return 1
    if not definite_pass:
        # Gap fixed (Owner review of #1035, 28.12.2026): a verification that did
        # not execute is NOT a success. All checks skipped -> INCOMPLETE, non-zero.
        print(f"\n{col.y}INCOMPLETE{col.x}  overall  "
              f"(requested verification did not execute -- toolchain/resource absent; a skip is not a pass)")
        return 2
    suffix = f"  ({skipped} skipped)" if skipped else ""
    print(f"\n{col.g}PASS{col.x}  overall{suffix}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="QIK-VRT self-verifying prover")
    ap.add_argument("mode", nargs="?", default="all",
                    choices=["self", "online", "megast", "megast-full", "native", "all", "install", "provide"])
    ap.add_argument("--no-color", action="store_true")
    ap.add_argument("--tier", default="native", choices=["self", "native", "megast-full", "all"],
                    help="install mode: which dependency tier to provision")
    ap.add_argument("--apply", action="store_true", help="install/provide mode: run provisioning (else plan only)")
    ap.add_argument("--target", action="append", default=[],
                    help="provide mode: target name, 'list', or 'all' (repeatable)")
    ap.add_argument("--outdir", help="Output directory (megast-full requires a new path)")
    ap.add_argument("--tos", type=pathlib.Path, help="megast-full: German EmuTOS 1.4 192 KiB image")
    ap.add_argument("--control", action="store_true", help="megast-full: test a one-byte change in an isolated copy")
    args = ap.parse_args(argv)
    if args.mode == "megast-full":
        from tools.qikvrt_megast import boot, QualificationIncomplete
        if args.tos is None or not args.outdir:
            ap.error("megast-full requires --tos and --outdir")
        try:
            result = boot(args.tos, pathlib.Path(args.outdir), control=args.control)
        except QualificationIncomplete as err:
            # Absent pinned toolchain or resource: INCOMPLETE, never a false PASS or FAIL.
            print(f"megast-full INCOMPLETE: {err}", file=sys.stderr)
            return 2
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as err:
            # A reached-but-failed build/boot (e.g. reference-hash or seed mismatch): FAIL.
            print(f"megast-full FAIL: {err}", file=sys.stderr)
            return 1
        print(json.dumps({key: result[key] for key in
                         ("case", "guest_seed", "python_seed", "binary", "matches_reference")}))
        return 0
    if args.control or args.tos is not None:
        ap.error("--control and --tos require megast-full")
    if args.mode == "install":
        return install(tier=args.tier, apply=args.apply)
    if args.mode == "provide":
        return provide_main(args.target or ["list"], pathlib.Path(args.outdir or "dist/native"), args.apply)
    return _run(args)


if __name__ == "__main__":
    raise SystemExit(main())
