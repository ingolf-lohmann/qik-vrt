#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Werkstattstand vom 29.12.2026: erwartet die Arbeitsordner site/, hsite/ und fonts/ neben sich (siehe README.md).
"""Builds the listening version (Hörfassung) from site/index.html: text for reading aloud."""
import re
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).parent
soup = BeautifulSoup((ROOT / "site/index.html").read_text(encoding="utf-8"), "html.parser")
for s in soup(["style", "script"]):
    s.decompose()

GRAFIK = {
    1: "Die erste Grafik zeigt, woraus ein Mensch besteht und woher es stammt. Gemessen an der Masse eines siebzig Kilogramm schweren Menschen sind es 61 Prozent Sauerstoff, 23 Prozent Kohlenstoff, 10 Prozent Wasserstoff, 2,6 Prozent Stickstoff, 1,4 Prozent Calcium, 1,1 Prozent Phosphor und sechs Tausendstel Prozent Eisen. Nur der Wasserstoff stammt aus den ersten Minuten nach dem Urknall. Sauerstoff und Phosphor entstanden in massereichen Sternen, Kohlenstoff und Stickstoff in sterbenden Sternen, Calcium und Eisen in Supernovae. Rund 90 Prozent unserer Masse wurden also in Sternen erzeugt. Zählt man dagegen die Atome, ist es umgekehrt: Gut 60 Prozent sind Wasserstoff.",
    2: "Die zweite Grafik rechnet die 13,8 Milliarden Jahre des Universums auf ein einziges Kalenderjahr um. Eine Sekunde dauert dann rund 440 Jahre. Am ersten Januar um null Uhr steht der Urknall. Anfang Januar leuchten die ersten Sterne. Dann geschieht lange nichts, was uns betrifft. Erst Anfang September entstehen Sonne und Erde. Ende September finden sich die frühesten gesicherten Spuren von Leben. Der Homo sapiens erscheint am 31. Dezember um 23 Uhr 49, elf Minuten vor Mitternacht. Die Schrift folgt elf Sekunden vor Mitternacht. Und alles, wovon dieser Essay ab hier erzählt, Turing, Kubrick, Scott, das Internet und die künstliche Intelligenz, geschieht in den letzten zwei Zehntelsekunden des Jahres.",
    3: "Die dritte Grafik stellt in einer Zeitleiste von 1950 bis 2026 das Kino neben die Wirklichkeit. In der Wirklichkeit: 1950 stellt Alan Turing sein Imitationsspiel vor. 1956 wird künstliche Intelligenz ein Forschungsfeld. 1957 erscheint die Theorie, nach der die Elemente in Sternen entstehen. Im Dezember 1968 fotografiert Apollo 8 den Erdaufgang, 1969 folgen die Mondlandung und das ARPANET, der Vorläufer des Internets. 1990 nimmt Voyager 1 das Bild auf, das als Pale Blue Dot bekannt wurde, 1991 wird das World Wide Web öffentlich. 1997 schlägt der Schachcomputer Deep Blue den Weltmeister Kasparow. 2017 erscheint die Transformer-Architektur, auf der heutige Sprachmodelle beruhen, und 2022 ChatGPT. Auf der Leinwand: 1968 Zweitausendeins, Odyssee im Weltraum, 1979 Alien, 1982 Blade Runner, 2012 Prometheus und 2017 Alien: Covenant. Turing stellte seine Frage also achtzehn Jahre vor Kubricks Film, und zwischen Blade Runner und den heutigen Sprachmodellen liegen vier Jahrzehnte.",
    4: "Die vierte Grafik zeigt diese Kette als sieben Stufen, von oben nach unten. Elemente aus Sternen ermöglichen eine Erde mit Wasser und Atmosphäre. Die Erde ermöglicht Leben. Leben ermöglicht Kognition. Kognition ermöglicht Werkzeuge, Wissenschaft und Technik. Daraus entstehen Computer und Internet, und daraus die künstliche Kognition. Jede Stufe ist eine notwendige Voraussetzung der nächsten: Ohne die obere gäbe es die untere nicht. Ein Ziel folgt daraus nicht. Zwei Pfeile laufen zurück: Die Technik wirkt auf die Kognition zurück, und die künstliche Kognition ebenfalls. Das ist die Rückwirkung, die Kubricks Schnitt vom Knochen zum Raumschiff meint: Was die Kognition hervorbringt, verändert die Kognition.",
    5: "Die fünfte Grafik stellt zwei Versuchsanordnungen gegenüber. 1950, bei Turing: Ein Prüfer sitzt vor einer Trennwand. Dahinter befinden sich ein Mensch und eine Maschine. Der Prüfer stellt Fragen und soll am Gespräch erkennen, wer von beiden die Maschine ist. 2026 fehlt die Wand. Menschen und Maschinen arbeiten im selben Kommunikationsraum und sind vielfach miteinander verbunden. Geprüft wird jetzt das Urteilsvermögen aller Beteiligten. Die erste Hälfte ist Turings Versuch, die zweite ist die These dieses Essays.",
    6: "Die sechste Grafik zeigt das Prinzip in einem Bild. Oben wechseln die Beteiligten: Ein Mensch beginnt eine Aufgabe und übergibt sie. Eine Maschine übernimmt und fällt aus. Ein Nachfolger setzt fort. Darunter läuft ein durchgehender Balken: Die Verpflichtung bleibt bestehen. Sie steht in einem gemeinsamen, prüfbaren Protokoll mit drei Schritten: zugelassen, ausgeführt, Wirkung nachgeprüft. Erst nach dem dritten Schritt gilt die Aufgabe als erledigt. Die Instanz darf ausfallen, die Verpflichtung nicht.",
    7: "Die siebte Grafik zeigt diesen Rundlauf mit seinen zwölf Stationen. Die erste Hälfte heißt Vorstellen: Wirklichkeit, Unterschied, Information, Relation, Kausalordnung, Modell. Die zweite Hälfte heißt Prüfen: Formalisierung, Beweis, Vorhersage, Messung, Wirklichkeitsabgleich und schließlich ein neuer Unterschied, der zurück zur Wirklichkeit führt. Die erste Hälfte entwirft ein Modell. Die zweite setzt es der Wirklichkeit aus, und was dabei nicht passt, ist der nächste Unterschied. Fantasie endet beim Modell. Vorstellungskraft geht auch die zweite Hälfte.",
}

BILD_INTRO = {
    "earthrise.jpg": "Das Titelbild: ",
    "pale-blue-dot.jpg": "Dazu ein Foto: ",
    "pillars.jpg": "Zwei Fotos zeigen Anfang und Ende eines Sternenlebens. Das erste: ",
    "crab.jpg": "Das zweite: ",
    "blue-marble.jpg": "Dazu ein Foto: ",
}

YEARS = {"1968": "Neunzehnhundertachtundsechzig", "1979": "Neunzehnhundertneunundsiebzig",
         "1982": "Neunzehnhundertzweiundachtzig", "2026": "Zweitausendsechsundzwanzig"}

SCHLUSS = """## Was belegt ist und was Deutung ist

Dieser Essay trennt vier Arten von Aussagen.

Gemessen und belegt sind das Alter von Universum und Erde, die Entstehung der Elemente in Urknall und Sternen, die Zusammensetzung des Körpers und die Daten der Filme und Ereignisse.

Rekonstruiert ist die Kette der Voraussetzungen von den Sternen bis zur künstlichen Kognition. Sie benennt notwendige Bedingungen und behauptet kein Ziel.

Deutung des Autors sind die Lesart der Filme und des Monolithen, die Menschheit im Turing-Test, die Unterscheidung von Vorstellungskraft und Fantasie und das Architekturprinzip der überprüfbaren Anschlussfähigkeit.

Forschungsbehauptung des Autors sind die virtuelle Raumzeit in QIK-VRT, ihre Übertragbarkeit auf die Raumzeit unseres Universums und die Weltformel des Bewusstseins. Die Arbeiten dazu sind öffentlich archiviert. Sie sind nicht begutachtet und nicht unabhängig bestätigt.

Offen ist, ob künstliche Systeme subjektives Bewusstsein besitzen können, und was daraus folgte.

## Die wichtigsten Begriffe

Anschlussfähigkeit ist die Eigenschaft eines Ergebnisses, dass andere es ohne seinen Urheber aufgreifen, prüfen und fortsetzen können.

EFFECT_ACK, auf Deutsch Wirkungsbestätigung, ist das Protokoll in QIK-VRT, nach dem eine Aufgabe erst als erledigt gilt, wenn ihre Wirkung unabhängig nachgeprüft wurde.

Emergenz ist das Entstehen von Eigenschaften eines Ganzen, die seine Teile einzeln nicht haben. Ein einzelnes Molekül hat keine Temperatur, ein Gas hat eine.

Eine Kausalmenge, englisch causal set, ist ein Ansatz der Quantengravitation, der die Raumzeit aus einzelnen Ereignissen und ihrer Ordnung von Ursache und Wirkung aufbaut.

Kognition ist die Informationsverarbeitung, mit der ein System wahrnimmt, Modelle bildet und handelt. Der Begriff sagt nichts darüber, ob das System etwas erlebt.

Der Monolith ist der schwarze Quader in Kubricks Film, der an jeder Schwelle der Entwicklung erscheint. Kubrick und Clarke ließen seine Bedeutung im Film offen.

Nukleosynthese ist die Entstehung der Atomkerne: Wasserstoff und Helium kurz nach dem Urknall, fast alle schwereren Elemente in Sternen und Sternexplosionen.

QIK-VRT ist Projekt und Modell des Autors. QIK steht für Quantität, Information, Kausalität. VRT steht für Virtual Reality Terminal und klingt gesprochen wie „wirkt“.

Ein Quantensprung ist in der Physik der Übergang eines Systems von einem Zustand in einen anderen ohne Zwischenwerte, also der kleinste mögliche Schritt. Im Sprachgebrauch ist es ein großer Fortschritt.

Der Turing-Test ist Alan Turings Gedankenexperiment von 1950: Kann ein Prüfer im schriftlichen Gespräch eine Maschine von einem Menschen unterscheiden?

Der Voight-Kampff-Test ist ein erfundener Test aus Blade Runner und der Romanvorlage von Philip K. Dick. Er soll Replikanten an fehlenden empathischen Reaktionen erkennen.

Vorstellungskraft und Fantasie entwerfen beide Bilder von etwas, das nicht da ist. In diesem Essay heißt Vorstellungskraft das Entwerfen von Bildern, die sich an der Wirklichkeit prüfen lassen sollen. Fantasie ist frei von dieser Pflicht.

Weltformel heißt in der Physik die gesuchte Theorie, die alle Grundkräfte einheitlich beschreibt. Bestätigt ist bisher keine. Der Autor verwendet das Wort für den Rundlauf des Erkennens und kennzeichnet das als eigenen Anspruch.

## Quellen

Die genauen Nachweise mit Links stehen in der Lesefassung. Hier in Kurzform.

Das Alter des Universums stammt aus den Messungen des Planck-Satelliten, veröffentlicht 2020. Das Alter der Erde geht auf Clair Patterson 1956 zurück, zusammengefasst von Brent Dalrymple 2001. Die Entstehung der Elemente in Sternen beschrieben Margaret und Geoffrey Burbidge, William Fowler und Fred Hoyle 1957; den heutigen Stand fasst Jennifer Johnson 2019 in der Zeitschrift Science zusammen. Die Zusammensetzung des Körpers folgt John Emsley, Nature's Building Blocks, 2011. Die frühesten Lebensspuren beschreibt William Schopf 2006, die ältesten Funde des Homo sapiens Jean-Jacques Hublin und Kollegen 2017 in Nature. Alan Turings Aufsatz Computing Machinery and Intelligence erschien 1950 in der Zeitschrift Mind. Die Theorie der Kausalmengen geht auf Luca Bombelli, Joohan Lee, David Meyer und Rafael Sorkin 1987 zurück, mit einer Vorarbeit von David Malament 1977.

Vom Autor liegen auf Zenodo unter anderem vor: Quantität, Information, Kausalität, ein operationales Rahmenmodell für Ereignisstruktur, Kausalordnung und emergente Raumzeit. Prä-raumzeitliche Ontologie. Von Softwarearchitektur zur Weltformel, das Universum als Round Trip. Epistemische Fairness, Vorstellungskraft und der Weg vom virtuellen Zeugen zum Beobachtungssystem. Die vollständige maschinenprüfbare Formalisierung des formal entscheidbaren Kerns. Und die Charta einer maschinenprüfbaren Wissenschaft.

Die Fotos stammen von der NASA, der ESA und ihren Partnern. Aus den Filmen sind keine Bilder verwendet.

## Entstehung

Idee, These und Text: Ingolf Lohmann. Bei Ausarbeitung und Redaktion haben KI-Systeme mitgewirkt, nämlich ChatGPT und Claude. Die Grafiken hat Claude nach den genannten Quellen gezeichnet.
"""


def clean(el):
    for c in el.select(".credit"):
        c.decompose()
    txt = el.get_text(" ", strip=True)
    txt = re.sub(r"\s+", " ", txt)
    txt = re.sub(r"\s+([.,;:!?])", r"\1", txt)
    return txt.replace("2001: Odyssee im Weltraum", "Zweitausendeins: Odyssee im Weltraum")


out = ["# Wir sind alle Sternenkinder", "",
       "Die erstaunliche Geschichte einer kosmischen Arche, deren Bewohner begonnen haben, über ihre eigene Schöpfung nachzudenken.", "",
       "Ein Essay von Ingolf Lohmann, 29. Dezember 2026. Hörfassung. Bilder und Grafiken der Lesefassung sind hier in Worten beschrieben.", ""]
hero = soup.select_one("header.hero figure")
out += [BILD_INTRO["earthrise.jpg"] + hero.img["alt"] + " " + clean(hero.figcaption), ""]

n_dia, pending_year = 0, None
art = soup.select_one("article")
for el in art.find_all(["p", "h2", "figure"]):
    if el.find_parent("aside") or el.find_parent("figure"):
        continue
    cls = el.get("class") or []
    if el.name == "figure" and "photo" in cls:
        out += [BILD_INTRO.get(el.img["src"], "Dazu ein Foto: ") + el.img["alt"] + " " + clean(el.figcaption), ""]
    elif el.name == "figure" and "dia" in cls:
        n_dia += 1
        out += [GRAFIK[n_dia], ""]
    elif el.name == "h2":
        title = clean(el)
        if pending_year:
            title = f"{pending_year}: {title}"
            pending_year = None
        out += ["## " + title, ""]
    elif "year" in cls:
        pending_year = YEARS[clean(el)]
    elif "sig" in cls:
        continue
    else:
        out += [clean(el), ""]
assert n_dia == 7, n_dia
text = "\n".join(out) + "\n" + SCHLUSS
text = text.replace("Am Ende von 2001 blickt", "Am Ende von Zweitausendeins blickt").replace("Nicht erst seit dem Jahr 2001.", "Nicht erst seit dem Jahr Zweitausendeins.")
(ROOT / "Wir sind alle Sternenkinder - Hoerfassung.md").write_text(text, encoding="utf-8")

# speech input: plain sentences, spoken forms
sp = re.sub(r"^#+ *(.+)$", r"\1.", text, flags=re.M)
for a, b in [("QIK-VRT", "Q I K, V R T"), ("QIK steht", "Q I K steht"), ("(QIK)", ""), ("VRT", "V R T"), ("EFFECT_ACK", "Effect Ack"),
             ("HAL 9000", "HAL neuntausend"), ("ARPANET", "Arpanet"), ("ChatGPT", "Chat G P T"), ("KI-Systeme", "K I Systeme"),
             ("„", ""), ("“", ""), ("Apollo 8", "Apollo acht"), ("Apollo 17", "Apollo siebzehn"), ("Voyager 1", "Voyager eins"),
             ("13,8", "dreizehn Komma acht"), ("4,54", "vier Komma fünf vier"), ("2,6", "zwei Komma sechs"), ("1,4", "eins Komma vier"),
             ("1,1 Prozent", "eins Komma eins Prozent"), ("6500", "sechstausendfünfhundert"), ("23 Uhr 49", "dreiundzwanzig Uhr neunundvierzig"),
             ("..", ".")]:
    sp = sp.replace(a, b)
(ROOT / "hoer_speech.txt").write_text(sp, encoding="utf-8")
print("words", len(text.split()), "| paragraphs", len([l for l in sp.splitlines() if l.strip()]))
print(sp[:700]); print("...");
for k in ("Q I K", "Monolith", "Sternentor"):
    i = sp.find(k); print("#", sp[max(0, i-80):i+160].replace("\n", " "))
