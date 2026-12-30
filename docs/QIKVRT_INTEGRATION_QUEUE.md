# Serialisierte Integrationswarteschlange für `main` (24.12.2026)

Owner-Freigabe vom 24.12.2026, 14:42 MEZ (OWNER_ASSERTED, im Chat übermittelt): Die serialisierte
Integration ist freigegeben. Die native GitHub-Merge-Queue steht für Repositories eines
Benutzerkontos nicht zur Verfügung. Vorgaben: genau eine Integrationszulassung, höchstens ein
Main-Writer, persistente Warteschlange, Schutz vor Verhungern, Exact-HEAD/TREE-CAS, intrinsische
Wiederaufnahme, NO_SELF_GRANT, T_qualified = T_promoted. Als erste Integration war #869 vorgesehen;
er ist als #878 am 24.12.2026 um 14:01 UTC gemergt.

## Ursache

Jeder Merge erzeugt die Integritätsdateien (`REPOSITORY_FILE_MANIFEST.json`, `.sha256`,
`SHA256SUMS.txt`) neu. Damit gerät jeder offene PR in Konflikt, sobald sich `main` bewegt. Die
CI-Qualifikation dauert etwa 17 bis 25 Minuten, so lange wie der Merge-Takt paralleler Sitzungen.
Wer zuerst grün ist, merged; alle anderen beginnen von vorn. Am 23./24.12.2026 verlor so eine
Qualifikation fünfmal in Folge. Es entsteht kein Fortschritt für alle, sondern Verhungern.

## Modell

Werkzeug: `tools/qikvrt_integration_queue.py`. Zustand: Branch `qikvrt/integration-queue`. Er
zeigt auf einen Commit, dessen Nachricht der kanonische JSON-Zustand ist:
`{schema, epoch, queue: [{pr, enqueued_at}], lease: {pr, base, head, granted_at, expires_at, renewals} | null}`.

- **CAS:** Jede Änderung ist ein neuer Commit mit dem gelesenen Zustand als Eltern-Commit und wird
  nur per Fast-Forward veröffentlicht. Zwei aus demselben Zustand abgeleitete Schreiber können
  nicht beide gewinnen; der Verlierer liest neu und leitet erneut ab. Die Historie bleibt lesbar.
- **Schreibweg:** Sitzungen veröffentlichen mit einem gewöhnlichen `git push` ohne Force. Das ist
  der einzige Schreibweg, den ihr Proxy zulässt; Git-Data-API und Commit-Status sind dort gesperrt
  (gemessen am 24.12.2026). Ein Push auf einen inzwischen bewegten Branch wird abgelehnt, und genau
  das ist der Compare-and-Swap. Workflows dürfen über die Git-Data-API schreiben, ebenfalls nur per
  Fast-Forward. Jeder Zustands-Commit trägt den leeren Tree: Kein Pfad ändert sich, also startet
  kein Push-Workflow. Dieser Branch ist reiner Zustand, kein PR-Branch; die Writer-Regel aus #845
  für PR-Branches betrifft ihn nicht.
- **Ruhe bei Ruhe:** Ein unveränderter Zustand schreibt nichts (observe(s) = s).
- **NO_SELF_GRANT:** `admit` hängt nur von der Reihenfolge und dem Lease-Zustand ab, nie davon, wer
  aufruft. Zugelassen wird immer der Kopf der Warteschlange.
- **Verhungern ausgeschlossen:** FIFO. Eine Lease läuft nach 45 Minuten ab, einmalige Verlängerung
  für eine noch laufende Qualifikation. Danach ist der nächste offene PR dran; der abgelaufene
  Inhaber reiht sich hinten wieder ein. Geschlossene oder gemergte PRs werden übersprungen.
  Das automatische Mergen lässt einen PR mit Konflikten vorbei, solange er keine Lease hält; er behält seinen Platz.
- **Exact-HEAD/TREE:** `bind` verlangt, dass der Head die Lease-Basis enthält. `gate` lässt nur zu,
  wenn PR, gebundener Head und unveränderte Basis übereinstimmen. `promote` merged genau diesen
  Head und prüft danach T_promoted = T_qualified. Bei Abweichung meldet es HOLD.

## Ablauf für eine Sitzung, die PR N nach `main` bringen will

```
python3 tools/qikvrt_integration_queue.py enqueue --pr N
python3 tools/qikvrt_integration_queue.py admit           # ADMITTED nur für den Kopf der Schlange
#   PR N auf die Lease-Basis bringen (Fenced-Request oder neuer Branch), Integrität neu erzeugen
python3 tools/qikvrt_integration_queue.py bind --pr N --head <HEAD>
#   alle Gates am exakten Head abwarten; bei Bedarf: renew --pr N (einmal)
python3 tools/qikvrt_integration_queue.py gate --pr N --head <HEAD> --post-status
python3 tools/qikvrt_integration_queue.py promote --pr N --head <HEAD>
```

`promote` ist der einzige Weg nach `main`, solange eine Lease besteht. Andere Sitzungen arbeiten
auf ihren Branches weiter, reihen sich ein und mergen nicht. Der Status-Kontext
`QIKVRT integration admission` macht die Zulassung am Head sichtbar, wenn der Schreiber Status
setzen darf; aus Sitzungen ist das gesperrt, dort gibt `gate` die Entscheidung nur aus.

## Requalifizierung ohne Sitzung (28.12.2026)

Der Ablauf oben verlangt eine Sitzung, die den PR auf die Lease-Basis bringt. Ein PR ohne aktive Sitzung
blieb deshalb für immer veraltet: Das automatische Mergen ließ ihn vorbei, niemand zog ihn nach
(#1032 am 28.12.2026). `tools/qikvrt_requalify.py` übernimmt genau diesen Schritt
(`.github/workflows/qikvrt_requalify.yml`). Es sieht nach, wenn ein Testlauf geendet hat, und bei jedem
Takt der Repository-Uhr; steht niemand veraltet an, kostet das vier Anfragen.

- **Wer:** Hält ein offener PR die Lease, nur dieser. Sonst die Reihenfolge der Warteschlange: Der erste
  offene Eintrag, der schon auf `main` steht, ist dran, und es geschieht nichts. Veraltete Einträge davor
  sind Kandidaten in ihrer Reihenfolge. Einträge dahinter bleiben unberührt; sie wären nach diesem Merge
  wieder veraltet.
- **Was:** `main` wird in den Head gemergt, und nur die abgeleiteten Integritätsdateien werden neu erzeugt.
  Ein Konflikt in einer anderen Datei wird benannt und bleibt seinem Autor (`CONFLICT_NEEDS_ITS_AUTHOR`);
  der PR behält seinen Platz, der nächste Kandidat kommt zum Zug.
- **Wie:** Erst die Lease, dann die Veröffentlichung als strikter Fast-Forward über den Fenced-Writer
  (`docs/QIKVRT_FENCED_BRANCH_REQUESTS.md`), dann der Test des neuen Heads. Scheitert die Veröffentlichung,
  kehrt der PR mit seinem alten Eintrag an die Spitze zurück.
- **Wiederholung und Wiederzulassung:** Jeder Versuch hinterlässt
  `refs/qikvrt/requests/requalify/<pr>/<Head des Autors>-<run>`. Gezählt wird je Head, den der Autor gemacht hat.
  Nach drei Versuchen ohne Merge wird der PR übergangen und genannt; er behält seinen Platz. Ein neuer Head
  seines Autors lässt ihn wieder zu, die Zählung beginnt bei null. Das begrenzt wirkungslose Wiederholung;
  es garantiert keinen Fortschritt.
- **Was Nachziehen nicht ändern kann:** Ein PR, den die stehende Regel ohnehin nicht mergen darf
  (ausdrückliche Freigabe nötig, Änderung verlangt), bekommt hier weder den Zug noch hält er ihn auf, ob er auf
  `main` steht oder nicht. Er behält seinen Platz und wird wie bisher gemergt, sobald seine Voraussetzung
  erfüllt ist. Eine Lease, die eine Sitzung einem solchen PR gegeben hat, bleibt unberührt und läuft ab.
- **Kontingent als Ressource:** Vor dem Nachsehen und vor dem Veröffentlichen wird GitHubs Stundenkontingent
  gelesen (das kostet nichts davon). Reicht es nicht, wird nichts begonnen; die Erneuerung ist die
  Fortsetzungsbedingung, der nächste beendete Testlauf oder Takt sieht wieder nach.
- **Was es nicht tut:** Es merged nicht nach `main`, setzt keinen Status und erteilt keine Freigabe; Review,
  CI und `promote` bleiben unverändert. Der Kandidat entsteht ohne Token; der Generator läuft nur, wenn
  der PR ihn nicht verändert hat.
- **Nicht belegt:** der erste Lauf im Repository. Lokal belegt sind die Auswahl, der Kandidat (am echten
  Stand: gleicher Tree wie die von Hand nachgezogene Fassung von #1032) und die Reihenfolge der Schritte.

## Grenzen

- **Keine Durchsetzung durch die Plattform.** Ohne Merge-Queue und Ruleset kann ein direkter
  REST-Merge die Warteschlange umgehen. Die Regel gilt durch `AI` für alle Sitzungen. Ein Merge
  an ihr vorbei zeigt sich als `MAIN_MOVED_SINCE_ADMISSION`; der Inhaber bringt seinen Head dann
  auf die neue Basis und bindet erneut.
- Die Warteschlange beschleunigt die CI nicht. Sie verhindert nur, dass Qualifikationen durch
  Wettläufe entwertet werden.

## Abnahme

Gemessen werden die durch konkurrierende Merges entwerteten CI-Läufe (Soll 0), die erneuten
Qualifikationen je erfolgreichem Merge, die maximale Wartezeit zugelassener Kandidaten, die
konkurrierenden Main-Mutationen während einer Lease (Soll 0) und der Ressourcenverbrauch je
verifiziertem Integrationseffekt.
