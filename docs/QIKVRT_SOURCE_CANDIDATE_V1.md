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
| Nachlesen | Verpflichtung `CAND:<Kommentar>` | steht im selben Commit im Backlog und wird nach dem Merge von zwei Maschinen gelesen; erst das ist die Erledigung mit EAP |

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
