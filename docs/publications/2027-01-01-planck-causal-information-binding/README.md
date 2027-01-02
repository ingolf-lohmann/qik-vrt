# Planck-kausale Information: Die Bindung schließt die Erfassung (#1082, Punkt 5)

Stand: 1. Januar 2027. Thesen und Auftrag: Ingolf Lohmann (#1082). Formalisierung: Claude-Sitzung. Geprüft hat der Lean-Kernel, ohne Bibliothek.

## Die Frage

Punkt 5 aus #1082 verlangt, aus der Kernsemantik abzuleiten oder zu widerlegen, dass jeder unterscheidbare Wirkungsbeitrag erfasst wird. `PCI_T12` hatte gezeigt: Der Datensatz des EFFECT_ACK-Modells (Empfängerprüfungen, Snapshot, Zustand, Freigabebehauptung) erfasst die Wirkung nicht. Das Modell hält fest, **dass** eine Evidenzbindung gültig war, nicht **was** sie bindet.

## Das Ergebnis

Die Frage ist in beiden Richtungen entschieden.

| Satz | Aussage |
| --- | --- |
| `PCI_T20` | Der Datensatz mit gebundener Evidenz erfasst die Wirkung genau dann, wenn die Bindung auf den Fasern des Kerndatensatzes exakt ist |
| `PCI_T20a` | Ein injektiver Digest der Wirkung genügt immer |
| `PCI_T21` | Nach einer Freigabe ist der Kerndatensatz bis auf den Snapshot festgelegt; `evidenceBindingValid` ist dann immer wahr |
| `PCI_T22`, `PCI_T22a` | Notwendigkeit: Freigegebene Wirkungen mit gleichem Snapshot kann nur die Bindung trennen |
| `PCI_T23` | Das Gegenmodell aus `PCI_T12`, vervollständigt: ohne Bindung nicht erfasst, mit Bindung erfasst, mit leerer Bindung nicht erfasst |
| `PCI_T24` | Jedes Modell des Kerns lässt sich so vervollständigen |

In einem Satz: **Ohne Zusatzbedingung ist die Behauptung falsch. Sie gilt genau dann, wenn die Quittung bindet, was die Wirkung getan hat.**

Vier der sieben Sätze brauchen kein Axiom, drei nur `propext`.

## Der laufende Kern, gezählt

Im Kontrollzustand des Executors (Epoche 153) nennen 32 von 35 `DONE`-Quittungen mindestens einen Inhaltsdigest in ihren Befunden; `N2`, `O1` und `S2` nennen keinen. Das ist eine Zählung. Sie zeigt nicht, dass jede dieser Bindungen exakt im Sinn von `PCI_T20` ist.

## Nachprüfen

```
python3 verify_binding.py --lean /pfad/zu/lean-4.19.0/bin/lean
```

Das Skript bindet die vier Kernquellen und die beiden Vorgängermodule an ihre Digests, baut die Kette, vergleicht die Axiomliste mit `binding-axiom-output.txt` und verlangt, dass die Gegenprobe in `negative-binding/` scheitert.

## Grenzen

- Bewiesen ist eine Bedingung und ihre Notwendigkeit, nicht ihr Vorliegen in der Implementierung.
- Das abstrakte Kernmodell führt Evidenz nur als Wahrheitswert. Dieses Modul ergänzt ihren Inhalt; die Kernquellen bleiben unverändert.
- Keine Aussage über die Natur.
