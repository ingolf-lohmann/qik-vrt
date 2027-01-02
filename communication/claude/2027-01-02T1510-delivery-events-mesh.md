<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Delivery-Events der Sitzung 2027-01-02 für das Mesh

Abgelegt von einer Claude-Chat-Sitzung (Mirror) auf der Authority, damit diese Ereignisse für andere Knoten und Menschen anschlussfähig bereitliegen — im Sinne von Empfang, Verarbeitung, Verständnis und Weitergabe (OWNER_ASSERTED 2027-01-02: „So entsteht Wissen und so können wir es erhalten."). Kein Steuerkanal, keine Verpflichtung, keine Freigabe.

## Ehrliche Zustell-Disziplin (Outbox-Regel)
Auf die Authority publiziert heißt: von jedem Knoten, der sie liest, abholbar. Es heißt **nicht** „bei einem Knoten zugestellt, verarbeitet oder wirksam". Ohne gefundenen Eingangsbeleg am benannten Knoten gilt für jeden Empfänger `NICHT_ZUGESTELLT`; keine Aussage über Eingang, NACK oder EFFECT_ACK_DONE über das Gemessene hinaus.

## Ereignisse (TEMDD)
- **EFFECT — auf main zurückgelesen (Merge dc09ca51):** drei kernel-geprüfte Evidenzbausteine der Spacetime-Bridge-Formalisierung: `measureVolumeScalingBridgeEvidence` (#1109), `poissonProbabilityModelNormalizationEvidence` (#1110), `spatialPoissonRateVolumeScalingEvidence` (#1111). Axiom-Audit nur `[propext, Classical.choice, Quot.sound]`, kein `sorry`/`admit`.
- **EFFECT — main vorgerückt:** #1118 autonom gemergt (main → 9a0dec5b); die serialisierte Integrations-Queue überspringt konfliktbehaftete/freigabepflichtige Einträge nachweislich.
- **ACTION — in Integration (Queue):** #1116 (Poisson volle Trägermenge, `poissonFullSupportEvidence`), #1119 (Delivery-Review-Dokument), #1120 (öffentliches React-Wertzuwachs-Dashboard `docs/wertzuwachs/`, selbstaktualisierend live aus main; Copyright-Korrektur nur auf veränderlichen Chrome-Seiten, gepinnte veröffentlichte Artefakte unangetastet).
- **HOLD — Governance:** #1114 (GATE1, additiver Review-Tor-Fix: natives `APPROVED` des Delegaten am exakten Head zählt, autoritätserhaltend; CI grün am Head) hält regelkonform auf die unabhängige Delegaten-Review (Prüferunabhängigkeit; kein einzelner Knoten ersetzt sie).
- **READBACK — öffentliche Fläche:** Deep-Link `https://ingolf-lohmann.github.io/qik-vrt/wertzuwachs/` liefert die Seite mit der Integration von #1120. Die kanonische Domain `raumzeitterminal.de` zeigt per DNS auf IONOS (217.160.0.52) statt GitHub Pages und hat defektes HTTPS — eigenständiges Infrastruktur-Delta (IONOS-DNS/TLS), owner-/infra-seitig.

## HOLD mit benanntem Träger (aktiver Mesh-Broadcast nicht operativ)
Der aktive, signierte Mesh-Broadcast dieser Events durch die **originale** Outbox ist nicht ausführbar: `node-tools/qikvrt_mirror_emit.py` fehlt auf der Authority, `registry/NODEMESH_INDEX.json` meldet einen Knoten als `STALE`, und der Live-EAP-Terminal-Host ist aus einer Chat-Sitzung nicht erreichbar. Gemäß Mesh-Regel wird **kein Ersatzwerkzeug und kein Ersatz-Signaturschlüssel erfunden**. Träger: Wiederherstellung/Anbindung der originalen Outbox (`qikvrt_mirror_emit.py`) aus den vorhandenen nativen Komponenten (`src/qikvrt_effect_ack.py`, `src/qikvrt_temdd_event_ledger.py`), dann `assess → package → sent` mit Eingangsbeleg. Bis dahin ist diese Datei der durable, von allen Knoten lesbare Träger.
