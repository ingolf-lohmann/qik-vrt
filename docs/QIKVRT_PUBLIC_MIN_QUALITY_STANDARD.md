# Mindestqualitätsanspruch für raumzeitterminal.de

Owner: Ingolf Lohmann · etabliert 2026-12-22 ·
Test: `tests/test_public_min_quality.py`

Dieser Anspruch gilt für **alles**, was unter `raumzeitterminal.de` veröffentlicht
wird (die ausgelieferten HTML-Seiten im Web-Root `docs/`; akademische PDFs und
Quellen unter `docs/publications/` sind davon ausgenommen).

## Minimum für jede veröffentlichte Seite

1. Ein einleitendes `<!doctype html>` (ein vorangestellter SPDX-/Lizenzkommentar
   ist zulässig).
2. Eine `<meta charset>`-Deklaration.
3. Ein gültiges, nicht leeres `<html lang="…">`.
4. Ein nicht leerer `<title>`.

## Presserechtliche Pflichtangaben (jede Seite)

Da unter der Domain Pressearbeit stattfindet, trägt **jede** ausgelieferte Seite
im Footer: den Verantwortlichen i.S.d. Presserechts (ViSdP: Ingolf Lohmann),
einen unmittelbar erreichbaren **Impressum**-Link (`/impressum/`) und den
Lizenzhinweis **CC BY-NC-ND 4.0** für Inhalte, die nicht Quellcode sind. Details
und redaktionelle Sorgfaltspflichten: `docs/QIKVRT_PRESSERECHT_COMPLIANCE.md`.

## Zusätzlich für die Startseite (`docs/index.html`)

5. Ein **mehrsprachiger Einstieg**, der die Oberflächensprachen sichtbar macht
   (14 Sprachkataloge; Default Englisch, Arabisch RTL).
6. Der **Wikipedia-Panpsychismus-Einstieg als Metaphysik-Haken** (de/en) nebst
   Stanford Encyclopedia und ausgewiesener **Evidenzgrenze** („kein
   Wahrheitsanspruch"), mit anschlussfähiger Weiterführung in die QIK-VRT-Arbeiten.

## Durchsetzung

`tests/test_public_min_quality.py` (Teil von `make test`) prüft die Punkte 1–4
für jede ausgelieferte Seite und 5–6 für die Startseite. Die inhaltliche
Festlegung des Einstiegs steht in `docs/QIKVRT_WISE_WEB_ENTRY_SPEC.md` und
`deploy/universal-terminal/wise_web_entry_surfaces.json`.

## Hinweis zur Mehrsprachigkeit der Inhalte

Der mehrsprachige **Einstieg** ist Pflicht. Vollständige Übersetzungen ganzer
Beiträge werden nur dort zugesichert, wo sie tatsächlich vorliegen (z. B. der
Nobelpreis-Kommentar in sechs Sprachen); maschinelle Übersetzungen in schlechter
Qualität werden nicht als erfüllter Anspruch ausgegeben.
