# QIK-VRT Delivery Review — 2027-01-02 — Zenodo- und IETF-Pipeline

Review-geeignete Darstellung des Entwicklungsdurchgangs „eine Freigabe veröffentlicht die ganze Pipeline“
(Owner 02.01.2027, 15:13 MEZ; Wortlaut: `communication/claude/2027-01-02T1513-owner-zenodo-fire-and-forget.md`).
Format wie `docs/QIKVRT_SESSION_DELIVERY_REVIEW_20270102.md` (PR #1119). Akzeptanzmaßstab (Definition of Done):
**integriert auf main und zurückgelesen**. Prüfer ≠ Autor; keine Selbstfreigabe, kein Self-Merge;
Integrität regeneriert + `verify` PASS. Erstellt von einer Claude-Sitzung; Stand des Durchgangs: Head dieses PR.

## Sprint-Ziel
Alles, was auf Zenodo und beim IETF wartet, so weit vorbereiten, dass der einzige Handgriff des Owners eine
Freigabe ist. Der Zugang zu Zenodo und zum IETF Datatracker steht nach der Anordnung von 15:11 MEZ am Ende.

## DONE — integriert auf main (zurückgelesen)

| PR | Increment | Prüfung | Zustand |
|----|-----------|---------|---------|
| #1113 | Geist-Essay 1.2.0; Gründe jeder Fassung im Paket (`REVISION_LOG.json`) und im Qualitätstor | Qualitätstor 8 Tests; Hörfassung 9 von 1978 Wörtern abweichend | gemergt 02.01., 12:09 UTC (`8a2d83c0`) |
| #1118 | Sternenkinder-Essay 1.2.0 (Tonspur neu; Text unverändert) | Qualitätstor; 55 von 4570 Wörtern abweichend; `make repository-autonomy-test` 1317 OK | gemergt 02.01., 14:00 UTC (`9a0dec5b`) |

## DOING — in Integration

| PR | Increment | Prüfung in der Sitzung | Zustand |
|----|-----------|------------------------|---------|
| #1124 | Pipeline-Zustand aus den Dateien abgeleitet (`tools/qikvrt_zenodo_pipeline.py`, `docs/publications/ZENODO_PIPELINE.json`) | Test `tests/test_qikvrt_zenodo_pipeline.py` (5 Fälle) OK | CI läuft; nicht in main |
| #1124 | Fünf veröffentlichte Internet-Draft-Fassungen bytegleich aus dem IETF-Archiv (`external/ietf/archive/`) | SHA-256 gegen `www.ietf.org/archive/id/` | CI läuft; nicht in main |
| #1124 | Fünf nicht eingereichte Entwürfe, darunter Effect Management Protocol -00, in IETF-Form geprüft (`external/ietf/IETF_VALIDATION.json`) | xml2rfc 3.35.0 ohne Fehler; idnits 3.4.0 (submission) 0 Fehler | CI läuft; nicht in main |
| #1124 | Sternenkinder 1.2.0: Rückgabebeleg und Maschinenbeweis | `qikvrt_zenodo_machine_proof.py`: verified, 15 Aussagen | CI läuft; nicht in main |
| #1124 | Geist-Essay 1.2.0: Quellenbindung, Belegrücklesung, Grenztests, Rückgabebeleg, Maschinenbeweis | verified, 13 Aussagen | CI läuft; nicht in main |
| #1124 | Backlog ZP6, IETF1, IETF2 | Backlog-Tests OK | CI läuft; nicht in main |
| #1122 | Aussagen des Owners vom 02.01. (14:53 bis 15:11 MEZ) als Quellenakte und Korpus-Abschnitt 13 | Korpus-Tests 24 OK | CI läuft; nicht in main |

Stand der Pipeline am Head dieses PR: 19 Pakete, 0 veröffentlicht,
4 mit vollständiger Kette, 7 mit Rückgabe und angenommenem Beweis ohne Freigabe,
11 mit unvollständiger Kette (darin enthalten), 4 nur Kandidat.
Internet-Drafts: 5 veröffentlicht, 5 nicht eingereicht.

## HOLD

| Gegenstand | Blocker | Träger |
|------------|---------|--------|
| Veröffentlichung auf Zenodo (ZP1 bis ZP6) | Zenodo lehnt den im Repository hinterlegten Zugang ab (HTTP 403, Lauf 53180156766); Fähigkeit `zenodo-deposit-publication` NOT_HELD | nach Anordnung des Owners zuletzt; kein Handgriff am PC |
| Einreichung beim IETF Datatracker (IETF1) | Konto des Autors; Bestätigung des Autors per E-Mail | Single Sign-On, dritter Fall nach Zenodo und IONOS |
| Eine Freigabe für alles (ZP6) | Publisher nimmt je Paket eine eigene Freigabe; Sammelrückgabe und Sammelfreigabe nicht gebaut | Sitzung |

## Offen im Backlog (nächste Increments)
Acht Pakete ohne angenommenen Maschinenbeweis (Liste mit fehlenden Dateien: `ZENODO_PIPELINE.json`, Feld `missing`);
Zenodo-Paket für die Internet-Drafts (IETF2), vorher Lizenzfrage der beim IETF veröffentlichten Fassungen;
Sammelrückgabe und Sammelfreigabe (ZP6); `draft-lohmann-qikvrt-effect-ack-03` läuft am 03.02.2027 ab.

## Risiken / Hinweise
- Die Literaturprüfung des Geist-Essays ist ein Vermerk einer früheren Sitzung und hier nicht wiederholt.
- Jeder nicht eingereichte Entwurf trägt die Warnung DOC_DATE_IN_PAST; das Datum am Tag der Einreichung ändert die Bytes.
- Die Freigabe des Owners von 14:56 MEZ ist als Lesart festgehalten und wurde für keine Autorisierung verwendet.
- main zieht weiter; beide PRs wurden mehrfach nachgezogen. Keine Aussage über den geprüften Umfang hinaus.

## Artefakte des Durchgangs (#1124, ohne erzeugte Integritätsdateien)

| Datei | Art | Bytes | SHA-256 |
|-------|-----|-------|---------|
| `communication/claude/2027-01-02T1513-owner-zenodo-fire-and-forget.md` | neu | 2066 | `1592397378849e0b…` |
| `docs/QIKVRT_BACKLOG.json` | geändert | 106157 | `f2519eba1a0078f8…` |
| `docs/publications/2026-08-12-observer-relative-retrocausality/ietf-temporal-provenance-00-candidate/draft-lohmann-qikvrt-temporal-provenance-00.txt` | neu | 36240 | `fa120362d6cab1a5…` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/MACHINE_PROOF_BUNDLE.json` | neu | 20349 | `c7e9fd7446b0d247…` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/PACKAGE_MANIFEST.json` | geändert | 6094 | `44ad4cf97d1d5467…` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/PREPUBLICATION_RETURN_RECEIPT.json` | neu | 3754 | `60c971e4151732b6…` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/README.md` | geändert | 10145 | `512f75b39677aa9b…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/BOUNDARY_TESTS.json` | neu | 1359 | `0cc70aa2fdcd1877…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/CLAIM_MATRIX.json` | geändert | 6331 | `6bca06ddbede4696…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/EVIDENCE_READBACK.json` | neu | 1625 | `948b07cc826faaea…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/MACHINE_PROOF_BUNDLE.json` | neu | 16598 | `d057c0cfbcfcd0da…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/PACKAGE_MANIFEST.json` | geändert | 3058 | `434411b178aec9f0…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/PREPUBLICATION_RETURN_RECEIPT.json` | neu | 2946 | `0c5cd74fb9c54594…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/README.md` | geändert | 4380 | `469907981ae76ef2…` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/SOURCE_EVIDENCE_BINDINGS.json` | neu | 3181 | `f983b9a8a5342300…` |
| `docs/publications/ZENODO_PIPELINE.json` | neu | 23647 | `1ff495a069ff58fa…` |
| `external/ietf/IETF_VALIDATION.json` | neu | 6972 | `78859bf3edb73cac…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-00.txt` | neu | 10145 | `40a9c239ff6400e9…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-00.xml` | neu | 8977 | `c8916b169115273f…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-01.txt` | neu | 46264 | `ad8af57390beeb9a…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-01.xml` | neu | 41880 | `13ff9ace408d82ea…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-02.txt` | neu | 49539 | `45b70202c780f07b…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-02.xml` | neu | 45013 | `8c50e9352b219b62…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-03.txt` | neu | 55792 | `999ab5f255804de1…` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-03.xml` | neu | 51131 | `fc9da2859b1d6fc6…` |
| `external/ietf/archive/draft-lohmann-qikvrt-epistemic-status-00.txt` | neu | 15309 | `ba9c16369f61f428…` |
| `external/ietf/archive/draft-lohmann-qikvrt-epistemic-status-00.xml` | neu | 13386 | `4527bea561c585ed…` |
| `external/ietf/draft-lohmann-qikvrt-effect-ack-http-01.txt` | neu | 12724 | `8df6e84f03d2f4b2…` |
| `external/ietf/draft-lohmann-qikvrt-effect-management-00.CANDIDATE.json` | geändert | 2510 | `d58667d66e0d663e…` |
| `tests/test_qikvrt_zenodo_pipeline.py` | neu | 3177 | `7267a840cf831f0e…` |
| `tools/qikvrt_zenodo_pipeline.py` | neu | 9416 | `b27b87b3e1d3bfb0…` |
| `docs/QIKVRT_DELIVERY_REVIEW_20270102_ZENODO_IETF.md` | neu | (diese Datei) | (siehe Integritätsmanifest) |
