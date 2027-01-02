<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# CD1 als geprüfte Aussage über ein Modell

**Anlass (Ingolf Lohmann, 29.12.2026, OWNER_ASSERTED):** `CD1` soll im mathematischen Kern als Erhaltungsgröße verankert sein: Eine autorisierte Fähigkeit wird übertragen, ein Authentifizierungsgeheimnis nie. Vorgeschlagen war

```
Admitted(k,q,c) ∧ Authorized(h,c) ∧ Reachable(h) ∧ Bound(q,h,c) ⇒ ◇ VerifiedOutcome(q)      □ ¬ SecretTransfer(h,k)
```

mit dem Hinweis, dass Autorisierung allein keine Ausführung garantiert.

## Was geprüft ist

`CapabilityDelegation.lean`, Lean 4.19.0 ohne Bibliothek. Das Modell kennt vier Schritte (Auftrag, Ausführung durch den Träger, Meldung, unabhängige Rücklesung) und keinen, der ein Geheimnis weitergibt.

| Satz | Aussage |
| --- | --- |
| `no_secret_transfer` | Nach jeder Folge von Schritten hält jede Kognition genau die Geheimnisse, die sie vorher hielt. |
| `delegation_delivers_without_transfer` | Sind die vier Voraussetzungen erfüllt, gibt es einen Lauf, der mit geprüfter Wirkung endet, ohne dass sich der Geheimnisbesitz ändert. |
| `eventually_verified` | Unter Fairness (jeder fällige Schritt kommt irgendwann) wird die Wirkung in jedem Lauf irgendwann geprüft. |
| `unreachable_carrier_never_executes` | Ist der Träger nicht erreichbar, führt kein Lauf den Auftrag aus, auch wenn alles andere erfüllt ist. |

Axiome: keine, außer `propext` und `Quot.sound` im zweiten Satz. Zwei falsche Kontrollen unter `negative/` müssen abgewiesen werden: ein Modell mit einem Schritt, der ein Geheimnis weitergibt, und die Behauptung einer geprüften Wirkung ohne erreichbaren Träger.

Nachprüfen: `sh verify.sh <lean 4.19.0>`. Im Repository läuft das im Workflow `qikvrt_capability_delegation_lean.yml` bei jeder Änderung dieses Verzeichnisses.

## Was nicht geprüft ist

- Dass der Executor des Repositorys dieses Modell verfeinert. Die vier Schritte entsprechen `operation_requests`, der Ausführung beim Knoten, `qikvrt_capability_reply_v1` und der Rücklesung durch einen zweiten Handler; diese Zuordnung ist beschrieben, nicht bewiesen.
- Fairness und Erreichbarkeit sind Annahmen des dritten Satzes. Ob sie im Betrieb gelten, ist Gegenstand der Gates G5 und G7.
- Dass kein Geheimnis wandert, folgt im Modell daraus, dass es keinen solchen Schritt gibt. Im Code sichern das die Verbote in den Aufträgen (`forbidden: credential values`) und Tests, kein Beweis.
- Die erste Prüfung lief in einer Claude-Sitzung. Eine unabhängige Prüfung ist erst der Lauf des Workflows.

`EFFECT_ACK_DONE = false`
