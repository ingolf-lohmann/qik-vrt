# Selbstentwicklung des Repositorys, V1

## Festgehaltene Erkenntnis (25.12.2026)

**Das Repository setzt sich selbst fort, aber es entwickelt sich noch nicht selbst weiter.** (Feststellung von Ingolf Lohmann, 25.12.2026, 00:26 MEZ; durch Messung gestützt.)

| Eigenschaft | Stand | Beleg |
|---|---|---|
| Fortsetzung ohne Mensch und ohne KI-Client | einmal nachgewiesen | R2, 24.12. 22:13–22:16 UTC, Wurzelereignis `schedule`, `INTRINSIC_CONTINUATION_VERIFIED` in `refs/qikvrt/megast-effect-management/ledger` |
| Neue Änderung ohne Mensch und ohne KI-Client | **nicht vorhanden** | Von 22:13 bis 23:27 UTC keine Änderung an `main`, kein neuer PR, kein Commit; der Selektor meldet keinen selbst ausführbaren Punkt |

R2 war eine rein lesende Probe. Ihr Erfolg darf nicht als Beleg für Weiterentwicklung gelesen werden.

Kette der Weiterentwicklung und was ihr am 24.12. fehlte:

| Glied | Stand am 24.12. | V1 |
|---|---|---|
| Aufgabe mit prüfbarer Abnahme | fehlt | `docs/QIKVRT_SELF_DEVELOPMENT_TASKS.json` und `self_development/acceptance/` |
| Erzeuger einer Änderung | fehlt: beide Modell-Secrets leer, seit 23.12. stündlich `HOLD_MODEL_CREDENTIAL_ABSENT` | offenes Modell auf der CPU des Runners, ohne Zugangsschlüssel |
| Unabhängige Gegenprüfung | vorhanden | zweite Maschine, rot → grün, Regression |
| Pull Request | fehlt für neue Arbeit | Branch, PR und Start der Pflichtprüfungen |
| Freigabe | je Head durch den Owner | unverändert, siehe unten |
| Merge | Integrationsschlange | unverändert |

## Ablauf

`.github/workflows/qikvrt_self_development.yml`, geweckt durch die vorhandene Repository-Uhr:

1. **select:** zieht zuerst einen eigenen offenen PR nach, der hinter `main` liegt; das braucht kein Modell. Sonst nimmt es eine Aufgabe, deren Abnahmetest auf `main` rot ist und die noch keinen Branch `qikvrt-self/*` hat. Die Reihenfolge berechnet es selbst: **Wichtigkeit** (1–5, mit Begründung gepflegt) mal **Dringlichkeit**, gemessen als Zahl der Fehlläufe auf `main` in den letzten 24 Stunden. Scheitert eine Aufgabe, folgt beim nächsten Mal die nächste. Die Rangliste steht im Lauf und im PR. Ein geschlossener PR ist eine Entscheidung und bleibt geschlossen.
2. **propose:** Das Modell liest nur die genannten Funktionen und schlägt Ersetzungen vor. Jede Fundstelle muss genau einmal vorkommen. Höchstens sechs Runden, jede startet auf der unveränderten Basis. Dieser Job hat kein Schreibrecht und kein Token in der Umgebung.
3. **verify:** Eine zweite Maschine wiederholt rot → grün und die Regression.
4. **publish:** hat Schreibrecht, führt aber nichts aus, was das Modell geschrieben hat. Erzeugt Integritätsdateien, einen Branch und den PR und startet einen Vorab-Testlauf. Beim Nachziehen entsteht ein Merge-Commit auf demselben PR, ohne Force-Push. Gibt es weitere Arbeit, startet danach der nächste Durchgang.

Findet das Modell keine Lösung, wird nichts veröffentlicht. Der nächste Takt versucht es mit anderem Startwert erneut.

## Aufgaben aus eigenen Fehlläufen (seit 26.12.2026)

`tools/qikvrt_failure_tasks.py` liest im Job `select` die neuesten Fehlläufe auf `main` aus 48 Stunden, höchstens 8 je Workflow und 60 insgesamt. Ein Fehllauf wird nur dann eine Aufgabe, wenn sein Protokoll auch den Abnahmetest hergibt, ohne Mensch und ohne Modell:

- **Absturz eines Werkzeugs:** `main()` ließ eine Ausnahme als Traceback durch. Das Protokoll nennt Werkzeug, gerufene Funktion, Ausnahme und Argumente. `self_development/acceptance/derived_crash.py` löst dieselbe Ausnahme an derselben Stelle erneut aus, ohne Netz und ohne fremde Programme. Verlangt wird: Ursache genannt und Ende weiterhin erfolglos. Ein versteckter Fehler ist so rot wie ein Traceback.
- **Roter Test:** Ein Test ist auf `main` selbst rot, und der Fehler liegt in einem Werkzeug.

Jede Aufgabe wird zuerst auf `main` nachgestellt. Ist sie dort nicht rot, entfällt sie. Danach gilt der gewöhnliche Ablauf. Der Job `verify` und der Job `publish` erhalten die Aufgabe aus `select`, nie aus dem Job, in dem das Modell läuft. Der Commit trägt den Befund (`derived:`), damit ein offener PR auch später nachgezogen werden kann.

Alles andere wird nach Ursache gezählt und im Lauf genannt, aber nicht zur Aufgabe: Ein erschöpftes Stundenkontingent ist kein Programmierfehler.

**Grenze:** Das macht Abstürze benennbar und stellt rote Tests wieder her. Neue Fähigkeiten erfindet es nicht. Programme, die in Workflow-Dateien eingebettet sind, bleiben außen vor, weil die Kette keine Workflows ändert.

**Erste Messung, 26.12.2026:** 160 Fehlläufe eines Tages, eine Aufgabe: `qikvrt_content_disposition_batch_003_remaining_archives.py` nannte eine Ablehnung durch GitHub nicht, sondern stürzte ab (Lauf 51966109684). Niemand hatte das vorher als Aufgabe erfasst.

## Was repariert ist, bleibt repariert (seit 27.12.2026)

Der Codex-Knoten fand die Lücke (#991): Nach dem Merge führte kein Pflichttest die Abnahme einer Selbstreparatur mehr aus. Das galt für #985 und ebenso für D1 bis D6.

- **Beleg je Reparatur:** `publish` legt `self_development/retained/<Aufgabe>.json` in denselben Commit. Es nennt die Abnahme und die fehlerhaften Dateistände vor der Reparatur. Das Modell hat darauf keinen Einfluss.
- **Pflichttest:** Er wiederholt jede Abnahme auf jedem späteren Stand. Sie muss dort grün und am alten fehlerhaften Stand weiterhin rot sein. Ein Test, der nichts mehr findet, fällt also auf.
- **Nichts verschwindet:** Die Git-Geschichte entscheidet, welche Belege es geben muss. Ein gelöschter oder geänderter Beleg macht den Pflichttest rot.
- **Korrektur bleibt möglich:** Eine falsche Abnahme erhält einen Nachfolger mit Begründung, der denselben alten Fehler finden muss. Der Vorgänger bleibt stehen.

**Grenze:** Gesichert ist, was eine Abnahme prüft, nicht Fehlerfreiheit. Für Reparaturen von Personen und KI-Sitzungen gelten weiterhin deren eigene Tests; das Entfernen solcher Tests bemerkt dieser Mechanismus nicht.

## Grenzen, die das Modell nicht überschreiten kann

- Es ändert nur vorhandene Dateien, die die Aufgabe nennt; nie Tests, Workflows, Policies, Zustände, Lizenzen oder die Dateien dieser Kette.
- Es schreibt nicht seinen eigenen Abnahmetest.
- Gewichte und Programmteile sind über SHA-256 gebunden.
- Die Kette gibt nichts frei und merged nichts.

## Vorprobe

In einer Claude-Sitzung, 25.12.2026, zwei CPU-Kerne: `Qwen3.5-9B` (Q3_K_M, Apache-2.0) löste Aufgabe D1 in der ersten Runde nach 149 s; die Abnahme wurde grün. `Qwen2.5-Coder-7B` (Q3_K_M) wiederholte bei einer anderen Aufgabe dreimal dieselbe abgewiesene Antwort und wurde verworfen. Das belegt die Fähigkeit des Modells, nicht die Selbstentwicklung: Gestartet hat die Vorprobe ein KI-Client. Ihr Patch ist deshalb nicht in `main` übernommen; D1 bleibt offen für das Repository selbst.

## Erster Lauf im Repository

25.12.2026, Lauf [51702962541](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/51702962541), 01:36–02:01 UTC: Das Repository wählte D2 selbst. Das Modell scheiterte dreimal am Abnahmetest, besserte jeweils nach und war in Runde 4 grün. Die zweite Maschine bestätigte das samt Regression, danach öffnete das Repository PR #912. Die Pflichtprüfung `test` am Head `cb05a5fe` ist grün.

**Kein Nachweis der Selbstentwicklung:** Wurzel war der Push des Merges von #911, den eine Claude-Sitzung nach Freigabe des Owners ausführte. Seitdem weckt nur noch die Uhr die Kette.

Befunde: GitHub hält `pull_request`-Läufe eines vom Workflow-Token eröffneten PRs als `action_required` an; die Kette startet `test` deshalb selbst. Das zeigt das Ergebnis vorab, **erfüllt die Main-Regel aber nicht**: GitHub zählt `workflow_dispatch`-Läufe dort nicht (Ablehnung 405 beim Merge von #912). Der angehaltene CI-Lauf muss von einer Person mit Schreibrecht zugelassen werden; das gehört zur Freigabe des jeweiligen Heads. Der technische Prüfer wertete diesen Zustand als Fehler und scheiterte; er meldet jetzt `WAIT`.

## Erster Lauf durch die Uhr

25.12.2026, 02:39 UTC: Uhr-Lauf 51710909848 (`schedule`) weckte Lauf [51710936522](https://github.com/ingolf-lohmann/qik-vrt/actions/runs/51710936522). Auswahl D1, Modell in Runde 1 grün (126 s), Gegenprüfung bestanden, um 02:48 UTC PR #914. **Damit ist belegt: Das Repository erzeugt eine geprüfte Änderung ohne Mensch und ohne KI-Client als Auslöser.** Zeitgleich arbeitete eine Claude-Sitzung an #912 und #915; sie hat diesen Lauf weder gestartet noch beeinflusst.

Zum vollen Nachweis fehlt noch die Rücklesung dieser Änderung auf `main` nach der Freigabe. `SELF_DEVELOPMENT_VERIFIED=false`.

## Was damit noch nicht erreicht ist

- **Neue Aufgaben findet das Repository nur in zwei Arten eigener Fehlläufe** (siehe oben). Alles Weitere steht im gepflegten Vorrat. Jede Aufgabe braucht einen Abnahmetest, den nicht das Modell schreibt.
- **Der Merge der eigenen PRs** läuft ohne Zulassung durch einen Menschen, sobald das Ruleset den Test über das Tor verlangt statt getrennt (`docs/QIKVRT_AUTO_MERGE_V1.md`). `publish` startet den Test, wartet auf ihn und stößt das automatische Mergen an.
- **Erster vollständiger Fall, 25.12.2026:** D3 (PR 919). Der Zeittakt um 09:34 UTC weckte die Kette; sie wählte D3, schrieb die Änderung, prüfte sie auf einer zweiten Maschine und eröffnete den PR. Der Ausführer mergte ihn um 13:57 UTC als `github-actions[bot]` nach der stehenden Regel (Lauf 51795768757, `main` = `89f3a641`, Tree gleich dem geprüften Head). Nicht allein geschah: Eine beauftragte Sitzung stieß die Aktualisierung auf neuen `main` an und ließ die angehaltenen Tests zu, weil das Ruleset `test` noch getrennt verlangte.
- **D5 ohne Zulassung und ohne Eingriff, 25.12.2026:** Nach der Änderung des Rulesets durch den Owner (15:09 Uhr) wählte das Repository D5 als dringendste Aufgabe (Rang 25), löste sie in Runde 1 (Lauf 51800134461), eröffnete PR 932, startete den Test selbst, zog den PR nach einem fremden Merge selbst nach und mergte ihn um 15:34 UTC (`main` = `ccd2b5eb`, Tree gleich dem geprüften Head). Kein angehaltener Lauf wurde zugelassen. Grenze: Der Lauf folgte auf den Merge von D4 in einer Kette, die eine Sitzung um 12:57 UTC angestoßen hatte, nicht auf den Zeittakt; die Aufgabe selbst hatte eine Sitzung in die Liste gestellt.
- **Das Modell ist klein.** Es taugt für eng beschriebene Änderungen. Ist ein stärkeres Modell verbunden, bleibt die Kette gleich.
- **Der Nachweis steht aus.** `SELF_DEVELOPMENT_VERIFIED` gilt erst, wenn ein Takt der Uhr ohne Mensch und ohne KI-Client einen PR erzeugt hat, dessen Pflichtprüfungen grün sind und dessen Änderung nach der Freigabe auf `main` zurückgelesen wurde. Bis dahin: `false`.
