#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""One readable state of everything that waits for Zenodo and for the IETF.

Owner, 2 January 2027, 15:13 CET: one release of his, fire and forget, has to be enough to
persist on Zenodo everything that is in the Zenodo pipeline, up to the IETF documents in a
form the IETF accepts, and the Effect Management Protocol after them.

This tool does not publish and does not submit. It derives, from committed files alone,
what stands in the pipeline and what each entry still lacks, so that nobody has to be asked:

* every package with ZENODO_METADATA.json or ZENODO_CANDIDATE.json and the state of its
  release chain (return receipt, machine proof, Owner authorization, publish request);
* every Internet-Draft of the author, published or candidate, with the hashes of its files
  and with the validation that was measured for exactly these bytes.

    python3 -B tools/qikvrt_zenodo_pipeline.py materialize
    python3 -B tools/qikvrt_zenodo_pipeline.py check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUTPUT = pathlib.Path("docs/publications/ZENODO_PIPELINE.json")
IETF = pathlib.Path("external/ietf")
VALIDATION = IETF / "IETF_VALIDATION.json"
SCHEMA = "qikvrt_zenodo_pipeline_v1"
LICENSE = {"classification": "json_non_source", "copyright": "Copyright 2027 Ingolf Lohmann",
           "license": "CC-BY-NC-ND-4.0", "license_text_ref": "LICENSES/CC-BY-NC-ND-4.0.txt",
           "rights_holder": "Ingolf Lohmann"}
CHAIN = (("return_receipt", "PREPUBLICATION_RETURN_RECEIPT.json"),
         ("machine_proof", "MACHINE_PROOF_BUNDLE.json"),
         ("owner_authorization", "OWNER_ZENODO_AUTHORIZATION.json"),
         ("publish_request", "publish-request.json"))
PUBLISHED_MARK = "zenodo-publication.json"
LCT = "docs/publications/2026-08-12-observer-relative-retrocausality"
# name, revision, state, directory of the XML. PUBLISHED means: read back from the IETF
# archive; the bytes under external/ietf/archive/ are the archive's bytes.
DRAFTS = (
    ("draft-lohmann-qikvrt-effect-ack", "00", "PUBLISHED", "external/ietf/archive"),
    ("draft-lohmann-qikvrt-effect-ack", "01", "PUBLISHED", "external/ietf/archive"),
    ("draft-lohmann-qikvrt-effect-ack", "02", "PUBLISHED", "external/ietf/archive"),
    ("draft-lohmann-qikvrt-effect-ack", "03", "PUBLISHED", "external/ietf/archive"),
    ("draft-lohmann-qikvrt-epistemic-status", "00", "PUBLISHED", "external/ietf/archive"),
    ("draft-lohmann-qikvrt-effect-ack", "04", "CANDIDATE_NOT_SUBMITTED", "external/ietf"),
    ("draft-lohmann-qikvrt-effect-ack-http", "01", "CANDIDATE_NOT_SUBMITTED", "external/ietf"),
    ("draft-lohmann-qikvrt-effect-management", "00", "CANDIDATE_NOT_SUBMITTED", "external/ietf"),
    ("draft-lohmann-qikvrt-effect-management", "01", "CANDIDATE_NOT_SUBMITTED", "external/ietf"),
    ("draft-lohmann-qikvrt-local-change-time", "00", "CANDIDATE_NOT_SUBMITTED",
     LCT + "/ietf-local-change-time-provenance-00-current-synthesis-candidate"),
    ("draft-lohmann-qikvrt-temporal-provenance", "00", "CANDIDATE_NOT_SUBMITTED",
     LCT + "/ietf-temporal-provenance-00-candidate"),
)


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def proof_verdict(root: pathlib.Path, directory: pathlib.Path) -> str:
    """The verdict of the publisher's own verifier for the bundle as it lies in the package."""
    done = subprocess.run([sys.executable, "-B", "tools/qikvrt_zenodo_machine_proof.py", "--proof-bundle",
                           (directory / "MACHINE_PROOF_BUNDLE.json").relative_to(root).as_posix()],
                          cwd=root, capture_output=True, text=True)
    return "verified" if done.returncode == 0 and "ZENODO_MACHINE_PROOF_STATE=verified" in done.stdout else "refused"


def packages(root: pathlib.Path) -> list[dict]:
    found = {}
    for base in ("docs/publications", "release"):
        for name in ("ZENODO_METADATA.json", "ZENODO_CANDIDATE.json"):
            for meta in sorted((root / base).glob("*/" + name)):
                found.setdefault(meta.parent, meta)
    rows = []
    for directory in sorted(found):
        meta = found[directory]
        chain = {key: (sha256(directory / name) if (directory / name).is_file() else None)
                 for key, name in CHAIN}
        published = (directory / PUBLISHED_MARK).is_file()
        missing = [key for key, value in chain.items() if value is None]
        verdict = proof_verdict(root, directory) if chain["machine_proof"] else None
        if verdict == "refused" and not published:
            missing.append("machine_proof_accepted_by_verifier")
        if published:
            state = "PUBLISHED"
        elif not missing:
            state = "READY_FOR_PUBLISHER"
        elif meta.name == "ZENODO_CANDIDATE.json":
            state = "CANDIDATE_WITHOUT_METADATA"
        else:
            state = "CHAIN_INCOMPLETE"
        rows.append({"path": directory.relative_to(root).as_posix(), "state": state,
                     "metadata_file": meta.name, "metadata_sha256": sha256(meta),
                     "chain": chain, "machine_proof_verdict": verdict, "missing": [] if published else missing})
    return rows


def drafts(root: pathlib.Path) -> list[dict]:
    validation = json.loads((root / VALIDATION).read_text(encoding="utf-8"))["documents"]
    rows = []
    for name, revision, state, directory in DRAFTS:
        full = f"{name}-{revision}"
        files = {}
        for suffix in ("xml", "txt"):
            for candidate in (root / directory / f"{full}.{suffix}", root / IETF / f"{full}.{suffix}"):
                if candidate.is_file():
                    files[suffix] = {"path": candidate.relative_to(root).as_posix(),
                                     "sha256": sha256(candidate)}
                    break
        measured = validation.get(full)
        bound = bool(measured) and measured.get("xml_sha256") == files.get("xml", {}).get("sha256")
        rows.append({"internet_draft": full, "state": state, "files": files,
                     "validation": measured if bound else None,
                     "validation_bound_to_these_bytes": bound})
    return rows


def build(root: pathlib.Path = ROOT) -> dict:
    package_rows = packages(root)
    draft_rows = drafts(root)
    count = lambda rows, state: sum(1 for row in rows if row["state"] == state)
    return {
        "_license": LICENSE, "schema": SCHEMA,
        "order": ("Owner, 2 January 2027, 15:13 CET: one release, fire and forget, persists on Zenodo "
                  "everything in this pipeline, up to the IETF documents in a form the IETF accepts "
                  "and the Effect Management Protocol after them."),
        "derived_by": "tools/qikvrt_zenodo_pipeline.py from committed files; no network, no clock",
        "summary": {
            "zenodo_packages": len(package_rows),
            "zenodo_published": count(package_rows, "PUBLISHED"),
            "zenodo_ready_for_publisher": count(package_rows, "READY_FOR_PUBLISHER"),
            "zenodo_returned_with_verified_proof_awaiting_release": sum(
                1 for row in package_rows if row["machine_proof_verdict"] == "verified"
                and row["chain"]["return_receipt"] and not row["chain"]["owner_authorization"]),
            "zenodo_chain_incomplete": count(package_rows, "CHAIN_INCOMPLETE"),
            "zenodo_candidate_without_metadata": count(package_rows, "CANDIDATE_WITHOUT_METADATA"),
            "internet_drafts_published": count(draft_rows, "PUBLISHED"),
            "internet_drafts_not_submitted": count(draft_rows, "CANDIDATE_NOT_SUBMITTED"),
        },
        "open_for_one_release": [
            "Zenodo accepts no access from the runner (HTTP 403); capability zenodo-deposit-publication NOT_HELD",
            "the publisher takes one Owner authorization per package, bound to its hashes; an authorization "
            "of the whole set in one act does not exist yet (backlog ZP6)",
            "packages in state CHAIN_INCOMPLETE or CANDIDATE_WITHOUT_METADATA lack the files named under missing",
            "a submission to the IETF Datatracker needs the author's Datatracker account (backlog IETF1)",
        ],
        "zenodo_packages": package_rows,
        "internet_drafts": draft_rows,
    }


def render(document: dict) -> str:
    return json.dumps(document, ensure_ascii=False, indent=1) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("materialize", "check", "show"))
    ns = parser.parse_args(argv)
    text = render(build())
    target = ROOT / OUTPUT
    if ns.command == "materialize":
        target.write_text(text, encoding="utf-8")
        print(f"WROTE {OUTPUT.as_posix()}")
        return 0
    if ns.command == "show":
        print(json.dumps(build()["summary"], indent=1))
        return 0
    if not target.is_file() or target.read_text(encoding="utf-8") != text:
        print(f"zenodo pipeline drift: run tools/qikvrt_zenodo_pipeline.py materialize ({OUTPUT.as_posix()})")
        return 1
    print("PASS zenodo pipeline state equals the committed files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
