# QIK-VRT Wise Web — Einstiegs-Spezifikation (was der VPS an die Welt liefert)

Owner: Ingolf Lohmann · etabliert 2026-12-22 ·
maschinenlesbar: `deploy/universal-terminal/wise_web_entry_surfaces.json` ·
Test: `tests/test_wise_web_entry_spec.py`

Diese Spezifikation hält fest, was der virtuelle VPS — stellvertretend für den
realen IONOS-VPS — über den Universal-Terminal-Firefox-Gateway („Wise Web /
weises Netz") an die Welt ausliefert, und schließt damit die Lücke zwischen der
bisher einsprachigen öffentlichen Ausgabe und der eigentlichen Absicht.

## 1. Mehrsprachigkeit

Der Gateway ist mehrsprachig über `browser.i18n` mit **14 Locale-Katalogen**
(`runtime/self-host/original-firefox/_locales`): ar, de, en, es, fr, hi, id, it,
ja, ko, pt-BR, ru, tr, zh-CN. Default ist Englisch; Arabisch ist
rechts-nach-links; nicht unterstützte Sprachen fallen auf Englisch zurück. Der
Test bindet diese Menge exakt an die vorhandenen Kataloge, damit Spezifikation
und Implementierung nicht auseinanderlaufen.

## 2. Externe Lieferflächen

Erste explizite Produktionsflächen des `authenticated_delivery.js`-Adapters sind
**Wikipedia/Wikimedia und arXiv**. Der Zugriff ist repository-gebunden mit
Prepare/Commit und fail-closed Readback; weder HTTP-Erfolg noch ein Klick allein
ist `EFFECT_ACK_DONE`. Weitere Hosts nur über optionale Firefox-Berechtigung
plus repository-gebundene Lieferanforderung.

## 3. Metaphysischer Einstieg: Panpsychismus über Wikipedia (Haken)

Der philosophische Einstieg erfolgt über den Wikipedia-Artikel zum
**Panpsychismus** als Haken in die Metaphysik:

- de: https://de.wikipedia.org/wiki/Panpsychismus
- en: https://en.wikipedia.org/wiki/Panpsychism
- Stanford Encyclopedia: https://plato.stanford.edu/entries/panpsychism/

**Evidenzgrenze:** Einstieg und Haken, kein Wahrheitsanspruch. Panpsychismus
bleibt Metaphysik und Philosophie des Geistes, nicht bewiesener Bestand der
Physik. Es gilt `Panpsychismus ≠ Kosmopsychismus ≠ Theismus ≠ physikalischer
Nachweis`.

## 4. Anschlussfähige Weiterführung

Vom Einstieg aus wird anschlussfähig auf das verwiesen, was später hinzukam:
die „Spirale des entscheidenden Unterschieds" (Ausstieg beim Panpsychismus), die
panpsychistische Lesart im kanonischen Speicher (empirisch offen), die
Physik-Publikation „Superdeterminismus virtuell vs. physisch" und das Ressort
Physik der Redaktion. Die konkreten Ziele sind in der JSON gelistet und per Test
auf Existenz geprüft.

## 5. Lücke und Schluss

Bisher war die öffentliche Startseite (`docs/index.html`, `raumzeitterminal.de`)
einsprachig Deutsch und ohne diesen Einstieg. Diese Spezifikation samt
maschinenlesbarer Bindung und Test schließt die Lücke auf der Ebene der
verbindlichen Festlegung; die Preview des virtuellen VPS stellt den Einstieg nun
dar. Die Übernahme in die reale Startseiten-Auslieferung bleibt ein folgender,
owner-bestätigter Schritt.

## 6. Digital Twin und Wise Web im Fragezugang

Der Digital Twin soll aus Daten des regulären Internets und des Dark Webs ein
Wise Web erzeugen (Ingolf Lohmann). Im ersten ausführbaren Schritt verknüpft er
bereits geprüfte, redigierte Auszüge zu Aussagen mit nachvollziehbarer Herkunft.
Die Auswertung erfasst von der Redaktion zugeordnete Positionen. Sie trifft
keine automatische Entscheidung über Wahrheit oder unabhängige Urheberschaft.

* Der private Aufruf `Store.wise_web_projection` in
  `src/qikvrt_digital_twin_rest.py` verlangt den bestehenden zugelassenen
  Broker, dessen aktuellen Cursor und erneutes Lesen der gespeicherten Bytes.
  Keine zusätzliche Schreiboperation und keine öffentliche Twin-Steuerung.
* Pro Aussage müssen beide Kanäle beitragen. Gleiche Herkunftskennungen oder
  identische Auszüge zählen innerhalb einer Aussage nur einmal und sperren
  bei Duplikaten die gesamte Vorlage. Widerspruch bleibt sichtbar, auch bei
  einer Mehrheit. Unsicherheit wird ausgewiesen. Übereinstimmung ist kein Beweis.
* Die Bewertung einer Aussage lautet `CONFLICT` bei stützenden und widersprechenden
  Quellen, sonst `UNCERTAIN` bei mindestens einer offenen Position, `DISPUTED`,
  wenn alle Quellen widersprechen, und nur `CONCORDANT`, wenn alle stützen.
* Unter `/fragen/` führt die Option „Wise Web“ zu `POST /api/wise-web` mit
  genau `{"question":"…"}`. Dieselbe Schnittstelle dient maschinellen Clients.
  Die gewöhnliche Repository-Frage bleibt getrennt. Bei fehlender Zulassung
  gibt es keinen Modellaufruf und keine Ersatzantwort im Wise-Web-Modus.

### Übergabe zwischen privatem und öffentlichem Dienst

Das Datenformat ist in `runtime/public_qa/wise_web.py` festgelegt.
`sample_release` in `tests/test_public_qa_server.py` zeigt ausschließlich
synthetische Eingaben. Zeiten sind ganzzahlige Unix-Sekunden. Die maximale
Freigabedauer von einer Stunde und die Begrenzung auf 64 Aussagen mit je
2 bis 16 Auszügen sind konservative Grenzen dieser Version.

1. Die bestehende geschützte Betriebsumgebung ordnet jede redigierte Quelle
   einer opaken Herkunftskennung und einer Position zu. Sie hält die Zuordnung
   zu Original, Fundstelle und Prüfnachweis privat vor. Ein unabhängiger Prüfer
   kontrolliert Herkunft, Rechte, Lizenz, Datenschutz, Sicherheit und Freigabe
   der öffentlichen Felder. Er bindet sein Ergebnis an SHA-256 der exakten
   kanonischen Eingabe einschließlich aller Auszüge und des Twin-Bezugs.
   Der Pin darf niemals vom Datenlieferanten oder aus der Frage stammen.
2. Das Feld `subject` enthält repository, head und tree aus dem Broker-Binding,
   version und state_sha256 aus dem Twin sowie receipt_sha256 aus
   `repository_receipt.api_result_sha256`. Der zugelassene Prozess ruft
   `store.wise_web_projection(raw, approved_sha256=review_pin)` auf.
   Die kanonische Kodierung ist `wise_web.encode`. Nur die zurückgegebenen
   Bytes kommen als `projection.json` in die Auslieferung.
3. Der öffentliche Dienst erhält ein schreibgeschützt eingehängtes Verzeichnis
   `QIKVRT_WISE_WEB_DIR` außerhalb des Build-Kontexts. Die geschützte
   Konfiguration setzt `QIKVRT_SOURCE_COMMIT`, `QIKVRT_SOURCE_TREE` und den
   separat freigegebenen SHA-256 der Ausgabe in `QIKVRT_WISE_WEB_SHA256`.
   Die bestehende Betriebsumgebung muss `current.json` unabhängig aus dem
   aktuell zugelassenen Stand als `wise_web.encode(subject)` bereitstellen,
   vor Wechsel oder Widerruf entziehen und erst nach erneuter Prüfung ersetzen.
   Fehlt diese Kopplung, bleibt die Bereitstellung gesperrt. Kein privater
   Korpus, Twin-Zugang oder Prüfcredential gehört in den öffentlichen Container.

Das Verfahren vertraut der geschützten Bereitstellung dieser Pins. Es erkennt
keine gemeinsam veralteten Betriebsdateien vor dem Ablauf, falls der Betreiber
den Widerruf nicht übermittelt. Ein einzelner Hold unterdrückt die gesamte
Ausgabe. Auch ein gültiger Vergleich belegt weder Live-Recherche noch
Mirror-Übernahme, wissenschaftliche Bestätigung oder EAP/EMP-Abnahme.
