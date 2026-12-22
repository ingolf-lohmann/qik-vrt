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

## Produktionsnachweis (Operations-Close — Owner/Ops-Schritt)

Dieser Teil kann nicht im Repo oder im Chat erbracht werden; er braucht reale
Mehr-Host-Infrastruktur und echten Zustand.

1. **Orchestrator:** Docker Swarm oder Kubernetes über ≥ 3 Knoten.
2. **Stateless skalieren:** `qikvrt-gateway`, `qikvrt-dnsd`, `qikvrt-snmpd` mit
   `replicas ≥ 2` hinter einem Load-Balancer; statische `ipv4_address` für
   Repliken entfernen (sonst IP-Konflikt), Service-Discovery über das Mesh.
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

Die Klassifikation und der Vertragstest schließen den **Design-/Qualifizierungs-**
Teil der Lücke vollständig. „Vollumfänglich" im Sinne eines **in Produktion
bewiesenen** HA-/Skalierungs-/Verlustfreiheits-Systems ist erst mit den obigen
Operations-Schritten erreicht — reale Mehr-Host-Infrastruktur, echter Zustand,
gemessene Verfügbarkeit. Das ist der Owner/Ops-Schritt; der Assistent liefert
Spezifikation, Vertrag und Tests, betreibt aber keinen realen Cluster.
