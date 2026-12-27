# QIK-VRT Beobachtungspfad-Integrität

Owner: Ingolf Lohmann · etabliert 2026-12-22 ·
Umsetzung: `tools/qikvrt_golive_preflight.py`, `tests/test_golive_preflight.py`

## Prinzip

Nicht allein der beobachtete Zustand ist Gegenstand der Verifikation, sondern
auch die **Aussagefähigkeit des Beobachtungsprozesses selbst**. Eine Evidenz `e`
darf eine Aussage `p` nur stützen, wenn ihr Beobachtungspfad für genau diese
Aussage nachweislich geeignet ist:

```
Admissible(e, p)  ⇒  PathIntegrity(e, p)
```

Die Pfadintegrität ist **aussagebezogen**. Derselbe Pfad kann für eine Aussage
genügen und für eine andere nicht: Ein Proxy kann einen HTTP-Status
weiterreichen, ohne dass das von ihm präsentierte TLS-Zertifikat irgendeine
belastbare Aussage über das echte Origin-Zertifikat erlaubt.

## Regeln (maschinell durchgesetzt im Preflight)

- **Beobachteridentität** wird dokumentiert: welcher Host/Vantage, mit/ohne
  attestierter unvermittelter Egress, HTTPS_PROXY-Umgebung, lokales CA-Bundle,
  beobachtete Zertifikat-Aussteller (`observer`-Block der Ausgabe).
- **Beobachtungspfad** wird erfasst und je externer TLS/HTTP-Aussage als
  `path_integrity` qualifiziert:
  - `INTERCEPTED` — Re-Signing-Proxy / privater CA erkannt (HTTPS_PROXY,
    `~/.ccr`-Bundle oder privater Aussteller).
  - `UNVERIFIED` — kein Interception-Merkmal gefunden, aber die Vantage wurde
    **nicht** als unvermittelt attestiert. Das bloße Fehlen eines Merkmals ist
    **kein Beweis** eines direkten Pfads.
  - `ESTABLISHED` — Operator attestiert eine un-proxied Vantage
    (`--attest-unproxied-vantage`) **und** kein Merkmal wurde erkannt.
- **Interception/Unverified ⇒ betroffene Prädikate `UNKNOWN`**: Externe
  TLS-/HTTP-/Content-Checks können nur bei `ESTABLISHED` `READY` oder `BLOCKED`
  lesen; sonst werden sie auf `UNKNOWN` gesetzt (kein falsches READY, aber auch
  kein unbelegtes BLOCKED).
- **Widersprüchliche Messungen** werden kausal über die Pfadintegrität aufgelöst,
  nicht durch Überschreiben.
- **Completion-Core**: Unzureichende Evidenz wird nicht als Abschluss akzeptiert.
- **Recovery**: Offene Evidenzverpflichtungen bleiben persistent bestehen.

## Requalifikation historischer Evidenz

Alle TLS-Befunde, die aus der **proxyterminierten** Agent-Ausführungsumgebung
stammen (Aussteller „Anthropic", HTTPS_PROXY gesetzt, `~/.ccr`-CA), sind für
Aussagen über das **echte** Origin-/Public-Zertifikat **nicht pfadzulässig** und
gelten als `UNKNOWN`. Dies betrifft insbesondere den früheren Befund „öffentliches
TLS-Zertifikat gültig (raumzeitterminal.de, gültig bis 2027-01-21)": Er maß den
Proxy, nicht die Seite, und wird hiermit requalifiziert. Gültig bleiben nur
pfadunabhängige Teilbefunde (z. B. die DNS-Auflösung relativ zum verwendeten
Resolver) und Befunde aus einer `ESTABLISHED`-Vantage.

## Abgrenzung

Dies führt keinen neuen Controller ein und umgeht keine Sicherheitsgrenze. Die
Beschränkung eines beteiligten Clients (kein credentialierter Host-/DNS-Eingriff)
bleibt respektiert; die authentifizierte Ursachenlokalisierung am Origin bleibt
offene Verpflichtung und wird weder erfunden noch durch Vermutung ersetzt.
