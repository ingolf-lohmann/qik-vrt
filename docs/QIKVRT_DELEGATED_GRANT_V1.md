# Einmalige Freigabe beim Anbieter statt Token von Hand (V1)

**Anlass:** Am 29.12.2026 scheiterte die Zenodo-Veröffentlichung der EAP/EMP-Spezifikation, nachdem die Freigabe verbraucht war (Lauf 52433655059, `ZENODO_API_HTTP_400`). Der Owner hat entschieden: Der Zugang soll über Single Sign-On entstehen, nicht durch einen von Hand übertragenen Token, und kein Agent soll ihn anfassen.

## Was vorhanden war

`src/qikvrt_personal_auth.py` belegt, wer sich anmeldet (OIDC, nur `openid offline_access`). Es vergibt bewusst keine Rechte an fremden Diensten. Geschützter Speicher des Betriebssystems, private Konfiguration außerhalb des Repositorys, Loopback-Rückruf und Journal vor jedem Austausch sind dort gelöst.

## Was dazukommt

`src/qikvrt_delegated_grant.py` ist das Gegenstück für die Freigabe eines eng benannten Rechts. Es benutzt den vorhandenen Speicher, den vorhandenen Dateileser und den vorhandenen Transport. Erstes Profil: `zenodo_oauth2_v1` mit genau `deposit:write` und `deposit:actions`. Endpunkte und Rechte stehen im Code und sind nicht konfigurierbar.

Ablauf auf dem Host des Owners (Terminal `src/qikvrt_effect_ack_http_terminal.py`, Stand 29.12.2026):

1. Der Owner registriert bei Zenodo einmal eine Anwendung mit der Rückrufadresse `http://127.0.0.1:<Port>/personal/grant/zenodo/callback` und legt die private Konfiguration außerhalb des Repositorys ab (`provider_profile`, `client_id`, `redirect_uri`; Dateirechte 0600).
2. `… --personal-state-dir <Verzeichnis> --zenodo-grant-config <Datei> --zenodo-grant-store-client-secret`: Er gibt das Geheimnis der Anwendung an der Eingabeaufforderung ein; es geht direkt in den geschützten Speicher.
3. Das Terminal läuft mit `--personal-auth-config` und `--zenodo-grant-config`. Der angemeldete Owner löst `POST /personal/grant/zenodo/start` aus, öffnet die zurückgegebene Adresse und stimmt bei Zenodo zu.
4. Zenodo leitet auf `GET /personal/grant/zenodo/callback` zurück. Das Terminal löst den Code genau einmal ein und legt den Token in den geschützten Speicher. Die Antwort nennt nur den Zustand.
5. `… zenodo-grant-exec --personal-state-dir <Verzeichnis> --zenodo-grant-config <Datei> -- <Kommando>` führt ein Kommando des Hosts mit dem Token in dessen Umgebung aus (`ZENODO_ACCESS_TOKEN`). So nutzt ein Publisher auf dem Host die Freigabe, ohne dass eine Kognition den Token liest.

`GET /personal/grant/zenodo/status` und `POST /personal/grant/zenodo/forget` sind dem angemeldeten Owner vorbehalten. Ohne `--zenodo-grant-config` gibt es keine dieser Routen.

## Veröffentlichung vom Host

`.github/workflows/qikvrt_publication_host.yml` führt denselben Publisher wie `qikvrt_publication_router.yml` aus, nur kommt der Zenodo-Zugang aus der Freigabe auf dem Host statt aus einem Secret des Repositorys. Die Vorprüfungen laufen auf einem Runner von GitHub ohne Zugang; die Veröffentlichung läuft auf einem Runner des Hosts mit dem Label `qikvrt-zenodo-host` und ruft Schritt 5 auf. Auslösen kann ihn nur der Owner, nur von `main`.

Auf dem Host setzt der Owner für den Runner `QIKVRT_PERSONAL_STATE_DIR` und `QIKVRT_ZENODO_GRANT_CONFIG` (und `QIKVRT_TERMINAL_PORT`, falls nicht 8771). Der Runner muss in der Sitzung des Nutzers laufen, dessen Secret Service die Freigabe hält.

**Risiko, bevor ein Runner registriert wird:** Dieses Repository ist öffentlich. Ein selbst betriebener Runner führt jeden Workflow aus, der sein Label anfordert. Heute fordert es nur dieser eine Workflow an, und er startet nur von Hand. Der Runner sollte in GitHub auf diesen Workflow beschränkt und das Environment `zenodo-production` mit einer Pflichtfreigabe versehen werden. Ohne registrierten Runner startet der Veröffentlichungsschritt nie.

## Was nicht belegt ist

- Zenodos Endpunkte und Tokenverhalten sind von der Claude-Sitzung aus nicht live beobachtet; `status()` meldet `ENDPOINTS_NOT_OBSERVED_LIVE`. Die Tests laufen gegen Attrappen.
- In der Claude-Sitzung gibt es keinen Secret Service: Das Terminal endet dort mit `OS_SECRET_SERVICE_UNAVAILABLE_NO_FALLBACK`. Der Ablauf ist auf keinem Host ausgeführt.
- Der Workflow für die Veröffentlichung vom Host ist vorhanden, aber nie gelaufen: Es ist kein Runner des Hosts registriert.
- Ein Widerruf bei Zenodo bleibt eine Handlung des Owners.

`EFFECT_ACK_DONE = false`
