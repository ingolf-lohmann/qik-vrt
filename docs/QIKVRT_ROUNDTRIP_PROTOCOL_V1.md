<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT: Rundlaufprotokoll ChatGPT ↔ Claude, Version 1

**Stand:** 2026-12-23 · **Status:** Entwurf mit Implementierung, kein Abnahmenachweis.
**Work Units:** #793 (Rundlauf), #765 (Verpflichtungskette), Nachfolger von PR #791.
**Beitrag:** Auftrag und Autonomiekriterium Ingolf Lohmann; Formalisierung, Entwurf und Code Claude (Anthropic).

## 1. Ziel

Eine Verpflichtung läuft vom Auftraggeber zum Ausführenden und als geprüftes Ergebnis zurück,
ohne dass ein Mensch Informationen überträgt, anstößt oder repariert. Freigaben bleiben beim
Menschen und zählen nicht als Mangel.

Die Kette nutzt vorhandene Teile: Issue #765, den Checkpoint-Ref
`refs/qikvrt/watchdog-readback/765/checkpoint`, `claude.yml` und den Watchdog. Es gibt keine
zweite Control Plane und keinen neuen Zeitplan.

## 2. Was bewiesen ist

Geprüft mit Lean 4.19.0, ohne Mathlib, ohne `sorry`, ohne eigene Axiome.
Die Prüfung lief lokal in der Claude-Sitzung, noch nicht in der CI.

| Aussage | Satz |
|---|---|
| HAI = 0 und HCI = 0, einzeln gelesen, genügen nicht für Autonomie | `individually_unneeded_not_sufficient` |
| Ein Auftrag geht trotz Abstürzen und Doppelstarts nie verloren | `never_lost` |
| Jede Stufe wirkt höchstens einmal | `effect_at_most_once` |
| Löschen beim Abholen kann den Auftrag endgültig verlieren | `early_delete_loses`, `lost_is_final` |
| Speichern ohne Prüfung der Stufe kann doppelt wirken | `unguarded_duplicates` |
| Gelingt jede Stufe immer wieder, wird der Auftrag abgenommen | `eventually_accepted` |
| Die Übergabe ist genau dann autonom, wenn der Auslöser zum System gehört | `handoff_autonomous_iff` |

Dateien: `formalization/ObligationAutonomy.lean`, `formalization/HandoffProtocol.lean`,
`formalization/WideningTimer.lean`.

**Grenze:** Bewiesen ist das Modell. Dass der Python-Code und GitHub ihm entsprechen, zeigen
nur Tests und Läufe. Im Code gilt „höchstens einmal“ für die *anerkannte* Wirkung, also den ACK im
Checkpoint. Kommentare und Vorschlags-Branches aus gescheiterten Versuchen können daneben bestehen.

## 3. Auftragsformat

Ein Kommentar in #765, geschrieben von OWNER, MEMBER oder COLLABORATOR, nicht von einem Bot:

```text
QIKVRT_<NAME>_V1
QIKVRT_DISPATCH: claude
QIKVRT_EXPECT: digest
<Auftragstext>
```

| `QIKVRT_EXPECT` | Was die Prüfung feststellt |
|---|---|
| `answer` (Standard) | Herkunft und Vorhandensein der Antwort. **Nicht** ihre inhaltliche Richtigkeit. |
| `digest` | Die Zeile `QIKVRT_DIGEST_ACK: <Kommentar-ID> <SHA-256> <HEAD>`; der Prüfer rechnet den Hash selbst nach. |
| `commit` | Commit auf eigenem Branch, gebunden an HEAD, Patch-Hash und Lauf; nur Pfade aus `QIKVRT_ALLOW_PATH: <pfad>`. Kein Merge. |

`QIKVRT_ALLOW_PATH` ist bei `commit` Pflicht und mehrfach möglich; ein `/` am Ende erlaubt den Ordner.
`.github/`, `policy/`, `state/`, die KI-Einstiegsdateien und die Kette selbst sind immer gesperrt.

## 4. Ablauf

| Schritt | Auslöser | Dauerhafter Zustand danach |
|---|---|---|
| 1 OBSERVE | Auftragskommentar | `pending` |
| 2 DISPATCH | gleicher Lauf | Absicht mit Schlüssel und Versuch, **vor** dem Start gespeichert |
| 3 RECEIVE | `repository_dispatch` | unverändert; Auftrag wird aus der Authority neu hergeleitet |
| 4 THINK | gleicher Lauf, nur Leserechte | unverändert |
| 5 PUBLISH | gleicher Lauf, ohne Modell | Antwort, zuletzt Laufbeleg |
| 6 VERIFY, ACK | eigener Blick nach 1, 2, 4, 8 … Minuten | `acked` samt Beleg, in einem CAS-Schritt |
| 7 CONTINUE | gleicher Lauf | nächste Verpflichtung |

**Befund vom 2026-12-23, 17:28 UTC:** GitHub meldet das Ende eines mit dem Workflow-Token gestarteten Laufs nicht
(0 von 500 Folgestarts). Der Wecker stand deshalb auf dem nächsten Tag; mit Zugang wäre auch eine Antwort liegen
geblieben. Seitdem schaut die Kette nach jedem Start selbst nach.

Fortlaufender Betrieb: Solange eine Verpflichtung offen ist, schläft ein Wecker-Job genau bis zu ihrem nächsten
Termin und startet die Kette dann erneut; wartet weitere Arbeit, geht es sofort weiter. Ist nichts offen, gibt es
keinen Wecker und keinen Verbrauch. Ein Lauf ohne Beleg wird an seinem Namen erkannt (Schlüssel und Versuch),
sodass nach 5 statt 45 Minuten neu versucht wird. Reicht das Claude-Kontingent nicht, wächst der Abstand, bis es wieder reicht. Ist das API-Kontingent von GitHub
erschöpft, steht der Wecker genau auf dem Zeitpunkt, an dem GitHub es wieder freigibt. Scheitert ein Zyklus aus anderem Grund, folgt der nächste nach 5, 10, 20 … Minuten;
ein geweckter Lauf ist selbst der letzte Wecker und muss deshalb immer einen neuen stellen (Befund 14:17:27 UTC).

Verlorene Ereignisse und fällige Neuversuche holt der einzige Taktgeber des Repositorys nach: Jeder beendete
Wakeup startet die Kette, auch wenn er selbst anhält, weil alte Watchdog-Läufe ungeklärt sind.
**Befund vom 2026-12-23:** Versuch 2 des ersten Testauftrags war ab 09:44:09 UTC fällig und bis 09:52 UTC
nicht gestartet. Der Wakeup lief real etwa alle fünf bis sieben Stunden und scheiterte viermal in Folge an
sieben seit September und Oktober hängenden Läufen.

## 5. Die vier Annahmen und ihre Absicherung

### A1. Der Speicher verliert nichts

- **Abgesichert:** Der Auftrag bleibt `pending`, bis der ACK gespeichert ist. Geschrieben wird nur per
  CAS gegen den gelesenen Vorgänger. `check_monotony` lehnt jede Version ab, in der etwas fehlt.
- **Offen:** Ein Administrator kann den Ref löschen. Offene Aufträge entstehen dann aus den
  Kommentaren neu, die Liste der erledigten nicht; sie könnten erneut laufen.
- **Prüfung:** Ref-Commit vor und nach dem Test vergleichen; der alte muss Vorfahr des neuen sein.

### A2. Wirkung und Fortschritt werden gemeinsam gespeichert

- **Abgesichert:** ACK und vollständiger Beleg liegen in einem Commit. Eine Antwort, deren Lauf danach
  scheiterte, wird übernommen und nicht neu erzeugt. Ein überholter Versuch darf nicht veröffentlichen.
- **Offen:** GitHub-Kommentar und Checkpoint sind zwei Systeme. Zwischen der letzten Prüfung und dem
  Schreiben bleibt ein kurzes Fenster. Für E-Mail, Zahlung oder Deployment ist die Kette **nicht** zugelassen.
- **Prüfung:** Lauf nach der Antwort abbrechen; danach genau ein ACK und eine Antwort.

### A3. Die Prüfinstanz ist unabhängig und prüft richtig

- **Abgesichert:** Der Prüfer ist fester Code ohne Modell, in einem anderen Workflow. Er liest Lauf,
  Antwort, Commit und Pfade selbst zurück. Text des Modells kann die gebundenen Felder nicht verändern.
- **Offen:** Ausführung und Prüfung nutzen dieselbe Identität `github-actions[bot]`. Ein anderer Workflow
  mit Schreibrecht auf Issues könnte Belege nachahmen; Lauf-ID und Workflow-Pfad begrenzen das, schließen
  es aber nicht aus. Inhaltliche Richtigkeit wird nur bei `digest` geprüft.
- **Prüfung:** Falsche Quittung einspeisen; sie darf keinen ACK erzeugen.

### A4. Jede Stufe gelingt immer wieder, und zwar rechtzeitig

- **Abgesichert:** Ereignisse starten jede Stufe. Ohne Laufbeleg folgt nach 45 Minuten ein neuer Versuch,
  nach einem Fehlschlag nach 5; der Abstand verdoppelt sich jedes Mal. Aufgegeben wird nie. Der neue
  Versuch ist gespeichert, bevor er startet. Beweis: `docs/QIKVRT_WIDENING_WAIT_V1.md`.
- **Offen:** API-Limits, fehlende oder abgelaufene Claude-Zugangsdaten und Ausfälle von GitHub. Der
  Neuversuch braucht seinerseits ein Ereignis oder den Wakeup; GitHub führt Zeitpläne oft Stunden verspätet aus. Es gibt keine garantierte Frist.
- **Prüfung:** Für den Abnahmetest vorab eine Frist festlegen; Überschreitung ist ein Fehlschlag.

## 6. Befunde aus der Prüfung von PR #791

| Befund | Stand |
|---|---|
| R1 unbrauchbarer Beleg blockiert den Neuversuch | behoben, `test_pr791_r1_*` |
| R2 Patch ohne erneute Zulassung | behoben für Absicht, Versuch, main und Pfade; gemeinsame Writer-Zulassung weiterhin **nicht** beansprucht |
| R3 Wirkung nur als Vorhandensein geprüft | behoben für `digest` und Commit-Bindung; `answer` ist als `provenance_only` gekennzeichnet |
| R4 Versuch nicht gebunden | behoben |
| R5 Job `m` behält Schreibrechte | unverändert, im Workflow klargestellt |
| R6 nicht zusammenführbar, Laufzeit ungeprüft | main eingearbeitet; Lauf auf GitHub steht aus |

Zusätzlich gefunden und behoben:

- Die gepinnte Claude-Action lehnt Bot-Auslöser ab. Die Kette wäre deshalb beim ersten Lauf gescheitert.
  Zugelassen ist jetzt genau `github-actions[bot]`, nur im Job mit Leserechten.
- Der Fehlschlag eines alten Versuchs verbrauchte sofort den nächsten.
- Nach drei Versuchen blieb eine Verpflichtung für immer stehen; jetzt wachsende Abstände ohne Ende.
- Alle Versuche teilten sich einen Branch, ein zweiter Commit wäre abgewiesen worden.

## 7. Abnahmetest

1. **O:** drei `digest`-Verpflichtungen und eine `commit`-Verpflichtung mit `QIKVRT_ALLOW_PATH: docs/`.
2. **T:** 24 Stunden ab dem ersten Kommentar; je Verpflichtung höchstens 2 Stunden.
3. **B:** GitHub-Repository mit Actions und Claude-Zugang. ChatGPT gehört dazu, sobald es Aufträge ohne
   menschlichen Anstoß schreibt und Ergebnisse ebenso zurückliest.
4. **Erlaubt:** vorab benannte Freigaben. Alles andere eines Menschen zählt als HAI oder HCI.
5. **Störung:** ein Lauf wird nach der Antwort absichtlich abgebrochen, als vorab geplanter Teil des Tests.
6. **Bestanden:** vier von vier `acked`, Belege unabhängig nachgerechnet, kein weiterer Eingriff.

Vier Erfolge belegen diese vier Verpflichtungen, keine allgemeine Zuverlässigkeit.

## 8. Was noch offen ist

- **Seite ChatGPT:** Für ChatGPT ist kein systemeigener Auslöser belegt. Nach `handoff_autonomous_iff` ist
  der volle Rundlauf deshalb noch nicht autonom, auch wenn die Claude-Seite läuft.
- **Owner-Entscheidung:** `docs/QIKVRT_AUTONOMY_LOOP.md` schließt unbeaufsichtigte Schreiber für
  Produktionsschritte aus. Diese Kette schreibt unbeaufsichtigt Kommentare und Vorschlags-Branches, führt
  aber nichts zusammen und veröffentlicht nichts. Ob das zulässig ist, entscheidet der Owner mit dem Merge.

CONTINUATION_REQUIRED=true; EFFECT_ACK_DONE=false; DONE=false.
