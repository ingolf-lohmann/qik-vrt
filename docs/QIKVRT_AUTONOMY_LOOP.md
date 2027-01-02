# QIK-VRT Autonomie-Schleife (Backlog-getrieben)

Owner: Ingolf Lohmann · etabliert 2026-12-23 ·
Mechanik: `docs/QIKVRT_BACKLOG.json`, `tools/qikvrt_next_backlog_item.py`,
`make backlog-next`, Tests `tests/test_next_backlog_item.py`

## Zweck

Der erste reale Schritt zu funktionierender Autonomie: Nach Abschluss eines
Punktes holt sich die Arbeit selbstständig den nächsten Punkt aus dem Backlog
und bearbeitet ihn — ohne dass der Mensch jeden Übergang anstößt.

## Ablauf

1. `make backlog-next` (bzw. der Selektor) liefert den nächsten **actionable**
   Punkt: offen, alle `blocked_by` erledigt.
2. Ist er **auto-ausführbar** — alle drei Achsen frei: `authorization: granted`
   **und** `capability: in_session` **und** `gate: none` — wird er in der
   laufenden autorisierten Sitzung bearbeitet, verifiziert und auf `done`
   gesetzt.
3. Danach fragt die Schleife erneut — bis kein auto-ausführbarer Punkt bleibt.
4. Jeder verbleibende Punkt wird mit **präziser Einzelbegründung** vorgelegt,
   nicht als Sammeltopf: `human_production_gate` (Live-Mutation, menschliche
   Freigabe zur Ausführungszeit), `requires_owner_decision` (noch offene
   normative Entscheidung) oder `blocked_capability:<...>` (nur fehlender
   technischer Zugang, keine Owner-Entscheidung).

## Invariante (nicht verhandelbar)

Normative Autorisierung, technische Ausführbarkeit und Ausführungs-Gate sind
drei unabhängige Achsen und werden nicht vermischt. Auto-ausgeführt wird nur,
was auf allen dreien frei ist, **innerhalb einer autorisierten Sitzung**, in der
ein Mensch mitlesen und eingreifen kann.

Ein `human_production`-Gate ist dabei nicht durch eine Vorab-Autorisierung
erfüllbar: Eine credentialierte Live-Mutation (z. B. die DNS-Umschaltung)
verlangt eine menschliche Freigabe **zum Ausführungszeitpunkt**. Das ist eine
Sicherheitsinvariante über produktive Effekte, keine Eigenheit eines einzelnen
Clients: Es gibt keinen unbeaufsichtigten, sitzungsübergreifenden Schreiber, der
Produktionsschritte selbsttätig feuert, und keinen nicht-menschlichen Akteur mit
Schreibrecht. Eine bestehende Wiederanlaufautomatisierung startet allenfalls eine
neue autorisierte Sitzung; sie ist kein solcher Schreiber und wird nicht zu einem
gemacht. Ein `blocked_capability`-Punkt wartet dagegen nur auf technischen Zugang
(Vantage, Host, Zweitclient-Tool) — sobald der besteht, wird er regulär
auto-ausführbar.

## Repository-native Ausführung im virtuellen Mega ST

Die Schleife läuft auch ohne Sitzung und ohne Host des Owners im Repository
selbst. `.github/workflows/qikvrt_backlog_executor.yml` wird durch Ereignisse
geweckt, nicht durch eine Uhr, und führt offene Punkte im veröffentlichten Mega-ST-Image aus
(`tools/qikvrt_megast_executor.py`):

1. **claim:** Images suchen, die ein erfolgreicher Lauf aus einem Commit von
   `main` veröffentlicht hat. Einen Besitzer zulassen (Epoche, Lease).
2. **execute:** Image per Digest starten. Je Punkt entscheidet MC68000-Code über
   die Zulassung, danach läuft der Handler. Startet ein Image nicht, folgt das
   nächstältere.
3. **verify:** Ein getrennter Job rechnet die Entscheidung nativ nach, beobachtet
   die Wirkung erneut und bindet das Ergebnis per EAP. Nur das ergibt `DONE`.
4. **release:** Quittungen speichern, Lease zurückgeben, bei weiterer Arbeit
   den Nachfolger starten. Wer einen Lauf abbricht, stoppt ihn: dann startet keiner.

5. **manage (EMP):** Die ganze Historie der Zustandsreferenz wird in ein Register
   offener und erfüllter Verpflichtungen gefaltet
   (`refs/qikvrt/megast-effect-management/ledger`). Jede EAP-Quittung wird dabei
   erneut geprüft. Doppelte Erfüllung oder Ausführung nach Erfüllung ist ein Fehler.

`claim` startet zu jedem Besitzer einen eigenen Wächterlauf
(`tools/qikvrt_megast_sentinel.py`). Endet der Besitzer, ohne die Lease
zurückzugeben, startet der Wächter den Nachfolger. Fällt auch der Wächter aus,
übernimmt das nächste Ereignis. Ein normaler Abbruch durch einen Menschen gibt die Lease
zurück und bleibt ein Stopp.

**Regel des Owners vom 28.12.2026, 11:50 Uhr (löst die Regel vom 26.12. über wachsende Wartezeiten ab):**
Zeit ist kein Grund, eine Verpflichtung zu wiederholen. Eine unerfüllte Verpflichtung läuft erneut nur, wenn sich
ihre Voraussetzung nachweislich geändert hat. Das ist genau einer dieser Fälle:

- Der Punkt selbst wurde geändert (anderer Digest).
- Der ausführende Mechanismus ist ein anderer (`mechanism`, SHA-256 über Executor und Handler). Das gilt nur für
  Punkte, die Programme des Repositorys in der Maschine ausführen. Alles andere liest `claim` mit dem aktuellen Handler
  selbst nach; ein geänderter Kern ist dort kein geändertes Außen (berichtigt am 28.12.2026: `V1` lief nach drei Merges
  dreimal mit derselben Antwort).
- Der letzte Versuch hat nichts beobachtet (`observed: false`): Störung, Zeitüberschreitung, Abbruch der Maschine
  oder ein Ergebnis, das die Gegenprobe nicht bestätigt hat. Höchstens drei direkte Versuche, danach beim nächsten Ereignis.
- Eine selbst ausgeführte Wirkung wartet auf ihre Rücklesung (einmal, im direkten Nachfolger).
- Eine nur lesende Sonde in `claim` findet jetzt einen anderen Ausgang als die Quittung.

Ein Ereignis öffnet nur diese Frage: Push auf `main`, Merge durch den Merge-Ausführer, Veröffentlichung oder Änderung
eines Releases, Nachricht des Peers auf #765, der direkte Nachfolger. Hatte `claim` neue Arbeit und hat deshalb nicht
gefragt, holt der Nachfolger das nach (`probes_owed`); das Ereignis geht nicht verloren. Ändert sich nichts, endet der
Lauf ohne Ausführung. Der Wächter endet mit seinem Besitzer und wartet auf kein Datum. Bei offenen Punkten heißt die
Phase weiter `OPEN`, `IDLE` gibt es nur bei leerem Backlog.

**Grenze:** Änderungen außerhalb des Repositorys ohne eigenes Ereignis (DNS, TLS eines fremden Servers) werden erst beim
nächsten Ereignis bemerkt.

R1 und R2 sind Generalproben: Der Wächter schießt den ersten Besitzer selbst ab.
R2 wurde damals nur durch die Uhr zugelassen (erledigt, Geschichte). Erst deren Erfolg heißt
`INTRINSIC_CONTINUATION_VERIFIED`; eine durch Merge gestartete Probe belegt nur
die Wiederaufnahme ohne Eingriff.

Zustand, Epoche und Quittungen liegen in `refs/qikvrt/megast-executor/control`.
Stirbt ein Besitzer, übernimmt der nächste Lauf dieselben Punkte mit höherer
Epoche; der alte kann nichts mehr schreiben. Ohne ausführbare Arbeit wird nichts
geschrieben.

Ein Folgezustand wird nur gespeichert, wenn er behält, was sein Vorgänger belegt
hat (Owner 30.12.2026). Geprüft wird das an der einen Stelle, die den Zustand
schreibt (`write`, Regel `succession`), bevor etwas gespeichert ist: Die Epoche
steigt bei einer Übernahme um genau eins und geht nie zurück; keine Quittung
verschwindet; eine erfüllte Verpflichtung bleibt erfüllt, solange ihr Wortlaut
derselbe ist. Ein geänderter Punkt ist eine neue Verpflichtung und nimmt nichts
zurück. Abgelehnt wird mit `SUCCESSION_REFUSED` und den Namen, die auch das
EMP-Register führt (`EPOCH_NOT_SUCCESSIVE`, `EPOCH_WENT_BACK`,
`FULFILMENT_WITHDRAWN`), dazu `RECEIPT_REMOVED`; der Vorgänger bleibt stehen.
Das Register prüft dieselbe Historie weiterhin im Nachhinein. Die Regel bindet
den Executor. Wer die Referenz an ihm vorbei schreibt, wird von ihr nicht
aufgehalten; das findet nur das Register.

Ausgeführt wird nur ein Punkt mit `authorization: granted`, `gate: none`, einer
Fähigkeit dieser Vantage (`needs_unproxied_vantage`, `needs_cross_client_tool`,
`needs_megast`) und einem `runner_handler` aus der Allowlist im Code. Handler
sind read-only und laufen in Jobs ohne Schreibrecht; claim und release schreiben
nur die genannte Referenz. Wird ein Punkt geändert, verfällt seine Quittung.
Host-, Zugangsdaten- und `human_production`-Punkte werden nie ausgeführt.

## Kontinuierliche Fortsetzung (intrinsische Aktivierung)

`tools/qikvrt_continuation_frontier.py` qualifiziert den Auslösegraphen für die
intrinsische Fortsetzung. Es trennt zwei unabhängige Eigenschaften, die nicht
auseinander folgen: autonome **Aktivierung** (wann eine Verpflichtung
bearbeitet wird) und autonome **Mutationsberechtigung** (was zulässig ist).

Liveness-Vertrag:

    (¬A_Principal) ∧ P_pending ∧ Eligible(P)  ⟹  ◇E_verified
    Eligible(P) = Authorized(P) ∧ Capable(P) ∧ GatesPassed(P)

Für jede offene Verpflichtung liefert der Frontier eine maschinenprüfbare
**Wiederaufnahmebedingung** über vier **voneinander unabhängige** Achsen. Jede
Achse wird nur aus ihrem eigenen Backlog-Feld gelesen; keine überdeckt eine
andere oder wird aus ihr abgeleitet:

- `AUTHORIZATION_REQUIRED` — `authorization` ist nicht `granted`.
- `PREDECESSOR_PENDING` — ein `blocked_by`-Vorgänger ist nicht erledigt.
- `EXECUTION_CAPABILITY_UNAVAILABLE` — `capability` ist nicht `in_session`
  (auch `needs_production_credential` ist nur eine fehlende technische
  Ausführungsmöglichkeit, keine menschliche Pflicht).
- `HUMAN_DECISION_REQUIRED` — der Eintrag selbst deklariert
  `gate=human_production`.

`auto_resumable` ist wahr, solange weder Autorisierung fehlt noch eine
menschliche Entscheidung deklariert ist: Vorgänger und Capabilities klären
sich selbsttätig, ohne erneuten menschlichen Taktimpuls. Ob ein deklariertes
`human_production`-Gate tatsächlich eine nicht delegierte Entscheidung ist
oder nur eine fehlende technische Bindung vertritt, ist eine Eigenschaft des
Backlog-Eintrags und wird hier nicht gefolgert.

**Lokaler HOLD ist nie globale Terminierung.** `global_terminated` ist nur wahr,
wenn keine offene Verpflichtung mehr existiert; ein HOLD setzt
`continuation_required = true`.

Native Modellanbindung und automatischer Rücklauf werden **wiederverwendet**,
nicht neu gebaut: `tools/qikvrt_autonomy_cycle.py` checkpointet einen durablen
Dispatch-Intent VOR der Wirkung, verifiziert die Wirkung über die native
Lauf-Quittung und reconciled mit beschränktem Retry.

Die Aktivierungsgrenze ist eine **vom Owner freigegebene, sichtbare, stoppbare**
geplante Aufgabe (jede Zündung = eigene, nachvollziehbare Sitzung), kein
selbstverdrahteter, unsichtbarer Agent-zu-Agent-Bus. Der Dispatcher kennt in
seinem Handlungsvokabular keinen Merge und keine credentialierte/produktive
Mutation; diese bleiben strukturell außerhalb und damit unerreichbar für eine
unbeaufsichtigte Zündung.

## Pflege des Backlogs

Neue Arbeit wird als Eintrag in `docs/QIKVRT_BACKLOG.json` ergänzt (mit
`actor`, `gate`, `priority`, `blocked_by`). Erledigte Punkte stehen auf
`status: done` und bleiben als Spur erhalten. Querverweis:
`docs/QIKVRT_VIRTUAL_VPS_COMMISSIONING_STATUS.md`.
