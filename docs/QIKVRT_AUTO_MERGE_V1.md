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

## GitHub-App

PRs, die mit dem Workflow-Token entstehen, hält GitHub an, bis ein Mensch mit Schreibrecht ihre Läufe zulässt. PRs einer GitHub-App laufen ohne diese Zulassung; das ist der von GitHub dokumentierte Weg. Der Owner hat eine eigene App am 24.12.2026 beschlossen (#887, Option b).

- Variable `QIKVRT_APP_CLIENT_ID` und Secret `QIKVRT_APP_PRIVATE_KEY`; nur der Owner legt sie an.
- Rechte: Contents, Pull requests, Workflows und Actions schreiben; Checks und Commit statuses lesen. Keine Administration, kein Bypass im Ruleset.
- Nur die Jobs `publish` und `merge` sehen den Schlüssel, nie der Job mit dem Modell.

Ohne App werden PRs automatisch gemergt, die unter einem Benutzerkonto eröffnet wurden, sofern sie keine Workflow-Dateien ändern; das Workflow-Token darf das nicht. Die eigenen PRs des Repositorys warten dann weiter auf die Zulassung ihrer Läufe.

## Stand

`AUTO_MERGE_VERIFIED=false`, bis ein Merge dieses Ausführers auf `main` zurückgelesen ist.
