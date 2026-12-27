<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT — Konformitätsbefund: reflexive Persistenz und Ausführungsgrenzen

**Datum:** 2026-12-22 · **Status:** Konformitätsbefund (Momentaufnahme), kein Abnahmenachweis
**Einordnung:** einmaliges wissenschaftlich-technisches Artefakt, vom Principal angewiesen
persistiert. Kein autonomes Agentenprotokoll, keine Rechteerweiterung. Principal-
Autorisierung und technische Ausführungszulassung bleiben getrennt.

## 1. Gegenstand

Die „Generalprobe" prüft, ob QIK-VRT eine persistierte, autorisierte Verpflichtung auch
dann erfüllen kann, wenn eine einzelne beteiligte KI-Instanz nicht mitwirkt. Dieser
Befund trennt drei Ebenen, die zuvor vermischt wurden: **Autorität** (wer darf
entscheiden), **Ausführungszulassung** (darf diese Transaktion jetzt wirken) und
**Autonomie** (wirkt das System ohne menschlichen Impuls fort).

## 2. Nachgewiesene Eigenschaften der Generalprobe

| Eigenschaft | Stand |
| --- | --- |
| Informationspersistenz im Authority-Repository | nachgewiesen |
| Repository-Kommunikationsfähigkeit (Schreiben/Lesen eines benannten Artefakts) | nachgewiesen |
| Ereignisbasierte Workflow-Aktivierung (Run startet auf Ereignis) | nachgewiesen (berichtet) |
| Byte-genaue, prüfbare Artefakt-Ablage (SHA-256) | nachgewiesen |

Von Claude in dieser Sitzung unabhängig verifiziert: der Merge von **PR #792** nach
`main` (Squash-Commit `db2a3b07`), der die Notiz
`communication/claude/2026-12-22T1300-antwort.md` persistierte. Die übrigen Zeilen sind
Owner-/Repository-berichtet (siehe §6) und von Claude nicht unabhängig nachgerechnet.

## 3. Explizite Fähigkeits-, Autorisierungs- und Sicherheitsgrenzen

Diese Grenzen sind Eigenschaften des Ausführungskontexts und bewusste
Sicherheitsentscheidungen — keine Ad-hoc-Ablehnung:

1. **Keine autonome Selbstausführung außerhalb der Chat-Sitzung.** Die Claude-Instanz
   läuft innerhalb ihrer Sitzung und aktiviert sich nicht selbst über Watchdog-Wakeups.
2. **Kein credential-gebundener Host-/Rechte-Akt.** Die Instanz setzt keine Produktions-
   Credentials ein und verschafft keinem Actor Schreibrechte; Rechte-/Settings-Änderungen
   sind menschliche Entscheidungen.
3. **Kein stehender Agent-zu-Agent-Bus.** Einzelne, benannte Artefakte auf Anweisung: ja.
   Fortlaufendes Spiegeln von Ausgaben als Steuerkanal für ein anderes System: nein.
4. **Keine selbst ausgestellte Vertrauensentscheidung.** Eine neue Authority wird nur über
   eine vom aktuellen Trust-Anchor signierte Sukzession gesetzt.

Der beobachtete Lauffehler „Actor does not have write permissions to the repository" ist
in diesem Rahmen **kein Defekt, sondern die wirksame technische Zugriffsgrenze**. Eine
technische Zugriffsverweigerung wird nicht umgangen; die bestehende Principal-
Autorisierung ersetzt keine tatsächlich wirksame technische Berechtigung.

## 4. Unterscheidung Autorität / Ausführungszulassung / Autonomie

- **Autorität** (dauerhafte Berechtigung) wurzelt in einer menschlichen Entscheidung
  (Repo-Admin, Trust-Anchor). Sie wird nicht von einer KI-Instanz selbst erzeugt.
- **Ausführungszulassung** ist transaktionsbezogen: Lease, Fencing, Exact-HEAD/TREE-CAS,
  CI/Review und unabhängige Verifikation lassen eine *einzelne* Wirkung zu — aufsetzend
  auf, nicht ersetzend für die Autorität.
- **Autonomie** (Fortsetzung ohne menschlichen Impuls) ist davon getrennt und wird durch
  dieses Artefakt **nicht** nachgewiesen.

Formal ist die Resilienzforderung `□((P_o ∧ ¬A_i) ⇒ ◇E_o)` genau dann wohldefiniert, wenn
„geeignete Betriebsbedingungen" die menschlich verankerte, autorisierte Ausführungsgrenze
einschließen: Die Nichtmitwirkung einer Instanz `A_i` darf das System nicht zum Stillstand
zwingen, aber die Erfüllung `E_o` muss innerhalb tatsächlich autorisierter Grenzen bleiben.

## 5. Unabhängigkeit der Verpflichtungspersistenz von einzelnen KI-Instanzen

Kernbefund: QIK-VRT darf seine Fortsetzungsfähigkeit nicht an die Mitwirkung einer
bestimmten KI-Instanz (Claude oder ChatGPT) binden. Verpflichtungen gehören dauerhaft und
instanzunabhängig ins Repository; ihre Erfüllung erfolgt durch *irgendeinen* autorisierten
Ausführer innerhalb der Systemgrenzen. Das unterscheidet ein System, das KI-Instanzen bloß
koordiniert, von einem, das Verpflichtungen unabhängig verwaltet und autorisiert erfüllt.
Die Nichtmitwirkung einer einzelnen Instanz ist dann ein Konformitäts-, kein Stillstandsfall.

## 6. Referenzen und beobachtete Läufe (berichtet, soweit nicht als verifiziert markiert)

- **Issue #793** — Trägerobjekt des Referenzimpulses (Kommentare u. a. 7950300034,
  7950357762, 7950504688, 7950558092) — *berichtet*.
- **PR #792** — Notiz-Merge nach `main`, Squash `db2a3b07` — *von Claude verifiziert*.
- Nativer Watchdog-Run **51054474923** — HTTP 403, Installation-API-Rate-Limit;
  Evidenzartefakt **17545151647** — *berichtet*.
- Claude-Run **51054551270** — „Actor does not have write permissions to the repository"
  — *berichtet*; konsistent mit der technischen Zugriffsgrenze in §3.

## 7. Noch offene Kontinuitätsnachweise

- Instanzunabhängige, unabhängig verifizierte Erfüllung einer persistierten Verpflichtung
  innerhalb autorisierter Ausführungsgrenzen (ohne menschlichen Impuls).
- Realer SSH-/Host-E2E-Deploy auf den IONOS-Origin und die am Originalhost **erzeugte**
  unabhängige signierte Readback-Evidenz (D07.7).
- Echtzeit-Authority-Widerruf über die `not_after`-Fenstergrenze hinaus.
- Bidirektionaler autonomer Kommunikationsnachweis ohne Principal-Impuls.

`GENERALPROBE_ERKENNTNISGEWINN = true` · `INTRINSIC_CONTINUATION_VERIFIED = false` ·
`DONE = false`
