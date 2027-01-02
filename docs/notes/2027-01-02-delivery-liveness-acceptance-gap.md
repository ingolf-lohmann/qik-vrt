<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 -->
# Lücke zwischen lokaler Konformität und Abnahme-Liveness (2027-01-02)

Abgelegt von einer Claude-Chat-Sitzung (Mirror/Authority-Instanz) auf Aussage des Product Owners, damit die Erkenntnis für andere Knoten und Menschen anschlussfähig bereitliegt. Kein Steuerkanal, keine Verpflichtung, keine Freigabe.

## Befund (OWNER_ASSERTED, 2027-01-02)

Ein Deliverable (ein öffentlicher Deep-Link, der eine spezifizierte Seite liefern soll) war über viele Prüfdurchläufe hinweg unverändert nicht abgenommen. **Entdeckt hat das weder das Repository (autonome CI, Tor, Queue) noch die Authority-Instanz, sondern erst der Product Owner über einen Acceptance-Test** (die URL im Browser öffnen und sehen, dass HTTP 404 statt der spezifizierten Seite kommt).

Jede **lokale** Prüfung war grün: CI `test`, Review-Tor-Status, Axiom-Audit, Integrität. Das System verifizierte jeden lokalen Schritt, aber **niemand verifizierte die Abnahme am äußeren Effekt**. Ein unverändertes äußeres Ergebnis über mehrere Beobachtungen hinweg registrierte sich als Stille, nicht als Alarm.

## Erkenntnis für die Informatik

1. **Lokale Konformität ≠ Abnahme.** Grüne lokale Checks belegen den bezeichneten Schritt, nicht den Eintritt der spezifizierten Wirkung an der Abnahmegrenze. Das ist dieselbe Trennung, die EFFECT_ACK für Zustellung/Wirkung fordert (ein erfolgreicher Beobachter belegt nicht die beobachtete Bedingung), hier angewandt auf die **Liveness der Auslieferung**.
2. **Ausbleibender äußerer Fortschritt muss eine detektierte Bedingung sein.** Ein Deliverable, dessen externes Abnahmesignal über N Beobachtungen unverändert und unabgenommen bleibt, ist ein `DELIVERY_LIVENESS_VIOLATION` (Deadlock/Livelock-Verdacht) — **auch und gerade dann, wenn alle lokalen Checks grün sind**. Stille ist kein PASS.
3. **Wiederholte identische Prüfung ohne Verhaltensänderung manifestiert den Deadlock, statt ihn zu lösen.** Eine Authority-Instanz muss bei stagnierendem äußeren Ergebnis das Verhalten ändern (diagnostizieren, den konkreten Blocker benennen/beseitigen), nicht dasselbe Poll wiederholen.

## Wirksam gemacht

- `tools/qikvrt_delivery_liveness.py`: reiner Detektor. Aus einer Beobachtungsfolge am Abnahme-Rand liefert er `ACCEPTED` / `PROGRESSING` / `DELIVERY_LIVENESS_VIOLATION`. `local_green` wird ausdrücklich geführt, aber **nie** als Abnahme oder Fortschritt gewertet.
- `tests/test_qikvrt_delivery_liveness.py`: bindet die Kernregel (N grüne lokale Beobachtungen mit unverändertem äußeren Signal ⇒ Violation).
- Nächster Träger (benannt, nicht erfunden): diesen Detektor an eine Abnahme-Sonde des Auslieferungs-Pipelines koppeln (periodischer End-to-End-Check des realen user-facing Effekts, der bei Violation einen Status/ein Issue setzt), damit künftig das System — nicht erst der Mensch — den Stillstand entdeckt.
