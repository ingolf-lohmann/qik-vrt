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

## Zweites Nachfolgemodul vom 1. Januar 2027 (Auftrag #1082, Punkte 3 bis 5)

`PlanckCausalInformationCapture.lean` nimmt das geprüfte Ergebnis des ersten Schritts (`PCI_T08`) als Eingabe und verbindet es mit dem formalen Kern des Repositorys. Der Kern wird gelesen und nicht verändert: `QIKVRTEffectAck.Mediation` (vollständige Mediation im EFFECT_ACK-Modell) und `QIKVRTFormalization.Decision.ObservationSufficiency` (Faserkonstanz).

| Satz | Aussage |
| --- | --- |
| `PCI_T09_joint_evaluation_kernel` | Der Kern der gemeinsamen Auswertung ist der Durchschnitt der Kerne ihrer Mitglieder. |
| `PCI_T10_capture_iff_kernel_inclusion` | Erfassungsvollständigkeit ist Kerninklusion: Die Aufzeichnung erfasst jeden unterscheidbaren Wirkungsbeitrag genau dann, wenn die Wirkung auf den Fasern der Aufzeichnung konstant ist. |
| `PCI_T11_preservation_does_not_capture` | Gegenmodell mit vier Geschichten: `(1,0)` und `(1,1)` stimmen in `E(x,y) = x` überein und unterscheiden sich in `W(x,y) = y`. Erhaltung von `E` allein erfasst `W` nicht. |
| `PCI_T12_complete_mediation_does_not_capture` | Im EFFECT_ACK-Modell des Kerns gibt es zwei ausgeführte Wirkungen mit derselben Aufzeichnung (DONE, keine offene Frage, keine nächste Pflichtprüfung) und verschiedener Wirkung. Vollständige Mediation erzwingt keine Erfassungsvollständigkeit. |

Antwort auf Punkt 5 für den formalen Kern: Erfassungsvollständigkeit ist dort kein Satz, sondern eine zusätzliche Voraussetzung, und `PCI_T10` sagt, welche. Sie ist von vollständiger Mediation unabhängig; das Audit zeigt auch ein Modell, in dem sie gilt. Besteht die Aufzeichnung aus einer Quittierungs- und einer Fortsetzungsfamilie, ist `CaptureComplete` die Formel `F_K(v) ≠ 0 ⇒ Q(v) ∨ B(v)` in Mengenform (Beispiel im Audit).

Grenzen: Der Wirkungswert ist eine zum Modell hinzugenommene Funktion; das Modell selbst kennt keinen Wirkungsbeitrag. Die Sätze sagen nichts über das laufende System (Executor, EMP-Ledger) und nichts über die Natur. `ker F_kausal = ker Ω` wird nicht als bewiesen behandelt. Nicht formalisiert sind die lineare Fassung über R², die Rangaussage aus Punkt 2 sowie die Punkte 1, 6 und 7 des Auftrags.

| Datei | Inhalt |
| --- | --- |
| `PlanckCausalInformationCapture.lean` | Definitionen und Sätze `PCI_T09` bis `PCI_T12` |
| `PlanckCausalInformationCaptureAxiomAudit.lean` | Formel des Auftrags, Abschlussbedingung, positive Richtung mit dem bestehenden Kernsatz, Axiome |
| `capture-axiom-output.txt` | erwartete Ausgabe des Audits |
| `negative-capture/` | muss vom Kernel abgelehnt werden |
| `CLAIM_MATRIX_CAPTURE.json` | Behauptungen PCI-18 bis PCI-21, SHA-256 der gelesenen Kernquellen, Quellenbindung |

Prüfen: `python3 -B verify_capture.py --lean /pfad/zu/lean-4.19.0/bin/lean`

## Überarbeitete Fassungen vom 1. Januar 2027

Die Fassungen vom 21. und 22. Dezember 2026 bleiben unverändert erhalten. Daneben stehen zwei neue:

| Datei | Was neu ist |
| --- | --- |
| `QIK-VRT_Planck_Kausale_Information_DE_2027-01-01.pdf`, `.tex` | „Das Wichtigste in sieben Sätzen“ am Anfang; neues Kapitel „Uhrwerk, Schnappschuss, Rückblick: Nebenwirkungen des Superdeterminismus“; im formalen Kern die Fortsetzung der Kette bis `PCI_T24`; die Quellen dazu |
| `Der_entscheidende_Unterschied_Allgemeinverstaendlich_2027-01-01.md` | neu geschrieben: kürzer, mit dem Uhrwerk, dem Schnappschuss und dem Vorrang des Rückblicks als rotem Faden, und mit dem Anschluss an das Quittieren |

Die Aussage „Die Prognose kann nie so sicher sein wie der Rückblick“ ist in beiden Texten als These des Autors gekennzeichnet, mit ihren Stützen (Heisenberg 1930; Aharonov, Bergmann, Lebowitz 1964) und ihrem Widerspruch (Einstein, Tolman, Podolsky 1931). Sie ist kein Satz der Beweiskette. Die neuen Quellen sind über Zusammenfassungen und Sekundärquellen geprüft, nicht am Original.

PDF neu bauen: dreimal `xelatex QIK-VRT_Planck_Kausale_Information_DE_2027-01-01.tex` mit `SOURCE_DATE_EPOCH=1798761600`.
