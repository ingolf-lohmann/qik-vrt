<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT — Arbeitsverteilung des offenen Deltas (Handoff)

**Stand:** 2026-12-22 · **Zweck:** Die noch offenen Posten der Generalprobe
einmal verbindlich an die zuständigen Ausführer im Team delegieren, damit sie
nicht bei jeder Aktivität neu erklärt werden müssen.

## Wie in diesem Team delegiert wird

Delegation läuft **durch das Repository** (durable Artefakte + Status) und die
**owner-autorisierte Pipeline**, nicht über einen stehenden Live-Kanal zwischen
Agenten. Ausführer sind:

- **Owner / Mensch am Host** — credentialed und experimentelle Schritte.
- **Autorisierte GitHub-Actions-Pipeline** (self-heal, promotion, publish,
  issue-agents) — deterministische, repo-interne und Image-Schritte.
- **Externe Agenten, die das Repo lesen** (z. B. ChatGPT) — greifen diese
  Artefakte und Handoffs ab.
- **Engineering in der Chat-Sitzung** (dieser Assistent) — liefert nachprüfbare
  Artefakte, Tests und Doku; führt keine credentialed/Host-Schritte aus und
  betreibt keinen unbeaufsichtigten Auto-Relay zu einem anderen Agenten.

Eine Zeile `Ausführer` je Posten unten ist die Delegationsentscheidung.

## Offene Posten

### D1 · Produktiver Refinement-Beweis `α ∘ δ_phys = δ_virt ∘ α`
- **Ausführer:** Owner/Build-Host (oder autorisierte CI).
- **Bereitgestelltes Artefakt:** `tools/qikvrt_refinement_conformance.py` (Methode qualifiziert, 10 Tests).
- **Benötigter Input (vom Owner):** produktiver virtueller-Mega-ST-Adapter als `δ_virt` und ein unabhängiges, vertrautes MC68000-Orakel als `δ_phys` (Hardware-Traces oder vertrauter Fremdemulator).
- **Abnahme:** Harness-Verdikt `EQUIVALENT` über den spezifizierten Korpus, gelaufen am Build-Host; Evidenz abgelegt.

### D2 · Intrinsische Fortsetzung ohne Principal-Impuls
- **Ausführer:** autorisierte Pipeline + menschliche Abnahmeentscheidung. Wird **nicht** von diesem Assistenten als unbeaufsichtigter Schreiber freigeschaltet.
- **Bereitgestelltes Artefakt:** read-only EKG/Sampler (`tools/qikvrt_continuation_sampler.py`, K7/K8).
- **Benötigter Input:** fortlaufende, selbst-aufgezeichnete Evidenz der Pipeline.
- **Abnahme:** nicht-perturbierende Beobachtung (K7) einer Fortsetzung unter `¬I_Principal`; das Urteil bleibt menschlich/unabhängig, keine Selbstbescheinigung.

### D3 · Realer VPS-Betrieb (IONOS)
- **Ausführer:** Owner (credentialed Host-Schritt).
- **Bereitgestelltes Artefakt:** IaC + Runbook (`deploy/universal-terminal/`, `IONOS_DEPLOY_RUNBOOK.md`); GHCR-Image `ghcr.io/ingolf-lohmann/qik-vrt/universal-terminal`.
- **Abnahme:** TEMDD-`DONE` = Working Software **und** öffentlich erreichbare URL **und** frischer Readback dieser URL.

### D4 · Physikalische Identifikation
- **Ausführer:** Experiment/Messung (externer wissenschaftlicher Prozess, z. B. IceCube); keine Software-Fortsetzung schließt das.
- **Bereitgestelltes Artefakt:** falsifizierbare Hypothese + Quellen (Zenodo-DOIs, Redaktionsartikel „Der entscheidende Unterschied").
- **Abnahme:** unabhängige empirische Bestätigung.

## Bereits geschlossen / qualifiziert (zur Abgrenzung)

- Reorganisations-Invariante `Consolidate(Scale(S)) ≡ S` — modell-qualifiziert (`tools/qikvrt_reconfiguration_invariant.py`, 12 Tests).
- Refinement-**Methode** (D1) — Harness qualifiziert (10 Tests); produktiver Lauf offen.
- IaC / virtueller VPS — Compose-Vertrag TEMDD-qualifiziert (`tests/test_universal_terminal_compose_temdd.py`).
- Image-Materialisierung — in GHCR veröffentlicht (Lauf 51088405819 success).
- Lokalisierbarkeit & Build-Input-Integrität (K9) — Komponenten-Index + `tools/qikvrt_iac_input_check.py`.

Maschinenlesbare Ortsangaben: `docs/QIKVRT_COMPONENT_INDEX.json`. Abnahmekriterien:
`docs/QIKVRT_GENERALPROBE_ABNAHMEPROTOKOLL_20261222.md` (K7–K9).
