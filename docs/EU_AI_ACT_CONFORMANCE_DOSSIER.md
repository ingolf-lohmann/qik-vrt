<!--
Copyright 2026 Ingolf Lohmann.
Non-source content in this file is licensed under Creative Commons
Attribution-NonCommercial-NoDerivatives 4.0 International (CC BY-NC-ND 4.0).
See LICENSES/CC-BY-NC-ND-4.0.txt.
-->

# EU AI Act — Continuous Conformance Dossier (QIK-VRT · EAP · EMP)

> Self-assessment and evidence framework. **Not** a conformance determination; the conformance judgement is an independent qualified legal assessment (CC-8).

- Owner: Ingolf Lohmann
- Baseline observed at: 2026-12-28
- Framework status: NORMATIVE_CONFORMANCE_FRAMEWORK

## Wirkleistung under assessment

QIK-VRT with the Effect Acceptance Protocol (EAP) and the Effect Management Protocol (EMP) autonomously accepts, reviews (independently), integrates and manages the effects of software obligations in the Authority repository, using AI cognitions (e.g. Claude, Codex) as participants.

## Regulation baseline (authoritative sources, digest-pinned)

| Source | Title | In force since | Authoritative | Pinned digest |
| --- | --- | --- | --- | --- |
| REG_2024_1689 | Regulation (EU) 2024/1689 (EU AI Act) | — | https://eur-lex.europa.eu/eli/reg/2024/1689/oj | `UNPINNED` |
| REG_2026_1744 | Regulation (EU) 2026/1744 (Digital Omnibus on AI) | 2026-07-27 | https://eur-lex.europa.eu/eli/reg/2026/1744/oj | `UNPINNED` |

## Application state (as observed)

- **art5_prohibitions**: in force since 2025-02-02 (new prohibitions added 2026-12-02)
- **art4_ai_literacy**: in force since 2025-02-02
- **gpai_art51_56**: in force since 2025-08-02 (provider obligations; not applicable as QIK-VRT is not a GPAI provider)
- **art50_transparency**: in force since 2026-08-02; machine-readable marking transition ended 2026-12-02
- **annex_iii_high_risk**: deferred by Reg 2026/1744 to 2027-12-02
- **annex_i_embedded_high_risk**: deferred to 2028-08-02

## Provisional applicability (self-assessment — independent assessment required)

- Determination authority: **INDEPENDENT_QUALIFIED_LEGAL_ASSESSMENT_REQUIRED**
- GPAI provider: False
- Currently relevant: art5_prohibitions, art4_ai_literacy, art50_transparency
- High-risk (Annex III): provisionally not applicable; in any case deferred to 2027-12-02
- Boundary: This is a documented self-assessment draft, not a conformance determination; conformance cannot be self-certified (parallel to reviewer independence).

## Acceptance criteria

- **CC-1 BASELINE_PINNED** — The applicable regulation sources are identified and their authoritative digests pinned. _Evidence:_ this record + the monitor's pinned-digest output.
- **CC-2 APPLICABILITY_ASSESSED** — A documented, evidence-bound applicability self-assessment exists for the current Wirkleistung. _Evidence:_ provisional_applicability + per-obligation mapping; marked self-assessment.
- **CC-3 OBLIGATION_EVIDENCE** — For each currently relevant obligation, a concrete evidence artifact shows how the Wirkleistung meets it (e.g. Art. 50: AI-generated artifacts carry machine-readable marking + disclosure). _Evidence:_ per-obligation evidence files.
- **CC-4 AUTONOMOUS_MONITORING** — The monitor detects a change in the currently valid rules without a human and without a timer, raising an adaptation obligation. _Evidence:_ a live monitor run showing digest-change detection -> adaptation obligation.
- **CC-5 DYNAMIC_ADAPTATION** — A detected change is carried as an obligation to re-assessment and proof regeneration, surviving instance loss. _Evidence:_ the obligation persisted in the graph; ATTEMPTED->DONE across the change.
- **CC-6 REPRODUCIBLE_PROOF** — The dossier is regenerable byte-identically from the pinned inputs and verifies under integrity. _Evidence:_ deterministic generator + integrity PASS.
- **CC-7 ALWAYS_AVAILABLE_PROOF** — The proof (software + document) is in the repository, versioned and retrievable at any time. _Evidence:_ repository paths + integrity index.
- **CC-8 INDEPENDENT_CONFORMANCE_ASSESSMENT** — The conformance judgement is attested by an independent qualified (legal) assessor, not self-certified; the system supplies only the evidence. _Evidence:_ an independent attestation record (parallel to the independent review gate).

## Boundaries

- **legal**: conformance determination is a legal act requiring a qualified independent assessor; the Owner provides or names that authority.
- **capability**: the monitor needs authorised outbound access to the authoritative sources (EUR-Lex); the workspace shell network is allowlisted, so this is a tracked capability, not assumed.
- **no_overclaim**: this record does not assert that QIK-VRT is EU AI Act conformant; it establishes the framework, baseline and criteria by which conformance can be shown and kept.

_Claim boundary: Framework + baseline + acceptance criteria only. It neither performs an independent legal assessment nor claims a conformance status._
