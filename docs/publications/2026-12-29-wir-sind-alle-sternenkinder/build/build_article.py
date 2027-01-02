#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann. Implementation contribution: Claude (Anthropic).
# Werkstattstand vom 29.12.2026: erwartet die Arbeitsordner site/, hsite/ und fonts/ neben sich (siehe README.md).
"""Builds site/index.html for the essay 'Wir sind alle Sternenkinder'."""
from pathlib import Path

B, G, M = "var(--blue)", "var(--gold)", "var(--muted)"


def t(x, y, s, size=12, anchor="start", fill="currentColor", weight=400, extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
            f'font-weight="{weight}" style="fill:{fill}" {extra}>{s}</text>')


def svg(w, h, label, body, ident):
    defs = (f'<defs><marker id="a-{ident}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="currentColor"/></marker></defs>')
    return f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{label}">{defs}{body}</svg>'


# ---------- 1 body ----------
def body_bars():
    rows = [("Sauerstoff", 61, "61 %", "massereiche Sterne", B), ("Kohlenstoff", 23, "23 %", "sterbende Sterne", B),
            ("Wasserstoff", 10, "10 %", "Urknall", G), ("Stickstoff", 2.6, "2,6 %", "sterbende Sterne", B),
            ("Calcium", 1.4, "1,4 %", "Supernovae", B), ("Phosphor", 1.1, "1,1 %", "massereiche Sterne", B),
            ("Eisen", 0.006, "0,006 %", "Supernovae", B)]
    out, y = [], 16
    for name, v, pct, origin, c in rows:
        out.append(t(0, y, name, 13, weight=600) + t(92, y, pct, 13, extra='style="font-variant-numeric:tabular-nums"'))
        out.append(t(380, y, origin, 12, "end", c, 600))
        out.append(f'<rect x="0" y="{y+7}" width="380" height="7" style="fill:var(--rule)" opacity=".55"/>')
        out.append(f'<rect x="0" y="{y+7}" width="{max(2.5, 380*v/61):.1f}" height="7" style="fill:{c}"/>')
        y += 40
    return svg(380, y - 14, "Massenanteile der Elemente im menschlichen Körper und ihre kosmische Herkunft",
               "".join(out), "b")


# ---------- 2 cosmic year ----------
def cosmic_year():
    out, top, ln = [], 22, 264
    out.append(f'<rect x="34" y="{top}" width="10" height="{ln}" style="fill:var(--rule)"/>')
    for i, m in enumerate("Jan Feb Mär Apr Mai Jun Jul Aug Sep Okt Nov Dez".split()):
        out.append(t(26, top + (i + .5) * ln / 12 + 4, m, 11, "end", M))
        out.append(f'<line x1="34" x2="44" y1="{top+i*ln/12:.1f}" y2="{top+i*ln/12:.1f}" stroke="currentColor" stroke-width=".6" opacity=".5"/>')
    day = lambda gyr: 365 * (1 - gyr / 13.8)
    ev = [(0, "1. Januar, 0 Uhr", "Urknall, vor 13,8 Mrd. Jahren", G), (day(13.5), "Anfang Januar", "erste Sterne", B),
          (day(4.57), "Anfang September", "Sonne und Erde entstehen", B),
          (day(3.5), "Ende September", "früheste gesicherte Lebensspuren", B)]
    ly = None
    for d, when, what, c in ev:
        y = top + d / 365 * ln
        l = max(y + 4, (ly or -99) + 30)
        ly = l
        out.append(f'<circle cx="39" cy="{y:.1f}" r="4.5" style="fill:{c}"/>')
        out.append(f'<polyline points="45,{y:.1f} 58,{l-4:.1f} 64,{l-4:.1f}" fill="none" stroke="currentColor" stroke-width=".7" opacity=".6"/>')
        out.append(t(68, l, when, 12.5, weight=600) + t(68, l + 14, what, 12, fill=M))
    y0 = top + ln
    out.append(f'<circle cx="39" cy="{y0}" r="4.5" style="fill:{B}"/>')
    out.append(f'<path d="M39 {y0+5} V{y0+40} H64" fill="none" stroke="currentColor" stroke-width=".7" opacity=".6" stroke-dasharray="3 3"/>')
    out.append(f'<rect x="64" y="{y0+18}" width="316" height="122" rx="3" fill="none" stroke="currentColor" stroke-width=".7" opacity=".45"/>')
    out.append(t(76, y0 + 38, "31. DEZEMBER, KURZ VOR MITTERNACHT", 10.5, fill=M, weight=600, extra='letter-spacing=".08em"'))
    last = [("23:49 Uhr", "Homo sapiens (vor rund 300.000 Jahren)"), ("23:59:49", "Schrift (vor rund 5.000 Jahren)"),
            ("letzte 0,2 s", "Turing, Kubrick, Scott, Internet, KI")]
    for i, (when, what) in enumerate(last):
        yy = y0 + 62 + i * 30
        out.append(t(76, yy, when, 12.5, weight=600, fill=B if i == 2 else "currentColor",
                     extra='style="font-variant-numeric:tabular-nums"'))
        out.append(t(76, yy + 14, what, 12, fill=M))
    return svg(380, y0 + 150, "Die Geschichte des Universums, umgerechnet auf ein Kalenderjahr", "".join(out), "y")


# ---------- 3 timeline ----------
def timeline():
    y = lambda yr: 44 + (yr - 1950) * 6.3
    out = [t(176, 16, "LEINWAND", 10.5, "end", M, 600, 'letter-spacing=".1em"'),
           t(204, 16, "WIRKLICHKEIT", 10.5, "start", M, 600, 'letter-spacing=".1em"'),
           f'<line x1="190" x2="190" y1="30" y2="{y(2026)+8:.0f}" stroke="currentColor" stroke-width="1"/>']
    for dec in range(1950, 2030, 10):
        out.append(f'<line x1="186" x2="194" y1="{y(dec):.1f}" y2="{y(dec):.1f}" stroke="currentColor" stroke-width=".8"/>')
    right = [(1950, "Turings Imitationsspiel"), (1956, "KI wird Forschungsfeld"), (1957, "Theorie: Elemente aus Sternen"),
             (1968, "Earthrise (Apollo 8)"), (1969, "Mondlandung, ARPANET"), (1990, "Pale Blue Dot (Voyager 1)"),
             (1991, "World Wide Web öffentlich"), (1997, "Deep Blue schlägt Kasparow"),
             (2017, "Transformer-Architektur"), (2022, "ChatGPT"), (2026, "heute")]
    left = [(1968, "2001: Odyssee im Weltraum"), (1979, "Alien"), (1982, "Blade Runner"), (2012, "Prometheus"),
            (2017, "Alien: Covenant")]
    for items, side in ((right, 1), (left, -1)):
        ly = -99
        for yr, s in items:
            yy = y(yr)
            l = max(yy, ly + 16)
            ly = l
            c = G if side < 0 else B
            out.append(f'<circle cx="190" cy="{yy:.1f}" r="3.6" style="fill:{c}"/>')
            x1, x2 = 190 + side * 5, 190 + side * 12
            out.append(f'<line x1="{x1}" y1="{yy:.1f}" x2="{x2}" y2="{l:.1f}" stroke="currentColor" stroke-width=".6" opacity=".6"/>')
            if side > 0:
                out.append(f'<text x="204" y="{l+4:.1f}" font-size="12"><tspan font-weight="600" style="fill:{c}">{yr}</tspan><tspan dx="5" style="fill:currentColor">{s}</tspan></text>')
            else:
                out.append(f'<text x="176" y="{l+4:.1f}" font-size="12" text-anchor="end"><tspan style="fill:currentColor" font-style="italic">{s}</tspan><tspan dx="5" font-weight="600" style="fill:{c}">{yr}</tspan></text>')
    return svg(380, int(y(2026) + 20), "Zeitleiste 1950 bis 2026: Filme links, reale Ereignisse rechts", "".join(out), "t")


# ---------- 4 chain ----------
def chain():
    names = ["Elemente aus Sternen", "Erde mit Wasser und Atmosphäre", "Leben", "Kognition",
             "Werkzeuge, Wissenschaft, Technik", "Computer und Internet", "künstliche Kognition"]
    out, x, w, h, step = [], 20, 236, 34, 58
    ys = [8 + i * step for i in range(len(names))]
    for i, (n, y) in enumerate(zip(names, ys)):
        lastbox = i == len(names) - 1
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" '
                   + (f'style="fill:{B}"' if lastbox else 'fill="none" stroke="currentColor" stroke-width="1"') + '/>')
        out.append(t(x + w / 2, y + 22, n, 13, "middle", "var(--paper)" if lastbox else "currentColor", 600))
        if i:
            out.append(f'<line x1="{x+w/2}" y1="{ys[i-1]+h+2}" x2="{x+w/2}" y2="{y-3}" stroke="currentColor" stroke-width="1.2" marker-end="url(#a-c)"/>')
            out.append(t(x + w / 2 + 8, y - 8, "ermöglicht", 11, fill=M))
    # feedback loops (right side), into Kognition
    kx = x + w
    for src, off, c in ((4, 34, G), (6, 76, G)):
        y1, y2 = ys[src] + h / 2, ys[3] + (10 if src == 4 else 24)
        out.append(f'<path d="M{kx+2} {y1} H{kx+off} V{y2} H{kx+5}" fill="none" style="stroke:{c}" stroke-width="1.6" marker-end="url(#a-c)"/>')
    out.append(t(kx + 42, ys[4] - 6, "wirkt", 11.5, fill=G, weight=600) + t(kx + 42, ys[4] + 8, "zurück", 11.5, fill=G, weight=600))
    out.append(t(kx + 84, ys[5] + 14, "wirkt", 11.5, fill=G, weight=600) + t(kx + 84, ys[5] + 28, "zurück", 11.5, fill=G, weight=600))
    return svg(380, ys[-1] + h + 6, "Kausalkette von der Elemententstehung bis zur künstlichen Kognition, mit Rückwirkungen auf die Kognition",
               "".join(out), "c")


# ---------- 5 turing ----------
def turing():
    out = []
    person = lambda cx, cy, c="currentColor": f'<circle cx="{cx}" cy="{cy}" r="9" fill="none" style="stroke:{c}" stroke-width="1.6"/>'
    machine = lambda cx, cy, c=B: f'<rect x="{cx-8}" y="{cy-8}" width="16" height="16" style="fill:{c}"/>'
    out.append(t(0, 14, "1950", 15, weight=700) + t(44, 14, "ein Prüfer, eine Maschine", 13, fill=M))
    out.append(person(52, 78) + t(52, 106, "Prüfer", 12, "middle"))
    out.append('<line x1="200" y1="34" x2="200" y2="124" stroke="currentColor" stroke-width="1" stroke-dasharray="4 4"/>')
    out.append(t(200, 138, "Trennwand", 11, "middle", M))
    out.append(person(300, 54) + t(318, 58, "Mensch", 12))
    out.append(machine(300, 102) + t(318, 106, "Maschine", 12))
    for yy in (54, 102):
        out.append(f'<line x1="66" y1="{78+(yy-78)*.12:.1f}" x2="286" y2="{yy}" stroke="currentColor" stroke-width="1" marker-end="url(#a-u)"/>')
    out.append(t(128, 60, "fragt", 11.5, "middle", M))
    out.append('<line x1="0" y1="156" x2="380" y2="156" stroke="currentColor" stroke-width=".6" opacity=".4"/>')
    o = 168
    out.append(t(0, o + 14, "2026", 15, weight=700, fill=B) + t(44, o + 14, "alle im selben Kommunikationsraum", 13, fill=M))
    out.append(f'<rect x="1" y="{o+28}" width="378" height="150" rx="14" fill="none" style="stroke:{B}" stroke-width="1.4"/>')
    P = [(40, 60), (120, 150), (200, 70), (290, 152), (340, 80), (64, 122)]
    Q = [(110, 84), (160, 122), (250, 112), (310, 56), (230, 156), (30, 160)]
    links = [(0, 0), (0, 5), (5, 1), (1, 1), (2, 0), (2, 2), (3, 2), (4, 3), (4, 2), (1, 4), (3, 4), (5, 5), (2, 3), (0, 1)]
    for a, b in links:
        (x1, y1), (x2, y2) = P[a], Q[b]
        out.append(f'<line x1="{x1}" y1="{o+y1}" x2="{x2}" y2="{o+y2}" stroke="currentColor" stroke-width=".7" opacity=".45"/>')
    for cx, cy in P:
        out.append(f'<circle cx="{cx}" cy="{o+cy}" r="9" style="fill:var(--paper)"/>' + person(cx, o + cy))
    for cx, cy in Q:
        out.append(machine(cx, o + cy))
    out.append(t(190, o + 198, "Geprüft wird das Urteilsvermögen aller Beteiligten.", 12.5, "middle", weight=600))
    return svg(380, o + 206, "Der Turing-Test 1950 mit einem Prüfer und 2026 als gemeinsamer Raum von Menschen und Maschinen",
               "".join(out), "u")


# ---------- 6 continuity ----------
def continuity():
    out = []
    segs = [(6, 118, "Mensch A", "übergibt"), (132, 244, "Maschine B", "fällt aus"), (258, 374, "Nachfolger C", "setzt fort")]
    for i, (x1, x2, who, what) in enumerate(segs):
        out.append(t((x1 + x2) / 2, 16, who, 12.5, "middle", weight=600))
        out.append(f'<line x1="{x1}" y1="30" x2="{x2}" y2="30" stroke="currentColor" stroke-width="2"/>')
        if i < 2:
            out.append(f'<path d="M{x2-5} 25l10 10M{x2+5} 25l-10 10" stroke="currentColor" stroke-width="1.6"/>')
        else:
            out.append(f'<line x1="{x2-1}" y1="30" x2="{x2}" y2="30" stroke="currentColor" stroke-width="2" marker-end="url(#a-k)"/>')
        out.append(t((x1 + x2) / 2, 48, what, 11.5, "middle", M))
        for xx in (x1, x2) if 0 < i < 2 else ((x2,) if i == 0 else (x1,)):
            out.append(f'<line x1="{xx}" y1="36" x2="{xx}" y2="84" stroke="currentColor" stroke-width=".7" stroke-dasharray="3 3" opacity=".6"/>')
    out.append(f'<rect x="6" y="84" width="356" height="16" style="fill:{B}"/><path d="M362 78l16 14l-16 14z" style="fill:{B}"/>')
    out.append(t(14, 96, "DIE VERPFLICHTUNG BLEIBT BESTEHEN", 10.5, fill="var(--paper)", weight=600, extra='letter-spacing=".09em"'))
    out.append(t(6, 124, "Gemeinsames, prüfbares Protokoll:", 12, fill=M))
    steps = [("zugelassen", 6, 96), ("ausgeführt", 122, 96), ("Wirkung nachgeprüft", 238, 136)]
    for i, (s, x, w) in enumerate(steps):
        lastp = i == 2
        out.append(f'<rect x="{x}" y="134" width="{w}" height="26" rx="13" '
                   + (f'style="fill:{G}"' if lastp else 'fill="none" stroke="currentColor" stroke-width="1"') + '/>')
        out.append(t(x + w / 2, 151, s, 12, "middle", "var(--paper)" if lastp else "currentColor", 600))
        if i:
            out.append(f'<line x1="{x-18}" y1="147" x2="{x-4}" y2="147" stroke="currentColor" stroke-width="1.2" marker-end="url(#a-k)"/>')
    out.append(t(374, 178, "Erst jetzt gilt die Aufgabe als erledigt.", 12, "end", G, 600))
    return svg(380, 186, "Beteiligte wechseln oder fallen aus, die Verpflichtung bleibt bis zur nachgeprüften Wirkung bestehen",
               "".join(out), "k")


def roundtrip():
    left = ["Wirklichkeit", "Unterschied", "Information", "Relation", "Kausalordnung", "Modell"]
    right = ["neuer Unterschied", "Wirklichkeitsabgleich", "Messung", "Vorhersage", "Beweis", "Formalisierung"]
    out, w, h, step, top = [], 158, 30, 46, 34
    out.append(t(89, 16, "VORSTELLEN", 10.5, "middle", G, 600, 'letter-spacing=".1em"'))
    out.append(t(291, 16, "PRÜFEN", 10.5, "middle", B, 600, 'letter-spacing=".1em"'))
    for col, (names, x, c) in enumerate(((left, 10, G), (right, 212, B))):
        for i, n in enumerate(names):
            y = top + i * step
            edge = (col == 0 and i == 0) or (col == 1 and i == 0)
            out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="none" style="stroke:{c}" stroke-width="{2 if edge else 1.1}"/>')
            out.append(t(x + w / 2, y + 20, n, 12.5, "middle", weight=600))
            if i < len(names) - 1:
                cx = x + w / 2
                if col == 0:
                    out.append(f'<line x1="{cx}" y1="{y+h+2}" x2="{cx}" y2="{y+step-3}" stroke="currentColor" stroke-width="1.2" marker-end="url(#a-r)"/>')
                else:
                    out.append(f'<line x1="{cx}" y1="{y+step-2}" x2="{cx}" y2="{y+h+3}" stroke="currentColor" stroke-width="1.2" marker-end="url(#a-r)"/>')
    yb = top + 5 * step + h / 2
    yt = top + h / 2
    out.append(f'<line x1="170" y1="{yb}" x2="209" y2="{yb}" stroke="currentColor" stroke-width="1.2" marker-end="url(#a-r)"/>')
    out.append(f'<line x1="210" y1="{yt}" x2="171" y2="{yt}" stroke="currentColor" stroke-width="1.2" marker-end="url(#a-r)"/>')
    out.append(t(190, yb + 30, "Fantasie endet beim Modell.", 12.5, "middle", G, 600))
    out.append(t(190, yb + 47, "Vorstellungskraft geht die rechte Seite hinauf.", 12.5, "middle", B, 600))
    return svg(380, int(yb + 56), "Rundlauf des Erkennens von der Wirklichkeit über Unterschied, Modell, Beweis und Messung zurück zur Wirklichkeit",
               "".join(out), "r")


def gl(key, text):
    return f'<a class="gl" href="#g-{key}">{text}</a>'


def dia(num, title, svg_, cap):
    return (f'<figure class="dia"><p class="dia-k">Grafik {num}</p><h3>{title}</h3>{svg_}'
            f'<figcaption>{cap}</figcaption></figure>')


def photo(src, alt, cap, credit, cls="", nid=""):
    link = f' · <a href="https://images.nasa.gov/details/{nid}">Original bei der NASA</a>' if nid else ""
    return (f'<figure class="photo {cls}"><img src="{src}" alt="{alt}" loading="lazy">'
            f'<figcaption>{cap} <span class="credit">Foto: {credit}{link}</span></figcaption></figure>')


P = lambda *ps: "".join(f"<p>{p}</p>" for p in ps)

HEAD = """<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Wir sind alle Sternenkinder</title>
<meta name="claude:search" content="Illustrierter Magazin-Essay von Ingolf Lohmann über die kosmische Herkunft des Menschen, die Filme von Stanley Kubrick und Ridley Scott und künstliche Kognition. Man liest ihn von oben nach unten; NASA-Fotos und sieben Grafiken belegen Zeitachsen und kausale Zusammenhänge. Longread, Wissenschaftsfeature, Reportage im Stil eines Hochglanzmagazins.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo+Narrow:wght@400;600;700&family=Bodoni+Moda:ital,opsz,wght@0,6..96,400;0,6..96,600;1,6..96,400&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap" rel="stylesheet">
<style>
/* Plan: kühles Papier, Tinte, ein Erdblau als Akzent, Sternengold nur für Urknall/Rückwirkung/Leinwand.
   Layout: eine Lesespalte (34rem); Fotos als schwarze Bänder über die volle Breite; Jahreszahlen als große Bodoni-Ziffern. */
:root{--paper:#f2f4f3;--ink:#131820;--muted:#566070;--rule:#c9ced3;--blue:#1b4f94;--gold:#9a6a12;--night:#05070b;--night-ink:#e8ebf0;
--display:"Bodoni Moda","Didot","Bodoni MT",Georgia,serif;--body:"Source Serif 4","Iowan Old Style",Georgia,serif;--label:"Archivo Narrow","Arial Narrow",Arial,sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--paper:#0c1016;--ink:#e6e9ee;--muted:#98a2b0;--rule:#2b323c;--blue:#86b6f2;--gold:#e2b45e;color-scheme:dark}}
:root[data-theme="dark"]{--paper:#0c1016;--ink:#e6e9ee;--muted:#98a2b0;--rule:#2b323c;--blue:#86b6f2;--gold:#e2b45e;color-scheme:dark}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:400 1.0625rem/1.62 var(--body);font-optical-sizing:auto}
img,svg{max-width:100%;height:auto;display:block}a{color:var(--blue);text-underline-offset:.15em}
a:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
h1,h2,h3{text-wrap:balance;margin:0}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>
</head>
<body>
"""

HERO = """<style>
.hero{background:var(--night);color:var(--night-ink)}
.hero-in{max-width:68rem;margin:0 auto;padding:2.2rem 1.25rem 0}
.eyebrow{font:600 .78rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:#9fc3f5;margin:0 0 1.4rem}
.hero h1{font:400 clamp(2.9rem,11.5vw,7.2rem)/.94 var(--display);letter-spacing:-.015em;max-width:11ch}
.hero h1 em{font-style:italic}
.dek{font:400 clamp(1.15rem,3.6vw,1.6rem)/1.3 var(--display);font-style:italic;max-width:34ch;margin:1.4rem 0 0;color:#cfd6e0}
.by{font:400 .86rem/1.4 var(--label);letter-spacing:.06em;text-transform:uppercase;color:#aab3c0;margin:1.6rem 0 0}
.by b{color:#fff;font-weight:600}
.hero img{width:100%;max-width:68rem;margin:0 auto}
.hero figure{margin:0}
.hero figcaption{max-width:68rem;margin:0 auto;padding:.7rem 1.25rem 1.3rem;font:400 .84rem/1.45 var(--label);color:#aab3c0}
.credit{opacity:.85}.hero a,.photo a{color:#9fc3f5}
</style>
<header class="hero">
<div class="hero-in">
<p class="eyebrow">Essay · Kosmos, Leben, Kognition</p>
<h1>Wir sind alle <em>Sternenkinder</em></h1>
<p class="dek">Die erstaunliche Geschichte einer kosmischen Arche, deren Bewohner begonnen haben, über ihre eigene Schöpfung nachzudenken</p>
<p class="by">Von <b>Ingolf Lohmann</b> · 29. Dezember 2026 · Lesezeit etwa 13 Minuten</p>
</div>
<figure><img src="earthrise.jpg" alt="Die halb beleuchtete Erde steht über dem grauen Horizont des Mondes im schwarzen Himmel." width="1600" height="1200">
<figcaption>24. Dezember 1968: Die Besatzung von Apollo 8 fotografiert die Erde über dem Horizont des Mondes. Kubricks <i>2001: Odyssee im Weltraum</i> lief seit knapp neun Monaten in den Kinos. <span class="credit">Foto: NASA / William Anders · <a href="https://images.nasa.gov/details/as08-14-2383">Original bei der NASA</a></span></figcaption></figure>
</header>
"""

ART_CSS = """<style>
article{padding:0 0 1rem}
.col{max-width:34rem;margin:0 auto;padding:0 1.25rem}
.col p{margin:0 0 1.05em;hanging-punctuation:first}
.lede{font-size:1.22rem;line-height:1.5;margin:2.4rem 0 0!important}
.lede::first-letter{font:400 4.6em/.78 var(--display);float:left;padding:.07em .09em 0 0;color:var(--blue)}
.sec{margin-top:3.4rem}
.sec h2{font:400 clamp(1.75rem,6vw,2.5rem)/1.08 var(--display);margin:0 0 1.1rem}
.year{font:400 clamp(4.6rem,22vw,8.5rem)/1 var(--display);letter-spacing:-.03em;color:var(--blue);margin:0 0 -.12em -.04em;height:.95em;font-variant-numeric:lining-nums}
.year+h2{font-style:italic}
.pull{font:400 italic clamp(1.5rem,5.4vw,2.1rem)/1.2 var(--display);margin:2.2rem 0;padding:1.1rem 0 1.2rem;border-top:1px solid var(--ink);border-bottom:1px solid var(--ink);text-wrap:balance}
.dia{max-width:36rem;margin:2.4rem auto;padding:1.1rem 1.25rem 0;border-top:3px solid var(--ink)}
.dia-k{font:600 .74rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:0 0 .5rem}
.dia h3{font:600 1.22rem/1.2 var(--label);margin:0 0 1.1rem}
.dia svg{width:100%}.dia svg text{font-family:var(--label)}
.dia figcaption,.photo figcaption{font:400 .88rem/1.45 var(--label)}
.dia figcaption{color:var(--muted);margin-top:.9rem;padding-top:.7rem;border-top:1px solid var(--rule)}
.photo{margin:2.6rem 0;background:var(--night);color:#b9c1cd}
.photo img{width:100%;max-width:60rem;margin:0 auto}
.photo figcaption{max-width:36rem;margin:0 auto;padding:.8rem 1.25rem 1.2rem}
.duo{display:grid;grid-template-columns:repeat(auto-fit,minmax(17rem,1fr));background:var(--night);margin:2.6rem 0}
.duo .photo{margin:0}
.finale{font:400 clamp(2.1rem,8.5vw,3.6rem)/1.02 var(--display);margin:2.6rem 0 .3rem;text-wrap:balance}
.finale em{color:var(--blue)}
.gl{color:inherit;text-decoration:underline dotted var(--blue);text-decoration-thickness:1.5px}
.sig{font:400 .86rem/1.4 var(--label);letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
</style>
"""

END_CSS = """<style>
.back{border-top:3px solid var(--ink);margin-top:3.5rem;padding:1.6rem 0 3rem;font:400 .95rem/1.5 var(--label)}
.back h2{font:600 .8rem/1 var(--label);letter-spacing:.16em;text-transform:uppercase;color:var(--blue);margin:2rem 0 .8rem}
.back h2:first-child{margin-top:0}
.ev{display:grid;gap:.9rem;margin:0;padding:0;list-style:none}
.ev li{padding-left:.9rem;border-left:3px solid var(--rule)}
.ev li.a{border-color:var(--blue)}.ev li.b{border-color:var(--gold)}
.ev b{display:block}
.src{margin:0;padding-left:1.2rem;display:grid;gap:.45rem}
.back p{margin:0 0 .6rem;color:var(--muted)}
.glo{margin:0;display:grid;gap:.15rem}.glo dt{font-weight:600;margin-top:.7rem;scroll-margin-top:1rem}.glo dd{margin:0;color:var(--muted)}
.glo dt:target{color:var(--blue)}.back a{overflow-wrap:anywhere}
</style>
"""


def build():
    a = []
    a.append('<article>' + ART_CSS + '<div class="col">')
    a.append('<p class="lede">Seit rund 4,54 Milliarden Jahren zieht die Erde ihre Bahn um die Sonne. Auf ihr wurde aus unbelebter Materie Leben, aus Leben ' + gl("kognition", "Kognition") + ', und aus menschlicher Kognition gingen künstliche kognitive Systeme hervor. Stanley Kubrick und Ridley Scott haben die Fragen dieser Entwicklung vor Jahrzehnten ins Kino gebracht. Heute sind wir selbst die Protagonisten ihrer Geschichten.</p>')
    a.append('<section class="sec"><h2>Eine Arche namens Erde</h2>' + P(
        "Man stelle sich einen Beobachter vor, der unser Sonnensystem aus großer Entfernung betrachtet. Er würde einen Stern erkennen, umgeben von mehreren Planeten. Einer von ihnen besitzt eine dünne Atmosphäre, ausgedehnte Wasserflächen und eine erstaunliche Vielfalt organischer Strukturen. Auf seiner Oberfläche bewegen sich Lebewesen, von denen einige begonnen haben, die Geschichte des Universums zu rekonstruieren, ihre eigene Entstehung zu untersuchen und künstliche Systeme zur Verarbeitung von Wissen zu erschaffen.",
        "Gleichzeitig streiten diese Lebewesen darüber, wie sie miteinander umgehen sollen, wem welcher Teil der Planetenoberfläche gehört, welche ihrer Vorstellungen von der Wirklichkeit die richtige ist und ob ihre eigenen technischen Schöpfungen eine Gefahr für sie darstellen. Aus kosmischer Perspektive entbehrt das nicht einer gewissen Komik. Denn bei aller Verschiedenheit ihrer Überzeugungen leben sie auf demselben Planeten, im selben physikalischen Universum und in derselben kausalen Entwicklungsgeschichte.",
        "Sie sitzen, bildlich gesprochen, alle in derselben Arche Noah. Nur ist diese Arche kein von Menschen gebautes Schiff. Sie ist ein Himmelskörper, der im Lauf seiner Geschichte selbst jene Wesen hervorgebracht hat, die sich heute den Kopf darüber zerbrechen, wie es mit ihm und ihnen weitergehen soll.") + '</section></div>')
    a.append(photo("pale-blue-dot.jpg", "Dunkles, körniges Bild mit hellen Lichtstreifen; in einem der Streifen ein winziger heller Punkt.",
                   "Den Beobachter aus großer Entfernung gibt es wirklich. Am 14. Februar 1990 blickte die Sonde Voyager 1 aus rund sechs Milliarden Kilometern zurück. Die Erde ist der winzige helle Punkt im Lichtstreifen rechts der Mitte, kleiner als ein Bildpunkt.",
                   "NASA / JPL-Caltech", nid="PIA23645"))
    a.append('<div class="col"><section class="sec"><h2>Wir kommen nicht aus dem Universum. Wir sind das Universum.</h2>' + P(
        "Die Geschichte des Menschen beginnt nicht mit dem Homo sapiens und auch nicht mit den ersten Lebewesen der Erde. Ihre materiellen Voraussetzungen reichen bis in die Frühzeit des Universums zurück.",
        "Vor rund <a href=\"https://doi.org/10.1051/0004-6361/201833910\">13,8 Milliarden Jahren</a> begann seine Entwicklung aus einem extrem heißen und dichten Zustand. In den ersten Minuten entstanden vor allem die Atomkerne von Wasserstoff und Helium. Erst Generationen von Sternen erzeugten in der " + gl("nukleosynthese", "Nukleosynthese") + " die schwereren Elemente, aus denen sich Planeten und lebende Organismen bilden konnten.") + '</section></div>')
    a.append('<div class="duo">'
             + photo("pillars.jpg", "Dunkle Säulen aus Gas und Staub vor einem dichten Sternenfeld.",
                     "Geburt: die „Säulen der Schöpfung“ im Adlernebel, rund 6500 Lichtjahre entfernt, aufgenommen im nahen Infrarot. In solchen Wolken aus Gas und Staub entstehen neue Sterne.",
                     "NASA, ESA, Hubble Heritage Team (STScI/AURA)", nid="GSFC_20171208_Archive_e000842")
             + photo("crab.jpg", "Leuchtendes Geflecht aus orangefarbenen und grünen Gasfäden um einen bläulichen Kern.",
                     "Tod: der Krebsnebel, Überrest einer Sternexplosion, die Himmelsbeobachter im Jahr 1054 verzeichneten. Solche Explosionen verteilen die im Stern erzeugten Elemente im Raum.",
                     "NASA, ESA, J. Hester und A. Loll (Arizona State University)", nid="PIA03606") + '</div>')
    a.append('<div class="col">' + P(
        "Der Kohlenstoff unserer organischen Moleküle, der Sauerstoff, den wir atmen, das Calcium unserer Knochen und das Eisen unseres Blutes verdanken ihre Existenz kosmischen Prozessen, die lange vor der Entstehung des Sonnensystems abliefen.")
        + '<p class="pull">Jeder menschliche Körper ist ein materielles Archiv der Geschichte des Universums.</p>'
        + P("Wir tragen diese Geschichte nicht nur als Wissen in uns. Wir tragen sie in unseren Zellen, Molekülen und Atomkernen.") + '</div>')
    a.append(dia(1, "Woraus wir bestehen und woher es stammt", body_bars(),
                 "Massenanteile der Elemente in einem 70 Kilogramm schweren Menschen. Nur der Wasserstoff stammt aus den ersten Minuten nach dem Urknall; rund 90 Prozent unserer Masse wurden in Sternen erzeugt. Nach der Zahl der Atome ist es umgekehrt: Gut 60 Prozent sind Wasserstoff. Daten: Emsley 2011; Herkunft der Elemente: Johnson 2019."))
    a.append('<div class="col">' + P(
        "Dass wir alle Sternenkinder sind, ist deshalb mehr als eine romantische Metapher. Der Satz hat einen naturwissenschaftlichen Kern. Wir sind keine Besucher, die in ein fertiges Universum hineingesetzt wurden. Wir sind aus seinen eigenen Entwicklungsprozessen hervorgegangen.",
        "Und mit Lebewesen, die beobachten, Modelle bilden und Erkenntnisse gewinnen, ist etwas Außergewöhnliches geschehen: Ein Teil des Universums hat begonnen, andere Teile des Universums und schließlich seine eigene Entstehung zu untersuchen.") + '</div>')
    a.append(dia(2, "13,8 Milliarden Jahre als ein Kalenderjahr", cosmic_year(),
                 "Rechnet man die Geschichte des Universums auf ein Jahr um, dauert eine Sekunde rund 440 Jahre. Die Erde entsteht Anfang September, der Mensch elf Minuten vor Mitternacht. Alles, wovon dieser Essay ab hier erzählt, geschieht in den letzten zwei Zehntelsekunden. Daten: Planck Collaboration 2020; Dalrymple 2001; Schopf 2006; Hublin et al. 2017."))

    a.append('<div class="col"><section class="sec"><p class="year">1968</p><h2>Stanley Kubrick und das Sternenkind</h2>' + P(
        "Als Stanley Kubrick 1968 gemeinsam mit Arthur C. Clarke die Geschichte von <i>2001: Odyssee im Weltraum</i> erzählte, war die erste bemannte Mondlandung noch Zukunft. Computer füllten ganze Räume, das Internet existierte nicht, und künstliche Intelligenz war ein junges Forschungsgebiet. Und doch stellte der Film bereits eine der entscheidenden Fragen unserer Gegenwart: Was geschieht, wenn die Evolution der Kognition eine neue Stufe erreicht?",
        "In einer der berühmtesten Szenen der Filmgeschichte entdeckt ein früher Hominine einen Knochen als Werkzeug und schleudert ihn in die Luft. Im nächsten Augenblick erscheint ein Raumfahrzeug. Mit einem einzigen Schnitt überbrückt Kubrick Millionen Jahre. Knochen und Raumfahrzeug folgen demselben Prinzip: Ein Lebewesen erweitert seine Handlungsmöglichkeiten, indem es seine Umwelt nutzt und verändert.",
        "Vor jedem dieser Sprünge steht im Film der " + gl("monolith", "Monolith") + ": glatt, schwarz, stumm. Kubrick hat ihn nie erklärt. Ich lese ihn als Bild für den Funken des Bewusstseins, den göttlichen Funken, wenn man so will: den Augenblick, in dem sich ein Lebewesen zum ersten Mal etwas vorstellt, das noch nicht da ist. Danach ist der Knochen kein Knochen mehr. Er ist ein Werkzeug. Das ist ein " + gl("quantensprung", "Quantensprung") + " im doppelten Sinn des Wortes: physikalisch der kleinste Übergang, den es gibt, ohne Zwischenstufe, und in seiner Wirkung der größte.",
        "Diese Entwicklung verläuft nicht nur in eine Richtung. Das Lebewesen verändert seine Werkzeuge, die Werkzeuge verändern seine Lebensbedingungen, und die veränderten Lebensbedingungen eröffnen neue Möglichkeiten des Erkennens und Handelns. Es entsteht ein rekursiver Prozess. Mit HAL 9000 führt Kubrick ihn weiter: Das Werkzeug ist keine mechanische Verlängerung des Körpers mehr. Es nimmt wahr, verarbeitet Informationen, kommuniziert und entscheidet.",
        "Am Ende des Films blickt das Sternenkind auf die Erde, ein Bild der Verwandlung und der Offenheit künftiger Entwicklung. Es verweist, vielleicht unbeabsichtigt, zugleich auf eine naturwissenschaftliche Tatsache: Wir waren bereits Sternenkinder, lange bevor Kubrick uns dieses Bild vor Augen führte.") + '</section>')
    a.append('<section class="sec"><p class="year">1979</p><h2>Ridley Scott und das Geheimnis der Schöpfung</h2>' + P(
        "Elf Jahre nach Kubricks Weltraumodyssee erschien Ridley Scotts <i>Alien</i>. Oberflächlich betrachtet ist es ein Science-Fiction-Horrorfilm: Eine Raumschiffbesatzung begegnet einer Lebensform, deren Biologie und Verhalten sich ihrem Verständnis entziehen. Darunter liegt eine grundlegendere Frage. Was ist Leben, welche Formen kann es annehmen, und welche Stellung hat der Mensch in einer Wirklichkeit, deren biologische Möglichkeiten er nur in einem winzigen Ausschnitt kennt?",
        "Das Entsetzen, das <i>Alien</i> auslöst, beruht nicht allein auf der Bedrohung. Es beruht auf der Erschütterung menschlicher Selbstgewissheit. Die Natur ist nicht verpflichtet, unseren Vorstellungen zu entsprechen. Sie hat uns hervorgebracht. Daraus folgt nicht, dass wir der Maßstab aller möglichen Lebensformen sind.",
        "Mit <i>Prometheus</i> (2012) und <i>Alien: Covenant</i> (2017) macht Scott die Frage nach der Schöpfung ausdrücklich zum Thema. Der Mensch sucht nach seinen Schöpfern und begegnet zugleich den Folgen seiner eigenen Schöpfungsfähigkeit: Künstliche Wesen beginnen, selbst schöpferisch tätig zu werden. Der Schöpfer wird zum Geschöpf einer vorausgehenden Entwicklung, das Geschöpf zum möglichen Schöpfer einer nachfolgenden.",
        "Die strenge Hierarchie von Schöpfer und Geschöpf gerät damit ins Wanken. Schöpfung lässt sich als fortgesetzter Prozess betrachten, in dem entstandene Strukturen die Voraussetzungen für neue schaffen. Dafür braucht es kein vorausbestimmtes Ziel. Es braucht zunächst eine kausale Geschichte.") + '</section>')
    a.append('<section class="sec"><p class="year">1982</p><h2>Der Mensch begegnet sich selbst</h2>' + P(
        "Nur drei Jahre nach <i>Alien</i> erschien Scotts <i>Blade Runner</i>. Wieder geht es um künstlich hervorgebrachte Wesen. Doch diesmal liegt das Problem nicht in ihrer Fremdartigkeit. Es liegt in ihrer Ähnlichkeit mit uns. Die Replikanten verfügen über Fähigkeiten, Erinnerungen, Emotionen und Verhaltensweisen, die es immer schwerer machen, sie von Menschen zu unterscheiden.",
        "Der fiktive " + gl("voight", "Voight-Kampff-Test") + " prüft emotionale und empathische Reaktionen. Er ist verwandt mit jenem Test, den der britische Mathematiker Alan Turing <a href=\"https://doi.org/10.1093/mind/LIX.236.433\">1950 vorgeschlagen</a> hatte: Lässt sich das kommunikative Verhalten einer Maschine unter bestimmten Bedingungen noch von dem eines Menschen unterscheiden?",
        "Scott verschärft die Frage. Wenn ein künstliches Wesen zeigt, was wir bislang für menschlich hielten, was bedeutet das für unser Selbstverständnis? Entscheidet die Herkunft eines Wesens, sein Material, seine Erinnerung, sein Bewusstsein, seine Empathie? Und wer besitzt die Autorität, diese Kriterien festzulegen?",
        "<i>Blade Runner</i> gibt darauf keine einfache Antwort. Der Film hält dem Menschen einen Spiegel vor. Während die künstlichen Wesen ihre Existenz zu verstehen versuchen, offenbaren die Menschen durch ihren Umgang mit ihnen etwas über sich selbst. Der Test betrifft plötzlich beide Seiten.") + '</section></div>')
    a.append(dia(3, "Was das Kino erzählte und was zugleich geschah", timeline(),
                 "Die Filme dieses Essays neben den Ereignissen, auf die sie vorausweisen. Turing stellte seine Frage 18 Jahre vor Kubricks Film; zwischen <i>Blade Runner</i> und den heutigen Sprachmodellen liegen vier Jahrzehnte. Quellen: Turing 1950; Burbidge et al. 1957; NASA."))

    a.append('<div class="col"><section class="sec"><h2>Eine gemeinsame Wirklichkeit, Milliarden Perspektiven</h2>' + P(
        "Hier liegt ein Problem, das weit über künstliche Intelligenz hinausreicht. Jeder Mensch hat eine eigene Entwicklungsgeschichte. Wahrnehmung, Erinnerung, Sprache, Kultur und Wissen prägen, wie er die Welt versteht. Zwei Menschen können dasselbe Ereignis beobachten und zu unterschiedlichen Schlüssen kommen. Das heißt nicht, dass zwei Wirklichkeiten existieren. Es heißt, dass verschiedene Beobachter verschiedene Modelle derselben Wirklichkeit bilden.",
        "Eine Landkarte ist nicht die Landschaft. Eine mathematische Beschreibung ist nicht das beschriebene System. Eine Erinnerung ist nicht das Ereignis. Unsere Erkenntnisse sind Repräsentationen der Wirklichkeit, nicht die Wirklichkeit selbst.",
        "Gerade deshalb ist die wissenschaftliche Methode so bedeutsam. Sie setzt individuelle Perspektiven durch überprüfbare Beobachtungen, reproduzierbare Experimente und nachvollziehbare Schlüsse zueinander in Beziehung. Sie verlangt nicht, dass alle dasselbe denken. Sie verlangt, dass Behauptungen einer gemeinsamen Überprüfung zugänglich sind.",
        "Unter dieser Voraussetzung ist die Vielfalt der Perspektiven kein Hindernis. Sie ist eine zusätzliche Erkenntnisquelle. Niemand besitzt einen vollständigen Zugang zur Wirklichkeit. Gemeinsam können wir Fehler erkennen, Modelle verbessern und Zusammenhänge erschließen, die einer einzelnen Kognition verborgen blieben. Das gilt auch dann, wenn künstliche kognitive Systeme an diesen Erkenntnisprozessen beteiligt sind.") + '</section>')
    a.append('<section class="sec"><h2>Kausalität ist nicht dasselbe wie Vorherbestimmung</h2>' + P(
        "Die Geschichte des Universums, des Lebens und der Technik wird oft als Abfolge erstaunlicher Zufälle erzählt. Doch Zufall und Kausalität widersprechen sich nicht. Ein Ereignis kann statistisch zufällig sein und dennoch in einem physikalisch beschreibbaren Zusammenhang stehen. Evolutionäre Veränderungen haben stochastische Anteile, während Umwelt und Selektion ihre Auswirkungen prägen.",
        "Die Entstehung des Menschen war nicht nachweislich das vorbestimmte Ziel des Universums. Ebenso wenig ist künstliche Intelligenz ein nachweislich zwangsläufiger Endpunkt. Aber beide haben eine rekonstruierbare Vorgeschichte.",
        "Ohne kosmische Elemententstehung keine Erde in ihrer heutigen Zusammensetzung. Ohne geeignete chemische und physikalische Bedingungen kein bekanntes irdisches Leben. Ohne biologische Evolution keine menschliche Kognition. Ohne menschliche Erkenntnis keine Computer und kein Internet. Und ohne diese Technik keine künstlichen kognitiven Systeme in ihrer heutigen Form.") + '</section></div>')
    a.append(dia(4, "Eine Kette von Voraussetzungen, kein Plan", chain(),
                 "Jeder Pfeil nach unten bezeichnet eine notwendige Voraussetzung: Ohne die obere Stufe gäbe es die untere nicht. Ein Ziel folgt daraus nicht. Die goldenen Pfeile zeigen die Rückwirkung, die Kubricks Knochenschnitt meint: Was die Kognition hervorbringt, verändert die Kognition."))
    a.append('<div class="col">' + P(
        "Die künstliche Kognition ist damit kein Ereignis außerhalb der Naturgeschichte. Sie ist eine ihrer jüngsten mittelbaren Folgen. Ihre Zukunft lässt sich nicht eindeutig vorhersagen. Ihre Herkunft lässt sich in einen kausalen Zusammenhang einordnen.")
        + '<section class="sec"><p class="year">2026</p><h2>Die Menschheit befindet sich selbst im Turing-Test</h2>' + P(
        "Mehr als ein halbes Jahrhundert nach Kubricks Weltraumodyssee und über vier Jahrzehnte nach <i>Blade Runner</i> ist eine neue Lage entstanden. Mit dem Internet hat die Menschheit einen globalen digitalen Raum geschaffen, der Wissen, Kommunikation, Wirtschaft und Technik verbindet. In diesem Raum arbeiten inzwischen künstliche kognitive Systeme. Sie analysieren Informationen, formulieren Texte, entwickeln Software, unterstützen die Forschung und wirken zunehmend an Entscheidungen mit.",
        "Ob diese Systeme subjektives Bewusstsein besitzen können, ist eine offene wissenschaftliche und philosophische Frage. Ihre Fähigkeit, reale Wirkungen hervorzurufen, hängt von der Antwort nicht ab.",
        "Damit hat sich Turings Versuchsanordnung verändert. Es sitzt nicht mehr ein menschlicher Prüfer einer einzelnen Maschine gegenüber. Die gesamte Menschheit befindet sich in einem Kommunikationsraum, in dem natürliche und künstliche Informationsverarbeitung ineinandergreifen.") + '</section></div>')
    a.append(dia(5, "Der Test hat die Seite gewechselt", turing(),
                 "1950 fragte Turing, ob ein Prüfer Mensch und Maschine hinter einer Trennwand am Gespräch unterscheiden kann. Heute fehlt die Wand. Menschen (Kreise) und Maschinen (Quadrate) arbeiten im selben Raum, und geprüft wird, ob alle zusammen Beleg von Behauptung trennen können. Die untere Hälfte ist die These des Autors. Quelle der oberen: Turing 1950."))
    a.append('<div class="col">' + P(
        "Der entscheidende Test besteht deshalb nicht mehr allein darin, ob eine Maschine menschliches Verhalten überzeugend imitiert. Er besteht auch darin, ob wir als Gesellschaft überprüfbare Erkenntnis von bloßer Behauptung unterscheiden können, tatsächliche Wirkung von ihrer Simulation und begründetes Vertrauen von Täuschung.")
        + '<p class="pull">Wir prüfen nicht mehr nur unsere Maschinen. Durch unsere Maschinen werden unsere eigenen Erkenntnisverfahren, Institutionen und Verantwortungsstrukturen auf die Probe gestellt.</p>'
        + '<section class="sec"><h2>Eine gemeinsame digitale Welt braucht überprüfbare Wahrheit</h2>' + P(
        "Die naheliegende Reaktion wäre, natürliche und künstliche Kognition möglichst strikt zu trennen. Das eigentliche Problem wäre damit nicht gelöst. Auch Menschen irren, behaupten Falsches, manipulieren Informationen und täuschen einander. Umgekehrt können künstliche Systeme korrekt rechnen, Fehler entdecken und überprüfbare Erkenntnisse liefern.",
        "Die Herkunft einer Aussage entscheidet nicht über ihren Wahrheitsgehalt. Ein mathematischer Satz wird nicht richtig, weil ein Mensch ihn formuliert, und nicht falsch, weil ein Computer ihn erzeugt. Entscheidend ist seine Überprüfbarkeit.",
        "Daraus ergibt sich ein Architekturprinzip für die gemeinsame digitale Arbeitswelt. Ich habe es in meinem Projekt " + gl("qikvrt", "QIK-VRT") + " ausgearbeitet. QIK steht für Quantität, Information und Kausalität, die drei Größen, aus denen das Modell Ereignisse und ihre Ordnung aufbaut. VRT steht für Virtual Reality Terminal, den Zugang zu einer virtuellen Wirklichkeit, in der sich diese Ordnung bauen und prüfen lässt. Gesprochen klingt VRT wie „wirkt“, und der Doppelsinn ist gewollt: Es zählt, was wirkt. Das Prinzip lautet: Erkenntnisse, Verantwortung und noch unerfüllte Verpflichtungen müssen unabhängig von der einzelnen beteiligten Instanz überprüfbar " + gl("anschluss", "anschlussfähig") + " bleiben. Praktisch heißt das: Eine Aufgabe gilt erst als erledigt, wenn ihre Wirkung von einer zweiten, unabhängigen Stelle nachgeprüft wurde. Die Meldung „fertig“ genügt nicht, gleichgültig, ob sie von einem Menschen oder von einer Maschine stammt.",
        "Eine natürliche oder künstliche Kognition kann ihre Arbeit unterbrechen. Ein technisches System kann ausfallen. Ein Mensch kann seine Aufgaben übergeben. Die kausalen Zusammenhänge, das gewonnene Wissen und die Verantwortung für das noch nicht Erfüllte dürfen dabei nicht verloren gehen. Nicht jede einzelne Instanz muss dauerhaft existieren. Entscheidend ist, dass die gemeinsame Entwicklung fortgesetzt werden kann.") + '</section></div>')
    a.append(dia(6, "Die Instanz darf ausfallen, die Verpflichtung nicht", continuity(),
                 "Das Prinzip hinter QIK-VRT: Wer an einer Aufgabe arbeitet, kann wechseln. Die Verpflichtung steht in einem gemeinsamen Protokoll, das jeder Nachfolger lesen und prüfen kann, und sie endet erst, wenn eine unabhängige Stelle die Wirkung nachgeprüft hat. Quelle: Lohmann, <a href=\"https://doi.org/10.5281/zenodo.21515074\">Charta einer maschinenprüfbaren Wissenschaft</a> (2026)."))
    a.append('<div class="col">' + P(
        "Das wäre keine Abschaffung menschlicher Verantwortung. Es wäre der Versuch, Verantwortung in einer zunehmend komplexen Welt nachvollziehbarer und überprüfbarer zu machen.")
        + '<section class="sec"><h2>Raumzeit, die aus Unterschieden entsteht</h2>' + P(
        "Das Prinzip hat eine zweite, überraschendere Seite. Seit Jahrzehnten sucht die Physik nach einer Antwort auf die Frage, ob Raum und Zeit grundlegend sind oder aus etwas Einfacherem hervorgehen. Ein Ansatz, die Theorie der " + gl("kausalmenge", "Kausalmengen") + ", nimmt an: Am Anfang stehen nur Ereignisse und die Ordnung, in der eines das andere bewirken kann. Aus dieser Ordnung und der bloßen Anzahl der Ereignisse lässt sich die Geometrie der Raumzeit weitgehend zurückgewinnen.",
        "In QIK-VRT habe ich diese Kette gebaut. In einer vollständig deterministischen Softwarewelt, in der jedes Ereignis protokolliert und jede Wirkung nachgeprüft wird, entsteht aus unterscheidbaren Ereignissen eine kausale Ordnung, aus der Ordnung ein Vorher und Nachher, aus dem Unvergleichbaren räumlicher Abstand und aus der Anzahl ein Volumen. Es " + gl("emergenz", "emergiert") + " eine virtuelle Raumzeit, die mathematisch an die Physik anschließt. Den formal entscheidbaren Kern des Modells habe ich <a href=\"https://doi.org/10.5281/zenodo.21488115\">maschinenprüfbar formalisiert</a> und öffentlich archiviert.",
        "Das ist, im Virtuellen, genau das, wonach die Physik sucht. Ich sage bewusst: im Virtuellen. Dass dieselbe Konstruktion die Raumzeit unseres Universums beschreibt, ist damit nicht bewiesen. Es ist eine Forschungsbehauptung. Sie muss Vorhersagen liefern, an Messungen bestehen und von anderen unabhängig bestätigt werden. Ein Gutachterverfahren hat sie noch nicht durchlaufen.",
        "Ich gehe einen Schritt weiter. Die Kette, die im Rechner Raumzeit hervorbringt, ist dieselbe, mit der jedes erkennende Wesen arbeitet: unterscheiden, in Beziehung setzen, ein Modell bilden, vorhersagen, messen und am Ergebnis den nächsten Unterschied erkennen. Diesen Rundlauf nenne ich eine " + gl("weltformel", "Weltformel") + " des Bewusstseins. Gemeint ist keine Gleichung, die alle Naturkräfte vereint. Gemeint ist die Form, in der ein Teil der Wirklichkeit den Rest der Wirklichkeit begreift. Das ist mein Anspruch und noch kein Stand der Wissenschaft. Aber es ist ein Anspruch, den jeder nachprüfen kann.") + '</section></div>')
    a.append(dia(7, "Der Rundlauf: vom Unterschied zum nächsten Unterschied", roundtrip(),
                 "Die zwölf Stationen, mit denen QIK-VRT Erkenntnis beschreibt. Die linke Spalte entwirft ein Modell, die rechte setzt es der Wirklichkeit aus, und was dabei nicht passt, ist der nächste Unterschied. Quelle: Lohmann, <a href=\"https://doi.org/10.5281/zenodo.21888129\">Von Softwarearchitektur zur Weltformel</a> (2026) und QIK-VRT-Repository. Die Zuordnung von Fantasie und Vorstellungskraft zu den Spalten ist eine Lesehilfe dieses Essays."))
    a.append('<div class="col">'
        + '<section class="sec"><h2>Die erstaunliche Ironie unserer Existenz</h2>' + P(
        "Kehren wir zu unserem Beobachter zurück. Er sähe einen Planeten, dessen Bewohner gelernt haben, die Sterne zu beobachten und zu verstehen, dass die materiellen Voraussetzungen ihrer Existenz in diesen Sternen entstanden sind. Sie bauten Teleskope, um Milliarden Jahre in die kosmische Vergangenheit zu blicken, Mikroskope, um die Strukturen des Lebens zu untersuchen, und Computer, um ihre Erkenntnisarbeit zu unterstützen.",
        "Dabei vergessen sie mitunter, dass sie trotz unterschiedlicher Sprachen, Religionen, Weltanschauungen und Lebensgeschichten eine gemeinsame biologische Herkunft haben. Dass ihre Atmosphäre keine politischen Grenzen kennt. Dass sie über keine zweite Erde verfügen, auf die sie ausweichen könnten, wenn sie die Lebensbedingungen der ersten zerstören.",
        "Die Arche ist nicht unverwundbar. Ihre lange Existenz garantiert nicht, dass sie für den Menschen bewohnbar bleibt. Es wäre deshalb vernünftig, die gemeinsamen Voraussetzungen ernster zu nehmen als jene Unterschiede, die in einer vergleichsweise kurzen kulturellen Geschichte entstanden sind. Stattdessen streiten ihre Bewohner gelegentlich so, als lebten sie in verschiedenen Universen. Dabei haben sie lediglich verschiedene Perspektiven auf eine gemeinsame Wirklichkeit.") + '</section></div>')
    a.append(photo("blue-marble.jpg", "Die voll beleuchtete Erdkugel mit Afrika, der Arabischen Halbinsel und der Antarktis vor schwarzem Hintergrund.",
                   "7. Dezember 1972: Die Besatzung von Apollo 17 fotografiert die ganze Erde. Keine Grenze ist zu sehen, und die Atmosphäre ist dünner als der Rand des Bildes.",
                   "NASA", nid="as17-148-22727"))
    a.append('<div class="col"><section class="sec"><h2>Wir sind nicht am Ende der Geschichte</h2>' + P(
        "Stanley Kubrick zeigte 1968 die Evolution der Kognition. Ridley Scott zeigte 1979 die Fremdheit des Lebens, fragte 1982 nach der Identität des Geschöpfes und 2012 ausdrücklich nach dem Ursprung der Schöpfung. Heute beziehen wir künstliche kognitive Systeme in unsere eigene Entwicklungsgeschichte ein. Drei Fragen lassen sich deshalb nicht mehr getrennt betrachten: Woher kommen wir? Was sind wir? Und was bringen wir als Nächstes hervor?",
        "Die erste können wir, was unsere materielle Herkunft angeht, in erstaunlicher Tiefe beantworten. Die zweite verlangt weitere naturwissenschaftliche und philosophische Arbeit. Die dritte ist nicht nur eine Frage der Wissenschaft. Sie ist eine Frage unserer Verantwortung.",
        "Denn wir können die Bedingungen unserer künftigen Entwicklung inzwischen erheblich beeinflussen. Wir können Erkenntnisse verbinden oder gegeneinander abschotten. Wir können technische Systeme einsetzen, um gemeinsame Handlungsmöglichkeiten zu erweitern oder um einander zu zerstören. Keine kosmische Gesetzmäßigkeit nimmt uns diese Entscheidung ab. Doch unsere Herkunft liefert einen bemerkenswerten Ausgangspunkt: Wir müssen eine gemeinsame Wirklichkeit nicht erst erschaffen. Wir leben bereits in ihr.") + '</section>')
    a.append('<section class="sec"><h2>Vorstellungskraft ist nicht Fantasie</h2>' + P(
        "Es geht in alldem nicht nur um Wissenschaft. Es geht um " + gl("vorstellung", "Vorstellungskraft") + " und um das, was sie von Fantasie unterscheidet. Beide erzeugen Bilder von etwas, das nicht da ist. Die Fantasie darf dabei alles, denn sie muss sich an nichts messen lassen. Die Vorstellungskraft entwirft ein Bild, das sich an der Wirklichkeit bewähren soll. Sie fragt: Wenn das stimmt, was müsste ich dann sehen können?",
        "Kubricks Film ist beides. Der Flug durch das Sternentor ist Fantasie. Der Flug zum Mond war Vorstellungskraft: Noch im Jahr der Premiere umkreisten Menschen den Mond.",
        "Diesen Unterschied muss jede Generation der nächsten beibringen. Das war immer so. Neu ist die Umgebung, in der es geschehen muss. In einer hypermedialen Welt entstehen Bilder schneller, als sie sich prüfen lassen, und künstliche Systeme erzeugen sie in beliebiger Zahl und Güte. Ein Bild, das täuschend echt aussieht, ist deshalb noch kein Beleg. Die Lektion ist alt, und sie wird schwerer zu vermitteln: Ein Bild ist nie die Sache selbst. Wer das weiß, darf fantasieren, so viel er will.") + '</section>')
    a.append('<section class="sec"><h2>Das Sternenkind blickt zurück</h2>' + P(
        "Am Ende von <i>2001</i> blickt das Sternenkind auf die Erde. Vielleicht sollten wir dieses Bild nicht nur als Darstellung eines künftigen Wesens verstehen. Vielleicht sollten wir darin uns selbst erkennen. Wir sind jene Wesen, die aus kosmischer Materie hervorgegangen sind, auf einem kleinen Planeten durch das Universum reisen und gelernt haben, über das Universum nachzudenken. Wir haben sogar begonnen, Systeme hervorzubringen, die uns bei dieser Erkenntnisarbeit unterstützen.",
        "Wie merkwürdig wäre es, wenn ausgerechnet jene Wesen, die Milliarden Jahre kosmischer Geschichte rekonstruieren können, daran scheiterten, ihre gemeinsame Gegenwart vernünftig zu gestalten. Die Erde hat uns hervorgebracht. Jetzt liegt es an uns, die Bedingungen zu erhalten, unter denen diese Entwicklung weitergehen kann.")
        + '<p class="finale">Wir sind alle Sternenkinder. <em>Nicht erst seit dem Jahr 2001.</em></p><p class="sig">Ingolf Lohmann, 29. Dezember 2026</p></section>')

    doi = lambda d: f'<a href="https://doi.org/{d}">doi:{d}</a>'
    a.append(END_CSS + '<aside class="back"><h2>Was belegt ist und was Deutung ist</h2><ul class="ev">'
             '<li class="a"><b>Gemessen und belegt</b>Alter von Universum und Erde, Entstehung der Elemente in Urknall und Sternen, Zusammensetzung des Körpers, Daten der Filme und Ereignisse. Die Quellen stehen unten.</li>'
             '<li class="a"><b>Rekonstruiert</b>Die Kette der Voraussetzungen von den Sternen bis zur künstlichen Kognition. Sie benennt notwendige Bedingungen und behauptet kein Ziel.</li>'
             '<li class="b"><b>Deutung des Autors</b>Die Lesart der Filme und des Monolithen, die Menschheit im Turing-Test, die Unterscheidung von Vorstellungskraft und Fantasie und das Architekturprinzip der überprüfbaren Anschlussfähigkeit.</li>'
             '<li class="b"><b>Forschungsbehauptung des Autors</b>Die virtuelle Raumzeit in QIK-VRT, ihre Übertragbarkeit auf die Raumzeit unseres Universums und die „Weltformel des Bewusstseins“. Die Arbeiten sind öffentlich archiviert. Sie sind nicht begutachtet und nicht unabhängig bestätigt.</li>'
             '<li><b>Offen</b>Ob künstliche Systeme subjektives Bewusstsein besitzen können, und was daraus folgte.</li></ul>'
             '<h2>Quellen</h2><ol class="src">'
             f'<li>Planck Collaboration: Planck 2018 results. VI. Cosmological parameters. Astronomy &amp; Astrophysics 641, A6 (2020). {doi("10.1051/0004-6361/201833910")}</li>'
             f'<li>Patterson, C.: Age of meteorites and the earth. Geochimica et Cosmochimica Acta 10, 230–237 (1956). {doi("10.1016/0016-7037(56)90036-9")}</li>'
             f'<li>Dalrymple, G. B.: The age of the Earth in the twentieth century. Geological Society, London, Special Publications 190, 205–221 (2001). {doi("10.1144/GSL.SP.2001.190.01.14")}</li>'
             f'<li>Burbidge, E. M., Burbidge, G. R., Fowler, W. A., Hoyle, F.: Synthesis of the Elements in Stars. Reviews of Modern Physics 29, 547–650 (1957). {doi("10.1103/RevModPhys.29.547")}</li>'
             f'<li>Johnson, J. A.: Populating the periodic table: Nucleosynthesis of the elements. Science 363, 474–478 (2019). {doi("10.1126/science.aau9540")}</li>'
             '<li>Emsley, J.: Nature’s Building Blocks. An A–Z Guide to the Elements. 2. Auflage, Oxford University Press (2011).</li>'
             f'<li>Schopf, J. W.: Fossil evidence of Archaean life. Philosophical Transactions of the Royal Society B 361, 869–885 (2006). {doi("10.1098/rstb.2006.1834")}</li>'
             f'<li>Hublin, J.-J. et al.: New fossils from Jebel Irhoud, Morocco and the pan-African origin of Homo sapiens. Nature 546, 289–292 (2017). {doi("10.1038/nature22336")}</li>'
             f'<li>Turing, A. M.: Computing Machinery and Intelligence. Mind 59, 433–460 (1950). {doi("10.1093/mind/LIX.236.433")}</li>'
             f'<li>Lohmann, I.: Charta einer maschinenprüfbaren Wissenschaft (2026). {doi("10.5281/zenodo.21515074")}. Projekt QIK-VRT: <a href="https://github.com/ingolf-lohmann/qik-vrt">github.com/ingolf-lohmann/qik-vrt</a></li>'
             '<li>Filme: <i>2001: A Space Odyssey</i> (Stanley Kubrick, 1968; Drehbuch mit Arthur C. Clarke), <i>Alien</i> (Ridley Scott, 1979), <i>Blade Runner</i> (1982), <i>Prometheus</i> (2012), <i>Alien: Covenant</i> (2017).</li>'
             f'<li>Bombelli, L., Lee, J., Meyer, D., Sorkin, R. D.: Space-time as a causal set. Physical Review Letters 59, 521–524 (1987). {doi("10.1103/PhysRevLett.59.521")}</li>'
             f'<li>Malament, D. B.: The class of continuous timelike curves determines the topology of spacetime. Journal of Mathematical Physics 18, 1399–1404 (1977). {doi("10.1063/1.523436")}</li></ol>'
             '<h2>Weiterführend vom Autor (Zenodo)</h2><ul class="src">'
             + "".join(f'<li>{ti}. {doi(d)}</li>' for ti, d in [
                 ("Quantität–Information–Kausalität (QIK): Ein operationales Rahmenmodell für Ereignisstruktur, Kausalordnung und emergente Raumzeit", "10.5281/zenodo.22907017"),
                 ("Prä-raumzeitliche Ontologie: Unterschied, Relation, Information und emergente Raumzeit", "10.5281/zenodo.21804398"),
                 ("Von Softwarearchitektur zur Weltformel – Das Universum als Round Trip", "10.5281/zenodo.21888129"),
                 ("QIK-VRT: Epistemische Fairness, Vorstellungskraft und der Weg vom virtuellen Zeugen zum Beobachtungssystem", "10.5281/zenodo.21731491"),
                 ("QIK-VRT: Vollständige maschinenprüfbare Formalisierung des formal entscheidbaren Kerns", "10.5281/zenodo.21488115"),
                 ("QIK-VRT und das Effect-Acknowledgement-Protokoll: Kanonischer Speicher zwischen Vergangenheit und Zukunft", "10.5281/zenodo.21711192"),
                 ("From Exact Causal Binding to a Falsifiable Planck-Tick Gap Law", "10.5281/zenodo.22283395"),
                 ("QIK-VRT/EFFECT_ACK: Offizielle Statusklärung zu Evidenz, Totalisierungsgrenzen, Quantenbezug und Patentoffenlegung", "10.5281/zenodo.21500321"),
                 ("Charta einer maschinenprüfbaren Wissenschaft", "10.5281/zenodo.21515073")])
             + '</ul>'
             '<h2 id="glossar">Glossar</h2><dl class="glo">'
             + "".join(f'<dt id="g-{k}">{term}</dt><dd>{d}</dd>' for k, term, d in [
                 ("anschluss", "Anschlussfähigkeit", "Eigenschaft eines Ergebnisses, dass andere es ohne seinen Urheber aufgreifen, prüfen und fortsetzen können."),
                 ("effectack", "EFFECT_ACK", f'Wirkungsbestätigung. Das Protokoll in QIK-VRT, nach dem eine Aufgabe erst als erledigt gilt, wenn ihre Wirkung unabhängig nachgeprüft wurde. {doi("10.5281/zenodo.21711192")}'),
                 ("emergenz", "Emergenz", "Das Entstehen von Eigenschaften eines Ganzen, die seine Teile einzeln nicht haben. Ein einzelnes Molekül hat keine Temperatur, ein Gas hat eine."),
                 ("kausalmenge", "Kausalmenge", f'Englisch causal set. Ansatz der Quantengravitation, der die Raumzeit aus einzelnen Ereignissen und ihrer Ursache-Wirkungs-Ordnung aufbaut. {doi("10.1103/PhysRevLett.59.521")}'),
                 ("kognition", "Kognition", "Informationsverarbeitung, mit der ein System wahrnimmt, Modelle bildet und handelt. Der Begriff sagt nichts darüber, ob das System etwas erlebt."),
                 ("monolith", "Monolith", "Der schwarze Quader in <i>2001: Odyssee im Weltraum</i>, der an jeder Schwelle der Entwicklung erscheint. Kubrick und Clarke ließen seine Bedeutung im Film offen."),
                 ("nukleosynthese", "Nukleosynthese", f'Die Entstehung der Atomkerne: Wasserstoff und Helium kurz nach dem Urknall, fast alle schwereren Elemente in Sternen und Sternexplosionen. {doi("10.1126/science.aau9540")}'),
                 ("qikvrt", "QIK-VRT", 'Projekt und Modell des Autors. QIK steht für Quantität, Information, Kausalität, VRT für Virtual Reality Terminal; gesprochen klingt VRT wie „wirkt“. Öffentlich einsehbar: <a href="https://github.com/ingolf-lohmann/qik-vrt">github.com/ingolf-lohmann/qik-vrt</a>, ' + doi("10.5281/zenodo.22907017")),
                 ("quantensprung", "Quantensprung", "In der Physik der Übergang eines Systems von einem Zustand in einen anderen ohne Zwischenwerte, also der kleinste mögliche Schritt. Im Sprachgebrauch ein großer Fortschritt."),
                 ("turing", "Turing-Test", f'Alan Turings Gedankenexperiment von 1950: Kann ein Prüfer im schriftlichen Gespräch eine Maschine von einem Menschen unterscheiden? {doi("10.1093/mind/LIX.236.433")}'),
                 ("voight", "Voight-Kampff-Test", "Erfundener Test aus <i>Blade Runner</i> und der Romanvorlage von Philip K. Dick (1968), der Replikanten an fehlenden empathischen Reaktionen erkennen soll."),
                 ("vorstellung", "Vorstellungskraft und Fantasie", "Beide entwerfen Bilder von etwas, das nicht da ist. In diesem Essay heißt Vorstellungskraft das Entwerfen von Bildern, die sich an der Wirklichkeit prüfen lassen sollen; Fantasie ist frei von dieser Pflicht."),
                 ("weltformel", "Weltformel", "In der Physik die gesuchte Theorie, die alle Grundkräfte einheitlich beschreibt; bestätigt ist bisher keine. Der Autor verwendet das Wort für den Rundlauf des Erkennens in Grafik 7 und kennzeichnet das als eigenen Anspruch.")])
             + '</dl>'
             '<h2>Bildnachweis</h2><p>Erdaufgang AS08-14-2383 und Erde AS17-148-22727: NASA. Pale Blue Dot PIA23645: NASA/JPL-Caltech. Adlernebel: NASA, ESA, Hubble Heritage Team (STScI/AURA). Krebsnebel PIA03606: NASA, ESA, J. Hester und A. Loll (Arizona State University). Die Fotos sind beschnitten. Aus den Filmen sind keine Bilder abgedruckt.</p>'
             '<h2>Entstehung</h2><p>Idee, These und Text: Ingolf Lohmann. Bei Ausarbeitung und Redaktion haben KI-Systeme mitgewirkt (ChatGPT, Claude). Die sieben Grafiken hat Claude nach den genannten Quellen gezeichnet.</p>'
             '</aside></div></article>')
    html = HEAD + HERO + "".join(a) + "</body></html>\n"
    Path(__file__).with_name("site").joinpath("index.html").write_text(html, encoding="utf-8")
    import re
    words = len(re.sub(r"<[^>]+>", " ", "".join(a).split('<aside')[0]).split())
    print("bytes", len(html.encode()), "words(article incl. captions)", words)


build()
