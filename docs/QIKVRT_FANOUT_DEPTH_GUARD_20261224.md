<!-- SPDX-License-Identifier: CC-BY-NC-ND-4.0 · Copyright 2026 Ingolf Lohmann. Contribution: Claude (Anthropic), Mirror node. -->
# QIK-VRT: Fan-out-Tiefensperre für `workflow_run`-Verbraucher (24.12.2026)

**Status:** umgesetzt im PR dieses Dokuments; Wirkung nach dem Merge zu messen.
**Auftrag:** Principal am 24.12.2026, 18:31 MEZ („ja“ zum Umbau der Verbraucher, sodass jedes Ursprungsereignis nur
einmal beobachtet wird). Messbeleg: #765, Kommentar 8040702468.

## Messung

- **main `26d2105a`:** 8 von 8 roten Checks enden mit `API rate limit exceeded for installation`.
- **16:00 bis 16:55 UTC:** mindestens 1.000 Läufe. 973 davon sind `workflow_run`, ausgelöst von nur 26
  Ursprungsereignissen. Das ist eine Verstärkung von etwa 38.
- **Theorem:** Nach `formalization/QuotaGovernor.lean` ist eine Verstärkung über 1 unbeschränkt
  (`double_gain_unbounded`).

## Ursache

Die Guards vom 23./24.12. (#853 und folgende) halten nur Leer-Abschlüsse zurück, also `cancelled` und `skipped`. Ein
erfolgreicher Abschluss eines Verbrauchers startet dagegen weiterhin die nächste Stufe. Ein Beispiel für die Kette:

CI → requested review → code-owner review → Promotion → Watchdog → Fortsetzung

Ein Ursprungsereignis wird so mehrfach und in mehreren Stufen vollständig beobachtet.

## Regel

Ein Verbraucher arbeitet bei `workflow_run` nur, wenn der abgeschlossene Lauf selbst **nicht** durch `workflow_run`
gestartet wurde, also unmittelbar aus einem Ursprungsereignis stammt: Push, Pull Request, Kommentar, Zeitplan oder
Start per API.

Ausnahme: ein **erfolgreicher** Lauf von `QIKVRT requested review executor` oder `QIKVRT required code-owner review`.
Ihr Status ist die Eingabe der Promotion und des Issue-Abschlusses. Seit 26.12. auch ein erfolgreicher Lauf von
`QIK-VRT backlog executor`: Der Falsifikations-Prüfer hört nur auf ihn und liefe sonst nie.

```
github.event_name != 'workflow_run'
|| github.event.workflow_run.event != 'workflow_run'
|| (github.event.workflow_run.conclusion == 'success'
    && workflow_run.name in [requested review executor, required code-owner review, backlog executor])
```

Zurückgehaltene Läufe kommen in dieselbe eigene Gruppe wie Leer-Abschlüsse (`-noop-<run_id>`). Sie können deshalb keinen
wartenden echten Lauf verdrängen.

**Betroffen sind zwölf Verbraucher:**

- Issue-Agent-Abschluss
- Draft-PR-Fortsetzung
- Self-Heal
- Batch-04-Integrität
- Promotion
- Watchdog
- requested review executor
- required code-owner review
- `github-run-feedback` des Workflow-Executors
- seit main `600d12a2` auch automatische Zusammenführung, Mirror-Knoten-Lebenszyklus und Selbstentwicklung (ihre Auslöser CI, requested review und Takt bleiben zugelassen; die Regel gilt dort einheitlich)

**Unverändert bleiben**, weil sie eigene Regeln haben:

- Backlog-Executor (nur Takt und Dispatch)
- Kette dauerhafter Verpflichtungen (Lebendigkeit nach Entwurf)
- Issue-Backlog-Wiederaufnahme
- Publikationsrouter

## Modellierte Wirkung

Gezählt werden die Verbraucherläufe je Abschluss eines Ursprungs-Workflows, nach dem Triggergraph auf main:

| Ursprung | vorher | nachher |
|---|---|---|
| QIKVRT CI | 43 | 13 |
| repository evidence materialization | 18 | 8 |
| Collective Proposal Review | 14 | 7 |

Das Modell berücksichtigt keine Verdrängung in den Warteschlangen. Gemessen wird nach dem Merge mit derselben Zählung
wie oben, über eine Stunde.

## Was sich ändert und warum nichts verloren geht

Die Verbraucher leiten ihre Arbeit aus dem dauerhaften Zustand des Repositorys ab, nicht aus dem Ereignis
(`docs/QIKVRT_QUOTA_GOVERNOR_V1.md` §3). Ein zurückgehaltener Folgelauf wird daher beim nächsten Ursprungsereignis
nachgeholt (jeder Push, jeder Pull Request, jede CI auf main) oder vom Taktgeber.

**Preis:** Eine Folgewirkung ohne neues Ursprungsereignis kann sich bis zum nächsten Takt verzögern. Das gilt zum
Beispiel für eine Promotion, die nur auf den Abschluss eines Watchdog-Laufs wartete. Der Takt kam am 23./24.12. nur etwa
alle vier Stunden (8030764674). Ein Verlust von Arbeit folgt daraus nicht.

## Watchdog-Pin

Der Watchdog-Workflow ist bytegenau festgeschrieben. Er ist neu gepinnt mit SHA-256
`fcee4a7e65718d0ed39d2674feb9f11c0f3300cbe5fa70cb0c9ef14e4f806d13` (vorher `05460c74…`, Stand main `965678fa`). Die neue Prüfsumme steht in:

- `tests/test_qikvrt_storm_consumer_guards.py`
- `tests/test_qikvrt_storm_noop_credential_hold.py`
- `tools/ai_handoff.py`
- `state/work_units/REFLEXIVE_REPOSITORY_WATCHDOG_V1.json`
- `docs/REFLEXIVE_REPOSITORY_WATCHDOG.md`

Geändert ist nur die Bedingung des Jobs und der Gruppenname; die Schritte sind unverändert.

## Prüfungen

- `tests/test_qikvrt_storm_consumer_guards.py` verlangt Leer-Guard und Tiefensperre bei jedem arbeitenden Verbraucher.
  Er prüft außerdem die Gruppen und die Zulassungsregel an Beispielen.
- `tests/test_qikvrt_widening_waits.py` prüft die erweiterte Leerlauf-Gruppe.

## Abgleich vom 26.12.2026

Grundlage ist die vom Owner übermittelte vergleichende Bewertung von #893 und #897 (main `965678fa`).

- **Reihenfolge:** erst die Ursache, dann das Kontingent. Ein unnötiger Folgelauf fragt das Kontingent nicht mehr ab.
- **#893 wird nicht übernommen.** Der Watchdog behält 60 % Reserve und die Drosselung bei Push.
- **Übersprungener Kontingent-Job:** Der Beobachter des Watchdogs trägt die Sperre selbst; `needs.quota.result == 'skipped'` öffnet sie nicht. Die acht Fälle der Bewertung sind an den echten Bedingungen der Workflows getestet, nicht an einer Nachbildung.
- **Vollständiger Auslösergraph:** Jeder betroffene Verbraucher hört selbst auf CI oder den Zeittakt oder auf einen ausgenommenen Lauf. Die Ausnahmen bilden keinen Kreis, höchstens zwei weitere Stufen.

**Frische Messung vor der Änderung** (Verhältnis Folgeläufe zu Ursprungsereignissen; ab 1.000 Läufen je Fenster liefert GitHub nur die ersten 1.000):

| Fenster (UTC) | Läufe | Folge/Ursprung |
|---|---|---|
| 25.12. 15:00–16:00 | 434 | 3,8 |
| 25.12. 17:00–18:00 | 2500 | 11,7 (Stichprobe 1.000) |
| 26.12. 01:30–02:30 | 318 | 16,7 |
| 26.12. 03:00–03:55 | 710 | 4,7 |

**Grenze:** GitHub registriert Folgeläufe weiter, sie enden nur ohne Arbeit und ohne API-Verbrauch. Der Maßstab ist deshalb nicht die Zahl der Läufe, sondern: weniger Läufe mit Arbeit, weniger Abbrüche wegen des Kontingents und kein liegen gebliebener Auftrag. Das ist nach dem Merge zu messen und bis dahin nicht belegt.
