# Kontingentregler mit Ablehnungsgedächtnis (24.12.2026)

## Was GitHub tatsächlich begrenzt

Laut GitHub-Dokumentation („Rate limits for the REST API“, Abschnitt „Primary rate limit for
GITHUB_TOKEN in GitHub Actions“) gilt für das Workflow-Token ein Limit von **1.000 Anfragen pro
Stunde und Repository**, geteilt von allen Jobs aller Workflows. Ablehnungen melden
„API rate limit exceeded for installation“.

Die Antwort-Header, die der Regler aus #847 liest, zeigen einen anderen Topf: `x-ratelimit-limit: 5000`.
Am 24.12.2026 meldeten sie um 16:53 UTC noch 2.669 freie Aufrufe, während GitHub zur selben Minute
mit `remaining=0` ablehnte. Aus den Headern lässt sich das bindende Limit also nicht ablesen. Nur
die Ablehnung selbst zeigt es an, zusammen mit ihrem Rücksetzzeitpunkt.

## Änderung

Der Regler (`.github/workflows/qikvrt_quota_governor.yml`) bekommt ein Gedächtnis:

1. Vor jeder Entscheidung liest er aus dem Actions-Cache (Schlüsselpräfix `qikvrt-quota-refusal-`),
   ob in dieser Stunde schon abgelehnt wurde. Liegt der gemerkte Rücksetzzeitpunkt in der Zukunft,
   lässt er nicht zu, und zwar **ohne eigenen Messaufruf**.
2. Lehnt GitHub seinen Messaufruf ab, schreibt er den Rücksetzzeitpunkt der Ablehnung in den Cache,
   aber nur, wenn dieser höchstens eine Stunde in der Zukunft liegt.
3. Ein ausdrücklicher Start wird weiterhin immer zugelassen. Fehlt das Gedächtnis oder scheitert
   der Cache, misst der Regler wie bisher.

Der Actions-Cache zählt nicht gegen das REST-Limit. Nach der ersten Ablehnung einer Stunde weichen
damit alle geregelten Routine-Verbraucher bis zum Reset. Der Rest des Kontingents bleibt den
ungeregelten Prüf-Gates, der CI und den Merges.

## Grenzen

- Ungeregelte Arbeit (CI, Prüf-Gates, Code-Owner-Review, Review-Executor, Feedback-Empfänger)
  kann das Limit weiterhin allein ausschöpfen.
- Der Cache ist nach Branch getrennt. Geregelte Läufe laufen auf `main` und teilen das Gedächtnis;
  PR-Läufe lesen den Cache von `main` mit.
- Bis zur ersten Ablehnung einer Stunde misst der Regler weiter am falschen Topf.
- Die dauerhafte Lösung ist ein eigenes Kontingent für die Automatik: ein Installations-Token einer
  GitHub-App mit mindestens 5.000 Anfragen pro Stunde. Das Repository sieht dafür schon
  `QIKVRT_RULESET_APP_ID` und `QIKVRT_RULESET_APP_PRIVATE_KEY` vor; beide sind leer.

## Abnahme nach dem Merge

Je Stunde gemessen: Ablehnungen wegen des Installationslimits bei ungeregelten Prüf-Gates
(Soll 0), echte Läufe geregelter Routine-Verbraucher nach der ersten Ablehnung (Soll 0) und
Zeilen `REMEMBERED_REFUSAL` in den Regler-Protokollen.
