#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Werkstattstand vom 01.01.2027: läuft nicht unverändert aus diesem Ordner (siehe README.md).
"""Builds the reading edition, the listening edition and the text for the voice from artikel.txt."""
import html, json, math, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "build"
TITLE = "Der Monolith und das blaue Licht"
LEAD = ("Ein schwarzer Quader aus einem Film, ein Kubikkilometer Eis am Südpol und der Physik-Nobelpreis 2026 "
        "erzählen dieselbe Geschichte: wie man etwas belegt, das niemand sehen kann.")
LEAD_SPOKEN = LEAD.replace("2026", "zweitausendsechsundzwanzig")
BYLINE = "Idee und Thesen: Ingolf Lohmann. Ausformuliert von Claude, einem KI-Sprachmodell. 1. Januar 2027, Stand vom Nachmittag, mit der Beweiskette des Tages und sechs Prognosen."
BYLINE_SPOKEN = "Idee und Thesen: Ingolf Lohmann. Ausformuliert von Claude, einem K I Sprachmodell. Erster Januar zweitausendsiebenundzwanzig, Stand vom Nachmittag, mit der Beweiskette des Tages und sechs Prognosen."

# ---------------------------------------------------------------- figures (inline SVG, drawn here)
def sine(x0, x1, y, amp, halves, steps=60):
    pts = [(x0 + (x1 - x0) * i / steps, y - amp * math.sin(math.pi * halves * i / steps)) for i in range(steps + 1)]
    return "M" + " L".join(f"{x:.1f},{yy:.1f}" for x, yy in pts)

def fig_titel():
    return '''<svg viewBox="0 0 360 300" role="img" aria-label="Schmaler schwarzer Quader mit den Kantenlängen eins, vier und neun; Licht fällt von links auf ihn, Funkwellen gehen rechts von ihm aus.">
<ellipse cx="180" cy="168" rx="150" ry="120" class="halo"/>
<g class="ray"><path d="M20,30 L136,120"/><path d="M14,70 L136,150"/><path d="M10,112 L136,182"/></g>
<polygon points="136,70 150,60 238,60 224,70" fill="#232b38"/><polygon points="224,70 238,60 238,258 224,268" fill="#141a23"/>
<rect x="136" y="70" width="88" height="198" fill="#06080b"/><path d="M136,70 H224 V268 H136 Z M224,70 L238,60 V258 L224,268 M136,70 L150,60 H238" class="rim"/>
<g class="wave"><path d="M256,140 q16,24 0,48"/><path d="M272,126 q28,38 0,76"/><path d="M288,112 q40,52 0,104"/></g>
<g class="dim"><path d="M122,70 V268 M117,70 h10 M117,268 h10"/><path d="M136,282 H224 M136,277 v10 M224,277 v10"/></g>
<text x="108" y="174" class="num">9</text><text x="180" y="297" class="num" text-anchor="middle">4</text><text x="247" y="56" class="num">1</text>
<text x="18" y="22" class="lab">Sonnenlicht</text><text x="342" y="100" class="lab" text-anchor="end">Funk</text></svg>'''

def fig_spektrum():
    names = [("Funk", 45), ("Mikrowellen", 106), ("Infrarot", 163), ("Licht", 206), ("UV", 238), ("Röntgen", 279), ("Gamma", 326)]
    labels = "".join(f'<text x="{x}" y="98" class="lab" text-anchor="middle">{n}</text>' for n, x in names)
    return f'''<svg viewBox="0 0 360 132" role="img" aria-label="Das elektromagnetische Spektrum als Band von Funkwellen bis Gammastrahlen; das sichtbare Licht ist ein schmaler Streifen.">
<defs><linearGradient id="vis" x1="0" x2="1"><stop offset="0" stop-color="#c0392b"/><stop offset=".35" stop-color="#e6c229"/><stop offset=".6" stop-color="#2e9e5b"/><stop offset="1" stop-color="#5b3fb3"/></linearGradient></defs>
<rect x="20" y="56" width="320" height="26" class="band"/><rect x="196" y="56" width="20" height="26" fill="url(#vis)"/>
<path d="M{sine(24, 196, 69, 9, 5)[1:]}" class="wline"/><path d="M{sine(216, 336, 69, 7, 34)[1:]}" class="wline"/>
<g class="arrow"><path d="M206,16 V50 M201,43 L206,51 L211,43"/><path d="M45,50 V16 M40,23 L45,15 L50,23"/></g>
<text x="214" y="24" class="lab">Sonnenlicht hinein</text><text x="54" y="24" class="lab">Funkstoß hinaus</text>{labels}
<text x="20" y="122" class="lab">Wellen: kilometerlang</text><text x="340" y="122" class="lab" text-anchor="end">kleiner als ein Atom</text></svg>'''

def fig_quadrate():
    cells = ""
    for n, x in ((1, 62), (2, 112), (3, 166)):
        s, y0 = 15 * n, 95 - 7.5 * n
        cells += f'<rect x="{x}" y="{y0}" width="{s}" height="{s}" class="cell"/>'
        for k in range(1, n):
            cells += f'<path d="M{x + 15 * k},{y0} v{s} M{x},{y0 + 15 * k} h{s}" class="grid"/>'
        cells += f'<text x="{x + s / 2}" y="{y0 + s + 15}" class="num s" text-anchor="middle">{n * n}</text>'
    waves = "".join(f'<path d="{sine(232, 340, y, 13, n)}" class="wline b"/><text x="226" y="{y + 4}" class="num s" text-anchor="end">{n * n}</text>'
                    for n, y in ((1, 48), (2, 98), (3, 150)))
    return f'''<svg viewBox="0 0 360 190" role="img" aria-label="Links: Licht verteilt sich in Abstand eins, zwei, drei auf ein, vier und neun Felder. Rechts: drei stehende Wellen mit den Energien eins, vier und neun.">
<circle cx="18" cy="95" r="4" class="src"/><path d="M18,95 L211,72.5 M18,95 L211,117.5" class="grid"/>{cells}
<text x="18" y="182" class="lab">Fläche im Abstand 1, 2, 3</text><path d="M232,22 V172 M340,22 V172" class="rim"/>{waves}
<text x="340" y="186" class="lab" text-anchor="end">Energie der Schwingung</text></svg>'''

def fig_kegel():
    p, t = (292.0, 74.0), (30.0, 236.0)                      # particle now, and where it came from
    ux, uy = (t[0] - p[0]), (t[1] - p[1]); n = math.hypot(ux, uy); ux, uy = ux / n, uy / n
    slow = 0.763                                              # light in ice covers this share of the particle's way
    a = math.asin(slow)                                       # half-angle of the cone the wave fronts form
    rot = lambda s: (ux * math.cos(s * a) - uy * math.sin(s * a), ux * math.sin(s * a) + uy * math.cos(s * a))
    e1, e2 = [(p[0] + 300 * d[0], p[1] + 300 * d[1]) for d in (rot(1), rot(-1))]
    def inside(x, y):
        d = math.hypot(x - p[0], y - p[1])
        return d > 1 and ((x - p[0]) * ux + (y - p[1]) * uy) / d > math.cos(a)
    fronts = "".join(f'<circle cx="{p[0] + d * ux:.1f}" cy="{p[1] + d * uy:.1f}" r="{slow * d:.1f}" class="front"/>' for d in (45, 95, 150, 210))
    strings = ""
    for x in range(34, 340, 42):
        strings += f'<path d="M{x},18 V250" class="grid"/>'
        for y in range(34, 250, 24):
            strings += f'<circle cx="{x}" cy="{y}" r="{3.6 if inside(x, y) else 2.2}" class="{"hit" if inside(x, y) else "dom"}"/>'
    return f'''<svg viewBox="0 0 360 268" role="img" aria-label="Ein Teilchen fliegt schräg durch das Eis; die Lichtwellen, die es unterwegs auslöst, bilden hinter ihm einen blauen Kegel, der Sensoren an senkrechten Kabeln aufleuchten lässt.">
<defs><clipPath id="ice"><rect x="6" y="6" width="348" height="256" rx="4"/></clipPath></defs><rect x="6" y="6" width="348" height="256" rx="4" class="ice"/>
<g clip-path="url(#ice)"><polygon points="{p[0]},{p[1]} {e1[0]:.0f},{e1[1]:.0f} {e2[0]:.0f},{e2[1]:.0f}" class="cone"/>{fronts}{strings}
<path d="M{t[0]},{t[1]} L{p[0]},{p[1]}" class="track"/><circle cx="{p[0]}" cy="{p[1]}" r="4.5" class="src"/></g>
<text x="346" y="58" class="lab h" text-anchor="end">Teilchen, fast lichtschnell</text><text x="14" y="22" class="lab h">Sensoren an Kabeln im Eis</text>
<text x="118" y="130" class="lab h">Lichtkegel</text><text x="40" y="256" class="lab h">Flugbahn</text></svg>'''

def fig_fleck():
    dots = ""
    for x, cx in ((0, 92), (1, 192)):
        dots += f'<path d="M{cx},52 V150" class="grid"/><circle cx="{cx}" cy="166" r="6" class="src"/><text x="{cx}" y="190" class="lab" text-anchor="middle">E = {x}</text>'
        for y, cy in ((1, 62), (0, 112)):
            kind = "full" if y else "hollow"
            dots += f'<circle cx="{cx}" cy="{cy}" r="10" class="{kind}"/><text x="{cx - 24}" y="{cy + 4}" class="lab" text-anchor="end">({x},{y})</text>'
    return ('<svg viewBox="0 0 360 198" role="img" aria-label="Vier Geschichten in zwei Spalten. Aufgezeichnet wird nur die Spalte. '
            'Die beiden Geschichten der rechten Spalte haben dieselbe Aufzeichnung und verschiedene Wirkung.">'
            '<ellipse cx="192" cy="87" rx="20" ry="46" class="rim" stroke-dasharray="4 3"/>' + dots +
            '<text x="14" y="22" class="lab">Vier Geschichten (x, y)</text><text x="14" y="170" class="lab">Aufzeichnung</text>'
            '<text x="244" y="66" class="lab">Wirkung 1: voll</text><text x="244" y="116" class="lab">Wirkung 0: leer</text>'
            '<text x="244" y="150" class="lab">gleiche Aufzeichnung,</text><text x="244" y="164" class="lab">verschiedene Wirkung</text></svg>')

KETTE = ('<aside class="facts" style="margin:0"><h3>Die Beweiskette in Zahlen</h3><dl>'
         '<dt>32</dt><dd>Sätze hat der Beweisprüfer bestätigt, 19 ohne Bibliothek, 13 gegen die Bibliothek Mathlib</dd>'
         '<dt>5</dt><dd>Behauptungen führt das Kernpaket ausdrücklich als offen</dd>'
         '<dt>7</dt><dd>weitere Sätze liegen als Kandidat vor, noch nicht im Hauptstand</dd>'
         '<dt>3</dt><dd>Axiome höchstens, die üblichen der klassischen Mathematik</dd>'
         '<dt>0</dt><dd>dieser Sätze sagen etwas über die Natur</dd></dl></aside>')

def fig_cover():
    import random
    rnd = random.Random(2001)
    stars = "".join(f'<circle cx="{rnd.uniform(0, 360):.1f}" cy="{rnd.uniform(0, 300):.1f}" r="{rnd.choice((.5, .6, .8, 1.1)):.1f}" fill="#dfe8f7" opacity="{rnd.uniform(.35, .95):.2f}"/>' for _ in range(110))
    return ('<svg viewBox="0 0 360 440" preserveAspectRatio="xMidYMid slice" role="img" aria-label="Ein schmaler schwarzer Quader steht vor einem Sternenhimmel; ein blauer Lichtkegel kreuzt hinter ihm, von links fällt Licht auf ihn.">'
            '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#04060b"/><stop offset=".62" stop-color="#0a1530"/><stop offset="1" stop-color="#123a6e"/></linearGradient>'
            '<linearGradient id="cone" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#3b8cff" stop-opacity="0"/><stop offset="1" stop-color="#6fb4ff" stop-opacity=".55"/></linearGradient>'
            '<filter id="glow" x="-60%" y="-20%" width="220%" height="140%"><feGaussianBlur stdDeviation="9"/></filter></defs>'
            '<rect width="360" height="440" fill="url(#sky)"/>' + stars +
            '<polygon points="322,96 40,210 150,400" fill="url(#cone)"/><path d="M20,372 L322,96" stroke="#9cc8ff" stroke-width="1" stroke-dasharray="4 5" opacity=".7"/><circle cx="322" cy="96" r="3.2" fill="#eaf3ff"/>'
            '<rect x="142" y="120" width="76" height="210" fill="#4d9bff" opacity=".55" filter="url(#glow)"/>'
            '<polygon points="148,128 158,120 226,120 216,128" fill="#1b2433"/><polygon points="216,128 226,120 226,322 216,330" fill="#0d121b"/><rect x="148" y="128" width="68" height="202" fill="#020305"/>'
            '<path d="M148,128 H216 V330 M216,128 L226,120" stroke="#7db6ff" stroke-width=".9" fill="none" opacity=".9"/>'
            '<g stroke="#ffd36b" stroke-width="1.3" stroke-linecap="round" opacity=".85"><path d="M0,40 L146,150"/><path d="M0,84 L146,186"/><path d="M0,130 L146,224"/></g>'
            '<g stroke="#8fc1ff" stroke-width="1.5" fill="none" stroke-linecap="round" opacity=".85"><path d="M244,196 q14,22 0,44"/><path d="M258,184 q24,34 0,68"/><path d="M272,172 q34,46 0,92"/></g>'
            '<rect y="330" width="360" height="110" fill="#04060b" opacity=".55"/></svg>')

def fig_tiefe():
    y = lambda metres: 46 + metres * 0.082
    strings = ""
    for x in range(120, 300, 22):
        strings += f'<path d="M{x},{y(0):.0f} V{y(2450):.0f}" class="grid"/>' + "".join(f'<circle cx="{x}" cy="{yy}" r="1.9" class="hit"/>' for yy in range(int(y(1450)), int(y(2450)) + 1, 9))
    return (f'<svg viewBox="0 0 360 300" role="img" aria-label="Schnitt durch das Eis am Südpol: Die Sensoren von IceCube hängen zwischen 1450 und 2450 Metern Tiefe; an der Oberfläche steht zum Vergleich der Eiffelturm.">'
            f'<rect x="6" y="{y(0):.0f}" width="348" height="{y(2800) - y(0):.0f}" class="ice"/><rect x="6" y="{y(2800):.0f}" width="348" height="14" class="band"/>'
            f'<path d="M6,{y(0):.0f} H354" class="dim"/>{strings}'
            f'<path d="M60,{y(0):.0f} l-9,0 l7,-27 l4,0 l7,27 z M55,{y(0) - 10:.0f} h10" class="tower"/>'
            f'<text x="36" y="{y(0) - 32:.0f}" class="lab">Eiffelturm, 330 m</text><text x="306" y="{y(0) - 6:.0f}" class="lab" text-anchor="end">Oberfläche am Südpol</text>'
            f'<path d="M96,{y(1450):.0f} h14 M96,{y(2450):.0f} h14" class="dim"/><text x="92" y="{y(1450) + 4:.0f}" class="lab" text-anchor="end">1450 m</text><text x="92" y="{y(2450) + 4:.0f}" class="lab" text-anchor="end">2450 m</text>'
            f'<text x="306" y="{y(1950):.0f}" class="lab h">5160 Sensoren</text><text x="306" y="{y(1950) + 14:.0f}" class="lab h">an 86 Kabeln</text>'
            f'<text x="180" y="{y(2800) + 11:.0f}" class="lab" text-anchor="middle">Fels, rund 2800 m</text></svg>')

ZEIT = ('<ol class="zeit">' + "".join(f"<li><time>{a}</time><span>{b}</span></li>" for a, b in (
    ("1814", "Laplace: das Universum als berechenbares Uhrwerk"), ("1865", "Maxwell: Licht ist eine elektromagnetische Welle"),
    ("1934", "Tscherenkow entdeckt das blaue Leuchten"), ("1958", "Nobelpreis für Tscherenkow, Frank und Tamm"),
    ("1964", "Bell: ein Test auf verborgene Ursachen"), ("1968", "Kubrick und Clarke: der Monolith"),
    ("1988", "Halzen: das Eis als Detektor"), ("2010", "IceCube ist fertig"), ("2013", "erste Neutrinos aus dem fernen All"),
    ("2026", "Nobelpreis für Francis Halzen"), ("2027", "QIK-VRT: die Beweiskette zur Erfassung"))) + "</ol>")

FIGS = {
    "titel": (fig_titel, "", "Das Titelbild zeigt einen schmalen schwarzen Quader vor einem Sternenhimmel. Von links fällt Licht auf ihn, nach rechts gehen Funkwellen von ihm aus, und hinter ihm kreuzt ein blauer Lichtkegel das Bild."),
    "spektrum": (fig_spektrum, "Ein Feld, viele Wellenlängen: Sichtbares Licht ist nur ein schmaler Streifen im elektromagnetischen Spektrum. Der Monolith des Romans nimmt Licht auf und antwortet mit Funk.",
                 "Eine Grafik zeigt das elektromagnetische Spektrum als ein Band. Links die langen Funkwellen, rechts die kurzen Röntgen- und Gammastrahlen. Das sichtbare Licht ist darin nur ein schmaler Streifen. Ein Pfeil führt beim sichtbaren Licht hinein, ein zweiter bei den Funkwellen wieder hinaus."),
    "quadrate": (fig_quadrate, "Die Quadratzahlen der Wellen. Links: Licht verteilt sich im Abstand 1, 2, 3 auf 1, 4, 9 Felder. Rechts: Die Energien der ersten drei Schwingungen eines eingesperrten Teilchens verhalten sich wie 1 : 4 : 9.",
                 "Die nächste Grafik zeigt die Quadratzahlen an zwei Beispielen. Links ein Lichtbündel, das im Abstand eins ein Feld beleuchtet, im Abstand zwei vier Felder und im Abstand drei neun. Rechts drei stehende Wellen in einem Kasten, mit einem, zwei und drei Bäuchen. Ihre Energien verhalten sich wie eins zu vier zu neun."),
    "kegel": (fig_kegel, "Tscherenkow-Licht im Eis, schematisch. Jede Stelle der Flugbahn sendet eine Lichtwelle aus (Kreise). Weil das Teilchen schneller ist als diese Wellen, bilden sie gemeinsam einen Kegel. Die getroffenen Sensoren (blau) verraten Richtung und Energie.",
              "Eine weitere Grafik zeigt ein Teilchen, das schräg durch das Eis fliegt. Jede Stelle seiner Bahn sendet eine kreisförmige Lichtwelle aus. Weil das Teilchen schneller ist als diese Wellen, bilden sie hinter ihm gemeinsam einen blauen Kegel. An senkrechten Kabeln hängen Sensoren wie Perlen an einer Schnur. Die vom Kegel getroffenen leuchten auf."),
    "fleck": (fig_fleck, "Das Gegenmodell mit vier Geschichten. Aufgezeichnet wird nur die erhaltene Größe E, also die Spalte. Die beiden Geschichten rechts haben dieselbe Aufzeichnung und verschiedene Wirkung.",
              "Eine Grafik zeigt vier Punkte in zwei Spalten. Aufgezeichnet wird von jedem Punkt nur, in welcher Spalte er steht. Die beiden Punkte der rechten Spalte bekommen deshalb dieselbe Aufzeichnung, obwohl der eine voll ist und der andere leer, also Verschiedenes bewirkt."),
    "kette": (lambda: KETTE, "Stand vom 1. Januar 2027, früher Nachmittag: Gesamtaudit von 10:34 Uhr MEZ, dazu die sieben Sätze zur Bindung vom Mittag und der Kandidat zu Punkt 7.",
              "Ein Kasten fasst die Beweiskette in Zahlen zusammen. Zweiunddreißig Sätze hat der Beweisprüfer bestätigt. Fünf Behauptungen führt das Kernpaket ausdrücklich als offen. Sieben weitere Sätze liegen als Kandidat vor, noch nicht im Hauptstand. Höchstens drei Axiome werden gebraucht, die üblichen der klassischen Mathematik. Und null dieser Sätze sagen etwas über die Natur."),
    "tiefe": (fig_tiefe, "IceCube im Maßstab. Die Sensoren hängen zwischen 1450 und 2450 Metern Tiefe in einem Eispanzer von rund 2800 Metern; der Eiffelturm an der Oberfläche zum Vergleich.",
              "Eine Grafik zeigt einen Schnitt durch das Eis am Südpol. Oben an der Oberfläche steht zum Vergleich der Eiffelturm, winzig. Tief darunter, zwischen eintausendvierhundertfünfzig und zweitausendvierhundertfünfzig Metern, hängen die Sensoren an ihren Kabeln. Noch tiefer, bei rund zweitausendachthundert Metern, beginnt der Fels."),
    "zeit": (lambda: ZEIT, "Zwei Jahrhunderte auf einen Blick: vom berechenbaren Uhrwerk über das blaue Leuchten bis zur Beweiskette dieses Jahres.",
             "Eine Zeitleiste führt durch zwei Jahrhunderte. Achtzehnhundertvierzehn: Laplace beschreibt das Universum als berechenbares Uhrwerk. Achtzehnhundertfünfundsechzig: Maxwell erkennt das Licht als elektromagnetische Welle. Neunzehnhundertvierunddreißig: Tscherenkow entdeckt das blaue Leuchten. Neunzehnhundertvierundsechzig: Bell ersinnt seinen Test auf verborgene Ursachen. Neunzehnhundertachtundsechzig: Kubrick und Clarke stellen den Monolithen auf. Neunzehnhundertachtundachtzig: Halzen schlägt das Eis als Detektor vor. Zweitausendzehn ist er fertig, zweitausenddreizehn sieht er die ersten Neutrinos aus dem fernen All. Zweitausendsechsundzwanzig folgt der Nobelpreis. Und zweitausendsiebenundzwanzig die Beweiskette dieses Projekts."),
    "stufen": (None, "Vier Stufen der Gewissheit, wie das Projekt sie für die These selbst angibt (Physik-Release vom 22. Dezember 2026).",
               "Eine Grafik ist eine Treppe mit vier Stufen. Unten: gemessen, aber nur in einer virtuellen Welt. Darüber: gedeutet, als Analogie. Dann: abgeleitet, unter Voraussetzungen. Und ganz oben, noch unbetreten: in der Natur geprüft."),
}
STUFEN = '''<ol class="stufen"><li><b>Offen</b><span>Gilt es in der Natur? Das entscheidet nur das Experiment.</span></li>
<li><b>Abgeleitet</b><span>Schranken des Kausaldiamanten, unter Voraussetzungen; nicht unabhängig nachgerechnet.</span></li>
<li><b>Gedeutet</b><span>Die Ähnlichkeit zur Quantenmessung ist eine Analogie, kein Nachweis.</span></li>
<li><b>Gemessen</b><span>Nur in einer virtuellen, deterministischen Rechenwelt, von außen nachgeprüft.</span></li></ol>'''

SOURCES = [
    ("Wikipedia (englisch): „Monolith (Space Odyssey)“, gespeicherte Fassung vom 25. Juli 2026. Nachbau an der École normale supérieure, Eigenschaften und Maße im Roman.", "https://en.wikipedia.org/wiki/Tycho_Magnetic_Anomaly"),
    ("chemie.de, 6. Oktober 2026: Nobelpreis für Physik 2026 an Francis Halzen; die Idee von 1988.", "https://www.chemie.de/news/1190021/nobelpreis-fuer-physik-2026-geht-an-francis-halzen-fuer-die-entdeckung-hochenergetischer-neutrinos-astrophysikalischen-ursprungs.html"),
    ("Stuttgarter Zeitung/dpa, 6. Oktober 2026: Begründung des Preises.", "https://www.stuttgarter-zeitung.de/panorama/geisterteilchen-forschung-physik-nobelpreis-geht-an-wissenschaftler-aus-den-usa-79538067.html"),
    ("QIK-VRT, Physik-Release vom 22. Dezember 2026: Ansprüche A1 bis A4 mit ihren Evidenzklassen.", "https://github.com/ingolf-lohmann/qik-vrt/blob/main/docs/QIKVRT_PHYSICS_RELEASE_20261222.md"),
    ("QIK-VRT, Arbeitsauftrag #1082 mit Prüf-, Audit- und Integrationsbelegen, Stand 1. Januar 2027: Sätze PCI_T08 bis PCI_T16 und PCI_T20 bis PCI_T24 im Hauptstand (zuletzt Pull Request #1092), PCI_T17 bis PCI_T19 als Kandidat.", "https://github.com/ingolf-lohmann/qik-vrt/issues/1082"),
    ("QIK-VRT, Zeitsynchronisation und Eigenzeit: Größenordnungen, Grenzen heutiger Rechneruhren und geplante Schritte.", "https://github.com/ingolf-lohmann/qik-vrt/blob/main/docs/QIKVRT_TIME_SYNCHRONIZATION.md"),
    ("arXiv:2606.06773 (Juni 2026): geplanter Baubeginn und Größe von IceCube-Gen2.", "https://arxiv.org/pdf/2606.06773"),
    ("arXiv:2606.30764 (Juni 2026): Ausbaustand des Teleskops im Baikalsee.", "https://arxiv.org/pdf/2606.30764"),
]
LIT = [
    ("Laplace, P.-S. (1814): Essai philosophique sur les probabilités. Paris: Courcier.", "", False),
    ("Maxwell, J. C. (1865): A Dynamical Theory of the Electromagnetic Field. Philosophical Transactions of the Royal Society of London 155, 459–512.", "", False),
    ("Čerenkov, P. A. (1934): Sichtbares Leuchten reiner Flüssigkeiten unter Gammastrahlung (russisch). Doklady Akademii Nauk SSSR 2 (8), 451.", "", True),
    ("Frank, I.; Tamm, I. (1937): Coherent Visible Radiation of Fast Electrons Passing Through Matter. Comptes Rendus de l’Académie des Sciences de l’URSS 14, 109.", "", True),
    ("Bell, J. S. (1964): On the Einstein Podolsky Rosen Paradox. Physics Physique Fizika 1 (3), 195–200.", "https://doi.org/10.1103/PhysicsPhysiqueFizika.1.195", True),
    ("Clarke, A. C. (1968): 2001: A Space Odyssey. London: Hutchinson.", "", False),
    ("IceCube Collaboration (2013): Evidence for High-Energy Extraterrestrial Neutrinos at the IceCube Detector. Science 342, 1242856.", "https://doi.org/10.1126/science.1242856", True),
    ("Hossenfelder, S.; Palmer, T. (2020): Rethinking Superdeterminism. Frontiers in Physics 8, 139.", "https://doi.org/10.3389/fphy.2020.00139", True),
]
LIT_NOTE = ("Die mit Stern versehenen Angaben wurden am 1. Januar 2027 per Websuche gegen Verlags-, Register- und Archivseiten geprüft; gelesen wurden die Arbeiten dafür nicht. "
            "Die Angaben ohne Stern stammen aus dem Gedächtnis des Sprachmodells.")
SOURCE_NOTE = ("Die Angaben zu Laplace, Maxwell und Bell, zu den Kennzahlen von IceCube, zur Eisdicke am Südpol, zur Zahl der Sonnenneutrinos, zur Planck-Länge und zum Gang der Satellitenuhren sind "
               "Lehrbuchwissen und stammen aus dem Gedächtnis des Sprachmodells; sie wurden für diesen Text nicht einzeln nachgeschlagen.")
SPOKEN_SOURCES = ("Zu den Quellen. Die Angaben zum Monolithen und zum Nachbau in Paris stammen aus der englischen Wikipedia, in einer gespeicherten Fassung vom Juli zweitausendsechsundzwanzig. "
                  "Die Angaben zum Nobelpreis stammen aus Berichten von chemie Punkt D E und der Stuttgarter Zeitung vom sechsten Oktober zweitausendsechsundzwanzig. "
                  "Die Evidenzklassen der These stehen im Physik-Release des Projekts vom zweiundzwanzigsten Dezember zweitausendsechsundzwanzig. "
                  "Die Beweiskette und ihr Stand stehen im Arbeitsauftrag eintausendzweiundachtzig des Projekts. Die Ausbaupläne der Teleskope stammen aus zwei Fachaufsätzen vom Juni zweitausendsechsundzwanzig. "
                  "Die Fachliteratur, von Laplace über Bell bis zur ersten Messung im Eis, ist in der Lesefassung einzeln aufgeführt. "
                  "Alles Übrige ist Lehrbuchwissen aus dem Gedächtnis des Sprachmodells und wurde für diesen Text nicht einzeln nachgeschlagen.")

SAY = [("École normale supérieure", "Ekoll normal Süperiör"), ("Stanley Kubricks", "Kubricks"), ("Südpol", "Süd-Pol"), ("Kubikkilometer", "Kubik-Kilometer"), ("Monolith", "Monolieth"), ("Arthur C. Clarke", "Arthur Klark"), ("Clarkes", "Klarks"),
       ("James Clerk Maxwell", "Dschejms Klark Mäxwell"), ("Francis Halzen", "Frännsis Halsen"), ("Halzen", "Halsen"), ("IceCube", "Eiskjuhb"), ("Baikalsee", "Baikal-See"), ("Pierre-Simon Laplace", "Pjär Simong Laplass"), ("Laplace", "Laplass"), ("John Bell", "Dschonn Bell"), ("Fassung 1.1", "Fassung eins Punkt eins"), ("makellose", "makel-lose"), ("Eiffelturm", "Eiffel-Turm"), ("zu ungenau", "zu un-genau"), ("Quantenphysik", "Quanten-Physik"), ("Quantenwelt", "Quanten-Welt"), ("Widerlegt ist es nicht", "Wiederlegt ist es nicht"), ("winzig.", "ganz klein."), ("Tycho", "Tücho"),
       ("Princeton", "Prinnsten"), ("QIK-VRT", "Ku I Ka, Vau Er Te"), ("Claude", "Klohd"), ("4,5", "vier Komma fünf"), ("8,8", "acht Komma acht"),
       ("86 Kabelsträngen", "sechsundachtzig Kabelsträngen"), ("41 Grad", "einundvierzig Grad")]

VAR = re.compile(r"\{\{(.*?)\|(.*?)\}\}")
shown = lambda s: VAR.sub(r"\1", s)
spoken = lambda s: VAR.sub(r"\2", s)
esc = lambda s: html.escape(s, quote=False)

def blocks():
    for raw in (HERE / "artikel.txt").read_text(encoding="utf-8").split("\n\n"):
        b = raw.strip()
        if b.startswith("@fig "): yield "fig", b[5:]
        elif b.startswith("## "): yield "h2", b[3:]
        elif b.startswith("> "): yield "quote", b[2:]
        elif b: yield "p", b

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family=Archivo+Narrow:wght@400;600&'
         'family=Bodoni+Moda:ital,opsz,wght@0,6..96,400;1,6..96,400&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap" rel="stylesheet">')
BASE = ''':root{--paper:#f2f4f3;--ink:#131820;--muted:#566070;--rule:#c9ced3;--blue:#1b4f94;--glow:#2f7fe0;--ice:#e3edf4;
--display:"Bodoni Moda","Didot",Georgia,serif;--body:"Source Serif 4","Iowan Old Style",Georgia,serif;--label:"Archivo Narrow","Arial Narrow",Arial,sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--paper:#0c1016;--ink:#e6e9ee;--muted:#98a2b0;--rule:#2b323c;--blue:#86b6f2;--glow:#5aa7ff;--ice:#111a24;color-scheme:dark}}
:root[data-theme="dark"]{--paper:#0c1016;--ink:#e6e9ee;--muted:#98a2b0;--rule:#2b323c;--blue:#86b6f2;--glow:#5aa7ff;--ice:#111a24;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:400 1.125rem/1.65 var(--body)}
main{max-width:34rem;margin:0 auto;padding:2rem 1.25rem 4rem}
.eyebrow{font:600 .78rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:0 0 1rem}
h1{font:400 clamp(2.4rem,10vw,3.6rem)/1 var(--display);margin:0 0 1rem;text-wrap:balance}h1 em{font-style:italic}
h2{font:400 1.7rem/1.12 var(--display);margin:2.6rem 0 .9rem;text-wrap:balance}p{margin:0 0 1.05em}
.lead{font:400 1.3rem/1.42 var(--body);margin:0 0 1rem}.by{font:400 .92rem/1.45 var(--label);color:var(--muted);margin:0 0 1.6rem}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}'''
GLOSS = '''figure{margin:2rem 0;padding:0}figure svg{display:block;width:100%;height:auto}figcaption{font:400 .9rem/1.42 var(--label);color:var(--muted);border-top:1px solid var(--rule);padding-top:.55rem;margin-top:.6rem}
figure.hero{margin:0 0 1.4rem}.first::first-letter{font:400 4.4rem/.82 var(--display);float:left;padding:.28rem .5rem 0 0;color:var(--blue)}
blockquote{margin:2rem 0;padding:1rem 0;border-top:3px solid var(--ink);border-bottom:1px solid var(--rule);font:italic 400 1.55rem/1.22 var(--display);text-wrap:balance}
.lab{font:400 10.5px var(--label);fill:var(--muted)}.num{font:400 20px var(--display);fill:var(--ink)}.num.s{font-size:14px}
.halo{fill:var(--rule);opacity:.45}.rim{fill:none;stroke:var(--blue);stroke-width:1}.dim{fill:none;stroke:var(--muted);stroke-width:1}
.ray path{stroke:#e0a91a;stroke-width:1.6;fill:none;stroke-linecap:round}.wave path,.arrow path{stroke:var(--glow);stroke-width:1.8;fill:none;stroke-linecap:round;stroke-linejoin:round}
.band{fill:var(--rule)}.wline{fill:none;stroke:var(--ink);stroke-width:1.1;opacity:.55}.wline.b{stroke:var(--blue);stroke-width:1.8;opacity:1}
.full{fill:var(--glow)}.hollow{fill:var(--paper);stroke:var(--glow);stroke-width:2}.cell{fill:#e0a91a;fill-opacity:.28;stroke:var(--ink);stroke-width:1}.grid{stroke:var(--muted);stroke-width:.7;fill:none;opacity:.7}.src{fill:var(--ink)}
.ice{fill:var(--ice)}.cone{fill:var(--glow);fill-opacity:.22}.dom{fill:var(--muted)}.hit{fill:var(--glow)}.track{stroke:var(--ink);stroke-width:1.4;stroke-dasharray:5 4;fill:none}.front{fill:none;stroke:var(--glow);stroke-width:.9;opacity:.75}.lab.h{paint-order:stroke;stroke:var(--ice);stroke-width:3.5px;stroke-linejoin:round}
.stufen{list-style:none;margin:0;padding:0}.stufen li{border-left:3px solid var(--blue);padding:.55rem 0 .55rem .9rem;margin:0 0 .4rem;background:color-mix(in srgb,var(--blue) 7%,transparent)}
.stufen li:nth-child(1){margin-left:4.5rem;border-left-style:dashed;background:none}.stufen li:nth-child(2){margin-left:3rem}.stufen li:nth-child(3){margin-left:1.5rem}
.stufen b{display:block;font:600 .8rem/1.2 var(--label);letter-spacing:.12em;text-transform:uppercase;color:var(--blue)}.stufen span{font-size:.98rem;line-height:1.4;display:block}
.facts{border-top:3px solid var(--ink);border-bottom:1px solid var(--rule);margin:2.2rem 0;padding:1rem 0 .4rem}.facts h3{font:600 .78rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:0 0 .8rem}
.facts dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:.35rem 1rem;font-size:1rem;line-height:1.4}.facts dt{font:400 1.5rem/1 var(--display);text-align:right;white-space:nowrap}.facts dd{margin:0;align-self:center}
.src-list{font:400 .92rem/1.45 var(--label);color:var(--muted);padding-left:1.1rem}.src-list li{margin:0 0 .5rem}a{color:var(--blue)}.note{font:400 .92rem/1.45 var(--label);color:var(--muted)}'''
GLOSS += '''
body{counter-reset:sec fig}main{max-width:36rem}
.cover{position:relative;background:#04060b;color:#eef2f7;overflow:hidden}.cover svg{display:block;width:100%;height:min(92vh,46rem);min-height:30rem}
.cover .scrim{position:absolute;left:0;right:0;bottom:0;height:62%;background:linear-gradient(rgba(4,6,11,0),rgba(4,6,11,.88) 42%,rgba(4,6,11,.96))}.cover .in{position:absolute;left:0;right:0;bottom:0;padding:1.4rem 1.25rem 1.6rem;max-width:38rem;margin:0 auto}
.cover .eyebrow{color:#8fc1ff}.cover h1{color:#fff;font-size:clamp(2.7rem,11vw,4.6rem);margin:0 0 .9rem}.cover .lead{color:#dfe7f2;font-size:1.22rem;margin:0 0 .8rem}.cover .by{color:#a9b6c8;margin:0}
.abstract{border-top:3px solid var(--ink);border-bottom:1px solid var(--rule);padding:1rem 0 .5rem;margin:0 0 2rem;font-size:1.02rem;line-height:1.5}
.abstract h3,.end h3{font:600 .78rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:0 0 .7rem}.kw{font:400 .92rem/1.45 var(--label);color:var(--muted)}
h2{counter-increment:sec;margin-top:3.2rem;padding-top:1rem;border-top:1px solid var(--rule)}h2::before{content:counter(sec,decimal-leading-zero);display:block;font:400 .95rem/1 var(--label);letter-spacing:.18em;color:var(--blue);margin:0 0 .55rem}
h2.plain{counter-increment:none}h2.plain::before{content:none}
figure:not(.hero){background:color-mix(in srgb,var(--ink) 3.5%,transparent);border-radius:6px;padding:1rem 1rem .8rem;margin:2.2rem 0}
figure:not(.hero) figcaption::before{counter-increment:fig;content:"Abb. " counter(fig);font-weight:600;color:var(--ink);margin-right:.5em}
blockquote{border:0;text-align:center;font-size:1.75rem;line-height:1.18;padding:1.4rem .5rem;margin:2.4rem 0;position:relative}blockquote::before{content:"";display:block;width:3rem;height:3px;background:var(--blue);margin:0 auto 1.1rem}
.prog{display:grid;grid-template-columns:auto 1fr;gap:.2rem 1rem;margin:0 0 1.1rem;padding:1rem 1rem .9rem;border-left:3px solid var(--blue);background:color-mix(in srgb,var(--blue) 6%,transparent);border-radius:0 6px 6px 0}
.prog .n{font:400 2.6rem/.9 var(--display);color:var(--blue);grid-row:span 2}.prog p{margin:0;font-size:1.04rem;line-height:1.5}.prog .test{font:400 .95rem/1.4 var(--label);color:var(--muted);margin-top:.35rem}.prog .test b{color:var(--ink);letter-spacing:.06em;text-transform:uppercase;font-size:.78rem}
.zeit{list-style:none;margin:0;padding:0 0 0 .2rem;border-left:2px solid var(--blue)}.zeit li{position:relative;padding:.1rem 0 .7rem 1.1rem;display:grid;grid-template-columns:3.4rem 1fr;gap:.6rem;font-size:1rem;line-height:1.35}
.zeit li::before{content:"";position:absolute;left:-.42rem;top:.42rem;width:.62rem;height:.62rem;border-radius:50%;background:var(--paper);border:2px solid var(--blue)}.zeit time{font:400 1.25rem/1.1 var(--display)}
.tower{fill:none;stroke:var(--ink);stroke-width:1.2;stroke-linejoin:round}
.end{border-top:3px solid var(--ink);margin-top:3rem;padding-top:1rem}.end p{font:400 .93rem/1.5 var(--label);color:var(--muted);margin:0 0 .8rem}.end p b{color:var(--ink)}
@page{size:A4;margin:17mm 16mm 18mm}@page:first{margin:0}
@media print{:root{--paper:#fff}body{font-size:11pt;line-height:1.55}main{max-width:140mm;margin:0 auto;padding:0}.cover svg{height:297mm;min-height:0}.cover .in{padding:0 18mm 24mm;max-width:none}.cover{break-after:page;print-color-adjust:exact;-webkit-print-color-adjust:exact}
figure,blockquote,.prog,.facts,.abstract,.zeit li{break-inside:avoid}h2{break-after:avoid;break-inside:avoid}h2+p{break-before:avoid}p{orphans:3;widows:3}figure:not(.hero),.prog{print-color-adjust:exact;-webkit-print-color-adjust:exact}a{color:inherit;text-decoration:none}}'''
PLAYER = '''.player{margin:1.6rem 0 2.2rem;padding:1rem 0;border-top:3px solid var(--ink);border-bottom:1px solid var(--rule)}
.player p{font:400 .92rem/1.45 var(--label);color:var(--muted);margin:.6rem 0 0}audio{width:100%;display:block}'''
FACTS = '''<aside class="facts"><h3>IceCube in Zahlen</h3><dl><dt>1 km³</dt><dd>Eis dienen als Detektor</dd><dt>5160</dt><dd>Lichtsensoren an 86 Kabelsträngen</dd>
<dt>1450–2450 m</dt><dd>Tiefe unter der Oberfläche am Südpol</dd><dt>41°</dt><dd>Winkel des Tscherenkow-Lichts zur Flugbahn im Eis</dd><dt>1934</dt><dd>entdeckt Pawel Tscherenkow das blaue Leuchten</dd></dl></aside>'''

def page(title, search, css, body, before=""):
    return (f'<!DOCTYPE html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>{esc(title)}</title>\n'
            f'<meta name="claude:search" content="{html.escape(search)}">\n{FONTS}\n<style>\n{css}\n</style>\n</head>\n<body>\n{before}<main>\n{body}\n</main>\n</body>\n</html>\n')

ABSTRACT = 'Der schwarze Monolith aus dem Film „2001: Odyssee im Weltraum“ ist in der Romanvorlage ein physikalischer Körper: Man findet ihn über sein Magnetfeld, und er antwortet auf Licht mit einem Funksignal. Der Essay nimmt dieses Bild als Ausgangspunkt für eine wirkliche Geschichte: das Neutrino-Observatorium IceCube, das einen Kubikkilometer Eis zum Detektor macht und mit dem Tscherenkow-Licht etwas Unsichtbares über seine Wirkung belegt. Er erklärt, warum dieses Licht Einsteins Grenze nicht verletzt, was Superdeterminismus bedeutet und was es heißt, ein superdeterministisches System in Software zu bauen. Im zweiten Teil berichtet er über eine maschinell geprüfte Beweiskette des Projekts QIK-VRT vom 1. Januar 2027: wann eine Aufzeichnung alles erfasst, was für die Zukunft zählt, warum Erhaltung dafür nicht genügt, und dass die Quittungen des eigenen Modells genau dann vollständig sind, wenn sie binden, was eine Wirkung getan hat. Sechs Prognosen mit Prüfsteinen schließen den Text. Bewiesene Mathematik, Messung, Deutung und offene Vermutung sind durchgehend getrennt.'
KEYWORDS = 'Tscherenkow-Strahlung, IceCube, Neutrinoastronomie, Nobelpreis für Physik 2026, Superdeterminismus, Kausalität, Kausaldiamant, Planck-Skala, Erfassungsvollständigkeit, formale Verifikation, Lean, QIK-VRT, 2001: Odyssee im Weltraum'
ORDINALS = ("Erstens,", "Zweitens,", "Drittens,", "Viertens,", "Fünftens,", "Sechstens,")

def forecast(text):
    n = next(i for i, o in enumerate(ORDINALS, 1) if text.startswith(o))
    m = re.search(r"(Falsch ist (?:sie|die Prognose), wenn[^.]*\.|Offen ist nur, [^.]*\.)", text)
    body, test = (text[:m.start()] + text[m.end():], m.group(1)) if m else (text, "")
    return (f'<div class="prog"><span class="n">{n}</span><p>{esc(body.strip())}</p>' + (f'<p class="test"><b>Prüfstein</b> {esc(test)}</p>' if test else "") + "</div>")

def reading(minutes_word):
    cover = (f'<header class="cover">{fig_cover()}<div class="scrim"></div><div class="in"><p class="eyebrow">Physik · Essay</p><h1>Der Monolith und das <em>blaue Licht</em></h1>'
             f'<p class="lead">{esc(LEAD)}</p><p class="by">{esc(BYLINE)}</p></div></header>\n')
    out = [f'<section class="abstract"><h3>Zusammenfassung</h3><p>{esc(ABSTRACT)}</p><p class="kw"><b>Schlagwörter:</b> {esc(KEYWORDS)}</p></section>']
    first = True
    for kind, text in blocks():
        if kind == "fig":
            draw, caption, _ = FIGS[text]
            inner = STUFEN if draw is None else draw()
            if text == "titel": continue                                   # the cover carries the picture now
            out.append(f'<figure>{inner}' + (f"<figcaption>{esc(caption)}</figcaption>" if caption else "") + "</figure>")
        elif kind == "h2":
            out.append(f"<h2>{esc(shown(text))}</h2>")
            if text.startswith("Das blaue Leuchten"): out.insert(len(out) - 1, FACTS)
        elif kind == "quote": out.append(f"<blockquote>{esc(shown(text))}</blockquote>")
        elif text.startswith(ORDINALS): out.append(forecast(shown(text)))
        else:
            out.append(f'<p{" class=\"first\"" if first else ""}>{esc(shown(text))}</p>'); first = False
    out.append("<h2 class=\"plain\">Quellen</h2>\n<ol class=\"src-list\">" + "".join(f'<li>{esc(t)} <a href="{u}">Link</a></li>' for t, u in SOURCES) + f"</ol>\n<p class=\"note\">{esc(SOURCE_NOTE)}</p>"
               + "\n<h2 class=\"plain\">Literatur</h2>\n<ol class=\"src-list\">" + "".join(f'<li>{esc(t)}{" *" if ok else ""}' + (f' <a href="{u}">DOI</a>' if u else "") + "</li>" for t, u, ok in LIT)
               + f"</ol>\n<p class=\"note\">{esc(LIT_NOTE)}</p>")
    out.append('<section class="end"><h3>Angaben zur Veröffentlichung</h3>'
               '<p><b>Zitiervorschlag:</b> Lohmann, Ingolf (2027): Der Monolith und das blaue Licht. Wie man belegt, was niemand sehen kann. Essay, Version 1.0.0 vom 1. Januar 2027.</p>'
               '<p><b>Mitwirkung und Herkunft:</b> Idee, Thesen und Auftrag stammen von Ingolf Lohmann. Den Text hat Claude, ein KI-Sprachmodell von Anthropic, nach seinen Vorgaben ausformuliert; die Grafiken hat Claude gezeichnet. '
               'Die Beweise hat der Beweisprüfer Lean 4.19.0 geprüft, die Tonspur der Hörfassung ist synthetisch erzeugt (Piper, Stimme Thorsten).</p>'
               '<p><b>Daten und Code:</b> Beweise, Prüfläufe und Belege liegen im Repository ingolf-lohmann/qik-vrt auf GitHub, Arbeitsauftrag #1082.</p>'
               '<p><b>Rechte:</b> © 2027 Ingolf Lohmann. Vorgesehene Lizenz: CC BY-NC-ND 4.0, wie beim Essay vom 29. Dezember 2026. Aus dem besprochenen Film sind keine Bilder enthalten.</p></section>')
    out.append('<p class="note">Die Grafiken sind für diesen Text gezeichnet und schematisch, nicht maßstäblich. Es gibt auch eine <a href="https://claude.ai/artifact/53oCx7VpV5vmD9SgNxvn9G">Hörfassung</a>, vorgelesen in rund MINUTENWORT Minuten.</p>')
    return page(TITLE, "Magazin-Essay über den Monolithen aus 2001: Odyssee im Weltraum, das Neutrino-Observatorium IceCube, Tscherenkow-Strahlung und den Physik-Nobelpreis 2026. "
                "Eine Leseseite mit gezeichneten Grafiken zum elektromagnetischen Spektrum, zu den Quadratzahlen 1, 4, 9 und zum Lichtkegel im Eis. Wissenschaftsreportage, Feature, Lesefassung.", BASE + "\n" + GLOSS, "\n".join(out).replace("MINUTENWORT", minutes_word), before=cover)

def listening(minutes):
    say, out = [TITLE + ".", LEAD_SPOKEN, BYLINE_SPOKEN + " Hörfassung. Die Grafiken der Lesefassung sind hier in Worten beschrieben."], []
    out += ['<p class="eyebrow">Hörfassung</p>', '<h1>Der Monolith und das <em>blaue Licht</em></h1>',
            f'<div class="player">\n<audio controls preload="metadata" src="hoerfassung.mp3"></audio>\n<p>Aufnahme mit einer synthetischen Stimme (Piper, Stimme „Thorsten“), rund {minutes} Minuten. '
            'Der Text darunter ist derselbe und lässt sich auch von der Vorlesefunktion Ihres Geräts lesen.</p>\n</div>',
            f"<p>{esc(LEAD_SPOKEN)}</p>", f"<p>{esc(BYLINE_SPOKEN.replace('K I Sprachmodell', 'KI-Sprachmodell'))} Hörfassung. Die Grafiken der Lesefassung sind hier in Worten beschrieben.</p>"]
    for kind, text in blocks():
        if kind == "quote": continue                                   # a pull quote repeats a sentence; the ear needs it once
        if kind == "fig": text = FIGS[text][2]
        text = spoken(text)
        out.append(f"<h2>{esc(text)}</h2>" if kind == "h2" else f"<p>{esc(text)}</p>")
        say.append(("## " if kind == "h2" else "") + text)
    out += ["<h2>Quellen</h2>", f"<p>{esc(SPOKEN_SOURCES.replace('chemie Punkt D E', 'chemie.de'))}</p>"]
    say += ["## Quellen", SPOKEN_SOURCES, "Das war: " + TITLE + "."]
    for a, b in SAY: say = [s.replace(a, b) for s in say]
    (OUT / "tts.json").write_text(json.dumps(say, ensure_ascii=False, indent=0), encoding="utf-8")
    return page(TITLE + " – Hörfassung", "Hörfassung des Essays Der Monolith und das blaue Licht. Oben ein Player mit der vorgelesenen Aufnahme, darunter der vollständige Text zum Vorlesen, "
                "in dem die Grafiken und Quellen in Worten beschrieben sind. Schlichte Leseseite, Audiofassung, Vorlesetext.", BASE + "\n" + PLAYER, "\n".join(out))

if __name__ == "__main__":
    minutes = sys.argv[1] if len(sys.argv) > 1 else "…"
    for d in ("lesefassung", "hoerfassung"): (OUT / d).mkdir(parents=True, exist_ok=True)
    words = {"11": "elf", "15": "fünfzehn", "16": "sechzehn", "17": "siebzehn", "18": "achtzehn", "19": "neunzehn", "20": "zwanzig", "21": "einundzwanzig", "22": "zweiundzwanzig", "23": "dreiundzwanzig", "24": "vierundzwanzig", "25": "fünfundzwanzig"}
    (OUT / "lesefassung/index.html").write_text(reading(words.get(minutes, minutes)), encoding="utf-8")
    (OUT / "hoerfassung/index.html").write_text(listening(minutes), encoding="utf-8")
    words = sum(len(shown(t).split()) for k, t in blocks() if k in ("p", "h2"))
    print("built; article words:", words, "| spoken paragraphs:", len(json.loads((OUT / "tts.json").read_text(encoding="utf-8"))))
