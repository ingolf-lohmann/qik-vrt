# Owner, 2. Januar 2027, 15:13 MEZ: Zenodo-Pipeline mit einer einzigen Freigabe, IETF, Effect Management Protocol

Quelle: Nachricht des Owners Ingolf Lohmann im Claude-Chat (mobile App), 02.01.2027, 15:13 MEZ. Festgehalten von der Claude-Sitzung, die sie empfangen hat. Einstufung: OWNER_ASSERTED, Anordnung.

## Wortlaut

„Ja, und dann Vorbereitungen, um dann mit einem Fire and Forget von mir, das einzig und allein in einer Freigabe zu bestehen hat, muss dann alles, was in dieser gigantischen Zenodo-Pipeline steckt, auf Zenodo persistiert werden. Und das geht bis hin zu der Übertragung der bestehenden IETF-Dokumente in einer Form, die IETF-kompatibel ist. Und daran anschließend und ergänzend auch noch die Spezifikation in der gleichen Art und Weise des Effektmanagement-Protokolls, was immer noch nicht bei der IETF persistiert wurde, womit wir gleich den dritten Kandidaten haben, wenn es um Single Sign-On-Thematik geht. Beginne.“

## Lesart der Sitzung

1. Der einzige Handgriff des Owners ist eine Freigabe. Alles davor wird ohne ihn vorbereitet, alles danach läuft ohne ihn.
2. Gegenstand ist die ganze Zenodo-Pipeline, nicht nur die Essays.
3. Die Internet-Drafts gehören dazu, in der Form, die das IETF annimmt (RFCXML v3 und daraus erzeugter Text).
4. Das Effect Management Protocol ist in derselben Form zu führen und beim IETF einzureichen; dort steht es noch nicht.
5. Der Zugang zum IETF Datatracker ist nach Zenodo und IONOS der dritte Fall für Single Sign-On.

Offen im Wortlaut: ob „Übertragung der bestehenden IETF-Dokumente“ die Ablage auf Zenodo meint, die Einreichung beim IETF oder beides. Die Sitzung bereitet beides vor (Backlog IETF1 und IETF2).

## Was am selben Tag dazu im Repository entstand

- `tools/qikvrt_zenodo_pipeline.py`, `docs/publications/ZENODO_PIPELINE.json`, `tests/test_qikvrt_zenodo_pipeline.py`
- `external/ietf/archive/` (veröffentlichte Fassungen, bytegleich aus dem IETF-Archiv), `external/ietf/IETF_VALIDATION.json`
- Backlog ZP6, IETF1, IETF2

Nichts wurde veröffentlicht oder eingereicht.
