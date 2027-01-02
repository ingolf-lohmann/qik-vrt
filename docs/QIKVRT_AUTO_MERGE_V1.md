# Automatisches Mergen, V1

**Grundlage:** Entscheidung `OWNER-CONFLICT-FREE-GREEN-MERGE-20261028` von Ingolf Lohmann in `state/authorization/delegations/OWNER_AUTONOMOUS_REPOSITORY_CONTINUATION_V2.json`: Was konfliktfrei gemergt werden kann und dessen Tests grün sind, wird automatisch gemergt, ohne erneute Freigabe. Am 25.12.2026 hat er das bekräftigt.

**Befund:** Die Regel wirkte seit dem 28.10. nicht. Das Freigabetor kannte sie nicht und verlangte für jeden Head eine eigene Freigabe; einen Ausführer gab es nicht. Der Owner musste deshalb wiederholt bestätigen, was entschieden war.

## Ablauf

1. **Entscheiden** (`tools/qikvrt_auto_merge.py decide`, nur lesend): offen, kein Entwurf, Branch aus diesem Repository, enthält den aktuellen `main`, konfliktfrei, alle Checks am exakten Head beendet und grün, `test` vorhanden, keine Änderungsanforderung eines Menschen. Die Worte des Owners werden über ihren SHA-256 geprüft. Wird die Regel zurückgezogen oder verändert, gilt sie nicht.
2. **Status:** Das Tor `qikvrt_required_review_gate.yml` bleibt einziger Schreiber des Pflichtstatus. Grundlage `OWNER_STANDING_MERGE_RULE`, ausdrücklich keine unabhängige Prüfung. Eine Einzelfreigabe hat Vorrang.
3. **Mergen** (`.github/workflows/qikvrt_auto_merge.yml`): über die Integrationsschlange, gebunden an den Head, mit Rücklesung des Trees, höchstens ein Merge je Lauf. Eine Ablehnung durch das Ruleset wird genannt, nie umgangen.
4. **Weitermachen:** Nach dem Merge zieht die Selbstentwicklung ihre offenen PRs nach und nimmt die nächste Aufgabe. Zusätzlich startet jeder Merge des Ausführers den vorhandenen Mega-ST-Executor, weil ein Merge mit `GITHUB_TOKEN` keinen Push-Workflow auslöst (Freigabe des Owners vom 26.12.2026, 06:48). Der Aufruf gibt keinen Schritt vor; Zulassung und Auswahl bleiben beim Job `claim`. Seit dem 30.12.2026 weckt ein Merge aus demselben Grund auch `qikvrt_workflow_executor.yml`, aber nur, wenn er eine Datei ändert, die dessen eigene `push`-Pfade nennen. Anlass: #1065 band eine Aufgabe des Arbeitsraums, und der Workflow, der sie liest, lief danach nicht an. Grenze: Das Wecken startet die Annahme, es sichert sie nicht. Der Arbeitsraum liest dabei selbst bei GitHub; ist sein Kontingent erschöpft, endet die Annahme mit `HOLD` (12 von 15 Versuchen vom 23. bis 30.12.2026).

## Entscheidung des Owners vom 25.12.2026, 11:55

> Und ich warte immer noch darauf, dass du selbstständig die Merge-Aktivitäten durchführst, ohne mich zu fragen, wenn sie angeschlossen sind an existierende Arbeitsaufträge und konfliktfrei gemerged werden können.

Gesagt in der Sitzung, die auch PR 921 vorgelegt hat. Für beauftragte Sitzungen heißt das: Gehört ein PR zu einem bestehenden Arbeitsauftrag, ist er konfliktfrei und am exakten Head grün, wird er ohne weitere Rückfrage über die Integrationsschlange gemergt. Die Ausnahmen im nächsten Abschnitt gelten für den unbeaufsichtigten Ausführer.

## Was weiter eine ausdrückliche Freigabe braucht

Was selbst über das Mergen entscheidet oder Rechte vergibt: `policy/`, `state/authorization/`, `CODEOWNERS`, Lizenzen, `AI`, `AI_CONTEXT.json`, das Tor, dieser Ausführer und das Ruleset-Werkzeug. Sonst könnte ein PR die Regel ändern, die ihn durchlässt. Das ist eine Schutzannahme dieser Umsetzung, keine Aussage des Owners; er kann sie ändern.

## Der Pflichttest, ohne GitHub-App

GitHub hält die Testläufe von PRs an, die ein Workflow eröffnet, bis ein Mensch sie zulässt. Startet das Repository denselben Test selbst, zählt GitHub ihn im Ruleset nicht. Deshalb warteten die eigenen PRs des Repositorys auf den Owner. Eine GitHub-App hätte das umgangen, aber einen weiteren Schlüssel gebraucht; der Owner wollte es am 25.12.2026 ohne.

Stattdessen prüft das Tor den Test selbst: Es meldet für **jede** Grundlage, auch für eine Einzelfreigabe, nur dann Erfolg, wenn `test` von GitHub Actions am exakten Head erfolgreich beendet ist. Das Ruleset verlangt weiter den Status des Tors, den aktuellen Stand und den Verzicht auf Force-Push, und es hat keine Ausnahme. Der getrennte Eintrag `test` entfällt (Fassung `gate-observed-test-v5`). Das ändert nur der Owner, einmal, in den Einstellungen des Rulesets. Bis dahin lehnt GitHub den Merge der eigenen PRs ab.

Was `test` umfasst (seit 26.12.2026): jedes Modul unter `tests/`. Module, die kein Ziel im `Makefile` nennt, nimmt `repository-autonomy-test` von selbst auf. Acht Ausnahmen (`OWN_WORKFLOW_TESTS`) laufen in eigenen Workflows, weil sie xml2rfc, Node 24 mit Python 3.12 oder mehrere Minuten brauchen. Vorher fehlten 65 Module, darunter die dieses Ausführers. Der C-Kern läuft in jedem Durchgang mit 7.864.387 Prüfungen (`tests/test_effect_ack_core.sh`).

Grenzen: Das Vertrauen liegt damit beim Tor-Status allein; wer Statusmeldungen schreiben darf, könnte ihn setzen, wie bisher. PRs, die Workflow-Dateien ändern, mergt das Repository selbst. Berichtigt am 29.12.2026: Hier stand, das Workflow-Token dürfe das nicht. #1037 ändert `.github/workflows/qikvrt_backlog_executor.yml` und wurde von `github-actions[bot]` gemergt (Lauf 52442593018, Merge `4cda27f2`). Einen Benutzer brauchen weiter nur PRs mit Pfaden, die eine ausdrückliche Freigabe verlangen.

## Ein Schreiber zur Zeit

Hält ein anderer PR den gültigen Platz in der Integrationsschlange, meldet das Tor `LEASE_HELD_BY_PR_<n>` statt Erfolg. Der Platz endet nach spätestens 45 Minuten ohne Verlängerung; danach entscheidet ein neuer Lauf des Tors. Anlass: Am 26.12.2026 überholten #954, #960 und #962 an der Schlange vorbei geprüfte PRs, die dadurch ihren Test verloren.

Grenze: Ein Erfolg, den das Tor vor der Vergabe des Platzes gemeldet hat, bleibt stehen.

## Wenn ein Lauf nicht zu Ende kommt (28.12.2026)

Anlass: Der Lauf 52280218496 hing 36 Minuten im Checkout. Der Workflow läuft einzeln und bricht den laufenden Lauf nie ab; in dieser Zeit wurde nichts gemergt.

- **Zeitgrenzen:** Jeder Schritt hat eine eigene Grenze: fünf Minuten, der Merge-Schritt 75 Minuten, weil er einmal auf GitHubs Stundenkontingent warten darf. Zusammen 100 Minuten, unter den 105 des Jobs. Ein Schritt über seiner Grenze schlägt fehl; Fehlläufe werden gelesen und benannt. Erst die Grenze des Jobs bricht ab.
- **Nichts geht verloren:** Was ein Merge dem neuen `main` schuldet, liest der Merge-Schritt aus dem Repository (`owed`), nicht aus dem Gedächtnis eines Laufs, und gibt es sofort als Ausgabe weiter, bevor irgendetwas den Lauf beenden kann. Schuldig ist nur ein Merge-Commit mit dem Token des Repositorys (`github-actions[bot]`, zwei Eltern) ohne eigenen Lauf von `QIKVRT CI` auf `main`, gleich welcher Workflow gemergt hat. Dann startet der Workflow den Test nach, und den Executor, falls er an diesem Commit noch keinen Lauf bekommen hat: höchstens einmal je `main`. Der Test ist der Beleg und wird zuletzt gestartet, nie nach einem gescheiterten Weckruf und nie, wenn die Läufe des Executors nicht zählbar waren. Was ein Mensch pusht, löst seine Ereignisse selbst aus und schuldet nichts. Das Werkzeug liest nur; gestartet wird allein in den Schritten des Workflows. Kosten: eine Leseanfrage je Lauf, drei nur im Schuldfall.
- **Geänderte Bedingung des Weckrufs (zur Freigabe durch den Owner):** Bisher weckte allein der Merge desselben Laufs den Executor (Owner 26.12.2026, 06:48). Jetzt auch ein Merge des Repositorys, dessen Weckruf ausgeblieben ist, und ein `main`, der den gelesenen ersetzt hat, während der Lauf arbeitete: Ist nur der Test geschuldet, liest der Weckschritt `main` noch einmal und weckt allein dann, wenn es nicht mehr der Commit ist, für den die Schuld gelesen wurde (`owed_main`). Derselbe `main` wird nie ein zweites Mal geweckt, auch wenn die Anfrage nach seinem Test in jedem Lauf scheitert. Ursache bleibt ein tatsächlich geänderter `main`, keine Uhr.
- **Unbestimmter Merge:** Bleibt die Antwort auf den Merge aus, kommt sie von einem gestörten Server oder nennt sie keinen Commit, wird der PR gelesen und der Merge in diesem Lauf nie erneut gesendet. Als gemergt zählt nur ein PR, der `merged` meldet und den Commit nennt; den Commit von GitHubs Probe-Merge trägt jeder offene PR. Dann zählt der Merge, mit Rücklesung des Trees. Sonst heißt das `MERGE_UNCONFIRMED`; der Platz geht zurück, der nächste PR wird an frisch gelesenem `main` beurteilt. Im letzten Fenster stützt sich das auf GitHub: Was nicht auf dem aktuellen `main` steht, weist die strikte Pflichtprüfung des Rulesets ab, und nur für ein striktes Ruleset vergibt das Tor seinen Status.
- **Merge ohne Rücklesung:** Ist gemergt, aber der Tree nicht lesbar oder ungleich, meldet der Lauf den Merge mit Vorbehalt (`TREE_NOT_READ_AFTER_PROMOTION`, `TREE_MISMATCH_AFTER_PROMOTION`), nie als abgelehnt. Die Folgeschritte laufen, denn `main` hat sich bewegt.
- **Kein grüner Lauf mit offenem Ausgang:** Ein Lauf mit unbestätigtem Merge oder Vorbehalt schreibt erst seine Ausgaben und endet dann als Fehllauf mit `HOLD AUTO_MERGE execute: …`.
- **Verwaister Platz:** Ein Platz, dessen PR nicht mehr offen ist, hält niemanden auf. Ist das nicht lesbar, gilt der Platz weiter. Ein Platz eines noch offenen PR bleibt ihm bis zum Ablauf nach 45 Minuten; nur er selbst setzt fort.
- **Stillstand:** Die Selbstentwicklung liest die Fehlläufe ohnehin (`tools/qikvrt_failure_tasks.py`). Drei Fehlläufe eines Workflows in Folge mit derselben Ursache am selben `main`, ohne Erfolg seither, nennt sie als `standstills`. Ein Schritt über seiner Grenze heißt `TIMED_OUT`. Das ist ein Befund im Bericht, keine Aufgabe.

Grenzen:
- Fällt GitHub Actions ganz aus, läuft auch der Beobachter nicht.
- Der Beobachter liest nur Fehlläufe. Einen abgebrochenen Lauf sieht er nicht, einen grünen Lauf ohne Wirkung auch nicht.
- Ein Platz eines offenen PR, dessen Lauf vor dem Merge endete, hält andere bis zu 45 Minuten auf. Ein Eintrag in der Warteschlange, den ein beendeter Lauf zurückließ, bleibt stehen, solange der PR offen ist.
- Die Liste der Läufe kann GitHub verzögert zeigen; dann wird einmal zu viel gestartet. Executor und Test vertragen das.
- Der Wortlaut eines Zeitlimits im Log ist an keinem eigenen Lauf geprüft; bisher hat keiner eine Schrittgrenze erreicht.
- Die Stillstandsmeldung löst nichts aus. Ist das neueste Log eines Workflows nicht lesbar, entsteht keine.
- Die Rücklesung des Trees wird für einen Merge, dessen Lauf vorher endete, nicht nachgeholt. Die Selbstentwicklung wird nicht eigens nachgestartet; sie folgt dem Testlauf auf `main`.
- Scheitert das Lesen eines PR, endet der ganze Lauf mit einem benannten Halt; die Schuld von `main` ist dann schon weitergegeben.
- Nicht an GitHub selbst geprüft, sondern aus dem Verhalten des Runners angenommen: Ausgaben eines Schritts gelten auch, wenn er danach fehlschlägt oder an seiner Grenze endet, und ein Schritt über seiner Grenze gilt als fehlgeschlagen, nicht als abgebrochen.
- Merged ein Mensch, während der Merge-Schritt arbeitet, kann dessen `main` einen Weckruf und einen Test zu viel bekommen.
- Zwischen dem zweiten Lesen von `main` im Weckschritt und dem Start des Tests liegen Sekunden; bewegt sich `main` genau dann, gilt der Test einem `main` ohne Weckruf. Das ist nicht ausgeschlossen, nur selten.

## Erster Einsatz, 25.12.2026

Bei PR 914 setzte der Ausführer den Pflichtstatus selbst, der Merge scheiterte dann an ihm selbst: Dem Runner fehlte eine Git-Identität für die Integrationsschlange (Lauf 51777715717), und zwei Läufe gaben bei erschöpftem Stundenkontingent von GitHub auf (51778022989, 51778030123). Beides ist behoben: Der Ausführer schreibt als `github-actions[bot]` und wartet bis zur angekündigten Erneuerung des Kontingents. PR 914 hat danach eine beauftragte Sitzung gemergt, nicht der Ausführer.

## Stand

`AUTO_MERGE_VERIFIED=true` für einen Fall: PR 922 hat der Ausführer am 25.12.2026 um 12:10 UTC als `github-actions[bot]` nach der stehenden Regel gemergt, `main` = `fbc2c1d9`, Tree gleich dem geprüften Head. Den Platz in der Schlange hatte zuvor eine Sitzung belegt; einen PR, den das Repository selbst eröffnet hat, hat der Ausführer noch nicht gemergt.
