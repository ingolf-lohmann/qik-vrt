<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Firefox mit Single Sign-On und QIK-VRT als Add-on: was vorhanden ist und was die Teile noch nicht verbindet

**Anlass (Ingolf Lohmann, 30.12.2026, 04:02 MEZ, OWNER_ASSERTED):** Der Firefox, in dem Single Sign-On und QIK-VRT als Add-on verwendet werden, liegt fertig im Repository. Er ist nur geeignet zusammenzusetzen.

**Befund:** Die Bausteine sind vorhanden, und die Kette, die sie zusammensetzt, ebenfalls. Sie hält an zwei Stellen, an denen ein Wert fehlt, den kein Repository enthalten darf. Der Kern kannte diese Stellen bisher nicht: Im Backlog und im Fähigkeitsregister stand zu Firefox, Add-on und Single Sign-On nichts. Dieser Stand verbindet sie mit dem Kern.

## Was „modifizierter Firefox“ hier ist

Kein veränderter Browser. Es ist ein gewöhnlicher Firefox (Release 158 aus dem Paketarchiv von Mozilla) mit dem QIK-VRT-Terminal als fest verteilter Erweiterung, im Container zusammen mit Xvfb, x11vnc und noVNC (`runtime/self-host/Dockerfile`, Ziel `production`). `runtime/self-host/original-firefox/README.md` begründet die Entscheidung: eine WebExtension statt eines Forks, damit der Browser seine eigene Anmeldegrenze behält.

## Die Kette und ihr Stand

Die Kette steht in `.github/workflows/qikvrt_ci.yml`. Gemessen am 30.12.2026 im Lauf 52659865388 auf `main` `bacc4f55` (02:05Z):

| Glied | Baustein im Repository | Stand in diesem Lauf | Verpflichtung |
| --- | --- | --- | --- |
| 1 Quelle geprüft | `make test`, darin `personal-firefox-boundary-test` | Job `test`: bestanden | — |
| 2 Paket und Container ohne Browser (Profil `temdd`) | Job `container`, Ziel `production-terminal` | bestanden | — |
| 3 Signatur von Mozilla | Job `amo_unlisted`, Quelle `browser/firefox/qikvrt-terminal` (Version 1.2.0) | hält: `AMO_JWT_ISSUER` und `AMO_JWT_SECRET` sind nicht vorhanden | `FX1` |
| 4 Add-on installiert, aktiv, nach Neustart erhalten | Job „Reused S1 + Mozilla Release - Firefox 158 XPI admission“, Ziel `production` | übersprungen, weil keine signierte Bindung vorliegt | `FX2` |
| 5 Abbild veröffentlicht | Job `container_publish` | übersprungen (Variable `QIKVRT_CONTAINER_PUBLISH_ENABLED` ist nicht gesetzt) | — |
| 6 Übergabe an den ursprünglichen Linux-Host über mTLS | Job `container_deploy` | `HOLD_PROTECTED_INPUT_DELIVERY`: kein Host angesprochen, nichts ausgeliefert | `R3` bis `R3.6`, Bindung `linux-host-mtls` |
| 7 Abnahme an `raumzeitterminal.de` | Job `container_public_readback` | übersprungen | `V1`, `S5` |

Daneben die Anmeldung:

| Glied | Baustein im Repository | Stand | Verpflichtung |
| --- | --- | --- | --- |
| A Anmeldepfad (Authorization Code mit PKCE, Ablage nur im geschützten Speicher des Betriebssystems) | `src/qikvrt_personal_auth.py`, `src/qikvrt_effect_ack_http_terminal.py` | implementiert; 53 Tests mit nachgebildetem Anbieter bestanden (30.12.2026, diese Sitzung) | — |
| B Registrierter Client und Owner-Subject | private Konfiguration, gelesen mit `--personal-auth-config` | `NOT_BOUND` (`policy/QIKVRT_DIGITAL_TWIN_SSO_AUTHORITY_V1.json`) | `FX3` |
| C Anmeldung des Owners beim Anbieter, einmal | Firefox auf dem zugelassenen Desktop-Host | nicht belegt | `FX4` |
| D Rücklesung der Sitzung | `personal-auth-readback` | nicht produktiv ausgeführt | `FX4` |
| E Gebundene Wirkung über das Add-on | Prepare, Commit, Rücklesung (`docs/terminal/FIREFOX_EFFECT_ACK_TERMINAL_PROXY_V1.md`) | nicht belegt | `FX5` |

Aus dem Oktober belegt, jeweils nur für den damaligen Head: Firefox 158 startet im Container mit sichtbarem Fenster, noVNC antwortet, ein Neustart erhält das Profil (`evidence/native-runtime-acceptance/firefox-s1-prerequisites-20261016.json`). Das unsignierte Add-on lehnt Firefox unter der Standardrichtlinie ab (`evidence/native-runtime-acceptance/firefox-transport-20261017/extension-installation.json`).

## Was fehlt

Zwei Werte und ein Ort. Keiner davon ist ein Baustein, den das Repository liefern könnte.

1. **Der Signierzugang bei Mozilla.** Ihn stellt das angemeldete Entwicklerkonto bei addons.mozilla.org aus. Bindung `mozilla-amo-signing-credential`.
2. **Der registrierte Client samt Owner-Subject.** Die Registrierung liegt beim Anbieter im Konto des Owners. Bindung `oidc-registered-public-client`.
3. **Der zugelassene Host** mit dem geschützten Speicher eines angemeldeten Desktop-Benutzers. Bindung `linux-host-mtls`, an der auch die Kette `R3` bis `S5` hängt.

Der Kern fragt jetzt selbst, wer die ersten beiden hält: Codex und die ursprüngliche Linux-Sitzung. Ein Wert geht dabei an keine Kognition.

## Was eine Claude-Sitzung mit diesem Firefox kann

- **Nicht:** sich darin anmelden, eine Sitzung übernehmen oder ein Zugangsdatum sehen. `policy/QIKVRT_DIGITAL_TWIN_SSO_AUTHORITY_V1.json` schließt Login-Automatisierung als Ersatz für Single Sign-On aus; `personal/ingolf-lohmann/firefox-assistant/README.md` hält fest, dass eine fremde Cloud-Browser-Sitzung durch den Anmeldepfad nicht angemeldet wird.
- **Wohl:** eine an das Repository gebundene Anforderung stellen. Der Firefox führt sie nach Prepare und Commit in seiner eigenen Sitzung aus, und das Ergebnis wird unabhängig zurückgelesen. Das ist dieselbe Trennung wie bei GitHub: Die Fähigkeit wird genutzt, das Geheimnis bleibt, wo es ist.
- Der Cloud-Browser einer Claude-Sitzung ist nicht dieser Firefox und kann ihn nicht ersetzen.

**Erster Anwendungsfall des Owners:** der gemeinsame Arbeitsraum, dessen Aufgaben und Journal nur ein angemeldetes ChatGPT-Mitglied liest. Das Standard-Add-on hat für diesen Host keine Freigabe. Dafür braucht es eine eigene Host-Freigabe und eine gebundene Anforderung; beides gehört zu `FX5`.

## Zweiter Weg: der virtuelle Mega ST

**Anlass (Ingolf Lohmann, 30.12.2026, 04:43 MEZ, OWNER_ASSERTED):** Neben dem Host gibt es den virtuellen Atari Mega ST. Er bildet über den Browser hinaus die ganze Serverseite ab und ist nutzbar.

Das trifft zu, und es war in der Kette oben nicht berücksichtigt. Der virtuelle Mega ST ist das veröffentlichte Abbild `ghcr.io/ingolf-lohmann/qik-vrt/universal-terminal` (`deploy/universal-terminal/Dockerfile`). Der Executor aktiviert es in jedem Lauf, in dem er etwas ausführt; einen Host des Owners braucht er dafür nicht (`tools/qikvrt_megast_executor.py`).

**Was das Abbild enthält** (gelesen am 30.12.2026 im Abbild `v2026.12.28-sentinel-continuation-1.0.0`, unter den Grenzen des Executors):

- die Maschine: `qemu-m68k` mit dem Selbsttest (`ARCH=MC68000_FAMILY`) und der m68k-Werkzeugkette,
- den Browser: Firefox 162.0.2 und Firefox ESR 153.9.0, dazu das Add-on 1.2.0 im Startprofil,
- die Serverseite: Terminal-Brücke, nginx, bind9, sshd, PostgreSQL 15, snmpd, noVNC mit websockify, x11vnc und Xvfb, git.

**Was darin gelaufen ist** (Probe einer Claude-Sitzung, kein Lauf des Executors; `evidence/megast-firefox-addon/2026-12-30/REHEARSAL.json`):

| Schritt | Ergebnis |
| --- | --- |
| Abbild startet mit nur lesbarem Dateisystem, ohne Rechte, mit höchstens 256 Tasks | ja; mit laufendem Firefox 132 Tasks |
| Terminal-Brücke auf Loopback | antwortet, `external_effects` `NONE` |
| Firefox des Abbilds | startet ohne Bildschirm |
| Add-on in diesem Firefox | installiert und aktiv, Hintergrundkontext vorhanden; temporär geladen, unsigniert |
| Terminal des Add-ons | sichtbar mit Prepare und Commit; Commit gesperrt |
| Prepare ohne Netz | `HOLD`: Das Add-on beobachtet zuerst `main` auf GitHub, und die Probe hatte kein Netz. Bei der Brücke kam nichts an. |

Damit ist zum ersten Mal belegt, dass das Add-on in einem echten Firefox aktiv wird. Soweit das Repository es belegt, gab es dafür bisher nur nachgebildete Browser-Schnittstellen und die Ablehnung unter der Standardrichtlinie.

**Was der virtuelle Mega ST ersetzt und was nicht:**

- **Er ersetzt den Host** für alles, was keine Anmeldung des Owners braucht: Add-on im Browser, Terminal, Brücke, Transputer und die übrige Serverseite. Das Abbild steht jedem Lauf des Executors zur Verfügung und wartet auf keinen Wert.
- **Er ersetzt die Signatur nicht.** Das temporäre Laden ist der Entwicklungsweg von Mozilla. Für ein dauerhaft installiertes Add-on bleibt `FX1`.
- **Er ersetzt die Anmeldung nicht.** Ein Lauf ist von außen nicht erreichbar und vergeht mit seinem Ende; der Owner kann sich darin nicht anmelden, und eine Sitzung wird nicht hineingetragen. Dafür bleiben `FX3` und `FX4`.

**Nächstes Glied auf diesem Weg (`FX0`):** dieselbe Probe als Verpflichtung des Kerns, im Lauf des Executors mit Netz und gebundener Brücke, bis Prepare, Commit und unabhängige Rücklesung vorliegen. Dafür braucht der Kern einen eigenen, zugelassenen Handler; den gibt es noch nicht.

## Grenze dieser Aufstellung

Gemessen von einer Claude-Sitzung aus. Die Liste der Secrets ist von dort nicht lesbar; gelesen ist die Angabe der Jobs. Die Belege aus dem Oktober gelten für ihre Heads und werden nicht übertragen. Die Probe im virtuellen Mega ST lief in einer Sitzung, nicht im Executor, und an einem veröffentlichten Abbild, das nicht das des letzten Executor-Laufs ist. Diese Aufstellung nimmt nichts ab: kein signiertes Add-on, keine Anmeldung, kein Host.
