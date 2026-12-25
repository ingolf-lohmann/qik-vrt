# Automatisches Mergen, V1

**Grundlage:** Entscheidung `OWNER-CONFLICT-FREE-GREEN-MERGE-20261028` von Ingolf Lohmann in `state/authorization/delegations/OWNER_AUTONOMOUS_REPOSITORY_CONTINUATION_V2.json`: Was konfliktfrei gemergt werden kann und dessen Tests grün sind, wird automatisch gemergt, ohne erneute Freigabe. Am 25.12.2026 hat er das bekräftigt.

**Befund:** Die Regel wirkte seit dem 28.10. nicht. Das Freigabetor kannte sie nicht und verlangte für jeden Head eine eigene Freigabe; einen Ausführer gab es nicht. Der Owner musste deshalb wiederholt bestätigen, was entschieden war.

## Ablauf

1. **Entscheiden** (`tools/qikvrt_auto_merge.py decide`, nur lesend): offen, kein Entwurf, Branch aus diesem Repository, enthält den aktuellen `main`, konfliktfrei, alle Checks am exakten Head beendet und grün, `test` vorhanden, keine Änderungsanforderung eines Menschen. Die Worte des Owners werden über ihren SHA-256 geprüft. Wird die Regel zurückgezogen oder verändert, gilt sie nicht.
2. **Status:** Das Tor `qikvrt_required_review_gate.yml` bleibt einziger Schreiber des Pflichtstatus. Grundlage `OWNER_STANDING_MERGE_RULE`, ausdrücklich keine unabhängige Prüfung. Eine Einzelfreigabe hat Vorrang.
3. **Mergen** (`.github/workflows/qikvrt_auto_merge.yml`): über die Integrationsschlange, gebunden an den Head, mit Rücklesung des Trees, höchstens ein Merge je Lauf. Eine Ablehnung durch das Ruleset wird genannt, nie umgangen.
4. **Weitermachen:** Nach dem Merge zieht die Selbstentwicklung ihre offenen PRs nach und nimmt die nächste Aufgabe.

## Was weiter eine ausdrückliche Freigabe braucht

Was selbst über das Mergen entscheidet oder Rechte vergibt: `policy/`, `state/authorization/`, `CODEOWNERS`, Lizenzen, `AI`, `AI_CONTEXT.json`, das Tor, dieser Ausführer und das Ruleset-Werkzeug. Sonst könnte ein PR die Regel ändern, die ihn durchlässt. Das ist eine Schutzannahme dieser Umsetzung, keine Aussage des Owners; er kann sie ändern.

## Der Pflichttest, ohne GitHub-App

GitHub hält die Testläufe von PRs an, die ein Workflow eröffnet, bis ein Mensch sie zulässt. Startet das Repository denselben Test selbst, zählt GitHub ihn im Ruleset nicht. Deshalb warteten die eigenen PRs des Repositorys auf den Owner. Eine GitHub-App hätte das umgangen, aber einen weiteren Schlüssel gebraucht; der Owner wollte es am 25.12.2026 ohne.

Stattdessen prüft das Tor den Test selbst: Es meldet für **jede** Grundlage, auch für eine Einzelfreigabe, nur dann Erfolg, wenn `test` von GitHub Actions am exakten Head erfolgreich beendet ist. Das Ruleset verlangt weiter den Status des Tors, den aktuellen Stand und den Verzicht auf Force-Push, und es hat keine Ausnahme. Der getrennte Eintrag `test` entfällt (Fassung `gate-observed-test-v5`). Das ändert nur der Owner, einmal, in den Einstellungen des Rulesets. Bis dahin lehnt GitHub den Merge der eigenen PRs ab.

Grenzen: Das Vertrauen liegt damit beim Tor-Status allein; wer Statusmeldungen schreiben darf, könnte ihn setzen, wie bisher. Das Workflow-Token darf keine PRs mergen, die Workflow-Dateien ändern; sie brauchen weiter einen Benutzer.

## Stand

`AUTO_MERGE_VERIFIED=false`, bis ein Merge dieses Ausführers auf `main` zurückgelesen ist.
