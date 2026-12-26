<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. -->
# QIK-VRT Universal Terminal — Deploy-Runbook (virtueller VPS → IONOS)

**Rollen.** Die Infrastruktur ist als IaC definiert (`Dockerfile`, `compose.yaml`)
und TEMDD-qualifiziert (`tests/test_universal_terminal_compose_temdd.py`). Der
**Product Owner** zieht den Produktionshebel; der Assistent liefert die getestete
Definition und diesen Runbook, **führt aber weder den Build noch das Deployment
aus** und authentifiziert sich nicht am IONOS-Host. Genau diese menschliche
Schranke sichert „kein ernstzunehmender Schaden".

Dieselbe Definition läuft lokal (virtueller VPS) und auf IONOS — nur Umgebung
und das `public-tls`-Profil unterscheiden sich.

## 0. Pre-Flight (ohne Docker, überall ausführbar)

```
python3 -B tools/qikvrt_iac_input_check.py
python3 -B -m unittest tests.test_universal_terminal_compose_temdd -v
```

Beide müssen grün sein (Build-Inputs vollständig; Compose-Vertrag erfüllt),
bevor ein Build sinnvoll ist.

## 1. Virtueller VPS lokal (Runner/Dev-Maschine mit Docker + Internet)

Der Image-Build zieht Pakete (firefox-esr, qemu-user, m68k-Cross-Toolchain,
novnc, nginx, postgresql, bind9 …), braucht also Netzzugang auf dem Build-Host.

```
cd deploy/universal-terminal
QIKVRT_REPOSITORY_CONTEXT=../.. docker compose up --build -d
```

Readback (Akzeptanz des virtuellen Laufs):

```
curl -fsS http://127.0.0.1:8771/.well-known/effect-ack   # Effect-Ack-Endpoint
curl -fsS http://127.0.0.1:6080/vnc.html                  # noVNC-Gateway
curl -fsS http://127.0.0.1:8080/qik-vrt/mesh/v1/          # Mesh
docker compose ps                                          # alle Dienste healthy/laufend
```

Der `qikvrt-mc68000`-Dienst (virtueller Mega ST) läuft den C90→MC68000-Code unter
`qemu-m68k`. Abbau: `docker compose down` (benannte Volumes bleiben erhalten).

## 2. IONOS-VPS in Betrieb nehmen (Owner-Host-Schritt)

> **Seit 25.12.2026 gilt für `raumzeitterminal.de`:** `runtime/self-host/VPS_DELIVERY.md` (versiegeltes S1-Paket,
> nur lesend). Dieser größere Stapel ist für den öffentlichen Betrieb nicht freigegeben; sein Firefox-Fernzugang
> hat kein Passwort und wird von der Caddy-Vorschaltung deshalb gesperrt.

Voraussetzungen auf dem IONOS-Host: Docker + Compose-Plugin, Internet für den
Build, und — für `public-tls` — ein öffentlicher A-Record, der bereits auf den
Host zeigt (`raumzeitterminal.de`).

```
# auf dem IONOS-VPS, als berechtigter Operator:
git clone https://github.com/ingolf-lohmann/qik-vrt.git && cd qik-vrt
python3 -B tools/qikvrt_iac_input_check.py          # Pre-Flight
cd deploy/universal-terminal
QIKVRT_REPOSITORY_CONTEXT=../.. QIKVRT_PUBLIC_HOST=raumzeitterminal.de \
  docker compose --profile public-tls up --build -d
```

Produktions-Readback (TEMDD-Akzeptanz): dieselben Endpunkte wie oben, zusätzlich
die öffentlich erreichbare URL frisch rücklesen. Nach dem Maßstab des Repos gilt
`DONE` erst aus Working Software **und** öffentlich erreichbarer URL **und**
frischem Readback dieser URL — nicht aus einem grünen Build allein.

## 3. Rollback

```
docker compose --profile public-tls down   # Container entfernen; Volumes bleiben
```

## 4. Grenzen (bindend)

- Der Assistent führt Build/`up`/Deploy **nicht** aus und nutzt keine
  IONOS-/SSH-Credentials.
- Pre-Flight und TEMDD-Tests belegen Input-Präsenz und Vertragskonformität,
  **nicht** einen erfolgreichen Build, Lauf oder ein Deployment.
- `public-tls` exponiert 80/443; nur auf einem Host starten, dessen A-Record
  bereits auf ihn zeigt. Ohne Profil bleiben alle Ports auf `127.0.0.1`.
