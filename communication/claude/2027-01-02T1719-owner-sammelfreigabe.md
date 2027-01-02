# Owner, 2. Januar 2027, 17:19 MEZ: Sammelfreigabe zur Veröffentlichung

Quelle: Nachricht des Owners Ingolf Lohmann im Claude-Chat (mobile App), 02.01.2027, 17:19 MEZ (16:19 UTC). Festgehalten von der Claude-Sitzung, die sie empfangen hat. Einstufung: OWNER_ASSERTED, Freigabe.

## Wortlaut

„Also ich erteile hiermit die Sammelfreigabe zur Veröffentlichung auf allen zur Verfügung stehenden Kanälen. Prinzipalfreigabe erteilt. Product Owner Ingolf Lohmann.“

Unmittelbar davor hatte die Sitzung gefragt, ob sie seine ausdrückliche Freigabe als Owner-Review an den Pull Requests #1124 und #1128 eintragen soll. Die Nachricht nennt diese Frage nicht.

## Wie die Sitzung die Freigabe angewendet hat

| Gegenstand | Angewendet | Grund |
|---|---|---|
| Essay „Wir sind alle Sternenkinder“ 1.2.0 | ja: Autorisierung `wir-sind-alle-sternenkinder-20261229-03`, Veröffentlichungsauftrag vom Publisher angenommen (`load_manifest`) | exakter Kandidat am selben Tag um 14:09 MEZ zurückgegeben; Freigabe danach; kein Zenodo-Record vorhanden |
| Essay „Der Geist und die Lichtgeschwindigkeit“ 1.2.0 | ja: Autorisierung `der-geist-und-die-lichtgeschwindigkeit-20270101-01`, Auftrag angenommen | wie oben |
| Monolith-Essay, EAP/EMP-Spezifikation, Planck, Raumzeit-Original | unverändert: tragen bereits eine eigene Freigabe | — |
| Fünf ältere Pakete mit Rückgabe und Beweis, ohne Freigabe | nein | Zu diesen Werken gibt es bereits Zenodo-Records (44 im Publikationsindex); eine zweite Veröffentlichung wäre nicht rückholbar und ist vorher je Paket zu klären |
| Einreichung beim IETF Datatracker | nein | öffentlich und nicht rückholbar; welche Entwürfe, und das Effect Management Protocol als -00 mit oder ohne Risikomanagement, ist nicht entschieden; dem Owner einmal mit der Liste vorgelegt |
| Owner-Review an #1124 und #1128 | nein | die Nachricht spricht von Veröffentlichung, nicht von diesem Eintrag |

Grenze: Die Freigabe ist im Wortlaut allgemein. `policy/zenodo-machine-proof-policy-v2.json` sagt `general_owner_authorization_is_not_candidate_return`. Die Rückgabe ist hier belegt und ging voraus; ob eine Sammelfreigabe für einen zurückgegebenen Kandidaten genügt, steht in `OWNER_DECISION_PROVENANCE.json` beider Pakete als Frage an die unabhängige Prüfung.

Veröffentlicht ist nichts: Die Kandidaten liegen in Pull Request #1124 und nicht auf main, und Zenodo lehnt den hinterlegten Zugang ab (HTTP 403, zuletzt Lauf 53180156766).
