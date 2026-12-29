# Einmalige Freigabe beim Anbieter statt Token von Hand (V1)

**Anlass:** Am 29.12.2026 scheiterte die Zenodo-Veröffentlichung der EAP/EMP-Spezifikation, nachdem die Freigabe verbraucht war (Lauf 52433655059, `ZENODO_API_HTTP_400`). Der Owner hat entschieden: Der Zugang soll über Single Sign-On entstehen, nicht durch einen von Hand übertragenen Token, und kein Agent soll ihn anfassen.

## Was vorhanden war

`src/qikvrt_personal_auth.py` belegt, wer sich anmeldet (OIDC, nur `openid offline_access`). Es vergibt bewusst keine Rechte an fremden Diensten. Geschützter Speicher des Betriebssystems, private Konfiguration außerhalb des Repositorys, Loopback-Rückruf und Journal vor jedem Austausch sind dort gelöst.

## Was dazukommt

`src/qikvrt_delegated_grant.py` ist das Gegenstück für die Freigabe eines eng benannten Rechts. Es benutzt den vorhandenen Speicher, den vorhandenen Dateileser und den vorhandenen Transport. Erstes Profil: `zenodo_oauth2_v1` mit genau `deposit:write` und `deposit:actions`. Endpunkte und Rechte stehen im Code und sind nicht konfigurierbar.

Ablauf auf dem Host des Owners:

1. Der Owner registriert bei Zenodo einmal eine Anwendung mit der Rückrufadresse `http://127.0.0.1:<Port>/delegated/zenodo/callback`.
2. Er gibt das Geheimnis der Anwendung am Host ein (Eingabestrom, nie als Argument); es geht direkt in den geschützten Speicher.
3. Er öffnet die Adresse aus `begin()` und stimmt bei Zenodo zu.
4. `complete()` löst den Code genau einmal ein und legt den Token in den geschützten Speicher. Zurück kommt nur ein Status ohne Geheimnis.

## Was nicht belegt ist

- Zenodos Endpunkte und Tokenverhalten sind von der Claude-Sitzung aus nicht live beobachtet; `status()` meldet `ENDPOINTS_NOT_OBSERVED_LIVE`. Die Tests laufen gegen Attrappen.
- Der Rückruf ist noch nicht in den Listener des Terminals eingehängt.
- Der Publisher läuft in GitHub Actions und liest das Environment-Secret. Er erreicht den Speicher des Hosts nicht. Dafür muss er auf dem Host laufen; das ist nicht gebaut.
- Ein Widerruf bei Zenodo bleibt eine Handlung des Owners.

`EFFECT_ACK_DONE = false`
