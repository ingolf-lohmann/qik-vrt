# Übernahme von Reparaturkandidaten durch den Executor, V1

**Grundlage:** Ingolf Lohmann, 28.12.2026, 12:12 und 12:14 MEZ. Der Übergang von der qualifizierten Reparatur zur Ausführung muss im bestehenden Ausführungskern liegen, als eng begrenztes, aus dem Kandidaten abgeleitetes Schreibrecht. Eine pauschale Erweiterung der Schreibrechte ist ausgeschlossen.

**Befund davor:** Der Peer legte geprüfte Patches in #765 ab. Der Executor konnte nur lesen und eine einzelne Release-Beschreibung ändern. Jeden Patch hat deshalb eine Sitzung eigenständig nachgebaut (#1014, #1015, #1016, #1019). Das belegt keine Selbstreparatur.

## Was ein Kandidat ist

Ein Kommentar in #765, der alle vier Bedingungen erfüllt:

1. Autor ist der Peer mit der Benutzer-ID 371222110, geschrieben über die App `chatgpt-codex-connector`.
2. Er enthält genau einen Diff in einem Codeblock: als Text (`git diff`) oder als gzip in Base64.
3. Der Kommentar nennt selbst die SHA-256 dieses Diffs.
4. Der Diff ist im Format von `git diff` mit `index`-Zeilen. Umbenennungen, Binärdateien, Rechteänderungen und Links werden abgelehnt.

Eine Basis muss der Kommentar nicht nennen. Maßgeblich sind die Blob-Kennungen in den `index`-Zeilen.

## Ablauf

| Schritt | Wer | Was |
|---|---|---|
| Erkennen | Verpflichtung `C1`, Job `execute` | liest die Kommentare und beurteilt jeden Kandidaten gegen den exakten Stand von `main` |
| Qualifizieren | derselbe Handler | jede berührte Datei hat noch den Blob, von dem der Diff ausging; der Diff passt ohne Toleranz; jedes Ergebnis hat den Blob, den der Diff nennt |
| Bestätigen | Job `verify`, zweite Maschine | findet dieselbe Vorbereitung noch einmal |
| Schreiben | Job `release`, unter der Lease | ein neuer Branch `megast/candidate/<Kommentar>-<Digest>` mit einem Commit auf dem exakten Head, dazu der Pull Request; die Tests werden gestartet |
| Mergen | Tests, Freigabetor, Integrationsschlange, Merge-Ausführer | wie bei jedem Pull Request; der Executor mergt nie |
| Nachlesen | Verpflichtung `CAND:<Kommentar>` | steht im selben Commit im Backlog und wird nach dem Merge von zwei Maschinen gelesen; erst das ist die Erledigung mit EAP. Erfüllt, wenn main genau die Blobs des Kandidaten hält, oder wenn ein Commit im gemergten Pull Request seines Zweigs sie hält, dessen Head Elternteil des Merge-Commits ist und dessen Merge-Commit auf main liegt |

`C1` ist eine Daueraufgabe und wird nie erledigt. Sie läuft erneut, wenn ein Kandidat dazukommt oder sich der Stand eines bekannten ändert.

## Woran das Schreibrecht gebunden ist

- Arbeitsauftrag #765 und genau dieser Peer.
- Kommentartext und Diff über ihre Prüfsummen. Ein nachträglich geänderter Kommentar verfällt.
- Zulässige Pfade: `docs/`, `evidence/`, `src/`, `tests/`, `tools/`.
- Ausgeschlossen: `.github/`, `policy/`, `state/`, `AI`, `AI_CONTEXT.json`, Lizenzen, die Integritätsdateien und die Werkzeuge, die über Schreiben und Mergen entscheiden. Die Liste steht in `tools/qikvrt_source_candidate.py`, das selbst ausgeschlossen ist.
- Head und Tree von `main` zum Zeitpunkt der Prüfung. Hat sich `main` bewegt, wird nichts geschrieben und neu geprüft.
- Lease und Epoche des Executors. Der Tree, den GitHub bildet, muss dem lokal berechneten gleichen.
- Einträge des Backlogs, die schreiben dürfen (`C1`, `REL2`), kann ein Kandidat weder ändern noch hinzufügen.
- Es wird nur Neues angelegt. Ein vorhandener Branch wird nur gelesen. Immer nur ein Kandidat ist unterwegs.

Der Code des Kandidaten wird beim Schreiben nicht ausgeführt. Die Integritätsdateien erzeugt das unveränderte Werkzeug aus `main`.

## Grenzen

- **Keine inhaltliche Prüfung.** Der Executor prüft Herkunft, Prüfsummen, Pfade und Anwendbarkeit. Ob der Patch richtig ist, entscheiden die Tests. Der Code des Kandidaten läuft dabei im Test-Workflow mit dessen Rechten.
- **Workflow-Dateien** kann das Token des Repositorys nicht schreiben. Kandidaten, die sie ändern, werden abgelehnt und brauchen weiter eine Sitzung oder den Owner.
- **Veraltete Kandidaten** werden abgelehnt (`BASE_DRIFT`). Der Peer muss sie auf dem aktuellen Stand neu einreichen.
- **Abschalten:** in `docs/QIKVRT_BACKLOG.json` bei `C1` den `status` auf `done` setzen oder ein `gate` setzen.

## Stand, 28.12.2026

Eingeführt durch eine Sitzung. Das ist der Bootstrap und kein Autonomienachweis. Die vier Kandidaten vom 28.12. in #765 erkennt der Handler und lehnt sie ab: zwei ändern Workflow-Dateien, zwei sind veraltet, weil ihr Inhalt inzwischen getrennt umgesetzt wurde.

`SOURCE_CANDIDATE_TAKEOVER_VERIFIED = false`, bis der Executor einen Kandidaten ohne Sitzung übernommen hat, der Merge-Ausführer ihn gemergt hat und `CAND:<Kommentar>` erledigt ist.

## Berichtigung, 29.12.2026

Der Executor hat den Kandidaten aus Kommentar 8161822530 am 28.12.2026 um 19:32Z ohne Sitzung übernommen (Epoche 111, Lauf 52369078428, Commit `4e3f0445`, #1043). Das Repository hat #1043 am 29.12.2026 um 06:46:06Z selbst auf main zurückgebracht, geprüft und gemergt (`e8772d9d`).

`CAND:8161822530` blieb trotzdem unerfüllt (`CANDIDATE_NOT_ON_MAIN`, Epoche 118). Das Nachlesen verlangte, dass main genau die Blobs des Kandidaten hält. Zwischen seiner Basis und seinem Merge hatte #1037 zwei seiner vier Dateien geändert. main hielt die Blobs des Kandidaten für diese beiden nie, und jede spätere Änderung einer seiner Dateien hätte auch einen erfüllten Nachweis wieder beendet.

Das Nachlesen kennt deshalb einen zweiten Nachweis: die Ankunft über den gemergten Pull Request des eigenen Zweigs (`CANDIDATE_MERGED_INTO_MAIN`). Ein Squash, ein fremder Zweig oder ein Commit ohne genau diese Blobs zählt nicht. Von einer Sitzung nur lesend am echten Stand geprüft: #1043, Merge `e8772d9d`, Kandidaten-Commit `4e3f0445`.

`SOURCE_CANDIDATE_TAKEOVER_VERIFIED` bleibt `false`, bis der Executor selbst `CAND:8161822530` als erledigt quittiert.

## Stand, 29.12.2026, 08:21Z

`SOURCE_CANDIDATE_TAKEOVER_VERIFIED = true` für den Kandidaten aus Kommentar 8162648963 (Codex, 28.12.2026, 20:02:04Z). An keinem der drei Schritte war eine Sitzung beteiligt:

| Schritt | Beleg |
| --- | --- |
| Übernahme | Executor, Epoche 119, Lauf 52471709193, Commit `1812df7a`; #1048 eröffnet von `github-actions[bot]` um 07:21:51Z |
| Merge | `github-actions[bot]`, 07:41:27Z, Merge `0a4805a5` |
| Nachlesen | `CAND:8162648963` erledigt, Epoche 123, Lauf 52474921708, `CANDIDATE_INTEGRATED_ON_MAIN` |

Den Lauf 52471709193 hat der Merge von #1047 durch das Repository gestartet.

Für den ersten Kandidaten (8161822530) gilt es mit einer Einschränkung. Übernahme (Epoche 111) und Merge (#1043) liefen ohne Sitzung. Das Nachlesen wurde erst erfüllbar, nachdem eine Sitzung den Nachweis berichtigt hatte (#1049, vom Repository gemergt). Danach hat der Executor selbst quittiert: Epoche 125, Lauf 52480373420, `CANDIDATE_MERGED_INTO_MAIN`, Kandidaten-Commit `4e3f0445`, Merge `e8772d9d`.

Gelesen von einer Claude-Sitzung aus dem Kontrollstand `refs/qikvrt/megast-executor/control` und über die GitHub-REST-API. Das EMP-Ledger führte zu diesem Zeitpunkt keine Verletzung.
