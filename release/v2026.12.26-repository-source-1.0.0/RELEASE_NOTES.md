<!--
SPDX-License-Identifier: CC-BY-NC-ND-4.0
Copyright (c) 2026 Ingolf Lohmann.
-->

# QIK-VRT Repository Source Release 1.0.0 (26.12.2026)

Tag: `v2026.12.26-repository-source-1.0.0` · Authority: `ingolf-lohmann/qik-vrt`

Quellcode-Release des geprüften Standes von `main`. Es ist keine Inbetriebnahme:
Der öffentliche Dienst auf raumzeitterminal.de ist nicht Teil dieses Releases.

## Neu seit `v2026.07.28-authority-mirror-zenodo-equality-1.0.0`

- **Wise Web im Digital Twin (#942, #944):** `POST /api/wise-web` vergleicht vorab
  geprüfte, freigegebene Auszüge aus regulärem Internet und Dark Web mit Herkunft
  und Widerspruch. Bewertungen: `CONFLICT`, `UNCERTAIN`, `DISPUTED`, `CONCORDANT`.
  Ohne gültige Freigabe antwortet der Dienst mit `HOLD_WISE_WEB`.
- **Mega-ST-Executor (#940, #941):** Wiederherstellung fehlender Voraussetzungen über
  vorhandene Zugangsbindungen. Gespeicherte Antworten zählen nur für die aktuelle
  Frage. Besitz ohne lokale Ausführbarkeit ist ein eigener Befund.
- **Peer-Rückfragen repariert:** Im produktiven Mega-ST-Image endeten alle Rückfragen an
  andere Knoten als `HANDLER_FAULT`, weil dort kein `gh` vorhanden ist. Sie nutzen jetzt den
  übergebenen Leser. Ein Lesefehler gilt nicht mehr als fehlende Antwort.
- **Operative Projektion:** `python3 -B tools/qikvrt_megast_executor.py project` zeigt lesend den
  Zustand und den nächsten zulässigen Schritt des Executors
  (`docs/QIKVRT_OPERATIVE_SITE_V1.md`). Eine Oberfläche dazu gibt es noch nicht.
- **Integration:** serialisierte Integrationsschlange und Merge nach der stehenden
  Regel des Owners, gebunden an den exakten Head und mit Rücklesung des Trees.
- **VPS-Installation (#938):** ein getestetes Skript für den Betrieb auf eigenem Host.

Die vollständige Historie steht im Git-Verlauf zwischen beiden Tags.

## Freigabekriterien

Grundlage ist `GOVERNANCE.md`, Änderungsweg Punkt 4 und 5.

| Kriterium | Nachweis |
|---|---|
| Geprüfter, autorisierter Stand auf `main` | PR dieses Releases, Merge nach stehender Owner-Regel |
| Commit und Tag | Tag zeigt auf den Merge-Commit; `RELEASE_EVIDENCE.json` am GitHub-Release |
| Vollständige Tests | `QIKVRT CI` / `test` am exakten Head des Release-PR |
| Integrität | `python3 -B tools/qikvrt_integrity.py verify` am getaggten Commit |
| Bekannte Grenzen | nächster Abschnitt |
| Lizenzen | letzter Abschnitt |

## Bekannte Grenzen

- **Kein Betriebsnachweis:** raumzeitterminal.de lieferte zuletzt HTTP 525
  (Owner-Bericht vom 26.12.2026). `tools/qikvrt_commissioning_readiness.py` meldet
  `live_commissioning_ready = False`: SSO, Client- und Owner-Bindung,
  Host-Geheimnisspeicher und IONOS-Föderation fehlen.
- **CI auf `main`:** Der Schritt mit Zugang zum Linux-Host scheitert, weil die geschützte
  Host-Bindung nicht hinterlegt ist. Das ist kein bestandener Hosttest.
- **Wise Web:** nur mit synthetischen Daten geprüft. Kein automatischer Abruf aus
  Internet oder Dark Web; reale freigegebene Quellen und Widerruf im Betrieb stehen aus.
- **Operative Site:** Vorgabe und Leseschnittstelle liegen vor, Oberfläche und
  End-to-End-Abnahme fehlen.
- **Peer-Antworten:** Produktiver Peer-Readback und Delegation des Mega-ST-Executors sind
  nicht nachgewiesen.
- **Gefencter Repository-Schreibweg:** Das Main-Ruleset lehnt seit dem 24.12.2026 die
  Schreibanforderungen des Repository-eigenen Kandidatenschreibers ab (Befund aus #947).
  Er hält dann an, statt zu schreiben. Die Korrektur ist hier nicht enthalten.
- **Review:** Technische Prüfung durch Claude, Codex und Repository-Tore. Eine unabhängige
  menschliche Prüfung liegt nicht vor.
- **Mirror:** Gleichheit von Authority und Mirror wird für diesen Stand nicht behauptet.
- **Archiv:** Keine Zenodo-Veröffentlichung, keine neue DOI. Die DOI in `CITATION.cff`
  bezeichnet weiterhin das Release vom 22.07.2026.

Dieses Release behauptet weder `PASS`, `FINAL_PASS` noch `EFFECT_ACK_DONE`.
#942 und die Betriebsverpflichtungen bleiben offen.

## Prüfen

```sh
git clone --branch v2026.12.26-repository-source-1.0.0 https://github.com/ingolf-lohmann/qik-vrt
cd qik-vrt
python3 -B tools/qikvrt_integrity.py verify
```

## Lizenzen

Gemischte Lizenzen, maßgeblich ist `LICENSE.md` und der Hinweis je Datei. Eigener
Quellcode: PolyForm Noncommercial 1.0.0. Übrige Inhalte: in der Regel
CC BY-NC-ND 4.0. Kommerzielle Nutzung braucht eine gesonderte schriftliche Lizenz.
