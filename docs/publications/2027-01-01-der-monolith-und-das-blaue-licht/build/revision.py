#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Revision 1.1.0 of "Der Monolith und das blaue Licht" (Owner, 02.01.2027, 00:53 MEZ: the other essays "in diesem
Stil und in dieser Qualität"). The data of this package for tools/qikvrt_essay_revision.py: glossary, references with
their places in the text. The sources and the literature of 1.0.0 are read from its page, not typed again.

Usage: revision.py [minutes-of-the-listening-version as a word]
"""
import html
import importlib.util
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
PACKAGE = HERE.parent
ROOT = PACKAGE.parents[2]
SOURCE = HERE / "index-1.0.0.html"
old = SOURCE.read_text(encoding="utf-8")
lists = re.findall(r'<ol class="src-list">(.*?)</ol>', old, flags=re.S)
assert len(lists) == 2

# --- sources: as in 1.0.0; the first pointed to a redirect under another name than the entry gives
SOURCES = []
for number, (text, link) in enumerate(re.findall(r'<li>(.*?) <a href="([^"]+)">Link</a></li>', lists[0]), 1):
    SOURCES.append((f"Q{number}", html.unescape(text), html.unescape(link)))
assert len(SOURCES) == 8 and SOURCES[0][2].endswith("/Tycho_Magnetic_Anomaly")
SOURCES[0] = (SOURCES[0][0], SOURCES[0][1], "https://en.wikipedia.org/wiki/Monolith_(Space_Odyssey)")

# --- literature: the eight of 1.0.0, one completed, five added; in the order of their years
entries = []
for item in re.findall(r"<li>(.*?)</li>", lists[1]):
    link = re.search(r' <a href="([^"]+)">DOI</a>', item)
    text = html.unescape(re.sub(r' <a href="[^"]+">DOI</a>', "", item))
    checked = text.endswith(" *")
    text = text[:-2] if checked else text
    entries.append([text, "doi:" + link.group(1).split("doi.org/")[1] if link else "", link.group(1) if link else "", checked])
assert len(entries) == 8
maxwell = next(e for e in entries if e[0].startswith("Maxwell"))
maxwell[1:] = ["doi:10.1098/rstl.1865.0008", "https://doi.org/10.1098/rstl.1865.0008", True]
entries += [
    ["Halzen, F.; Klein, S. R. (2010): IceCube: An Instrument for Neutrino Astronomy. Vorabdruck.", "arXiv:1007.1247", "https://arxiv.org/abs/1007.1247", True],
    ["Spiering, C. (2012): Towards High-Energy Neutrino Astronomy. A Historical Review. Vorabdruck.", "arXiv:1207.4952", "https://arxiv.org/abs/1207.4952", True],
    ["IceCube Collaboration u. a. (2018): Multimessenger observations of a flaring blazar coincident with high-energy neutrino IceCube-170922A. Science 361, eaat1378.",
     "doi:10.1126/science.aat1378", "https://doi.org/10.1126/science.aat1378", True],
    ["IceCube Collaboration (2022): Evidence for neutrino emission from the nearby active galaxy NGC 1068. Science 378, 538.",
     "doi:10.1126/science.abg3395", "https://doi.org/10.1126/science.abg3395", True],
    ["IceCube Collaboration (2023): Observation of high-energy neutrinos from the Galactic plane. Science 380, 1338.",
     "doi:10.1126/science.adc9818", "https://doi.org/10.1126/science.adc9818", True],
]
year = lambda e: int(re.search(r"\((\d{4})\)", e[0]).group(1))
entries.sort(key=year)
LITERATURE = [(f"L{n}", *e) for n, e in enumerate(entries, 1)]
L = {re.match(r"[^,(]+", e[1]).group(0).strip() + " " + str(year(e[1:])): e[0] for e in LITERATURE}      # "Maxwell 1865" -> "L2"

CITES = [
    ("den Monolithen aus Stanley Kubricks Film „2001: Odyssee im Weltraum“.", ["Q1"]),
    ("um seinem Sinnbild einen Körper zu geben.", [L["Clarke 1968"]]),
    ("Danach ist das Magnetfeld verschwunden.", [L["Clarke 1968"]]),
    ("und dass diese Welle genau so schnell läuft wie das Licht.", [L["Maxwell 1865"]]),
    ("nur etwa eins zu vier zu 8,8.", ["Q1"]),
    ("jeder so groß wie ein Basketball.", [L["Halzen 2010"]]),
    ("geht auf das Jahr 1988 zurück.", [L["Spiering 2012"]]),
    ("von weit außerhalb unseres Sonnensystems kamen.", [L["IceCube Collaboration 2013"]]),
    ("zum Band unserer eigenen Milchstraße.", [L["IceCube Collaboration u. a. 2018"], L["IceCube Collaboration 2022"], L["IceCube Collaboration 2023"]]),
    ("erhielt Halzen dafür den Nobelpreis für Physik.", ["Q2", "Q3"]),
    ("dass Wasser unter radioaktiver Strahlung bläulich schimmert.", [L["Čerenkov 1934"]]),
    ("erklärten seine Kollegen Ilja Frank und Igor Tamm, warum.", [L["Frank 1937"]]),
    ("könnte Zukunft und Vergangenheit berechnen.", [L["Laplace 1814"]]),
    ("die Zufälle der Quantenwelt erklären können.", [L["Bell 1964"]]),
    ("Genau diese Voraussetzung bestreitet der Superdeterminismus.", [L["Hossenfelder 2020"]]),
    ("mit gewöhnlichen Mitteln und nur lesend.", ["Q4"]),
    ("um fünf bis sechs Größenordnungen zu grob.", ["Q6"]),
    ("Schritt für Schritt bestätigt hat.", ["Q5"]),
    ("einen vollen Kubikkilometer erreichen,", ["Q8"]),
    ("über etwa zehn Jahre.", ["Q7"]),
]
GLOSSARY_NEW = [
    ("Bell-Test", "Eine 1964 von John Bell angegebene Prüfung, ob verborgene, nur am Ort wirkende Ursachen die Zufälle der Quantenwelt erklären können. Sie setzt voraus, dass die Wahl der Messung frei ist."),
    ("Beweisprüfer", "Ein Programm, das jeden Schritt eines mathematischen Beweises mechanisch nachprüft; hier Lean 4.19.0. Es bestätigt die Folgerichtigkeit, nicht die Wahrheit der Voraussetzungen."),
    ("Blinder Fleck (Kern)", "Die Unterschiede im Geschehen, die in einer Aufzeichnung keinen Unterschied hinterlassen. Die Mathematik nennt sie den Kern der Abbildung."),
    ("Eigenzeit", "Die Zeit, die eine Uhr entlang ihres eigenen Weges anzeigt. Sie hängt davon ab, wo die Uhr steht und wie schnell sie sich bewegt."),
    ("Elektromagnetische Welle", "Eine Schwingung elektrischer und magnetischer Felder, die sich forttragen. Licht und Funk sind dieselbe Welle und unterscheiden sich nur in der Wellenlänge."),
    ("Erfassung", "Eigenschaft einer Aufzeichnung, alles festzuhalten, was für die Zukunft zählt: Im blinden Fleck liegt dann nichts Wirksames."),
    ("Erhaltungsgröße", "Eine Größe, die sich im Verlauf eines Vorgangs nicht ändert, etwa die Energie. Dass sie aufgezeichnet wird, sichert noch keine Erfassung."),
    ("IceCube", "Neutrino-Observatorium am Südpol: ein Kubikkilometer Eis mit 5160 Lichtsensoren an 86 Kabelsträngen in 1450 bis 2450 Metern Tiefe."),
    ("Kausaldiamant", "Das Raumzeitgebiet zwischen zwei Ereignissen: alles, was das frühere beeinflussen und was das spätere noch erreichen kann. Die These des Projekts setzt ein kleinstes solches Gebiet von Planck-Größe an."),
    ("Lichtkegel", "In der Raumzeit die Grenze dessen, was ein Ereignis beeinflussen kann. Im Eis dagegen der Kegel aus Tscherenkow-Licht hinter einem Teilchen, das schneller ist als das Licht im Eis."),
    ("Neutrino", "Ein elektrisch neutrales, sehr leichtes Elementarteilchen, das Materie fast ungehindert durchquert."),
    ("Planck-Länge", "Rund 1,6 · 10⁻³⁵ Meter, zwanzig Zehnerpotenzen kleiner als ein Atomkern. Unterhalb dieser Länge macht die bekannte Physik keine gesicherte Aussage."),
    ("Prüfsumme", "Ein kurzer Wert, der aus Daten berechnet wird und sich mit jeder Änderung der Daten ändert. Er bindet eine Quittung an das, was geschehen ist."),
    ("QIK-VRT", "Softwareprojekt von Ingolf Lohmann: eine durchgängig deterministische Rechenwelt, in der jede Wirkung quittiert werden muss und deren Verhalten von außen gemessen wird."),
    ("Quittung", "Im Projekt der Beleg, dass eine Wirkung eingetreten und geprüft ist. Vollständig ist sie erst, wenn sie bindet, was die Wirkung getan hat."),
    ("Superdeterminismus", "Die Annahme, dass restlos alles feststeht, auch die Wahl der Messung. Damit entfällt die Voraussetzung des Bell-Tests. Widerlegt ist sie nicht; die meisten Physiker halten den Preis für zu hoch."),
    ("Tscherenkow-Strahlung", "Bläuliches Licht, das entsteht, wenn ein geladenes Teilchen ein Medium schneller durchquert, als das Licht sich in diesem Medium ausbreitet."),
    ("Vakuumlichtgeschwindigkeit", "Rund 300 000 Kilometer je Sekunde. Einsteins Grenze gilt für sie, nicht für das langsamere Licht in Materie."),
]
CONFIG = dict(
    PACKAGE=PACKAGE, SOURCE=SOURCE, PDF=PACKAGE / "Der_Monolith_und_das_blaue_Licht_2027-01-01.pdf", VERSION="1.1.0",
    OLD_VERSION_LINE="Essay, Version 1.0.0 vom 1. Januar 2027.", TITLE="Der Monolith und das blaue Licht", BYLINE_START="Idee und Thesen: Ingolf Lohmann.",
    GLOSSARY_NEW=GLOSSARY_NEW, EXISTING_GLOSSARY=0, SOURCES=SOURCES, LITERATURE=LITERATURE, CITES=CITES,
    SOURCE_NOTE=("Abgerufen wurden die Seiten am 1. Januar 2027; der Wikipedia-Eintrag liegt in der gespeicherten Fassung vom 25. Juli 2026 zugrunde. "
                 "Die Angaben zu den Kennzahlen von IceCube, zur Eisdicke am Südpol, zur Zahl der Sonnenneutrinos, zur Planck-Länge und zum Gang der Satellitenuhren sind "
                 "Lehrbuchwissen aus dem Gedächtnis des Sprachmodells und wurden für diesen Text nicht einzeln nachgeschlagen."),
    LIT_NOTE=("Stern: Zeitschrift, Band, Seite oder Artikelnummer und DOI, bei Vorabdrucken Titel und arXiv-Nummer, wurden am 1. und 2. Januar 2027 gegen Verlags-, Register- oder "
              "Archivseiten geprüft; gelesen wurden die Arbeiten dafür nicht. Die Titel der drei Science-Arbeiten von 2018, 2022 und 2023 und die Angaben ohne Stern stammen aus dem "
              "Gedächtnis des Sprachmodells. Die Kennungen in eckigen Klammern stehen im Text an der Stelle, die sie belegen."),
    CHANGES=("Änderungen gegenüber 1.0.0: Die Titelseite bleibt in jedem Druck auf einer Seite; Inhaltsverzeichnis; Glossar mit 18 Begriffen; Literaturverweise im Text, mit sichtbaren "
             "Kennungen, fünf Arbeiten ergänzt; Hörfassung neu gesprochen und Satz für Satz maschinell zurückgehört."),
)

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("qikvrt_essay_revision", ROOT / "tools" / "qikvrt_essay_revision.py")
    tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool)
    sys.exit(tool.run(CONFIG, sys.argv[1] if len(sys.argv) > 1 else "…"))
