<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# Protokollspezifikationen: EAP und EMP

Auf Anweisung von Ingolf Lohmann vom 28.12.2026: beide Spezifikationen in der Form, in der die Veröffentlichung bei der IETF begonnen wurde (Internet-Drafts). Die Dateien liegen im vorhandenen Ordner `external/ietf/`; EAP lag dort bereits, EMP ist neu.

| Protokoll | Dokument | Stand |
|---|---|---|
| Effect Acknowledgement Protocol (EAP) | [`draft-lohmann-qikvrt-effect-ack-03.txt`](../../external/ietf/draft-lohmann-qikvrt-effect-ack-03.txt), [`.xml`](../../external/ietf/draft-lohmann-qikvrt-effect-ack-03.xml) | Text und Quelle bytegleich mit dem IETF-Archiv. Aktiver individueller Internet-Draft vom 2.8.2026, kein RFC, kein IETF-Konsens. Im selben Ordner liegt die spätere Fassung -04 vom 22.12.2026; sie ist nicht eingereicht. |
| Effect Management Protocol (EMP) | [`draft-lohmann-qikvrt-effect-management-00.txt`](../../external/ietf/draft-lohmann-qikvrt-effect-management-00.txt), [`.xml`](../../external/ietf/draft-lohmann-qikvrt-effect-management-00.xml), [`.html`](../../external/ietf/draft-lohmann-qikvrt-effect-management-00.html) | Revision -00 vom 28.12.2026, mit xml2rfc 3.34.0 gerendert. Nicht bei der IETF eingereicht. |

**Rundlauf und Verweise auf laufende Software:** [`release/eap-emp-specification-2026-12-28/QIKVRT_EAP_EMP_ROUNDTRIP.md`](../../release/eap-emp-specification-2026-12-28/QIKVRT_EAP_EMP_ROUNDTRIP.md).

**Herkunft des EMP-Textes:** Anforderungen EMP-1 bis EMP-10 und die Zustände stammen aus dem Kandidaten des Autors vom 10.11.2026 (PR #730). Die übrigen Abschnitte beschreiben, was `tools/qikvrt_megast_executor.py` und `tools/qikvrt_megast_effect_management.py` umsetzen. Der Text wurde von Claude (Anthropic) im Auftrag des Autors ausgearbeitet.

**Prüfen:** `python3 release/eap-emp-specification-2026-12-28/verify_package.py` und `tests/test_protocol_specifications.py`.

**Zenodo:** Der Datensatz ist vorbereitet (`release/eap-emp-specification-2026-12-28/`). Veröffentlicht wird nach der Regel des Repositorys erst, wenn der Autor den exakten Kandidaten zurückerhalten und freigegeben hat.
