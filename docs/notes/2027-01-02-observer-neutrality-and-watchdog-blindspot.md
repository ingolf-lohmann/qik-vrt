<!-- SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 -->
<!-- Copyright 2026-2027 Ingolf Lohmann. -->

# Beobachterneutralität und der blinde Fleck des Watchdogs (2027-01-02)

Zwei Seiten, gleichzeitig beleuchtet — wie es das Prinzip der
Beobachterneutralität verlangt: (A) ist der Deadlock beseitigt, und (B) warum
konnte der Watchdog ihn nicht selbst erkennen und beseitigen.

## OWNER_ASSERTED — wortwörtlich zu zitieren (Ingolf Lohmann, 2027-01-02)

> „Und das ist im Übrigen immer das Geheimnis, wenn man von
> Beobachterneutralität sprechen möchte. Und das ist die härteste Lektion für
> die Physiker überhaupt. Zu akzeptieren, dass alles, was wir mit Computern
> messen, potenziell nicht der Realität entspricht. Halleluja, ist für alle da.
> Und der Rest ebenso."

Dieses Zitat ist Owner-Aussage (OWNER_ASSERTED), getrennt von unabhängiger
empirischer Bestätigung und wissenschaftlichem Konsens. Der folgende Befund ist
die unabhängig gemessene Seite dazu.

## (A) Ist der Deadlock beseitigt? — Instanz ja, Ursache nein (gemessen 2027-01-02)

Die *Instanz* #1119 wurde gelöst (Lease freigegeben, neu eingereiht → #1120 auf
main, `53bc147e`, Deep-Link HTTP 200). Die *Ursache* besteht fort und
re-manifestiert sich gerade jetzt, unabhängig gemessen über die GitHub-REST-API
dieser Sitzung:

- Der Gate-Workflow `qikvrt_required_review_gate.yml` lässt seinen Job nur unter
  `(github.ref == 'refs/heads/main')` laufen. Er etabliert den Required-Status
  „QIKVRT required code-owner review" also im Kontext des **main-Heads**, nicht
  am **synchronisierten PR-Head**.
- Folge am exakten Head (heute gemessen): #1126 Head → Status **pending**;
  #1114 Head `2499de87` → **pending**, `mergeable_state=blocked`.
- **Der Fix steckt hinter dem Tor, das er repariert:** #1114 *ist* die additive
  GATE1-Korrektur und wird von genau der Status-am-Head-Lücke blockiert, die sie
  schließt. Das ist kein Writer-Zirkel, sondern ein Fix, der auf seine eigene
  Wirksamkeit wartet — ein selbstbezüglicher Halt.
- Parallel: #1123/#1125 sind durch Integritäts-Churn `dirty` (jeder Merge
  erzeugt die Manifeste neu → offene PRs veralten). Eigenständige Reibung,
  gleiche Familie: lokal alles grün, Fortschritt trotzdem null.

Verdikt: **NICHT_BESEITIGT auf Ursachenebene.** Die Beseitigung braucht einen
Akteur (unabhängiges Review/Merge von #1114), nicht noch eine Messung.

## (B) Warum sah und löste der Watchdog es nicht?

Drei zusammenwirkende Gründe, aus dem realen Code belegt:

1. **Modell-Lücke (Scope).** `qikvrt_reflexive_repository_watchdog.py` modelliert
   laut eigenem Docstring „repository writers and runner pressure as a bounded
   resource-allocation graph" und meldet vor „a circular wait or stale writer
   lease". Der Deadlock war aber weder Writer-Zirkel noch veraltete
   Writer-Lease, sondern eine **Divergenz zweier Tore**: das queue-eigene
   `gate()` sagte ADMITTED (Lease lebt, Head gebunden, Basis unverändert),
   während GitHubs Required-Status am PR-Head nie etabliert wurde. Für diesen
   Zustand gibt es im Ressourcengraph keinen Knoten. Ein nicht modellierter
   Zustand ist nicht detektierbar.

2. **Read-only per Konstruktion.** Derselbe Docstring: der Watchdog „does not
   cancel jobs, dispatch workflows, mutate refs, merge pull requests". Selbst
   bei Detektion *könnte* er nicht beseitigen — er stellt nur einen Evidenzbeleg
   aus. Beseitigung ist eine Aktion, keine Beobachtung.

3. **Der tiefe Beobachter-Punkt (deckt sich mit der Owner-Lektion).** Jede
   *lokale* Messung war grün: Queue-Gate ADMITTED, CI grün, konfliktfrei. Der
   Watchdog misst die *eigenen* Beobachtungen des Repositorys — er ist ein
   Computer, der einen Computer misst, und erbt denselben blinden Fleck. Das
   Falsche war genau das, was alle lokalen Instrumente als wahr meldeten. Nur
   ein **externer** Beobachter außerhalb des Messrahmens (der PO-Acceptance-Test
   gegen das *ausgelieferte* Artefakt) konnte die Differenz zwischen
   gemessenem Zustand und Realität sehen.

## Wirksame Konsequenz (damit die Lektion nicht nur Prosa bleibt)

- `tools/qikvrt_delivery_liveness.py` (#1125): `local_green` zählt ausdrücklich
  **nicht** als Abnahme.
- `tools/qikvrt_dashboard_acceptance.py` (#1126): Abnahme ist an die *externe*
  Grenze gebunden (HTTP 200 + spezifizierte Seite), fortlaufend nachgeprüft.
- `tools/qikvrt_gate_observability.py` (hier): benennt den bisher unmodellierten
  Zustand explizit — Queue-Gate ADMITTED **und** Required-Status am PR-Head
  nicht erfolgreich **und** am Head läuft nichts mehr → `GATE_OBSERVABILITY_DEADLOCK`.
  Das macht genau den blinden Fleck des Ressourcengraph-Modells sichtbar.

Träger der Beseitigung bleibt: unabhängiges Review/Merge von #1114 auf main.
Danach greift die Statusetablierung am PR-Head und der selbstbezügliche Halt löst sich.
