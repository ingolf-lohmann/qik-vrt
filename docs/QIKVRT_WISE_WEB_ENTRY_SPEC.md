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
