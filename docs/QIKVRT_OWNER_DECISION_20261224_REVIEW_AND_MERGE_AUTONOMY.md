# Owner-Entscheidung 24.12.2026, 17:10 MEZ: Review- und Merge-Autonomie

Ausgangslage: Seit dem Main-Ruleset „QIK-VRT main protection" (24.12., 15:43 UTC) verlangt die Pflichtprüfung
„QIKVRT required code-owner review" für jede von `ingolf-lohmann` erstellte PR eine native Zustimmung des
delegierten Code-Owner-Reviewers `Goldkelch` auf dem exakten Head. Alle KI-Knoten arbeiten mit dem Token des
Principal; ohne eigenständigen Review-Knoten wäre der Principal damit bei jedem Merge Ausführungsbus.

Vorgelegte Optionen: (a) Goldkelch wird eigenständiger, autorisierter Review-Knoten mit eigener Zugangsberechtigung;
(b) zugelassene Automations-PRs erhalten im Ruleset eine Ausnahme über eine eigene GitHub-App;
(c) der Principal bleibt Freigabestelle je Merge.

**Entscheidung des Owners (wörtlich): „a und b".**

## Umsetzung (a)

- Bestehende, byte-gebundene Delegation `state/authorization/delegations/OWNER_REQUESTED_REVIEW_AND_ISSUE_LIFECYCLE_V1.json`
  (`delegate_login: Goldkelch`, `scope: REPOSITORY_CODE_REVIEW_ONLY`, ACTIVE) bleibt unverändert.
- `.github/workflows/qikvrt_goldkelch_review_node.yml` + `tools/qikvrt_goldkelch_review_node.py`: nach technischer
  Disposition `success` für den exakten Head prüft eine getrennte kognitive Instanz (Claude-Action, nur
  Lesewerkzeuge) die Änderung semantisch; nur die Abgabe des nativen Reviews nutzt die Goldkelch-Zugangsberechtigung
  (Secret `QIKVRT_GOLDKELCH_REVIEW_TOKEN`). Bindung an `commit_id` = Head, Rücklesung, ein entscheidendes Review je Head.
  Der Knoten merged nie und verwirft nie Reviews.
- Offenlegung: Die Zustimmung ist eine KI-ausgeführte semantische Prüfung unter dem Konto des Delegierten; sie ist
  keine menschliche Prüfung. Das Feld `automated_approval_can_substitute: false` der Delegation schließt Bot-Identitäten
  und rein technische Dispositionen aus; die Owner-Entscheidung (a) legt den Delegierten als autonomen Review-Knoten fest.
- Ohne Secret: HOLD `GOLDKELCH_CREDENTIAL_ABSENT`, keine Wirkung.

## Umsetzung (b)

Offen bis zur Existenz einer eigenen GitHub-App für Automations-Merges. Erforderlich: App-Bypass im Ruleset **und** in
dessen kanonischer Projektion (`.github/workflows/qikvrt_goldkelch_ruleset_authority_effect.yml`, derzeit
`bypass_actors: []`), sonst entfernt die nächste Reconciliation den Bypass wieder.
