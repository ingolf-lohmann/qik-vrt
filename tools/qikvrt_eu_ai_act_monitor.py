# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Continuous EU AI Act conformance monitor + reproducible dossier generator.

Owner 28.12.2026: the joint Wirkleistung of QIK-VRT + EAP + EMP must stay
conformant to the EU AI regulation, as autonomously as possible -- automatic
monitoring of the currently valid rules, dynamic adaptation, and a provable,
traceable, reproducible, always-available manifested proof, as working software
AND as a presentable document.

This module is the working software. It is pure: the fetcher is injected, so the
change detection, the adaptation-obligation emission and the dossier rendering
are deterministic and qualified offline (no network). Production fetching of the
authoritative EUR-Lex sources is an authorised capability of the runner, not
assumed here (parallel to reviewer reachability).

It neither performs the independent legal assessment nor claims a conformance
status; it keeps the baseline pinned, detects change, carries adaptation as an
obligation, and renders the dossier (CC-1, CC-4, CC-5, CC-6, CC-7 of
policy/QIKVRT_EU_AI_ACT_CONTINUOUS_CONFORMANCE_V1.json). CC-8 (independent
conformance assessment) stays external.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Mapping, Sequence

FRAMEWORK_SCHEMA = "qikvrt_eu_ai_act_continuous_conformance_v1"
ADAPTATION_SCHEMA = "qikvrt_eu_ai_act_adaptation_obligation_v1"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pin_digests(sources: Sequence[Mapping[str, Any]], fetch: Callable[[str], bytes]) -> dict[str, str]:
    """Pin the byte digest of each authoritative source. ``fetch`` returns the
    raw bytes of a URL (injected). A source that cannot be fetched is recorded as
    an empty pin, never silently skipped -- so a capability gap is visible."""
    pinned: dict[str, str] = {}
    for src in sources:
        sid = str(src["id"])
        try:
            raw = fetch(str(src["authoritative"]))
            pinned[sid] = _digest(raw) if raw else ""
        except Exception:
            pinned[sid] = ""
    return pinned


def detect_change(previous: Mapping[str, str], current: Mapping[str, str]) -> list[str]:
    """Source ids whose authoritative digest changed (a change of the currently
    valid rules). A source that could not be fetched now (empty) is not reported
    as a rule change -- that is a reachability gap, handled separately."""
    changed: list[str] = []
    for sid, now in current.items():
        if not now:
            continue
        if previous.get(sid) and previous.get(sid) != now:
            changed.append(sid)
    return sorted(changed)


def unreachable_sources(current: Mapping[str, str]) -> list[str]:
    return sorted(sid for sid, d in current.items() if not d)


def adaptation_obligation(changed: Sequence[str], observed_at: str, *, previous: Mapping[str, str],
                          current: Mapping[str, str]) -> dict[str, Any]:
    """Emit the dynamic-adaptation obligation for the graph: a detected rule
    change must drive re-assessment + proof regeneration, surviving instance
    loss. Carried like any backlog obligation."""
    body = {
        "schema": ADAPTATION_SCHEMA,
        "observed_at": observed_at,
        "changed_sources": sorted(changed),
        "from_digests": {s: previous.get(s, "") for s in changed},
        "to_digests": {s: current.get(s, "") for s in changed},
        "next": "re-run the applicability self-assessment, update evidence, regenerate the dossier; "
                "then the independent conformance assessment (CC-8) re-attests.",
        "resumption_event": "next executor event after a baseline digest change",
    }
    body["obligation_sha256"] = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return body


def render_dossier(framework: Mapping[str, Any], pinned: Mapping[str, str]) -> str:
    """Render the presentable conformance dossier deterministically from the
    framework record + the pinned digests. Same inputs -> identical bytes
    (CC-6). Every claim is traceable to a source or a criterion (CC-7)."""
    if framework.get("schema") != FRAMEWORK_SCHEMA:
        raise ValueError("not a conformance framework record")
    base = framework["regulation_baseline"]
    app = framework["provisional_applicability"]
    lines: list[str] = []
    w = lines.append
    # The rendered document carries its license manifestation (CC BY-NC-ND 4.0),
    # so every regenerated copy stays licensed and traceable.
    w("<!--")
    w("Copyright 2026 Ingolf Lohmann.")
    w("Non-source content in this file is licensed under Creative Commons")
    w("Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0).")
    w("See LICENSES/CC-BY-NC-ND-4.0.txt.")
    w("-->")
    w("")
    w("# EU AI Act — Continuous Conformance Dossier (QIK-VRT · EAP · EMP)")
    w("")
    w("> Self-assessment and evidence framework. **Not** a conformance determination; "
      "the conformance judgement is an independent qualified legal assessment (CC-8).")
    w("")
    w(f"- Owner: {framework['owner_attribution']}")
    w(f"- Baseline observed at: {base['observed_at']}")
    w(f"- Framework status: {framework['status']}")
    w("")
    w("## Wirkleistung under assessment")
    w("")
    w(framework["wirkleistung"])
    w("")
    w("## Regulation baseline (authoritative sources, digest-pinned)")
    w("")
    w("| Source | Title | In force since | Authoritative | Pinned digest |")
    w("| --- | --- | --- | --- | --- |")
    for src in base["sources"]:
        sid = str(src["id"])
        w(f"| {sid} | {src['title']} | {src.get('in_force_since', '—')} | "
          f"{src['authoritative']} | `{(pinned.get(sid) or 'UNPINNED')[:16]}` |")
    w("")
    w("## Application state (as observed)")
    w("")
    for k, v in base["application_state_as_observed"].items():
        w(f"- **{k}**: {v}")
    w("")
    w("## Provisional applicability (self-assessment — independent assessment required)")
    w("")
    w(f"- Determination authority: **{app['determination_authority']}**")
    w(f"- GPAI provider: {app['gpai_provider']}")
    w(f"- Currently relevant: {', '.join(app['currently_relevant'])}")
    w(f"- High-risk (Annex III): {app['high_risk_annex_iii']}")
    w(f"- Boundary: {app['boundary']}")
    w("")
    w("## Acceptance criteria")
    w("")
    for c in framework["acceptance_criteria"]:
        w(f"- **{c['id']} {c['name']}** — {c['condition']} _Evidence:_ {c['evidence']}")
    w("")
    w("## Boundaries")
    w("")
    for k, v in framework["boundaries"].items():
        w(f"- **{k}**: {v}")
    w("")
    w(f"_Claim boundary: {framework['claim_boundary']}_")
    w("")
    return "\n".join(lines)


def handle_regulation_monitor(item: Mapping[str, Any], ctx: Mapping[str, Any]) -> dict[str, Any]:
    """Backlog handler: re-read the authoritative sources, compare to the pinned
    baseline, and either confirm (DONE) or raise adaptation (ATTEMPTED, stays
    open). A source that cannot be fetched keeps the obligation open (capability
    gap), never falsely DONE."""
    a = item.get("runner_args") or {}
    sources = a.get("sources") or []
    previous = a.get("pinned_baseline") or {}
    fetch: Callable[[str], bytes] | None = ctx.get("fetch")
    observed_at = ctx.get("observed_at") or ""
    if fetch is None:
        return {"state": "ATTEMPTED", "cause": "REGULATION_SOURCE_ACCESS_UNAVAILABLE",
                "findings": {"human_required": False, "capability": "authorised EUR-Lex access",
                             "note": "local obligation; repository evolution is not blocked"}}
    current = pin_digests(sources, fetch)
    missing = unreachable_sources(current)
    changed = detect_change(previous, current)
    if changed:
        return {"state": "ATTEMPTED", "cause": "REGULATION_CHANGE_DETECTED",
                "findings": {"adaptation": adaptation_obligation(changed, observed_at,
                                                                 previous=previous, current=current),
                             "unreachable": missing, "human_required": False}}
    if missing:
        return {"state": "ATTEMPTED", "cause": "REGULATION_SOURCE_UNREACHABLE",
                "findings": {"unreachable": missing, "human_required": False}}
    return {"state": "DONE", "cause": "BASELINE_UNCHANGED_CONFORMANCE_BASELINE_HELD",
            "findings": {"pinned": current}}
