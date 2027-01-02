# Der Geist und die Lichtgeschwindigkeit

Wie der Geist erreicht, was kein Signal erreicht. Essay von Ingolf Lohmann, Version 1.2.0 vom 2. Januar 2027; der Essay ist vom 1. Januar 2027. Januar 2027.

**Stand: Kandidat. Nichts aus diesem Paket ist bei Zenodo hochgeladen oder dort veröffentlicht.**

| Datei | Inhalt |
| --- | --- |
| `Der_Geist_und_die_Lichtgeschwindigkeit_2027-01-01.pdf` | Lesefassung als PDF, A4, 13 Seiten, mit Inhaltsverzeichnis, Glossar und Literaturverweisen |
| `index.html` | Lesefassung als eigenständige Seite, Schriften eingebettet, keine Abrufe bei Dritten |
| `hoerfassung.html` | Hörfassung zum Mitlesen, spielt `hoerfassung.mp3` |
| `hoerfassung.mp3` | Tonaufnahme, synthetische Stimme, 14 Minuten 5 Sekunden |
| `hoerfassung.md` | Sprechtext, wie er der Stimme vorgelegt wurde |
| `CLAIM_MATRIX.json` | 13 Aussagen mit Klasse, Grenze und Quelle |
| `ZENODO_METADATA.json` | Entwurf der Metadaten für den Eintrag |
| `LICENSE_NOTICE.md`, `CC-BY-NC-ND-4.0.txt` | Rechte und Lizenztext |
| `LAYOUT_QC.json` | Prüfung der Lesefassung: Titelseite auf einer Seite unter vier Druckbedingungen und in sieben Bildschirmgrößen, Seitenzahlen des Inhaltsverzeichnisses |
| `AUDIO_QC.json` | Prüfung der Tonspur: jeder Satz der fertigen MP3 maschinell zurückgehört, mit jeder Abweichung |
| `REVISION_LOG.json` | Jede Fassung mit ihrem Auftrag und ihren Gründen; Vorschläge an den Autor mit Gründen |
| `PACKAGE_MANIFEST.json`, `verify_package.py` | Größe und SHA-256 jeder Datei; Prüfung mit `python3 verify_package.py` |

## Was gesichert ist und was These

- Gesicherte, quellengebundene Physik: Lichtgeschwindigkeit (Einstein 1905), überlichtschnelle Raumausdehnung (Davis und Lineweaver 2004), Radius und Alter des Kosmos (Gott u. a. 2005, Planck 2018).
- Lehrbuchwissen: Lichtkegel, Inneres Schwarzer Löcher, kosmologisches Prinzip.
- These des Autors: Die Lichtgeschwindigkeit begrenzt die Datenaufnahme, nicht die Reichweite der Schlüsse; und Reichweite ist nicht Rechtfertigung. Ausdrücklich als Vorschlag gekennzeichnet.
- Verweis: Die Trennung von Erreichen und Erfassen ist in QIK-VRT bewiesen (PCI_T20 bis PCI_T24, #1082); hier nicht erneut bewiesen.
- Vorhaben: die Messung der drei Horizonte in der virtuellen Welt. Kein Ergebnis.
- Nicht beansprucht: Begutachtung, unabhängige Bestätigung, wissenschaftlicher Konsens, jede Aussage über die Natur.

## Mitwirkung

Idee, Thesen und Auftrag: Ingolf Lohmann. Ausformulierung, Grafiken, Tonspur und Paket: Claude (Anthropic), ein KI-Sprachmodell. Fassung 1.1.0 (Owner, 01.01.2027, 22:31 bis 22:45 MEZ: Titelseite lief über zwei Seiten, kein Inhaltsverzeichnis, Literaturverweise, Tonspur stellenweise unverständlich): Die Tonspur ist neu gesprochen. Alle 200 Sätze der fertigen MP3 wurden maschinell zurückgehört; 24 von 1978 Wörtern schrieb die Erkennung anders (1.21 %), jede Stelle steht in `AUDIO_QC.json`. Gehört hat eine Maschine, kein Mensch. Die Werkzeuge der Revision liegen in `build/`; die Quellen der Fassung 1.0.0 lagen dem Paket nicht bei.


Fassung 1.2.0 (Owner, 02.01.2027, 12:07 MEZ; Gründe in `REVISION_LOG.json`): Die Tonspur ist erneut gesprochen, schwierige Sätze bis zu 9-mal, und mit den unveränderten Dateien der Erkennung zurückgehört: 9 von 1978 Wörtern schrieb sie anders (0.46 %; in 1.1.0 waren es 24). Das Glossar nennt die sieben Sätze, auf die sich der Text beruft; die Hörfassung 1.1.0 nannte dort fünf. Gehört hat eine Maschine, kein Mensch.

## Vor einer Veröffentlichung

Der Autor entscheidet über Lizenz, Metadaten und Zeitpunkt. Die Ablage im Repository und der autonome Transport nach Zenodo folgen dem für die anderen Essays vorgesehenen Verfahren und brauchen die Freigabe des Autors für genau diesen Kandidaten sowie einen von Zenodo angenommenen Zugang.

## Rückgabe und Maschinenbeweis der Fassung 1.2.0

Seit dem 02.01.2027 liegen Quellenbindung, Belegrücklesung, Grenztests, `PREPUBLICATION_RETURN_RECEIPT.json` und `MACHINE_PROOF_BUNDLE.json` im Paket (Rückgabe an den Autor am 02.01.2027, 13:09:02 UTC). `CLAIM_MATRIX.json` führt die Klassen jetzt im Vokabular der Policy v2; die Aussagen sind unverändert. Die Freigabe des Owners, die Autorisierung und der Veröffentlichungsauftrag fehlen noch; sie entstehen mit der einen Freigabe für die ganze Pipeline (Backlog ZP6). Veröffentlicht ist nichts.
