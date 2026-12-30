<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Kognitionsübergreifende Nutzung autorisierter Zugänge: Abnahmekette G1 bis G7

**Anforderung (Ingolf Lohmann, 28.12.2026, 17:21 MEZ, OWNER_ASSERTED):** QIK-VRT muss autorisierte Zugriffsfähigkeiten kognitionsübergreifend verfügbar machen, ohne persönliche Authentifizierungsgeheimnisse zwischen den Kognitionen zu übertragen. Die Verpflichtung gehört in den bestehenden Ausführungskern. REUSE_BEFORE_CREATE, ein Schreiber, Lease, Fencing und die bestehenden Autorisierungsgrenzen bleiben. Abgeschlossen ist sie erst nach Readback und unabhängiger Wirkungsprüfung.

Geführt als Verpflichtung `CD1`. **Stand: offen.**

## Was im Kern schon vorhanden ist

Die Delegation ist umgesetzt und hat mit einem Knoten gearbeitet:

1. `state/autonomy/EXECUTION_CAPABILITIES_V1.json` nennt je Bindung die Knoten, die sie halten könnten.
2. Daraus entstehen Fragen (`Q:<Bindung>:<Knoten>`) und Aufträge (`operation_requests`), veröffentlicht in `state/autonomy/CAPABILITY_QUERIES_V1.json`.
3. Der Knoten antwortet auf seinem eigenen Kanal mit `qikvrt_capability_reply_v1`. Hält er die Bindung, führt er die Operation selbst aus und meldet das Ergebnis. Zugangsdaten wandern nicht.
4. Der Executor liest die Antwort (`peer_binding_readback`), prüft Urheber, App und Digest der Frage, lässt sie von einem zweiten Job bestätigen und bindet sie mit EAP und EMP.

Belegt mit Codex: fünf beantwortete Fragen (Epoche 39) und drei selbst ausgeführte Operationen (`S1`, `S3.1`, `R3.C`).

## Was für Claude gemessen ist (Claude-Sitzung, 28.12.2026, 18:20 bis 18:45 MEZ)

| Zugang | Befund |
| --- | --- |
| GitHub | Die Sitzung schreibt über die GitHub-App `claude` (App-ID 1236702) unter der Kennung des Owners. GitHub vermerkt das an jedem Kommentar (`performed_via_github_app`). Heute genutzt bis zur Wirkung: Merge von #1024 über die Integrationsschlange, vom Executor selbst zurückgelesen (`LS1`, Epoche 108, EAP und EMP). |
| Microsoft 365 | Microsoft Entra stellt dem Konnektor ein Token aus; Rechte: Mail, Dateien und Kalender lesen und schreiben, Mail senden. Die Sitzung sieht kein Geheimnis. Ausgeführt: Lesen der Nachricht „Ihr IONOS Server ist bereit!“ von `support@ionos.de` vom 19.10.2026 (SHA-256 des Textkörpers `cb26f6e5…8c54`). Sie nennt Kundennummer, Vertragsnummer und das Produkt „My VPS“, aber keine IP-Adresse. Die Nummern stehen bewusst nicht in diesem Repository. |
| IONOS | Kein Zugang: kein Konnektor, kein Eintrag im Tresor der Sitzung, kein verbundenes Gerät des Owners. |
| Claude-Knoten des Repositorys (`claude.yml`) | Zuletzt am 24.12.2026 gestartet und mit `HOLD_MODEL_CREDENTIAL_ABSENT` beendet (Lauf 51642030280). Seitdem kein Lauf. |

## Stand je Gate

| Gate | GitHub | Microsoft 365 | IONOS |
| --- | --- | --- | --- |
| G1 Zugang gefunden | ja | ja | nur auf Seiten des Owners: Konto und Vertrag belegt, aber keiner Kognition zugänglich |
| G2 Claude kann ihn nutzen | ja | ja | nein |
| G3 Anmeldung über die vorgesehene Schnittstelle | ja | ja | nein |
| G4 Operation selbst ausgeführt | ja | ja, nur lesend | nein |
| G5 Erneuerung ohne Eingriff | für den Zugang des Kontos gemessen: drei Abläufe in Folge ohne Anmeldung, einer davon aus einer per Zeitplan gestarteten Sitzung gemeldet (`G5.1`, Epoche 131) und von einer weiteren Sitzung gelesen (`G5.2`); was die Erneuerung auslöst, ist nicht gemessen | mittelbar gemessen | nein |
| G6 Wirkung unabhängig geprüft, EAP und EMP | ja: für den Merge von #1024 (`LS1`) und für die Meldung einer Claude-Sitzung auf `CL1` (`CL2`, Epoche 122) | nein: kein Handler liest ein Ergebnis einer Claude-Sitzung | nein |
| G7 Fortsetzung ohne ChatGPT und ohne Anstoß | der Executor setzt nach einer Antwort selbst fort (Epochen 121 und 122); Claude antwortet nur, solange eine Sitzung läuft; am 30.12. antwortete eine per Zeitplan gestartete Sitzung auf `G5.1`, also ohne Nachricht, aber nicht durch das Ereignis geweckt | nein | nein |

Zu G5, Stand 28.12.: Beobachtet war nur, dass beide Zugänge ohne Eingriff ein gültiges Token hatten. Stand 29.12., 13:49Z: GitHub nennt für den Zugang der Sitzung einen Ablauf (`github-authentication-token-expiration: 2026-12-29 16:52:26 UTC`). Dieselbe Sitzung hat am 28.12. um 15:48:42Z und am 29.12. um 13:39:47Z gemergt. Ein Zugang, der um 16:52Z abläuft, kann bei höchstens acht Stunden Laufzeit nicht der vom Vortag sein; in der Sitzung hat niemand neu zugestimmt. Den Erneuerungsvorgang selbst zeigt das nicht. Die zweite Lesung nach dem Ablauf steht als `G5.1` im Backlog. Microsoft 365: Aufrufe am 28.12. gegen 16:30Z und am 29.12. um 13:49Z erfolgreich; einen Ablauf zeigt der Connector nicht.

## Lücken

1. **Geschlossen am 29.12.2026 durch `CD2`** (Claude ist als Kommunikations- und Evidenzkanal eingetragen; der Kern hat einer Sitzung einen Auftrag gestellt und die Antwort gelesen, siehe unten). Stand vom 28.12.: **Claude ist im Fähigkeitsregister kein Knoten.** Der Kern kann eine Claude-Sitzung nichts fragen und ihr nichts auftragen. Ein authentifizierter Kanal ist vorhanden: Kommentare auf #765 mit dem Konto des Owners (ID 294949349) und der App `claude`, geprüft nach demselben Muster wie bei Codex. Wer als Antwortender zählt, verschiebt eine Vertrauensgrenze; das entscheidet der Owner (`CD2`).
2. **Claude läuft nur, wenn jemand schreibt.** Ohne den Claude-Knoten des Repositorys gibt es für Claude kein G7. Diesem Knoten fehlt der Modell-Zugang.
3. **`R3.4` ist über diesen Weg nicht erfüllt.** Die Nachricht des Anbieters belegt Konto, Vertrag und Produkt. Welche Ressource die Adresse 217.160.163.62 trägt, sagt sie nicht.
4. **Kein Knoten, den der Kern erreicht, hält einen IONOS-Zugang.** Die vorhandenen Sitzungen liegen nach Angabe des Owners beim ursprünglichen Linux-Nutzer; dieser Knoten hat bisher nicht geantwortet.

## CD2: Claude als Kommunikations- und Evidenzkanal

**Entscheidung (Ingolf Lohmann, 28.12.2026, 17:49 MEZ, OWNER_ASSERTED):** Ja, als autorisierter Kommunikations- und Evidenzkanal, nicht pauschal als verifizierter Ausführungsträger. Die App-Zuschreibung durch GitHub ist ein Identitätsanker; sie beweist weder die Erfüllung einer Verpflichtung noch die Unabhängigkeit einer Prüfung.

Umgesetzt im bestehenden Verfahren für Peers (`peer_binding_readback`), ohne zweiten Controller:

| Bedingung | Umsetzung | Test in `tests/test_claude_channel_delegation.py` |
| --- | --- | --- |
| Identität | Konto, App-Name und App-ID, wie GitHub sie am Kommentar vermerkt; ein Auftrag ohne App-ID im Kanal wird abgewiesen | `test_identity_…` |
| Auftrag | Work-Unit, Request-ID und Nonce stehen im veröffentlichten Auftrag und gehen in dessen Digest ein; die Antwort muss alle vier tragen | `test_order_…` |
| Evidenz | Die Antwort nennt Head und Tree; der Executor liest nach, dass der Commit existiert, diesen Tree hat und auf `main` liegt. EAP und EMP erzeugt der Executor | `test_evidence_…` |
| Replay | Eine Antwort gilt für genau eine Nonce und eine Work-Unit, nie für einen späteren Auftrag | `test_replay_…` |
| Grenzen | Nur eine im Register als gehalten belegte Bindung wird beauftragt. Claude hält dort zwei: den Kanal selbst und den Merge ausdrücklich freigegebener Pull Requests. Keine zu IONOS | `test_limits_…`, `test_claude_is_a_channel_…` |
| Unabhängigkeit | Eine Antwort ist Meldung und Beleg. Die Wirkung liest eine eigene Verpflichtung mit einem anderen Handler zurück | `test_independence_…` |
| Fortsetzung | Ein Kommentar über die App mit einer Antwort ist ein Ereignis; nach der gebundenen Antwort wird die Rücklesung von selbst ausführbar | `test_continuation_…`, `test_the_answer_event_…` |

**Erster Zyklus:** `CL1` beauftragt eine Claude-Sitzung, den Merge von #1037 zurückzulesen und mit Beleg zu melden: Merge-Commit, Head, Tree und wer gemergt hat. Ausgeführt wird dabei nichts. `CL2` liest den Merge unabhängig zurück. `CD2` blieb offen, bis beide erfüllt waren.

**Berichtigung vom 29.12.2026:** Der erste Auftrag verlangte, dass eine Claude-Sitzung #1037 mergt, weil das Workflow-Token das nicht dürfe. Das Repository hat #1037 um 03:40:06Z selbst nachgezogen, geprüft und gemergt (`github-actions[bot]`, Lauf 52442593018). Die Begründung war falsch. Eine Meldung auf den alten Auftrag hätte eine Ausführung behauptet, die Claude nicht geleistet hat; er bleibt unbeantwortet. Die Bindung für den Kanal heißt jetzt `github-readback-report-on-765`. Einen Benutzer braucht ein Merge nur bei Pfaden mit ausdrücklicher Freigabe, wie bei #1024.

**Ergebnis des ersten Zyklus (29.12.2026, Zeiten in UTC):**

| Zeit | Ereignis | Beleg |
| --- | --- | --- |
| 07:16:52 | Das Repository mergt die Berichtigung #1047 selbst | Merge `8fded9d4`, `github-actions[bot]` |
| 07:18:59 | Der Executor stellt den Auftrag und wartet | Epoche 118, Lauf 52471409594, `HOLDER_ACTIVE_NO_BOUND_REPLY` |
| 07:29:31 | Eine Claude-Sitzung antwortet auf #765 | Kommentar 8178099400; GitHub vermerkt die App `claude` (ID 1236702) unter user.id 294949349 |
| 07:29:33 | Der Kommentar startet den Executor; er schließt `CL1` | Lauf 52473208630 (Ereignis `issue_comment`), Epoche 121, `PEER_REPORTED_RESULT`, EFFECT_ACK_DONE |
| 07:31:48 | Der Executor startet seinen Nachfolgelauf selbst; `CL2` liest den Merge von #1037 unabhängig zurück | Lauf 52473536573 (gestartet von `github-actions[bot]`), Epoche 122, `ALL_MERGES_INDEPENDENTLY_VERIFIED`, EFFECT_ACK_DONE |

`CL2` hat mit dem Token des Repositorys dieselben Werte gelesen, die die Antwort nannte: Merge `4cda27f2`, Head `55ee81ab` als Elternteil, Tree `0f86cd02`. Das EMP-Ledger führt bis Epoche 122 keine Verletzung. Zwischen Auftrag und Abschluss kam keine Nachricht des Owners an die Sitzung.

Nicht gezeigt: Die antwortende Sitzung lief, weil der Owner um 03:34 geschrieben hatte, und sie wartete bis 07:29 auf den Merge von #1047. Ohne laufende Sitzung wäre der Auftrag unbeantwortet geblieben.

**Was damit nicht erreicht ist:** Eine Claude-Sitzung läuft nur, wenn jemand schreibt. Der Executor wartet auf die Antwort, er kann sie nicht hervorrufen. G7 für Claude, G5 und `R3.4` bleiben offen.

## Weiterer Abnahmefall: Zenodo (Claude-Sitzung, 29.12.2026)

**Einordnung (Ingolf Lohmann, 29.12.2026, OWNER_ASSERTED):** `CD1` ist eine verbindliche Infrastrukturverpflichtung höchsten Rangs und eine dauerhaft zu erhaltende Eigenschaft, keine einmalige Zugangsaufgabe. Übertragen wird die Fähigkeit, nie das Authentifizierungsgeheimnis. Abnahmefälle sind der Modellzugang des Claude-Knotens, der IONOS-Originalzugang und die GitHub-Autorisierung. Zenodo kommt hier als gemessener Fall dazu (Verpflichtung `ZP1`).

| Gate | Zenodo |
| --- | --- |
| G1 Zugang gefunden | ein Secret liegt im Environment `zenodo-production` (vom Owner gezeigt); alle acht früheren Veröffentlichungen liefen aus `Goldkelch/qik-vrt` |
| G2 nutzbar | nein: Zenodo antwortet auf das Lesen der eigenen Depositionen mit HTTP 403 (Lauf 52450807932) |
| G3 Anmeldung über die vorgesehene Schnittstelle | nein |
| G4 Operation selbst ausgeführt | nein: kein Record |
| G5 Erneuerung ohne Eingriff | nein |
| G6 Wirkung unabhängig geprüft | nein |
| G7 Fortsetzung ohne Anstoß | nein |

Vorhandene Bausteine, mit denen der Fall zu schließen ist:

- Der Router liest den Zugang, bevor der Publisher eine Freigabe verbraucht (#1044). Anlass: Lauf 52433655059 verbrauchte eine Freigabe und scheiterte danach.
- `src/qikvrt_delegated_grant.py` (#1045): Der Owner stimmt einmal bei Zenodo zu, der Token geht vom Anbieter in den geschützten Speicher des Hosts, keine Kognition fasst ihn an. Gegen Attrappen getestet, nicht live belegt; Rückruf im Terminal und Publisher auf dem Host fehlen.

Der Fall zeigt dieselbe Lücke wie IONOS (Lücke 4): Der Kern erreicht keinen Knoten, der den Zugang hält.
## Die Eigenschaft als geprüfte Aussage (29.12.2026)

`docs/proofs/capability-delegation-2026-12-29/` formuliert `CD1` in Lean 4.19.0 an einem Modell mit vier Schritten: Auftrag, Ausführung beim Träger, Meldung, unabhängige Rücklesung. Geprüft sind: Kein Lauf ändert, wer ein Geheimnis hält; mit Zulassung, Autorisierung, erreichbarem Träger und gebundenem Auftrag gibt es einen Lauf bis zur geprüften Wirkung; unter Fairness endet jeder Lauf dort; ohne erreichbaren Träger wird nie ausgeführt. Das ist eine Aussage über das Modell. Dass der Executor es verfeinert, ist beschrieben und nicht bewiesen; Fairness und Erreichbarkeit bleiben Gegenstand von G5 und G7.

## Stand 29.12.2026, 15:00 MEZ: was der Kern jetzt selbst trägt

**Anlass (Owner, 29.12.2026, OWNER_ASSERTED):** Die Ausnahme, mit der #1053 und #1030 eingetragen wurden, darf nicht zum regulären Verfahren werden. Unerfüllte Verpflichtungen müssen ohne neuen Anstoß des Owners anschlussfähig bleiben.

| Verpflichtung | Träger | Was sie auslöst |
| --- | --- | --- |
| `GATE1` Korrektur des Review-Tors | Auftrag des Kerns an Codex, veröffentlicht unter `state/autonomy/CAPABILITY_QUERIES_V1.json` | die gebundene Antwort von Codex auf #765 startet den Executor |
| `GATE2` unabhängige Prüfung dieser Korrektur | Auftrag des Kerns an eine Claude-Sitzung, ausführbar allein durch die Antwort auf `GATE1` | die gebundene Antwort auf #765 startet den Executor |
| `GATE3` Freigabe, Merge, Rücklesung | Sitzung, auf die ausdrückliche Freigabe des Owners | — |
| `CN1` Modellzugang des Claude-Knotens | Der Kern fragt zuerst Codex und die ursprüngliche Linux-Sitzung, ob sie den Zugang halten (Bindung `claude-node-model-credential`). Hält ihn keiner, bleibt der Schritt des Owners an einem eigenen Rechner | danach kann der Knoten Aufträge ohne Sitzung beantworten |
| `G5.1` zweite Lesung des Ablaufs | gebundener Auftrag an eine Claude-Sitzung, gültig ab 16:52:26Z; verlangt einen Start ohne Nachricht des Principal | die gebundene Antwort auf #765 startet den Executor |

Urheberschaft, Prüfung und Freigabe liegen in der Kette bei drei verschiedenen Trägern: Codex, Claude, Owner. Weil Codex schreibt, kann eine Claude-Sitzung die Freigabe des Owners ohne Ausnahme eintragen.

**Was offen bleibt:** Zwischen `GATE1` und `GATE2` läuft nur dann etwas ohne den Owner, wenn Codex läuft und danach eine Claude-Sitzung. Codex läuft, wenn sein ChatGPT-Client gestartet wird; eine Claude-Sitzung, wenn jemand schreibt. Das schließt erst `CN1`. `CN1` ist eine eigene Verpflichtung und blockiert nichts außer dem, was den Knoten selbst braucht. Vor dem Schritt geprüft (REUSE_BEFORE_CREATE): Die Claude-GitHub-App ist installiert, der Workflow und der Name des Secrets bestehen; im Repository ist kein Wert gebunden, und ein Secret-Wert lässt sich aus keinem Repository zurücklesen.

**`R3.4` über Microsoft 365, fortgesetzt vom Stand 28.12.:** Die Vertragsbestätigung des Anbieters vom 17.10.2026 (Hash des Texts `62a9c3b6829ee063bf918a890810b6fadfabc7aceb50952350e460bc1819360e`) nennt Vertrag und Produkt, aber keine IPv4-Adresse. Die Suche nach Nachrichten des Anbieters mit der Adresse oder dem Wort IP-Adresse fand nur diese und eine Anmeldebenachrichtigung von 2023. Über das Postfach ist damit nicht belegbar, welche Ressource 217.160.163.62 trägt. `R3.4` bleibt offen und verlangt einen authentifizierten Zugang beim Anbieter.

## Empfang eines Auftrags (30.12.2026)

Veröffentlicht ist nicht zugestellt. Bis zum Ergebnis war bisher nicht zu sehen, ob ein Auftrag seinen Träger erreicht hat. Ein Empfangsbeleg `qikvrt_order_receipt_v1` schließt diese Lücke. Die Form steht in `state/autonomy/CAPABILITY_QUERIES_V1.json#/order_receipt`, neben den Aufträgen, damit deren Digests gleich bleiben.

- **Bindung:** wie die Antwort an Konto, App, Digest, Request-ID und Nonce; dazu `accepts`.
- **Wirkung:** Mit `accepts: true` hält der Executor ihn als `ORDER_RECEIVED_RESULT_OPEN` fest. Der Auftrag bleibt offen und zählt weiter als unbeantwortet, bis das gebundene Ergebnis vorliegt.
- **Ablehnung:** Mit `accepts: false` hält er `ORDER_DECLINED_BY_HOLDER` fest. Das belegt, dass der Träger den Auftrag gelesen hat, und ist keine Annahme: `HOLDER_ACK_VERIFIED` bleibt `NOT_VERIFIED` mit dem Grund `DECLINED_BY_HOLDER`. Es gilt der jeweils letzte Beleg des Trägers; eine spätere Annahme ersetzt die Ablehnung, und ein gebundenes Ergebnis zählt in jedem Fall. Bis zum 30.12.2026 ergaben Annahme und Ablehnung denselben Zustand (Befund aus der Qualifizierung des Zustellwegs für `WS1`, Kommentar 8206340852 auf #765). Einen anderen Träger sucht der Kern für einen abgelehnten Auftrag nicht selbst; die Ablehnung wird als eigene Ursache gezählt.
- **Auslöser:** Ein Kommentar von Codex auf #765 startet den Executor. Für Claude weckt weiter nur eine Antwort mit `qikvrt_capability_reply_v1`.

**Startweg von Codex, gemessen bis 30.12.2026:** `@codex` startet in Issues keine Aufgaben und in Pull Requests nur Reviews. Der Owner lässt deshalb als Übergang zu, dass die bestehende QIK-VRT-Integrationsautomation in ChatGPT Aufträge an `codex` liest und beantwortet; die reine CI-Beobachtung bleibt unverändert lesend. Eingerichtet wird das in ChatGPT. Ob es geschehen ist und ob die Automation Codex überhaupt starten kann, ist hier nicht belegt. Ein Beleg, der so entsteht, weist die Zustellung nach, nicht die intrinsische Fortsetzung (`G7`). Die Verpflichtung bleibt: Ein offener Auftrag muss auch ohne ChatGPT zur geprüften Wirkung kommen.

**Zustände eines Auftrags** (Projektion, `orders`): `ORDER_PERSISTED`, `DISPATCHED`, `HOLDER_ACK_VERIFIED`, `EXECUTION_STARTED`, `RESULT_RECEIVED`, `INDEPENDENTLY_VERIFIED`, `EFFECT_VERIFIED`. Jeder steht auf eigener Evidenz und ist sonst `NOT_VERIFIED`. Für Übergabe, Ausführungsbeginn und Wirkung gibt es bisher keine Quelle: Das Repository startet keinen Peer, ein Peer meldet keinen Beginn, und ein gemeldetes Ergebnis ist keine Wirkung.

**Was hat Codex am 27.12.2026 gestartet? (rekonstruiert aus GitHub, Zeiten in UTC)**

| Zeit | Ereignis |
| --- | --- |
| 02:37:32 | #988 mit dem Auftrag `S1` gemergt |
| 02:43:35 | eine Claude-Sitzung nennt den Auftrag in #765 (8110078900), ohne `@codex` |
| 02:47:37 | Codex antwortet gebunden auf `S1` (8110147516) |
| 02:51:59 | #989 mit dem Auftrag `S3.1` eröffnet |
| 03:01:07 | Codex antwortet auf `S3.1` am Head von #989 (8110374678) |
| 03:11:01 | #989 gemergt |

- **Ein Merge oder ein Lauf auf `main` war nicht der Auslöser für `S3.1`:** Die Antwort kam zehn Minuten vor dem Merge und nennt den offenen Pull Request.
- **Ein fester Takt ist nicht zu sehen:** Die Kommentare von Codex kommen in Gruppen mit Abständen von wenigen Minuten, dazwischen liegen Stunden.
- **Schluss, plausibel und nicht bewiesen:** Codex lief in einer bereits gestarteten Sitzung und las das Repository mit. Wer sie gestartet hat, steht nicht auf GitHub; das kann nur das ChatGPT-Protokoll belegen. Einen Startweg, der sich wiederverwenden ließe, zeigt der Fall nicht.

## Grenze dieser Aufstellung

Gemessen wurde von einer Sitzung aus. Was sie nicht erreicht, ist damit nicht für das ganze System ausgeschlossen. Für die Suche wurde das Postfach des Owners dreimal durchsucht und eine Nachricht geöffnet; andere Inhalte sind nicht festgehalten. Am 29.12. kamen drei Suchen und eine geöffnete Nachricht des Anbieters dazu. Eine der Suchen lieferte Nachrichten ohne Bezug zum Anbieter; sie wurden nicht geöffnet und sind nicht festgehalten.

## `WS1`: Aufgabenannahme bei erschöpftem Kontingent (30.12.2026)

Der Kern kann Aufgaben des Arbeitsraums mit seiner eigenen GitHub-Identität annehmen, ohne ein Geheimnis zu übertragen. Vom 23. bis 30.12.2026 gelang das in 3 von 15 Versuchen; die übrigen endeten mit `RATE_LIMIT_EXHAUSTED`, weil der Server des Arbeitsraums GitHub ohne Anmeldung abfragt. `WS1` beauftragt Codex mit einem Pull Request: weniger Abfragen oder ein eigener Lesezugang des Servers, dazu eine Wiederaufnahme nach der gemeldeten Rücksetzzeit durch ein vorhandenes Ereignis. Merge und Veröffentlichung der Seite gehören nicht zum Auftrag. `WS2` prüft das Ergebnis unabhängig und misst die Wiederaufnahme. Befund und Grenzen stehen im Eintrag `WS1` in `docs/QIKVRT_BACKLOG.json`.

Wie bei `GATE1` gilt: Veröffentlicht ist nicht zugestellt.

## Prüfung mit Befund: die Berichtigungsrunde als Auftrag (30.12.2026)

**Anlass:** `GATE2` wurde am 30.12. um 10:25:53Z von einer Claude-Sitzung gebunden beantwortet (Epoche 136, Lauf 52730549090), mit der Entscheidung `CHANGES_REQUIRED` für #1073 am Head `af30b3313fc2c38da336778e1567be46c8300854`. Der Kern führte die Prüfung damit als erledigt. `GATE3`, die Freigabe des Owners, hing nur an `GATE2` und wäre frei geworden, ohne dass ein freigabefähiger Stand vorliegt. Für Codex stand der Befund nur als Kommentar am Pull Request, nicht als Auftrag.

| Verpflichtung | Träger | Erfüllt durch |
| --- | --- | --- |
| `GATE1.1` #1073 nach dem Befund berichtigen | Auftrag des Kerns an Codex, ausführbar durch die Antwort auf `GATE2` | siehe Berichtigungsschleife unten |
| `GATE2.1` den berichtigten Stand prüfen | Auftrag des Kerns an eine Claude-Sitzung | siehe Berichtigungsschleife unten |
| `GATE3` Freigabe, Merge, Rücklesung | Sitzung, auf die ausdrückliche Freigabe des Owners | hängt an der geschlossenen Schleife |
| `WS1.1` #1074 nach dem Befund berichtigen | Auftrag des Kerns an Codex | siehe Berichtigungsschleife unten |
| `WS2` Messung am echten Lauf | Sitzung | hängt an der geschlossenen Schleife |

**Befund zu #1073 (`GATE2`):** Der bestellte Fall ist erfüllt: Das native `APPROVED` des Delegierten am exakten Head genügt; Bot, fremde Konto-ID, `COMMENTED`, alter Head und das Autorenkonto zählen nicht. Der Head meldet aber für jeden Pull Request des Kontos `ingolf-lohmann` ohne Review `CODE_OWNER_REVIEW_MISSING`. Der Tor-Workflow fragt die stehende Merge-Regel des Owners nur auf `OWNER_PRINCIPAL_REVIEW_MISSING` oder `OWNER_PRINCIPAL_REVIEW_STALE`. Jeder Pull Request einer Claude-Sitzung wartete dann auf ein natives `APPROVED` von Codex. Außerdem zählt die festgehaltene Freigabe des Owners unter seinem Konto an diesem Head nicht mehr. Das ändert, was der Owner-Record als Anweisung vom 18.10.2026 festhält; bis der Owner anders entscheidet, verlangt `GATE1.1` den Stand von `main`.

**Befund zu #1074 (`WS2`, erster Teil, Head `2252a4f3415e4363901935b2a0a5c27d8350768b`):** Der gemeinsame Sturmschutz ist wiederverwendet, die CI ist grün. Scheitert der eine Wiederholungsversuch nach einer Kontingentsperre aus einem anderen Grund als einer neuen Sperre mit Reset-Zeit, bleibt die Reservierung verbraucht, und jeder spätere Lauf endet mit `ALREADY_CLAIMED`, ohne Versuch. Nachgespielt mit den Funktionen des Heads; nichts löst den Zustand auf.

**Stand von #1076 (11:00:55Z):** Eine einzelne Runde, von Hand als Aufträge gebunden. Das Folgende ersetzt sie.

## Berichtigungsschleife im Kern (30.12.2026, nach 12:14 MEZ)

**Anlass (Owner, 30.12.2026, 12:14 MEZ, OWNER_ASSERTED):** „Die erfolgreiche Ausführung einer Prüfung darf nicht mit der erfolgreichen Erfüllung der geprüften Verpflichtung gleichgesetzt werden.“ Verlangt ist eine rekursive Berichtigung ohne fest vorgegebene Rundenzahl und ohne Umgehung der Prüferunabhängigkeit. Jeder blockierende Befund erzeugt eine persistente Nachfolgeverpflichtung; sie schließt erst nach nachgewiesener Erfüllung, auch wenn die ausführende Kognition unterbrochen wird.

**Was der Kern jetzt tut** (`_review_loop` in `tools/qikvrt_backlog_executor.py`, im bestehenden Handler `peer_binding_readback`):

- Eine Schleife ist eine Menge von Aufträgen, die `main` schon hält: solche, die ein Urheber beantwortet (Pull Request, Head, Tree), und solche, die ein Prüfer beantwortet (genau dieser Head, Entscheidung, Prüfkommentar). Jedes Mitglied nennt die anderen mit ihrem Digest (`runner_args.loop`).
- Der Stand wird bei jedem Lauf neu aus allen gebundenen Antworten auf #765 gefaltet, in der Reihenfolge, in der GitHub sie datiert hat. Er liegt in keinem Prozess und in keiner Sitzung.
- Ein blockierender Befund macht die Berichtigung wieder fällig (`CORRECTION_OWED_AFTER_BLOCKING_REVIEW`), ein neuer Head die Prüfung (`REVIEW_OWED_AT_REPORTED_HEAD`). Eine Rundenzahl gibt es nicht.
- Erledigt ist jedes Mitglied erst, wenn der zuletzt gemeldete Head eine Prüfung mit `NO_BLOCKING_FINDINGS` hat **und** der Pull Request noch an diesem Head und Tree steht; beides liest der Kern selbst von GitHub. Steht der Pull Request an einem Head, den keine gebundene Antwort nennt, ist das ein eigener Zustand (`PULL_REQUEST_HEAD_NOT_REPORTED`).
- Urheber und Prüfer sind verschiedene Peers unter verschiedenen Konten. Sonst entscheidet die Schleife nichts (`REVIEW_LOOP_NOT_INDEPENDENT`).
- Nicht zählen: derselbe Head noch einmal, ein Head, den eine Prüfung blockiert hat, eine Berichtigung, die eine andere als die offene Prüfung nennt, eine Prüfung eines anderen als des gemeldeten Heads, eine Antwort unter fremdem Konto.

| Schleife | Urheber-Aufträge (Codex) | Prüf-Aufträge (Claude) | Erst danach |
| --- | --- | --- | --- |
| Review-Tor, #1073 | `GATE1`, `GATE1.1`, stehend `GATE1.2` | `GATE2`, stehend `GATE2.1` | `GATE3` |
| Aufgabenannahme, #1074 | `WS1`, `WS1.1`, stehend `WS1.2` | stehend `WS2.1` | `WS2` |

Die schon ausgestellten Aufträge `GATE1`, `GATE2`, `GATE1.1`, `WS1` und `WS1.1` behalten ihre Frage und ihren Digest. `GATE2.1` aus #1076 war noch nicht ausgestellt und ist durch den stehenden Prüfauftrag ersetzt; die feste Antwort (`expected_result`) entfällt, weil sie die Rekursion nach einer Runde beendet hätte.

**Gemessen vor dem Merge** (Claude-Sitzung, zwischen 12:20 und 12:27 MEZ, mit den 317 Kommentaren von #765 und den Pull Requests, wie GitHub sie liefert): Schleife Review-Tor: Runde 2, `CORRECTION_OWED_AFTER_BLOCKING_REVIEW`, am Zug ist der Urheber (Head `af30b331`, Befund aus `GATE2`). Schleife Aufgabenannahme: `PULL_REQUEST_HEAD_NOT_REPORTED`; gemeldet ist `1979e984`, der Pull Request steht an `2252a4f3`.

**Was das nicht leistet:**

- Der Kern hält die Verpflichtung und nennt, wer am Zug ist. Er startet keine Kognition. Codex läuft, wenn sein Client läuft; eine Claude-Prüfung braucht eine Sitzung, solange der Claude-Knoten keinen Modellzugang hat (`CN1`). Die vom Owner genannte Liveness-Eigenschaft, dass eine offene Verpflichtung auch ohne Anstoß durch ChatGPT irgendwann nachgewiesen erfüllt wird, ist damit **nicht bewiesen**.
- Nur gebundene Antworten zählen. Ein Befund, der nur als Kommentar an einem Pull Request steht, erzeugt nichts. Die erste Prüfung von #1074 war ein solcher Kommentar; ihr Inhalt steht deshalb im Auftrag `WS1.1`.
- Eine Schleife gilt für die Aufträge, die sie nennt. Für andere Arbeit entsteht sie nicht von selbst; sie muss auf `main` erklärt werden.
- Der Kern prüft, wer geschrieben hat und auf welchen Head sich eine Antwort bezieht. Ob eine Prüfung gut ist, prüft er nicht.

## `G5.1` und `G5.2`: Ergebnis (30.12.2026)

Der Executor hat `G5.1` in Epoche 128 gestellt. Beantwortet hat ihn am 30.12.2026 um 01:02:27Z eine Claude-Sitzung, die die Aufgabe „QIK-VRT Beobachtung“ per Zeitplan gestartet hat (Kommentar 8205548744 auf #765). Der Executor lief drei Sekunden später durch das Ereignis `issue_comment` an (Lauf 52651043305) und schloss `G5.1` in Epoche 131 mit `PEER_REPORTED_RESULT` und EFFECT_ACK_DONE.

`G5.2` ordnet das ein. Geprüft hat eine andere Claude-Sitzung als die antwortende; sie wurde durch eine Nachricht des Owners gestartet.

| Aussage | Wer sie trägt |
| --- | --- |
| Konto 294949349, App `claude` (1236702), Zeit des Kommentars nach GitHub, Digest, Nonce, verlangte Felder und Werte, Ablauf später als 2026-12-29T16:52:26Z | der Executor, Quittung `G5.1` in Epoche 131 |
| Ablaufwert `2026-12-30T08:46:14Z` | Angabe der antwortenden Sitzung; von der prüfenden Sitzung um 01:13:42Z mit demselben Wert gelesen (HTTP 200) |
| Start durch Zeitplan | Angabe der antwortenden Sitzung; der Laufeintrag der Aufgabe nennt Auslösung 00:57:19Z und Ende 01:03:32Z, Lesung (01:01:48Z) und Kommentar liegen in diesem Fenster |
| keine Nachricht des Principals in der Sitzung | Angabe der antwortenden Sitzung; die Aufgabe startet je Auslösung eine frische Sitzung, deren Verlauf von außen nicht lesbar ist |

Die prüfende Sitzung hat den Ablauf dreimal gelesen: 13:49:14Z → 16:52:26Z, 16:52:46Z → 00:47:38Z, 01:13:42Z → 08:46:14Z. In ihr hat sich zwischen den Lesungen niemand angemeldet.

**Belegt:** Der GitHub-Zugang des Kontos wurde zweimal erneuert, ohne dass in der beobachtenden Sitzung eine Anmeldung stattfand. Eine Sitzung ohne Nachricht des Principals konnte ihn lesend und für einen Kommentar nutzen.

**Nicht belegt:** was die Erneuerung auslöst und ob sie geschieht, wenn keine Sitzung läuft. Dass genau die per Zeitplan gestartete Sitzung den Kommentar schrieb, ist zeitlich gebunden, nicht kryptografisch. Die Ausnahme im Auftrag der Aufgabe (ein Kommentar je gebundenem Auftrag) nennt Freigaben des Owners vom 29.12., 21:39 MEZ, und vom 30.12., 00:42 MEZ; das ist Angabe des Aufgabentexts.

**Grenze:** Die Antwort kam über einen Zeitplan alle vier Stunden. Das zeigt Aktivierbarkeit ohne Nachricht, keine ereignisgesteuerte Fortsetzung. G7 für Claude bleibt offen und hängt an `CN1`.

**Halteranfrage im Arbeitsraum:** Der Vertrag bindet seit #1065 die Aufgabe `24671a11-efdb-5c38-9ad4-b3ff22a93dd8` in Version 2. Ihr Text ist für eine Claude-Sitzung nicht lesbar. Die Annahme durch den Kern endete im Lauf 52640445140 mit `RATE_LIMIT_EXHAUSTED`; eine Quittung liegt nicht vor (`WS1`). Dieser Abschnitt erfüllt `G5.2`, wie `main` es beschreibt, und ist keine Quittung für jene Aufgabe.
