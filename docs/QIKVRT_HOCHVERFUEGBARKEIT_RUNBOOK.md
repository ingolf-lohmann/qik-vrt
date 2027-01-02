<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT — Hochverfügbarkeit & Skalierung (Spezifikation + Runbook)

**Stand:** 2026-12-22 · **Zweck:** die Lücke „hochverfügbar / hochskalierbar /
verlustfrei konsolidierbar" so weit schließen, wie es Spezifikation und
Qualifizierung erlauben, und den verbleibenden **Betriebsnachweis** verbindlich
zuweisen.

## Was spezifiziert und qualifiziert ist (Design-Close)

- **Dienste-Klassifikation** (`docs/QIKVRT_SCALE_CONSOLIDATE_CONTRACT.json`,
  Test `tests/test_scale_consolidate_contract.py`, 6 Tests): jeder
  `universal-terminal`-Dienst ist als `STATELESS_REPLICABLE` oder
  `STATEFUL_SINGLETON` klassifiziert; die Klasse folgt zwingend der
  Persistent-Volume-Regel; die State-Carrier entsprechen exakt den Compose-Volumes.
- **Invariantenbindung:** `S` = Vereinigung der Stateful-State-Carrier (+ offene
  Verpflichtungen/Evidenzen). `Scale()` repliziert nur Stateless-Dienste und fügt
  **kein** State-Element hinzu; `Consolidate()` liefert exakt `S` zurück
  (`tools/qikvrt_reconfiguration_invariant.py`, modell-qualifiziert).

## Im Repo garantiert (Pre-Deploy-Last-/NFR-Gate)

Entgegen einer früheren, zu vorsichtigen Einschätzung lassen sich Last und
nicht-funktionale Anforderungen **sehr wohl im Repo/CI** prüfen — das ist der
Pre-Deploy-Garantie-Gate, den ein DevOps-Team will. Umgesetzt in
`tools/qikvrt_load_nfr_probe.py` (+ `tests/test_load_nfr.py`), ausgeführt gegen
die lauffähige Konsolidierungs-Engine:

- **Durchsatz/Performance:** Scale→Consolidate-Zyklen/s gegen Budget (gemessen ~1800/s, Budget 300/s).
- **Last:** großer Zustand (10 000 Elemente) korrekt + im Zeitbudget (< 3 s; gemessen < 0,1 s).
- **Nebenläufigkeit/Robustheit:** 16 parallele Worker, jedes Ergebnis byte-genau erhalten.
- **Resilienz (fail-closed-Garantie):** Knotenverlust während der Konsolidierung
  wird entweder toleriert (repliziert) oder als `CONSERVATION_VIOLATION` **erkannt**
  — über 400 Trials **0 silent loss**. Genau das garantiert die Funktion vor dem Deploy.
- **Verlustfreiheit unter Last:** byte-exakte `S`-Erhaltung über wiederholte Rekonfiguration.

Dieses Gate läuft deterministisch und blockiert ein Deploy, wenn eine NFR reißt.

## Produktionsnachweis (Operations-Close — Owner/Ops-Schritt)

Nur der verbleibende Teil braucht reale Mehr-Host-Infrastruktur und echten
Laufzeit-Zustand — die *physische* Verfügbarkeits-/MTTR-Messung über mehrere
Maschinen, nicht die oben bereits gegateten Funktions-/Last-/Resilienz-Logik.

1. **Orchestrator:** Docker Swarm über ≥ 3 Knoten. **Bereitgestelltes Manifest:**
   `deploy/universal-terminal/stack.swarm.yaml` (statisch gegen den Vertrag
   qualifiziert, `tests/test_orchestration_manifest.py`) — Repliken für Stateless,
   Singletons für Stateful, Postgres Primary/Replica, Overlay-Netz mit
   Service-Discovery (keine statischen IPs), zieht das GHCR-Image. Deploy:
   `docker stack deploy -c deploy/universal-terminal/stack.swarm.yaml qikvrt`.
   Noch auf dem Cluster zu validieren: Gateway→Terminal-Upstream über Service-Name,
   PostgreSQL-Streaming-Replikation, Knoten-Labels (`qikvrt_terminal`, `qikvrt_db_*`).
2. **Stateless skalieren:** `qikvrt-gateway`, `qikvrt-dnsd`, `qikvrt-snmpd` mit
   `replicas ≥ 2` hinter dem Overlay/Ingress (im Manifest gesetzt).
3. **Stateful hochverfügbar machen (nicht durch bloßes Kopieren):**
   - `qikvrt-sqld` (PostgreSQL): Primary/Replica mit synchroner Replikation + Failover.
   - `qikvrt-mirror`, `qikvrt-smtpd`, `qikvrt-sshd`, `qikvrt-universal-terminal`/
     `qikvrt-mc68000` (geteiltes `personal_posix`): zustandsbewusste HA
     (gemeinsamer/replizierter Speicher, aktive/passive Instanz).
4. **Verlustfreie Konsolidierung real nachweisen:** definierten Zustand (DB-Zeilen,
   Mesh-Journal, offene Verpflichtungen, Evidenzen) erzeugen → skalieren →
   konsolidieren → Zustand byte-/datensatzgenau gegen das Ausgangs-`S` prüfen.

### Abnahmekriterien (Operations)

- **Verfügbarkeit:** gemessene Service-Verfügbarkeit über ein Ausfallfenster
  (ein Knoten fällt aus → Dienst bleibt erreichbar), mit Readback.
- **Skalierung:** Last-/Durchsatzmessung bei steigenden Repliken, ohne
  Konsistenzverlust.
- **Verlustfreiheit:** `Consolidate(Scale(S)) == S` am realen Verbund verifiziert
  (nicht nur am Modell), Evidenz abgelegt.

## Abgrenzung (bindend)

Design/Qualifizierung **und** das Last-/NFR-/Resilienz-/Verlustfreiheits-Gate sind
im Repo geschlossen (Klassifikation, Vertragstest, `qikvrt_load_nfr_probe.py`).
Offen bleibt nur die **physische Verfügbarkeits-/MTTR-Messung** über mehrere reale
Maschinen samt echtem Failover und realer Zustands-Konsolidierung — das ist der
Owner/Ops-Schritt auf echter Infrastruktur. Der Assistent liefert Spezifikation,
Vertrag, Last-/NFR-Tests und betreibt keinen realen Mehr-Host-Cluster.
