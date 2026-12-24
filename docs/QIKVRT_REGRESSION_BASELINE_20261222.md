<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT — Regressions-Baseline (virtuelle Validierung)

**Datum:** 2026-12-22 · **Zweck:** die Funktionen des Repositorys virtuell im
Workspace ausführen und per Regression absichern; Ergebnis und Befunde festhalten.

## Ergebnis der ausgeführten Regressionsziele

| Ziel | Tests | Ergebnis |
| --- | --- | --- |
| `integrity` | 12 | OK |
| `unit` | 6 | OK |
| `conformance` | 73 | OK |
| `security` | 224 | OK |
| `license` | 5 | OK |
| `seed` | 70 | OK |
| `e2e` | 3 | OK |
| `evidence-contract-test` | 203 | OK |
| `repository-terminal-test` | 7 | OK |
| `effect-ack-core-test` | — | OK |
| `make test` (Aggregat, bis zum Stopp) | 239 | 1 Fehler (siehe unten) |

Zusätzlich in dieser Sitzung grün: Invariantenmodell (12), Sampler/EKG (24),
IaC-Input-Check (7), Compose-TEMDD (8), Refinement-Harness (10), m68k-Zeuge (6),
Scale/Consolidate-Vertrag (6), Last-/NFR-Gate (6), Orchestrator-Manifest (8).

## Einziger Befund: zlib-abhängige Byte-Reproduzierbarkeit des Formalization-v2-Archivs

`make test` stoppte am Ziel `release-automation`:
`tests/test_formalization_v2_release_workflow.py::test_package_is_reproducible_and_has_exact_provenance`.

Diagnose (verifiziert): Zwei frische Builds sind **untereinander byte-identisch**
(`outputs[0] == outputs[1]` bestand); der frische Build weicht nur vom
**eingecheckten** Archiv ab. Beide ZIPs haben dieselben 91 Member, **identischen
unkomprimierten Inhalt**, aber unterschiedliche DEFLATE-Bytes — das eingecheckte
Archiv wurde mit einer anderen zlib-Version erzeugt als dieser Workspace
(zlib 1.3). Das Archiv ist also inhaltlich intakt; die Byte-Gleichheit über
zlib-Versionen hinweg ist der fragile Punkt.

**Keine stillschweigende Korrektur:** Weder der Byte-Test noch das eingecheckte
Archiv werden angefasst (ein Neu-Pinnen auf die zlib dieser Umgebung verschöbe
das Problem nur). Die inhaltliche Reproduzierbarkeit über zlib-Grenzen hinweg zu
erzwingen (z. B. `ZIP_STORED` oder fixierte Kompression) ist eine
Maintainer-Entscheidung am Formalization-Release.

## Absicherung (zlib-unabhängige Inhalts-Regression)

Neu: `tests/test_formalization_v2_archive_content_regression.py` +
`tests/data/formalization_v2_alpha2_content_manifest.json`. Der Test prüft
Archiv-SHA-256, Member-Liste und je-Member-Inhalts-Digest gegen ein festgehaltenes
Manifest — **unabhängig von der Kompression**. Damit ist die *Inhalts-Provenienz*
des Archivs gegen künftige Drift gesichert, auch wenn die DEFLATE-Bytes je nach
zlib variieren.

### Verbesserung für künftige Releases: zlib-unabhängige Verpackung (opt-in)

`formalization/QIKVRT_Formalization_v2.0/scripts/package_release.py` erhält den
opt-in Schalter `--store` (ZIP_STORED, keine Kompression). Die Archiv-Bytes hängen
dann nur von Inhalt, Namen, Reihenfolge und dem gepinnten Zeitstempel ab, nicht von
der zlib-/DEFLATE-Version — ein neues Release ist damit **umgebungsübergreifend
byte-reproduzierbar** („nach dem Inhalt urteilen, nicht nach dem komprimierten
Cover"). Qualifiziert durch `tests/test_package_release_store_reproducible.py`
(4 Tests): zwei `--store`-Builds byte-identisch, alle Einträge `ZIP_STORED`,
Default bleibt `ZIP_DEFLATED` (unverändert), gleicher Inhalt in beiden Modi.

**Bewusst nicht angetastet:** die eingefrorenen, EFFECT_ACK_DONE-Releases
(alpha.2, alpha.3). Historische/akzeptierte Artefakte werden nicht rückwirkend neu
verpackt — das würde die gepinnte Provenienz (FREEZE_MANIFEST, ZENODO_SHA256SUMS)
brechen. `--store` gilt ab dem nächsten Release. Der frozen-alpha.2-Byte-Test
bleibt zlib-fragil; die kompressionsunabhängige Inhalts-Regression oben ist dafür
die robuste Absicherung.
