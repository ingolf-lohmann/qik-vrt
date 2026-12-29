<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# raumzeitterminal.de auf dem VPS

**Entscheidung des Owners, 25.12.2026, 18:21:** „Raumzeitterminal.de ist auf dem VPS zu platzieren und zu servieren.“

`vps-install.sh` richtet das auf dem Server in einem Durchgang ein und lässt sich beliebig wiederholen.

**Berichtigung, 28.12.2026:** Die folgenden Schritte beschreiben, *was* auf dem Server und im DNS geschieht, nicht *wer* es tut. Eine Claude-Sitzung hatte sie dem Owner als persönliche Handlung genannt. Das war zu weit gegangen: Dass der Sitzung der Zugang fehlte, belegt nicht, dass der Owner selbst handeln muss. Ausgeführt wird über die bestehenden Verpflichtungen: Schritt 1 ist `O2` nach dem authentifizierten Host-Zugang (`R3`, zuerst `R3.4`), Schritt 2 ist `S5` unter seinem Tor. Eine DNS-Änderung von Hand vor `R3.4` ginge am Kern vorbei; dessen Werkzeug weist sie mit `HOLD_ORIGIN_BINDING_NOT_VERIFIED` ab.

1. Auf dem VPS als root: `sh vps-install.sh`. Das Skript prüft jede Datei des Pakets gegen das Manifest `f9ce85ab…`, startet das Terminal und davor Caddy mit HTTPS.
2. Im IONOS-Konto die A-Einträge von `raumzeitterminal.de` und `www` auf die Adresse setzen, die das Skript nennt, und die AAAA-Einträge löschen. Das Zertifikat holt Caddy danach selbst.
3. `sh vps-install.sh --status` zeigt den Zustand, `--remove` nimmt beide Container wieder weg; Daten bleiben.

**Sicherheit:** Besucher können nur lesen (GET, HEAD). Kein Browser-Fernzugang, keine Datenbank, keine Docker-Schnittstelle im Netz. Beide Container laufen schreibgeschützt und ohne Sonderrechte, das Terminal als Benutzer 10001. Der Terminal-Schlüssel entsteht auf dem Server und wird nicht angezeigt. Belegte Ports führen zu einem Halt, fremde Dienste bleiben unberührt.

**Geprüft am 25.12.2026** in einem Claude-Sitzungscontainer mit echtem Docker 29 und selbst ausgestelltem Zertifikat: Erstinstallation, Wiederholung bei gleichem Journal, Neustart, Portkonflikt, Entfernen, Seitenaufbau, Ablehnung von POST. **Nicht geprüft:** der VPS selbst, das öffentliche Zertifikat und DNS. `public_production_verified=false`, bis die Domain von außen zurückgelesen ist.

**Erneut geprüft am 28.12.2026** in derselben Weise mit der heutigen Fassung: 51 Sekunden, 199 Dateien gleich, Terminal bereit, `POST`, `PUT` und `DELETE` mit 405 abgelehnt, Neustart des Terminals. Danach braucht es keine Meldung: Verpflichtung `V1` liest beide Namen öffentlich zurück.

**Adresse:** `217.160.163.62` ist eine Angabe des Owners vom 26.10.2026 (`evidence/native-runtime-acceptance/raumzeitterminal-dns-20261026.json`), nicht unabhängig bestätigt. Maßgeblich ist, was das Skript auf dem Server ausgibt.

**Neustart des Servers:** Das native Journal lässt seinen Schreiber nur für einen Systemstart zu. Dieser Schutz bleibt. Nach einem Neustart wird das bisherige Journal unverändert unter `archive/` im Datenvolumen aufbewahrt und ein neues begonnen; die Seite kommt von selbst wieder. Gefunden wurde das am 25.12.2026, als die Testumgebung selbst neu startete.

**Abgrenzung:** Das Skript selbst braucht weder die mTLS-Host-Bindung der CI noch Zugangsdaten in GitHub. Wer es auf dem Server startet, braucht einen authentifizierten Zugang dorthin; den stellt `R3` her. Aktualisiert wird durch erneutes Ausführen einer neueren Fassung. Das native Journal beginnt auf dem VPS neu; die Übernahme früherer Originaljournale bleibt eine eigene Aufgabe.
