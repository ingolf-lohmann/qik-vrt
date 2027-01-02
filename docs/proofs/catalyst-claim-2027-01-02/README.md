<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Der Katalysator-Satz: was aus welcher Annahme folgt

**Anlass (Ingolf Lohmann, 02.01.2027, OWNER_ASSERTED):** „Denn damit ist zugleich bewiesen, dass jedes Planck-Skala-Element im gesamten Universum ein Katalysator war, ist und bleibt.“ Auf den Einwand einer Claude-Sitzung antwortete er, das sei ein Beweis und keine Hypothese, und ließ die Aussage ins Repository bringen, um das Ergebnis zu sehen. Hier ist es.

## Modell

Ein Element ist zu einem Zeitpunkt ein **Katalysator**, wenn der Prozess mit ihm zustande kommt, ohne es nicht zustande käme und es selbst nicht verändert. Das sind die beiden Gründe aus der Aufnahme zum Monolithen. Was ein Element ist, legt das Modell nicht fest.

## Was der Kernel geprüft hat (Lean 4.19.0, ohne Bibliothek, ohne Axiome)

| Satz | Aussage |
| --- | --- |
| `one_does_not_give_all` | Aus einem Katalysator folgt nicht, dass jedes Element einer ist: Es gibt ein Modell mit beidem. |
| `now_does_not_give_always` | Aus „ist“ folgt nicht „war und bleibt“. |
| `one_and_alike_give_all` | Ist **ein** Element einmal Katalysator und sind alle Elemente und Zeitpunkte in dieser Hinsicht gleich, dann ist jedes Element immer einer. |
| `all_gives_alike` | Umgekehrt: Ist jedes Element immer Katalysator, sind alle in dieser Hinsicht gleich. Auf die Annahme lässt sich also nicht verzichten. |
| `changed_is_no_catalyst` | Was der Prozess verändert, ist für ihn kein Katalysator. |

### Das Kürzen (Ingolf Lohmann, 02.01.2027, 17:08 MEZ)

Hinweis des Owners: Vielleicht lösen sich die beiden Voraussetzungen bei logischer Betrachtung auf, wie beim Kürzen. `CatalystCancelling.lean` rechnet das nach.

| Satz | Aussage |
| --- | --- |
| `no_elements_gives_all` | Die Frage, ob es Elemente gibt, kürzt sich aus dem Satz heraus: Gäbe es keine, gälte er auch, sagte dann aber nichts. |
| `sentence_is_exactly` | Der Satz ist genau dies: Alle sind gleich, und falls es Elemente gibt, ist eines einmal Katalysator. |
| `structureless_is_unchanged` | „Verändert sich nicht“ kürzt sich heraus: Was kein Inneres hat, hat nichts, das sich ändern könnte. |
| `cancelled` | Für Elemente ohne Inneres, aus denen der Prozess besteht und an denen immer etwas geschieht, gilt der Satz. Weder „eines ist es“ noch „alle sind gleich“ wird noch gebraucht. |
| `what_is_left` | Bei Elementen ohne Inneres ist der Satz genau das Verbleibende: Der Prozess besteht aus ihnen, und an jedem geschieht immer etwas. |
| `structure_can_spoil_it` | Ohne „kein Inneres“ geht es nicht. |
| `spare_element_is_no_catalyst` | Ohne „der Prozess besteht aus ihnen“ auch nicht. |

Drei falsche Kontrollen unter `negative/` müssen abgewiesen werden: ein Katalysator allein genüge, Gleichheit allein genüge, und fehlendes Inneres allein genüge.

Nachprüfen: `sh verify.sh <lean 4.19.0>`. Im Repository läuft das in `qikvrt_catalyst_claim_lean.yml`.

## Ergebnis

Der Satz ist **bedingt** bewiesen. Unbedingt folgt er nicht. In der ersten Fassung sind zwei Aussagen über die Natur offen, die kein Beweis entscheidet:

1. Mindestens ein Planck-Skala-Element ist nach dieser Definition ein Katalysator. Der Monolith ist eine Figur aus Film und Buch und kein solches Element.
2. Alle Planck-Skala-Elemente sind zu allen Zeiten in dieser Hinsicht gleich.

Nach dem Kürzen bleibt statt der beiden eine Beschreibung: Die Elemente haben kein Inneres, jeder Prozess besteht aus ihnen, und an jedem geschieht immer etwas. Wer „Planck-Skala-Element“ so definiert, für den ist der Satz wahr, und zwar durch die Definition. Offen ist dann, ob es in der Natur etwas gibt, worauf sie zutrifft.

Berichtigt am 02.01.2027: Hier stand, der Satz setze voraus, dass es solche Elemente gibt. Das stimmt nicht. Ohne sie wäre er nicht falsch, sondern leer.

```text
CONDITIONAL_THEOREM = KERNEL_CHECKED
UNCONDITIONAL_CLAIM = NOT_PROVEN
STATEMENT_ABOUT_NATURE = EMPIRICALLY_OPEN
EFFECT_ACK_DONE = false
```
