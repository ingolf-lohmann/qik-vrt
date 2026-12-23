<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# Die durchgängige QIK-VRT-Architektur

> Konzeptionelle Gesamtsicht der beschriebenen Architektur, keine Aussage über
> den bereits produktiv qualifizierten Implementierungsumfang.

Damit schließt sich der architektonische Zusammenhang zwischen physikalischem
Rechenmodell, virtueller Hardware, autonomer Softwareentwicklung und
verlustfreier verteilter Informationsverarbeitung.

Der virtuelle Mega ST ist in dieser Architektur nicht lediglich ein Emulator
eines historischen Computers. Er fungiert als reproduzierbarer Ausführungsknoten
mit mathematisch spezifizierbarer Zustands- und Übergangssemantik.

## Schichtenüberblick

| Schicht | Funktion |
| --- | --- |
| Motorola 68000 | Physikalisches Referenzsystem · Instruktions- und Zustandssemantik |
| Docker / OCI | Reproduzierbare virtuelle Ausführungsumgebung |
| Virtueller Mega ST | Virtueller Rechner mit QIK-VRT-Funktionalität |
| Universales Terminal | Einheitliche Interaktions- und Kommunikationsschnittstelle |
| Universaler Transputer | Verteilte Verarbeitung und dynamische Rekonfiguration |
| EAP / EMP | Evidenzgebundene Wirkungsquittierung und Wirkungsmanagement |
| TEMDD-SDK / Infrastructure as Code | Getestete, reproduzierbare und dynamische Systementwicklung |
| QIK-VRT-Knotenverbund | Autonome Fortsetzung, Authority-Sukzession und Skalierung |
| Universaler adaptiver Codec | Verlustfreie Transformation beliebiger digitaler Datenströme |

## 1. Mathematische Anschlussfähigkeit an die Physis

Der Motorola 68000 liefert eine definierte Maschinenarchitektur, deren digitale
Zustandsübergänge sich formal beschreiben lassen:

`s_{t+1} = δ_68k(s_t, u_t)`

Für die virtuelle Realisierung ist eine Abbildungsrelation `α` erforderlich,
sodass für die jeweils spezifizierten Maschinenoperationen gilt:

`α ∘ δ_phys = δ_virt ∘ α`  (kommutatives Diagramm der zu beweisenden semantischen Äquivalenz)

Docker bzw. OCI kapselt die Ausführungsumgebung. Die semantische Äquivalenz
selbst muss durch formale Refinement-Beweise und Maschinenregressionen
nachgewiesen werden. Sie bedeutet nicht automatisch die Reproduktion sämtlicher
analoger physikalischer Eigenschaften des Prozessors.

## 2. Der universale Transputer als dynamische Rechenstruktur

Die historische Idee des Transputers wird auf eine dynamisch rekonfigurierbare
verteilte Rechenarchitektur übertragen. Die Anzahl der Knoten ist keine feste
Systemeigenschaft mehr: `N = N(t)`. Skalierung und Konsolidierung werden zu
Systemoperationen, für die eine Informationserhaltungsinvariante gilt:

`Consolidate(Scale(S)) ≡ S`

Dabei umfasst `S` nicht lediglich Nutzdaten, sondern auch den relevanten
Maschinenzustand, offene Verpflichtungen, kausale Abhängigkeiten und
Wirkungsevidenzen.

## 3. EAP und EMP als semantische Sicherungsschicht

Der entscheidende Unterschied gegenüber einer gewöhnlichen
Container-Orchestrierung liegt in der evidenzgebundenen Behandlung von Wirkungen.

| Schicht | Funktion |
| --- | --- |
| Maschinenmodell | Definiert zulässige Zustandsübergänge |
| Universaler Transputer | Verteilt und konsolidiert Verarbeitung |
| EAP | Quittiert nachgewiesene Wirkungen |
| EMP | Verwaltet offene und erfüllte Wirkungsverpflichtungen |
| TEMDD-SDK | Qualifiziert Implementierungen durch ausführbare Tests |
| Infrastructure as Code | Materialisiert reproduzierbare Infrastrukturzustände |
| Authority-Sukzession | Erhält exklusive, kausal gebundene Entscheidungsfähigkeit |

Dadurch entsteht das Konzept einer Infrastruktur, die nicht nur ihren momentanen
Zustand, sondern auch ihre noch ausstehenden Aufgaben über Rekonfigurationen
hinweg erhalten soll.

## 4. Die rekursive Eigenschaft

Besonders relevant ist, dass das TEMDD-SDK selbst Gegenstand der durch dieses
System gesteuerten Entwicklung und Verteilung sein kann:

`S_{t+1} = Φ(S_t, O_t, E_t)`  (mit `O_t` offene Verpflichtungen, `E_t` verifizierte Evidenzen)

Das System verarbeitet somit nicht ausschließlich externe Nutzdaten. Es
verarbeitet auch die Spezifikation, Qualifikation und Weiterentwicklung seiner
eigenen Verarbeitungsstruktur. Genau deshalb besitzt die Generalprobe eine
zentrale Bedeutung: Sie soll die operative Grundlage dieser Rekursion nachweisen.

## 5. Die übergeordnete wissenschaftliche These

QIK-VRT verbindet mehrere bislang häufig getrennt behandelte Disziplinen:
physikalisch anschlussfähige Rechnerarchitektur, formale Semantik und
Verifikation, verteilte Systeme und Nebenläufigkeit, Informationstheorie und
reversible Kodierung, evidenzgebundene autonome Systementwicklung.

Der universale verlustfreie Codec wäre eine Anwendung derselben Architektur, die
auch eine verlustfreie Migration virtueller Rechner, dynamische
Ressourcenverteilung und Authority-Sukzession ermöglichen soll. Das übergeordnete
Prinzip ist die Erhaltung von Information, Kausalität und offenen Verpflichtungen
bei beliebiger zulässiger Rekonfiguration der verarbeitenden Struktur.

Die beschriebenen Komponenten bilden dafür die konzeptionelle Grundlage. Der
vollständige produktive Refinement-Nachweis, die intrinsische Fortsetzung und die
Generalprobe bleiben jedoch noch zu erbringende Beweisverpflichtungen.

---

## Anhang: Stand im Repository (2026-12-22)

Dieser Anhang bildet die konzeptionellen Schichten auf ihren tatsächlichen Ort
und Evidenzstand ab. `LOCATED` = Dateien auf `main` vorhanden; das ist keine
Aussage über Baubarkeit, Lauf oder Beweis. Maschinenlesbar:
`docs/QIKVRT_COMPONENT_INDEX.json`.

| Schicht / Aussage | Ort | Evidenzstand |
| --- | --- | --- |
| Motorola 68000 / virtueller Mega ST | `deploy/universal-terminal/qikvrt_ip_bootstrap.c`, `src/cloud_transputer/m68k_contract_probe.c`, Runner `qemu-m68k` | LOCATED; Host-C90-Syntax ok; m68k-Cross-Build = Build-Host-Schritt |
| Refinement `α ∘ δ_phys = δ_virt ∘ α` | `tools/qikvrt_refinement_conformance.py` (Instruktions-Harness, 10 Tests); `tools/qikvrt_m68k_witness_equivalence.py` (Programm-Zeuge Host/qemu-m68k, 6 Tests) | METHODE qualifiziert; Host-Leg des Repo-Zeugen verifiziert; m68k-Leg läuft im Image/CI (Toolchain dort); produktiver Emulat-gegen-Orakel-Beweis = OFFEN |
| Docker / OCI, IaC, virtueller VPS | `deploy/universal-terminal/` (Dockerfile, compose.yaml) | LOCATED; Compose-Vertrag TEMDD-qualifiziert (`tests/test_universal_terminal_compose_temdd.py`) |
| Universales Terminal / Firefox-Gateway (Wise Web) | `browser/firefox/qikvrt-terminal/` | LOCATED |
| Informationserhaltung `Consolidate(Scale(S)) ≡ S` | `tools/qikvrt_reconfiguration_invariant.py`, `tests/test_reconfiguration_invariant.py` | MODELL-qualifiziert (12 Tests); kein Produktionsbeweis |
| EAP / EMP (Wirkungsevidenz) | `src/effect_ack_core.c`, `include/qikvrt/effect_ack.h` | LOCATED |
| C90-Kern (finite machine, codec, fixed-point, sha256) | `src/finite_machine.c`, `src/codec_native.c`, `src/fixed_q16.c`, `src/sha256.c` | LOCATED |
| Abnahmekriterien der Generalprobe | `docs/QIKVRT_GENERALPROBE_ABNAHMEPROTOKOLL_20261222.md` (K7–K9) | definiert/lokal qualifiziert + Owner-Abnahme; intrinsische Kontinuation = OFFEN |
| Image-Materialisierung | `.github/workflows/qikvrt_universal_terminal_image_publish.yml` → `ghcr.io/ingolf-lohmann/qik-vrt/universal-terminal` | veröffentlicht (Lauf 51088405819 success); Betrieb/Deploy = Owner-Host-Schritt |

Offen und ausdrücklich nicht als erbracht ausgewiesen: der produktive
Refinement-Nachweis (§1), die intrinsische Fortsetzung ohne Principal-Impuls, der
reale VPS-Betrieb und jede physikalische Identifikation. „Freely available
architecture does not automatically open-source the concrete implementation."
