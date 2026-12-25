# Universeller verlustfreier Codec, V1

`tools/qikvrt_codec.py` · Auftrag von Ingolf Lohmann, 25.12.2026: „Wie groß müssen diese Slices sein, um genug Informationen zu erhalten, um einen auf Dauer verlustfreien Codec zu implementieren, der auf jegliche Datenströme ein optimales Ergebnis liefert?“

## Was garantiert ist, und was kein Codec kann

Kein verlustfreier Codec verkleinert jede Eingabe. Es gibt 2ⁿ Eingaben der Länge n, aber nur 2ⁿ − 1 kürzere Ausgaben. Das Erreichbare garantiert dieser Codec:

| Eigenschaft | Umsetzung |
|---|---|
| Verlustfrei | `decompress(compress(x)) == x` für jede Bytefolge; CRC-32 im Container |
| Begrenzte Vergrößerung | höchstens `HEADER_MAX` (29) Bytes mehr als die Eingabe; nicht Verkleinerbares wird unverändert gespeichert |
| Bestes von mehreren Verfahren | Der Container behält das kürzeste Ergebnis aus: unverändert gespeichert, Context-Tree Weighting, LZMA2 (Wörterbuch) und bzip2 (Blocksortierung) |
| Universelles Modell | Context-Tree Weighting (Willems, Shtarkov, Tjalkens 1995) über die letzten 4 Bytes mit Krichevsky-Trofimov-Schätzern; der Mehraufwand gegenüber der besten Baumquelle dieser Tiefe ist beweisbar beschränkt |
| Gleich auf jeder Plattform | Das Modell rechnet nur mit +, ·, / und `int()`, die IEEE 754 exakt rundet, ohne log und exp |

## Wie groß eine Scheibe sein muss

Wer eine Scheibe einzeln codiert, lernt ihre Statistik neu. Rissanen hat gezeigt, dass das für ein Modell mit k Parametern auf n Symbolen mindestens etwa (k/2)·log₂ n Bits kostet. Pro Byte fällt der Mehraufwand also wie C·log₂(n)/n.

`measure` codiert den Strom in Scheiben wachsender Länge, misst den Mehraufwand und bestimmt daraus C. Für eine Toleranz ε liefert es die kürzeste ausreichende Scheibe n mit C·log₂(n)/n ≤ ε.

Es meldet außerdem, ob C noch wächst:

- **C pendelt sich ein:** Der Strom hat endliche Komplexität, und die Scheibengröße ist eine feste Zahl.
- **C wächst weiter:** Der Strom zeigt mit jeder Scheibe neue Struktur. Die Vorhersage ist dann nur eine Untergrenze.

Gemessen am 25.12.2026 mit Ordnung 4 und ε = 0,05 Bit pro Byte:

| Strom | Größe | ganz codiert | C (bei 16 KB) | C wächst | ausreichende Scheibe |
|---|---|---|---|---|---|
| Ereignisprotokoll der Actions-Läufe | 48.000 B | 0,318 bit/B | 197 Bit | nein | rund 63 KB |
| Datei `AI` (Text) | 24.000 B | 2,950 bit/B | 334 Bit | ja | mindestens rund 112 KB |

Vergleich am 25.12.2026, Größen in Bytes (QKC = dieser Codec):

| Eingabe | QKC | gewählt | zlib -9 | bzip2 -9 | xz -9e |
|---|---|---|---|---|---|
| `AI`, erste 20 KB | 7.544 | Context-Tree Weighting | 8.414 | 7.733 | 8.056 |
| Ereignisprotokoll, 48 KB | 1.589 | bzip2 | 2.014 | 1.577 | 1.932 |
| Zufall, 4 KB | 4.011 | unverändert | 4.011 | 4.522 | 4.060 |

## Grenzen

- Das Modell ist reines Python mit etwa 15 KB pro Sekunde. Für große Datenmengen braucht es eine Fassung in C.
- Context-Tree Weighting sieht nur 4 Bytes zurück. Wiederholungen über große Abstände decken LZMA2 und bzip2 ab, die der Container mit auswählt.
- „Optimal“ heißt hier: das Beste aus diesen Verfahren plus der Header, und für Baumquellen der Tiefe 4 beweisbar nahe an deren Entropie. Gemessen ist das an zwei Strömen dieses Repositorys, nicht für jede denkbare Quelle.

## Benutzung

```
python3 -B tools/qikvrt_codec.py compress  <eingabe> <ausgabe>
python3 -B tools/qikvrt_codec.py decompress <ausgabe> <eingabe>
python3 -B tools/qikvrt_codec.py measure   <eingabe> --slices 256,1024,4096,16384 --tolerance 0.05
```
