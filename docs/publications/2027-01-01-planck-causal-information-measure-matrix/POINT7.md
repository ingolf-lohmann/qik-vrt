# Betrag, Beitrag und die Fortsetzung offener Verpflichtungen

[Quellenrekonstruktion zu #1082](https://github.com/ingolf-lohmann/qik-vrt/issues/1082#issuecomment-8277790967) aus den Gesprächen vom 31.12.2026 und 01.01.2027. Die Lean-Fassung ist eine neue Formalisierung. Die historischen Belegdateien zu PCI_T01 bis PCI_T16 bleiben unverändert.

## Was die Auswertung unterscheidet

In dieser Fassung bezeichnet „Betrag“ den quantitativen Unterschied v in einem reellen Vektorraum V. Für eine Familie W linearer Funktionale ist der Beitrag die gesamte Auswertung F(v) = (w(v)) für w aus W.

Für v und u gilt F(v) = F(u) genau dann, wenn jedes w auf v − u verschwindet. Daher ist die Klasse von v modulo dem gemeinsamen Kern N genau durch F(v) bestimmt. Die induzierte Abbildung auf V/N ist injektiv und erreicht das Bild von F. Insbesondere ist die Klasse von v genau dann von null verschieden, wenn wenigstens ein w(v) von null verschieden ist. Bei leerem W hat der Quotient nur eine Klasse.

PCI_T17a, PCI_T17b und PCI_T17 verwenden die Mengendarstellung dieses Quotienten durch die Äquivalenzrelation gleicher Auswertungen. PCI_T08 bis PCI_T10 liefern bereits Trennung, gemeinsamen Kern und das Kriterium für Erfassungsvollständigkeit. Eine unabhängig vorgegebene Kausalrelation muss separat mit der Äquivalenzrelation verglichen werden. Gleiche Normen reichen nicht aus. Auf der reellen Geraden unterscheiden sich 1 und −1 unter der Identität trotz gleichen Absolutbetrags.

## Was ein persistierter Schritt erhält

Die Identität o umfasst die kausale Zuordnung. pending bezeichnet das vollständige Inventar offener Verpflichtungen zum jeweiligen Zeitpunkt. done erfordert einen verifizierten Abschluss. bound steht für einen gültigen Fortsetzungspfad zur selben Verpflichtung. Ob eine konkrete Implementierung diese Bedeutungen garantiert, ist eine zusätzliche Nachweispflicht.

PCI_T18 setzt die Anfangsinvariante und drei Übergangsregeln voraus. Eine unerledigte Verpflichtung bleibt erhalten. Für eine fortbestehende Verpflichtung muss eine gültige Bindung weiterbestehen oder neu hergestellt werden. Jeder Neuzugang, auch eine dynamische Reparatur, braucht eine Bindung. Induktion über die Schritte liefert die Invariante, denn jeder offene Eintrag ist entweder fortgeführt oder neu. PCI_T18a kombiniert dies mit dem Ausschluss stillen Verschwindens. Der konkrete Pfad darf wechseln.

## Wann ein Fortschritt erfolgt

PCI_T19 fordert, dass eine offene ausführbare Verpflichtung bis zum Fortschritt ausführbar bleibt. Schwache Fairness erzwingt die Ausführung der zugehörigen dauerhaft möglichen Fortschrittsaktion. Bliebe sie aus, wäre die Aktion ab der Aktivierung in jedem Folgeschritt möglich. Das widerspricht der Fairness. PCI_T19a zeigt durch eine konstante Spur, warum die Erhaltungsregeln alleine nicht reichen.

[HandoffProtocol](../../../formalization/HandoffProtocol.lean) beweist inv_reachable, eventually_accepted und idle_stuck für eine Übergabe mit drei Stufen. [CapabilityDelegation](../../proofs/capability-delegation-2026-12-29/CapabilityDelegation.lean) beweist eventually_verified unter Zulassung, Autorisierung, Erreichbarkeit, Bindung und Fairness. Keiner dieser Sätze begründet allein die Voraussetzungen für jede produktive Spur.

## Prüfung

Im Verzeichnis dieses Dokuments mit dem vorhandenen Lean- und Mathlib-Stand ausführen.

```sh
lake build PlanckCausalInformationContinuation
lake env lean PlanckCausalInformationContinuation.lean
```

Der zweite Aufruf gibt die Axiomabhängigkeiten der sieben Sätze aus. Ein erfolgreicher Lauf ist separat am exakten Head zu belegen. Die historischen Axiomlisten erfassen diese Erweiterung nicht.

## Prüfnachweis für den Quellkandidaten 8278108440

Am 01.01.2027 wurde die unveränderte Lean-Datei mit Lean 4.19.0, Mathlib c44e0c8ee63ca166450922a373c7409c5d26b00b und Vertrauensstufe 0 geprüft. Der zweite Prozess hat die Deklarationen aus der kompilierten Datei in eine frische Umgebung mit den Importen eingespielt. Er verwendet denselben Lean-Kernel. Die Aussage bezieht sich auf den Quellkandidaten, unabhängig vom Status der Repository-Integration.

Der Standardbau über Lake enthält das Audit als zusätzliches Ziel. Es prüft die sieben Signaturen und ihre Axiomabhängigkeiten. Zur separaten Wiederholung im Paketverzeichnis nach Bereitstellung der gesperrten Abhängigkeiten dient folgender Ablauf.

```bash
set -euo pipefail
f=PlanckCausalInformationContinuation
echo "bd38b1e5297e19889a4d05e7aab814b7275a90b766c2257b98744f72d6a34854  $f.lean" | sha256sum -c -
lake build PlanckCausalInformationContinuationAudit
t=$(mktemp -d)
trap 'rm -rf "$t"' EXIT
lake env lean -t0 -o "$t/$f.olean" "$f.lean" > "$t/axioms"
diff -u continuation-axioms.txt "$t/axioms"
lake env lean --run Replay7.lean "$t/$f.olean" > "$t/replay"
diff -u continuation-replay.txt "$t/replay"
```

Der Hash bezeichnet die geprüfte Fassung. Jede Änderung verlangt einen neuen Nachweis. Die Wiederholung prüft die sieben Sätze gegen die importierte Bibliothek. Die reale Verfügbarkeit eines Ausführungspfads und Fairness des produktiven Executors bleiben gesonderte Voraussetzungen.
