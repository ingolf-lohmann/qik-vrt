#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2027 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
"""Reading version of "Was trägt und was bleibt": text, drawings and references of this package, built and measured with
tools/qikvrt_essay_revision.py. kopf.html holds the style and the embedded fonts of the essay series.
Usage: seite.py MINUTES_WORD"""
import base64, html, importlib.util, pathlib, re, sys

HERE = pathlib.Path(__file__).resolve().parent
PACKAGE, ROOT = HERE.parent, HERE.parents[3]
TITLE = "Was trägt und was bleibt"
VERSION = "1.0.0"
esc = lambda s: html.escape(s, quote=False)
pic = lambda n: "data:image/jpeg;base64," + base64.b64encode((HERE / "bilder" / (n + ".jpg")).read_bytes()).decode()

COVER = (f'<header class="cover"><svg viewBox="0 0 360 440" preserveAspectRatio="xMidYMin slice" role="img" aria-label="Ein dunkler Stein liegt in einem Strom. Links ist das Wasser blau, hinter dem Stein leuchtet es golden; der Stein bleibt, wie er ist.">'
         f'<image href="{pic("titel")}" x="0" y="0" width="360" height="440" preserveAspectRatio="xMidYMin slice"/></svg><div class="scrim"></div><div class="in">'
         '<p class="eyebrow">Wissenschaft · Essay</p><h1>Was trägt und was <em>bleibt</em></h1><p class="lead">Retter, Medien und Katalysatoren: drei einfache Beobachtungen und der weite Weg vom Seil im Wasser bis zur kleinsten Skala der Physik.</p>'
         '<p class="by">Idee und Thesen: Ingolf Lohmann. Ausformuliert von Claude, einem KI-Sprachmodell. 2. Januar 2027.</p></div></header>')

ABSTRACT = ("Drei alltägliche Beobachtungen führen bis an den Rand der Physik: Retten braucht eine Verbindung, Nachrichten brauchen einen Träger, und manches löst Veränderung aus, ohne sich selbst zu verändern. "
  "Der Essay folgt diesen Gedanken von Ingolf Lohmann durch viele Wissensgebiete und hält sie an die Forschung: Ameisen, Ratten und Überwachungskameras, Herzmassage und Seerecht, Nachrichtentechnik und soziale Netze, Enzyme, Ökologie und Buchdruck. "
  "Am Ende steht ein kühner Satz: Jedes Element der Planck-Skala sei ein Katalysator. Ein Beweisprüfer hat ihn untersucht. Der Satz folgt aus zwei benannten Annahmen; ohne sie folgt er nicht. Ob sie in der Natur gelten, ist offen. "
  "Drei Fragen verbinden die Gebiete: Was trägt, was löst aus, und was bleibt dabei gleich? Belegtes Wissen, Thesen des Autors und offene Fragen sind durchgehend getrennt.")
KEYWORDS = "Hilfeverhalten, Wiederbelebung, Seerecht, Empathie, Medium, Schall, Informationstheorie, soziale Netzwerke, Falschmeldungen, Katalyse, Autokatalyse, Enzyme, Schlüsselart, Buchdruck, Mensch und KI, Planck-Skala, minimale Länge, Quantengravitation, formale Verifikation, Lean, QIK-VRT"

def scene(name, alt, caption): return f'<figure><img src="{pic(name)}" alt="{esc(alt)}"><figcaption>{esc(caption)}</figcaption></figure>'
def draw(box, alt, body, caption): return f'<figure><svg viewBox="0 0 360 {box}" role="img" aria-label="{esc(alt)}">{body}</svg><figcaption>{esc(caption)}</figcaption></figure>'
SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789−")
raised = lambda s: re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+", lambda m: f'<tspan dy="-5" font-size="70%">{m[0].translate(SUP)}</tspan><tspan dy="5">&#8203;</tspan>', s)
def t(x, y, s, k="lab", a="middle", extra=""): return f'<text x="{x}" y="{y}" class="{k}" text-anchor="{a}"{extra}>{raised(esc(s))}</text>'

def dots():
    b = ''.join(f'<circle cx="{36+i*32}" cy="46" r="11" class="{"hit" if i < 9 else "band"}"/>' for i in range(10))
    return draw(104, "Zehn Kreise, neun davon leuchten: In neun von zehn Konflikten griff mindestens ein Umstehender ein.", b + t(180, 90, "219 gefilmte Konflikte in drei Ländern", "num s"), "In neun von zehn Konflikten half mindestens ein Umstehender, meist waren es mehrere. Ausgewertet wurden Aufnahmen von Überwachungskameras aus Großbritannien, den Niederlanden und Südafrika.")
def sound():
    b, y = "", 30
    for name, v, w in (("Luft", "343 m/s", 343), ("Süßwasser", "1480 m/s", 1480), ("Leerer Raum", "kein Schall", 0)):
        L = w / 1480 * 190
        b += t(92, y + 5, name, "num s", "end") + (f'<rect x="104" y="{y-9}" width="{L:.0f}" height="18" rx="3" class="hit"/>' if w else f'<path d="M104 {y}H294" class="dim" stroke-dasharray="3 5"/>') + t(104 + L + 8 if w and w < 1400 else (302 if w else 199), y + 4 if w else y - 8, v, "lab", "start" if w else "middle")
        y += 42
    return draw(136, "Balken: Schall läuft in Luft mit 343 und in Süßwasser mit 1480 Metern in der Sekunde; im leeren Raum läuft er nicht.", b, "Dieselbe Stimme, drei Träger: Geschwindigkeit des Schalls bei 20 Grad Celsius. Wo kein Medium ist, kommt nichts an.")
def heart():
    b = ""
    for y, name, v, k in ((32, "jemand drückt", 10.5, "hit"), (74, "niemand drückt", 4.0, "band")):
        b += t(128, y + 5, name, "num s", "end") + f'<rect x="140" y="{y-11}" width="{v*15:.0f}" height="22" rx="3" class="{k}"/>' + t(148 + v * 15, y + 5, f"{v:.1f} %".replace(".", ","), "num s", "start")
    return draw(104, "Zwei Balken: 10,5 Prozent überlebten 30 Tage, wenn vor dem Rettungswagen jemand drückte, 4,0 Prozent, wenn niemand drückte.", b, "Überleben nach 30 Tagen in Schweden, 1990 bis 2011, gut 30 000 von Umstehenden beobachtete Herzstillstände. Beobachtung, kein Versuch.")
def channel():
    b = ""
    for i, name in enumerate(("Quelle", "Sender", "Kanal", "Empfänger", "Ziel")):
        x = 8 + i * 71; b += f'<rect x="{x}" y="58" width="60" height="32" rx="5" class="{"cone" if i == 2 else "rim"}"/>' + t(x + 30, 78, name)
        if i < 4: b += f'<path d="M{x+60} 74H{x+70}M{x+66} 70L{x+70} 74L{x+66} 78" class="arw"/>'
    return draw(110, "Kette aus Quelle, Sender, Kanal, Empfänger und Ziel; in den Kanal wirkt von oben das Rauschen.", b + t(180, 18, "Rauschen", "num s") + '<path d="M180 26V54M175 48L180 55L185 48" class="arw" stroke-dasharray="3 3"/>', "Shannons Kette von 1948. Sie gilt für ein Telefon ebenso wie für zwei Menschen am Küchentisch; bei Menschen kommt hinzu, dass der Kanal mitdenkt.")
def ties():
    A = [(40, 40), (92, 26), (112, 74), (66, 104), (26, 82)]; B = [(320, 40), (268, 26), (248, 74), (294, 104), (334, 82)]
    b = "".join(f'<path d="M{p[0]} {p[1]}L{q[0]} {q[1]}" class="dim"/>' for G in (A, B) for i, p in enumerate(G) for q in G[i + 1:])
    b += '<path d="M112 74H248" class="arw" stroke-dasharray="6 5" style="stroke-width:2.4"/>' + "".join(f'<circle cx="{x}" cy="{y}" r="8" class="{"hit" if (x, y) in ((112, 74), (248, 74)) else "src"}"/>' for x, y in A + B)
    return draw(132, "Zwei dichte Gruppen von Menschen, verbunden durch eine einzige lose Bekanntschaft.", b + t(180, 62, "eine lose Bekanntschaft"), "Zwei Freundeskreise und ein schwacher Faden. Reißt er, erfährt der eine Kreis vom anderen nichts mehr. Schema.")
def hill():
    b = ('<path d="M24 176H340" class="dim"/><path d="M36 132C86 132 96 26 156 26C216 26 224 156 276 156H330" class="dim" stroke-dasharray="5 4" style="stroke-width:1.8"/>'
         '<path d="M36 132C84 132 104 96 150 96C204 96 218 156 276 156H330" class="arw" style="stroke-width:2.6"/><circle cx="48" cy="126" r="6" class="src"/><circle cx="316" cy="150" r="6" class="hit"/>'
         + t(156, 17, "ohne Katalysator") + t(150, 118, "mit Katalysator") + t(50, 152, "vorher") + t(312, 172, "nachher") + t(180, 194, "Verlauf der Reaktion"))
    return draw(202, "Zwei Wege über einen Berg: ohne Katalysator hoch, mit Katalysator niedrig. Anfang und Ende sind auf beiden Wegen gleich.", b, "Ein Katalysator öffnet einen niedrigeren Weg über denselben Berg. Start und Ziel bleiben, wo sie sind. Schema, nicht maßstäblich.")
def ladder():
    b = '<path d="M40 24V250" class="dim"/>'
    for y, size, name in ((30, "1 m", "ein Kind"), (72, "10⁻¹⁰ m", "ein Atom"), (106, "10⁻¹⁵ m", "ein Proton")):
        b += f'<circle cx="40" cy="{y}" r="6" class="src"/>' + t(58, y + 5, size, "num s", "start") + t(150, y + 5, name, "lab", "start")
    b += '<path d="M40 118V232" class="arw" stroke-dasharray="2 6"/>' + t(58, 176, "zwanzig Größenordnungen tiefer", "lab", "start")
    b += '<circle cx="40" cy="244" r="7" class="hit"/>' + t(58, 249, "10⁻³⁵ m", "num s", "start") + t(150, 249, "die Planck-Länge", "lab", "start")
    return draw(266, "Eine Leiter der Längen: ein Kind, ein Atom, ein Proton und zwanzig Größenordnungen darunter die Planck-Länge.", b, "Von einem Proton bis zur Planck-Länge ist es, in Zehnerschritten gezählt, weiter als von einem Kind bis zu einem Proton.")
def logic():
    b = ('<rect x="14" y="20" width="146" height="54" rx="6" class="rim"/><rect x="200" y="20" width="146" height="54" rx="6" class="rim"/>' + t(87, 43, "Ein Element ist", "num s") + t(87, 62, "einmal Katalysator", "num s") + t(273, 43, "Alle Elemente sind", "num s") + t(273, 62, "darin immer gleich", "num s")
         + t(180, 53, "und", "lab") + '<path d="M87 78V98H180M273 78V98H180M180 98V124" class="arw"/><path d="M174 117L180 125L186 117" class="arw"/>'
         '<rect x="52" y="130" width="256" height="54" rx="6" class="cone"/>' + t(180, 153, "Jedes Element war, ist und bleibt", "num s") + t(180, 172, "ein Katalysator", "num s") + t(180, 206, "Fehlt eine der beiden Annahmen, folgt der Satz nicht."))
    return draw(216, "Zwei Kästen mit Annahmen führen gemeinsam zu einem Kasten mit der Folgerung.", b, "Was der Beweisprüfer bestätigt hat: Aus beiden Annahmen zusammen folgt der Satz. Ob sie in der Natur zutreffen, sagt der Beweis nicht.")

def prog(n, text, test): return f'<div class="prog"><span class="n">{n}</span><p>{esc(text)}</p><p class="test"><b>Prüfstein</b> {esc(test)}</p></div>'
H = lambda s: ("h", s)
BODY = [
 "!first Am zweiten Tag des neuen Jahres sprach Ingolf Lohmann ein paar Sätze in sein Telefon. Es ging um den Umgang mit künstlicher Intelligenz und mit anderen Menschen. Es waren kurze Sätze, zusammen gut drei Minuten lang. Wer ihnen nachgeht, landet bei Ameisen und Überwachungskameras, bei einem Enzym und bei einem Gammablitz. Und am Ende bei der Frage, was ein Beweis leisten kann.",
 H("Ein Seil, zwei Hände"),
 "#seil",
 "„Der alles entscheidende Unterschied bei der Sortierung, die das Leben vollzieht“, sagt Lohmann, sei dieser:[Q1]",
 "> Die einen können was retten, und die anderen müssen gerettet werden.",
 "Man kann den Satz hart lesen, als Einteilung der Menschen in zwei Sorten. Man kann ihn auch genau lesen. Dann fallen zwei kleine Wörter auf: können und müssen. Retten ist eine Möglichkeit, und eine Möglichkeit kann man auslassen. Gerettet werden zu müssen sucht sich niemand aus.",
 "So gelesen sortiert das Leben weniger Menschen als Augenblicke. Jeder war einmal ein Säugling, den jemand getragen hat. Wer heute das Seil wirft, kann morgen im Wasser liegen. Und ein Seil hilft nur, wenn an beiden Enden jemand zugreift.",
 H("Neun von zehn"),
 "Ist Helfen die Ausnahme? Die Natur kennt es jedenfalls auch ohne Predigt. Forscher banden Wüstenameisen mit einem Nylonfaden im Sand fest. Nestgenossinnen gruben den Sand weg, zogen an den Beinen und bissen gezielt in den Faden, der die Gefangene hielt. Fremden Ameisen halfen sie nicht.[L3]",
 "Ratten lernten in einem Versuch, die Tür einer engen Röhre zu öffnen, in der ein Käfiggenosse saß. Leere Röhren ließen sie zu. Sie öffneten auch dann, wenn sie danach keinen Kontakt zu dem befreiten Tier bekamen.[L2] Die Autoren sehen darin Wurzeln der Empathie. Ob eine Ratte sich in eine andere hineinversetzt, ist damit nicht entschieden.",
 "Und wir? Lange galt als ausgemacht, dass Umstehende eher wegsehen, je mehr es sind. Ein Team um den Psychologen Richard Philpot hat nachgesehen, und zwar wörtlich: auf 219 Aufnahmen von Überwachungskameras aus drei Ländern. In neun von zehn Konflikten griff mindestens einer ein, meist mehrere. Je mehr Menschen dabei waren, desto wahrscheinlicher kam Hilfe.[L1]",
 "@dots",
 "Der Befund gilt für Streit auf offener Straße, nicht für jede Not. Aber er rückt Lohmanns Satz zurecht: Wer helfen kann, tut es öfter, als wir einander zutrauen.",
 H("Hände, die ein Herz ersetzen"),
 "Manchmal braucht es kein Seil, nur zwei Hände. Bleibt ein Herz stehen, fließt kein Blut mehr, und nach wenigen Minuten nimmt das Gehirn Schaden. Wer dann die Mitte des Brustkorbs fest und schnell drückt, 100 bis 120-mal in der Minute, pumpt von außen weiter.",
 "In Schweden haben Forscher mehr als 30 000 solche Fälle ausgewertet, die jemand miterlebt hatte. Drückte ein Mensch am Ort, bevor der Rettungswagen kam, lebten nach 30 Tagen noch 10,5 Prozent der Betroffenen. Drückte niemand, waren es 4,0 Prozent.[L8]",
 "@herz",
 "Die Zahlen sind beobachtet, nicht ausgelost. Wem früh geholfen wurde, der war im Schnitt auch etwas jünger. Auch wenn man solche Unterschiede herausrechnet, bleibt die Aussicht auf Überleben ungefähr doppelt so gut. Und trotzdem überlebten auch mit Hilfe die meisten nicht. Retten heißt nicht, dass es gelingt. Es heißt, dass es gelingen kann.",
 "Bemerkenswert ist, was die Helfer dabei sind. Sie heilen das Herz nicht. Sie überbrücken die Zeit, bis jemand kommt, der es kann. Für ein paar Minuten sind ihre Hände das Medium, durch das Leben weitergereicht wird. Lernen lässt sich das an einem Nachmittag. Wer in Deutschland die 112 wählt, bekommt es sogar am Telefon angesagt.",
 H("Die älteste Pflicht"),
 "Wer helfen kann, darf es auch lassen? Auf See gilt das seit langem nicht mehr. Ein Abkommen über die Bergung von 1910 verpflichtete jeden Kapitän, Menschen in Seenot beizustehen, selbst wenn es Feinde sind.[Q9] Das heutige Seerecht der Vereinten Nationen sagt es so: Jeder Staat muss seine Kapitäne verpflichten, jedem zu helfen, der auf See in Lebensgefahr angetroffen wird. Die Grenze ist die ernste Gefahr für das eigene Schiff und die eigenen Leute.[Q8]",
 "Zwei Dinge stecken in dieser Regel. Sie fragt nicht, wer im Wasser liegt. Und sie verlangt von niemandem, sich selbst zu opfern. Das deutsche Strafgesetzbuch denkt an Land ganz ähnlich. Wer bei einem Unglück nicht hilft, obwohl es nötig und ihm zuzumuten ist, macht sich strafbar.",
 "Lange vor den Paragrafen stand eine Geschichte. Im Evangelium des Lukas liegt ein Überfallener am Weg. Zwei angesehene Männer gehen vorbei. Ein Fremder aus Samarien bleibt stehen, verbindet die Wunden und bezahlt die Herberge. Gefragt war, wer mein Nächster sei. Die Erzählung dreht die Frage um: Der Nächste ist der, der hilft.",
 "So treffen sich Strafrecht, Seerecht und ein zweitausend Jahre alter Text in einem Punkt. Aus dem Können folgt ein Sollen, sobald ein anderer muss.",
 H("Was dazwischen liegt"),
 "#ufer",
 "Der zweite Gedanke beginnt mit einem Wort, das wir zu eng gebrauchen. Wer von Medien spreche, sagt Lohmann, der spreche nicht nur von Film, Funk, Büchern und Internet, sondern auch von Luft, Wasser und Lebewesen. „Und hier sind insbesondere Menschen zu nennen.“[Q1]",
 "Das ist älter, als es klingt. Medium heißt das Mittlere, das Dazwischen. Schon Aristoteles lehrte, dass wir nur durch etwas hindurch wahrnehmen: Luft und Wasser tragen Farbe und Klang zu uns.[Q2] Für den Schall gilt das bis heute. In Luft läuft er bei 20 Grad mit 343 Metern in der Sekunde, in Süßwasser mit rund 1480.[Q3] Nimmt man das Medium weg, wird es still.",
 "@sound",
 "Beim Licht hat sich die Physik anders entschieden: Es kommt ohne Träger aus und durchquert den leeren Raum. Nicht alles braucht also ein Medium. Aber alles, was wir einander sagen, braucht eines.",
 H("Das Rauschen"),
 "Kein Medium ist vollkommen. In der Luft pfeift der Wind, im Kabel zittern die Elektronen, auf dem Papier verblasst die Tinte. 1948 machte der Mathematiker Claude Shannon daraus eine Theorie. Er zeichnete eine schlichte Kette: eine Quelle, ein Sender, ein Kanal, ein Empfänger, ein Ziel. Und in den Kanal hinein ragt von der Seite ein Pfeil, das Rauschen.[L9]",
 "@kanal",
 "Dann bewies er etwas, das damals kaum jemand erwartet hatte. Jeder gestörte Kanal hat eine Höchstmenge an Nachrichten, die er in einer bestimmten Zeit tragen kann. Bleibt man darunter, lassen sich Fehler durch geschicktes Verschlüsseln so selten machen, wie man will. Man muss das Rauschen also nicht besiegen. Man muss mit ihm rechnen.",
 "Das Mittel dazu heißt Redundanz: Man sagt mehr, als unbedingt nötig wäre. Jede Sprache tut das von selbst. Streicht man aus einem Satz die Selbstlaute, können die meisten ihn noch lesen. Am Telefon buchstabieren wir mit ganzen Wörtern. Und die Zelle bewahrt ihre Erbsubstanz in zwei Strängen auf. Wird einer beschädigt, dient der andere als Vorlage.",
 "Für das Gespräch zwischen Menschen ist das eine tröstliche Nachricht. Missverständnisse sind kein Zeichen von Dummheit. Sie sind der Normalfall in einem Kanal mit Rauschen. Dagegen hilft, was auch der Technik hilft: wiederholen, nachfragen, in eigenen Worten zurückgeben. Eine gute Rückfrage ist gelebte Fehlerkorrektur.",
 H("Das eigenwillige Medium"),
 "Luft verfälscht keine Nachricht aus Eitelkeit. Menschen schon. Forscher am MIT verfolgten rund 126 000 Geschichten, die etwa drei Millionen Menschen auf Twitter verbreitet hatten. Das Falsche kam weiter und schneller herum als das Wahre. Automatische Konten verbreiteten beides gleich stark. Den Unterschied machten Menschen: Sie gaben das Falsche lieber weiter.[L4]",
 "Hier liegt der Kern des Gedankens. Ein Mensch leitet nicht nur durch. Er versteht, er lässt weg, er fügt hinzu, und er kann sich weigern. Genau deshalb trägt er, anders als Luft und Wasser, Verantwortung für das, was durch ihn hindurchgeht.",
 "Künstliche Intelligenz schiebt sich nun als weiteres Medium dazwischen. Sie fasst zusammen, glättet, übersetzt, und manchmal erfindet sie etwas. Verantworten kann sie es nicht. Umso mehr kommt es darauf an, dass sichtbar bleibt, woher ein Satz stammt und wer ihn verändert hat. Auch dieser Text ist durch ein solches Medium gegangen. Darum steht es auf der Titelseite.",
 H("Die schwachen Fäden"),
 "Nicht jeder Mensch verbindet gleich viel. 1973 stellte der Soziologe Mark Granovetter eine Behauptung auf, die zunächst verkehrt klingt: Gerade die losen Bekanntschaften seien stark.[L10] Enge Freunde kennen einander meist und wissen ungefähr dasselbe. Die flüchtige Bekannte aus einer anderen Stadt dagegen ist oft die einzige Brücke in einen fremden Kreis.",
 "@faden",
 "Fast fünfzig Jahre später wurde das im Großen geprüft. Ein Netzwerk für berufliche Kontakte schlug über 20 Millionen Mitgliedern nach dem Zufall mal engere, mal losere Verbindungen vor. Losere Kontakte führten tatsächlich häufiger zu einer neuen Stelle, allerdings nur bis zu einem Punkt. Am besten wirkten mäßig schwache Verbindungen. Ganz fremd hilft auch nicht.[L11]",
 "Das gilt für Arbeitsplätze in einem bestimmten Netzwerk, nicht für jede Art von Glück. Aber es schärft den Gedanken vom Menschen als Medium. Wer zwei Kreise verbindet, trägt mehr, als er selbst bemerkt. Und wenn er geht, merken es oft beide Seiten erst später.",
 H("Der Stein im Fluss"),
 "#stein",
 "Der dritte Gedanke handelt von Dingen, die etwas auslösen und dabei bleiben, was sie sind. Die Chemie hat dafür ein Wort. Der Schwede Jöns Jakob Berzelius prägte es 1835: Katalyse. Manche Körper, schrieb er, weckten durch ihre bloße Gegenwart schlummernde Verwandtschaften. Eine klare Definition gab erst Wilhelm Ostwald gegen Ende des Jahrhunderts, und zwar über die Geschwindigkeit.[Q4]",
 "Heute heißt es in der Fachsprache: Ein Katalysator beschleunigt eine Reaktion, ohne ihre Energiebilanz zu ändern. Er ist zugleich Ausgangsstoff und Produkt.[Q5] Er mischt sich also durchaus ein. Er geht Verbindungen ein und kommt am Ende wieder heraus.",
 "@hill",
 "Wie viel das ausmacht, zeigt ein Enzym, das unser Körper für Bausteine der Erbsubstanz braucht. Ohne Hilfe wäre die Reaktion bei Raumtemperatur erst nach 78 Millionen Jahren zur Hälfte abgelaufen. Das Enzym beschleunigt sie um den Faktor 10¹⁷, eine Eins mit siebzehn Nullen.[L5]",
 "Streng genommen geschieht also nichts, was ohne Katalysator verboten wäre. Praktisch geschieht es ohne ihn nicht. In einem Menschenleben käme von jener Reaktion nicht einmal ein Millionstel zustande.",
 H("Der Stein, der sich selbst macht"),
 "Es gibt eine Steigerung. Was, wenn eine Reaktion ihren eigenen Katalysator herstellt? Die Chemie nennt das Autokatalyse. Dann wächst das Ergebnis nicht gleichmäßig, sondern lawinenartig: Jedes neue Stück hilft, weitere zu bilden.",
 "Im Jahr 2009 gelang Tracey Lincoln und Gerald Joyce in Kalifornien ein berühmt gewordener Versuch. Sie bauten zwei kleine Moleküle aus RNA, einer Verwandten unserer Erbsubstanz. Jedes der beiden setzte das andere aus Bruchstücken zusammen. Ohne Eiweiße, ohne Zelle verdoppelte sich ihre Menge etwa einmal in der Stunde, solange Nachschub kam.[L12]",
 "Lebendig ist das nicht, darauf bestanden die Forscher selbst. Aber es zeigt einen möglichen Weg. Viele Fachleute vermuten, dass am Anfang des Lebens Moleküle standen, die beides zugleich waren: Nachricht und Katalysator, Träger und Auslöser. Bewiesen ist das nicht, denn von jenem Anfang ist kein Zeuge geblieben.",
 "Für unser Thema ist es ein Glücksfall. Zwei Gedanken, die Lohmann getrennt ausgesprochen hat, fallen hier in einem Molekül zusammen. Es trägt etwas weiter, und es löst etwas aus.",
 H("Der Seestern"),
 "Auch in der Natur im Großen gibt es Unscheinbare, an denen viel hängt. An der Küste des Staates Washington nahm der Ökologe Robert Paine in den sechziger Jahren von einem Felsstück alle großen Seesterne fort. Sie fraßen dort unter anderem Muscheln. Ohne sie breiteten sich die Muscheln aus und verdrängten nach und nach die anderen Arten vom Fels.[L13] Paine sprach später von einer Schlüsselart, nach dem Schlussstein, der einen Bogen zusammenhält.",
 "Die Geschichte steht in vielen Lehrbüchern, meist mit dem Merksatz: Der Räuber erhält die Vielfalt. Ein halbes Jahrhundert später schauten zwei Forscher noch einmal genauer hin. In den dichten Muschelbänken, die ohne Seesterne entstehen, leben mehr als 300 kleine Arten. Zählt man sie mit, nimmt die Vielfalt insgesamt sogar zu.[L14]",
 "Beide Befunde stimmen. Sie zählen nur Verschiedenes. Der Seestern löst aus, was er auslöst; ob das mehr oder weniger Leben bedeutet, hängt davon ab, wohin man schaut. Auch das gehört zur Lehre vom Katalysator: Auslösen ist noch kein Verdienst und kein Vergehen. Bewertet wird das Ergebnis, und zwar von jemandem.",
 H("Blei und Tinte"),
 "In der Geschichte der Menschen trägt ein Ding beide Rollen zugleich: die Druckerpresse. Sie ist ein Medium im alten Sinn. Und sie hat etwas ausgelöst. Der Wirtschaftshistoriker Jeremiah Dittmar verglich europäische Städte. Solche, in denen schon vor 1500 gedruckt wurde, wuchsen im Jahrhundert danach um 60 Prozent schneller als sonst ähnliche Städte ohne Presse. Einen Vorsprung hatten sie vorher nicht gehabt.[L15]",
 "Eine Presse schreibt keine Bücher. Sie denkt nichts und will nichts. Sie senkt nur die Kosten, einen Gedanken zu vervielfältigen, den guten wie den schlechten. Mit denselben Lettern ließen sich Bibeln drucken, Rechenbücher und Hetzschriften. Der Weg über den Berg wurde niedriger, für alles, was hinüberwollte.",
 "Wer heute auf das Internet schaut oder auf Maschinen, die Texte verfassen, erkennt das Muster wieder. Ob es genauso ausgeht, weiß niemand. Ein Vergleich ist ein Hinweis, kein Beweis.",
 H("Der schwarze Quader"),
 "In dem Film „2001: Odyssee im Weltraum“ von Stanley Kubrick und im gleichnamigen Roman von Arthur C. Clarke, beide von 1968, steht eines Morgens ein schwarzer Quader vor einer Horde Vormenschen.[Q6] Danach ist nichts mehr wie vorher. Lohmann nennt ihn „im ingenieursmäßigen Sinne“ einen Katalysator für Bewusstseinssprünge, aus zwei Gründen: Ohne ihn käme der Prozess nicht zustande, und durch den Prozess verändert er sich nicht.[Q1]",
 "Als Bild ist das stark. Nimmt man die Chemie beim Wort, kommt eine Feinheit hinzu. Ein Katalysator weckt nur, was möglich ist. Der Quader schenkt den Sprung nicht. Er löst aus, was in den Vormenschen schon angelegt war. So verstanden gibt es solche Steine auch außerhalb des Kinos: eine Lehrerin, ein Buch, ein Satz zur rechten Zeit.",
 "Ein Roman beweist freilich nichts über die Welt. Er zeigt, was sich denken lässt. Das ist seine Stärke und seine Grenze.",
 H("Der unbewegte Beweger"),
 "Dass etwas bewegt und selbst unbewegt bleibt, ist einer der ältesten Gedanken der Philosophie. Aristoteles fragte, woher alle Bewegung am Himmel kommt. Wenn jedes Bewegte von etwas anderem bewegt wird, müsste die Kette endlos sein. Also nahm er einen ersten Beweger an, der selbst ruht. Er stößt nicht an. Er bewegt, wie etwas Geliebtes bewegt: Man strebt ihm zu.",
 "Die neuere Physik hat diesem Bild widersprochen. Nach Newton gibt es keine Wirkung ohne Gegenwirkung. Wer schiebt, wird geschoben. Auch der Stein im Fluss bleibt nur beinahe, wie er war: Das Wasser schleift ihn rund. Und jeder technische Katalysator altert, weil Hitze und Verunreinigungen ihm zusetzen.",
 "Streng genommen verändert sich also alles, was wirkt. Was den Katalysator auszeichnet, ist etwas Feineres. Er wird verändert und wieder hergestellt. Am Ende der Runde steht er da wie am Anfang und kann die nächste beginnen. Bleiben heißt hier nicht, unberührt zu sein. Bleiben heißt, zurückzufinden.",
 "Vielleicht trifft das auch auf Menschen zu. Eine gute Lehrerin bleibt von ihren Schülern nicht unberührt. Aber sie steht im nächsten Jahr wieder vor der Klasse.",
 H("Das Kleinste, womit wir rechnen"),
 "#feld",
 "Nun macht Lohmann einen gewaltigen Schritt:[Q1]",
 "> Denn damit ist zugleich bewiesen, dass jedes Planck-Skala-Element im gesamten Universum ein Katalysator war, ist und bleibt.",
 "Was ist die Planck-Skala? Aus der Lichtgeschwindigkeit, der Schwerkraft und dem Wirkungsquantum lässt sich eine Länge bilden: 1,6 mal 10⁻³⁵ Meter.[Q7] Neben einem Proton ist sie so klein wie ein Proton neben einer Strecke von vielen Kilometern. Bei dieser Größe müssten Schwerkraft und Quantenphysik zugleich gelten. Eine bestätigte Theorie dafür fehlt.",
 "@ladder",
 "Ob der Raum dort aus einzelnen Elementen besteht, weiß niemand. Die Physikerin Sabine Hossenfelder hat die Ansätze gesichtet. Fast alle führen dazu, dass sich Strukturen nicht beliebig fein auflösen lassen. Was „kleinste Länge“ dabei bedeutet, ist aber von Ansatz zu Ansatz verschieden.[L6]",
 "Prüfen lässt sich bisher nur an Umwegen. Manche Modelle sagen voraus, dass sehr energiereiches Licht im leeren Raum etwas anders schnell ist als schwaches. Am 9. Oktober 2022 erreichte uns der hellste je beobachtete Gammablitz. Das Observatorium LHAASO in China suchte in seinem Licht nach einer solchen Verzögerung und fand keine. Für die einfachste Form des Effekts schließt das die Planck-Energie als Schwelle aus, und zwar um mehr als das Zehnfache.[L7] Das trifft bestimmte Modelle. Ob der Raum körnig ist, entscheidet es nicht.",
 H("Für alle Zeiten"),
 "Warum heißt die Skala nach Planck? Max Planck suchte um 1900 nach Maßeinheiten, die niemand festlegen muss. Ein Meter ist eine Verabredung, ein Kilogramm auch. Planck bemerkte, dass sich aus den Naturkonstanten eigene Einheiten ergeben. Sie behielten ihre Bedeutung für alle Zeiten und alle Kulturen, schrieb er, auch für außerirdische.[L17]",
 "Hier berühren sich zwei Sätze, zwischen denen mehr als hundert Jahre liegen. Bei Planck gilt eine Einheit für alle Zeiten. Bei Lohmann war, ist und bleibt ein Element, was es ist. Doch sie sagen nicht dasselbe. Planck sprach über Maße, mit denen man rechnet. Lohmann spricht über Dinge, die etwas bewirken. Ein Maßstab ist noch kein Gegenstand. Dass es eine Länge dieser Größe als Rechengröße gibt, beweist nicht, dass dort etwas sitzt.",
 "Trotzdem steckt in beiden Sätzen dieselbe Sehnsucht: nach etwas, das nicht davon abhängt, wer gerade hinschaut.",
 H("Was ein Beweis leisten kann"),
 "Ist Lohmanns Satz nun bewiesen? Er selbst sagt Ja. Das Sprachmodell, das diesen Text ausformuliert hat, widersprach. Lohmann bestand auf einer Prüfung statt auf Meinungen. So kam der Satz vor einen Dritten: Lean, ein Programm, das jeden Schritt eines Beweises mechanisch nachprüft.[Q1]",
 "Dafür braucht es eine Definition, und die lieferte die Aufnahme selbst. Ein Element ist ein Katalysator, wenn der Prozess mit ihm zustande kommt, ohne es nicht, und wenn es dabei bleibt, wie es war. Heraus kam etwas Genaueres als Ja oder Nein.",
 "@logic",
 "Der Satz folgt aus zwei Annahmen: Mindestens ein Element ist einmal ein Katalysator. Und alle Elemente sind darin zu allen Zeiten gleich. Dann war, ist und bleibt jedes einer. Lässt man die Gleichheit weg, findet der Prüfer ein Gegenbeispiel. Und wer den Satz behauptet, behauptet die Gleichheit mit; sie lässt sich nicht einsparen.",
 "Das ist mehr als nichts. Die Gleichheit des Kleinsten ist kein abwegiger Gedanke: Jedes Elektron gleicht nach allem, was wir wissen, jedem anderen. Ob es aber Planck-Skala-Elemente gibt, ob eines davon etwas auslöst und ob alle gleich sind, das kann kein Beweis entscheiden. Das sind Fragen an die Natur, und sie sind offen.",
 "> Ein Beweis sagt, was aus einer Annahme folgt. Ob sie stimmt, sagt die Welt.",
 H("Ein Dreieck mit drei rechten Winkeln"),
 "Dass alles an den Annahmen hängt, ist keine Ausrede. Es ist die wichtigste Lektion, die die Mathematik je gelernt hat. Über zweitausend Jahre galt als unumstößlich, dass die Winkel im Dreieck zusammen 180 Grad ergeben. Euklid hatte es bewiesen, und der Beweis ist bis heute richtig.",
 "Nehmen wir trotzdem einen Globus. Wir starten am Nordpol, laufen gerade hinunter zum Äquator, biegen rechtwinklig ab, folgen ihm ein Viertel der Erde und kehren rechtwinklig abbiegend zum Pol zurück. Dort treffen sich die Wege wieder im rechten Winkel. Das Dreieck hat drei rechte Winkel, zusammen 270 Grad.",
 "Euklid hat sich nicht geirrt. Er hatte eine Annahme über Parallelen gemacht, die auf der Ebene gilt und auf der Kugel nicht. Als Mathematiker im neunzehnten Jahrhundert diese Annahme beiseitelegten, brach die Geometrie nicht zusammen. Es entstanden neue. Eine davon brauchte Einstein später, um die Schwerkraft zu beschreiben.",
 "Eine Annahme beim Namen zu nennen, macht einen Satz also nicht kleiner. Es zeigt, wo die Tür ist. Im Satz über die kleinsten Elemente heißt die Tür: Alle sind gleich. Wer sie öffnen will, weiß jetzt, woran er rütteln muss.",
 H("Mensch und Maschine"),
 "Die vier Aufnahmen hatten einen Anlass: den Umgang mit künstlicher Intelligenz und mit anderen Menschen. Was weiß man darüber, wenn beide zusammenarbeiten? Forscher vom MIT haben 106 Versuche zusammen ausgewertet. Im Durchschnitt waren Mensch und Maschine gemeinsam besser als der Mensch allein. Sie waren aber schlechter als der jeweils Bessere von beiden.[L16]",
 "Spannend wird es im Einzelnen. Wo der Mensch allein der Bessere war, half die Maschine noch weiter. Wo die Maschine die Bessere war, zog das Zusammenspiel das Ergebnis herunter. Beim Erschaffen neuer Inhalte sah es günstiger aus als beim Entscheiden. Die Versuche endeten Mitte 2023; seither haben sich die Maschinen stark verändert.",
 "Mit Lohmanns Worten gelesen heißt das: Wer wen retten kann, steht nicht fest. Es wechselt von Aufgabe zu Aufgabe. Ein gutes Gespann erkennt man daran, dass beide Seiten wissen, wann sie das Seil halten und wann sie danach greifen sollten.",
 "Dieser Text ist selbst ein kleines Beispiel. Die Gedanken stammen von einem Menschen, die Ausarbeitung von einer Maschine. An einer Stelle waren beide verschiedener Meinung. Entschieden hat das keiner von ihnen allein. Sie haben eine Prüfung gesucht, die keinem von beiden gehorcht.",
 H("Die Schnittmenge"),
 "Seerecht und Sprachwissenschaft, Ameisen und Druckerpressen, Herzmassage und Quantengravitation: Was hat das miteinander zu tun? Auf den ersten Blick nichts. Auf den zweiten lassen sich überall dieselben drei Fragen stellen. Was trägt hier? Was löst etwas aus? Und was bleibt dabei gleich?",
 "In der Nachrichtentechnik trägt der Kanal, und gleich bleiben soll die Botschaft. In der Zelle trägt die Erbsubstanz, und das Enzym löst aus. Im Recht trägt das Vertrauen, dass jemand kommt. In der Musik trägt die Luft, und die Melodie bleibt dieselbe, ob sie gesungen wird oder gepfiffen. In der Küche trägt das Wasser die Wärme, und die Hefe löst aus. Im Gespräch trägt der Mensch.",
 "Das ist keine Weltformel. Die drei Fragen erklären nichts von selbst, und wer überall dasselbe Muster sieht, übersieht leicht das Besondere. Ein Enzym ist kein Seestern, und ein Seestern ist keine Lehrerin. Aber die Fragen sind eine Steckverbindung. Sie passen in viele Fächer. Wer aus einem davon kommt, kann mit ihnen in einem anderen zu reden beginnen.",
 "Lohmann nennt so etwas eine anschlussfähige Schnittmenge. Gemeint ist nicht alles Wissen auf einmal. Gemeint ist das Stück, an dem sich das übrige festmachen lässt. Wie ein Seil.",
 H("Drei Prüfsteine"),
 "Gute Gedanken sagen, woran sie scheitern könnten. Drei Vorschläge:",
 "%1|Auch in anderen Ländern wird sich zeigen, dass bei öffentlichen Konflikten meistens jemand eingreift.|Falsch ist das, wenn eine vergleichbare Auswertung echter Aufnahmen für ein weiteres Land in weniger als der Hälfte der Fälle Hilfe findet.",
 "%2|Nachrichten, deren Herkunft und Änderungen sichtbar bleiben, kommen nach vielen Stationen treuer an als solche ohne diese Angaben, ob nun Menschen oder Maschinen sie weitergeben.|Falsch ist das, wenn ein Versuch mit Erzählketten keinen Unterschied findet.",
 "%3|Der Planck-Satz wird so lange weder bestätigt noch widerlegt, bis jemand angibt, woran man ein Planck-Skala-Element erkennt und was es auslösen soll.|Erledigt ist das, sobald eine solche Angabe zu einer Messung führt, die auch anders hätte ausgehen können.",
 "Am Anfang stand ein Seil mit zwei Enden. Vielleicht ist das die einfachste Fassung von allem, was hier zusammenkam. Etwas muss tragen, sonst kommt nichts an. Etwas darf bleiben, wie es ist, und kann gerade dadurch viel bewegen. Und jemand muss zugreifen.",
]
GLOSSARY = [
 ("Annahme", "Was man voraussetzt, ohne es zu beweisen. Ein Beweis überträgt die Gewissheit der Annahmen auf die Folgerung, er erhöht sie nicht."),
 ("Autokatalyse", "Eine Reaktion, deren Produkt sie selbst beschleunigt. Sie beginnt langsam und wächst dann lawinenartig."),
 ("Kanal", "In der Nachrichtentechnik der Weg, auf dem eine Nachricht vom Sender zum Empfänger gelangt, samt seinen Störungen."),
 ("Metaanalyse", "Eine Auswertung, die viele Einzelstudien zur gleichen Frage rechnerisch zusammenfasst."),
 ("Naturkonstante", "Eine Größe, die nach allem, was man weiß, überall und immer denselben Wert hat, etwa die Lichtgeschwindigkeit."),
 ("Rauschen", "Zufällige Störungen in einem Kanal. Ganz vermeiden lassen sie sich nicht, aber man kann mit ihnen rechnen."),
 ("Redundanz", "Mehr Zeichen als unbedingt nötig. Der Überschuss erlaubt es, Fehler zu bemerken und zu berichtigen."),
 ("RNA", "Ein Kettenmolekül, mit der Erbsubstanz DNA verwandt. Es kann Information tragen und zugleich als Enzym wirken."),
 ("Schlüsselart", "Eine Art, deren Wirkung auf ihren Lebensraum viel größer ist, als ihre Zahl erwarten lässt."),
 ("Beweisprüfer", "Ein Programm, das jeden Schritt eines Beweises mechanisch nachrechnet. Es bestätigt die Folgerichtigkeit, nicht die Wahrheit der Annahmen."),
 ("Empathie", "Die Fähigkeit, auf das Befinden eines anderen einzugehen. Ob Tiere sie im menschlichen Sinn besitzen, ist umstritten."),
 ("Enzym", "Ein Katalysator des Lebens, meist ein Eiweiß. Enzyme machen Reaktionen schnell genug für einen Organismus."),
 ("Gammablitz", "Ein kurzer, extrem heller Ausbruch energiereicher Strahlung in einer fernen Galaxie."),
 ("Gegenbeispiel", "Ein einzelner Fall, in dem alle Voraussetzungen gelten und die Behauptung trotzdem falsch ist. Einer genügt, um sie zu widerlegen."),
 ("Halbwertszeit", "Die Zeit, nach der die Hälfte eines Stoffes umgewandelt ist. Nach der doppelten Zeit ist noch ein Viertel übrig."),
 ("Katalysator", "Ein Stoff, der eine Reaktion beschleunigt und danach wieder vorliegt. Im Text auch im Sinn von Ingolf Lohmann: das, ohne das ein Prozess nicht zustande käme und das er nicht verändert."),
 ("Lean", "Eine Programmiersprache mit eingebautem Beweisprüfer, entwickelt für Mathematik und Informatik."),
 ("LHAASO", "Ein Observatorium im Hochland der chinesischen Provinz Sichuan, das die Teilchenschauer energiereicher Strahlung misst."),
 ("Medium", "Wörtlich das Mittlere. Im Text alles, was zwischen Absender und Empfänger liegt und etwas weiterträgt: Luft, Wasser, ein Buch, ein Mensch."),
 ("Modell", "Eine vereinfachte, genau festgelegte Welt, in der man Folgerungen ziehen kann. Was im Modell gilt, muss in der Natur erst geprüft werden."),
 ("Planck-Länge", "Eine Länge von rund 1,6 mal 10 hoch minus 35 Metern, gebildet aus drei Naturkonstanten. Ob sie eine kleinste Länge ist, ist offen."),
 ("Planck-Skala", "Der Bereich von Längen, Zeiten und Energien, in dem Schwerkraft und Quantenphysik zugleich wichtig würden."),
 ("Quantengravitation", "Die gesuchte Theorie, die Schwerkraft und Quantenphysik verbindet. Es gibt mehrere Ansätze und keinen bestätigten."),
 ("Umstehender", "Jemand, der bei einem Notfall oder Streit anwesend, aber nicht beteiligt ist. Die Forschung spricht vom Bystander."),
]
SOURCES = [
 ("Q1", "QIK-VRT, Pull Request 1117: Wortlaut der vier Aussagen von Ingolf Lohmann vom 2. Januar 2027 und die Prüfung des Planck-Satzes in Lean 4.19.0 (fünf Sätze ohne Axiome, zwei abgewiesene Falschbehauptungen; Ordner docs/proofs/catalyst-claim-2027-01-02).", "https://github.com/ingolf-lohmann/qik-vrt/pull/1117"),
 ("Q2", "Aristoteles: Über die Seele, Buch III, Kapitel 1. Englische Übersetzung von J. A. Smith, Classics in the History of Psychology, York University.", "https://psychclassics.yorku.ca/Aristotle/De-anima/de-anima3.htm"),
 ("Q3", "OpenStax: University Physics, Volume 1, Abschnitt 17.2, Speed of Sound. Tabelle der Schallgeschwindigkeiten; der Wert für Luft bei 20 Grad folgt aus der dort angegebenen Formel.", "https://openstax.org/books/university-physics-volume-1/pages/17-2-speed-of-sound"),
 ("Q4", "Ertl, G.; Gloyna, T. (2003): Katalyse: Vom Stein der Weisen zu Wilhelm Ostwald. Zeitschrift für Physikalische Chemie 217. Volltext bei der Max-Planck-Gesellschaft.", "https://pure.mpg.de/rest/items/item_740376_4/component/file_3333970/content"),
 ("Q5", "IUPAC: Compendium of Chemical Terminology (Gold Book), Stichwort catalyst, C00876.", "https://doi.org/10.1351/goldbook.C00876"),
 ("Q6", "The Encyclopedia of Science Fiction: 2001: A Space Odyssey. Film und Roman, beide 1968.", "https://sf-encyclopedia.com/entry/2001_a_space_odyssey"),
 ("Q7", "NIST: CODATA-Wert der Planck-Länge, Ausgabe 2022: 1,616255 mal 10 hoch minus 35 Meter.", "https://www.physics.nist.gov/cgi-bin/cuu/Value?plkl"),
 ("Q8", "UNHCR: Rettung auf See, Leitfaden mit dem Wortlaut von Artikel 98 des Seerechtsübereinkommens der Vereinten Nationen von 1982 (englisch).", "https://www.unhcr.org/sites/default/files/legacy-pdf/450037d34.pdf"),
 ("Q9", "Deutsches Zentrum für Luft- und Raumfahrt, elib: (No) Help in Sight. Unmanned Ships and the Duty to Render Assistance at Sea. Mit der Geschichte der Hilfspflicht seit dem Bergungsübereinkommen von 1910.", "https://elib.dlr.de/225981/1/%28No%29%20Help%20in%20Sight%20-%20Unmanned%20Ships%20and%20the%20Duty%20to%20Render%20Assistance%20at%20Sea.pdf"),
]
SOURCE_NOTE = ("Aufgerufen am 2. Januar 2027 als Ergebnisse einer Websuche; gelesen wurden die dort angezeigten Auszüge, nicht die vollständigen Werke. Lehrbuchwissen ohne eigenen Beleg sind: dass Licht kein Medium braucht, die Größen von Atom und Proton, "
  "die Gleichheit der Elektronen, der Rhythmus der Herzdruckmassage, die Strafbarkeit unterlassener Hilfe in Deutschland, das Gleichnis bei Lukas (Kapitel 10), der unbewegte Beweger (Aristoteles, Metaphysik, Buch XII), das dritte Newtonsche Gesetz, das Altern technischer Katalysatoren, die Winkelsumme auf der Kugel und die Rolle des Enzyms beim Aufbau der Erbsubstanz. Das Millionstel in einem Menschenleben ist aus der Halbwertszeit gerechnet, mit 80 Jahren.")
LITERATURE = [
 ("L1", "Philpot, R.; Liebst, L. S.; Levine, M.; Bernasco, W.; Lindegaard, M. R. (2020): Would I be helped? Cross-national CCTV footage shows that intervention is the norm in public conflicts. American Psychologist 75 (1), 66–75.", "10.1037/amp0000469"),
 ("L2", "Ben-Ami Bartal, I.; Decety, J.; Mason, P. (2011): Empathy and Pro-Social Behavior in Rats. Science 334 (6061), 1427–1430.", "10.1126/science.1210789"),
 ("L3", "Nowbahari, E.; Scohier, A.; Durand, J.-L.; Hollis, K. L. (2009): Ants, Cataglyphis cursor, Use Precisely Directed Rescue Behavior to Free Entrapped Relatives. PLoS ONE 4 (8), e6573.", "10.1371/journal.pone.0006573"),
 ("L4", "Vosoughi, S.; Roy, D.; Aral, S. (2018): The spread of true and false news online. Science 359 (6380), 1146–1151.", "10.1126/science.aap9559"),
 ("L5", "Radzicka, A.; Wolfenden, R. (1995): A Proficient Enzyme. Science 267 (5194), 90–93.", "10.1126/science.7809611"),
 ("L6", "Hossenfelder, S. (2013): Minimal Length Scale Scenarios for Quantum Gravity. Living Reviews in Relativity 16, 2.", "10.12942/lrr-2013-2"),
 ("L7", "LHAASO Collaboration (2024): Stringent Tests of Lorentz Invariance Violation from LHAASO Observations of GRB 221009A. Physical Review Letters 133 (7), 071501. Vorabdruck: arXiv:2402.06009.", "10.1103/PhysRevLett.133.071501"),
 ("L8", "Hasselqvist-Ax, I.; Riva, G.; Herlitz, J. u. a. (2015): Early Cardiopulmonary Resuscitation in Out-of-Hospital Cardiac Arrest. New England Journal of Medicine 372 (24), 2307–2315.", "10.1056/NEJMoa1405796"),
 ("L9", "Shannon, C. E. (1948): A Mathematical Theory of Communication. Bell System Technical Journal 27 (3), 379–423.", "10.1002/j.1538-7305.1948.tb01338.x"),
 ("L10", "Granovetter, M. S. (1973): The Strength of Weak Ties. American Journal of Sociology 78 (6), 1360–1380.", "10.1086/225469"),
 ("L11", "Rajkumar, K.; Saint-Jacques, G.; Bojinov, I.; Brynjolfsson, E.; Aral, S. (2022): A causal test of the strength of weak ties. Science 377 (6612), 1304–1310.", "10.1126/science.abl4476"),
 ("L12", "Lincoln, T. A.; Joyce, G. F. (2009): Self-Sustained Replication of an RNA Enzyme. Science 323 (5918), 1229–1232.", "10.1126/science.1167856"),
 ("L13", "Paine, R. T. (1966): Food Web Complexity and Species Diversity. The American Naturalist 100 (910), 65–75.", "10.1086/282400"),
 ("L14", "Lafferty, K. D.; Suchanek, T. H. (2016): Revisiting Paine’s 1966 Sea Star Removal Experiment, the Most-Cited Empirical Article in the American Naturalist. The American Naturalist 188 (4), 365–378.", "10.1086/688045"),
 ("L15", "Dittmar, J. E. (2011): Information Technology and Economic Change: The Impact of the Printing Press. Quarterly Journal of Economics 126 (3), 1133–1172.", "10.1093/qje/qjr035"),
 ("L16", "Vaccaro, M.; Almaatouq, A.; Malone, T. (2024): When combinations of humans and AI are useful: A systematic review and meta-analysis. Nature Human Behaviour 8 (12), 2293–2303.", "10.1038/s41562-024-02024-1"),
 ("L17", "Planck, M. (1900): Ueber irreversible Strahlungsvorgänge. Annalen der Physik 306 (1), 69–122.", "10.1002/andp.19003060105"),
]
LIT_NOTE = "Autoren, Zeitschrift, Band, Seiten und DOI aller siebzehn Arbeiten wurden am 2. Januar 2027 gegen das DOI-Register geprüft. Gelesen wurden Zusammenfassungen und Auszüge, nicht die vollständigen Arbeiten; die Arbeiten von Shannon, Granovetter und Planck sind nach allgemein bekannten Darstellungen wiedergegeben. Die Kennungen in eckigen Klammern stehen im Text an der Stelle, die sie belegen."

def load_tool():
    spec = importlib.util.spec_from_file_location("qikvrt_essay_revision", ROOT / "tools" / "qikvrt_essay_revision.py")
    tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(tool); return tool
TOOL = load_tool()
DRAW = {"dots": dots, "sound": sound, "hill": hill, "ladder": ladder, "logic": logic, "herz": heart, "kanal": channel, "faden": ties}
SCENES = {"seil": ("Jemand in einem Boot hält eine Laterne und reicht einem Menschen im Wasser ein Seil; beide halten es.", "Retten gelingt, wenn die Verbindung von beiden Seiten hält. Gemalt nach dem ersten Satz der Aufnahmen."),
          "ufer": ("Zwei Menschen an zwei Ufern; Worte laufen als Ringe durch Luft und Wasser und leuchten im anderen weiter.", "Luft, Wasser, Mensch: Was der eine sagt, kommt durch viele Medien beim anderen an."),
          "stein": ("Ein dunkler Stein liegt im Strom; hinter ihm leuchtet das Wasser golden.", "Der Stein bleibt, der Strom verändert sich. Ein Bild für den Katalysator; ein echter mischt sich stärker ein."),
          "feld": ("Ein Feld kleiner Punkte reicht bis zum Horizont; eine Welle lässt einige aufleuchten.", "So könnte man sich eine körnige Welt vorstellen. Ob der Raum im Kleinsten so gebaut ist, weiß niemand.")}

def revise(minutes_word):
    def para(s, cls=""):
        keys = re.findall(r"\[([QL]\d+)\]", s)
        out = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+", lambda m: f"<sup>{m[0].translate(SUP)}</sup>", esc(s))
        for k in keys: out = out.replace(f"[{k}]", TOOL.cite([k]), 1)
        return f"<p{cls}>{out}</p>"
    body, toc, n = [], [], 0
    def head(text, plain=False):
        nonlocal n
        if not plain: n += 1
        ident = ("" if plain else f"s{n:02d}-") + TOOL.slug(text); toc.append((ident, "" if plain else f"{n:02d}", esc(text)))
        return f'<h2{" class=" + chr(34) + "plain" + chr(34) if plain else ""} id="{ident}">{esc(text)}</h2>'
    for b in BODY:
        if isinstance(b, tuple): body.append(head(b[1]))
        elif b.startswith("!first "): body.append(para(b[7:], ' class="first"'))
        elif b[0] == "#": body.append(scene(b[1:], *SCENES[b[1:]]))
        elif b[0] == "@": body.append(DRAW[b[1:]]())
        elif b[0] == "%": body.append(prog(*b[1:].split("|")))
        elif b.startswith("> "): body.append(f"<blockquote>{esc(b[2:])}</blockquote>")
        else: body.append(para(b))
    body.append(head("Glossar", True)); body.append('<dl class="glossdl">' + "".join(f"<dt>{esc(a)}</dt><dd>{esc(d)}</dd>" for a, d in sorted(GLOSSARY, key=lambda e: TOOL.slug(e[0]))) + "</dl>")
    shown = lambda u: "doi:" + u[16:] if u.startswith("https://doi.org/") else u
    ref = lambda k, text, u: f'<li id="ref-{k}"><span class="k">[{k}]</span><span>{esc(text)}<span class="u"><a href="{esc(u)}">{esc(shown(u))}</a></span></span></li>'
    body.append(head("Quellen", True)); body.append('<ol class="refs">' + "".join(ref(*s) for s in SOURCES) + f'</ol>\n<p class="note">{esc(SOURCE_NOTE)}</p>')
    body.append(head("Literatur", True)); body.append('<ol class="refs">' + "".join(ref(k, x, "https://doi.org/" + d) for k, x, d in LITERATURE) + f'</ol>\n<p class="note">{esc(LIT_NOTE)}</p>')
    toc.append(("angaben", "", "Angaben zur Veröffentlichung"))
    end = ('<section class="end" id="angaben"><h3>Angaben zur Veröffentlichung</h3>'
      f"<p><b>Zitiervorschlag:</b> Lohmann, Ingolf (2027): {TITLE}. Retter, Medien und Katalysatoren: vom Seil im Wasser bis zur kleinsten Skala der Physik. Essay, Version {VERSION} vom 2. Januar 2027.</p>"
      "<p><b>Mitwirkung und Herkunft:</b> Die Gedanken zu Rettern, Medien und Katalysatoren und der Satz zur Planck-Skala stammen von Ingolf Lohmann, aus vier Sprachaufnahmen vom 2. Januar 2027. Von ihm stammt auch der Auftrag, eine anschlussfähige Schnittmenge mit möglichst vielen Wissensgebieten zu bilden. Den Text hat Claude, ein KI-Sprachmodell von Anthropic, ausformuliert; Recherche, Bilder, Schaubilder und die Prüfung in Lean stammen ebenfalls von Claude. Die Deutungen von „können“ und „müssen“, der Mensch als Medium mit Verantwortung, die Feinheit zum Katalysator und die drei Prüfsteine sowie die Kapitel zu weiteren Wissensgebieten sind Formulierungen des Sprachmodells. Die Tonspur der Hörfassung ist synthetisch erzeugt (Piper, Stimme Thorsten).</p>"
      "<p><b>Einordnung:</b> Die zitierten Befunde sind veröffentlichte Forschung. Der Planck-Satz ist eine These des Autors; er versteht ihn als bewiesen. Formal geprüft ist nur, aus welchen Annahmen er folgt. Keine Begutachtung, keine unabhängige Bestätigung, keine Aussage über die Natur aus dem formalen Teil.</p>"
      "<p><b>Rechte:</b> © 2027 Ingolf Lohmann. Vorgesehene Lizenz: CC BY-NC-ND 4.0.</p></section>"
      f'\n<p class="note">Bilder und Schaubilder sind für diesen Text entstanden; die Schaubilder sind schematisch. Es gibt auch eine <a href="hoerfassung.html">Hörfassung</a>, vorgelesen in rund {minutes_word} Minuten.</p>')
    nav = '<nav class="toc" aria-label="Inhalt"><h3>Inhalt</h3><ol>' + "".join(f'<li><span class="n">{a}</span><a href="#{i}">{x}</a><span class="pg" data-for="{i}"></span></li>' for i, a, x in toc) + "</ol></nav>"
    css = "<style>figure:not(.hero) img{display:block;width:100%;height:auto;border-radius:4px}figure:not(.hero):has(img){padding:0 0 .8rem}figure:not(.hero):has(img) figcaption{border-top:0;padding:.2rem 1rem 0}@media print{h2+figure{break-before:avoid}}</style>\n"
    kopf = re.sub(r"<title>.*?</title>", f"<title>{TITLE}</title>", (HERE / "kopf.html").read_text(encoding="utf-8"), count=1)
    page = (kopf + css + "</head>\n<body>\n" + COVER + '\n<main>\n<section class="abstract"><h3>Zusammenfassung</h3><p>' + esc(ABSTRACT) + f'</p><p class="kw"><b>Schlagwörter:</b> {esc(KEYWORDS)}</p></section>\n'
            + nav + "\n" + "\n".join(body) + "\n" + end + "\n</main>\n</body>\n</html>\n")
    return page, toc

CONFIG = dict(PACKAGE=PACKAGE, PDF=PACKAGE / "Was_traegt_und_was_bleibt_2027-01-02.pdf", VERSION=VERSION, TITLE=TITLE, BYLINE_START="Idee und Thesen: Ingolf Lohmann", REVISE=revise)
if __name__ == "__main__":
    sys.exit(TOOL.run(CONFIG, sys.argv[1]))
