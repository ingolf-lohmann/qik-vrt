# QIK-VRT Virtueller VPS — Inbetriebnahme-Status (Generalprobe in der Generalprobe)

Owner: Ingolf Lohmann · etabliert 2026-12-22

> Die offenen Schritte werden backlog-getrieben weitergeführt: siehe
> `docs/QIKVRT_AUTONOMY_LOOP.md` und `make backlog-next`.

## Zweck

Der virtuelle VPS (`deploy/universal-terminal/`) ist die Generalprobe des realen
IONOS-VPS: dieselbe Software, dasselbe Mesh, dieselben SSO-Vorbedingungen. Dieses
Dokument und der read-only Probe `tools/qikvrt_commissioning_readiness.py`
machen den Inbetriebnahme-Zustand zu einem einzigen, auditierbaren Befehl.

```
python3 -B tools/qikvrt_commissioning_readiness.py          # lesbare Tabelle
python3 -B tools/qikvrt_commissioning_readiness.py --json    # maschinenlesbar
```

Der Probe ist **strikt read-only**: Er authentifiziert nichts, kontaktiert
keinen Identity-Provider, liest/schreibt/injiziert kein Secret und startet keinen
Dienst. `READY` heißt, dass eine Vorbedingung hier erfüllt ist — niemals, dass
Live-SSO oder ein Produktionsdeploy stattgefunden hätte.

## Geprüfte Vorbedingungen

- `linux_secret_service` — vertrauenswürdiges `secret-tool` (libsecret); der
  Adapter in `src/qikvrt_personal_auth.py` fällt ohne ihn fail-closed
  (`OS_SECRET_SERVICE_UNAVAILABLE_NO_FALLBACK`), ohne Klartext-/Datei-Fallback.
- `dbus_session` — erreichbarer Secret Service über D-Bus.
- `oidc_signature_runtime` — gepinnte `cryptography`-Laufzeit für die echte
  id_token-Signaturprüfung.
- `sso_enforced`, `sso_effect_ack`, `oidc_client_bound`, `owner_subject_bound`,
  `live_session`, `ionos_federation` — Statusflags und Identitätsbindungen aus
  `policy/QIKVRT_DIGITAL_TWIN_SSO_AUTHORITY_V1.json`.
- `digital_twin_rest_guard` — nicht-localhost-Bind nur mit validiertem SSO,
  sonst `HOLD_SSO_SESSION_NOT_ESTABLISHED`; anonymer Fragezugriff bleibt lokal.
- `container_runtime`, `edge_public_contract` — Container-Runtime und
  weltzugewandte TLS-Front (Caddy, Profil `public-tls`, `raumzeitterminal.de`).

## Virtueller Rehearsal-Stand (Workspace, 2026-12-22)

Verifiziert lauffähig: OIDC-Logik (`test_qikvrt_personal_auth` 49/49 aktiv,
4 Live-RSA-Tests übersprungen), SSO-Gate und Authority-Contract grün; der
Secret-Store-Adapter fällt nachweislich fail-closed.

Offen (Umgebung bzw. Repo-Policy, kein Defekt): `secret-tool`/D-Bus fehlen
headless; `cryptography` 50.0.1 statt gepinnter 50.0.2; Base-Image-Egress des
Containerstacks gesperrt; und die Policy selbst markiert
`digital_twin_rest_sso_enforced=false`, `effect_ack_done=false`,
`registered_client_id=NOT_BOUND`, `active_authenticated_session=NOT_VERIFIED`,
`external_ionos_sso_federation=NOT_VERIFIED`.

## Grenze (Owner-Schritt)

Das Binden eines registrierten OIDC-Client + Owner-Subject, die validierte
Live-SSO-Session, die IONOS-Föderation und der Produktionsdeploy erfolgen in der
credentialierten Umgebung des Owners. Der Assistent meldet sich nicht mit echten
gespeicherten Tokens/SSO als der Owner an und gibt keinen Test-Token als
produktiv aus (von der SSO-Policy ausdrücklich verboten).
