# Writer-Fence: eine Ablehnung nennt ihre Ursache (25.12.2026)

## Befund

Am 24.12.2026 um 19:00:57 UTC endete der Fenced-Request-Lauf `51648835694`
(Ziel `claude/governor-refusal-memory-20261224`) mit
`WRITER_ADMISSION_REFUSED:CLAIM_REJECTED`. Die Ursache war danach nicht mehr
feststellbar.

- Der abgelaufene Mietvertrag in `refs/qikvrt/pr-continuation/control`
  (Lauf `51615416593`, `CLAIMED`, bis 16:33:35 UTC) war nicht die Ursache:
  `acquire` vergibt abgelaufene Verträge neu.
- `atomic_refs` schreibt sieben Refs in einem GraphQL-`updateRefs`-Aufruf.
  Jeder Fehler dieses Aufrufs hieß `ATOMIC_REF_CAS_REJECTED_OR_AMBIGUOUS`.
  Hat die Rücklesung nichts Geschriebenes gefunden, wurde daraus
  `CLAIM_REJECTED`. Das galt bei echtem CAS-Widerspruch genauso wie bei
  fehlender Berechtigung oder leerem Kontingent.
- GitHubs Antwort stand nur in `response.json` im Journal unter
  `RUNNER_TEMP`. Das Journal verschwindet mit dem Runner.

Belegt ist nur, dass nichts halb geschrieben wurde. Die Vermutung lautet: Das
Ziel änderte Workflow-Dateien, und `GITHUB_TOKEN` darf solche Refs nicht
bewegen. Diese Vermutung bleibt **unbelegt**.

## Änderung

- `tools/qikvrt_writer_fence.py`: Bei einer zweideutigen Ablehnung liest
  `_refusal()` die Antwort genau dieses Versuchs aus dessen Journal. Daraus
  entstehen die Fehlertypen (`FORBIDDEN`, `RATE_LIMITED`, `TRANSPORT`,
  `UNTYPED`) und die erste Meldung, höchstens 240 Zeichen.
  - Die Rücklesung (`readback.json`) speichert sie unter `refusal`.
  - Die Ausnahme trägt sie als `cause`.
  - Eine Zeile im Log hält sie fest, damit sie den Runner überlebt.
  - `str(exc)` bleibt `CLAIM_REJECTED`; bestehende Auswertungen wie
    `_acquire_forbidden` sind unverändert.
- `tools/qikvrt_fenced_branch_request.py`: Die HOLD-Meldung lautet
  `WRITER_ADMISSION_REFUSED:CLAIM_REJECTED;cause=<Typen>`.

Es gibt keine Wiederholung, keine Lockerung und keinen neuen Schreibweg.

## Was schon einmal funktioniert hat

Diese Liste hält fest, damit es nicht in Vergessenheit gerät, welche Teile
bereits nachweislich so liefen, wie sie sollen. Jeder Eintrag ist an seinen
Beleg gebunden. Was nicht hier steht, gilt als nicht nachgewiesen.

| Fähigkeit | Beleg | Grenze |
|---|---|---|
| Fortsetzung allein durch die Uhr | R2, 24.12. 22:13–22:16 UTC, `INTRINSIC_CONTINUATION_VERIFIED` in `refs/qikvrt/megast-effect-management/ledger` | nur lesend |
| Eigener PR mit Modellvorschlag | #912 (D2), eröffnet 25.12. 02:01 UTC von `github-actions[bot]`, gemergt 02:55 UTC | gemergt unter der Kennung des Owners durch eine Sitzung |
| Kette durch die Uhr geweckt | Lauf 02:39 UTC (`workflow_run`) → #914 (D1) 02:48 UTC | #914 noch offen |
| Kette setzt sich selbst fort | Läufe 09:35 und 09:41 UTC (`workflow_dispatch` durch `github-actions[bot]`) → #919, #920 | beide hinter `main` |
| Integration über die Warteschlange | #921, gemergt 25.12. 10:56 UTC | durch eine Sitzung |
| Fenced Request | Erfolge 23.12. 14:13 UTC, 24.12. 08:42–09:33 UTC (fünf Läufe) | seit 24.12. 16:17 UTC nur HOLD |
| Automatischer Merge (#918) | Entscheidung für #914 am 25.12. 11:26 UTC richtig | Ausführung scheiterte an der Git-Identität; `AUTO_MERGE_VERIFIED=false` |

## Zweiter Befund: der automatische Merge von #914

Lauf `51777715717` (25.12. 11:26 UTC) des automatischen Merges hat #914 als
zulässig entschieden. Der Merge über die Integrationsschlange scheiterte dann
mit `MERGE_REFUSED … fatal: empty ident name`. Die Ursache liegt in
`GhApi.publish` aus #903: Dort wird der Zustands-Commit mit
`git commit-tree` erzeugt, und ein Runner hat keine Git-Identität. Der Test
von #903 hatte `user.name` gesetzt und den Fehler dadurch verdeckt.

Die Korrektur: `publish` setzt eine feste Identität, `QUEUE_IDENTITY` („QIK-VRT
integration queue“). Damit sieht der Zustands-Commit auf jedem Knoten gleich
aus. Ein neuer Test veröffentlicht ohne jede Git-Konfiguration. Ohne die
Korrektur ist er rot, mit ihr grün.

Der Lauf `51778030123` um 11:29 UTC endete außerdem an
`API rate limit exceeded for installation`. Das ist das bekannte Kontingent
von 1.000 Anfragen pro Stunde, keine neue Ursache.

## Tests

`tests/test_qikvrt_writer_fence.py` (`RefusalCauseTEMDD`) und
`tests/test_qikvrt_fenced_branch_request.py`: Ohne die Änderung sind sie rot,
mit ihr grün.
