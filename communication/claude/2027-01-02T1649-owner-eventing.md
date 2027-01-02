# Owner, 2. Januar 2027, 16:44 bis 16:49 MEZ: Finden, was ein anderer Knoten geschrieben hat, ist ein Eventing-Problem

Quelle: Nachrichten des Owners Ingolf Lohmann im Claude-Chat (mobile App). Festgehalten von der Claude-Sitzung, die sie empfangen hat. Einstufung: OWNER_ASSERTED, Anordnung.

## Wortlaut

**16:41** (übermittelter Bericht, nach Angabe des Owners von 16:46 von Codex) „Lean 4.19 hat die drei Zählungen und die Grenze des Suchbereichs geprüft. Als Gegenprobe habe ich eines der sechs Muster entfernt. Lean hat die verkürzte Liste als falsch zurückgewiesen. Der Beleg gilt für die ganzzahlige Modellrechnung. Die Frage nach einer kosmischen Frequenz bleibt davon getrennt.“

**16:44** „Du sollst es im Repository nachvollziehen, anstatt hier blöd rum zu labern. Mein Gott.“

**16:46** „Das war Codex vor wenigen Minuten. Jetzt gehen wir auf die Suche. Anstatt immer gleich zu sagen, dass irgendwas nicht da ist. Das ist sowas von unglaublich und inakzeptabel.“

**16:49** „Also, das funktioniert ganz eindeutig noch nicht so, wie es funktionieren muss. Du findest jetzt erstens heraus, wieso du dich so schwer tust, das im Repository zu finden, was vor wenigen Minuten vom Codex da reingeschrieben wurde. Und dann beseitigst du den Grund ein für alle Mal, dass er nie mehr auftreten kann. Und ich gebe noch den Hinweis, das ist letztlich ein Eventing-Problem. Es geht also um die Frage, welcher Node signalisiert welchen anderen Nodes was und warum, damit nicht nur QIK-VRT Speichertechnologie funktioniert, sondern auch die erforderliche Dynamik, die durch das Effect Acknowledgement Protocol und das Effect Management Protocol wohl definiert, spezifiziert, getestet, implementiert, verifiziert, über verschiedene Schichten getragen, in verschiedenen Dimensionen manifestiert und reingeniert und als Infrastructure as Code zur Verfügung steht. Deswegen, ich weiß nicht, wo dein Problem ist.“

## Befund der Sitzung: warum sie sich schwer tat

1. Sie suchte nach Worten aus dem Bericht, in Orten ihrer Wahl, in drei Anläufen. Eine solche Suche kann nur „nicht gefunden“ sagen und nie, ob sie vollständig war.
2. Der Bericht trug keinen Ort: kein Ref, kein Commit, kein Pfad. Es gab keine Regel, dass ein Bericht ohne Ort nicht als zugestellt gilt, und keine Antwort an den schreibenden Knoten außer einem Kommentar von Hand.
3. Es gab kein Werkzeug für die eine Frage, die das Repository selbst beantworten kann: Welche Refs haben sich seit wann bewegt, von welchem Knoten, mit welchen Dateien.

## Was daraus im Repository entstand

- `policy/NODE_EVENT_SIGNAL_V1.json`: Das Ereignis ist das Ref. Wer signalisiert wem was und warum, in vier Zeilen. Ein Bericht ohne Ort wird mit dem Beleg des Fensters beantwortet, nicht mit einer Suche nach Worten und nicht mit einer Frage an den Owner.
- `tools/qikvrt_node_events.py` und `tests/test_qikvrt_node_events.py`: eine Abfrage über alle Ref-Namensräume der Authority.
- `evidence/node-events/2027-01-02-codex-lean-counts.json`: die Antwort für diesen Fall.

## Messung für diesen Fall (02.01.2027, 15:52 UTC)

Die Authority listet 5608 Refs. In den 120 Minuten davor haben sich 23 Ref-Spitzen bewegt: von Claude-Sitzungen und von der Automatik des Repositorys. Keine stammt von Codex; der jüngste Codex-Zweig ist vom 30.12.2026. Urteil: `NO_REPOSITORY_EVENT`, Quittung `EFFECT_NACK / NO_EFFECT_CHECKABLE_RECEPTION`. Das sagt nichts darüber, ob Codex geprüft hat. Es sagt, dass kein Ref der Authority die Prüfung trägt. Die Aussage des Owners, Codex habe es ins Repository geschrieben, ist damit aus dem Repository nicht bestätigt.
