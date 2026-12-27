<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT: Kontingentregler, Version 1

**Stand:** 2026-12-23 · **Status:** Entwurf mit Implementierung; Wirkung im Betrieb noch zu messen.
**Idee:** Ingolf Lohmann (Mess- und Regelungstechnik, der Topf darf nicht überkochen).
**Formalisierung und Code:** Claude (Anthropic).

## 1. Regelkreis

| Teil | Hier |
|---|---|
| Regelgröße | verbleibendes API-Kontingent, abgelesen an der Antwort auf einen echten Aufruf; ein abgelehnter Aufruf drosselt immer |
| Störgröße | Pushes, Pull Requests, Kommentare |
| Regler | gemeinsamer Baustein `qikvrt_quota_governor.yml` |
| Stellglied | Zulassung der Folge-Workflows |
| Stabilitätsmaß | Verstärkung = Folgeläufe je äußerem Ereignis |

## 2. Regel

Ein Folge-Workflow läuft nur, wenn der verbleibende Anteil des Kontingents nach Abzug von 100 Aufrufen Sicherheitsabstand
mindestens so groß ist wie

`max(Reserve, verbleibender Anteil der Stunde − 35 Prozentpunkte)`

- Die **Reserve** gehört wichtigerer Arbeit und wird nie angetastet.
- Der zweite Teil verhindert, dass das Kontingent schon zu Beginn der Stunde verbraucht wird.
- Weniger wichtige Arbeit wird zuerst gedrosselt.

| Workflow | Reserve |
|---|---|
| CI, Prüf-Gates, Rundlaufkette | ungeregelt |
| Watchdog bei ausdrücklichem Start, PR-Ereignis oder Issue | ungeregelt |
| Watchdog bei `workflow_run` und `push` (seit 24.12.2026) | 60 % |
| Promotion | 30 % |
| Draft-PR-Fortsetzung | 40 % |
| Issue-Agent-Abschluss | 50 % |
| Backlog-Executor | folgt nach PR #833 |

Ein ausdrücklicher Start von Hand wird immer zugelassen. Ist das Kontingent nicht lesbar, wird gedrosselt.

**Seit 24.12.2026:** Nach der ersten Ablehnung merkt sich der Regler deren Rücksetzzeitpunkt im Actions-Cache und lässt bis dahin keine geregelte Arbeit zu, ohne eigenen Messaufruf (`docs/QIKVRT_GOVERNOR_REFUSAL_MEMORY_20261224.md`).

**Befund vom 2026-12-24:** Der kostenlose Endpunkt `rate_limit` meldete 2900 freie Aufrufe, während GitHub dreieinhalb
Minuten lang ablehnte. Der Regler ließ deshalb weiter zu. Seitdem misst er an einem echten Aufruf.

## 2a. Verbrauch je Lauf (gemessen am 27.12.2026)

Der Regler verteilt das Kontingent, er spart nichts. Gemessen wurde lesend mit einem Zähler vor jeder Abfrage; Schreibzugriffe waren gesperrt. Übersprungene Läufe kosten keine Abfrage.

| Werkzeug | Abfragen je Lauf vorher | nachher |
|---|---|---|
| Synchronisierung der PRs (`qikvrt_pr_sync.py`) | 104 lesend, 11 abgelehnte Schreibversuche | 13 |
| Issue-Agent-Abschluss | 30 | 4 |
| Watchdog, Beobachtung | 24 | unverändert |
| Promotion, Suche | 5 | unverändert |
| Automatischer Merge ohne reifen PR | 4 | unverändert |
| Selbstentwicklung, Auswahl neuer Arbeit | bis 121, nur nach Uhr oder Merge | unverändert |
| Prüfautomat ohne PR-Nummer, von der Synchronisierung gestartet | 500 bis 700 (hochgerechnet aus 97 für 22 PRs) | 2, mit Nummer |

**Hauptursache war eine Schleife:** Jede Bewegung von `main` zog dieselben veralteten PRs nacheinander nach, jeden mit voller CI; jede beendete CI weckte die nächste Synchronisierung und alle übrigen Verbraucher; der nächste Merge machte alles wieder veraltet. Vom 26.12., 12:00 UTC bis 23:15 UTC waren das 81 gestartete CI-Läufe, über 50 davon für fünf PRs, #722 allein 14-mal. Drei der fünf (#568, #722, #890) darf der automatische Merge gar nicht mergen.

**Seitdem:** Neben einem PR, der auf aktuellem Stand geprüft wird und landen kann, wird kein weiterer nachgezogen (höchstens zwei Stunden lang). Was eine Einzelfreigabe braucht, wird nur nachgezogen, wenn es in der Schlange steht. Ein nachgezogener und rot geprüfter PR ruht 24 Stunden oder bis sein Autor ihn ändert.

## 3. Warum nichts verloren geht

Die geregelten Workflows leiten ihre Arbeit aus dem dauerhaften Zustand des Repositorys ab, nicht aus dem Ereignis.
Gedrosselte Arbeit holt das nächste Ereignis oder der einzige Taktgeber nach, dessen Verspätung mehrere Stunden
betragen kann.

## 4. Was bewiesen ist

`formalization/QuotaGovernor.lean`, Lean 4.19.0, ohne Mathlib, ohne `sorry`, ohne eigene Axiome.

| Aussage | Satz |
|---|---|
| Geregelte Arbeit tastet die Reserve nie an, egal wie viele Anfragen kommen | `never_boils_over` |
| Das gilt auch für bis zu m gleichzeitige Zulassungen auf denselben Messwert | `simultaneous_safe` |
| Nach der Freigabe wird wieder zugelassen | `admitted_after_release` |
| Verstärkung höchstens ½: Eine Störung x verursacht insgesamt höchstens 2x | `half_gain_bounded` |
| Verstärkung 2: Die Folgen wachsen über jede Grenze | `double_gain_unbounded` |

**Voraussetzung der Sätze:** Zugelassen wird nur, wenn über der Reserve noch m·c frei ist (c = Höchstkosten eines
Laufs). Der Code setzt m·c = 100 Aufrufe an. Das ist eine Schätzung; c ist noch nicht gemessen. Ungeregelte Arbeit kann das Kontingent weiterhin aufbrauchen. Auf GitHub begrenzt zusätzlich die Tiefe der
Auslöseketten das Wachstum.

## 5. Messwerte vom 2026-12-23 (UTC)

| Fenster | Läufe je Minute | Verstärkung | verdrängt |
|---|---|---|---|
| Sturm, 12:15 bis 12:45 (erste 1000 Läufe) | mindestens 33,3 | 7,2 | 406 |
| vier Workflows abgeschaltet, 13:20 bis 13:39 | 6,0 | 1,7 | 16 |
| Draft-PR-Fortsetzung wieder an, ohne Regler, 13:39 bis 13:52 | 12,0 | 12,6 | 40 |

**Auswertung der letzten Zeile:** In das Fenster fielen ein Push auf main und ein neues Issue. Auf das Ende der
Fortsetzung hört kein Workflow, sie kann daher nichts verstärken; 22 ihrer Läufe wurden ohne Verbrauch übersprungen.
Die Verstärkung nach Laufzahl ist als Maß zu grob. Maßgeblich sind **ausgeführte** Läufe, ohne übersprungene und
ohne solche, die schon in der Warteschlange abgebrochen wurden: 4,4 je Minute vorher, 6,6 mit Fortsetzung und Push.

## 6. Weiterer Befund

Die letzten 100 Läufe der Issue-Verarbeitung sind fehlgeschlagen. Der untersuchte Lauf scheiterte an einem
Merge-Konflikt im Issue-Branch, den kein Neustart löst. Trotzdem startet jedes CI-Ende neue Versuche. Das ist hier
nicht geändert.
