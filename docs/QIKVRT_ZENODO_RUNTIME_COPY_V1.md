<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Laufzeitkopie des Repositorys auf Zenodo (V1)

Auftrag des Owners, 02.01.2027, 00:53 MEZ: Auf Zenodo sollen „nicht nur Dokumente abgelegt werden, sondern auch eine stets aktuell gehaltene Laufzeitkopie der Infrastructure as Code Methodik und Algorithmik von QIK-VRT, sodass daraus potenziell immer das Original wiederhergestellt werden kann“.

Dieses Dokument hält fest, was dazu am 02.01.2027 gemessen wurde, was es jetzt gibt und was fehlt. Alle Messungen stammen aus dem Container einer Claude-Sitzung, gegen `ingolf-lohmann/qik-vrt`.

## Was heute auf Zenodo liegt

- Der Software-Record `10.5281/zenodo.21498774` trägt die Version vom 22.07.2026. `.zenodo.json` und `CITATION.cff` nennen diese Version und als Quelle noch `Goldkelch/qik-vrt`.
- Das jüngste Release des Repositorys ist `v2026.12.28-sentinel-continuation-1.0.0` (Commit `48411fc0a564`, 28.12.2026). Main war am 02.01.2027 um 475 Commits und 274 Dateien weiter.

„Stets aktuell“ ist das nicht.

## Warum das Quellarchiv eines Releases nicht genügt

Gemessen am Quellarchiv des Releases vom 28.12.2026 (310 825 191 Bytes, SHA-256 `7efd713aadcfc414fb8aa30e9da516deab49ac65017eaaf0f3571efa77995d13`):

| Probe | Ergebnis |
| --- | --- |
| Dateien im Archiv | 6428, so viele wie im Baum des Releases |
| `tools/qikvrt_integrity.py verify` im entpackten Ordner | bricht ab: das Werkzeug braucht ein Git-Repository |
| neues Repository aus dem Ordner, `git add -A` | 195 Dateien fehlen, weil `.gitignore` sie ausschließt; im Original sind sie eingetragen |
| dasselbe mit `git add -A -f` | Integritätsprüfung besteht (6280 Einträge), der Baum ist aber ein anderer als der des Releases: einzelne Dateien kommen in anderer Zeilenform zurück |
| Geschichte, Tags, Ledger unter `refs/qikvrt` | nicht im Archiv |

Ein Quellarchiv stellt also einen brauchbaren Dateistand her, aber nicht das Original.

## Was es jetzt gibt

`tools/qikvrt_runtime_copy.py` baut die Kopie und prüft die Wiederherstellung. Es hat keinen Netzzugang und legt nichts ab.

- `build` schreibt ein Git-Bündel mit der vollständigen Geschichte von `main`, allen Tags und den eigenen Ledgern (`refs/qikvrt`) sowie `RUNTIME_COPY_MANIFEST.json`. Das Manifest bindet das Bündel an Größe und SHA-256 und nennt jeden Ref mit seinem Commit.
- `restore-check` nimmt nur Bündel und Manifest, stellt daraus in einem leeren Ordner ein Repository her und bestätigt die Wiederherstellung nur, wenn jeder Ref auf seinem Commit steht, der Kopf den genannten Baum hat, der Arbeitsstand sauber ist und die Integritätsprüfung des wiederhergestellten Repositorys besteht.

Ein Commit trägt seinen Inhalt und seine ganze Vorgeschichte im Namen. Steht der wiederhergestellte Kopf auf demselben Commit, ist er das Original.

Gemessen am 02.01.2027 am Main `5ab30031311869f4e82f0f88b2f377b5dbefbfc1` (Baum `dcd9a99da2f1636ff3045544ecd82a38f8ee73e4`):

| Größe | Wert |
| --- | --- |
| Bündel | 294 549 895 Bytes, SHA-256 `e18970fbd336eea04990d56ade18258755ee34abed484614ff03666be02cd5cd` |
| Inhalt | 4524 Commits auf `main`, 2987 Refs (1 Zweig, 30 Tags, 2956 Ledger-Refs) |
| Bau | 2 Sekunden |
| `restore-check` | bestanden in 18 Sekunden: 2987 Refs gleich, Integrität `PASS verified 6480 classified entries and 6469 immutable digests` |

Nicht in der Kopie: Issues, Pull Requests und Releases als Objekte der Plattform; Secrets, Environments und Regeln; Container-Images und Protokolle der Läufe; die Zweige der Sitzungen.

## Was fehlt

1. **Die Entscheidung über die erste Ablage.** Ein Record auf Zenodo ist öffentlich und lässt sich nicht löschen. Die Kopie enthielte die gesamte Geschichte von `main` mit jeder je eingetragenen Datei. Dazu gehört der Takt: Main bewegt sich an manchen Tagen hundertmal; jede Ablage ist eine bleibende Version.
2. **Ein Zugang, den Zenodo annimmt.** Alle Läufe des Routers endeten bisher mit HTTP 403 (ZP1 bis ZP4).
3. **Der Schritt, der ablegt.** Der vorhandene Publisher nimmt nur Dateien an, die im Repository liegen und dort eine Git-Prüfsumme haben. Ein Bündel des Repositorys kann nicht im Repository liegen. Der Publisher braucht dafür einen zweiten Eingang: bauen, `restore-check`, ablegen, von Zenodo zurückladen, erneut `restore-check`.

Belegt ist damit die Wiederherstellbarkeit aus einer lokal gebauten Kopie. Nicht belegt ist eine Wiederherstellung aus einer bei Zenodo liegenden Kopie; die gibt es noch nicht (Backlog ZP5).
