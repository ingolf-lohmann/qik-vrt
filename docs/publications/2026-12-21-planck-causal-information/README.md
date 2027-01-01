<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# Von der Planck-Skala zur kausalen Informationsverarbeitung

Forschungskandidat 1.0.0-candidate.1 vom 21. Dezember 2026. Autor: Ingolf Lohmann. Ausarbeitung, Rechnung und Lean-Kern: Claude (Anthropic).

| Ebene | Status |
| --- | --- |
| Lean-Kern (7 Sätze, 2 Negativtests) | lokal vom Kernel geprüft, siehe `KERNEL_RECEIPT.json` |
| Zahlenwerte | durch `verify_package.py` nachgerechnet |
| Hypothese H (Planck-Kausaldiamant) | offen |
| Fusion mit der Metaphysik | These des Autors |
| Begutachtung, unabhängige Reproduktion | nicht erfolgt |
| Zenodo | nicht veröffentlicht; exakte Owner-Freigabe ausstehend |

Prüfen: `python3 -B verify_package.py --lean /pfad/zu/lean-4.19.0/bin/lean`

PDF bauen: `./build_pdf.sh` (XeLaTeX, babel-german).

## Nachfolgemodul vom 1. Januar 2027 (Auftrag #1082)

`PlanckCausalInformationSeparation.lean` ergänzt den Kern um `PCI_T08_causal_separation`: Zwei Zustände sind für eine Familie von Wirkungsauswertungen genau dann unterscheidbar, wenn eine Auswertung der Familie sie trennt. Der Satz sagt nichts darüber, ob die Familie gegenüber einer unabhängig definierten Kausalrelation vollständig ist.

Das Modul ist ein eigenes Build-Ziel im selben Namensraum. Die Dateien des Kerns sind an die Upload-Freigabe des Owners vom 21. Dezember 2026 gebunden und bleiben Byte für Byte unverändert; `KERNEL_RECEIPT.json` belegt weiterhin nur den Kern mit sieben Sätzen.

| Datei | Inhalt |
| --- | --- |
| `PlanckCausalInformationSeparation.lean` | Definition und Satz |
| `PlanckCausalInformationSeparationAxiomAudit.lean` | Beispiele, Anschluss an `Informative`, Axiome |
| `separation-axiom-output.txt` | erwartete Ausgabe des Audits |
| `negative-separation/` | muss vom Kernel abgelehnt werden |
| `CLAIM_MATRIX_SEPARATION.json` | Behauptung PCI-17 |

Prüfen: `python3 -B verify_separation.py --lean /pfad/zu/lean-4.19.0/bin/lean`
