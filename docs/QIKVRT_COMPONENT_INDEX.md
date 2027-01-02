<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT Komponenten-Index

Dieser Index bildet die Komponenten des Distributionspfads auf konkrete
`main`-Pfade ab, damit jede Sitzung die richtige Stelle findet, ohne auf
Modellgedächtnis angewiesen zu sein. Maschinenlesbar: `QIKVRT_COMPONENT_INDEX.json`.

**Ehrlichkeitsregel:** `LOCATED` heißt nur, dass die Dateien auf `main` existieren
— keine Aussage über baubar, lauffähig, deployed oder bewiesen.

Kurzüberblick (Reihenfolge des Distributionspfads):

1. **ai-boot** — `AI`, `AI_CONTEXT.json`, `tools/ai_runtime_bootloader.py`.
2. **c90-core** — `src/finite_machine.c`, `src/codec_native.c`, `src/effect_ack_core.c`, `src/fixed_q16.c`, `src/sha256.c`, `include/qikvrt/`.
3. **mc68000-program** (virtueller Mega ST) — `deploy/universal-terminal/qikvrt_ip_bootstrap.c`, `src/cloud_transputer/m68k_contract_probe.c`; Runner `qemu-m68k`.
4. **cloud-transputer-contract** — `policy/QIKVRT_CLOUD_TRANSPUTER_V1.json`.
5. **iac-gateway** (erstes auf dem VPS) — `deploy/universal-terminal/` (Dockerfile, compose.yaml, Entrypoints). Lauf auf dem VPS: `docker compose -f deploy/universal-terminal/compose.yaml up --build`. Input-Check: `python3 -B tools/qikvrt_iac_input_check.py`.
6. **firefox-gateway** (Wise Web / weises Netz) — `browser/firefox/qikvrt-terminal/`.
7. **sqlite-reader** — `docs/monitor/origin/sqlite-reader.js`.
8. **acceptance-instruments** — Abnahmeprotokoll + `tools/qikvrt_continuation_sampler.py`, `tools/qikvrt_reconfiguration_invariant.py`, `tools/qikvrt_iac_input_check.py`.

Nur historisch referenziert (nicht auf `main`): `distribution/qikvrt-megast/runtime-witness.py`; die früheren `qikvrt_static_*`-Prüfwerkzeuge.
