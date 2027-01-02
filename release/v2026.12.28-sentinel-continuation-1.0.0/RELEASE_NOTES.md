# Meilenstein: kausal gebundene Sentinel-Fortsetzung 97 → 98 (28.12.2026)

Dokumentarischer Meilenstein. Keine produktive Abnahme, kein Release veröffentlicht.

## Was beobachtet wurde

Der Wächter (Sentinel) eines Mega-ST-Laufs hat nach der Rückgabe der Lease den Nachfolger zur
berechneten Fälligkeit selbst gestartet. Der Nachfolger hat die offene Verpflichtung V1 unter
Epoche 98 übernommen, ausgeführt und einen Beleg hinterlassen. V1 ist nicht erfüllt: Beide
Adressen von `raumzeitterminal.de` lieferten keine gültige HTTPS-Antwort.

| Schritt | Zeit (UTC) | Beleg |
|---|---|---|
| V1, Versuch 8 gespeichert | 06:02:29 | Beleg in Control `136d2f77`, Epoche 97, OPEN |
| Lease zurückgegeben | 06:29:37 | Control `136d2f77` (Commit-Zeit) |
| Rückgabe vom Sentinel vermerkt | 06:32:10 | Lauf 52239603210 |
| V1 wieder fällig (8 Versuche, 128 Minuten) | 08:10:29 | berechnet |
| Nachfolger erzeugt (Bot, `workflow_dispatch`) | 08:10:32 | Lauf 52254121989 |
| Übernahme | 08:10:44 | Control `560f6cfa`, Epoche 98, CLAIMED, `origin` 52239603210 |
| Rückgabe, V1 Versuch 9, `NO_VALID_HTTPS_ANSWER` | 08:12:22 | Control `824bae9a` (Commit-Zeit), Epoche 98, OPEN |

## Dateien

- `MILESTONE_EVIDENCE.json`: maschinenlesbare Evidenz, bytegenau aus Kommentar 8144971471 in #765
  (RaumzeitTerminal). SHA-256 `f2f3ba5fde5cf8565ac4c77f93bef635181baf348b460aea4100eeb14303ed34`.
- `VORLESEARTIKEL_DE.md`: Vorleseartikel, redaktioneller Entwurf von ChatGPT im Auftrag von
  Ingolf Lohmann, bytegenau aus demselben Kommentar. SHA-256
  `1b53a6ab16abe3b9008da56aadaa01abdd4adbed8cf65b45fdb392f33d56f2b0`.

## Unabhängig nachgelesen (Claude-Sitzung, 28.12.2026)

Aus `refs/qikvrt/megast-executor/control` und der GitHub-REST-API, nicht aus dem Kommentar:

- Die drei Control-Commits mit Eltern, Tree, `state.json`-Blob, Epoche und Phase wie angegeben;
  `560f6cfa` hat `136d2f77` als Elternteil, `824bae9a` hat `560f6cfa`.
- Der Claim nennt `origin` 52239603210 und `run_id` 52254121989; `recovered_from_epoch` ist leer.
- Beide Läufe: Auslöser `github-actions[bot]`, Ereignis `workflow_dispatch`, Stand `bc357dff`.
- Die fünf Jobs des Nachfolgers (claim, execute, verify, release, manage) mit den genannten
  Kennungen, alle erfolgreich.
- V1: Digest `c051b3fb…`, Versuche 8 → 9, `ATTEMPTED`, EAP `EFFECT_ACK_CONTINUE`.
- REL2: `DONE` in Epoche 86, `EFFECT_ACK_DONE`, Release 498167766
  (`v2026.12.26-repository-source-1.0.0`), Beschreibung `sha256:bc84050e…`.

Nicht nachgelesen: die Zeitstempel aus den Job-Logs, der Image-Digest und der Protokoll-Hash des
Belegs. Sie stehen in der Evidenzdatei als Angabe des beobachtenden Knotens.

## Was nicht belegt ist

- Keine Wiederaufnahme nach einem Abbruch: Der Vorgänger hat seine Lease regulär zurückgegeben.
- Nicht, dass in den 98 Minuten keine andere Arbeit möglich war.
- Keine gültige HTTPS-Antwort der Domain, keine Abnahme am Originalhost, keine vollständige EMP.
- Kein produktiver Nachweis der Neuermittlung nach einem Abschluss.

## Stand der Veröffentlichung

`RELEASE_PUBLISHED = false`. Der vorgeschlagene Tag `v2026.12.28-sentinel-continuation-1.0.0`
existiert nicht (GET 404 am 28.12.2026). Der Executor hat genau eine zugelassene Wirkung nach
außen: die Beschreibung eines bestehenden Releases zu berichtigen (REL2). Ein Release zu erzeugen
gehört nicht dazu.

`CONTINUATION_REQUIRED = true`, `GLOBAL_DONE = false`.
