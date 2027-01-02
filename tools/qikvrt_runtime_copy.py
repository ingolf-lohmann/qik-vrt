#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Runtime copy of the repository for an archive outside GitHub (Owner, 02.01.2027, 00:53 MEZ: on Zenodo "eine stets
aktuell gehaltene Laufzeitkopie ..., sodass daraus potenziell immer das Original wiederhergestellt werden kann").

build          one git bundle with the full history of the chosen refs, and a manifest that binds it
restore-check  take bundle and manifest into an empty folder and prove that the original is back: every ref on its
               commit, the head on its tree, and the integrity check of the restored repository passes

Why a bundle and not the source archive of a release (measured 02.01.2027, docs/QIKVRT_ZENODO_RUNTIME_COPY_V1.md):
the archive holds one tree without history and without refs, and a tree rebuilt from it differs from the original.
A bundle carries the commits themselves; a restored commit is the original or it has another name.

This tool has no network access and deposits nothing. What it writes is the input of a deposit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

SCHEMA = "qikvrt_runtime_copy_manifest_v1"
BUNDLE = "qikvrt-runtime-copy.bundle"
MANIFEST = "RUNTIME_COPY_MANIFEST.json"
HEAD_REF = "refs/heads/main"
DEFAULT_REFS = (HEAD_REF, "refs/tags", "refs/qikvrt")     # the line of the authority, its releases, its own ledgers
NOT_CONTAINED = ["Issues, Pull Requests und Releases als Objekte der Plattform", "Secrets, Environments, Regeln und Einstellungen der Plattform",
                 "Container-Images und Protokolle der Läufe", "Zweige und Pull-Request-Köpfe, die nicht unter den gewählten Refs liegen"]


def git(root: pathlib.Path, *args: str, text_in: str | None = None) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], input=text_in, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"RUNTIME_COPY_GIT_FAILED: git {' '.join(args[:3])}: {done.stderr.strip()[:300]}")
    return done.stdout


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def refs_of(root: pathlib.Path, patterns: tuple[str, ...]) -> dict[str, str]:
    listed = git(root, "for-each-ref", "--format=%(objectname) %(refname)", *patterns)
    return {name: commit for commit, name in (line.split(" ", 1) for line in listed.splitlines())}


def build(root: pathlib.Path, out: pathlib.Path, repository: str, patterns: tuple[str, ...] = DEFAULT_REFS) -> dict:
    refs = refs_of(root, patterns)
    if HEAD_REF not in refs:
        raise SystemExit(f"RUNTIME_COPY_HEAD_MISSING: {HEAD_REF}")
    out.mkdir(parents=True, exist_ok=True)
    bundle = out / BUNDLE
    git(root, "bundle", "create", str(bundle), "--stdin", text_in="\n".join(sorted(refs)) + "\n")
    git(root, "bundle", "verify", str(bundle))
    head = refs[HEAD_REF]
    manifest = {
        "schema": SCHEMA, "repository": repository,
        "head": {"ref": HEAD_REF, "commit": head, "tree": git(root, "rev-parse", head + "^{tree}").strip(),
                 "committed_at": git(root, "show", "-s", "--format=%cI", head).strip()},
        "ref_patterns": list(patterns), "refs": dict(sorted(refs.items())),
        "bundle": {"name": BUNDLE, "bytes": bundle.stat().st_size, "sha256": sha256(bundle)},
        "restore": ["git init qik-vrt && cd qik-vrt", f"git fetch ../{BUNDLE} 'refs/*:refs/*'", "git checkout main",
                    f"python3 -B tools/qikvrt_runtime_copy.py restore-check --bundle ../{BUNDLE} --manifest ../{MANIFEST}"],
        "not_contained": NOT_CONTAINED,
    }
    (out / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def restore_check(bundle: pathlib.Path, manifest_path: pathlib.Path, integrity: bool = True) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    seen: dict = {"schema": "qikvrt_runtime_copy_restore_check_v1", "head": manifest.get("head", {}).get("commit"), "problems": []}
    if manifest.get("schema") != SCHEMA:
        seen["problems"].append("MANIFEST_SCHEMA")
    if bundle.stat().st_size != manifest["bundle"]["bytes"] or sha256(bundle) != manifest["bundle"]["sha256"]:
        seen["problems"].append("BUNDLE_IS_NOT_THE_ONE_THE_MANIFEST_BINDS")
        return seen | {"restored": False}
    with tempfile.TemporaryDirectory() as folder:
        root = pathlib.Path(folder) / "restored"
        root.mkdir()
        git(root, "init", "--quiet")
        git(root, "fetch", "--quiet", str(bundle.resolve()), "refs/*:refs/*")
        restored = refs_of(root, ("refs",))
        if restored != manifest["refs"]:
            moved = sorted(name for name in set(restored) | set(manifest["refs"]) if restored.get(name) != manifest["refs"].get(name))
            seen["problems"].append("REFS_DIFFER: " + ", ".join(moved[:5]))
        head = manifest["head"]
        if restored.get(head["ref"]) != head["commit"] or git(root, "rev-parse", head["commit"] + "^{tree}").strip() != head["tree"]:
            seen["problems"].append("HEAD_IS_NOT_THE_ORIGINAL")
        seen["refs"] = len(restored)
        if not seen["problems"]:
            git(root, "checkout", "--quiet", "main")
            if git(root, "status", "--porcelain").strip():
                seen["problems"].append("CHECKOUT_NOT_CLEAN")
            tool = root / "tools" / "qikvrt_integrity.py"
            if integrity and tool.is_file():
                done = subprocess.run([sys.executable, "-I", "-B", str(tool), "verify"], cwd=root, capture_output=True, text=True)
                seen["integrity"] = (done.stdout.strip().splitlines() or [""])[-1][:200]
                if done.returncode:
                    seen["problems"].append("INTEGRITY_CHECK_OF_THE_RESTORED_REPOSITORY_FAILED")
            else:
                seen["integrity"] = "not run"
    return seen | {"restored": not seen["problems"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("build")
    make.add_argument("--out", required=True, type=pathlib.Path)
    make.add_argument("--repository", default="ingolf-lohmann/qik-vrt")
    make.add_argument("--root", type=pathlib.Path, default=pathlib.Path(__file__).resolve().parents[1])
    make.add_argument("--ref", action="append", help="ref or ref prefix; default: " + ", ".join(DEFAULT_REFS))
    check = commands.add_parser("restore-check")
    check.add_argument("--bundle", required=True, type=pathlib.Path)
    check.add_argument("--manifest", required=True, type=pathlib.Path)
    check.add_argument("--no-integrity", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "build":
        manifest = build(args.root, args.out, args.repository, tuple(args.ref) if args.ref else DEFAULT_REFS)
        print(json.dumps({"head": manifest["head"], "refs": len(manifest["refs"]), "bundle": manifest["bundle"]}, ensure_ascii=False))
        return 0
    seen = restore_check(args.bundle, args.manifest, integrity=not args.no_integrity)
    print(json.dumps(seen, ensure_ascii=False))
    return 0 if seen["restored"] else 1


if __name__ == "__main__":
    sys.exit(main())
