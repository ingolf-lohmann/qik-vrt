# QIK-VRT Delivery Review — 2027-01-02 — Zenodo- und IETF-Pipeline

Review-geeignete Darstellung des Entwicklungsdurchgangs „eine Freigabe veröffentlicht die ganze Pipeline“
(Owner 02.01.2027, 15:13 MEZ; Wortlaut: `communication/claude/2027-01-02T1513-owner-zenodo-fire-and-forget.md`).
Format: qikvrt_delivery_review_v1 (`policy/DELIVERY_REVIEW_FORMAT_V1.json`; Form aus `docs/QIKVRT_SESSION_DELIVERY_REVIEW_20270102.md`, PR #1119). Akzeptanzmaßstab (Definition of Done):
**integriert auf main und zurückgelesen**. Prüfer ≠ Autor; keine Selbstfreigabe, kein Self-Merge;
Integrität regeneriert + `verify` PASS. Erstellt von einer Claude-Sitzung; Stand des Durchgangs: Head dieses PR.

Basis des Durchgangs (main, gegen das gemessen wird):

Basis: 2afe64bd12f64aca0fa77dc5487f5ee433359b6e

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
| #1124 | Review-Format hart verdrahtet (`policy/DELIVERY_REVIEW_FORMAT_V1.json`, `tools/qikvrt_delivery_review.py`); nach unabhängiger Prüfung am Head `a6d05aaa` (entferntes Artefakt, falsche Größe, Hash aus Nullen wurden angenommen) prüft das Werkzeug jede Datei bytegenau und die Liste gegen die Änderungen des Durchgangs | Test 11 Fälle OK, darunter die drei Fehlerfälle | CI läuft; nicht in main |
| #1124 | Effect Management Protocol -01: Risikomanagement (Abschnitt, EMP-11 bis EMP-13), Owner 17:15 MEZ; -00 unverändert, weil im freigegebenen Zenodo-Paket gebunden | xml2rfc ohne Fehler; idnits (submission) 0 Fehler, 1 Warnung | CI läuft; nicht in main |
| #1124 | Sammelfreigabe des Owners (17:19 MEZ) auf die beiden am selben Tag zurückgegebenen Essay-Kandidaten 1.2.0 angewendet: Autorisierung und Veröffentlichungsauftrag für Sternenkinder und Geist | `load_manifest` des Publishers nimmt beide Aufträge an; `tests/test_essay_release_chain.py` OK | CI läuft; nicht in main |
| #1122 | Aussagen des Owners vom 02.01. (14:53 bis 15:11 MEZ) als Quellenakte und Korpus-Abschnitt 13 | Korpus-Tests 24 OK | CI läuft; nicht in main |

Stand der Pipeline am Head dieses PR: 19 Pakete, 0 veröffentlicht,
4 mit vollständiger Kette, 7 mit Rückgabe und angenommenem Beweis ohne Freigabe,
11 mit unvollständiger Kette (darin enthalten), 4 nur Kandidat.
Internet-Drafts: 5 veröffentlicht, 6 nicht eingereicht.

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
| `communication/claude/2027-01-02T1513-owner-zenodo-fire-and-forget.md` | neu | 2066 | `1592397378849e0bab992ea75bae9ae08ace486e13cbebd1602b8d917a19dc3b` |
| `communication/claude/2027-01-02T1547-owner-hart-verdrahten-hardware.md` | neu | 2712 | `0f1457bde5b19de1c7fa7da67b0cc286560cc19ec6ee1094e565d2005af5e381` |
| `communication/claude/2027-01-02T1715-owner-risikomanagement-emp.md` | neu | 1539 | `d50f9e30cde8bf8200984e75e334cf576778796cdddc13d1984aa6d822d43255` |
| `communication/claude/2027-01-02T1719-owner-sammelfreigabe.md` | neu | 2476 | `89d1bc0ed64670f616a58e4c714f6329eda1efa93e078ef58508030d58626e3a` |
| `docs/QIKVRT_BACKLOG.json` | geändert | 106157 | `f2519eba1a0078f8acc5b17f0b3902a481b4d2de247e2e5c395235e5f939eb61` |
| `docs/publications/2026-08-12-observer-relative-retrocausality/ietf-temporal-provenance-00-candidate/draft-lohmann-qikvrt-temporal-provenance-00.txt` | neu | 36240 | `fa120362d6cab1a5be03c76f5b7aedc43ff2416bbf27b283f680c4fecdcc6d48` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/MACHINE_PROOF_BUNDLE.json` | neu | 20349 | `c7e9fd7446b0d247ec2868e47cb2e3115b29653717604458b106be6b3b2caea7` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/OWNER_DECISION_PROVENANCE.json` | neu | 3561 | `e80b3cc919ce47177eb6fe93269d4146e257e549405142a7d3949261a1fbee0d` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/OWNER_ZENODO_AUTHORIZATION.json` | neu | 10390 | `81f210ea82af325e3e19ffd2090e5bf0a4e4248661fae3e945c06d3586628e0e` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/PACKAGE_MANIFEST.json` | geändert | 6094 | `44ad4cf97d1d5467a044d34612e88c6f1b53aff45916d7d2f61b4f0ac8105e91` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/PREPUBLICATION_RETURN_RECEIPT.json` | neu | 3754 | `60c971e4151732b6d2ac1426c03b4eae998bb8da33d77460464051494934d839` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/README.md` | geändert | 10145 | `512f75b39677aa9b9c3b390d3051f46b8a55120623362d5b46feec843f140b16` |
| `docs/publications/2026-12-29-wir-sind-alle-sternenkinder/publish-request.json` | neu | 11670 | `3d27147f88167ae27d1d5abe912899ccb4003b372b37ab1de19e979a57884ab8` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/BOUNDARY_TESTS.json` | neu | 1359 | `0cc70aa2fdcd18770a8fa05f19274348f34d6cc2865723bb33a675bc22deec23` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/CLAIM_MATRIX.json` | geändert | 6331 | `6bca06ddbede46962819ce7f164525118e3c921780e1ff2d332a01b4129cab57` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/EVIDENCE_READBACK.json` | neu | 1625 | `948b07cc826faaea1894234039c2489308b4442ff68d97756933846e0e22adc8` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/MACHINE_PROOF_BUNDLE.json` | neu | 16598 | `d057c0cfbcfcd0da78a599850743ecfa7343ae2e85f9dd56bde080f7fcf5a5b3` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/OWNER_DECISION_PROVENANCE.json` | neu | 3594 | `84d1800649d3f264e5e88586543ff8acd8017035bb01399351b1f461448b3560` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/OWNER_ZENODO_AUTHORIZATION.json` | neu | 9179 | `ead8136a87f544ee78f7b73b27823832439ea25f9afd4eea59ccda97f2166ce7` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/PACKAGE_MANIFEST.json` | geändert | 3058 | `434411b178aec9f05c703524d6a7ba5f484afe95868c20a92905afd79e1245e5` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/PREPUBLICATION_RETURN_RECEIPT.json` | neu | 2946 | `0c5cd74fb9c54594f8fd1d63b54de1be9f8c2b413ddf384203e3b9740c94c5ae` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/README.md` | geändert | 4380 | `469907981ae76ef2566479ec17ef2c4e0c762646a4b3f943d31a51cba3ec4794` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/SOURCE_EVIDENCE_BINDINGS.json` | neu | 3181 | `f983b9a8a53423003710ebb3bc7ca43412d7118d6c777ed8a4dacfea27453a63` |
| `docs/publications/2027-01-01-der-geist-und-die-lichtgeschwindigkeit/publish-request.json` | neu | 9201 | `98004b3543f331e379cc686a1ace5a8d8216f352379a7b557e407a2f37e262c8` |
| `docs/publications/ZENODO_PIPELINE.json` | neu | 24882 | `211f889a4b45d08d7a248195df8d0b83735e58db76478c4cfff37a533b65c190` |
| `docs/publications/index.html` | geändert | 49358 | `7684a1a78cc6eae733fc61c2827ac915531a309adc06235caf621752f108654f` |
| `docs/publications/index.json` | geändert | 68520 | `c1f06ea29862911e67dc1d6550e7d6500e92a070585ba20635a67112732a8985` |
| `external/ietf/IETF_VALIDATION.json` | neu | 7733 | `b26270ca7e0062efea6c1326bea3f5fc44bfbcbb54c21fd5081a024f00c5de52` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-00.txt` | neu | 10145 | `40a9c239ff6400e957e5bdbde4f199e5856277b3370bcee87c890cd7ed18a55c` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-00.xml` | neu | 8977 | `c8916b169115273f75284c0f50bc84137c23a8481b78b587a434abb6deaac3be` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-01.txt` | neu | 46264 | `ad8af57390beeb9a1316e3940b9f75c2334834376288f6f1ab018e10b0b87b16` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-01.xml` | neu | 41880 | `13ff9ace408d82eaea88127343883d888795efd25e7a01d0bbee5b862e9f954b` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-02.txt` | neu | 49539 | `45b70202c780f07bac6e825b8484aa5ccea6510b020036846720f1216723a5cc` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-02.xml` | neu | 45013 | `8c50e9352b219b62e780beeb9909b70a9a46bb4e8ceb8bb5bce0665628c016e1` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-03.txt` | neu | 55792 | `999ab5f255804de1f41fb7074f29032ab4a2203df2156ae609fb6cefd16f41b0` |
| `external/ietf/archive/draft-lohmann-qikvrt-effect-ack-03.xml` | neu | 51131 | `fc9da2859b1d6fc685c4bb796274b06fe87879ae761003b8a78a4bba5e7d720b` |
| `external/ietf/archive/draft-lohmann-qikvrt-epistemic-status-00.txt` | neu | 15309 | `ba9c16369f61f4282017bd253c4514262d1990ce8e0f89e62c58ae8ac0b9edb0` |
| `external/ietf/archive/draft-lohmann-qikvrt-epistemic-status-00.xml` | neu | 13386 | `4527bea561c585ed233c4ad4aa6cf6053fd60ad8d975a5af73b91070403c2866` |
| `external/ietf/draft-lohmann-qikvrt-effect-ack-http-01.txt` | neu | 12724 | `8df6e84f03d2f4b235c124a361ed1bf10ed4167da11599fd4ff76f8135c75a3c` |
| `external/ietf/draft-lohmann-qikvrt-effect-management-00.CANDIDATE.json` | geändert | 2510 | `d58667d66e0d663e9b9d859c2eee498bc787c66c9171bad96837539e8282af9f` |
| `external/ietf/draft-lohmann-qikvrt-effect-management-01.CANDIDATE.json` | neu | 2724 | `c5e5e0fcb1f72728cf92ee89fac4279ca81af20df52759b52ee93aab05ca2bb4` |
| `external/ietf/draft-lohmann-qikvrt-effect-management-01.html` | neu | 98711 | `7cb1c6ac131f1b776bcc28d43a31b8757558ae82951f4ece9d376970f12f1b9c` |
| `external/ietf/draft-lohmann-qikvrt-effect-management-01.txt` | neu | 35824 | `8603fa5cc4d09f3a8ed87706cbf0e7589461e7426209a77403750c9c6d939960` |
| `external/ietf/draft-lohmann-qikvrt-effect-management-01.xml` | neu | 35698 | `d3db376491448a8a9341927bd6884a9a7e2eefcba725d6809fc7e95ae690b15d` |
| `policy/DELIVERY_REVIEW_FORMAT_V1.json` | neu | 2155 | `a7154bb9a20159e97ca26a45b4c777fd2bb53cd5ca55731179dce1d3305b7885` |
| `tests/test_essay_release_chain.py` | geändert | 4679 | `8ebeeb69cee1549d4200fcc6aa30e63e923f7b6e4ff30b45c71991c70a19f6fa` |
| `tests/test_qikvrt_delivery_review.py` | neu | 5386 | `d10a27682a323015a8eb2c63e58fb61dc0231608539ec5268a0941e708c71dfe` |
| `tests/test_qikvrt_zenodo_pipeline.py` | neu | 3177 | `7267a840cf831f0e8a0f0cfe1ea6abf6d4bb194b855af787491ccf668a902386` |
| `tools/qikvrt_delivery_review.py` | neu | 8318 | `cb26b683c5cbbc0ec591c0ab47f707bfb04e345a2bcec80d1f87c17203d24864` |
| `tools/qikvrt_zenodo_pipeline.py` | neu | 9514 | `9a442393a97b1d5bab98b7759e935ab7ededfe106f1e3bf88eaa553d88a2970a` |

Dieses Review selbst ist ebenfalls Artefakt des Durchgangs; sein Hash steht im Integritätsmanifest.
