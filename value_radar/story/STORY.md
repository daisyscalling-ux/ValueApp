# Story des Unternehmens

Stand 09.12.2026. Wunsch des Nutzers nach Buffetts Regel „Kaufe nur eine Aktie, deren Geschäft du verstehst“. Anlass war Tapestry: gute Kennzahlen, aber unklar, was die Firma macht.

## Entscheidungen des Nutzers (09.12.2026)

| Frage | Entscheidung |
|---|---|
| Bausteine | Geschäftsbeschreibung, Guidance aus dem Earnings Call, US-Jahresbericht 10-K, Umsatz nach Segmenten |
| Form | Deutsch, feste Gliederung, KI-Zusammenfassung gekennzeichnet, Original ausklappbar |
| Calls | Automatisch für Positionen im Portfolio, sonst auf Abruf |
| Wirkung | Nur Lesehilfe, kein Häkchen, kein Score-Beitrag |

**Reihenfolge des Baus:** je eine PR mit Messung, Baustein 1 zuerst.

## Baustein 1: Geschäftsbeschreibung (`story_beschreibung_v1`, `story_ki_v1`)

**Bestand vorher:** Die Pipeline holte die Beschreibung bei jedem Lauf aus dem ROIC-Profil (`business_summary`). Der Export in `cf_universum.json` ließ sie fallen: 0 von 1.342 Titeln hatten einen Text.

**Quelle:**
- ROIC `company/profile`, je Notierung des Universums, wöchentlich (Workflow `story.yml`).
- **Identität:** Die ROIC-Auflösung muss genau die Notierung treffen (`listing_symbol`), die ISIN muss gleich sein. Sonst bleibt der Titel offen mit Grund.
- **Herkunft:** Mitgeführt werden Abrufzeit, `sha256` und Länge des Originals (höchstens 4.000 Zeichen).
- **Fehlschlag:** Scheitert ein Abruf, bleibt die letzte Fassung. Die App kennzeichnet sie nach 45 Tagen als veraltet.

**KI-Zusammenfassung** (Claude Haiku 5.5, Stapel zu 15):

| Feld | Inhalt | Länge |
|---|---|---|
| `kurz` | Ein Satz, was die Firma macht (Pflicht) | 220 |
| `geschaeft` | Womit sie Geld verdient, Segmente, Vertriebswege | 700 |
| `angebot` | Bis 8 Produkte, Marken, Segmente, wörtlich aus dem Original | je 80 |
| `kunden_regionen` | Kunden und Regionen, leer wenn nicht genannt | 400 |
| `besonderheiten` | Bis 3 Punkte, was die Firma selbst hervorhebt („Laut Firma …“) | je 260 |

**Prüfung** (Pipeline und App gleich):
- Jede Zahl muss als Ziffernfolge im Original stehen („1.350“ gegen „1,350“).
- Jeder Angebotseintrag muss wörtlich im Original stehen, Groß- und Kleinschreibung egal.
- Felder, die das nicht erfüllen, werden geleert und gezählt.
- Ohne `kurz` bleibt die Zusammenfassung offen.
- Neu zusammengefasst wird nur bei geänderter Prüfsumme des Originals.

**App:** prüft erneut:
- Schema und Methoden;
- Identität;
- `sha256` des Originals, gegen die Quelle und gegen die Quelle der Zusammenfassung;
- Längen und Prüfregeln;
- Alter: Datei ≤ 9 Tage, Abruf ≤ 45 Tage, sonst als veraltet gekennzeichnet.

Die Anzeige steht ganz oben in der Einzelanalyse unter „Das Unternehmen“, vor allen Zahlen.

**Budget:**
- Anteil `story_beschreibung` 0,15 $ pro Monat (`ki/kosten.py`). Dafür wurden am 09.12.2026 die Anteile neu aufgeteilt (Entscheidung des Nutzers, `ki/KI.md`): Ereignisse und Briefing je 0,70 $, Trends 0,25 $; Summe mit Cloudflare 2,65 $, davon 0,20 $ Reserve für Baustein 2.
- Schätzung: rund 0,0003 $ je Titel. Das ergibt etwa 0,40 $ für alle rund 1.300 Titel.
- Je Lauf höchstens 8 Stapel (120 Titel). Die Reihenfolge ist kauf (99), beobachten (226), dann der Rest nach Composite. Kauf und Beobachten sind nach etwa 3 Wochen fertig, der Rest nach etwa 11 Wochen.
- Schneller geht es mit Läufen von Hand (je bis 120 Titel, bis der Anteil erreicht ist).

**Grenzen und Verzerrungen:**
- Die Beschreibung ist die Selbstdarstellung der Firma. Risiken, Schwächen und Streitfälle fehlen meist. Deshalb heißen die Besonderheiten „laut Firma“, und die Story ersetzt nicht die Risiko- und Halte-Prüfung.
- Firmen mit ausführlicher Beschreibung bekommen eine reichere Story. Das sagt nichts über die Qualität des Geschäfts.
- Die Prüfung erfasst Zahlen und Angebotsnamen, nicht den übrigen Wortlaut. Eine falsche Verallgemeinerung ohne Zahl kann durchrutschen. Das Original ist deshalb immer ausklappbar.
- Zahlen, die im Original als Wort stehen („two segments“), fallen bei Ziffern-Schreibweise heraus. Das ist eine bewusst strenge Regel.

**Messung:** Lokal nicht möglich, weil der ROIC-Schlüssel nur im Workflow liegt. Die Abdeckung je Grund (`messung.offen_gruende`) steht nach dem ersten Lauf in `cf_story.json` und im Workflow-Bericht.

**Tests:**
- `value_radar/story/test_beschreibung.py`: 16 Fälle.
- valueapp-cf `tests/story.test.mjs`: 9 Fälle.

### Messung nach dem ersten Lauf (09.12.2026, 21:10 UTC)

- **Beschreibungen:** 1.308 von 1.340 Titeln (97,6 %). Offen sind 31 wegen ISIN-Abweichung und 1 ohne Beschreibung bei ROIC.
- **KI:** 8 Aufrufe, 120 Titel zusammengefasst (alle 99 Kaufkandidaten), 0 Firmen und 49 einzelne Angaben verworfen.
- **Kosten:** 0,024 $, rund 0,0002 $ je Titel. Alle Titel kosten etwa 0,25 $.
- **Laufzeit:** 14 min, davon etwa 11 min ROIC-Abrufe.

**Stichprobe** von 7 Zusammenfassungen gegen das Original (Tapestry, Novo Nordisk, Adobe, Fujikura, Shionogi, Bureau Veritas, Aedifica): Sie geben den Text sachlich wieder, ohne Zusätze.

**Schwächen der Quelle:**
- 239 von 243 „Besonderheiten“ sind nur Gründung und Sitz.
- 71 von 120 Titeln nennen keine Kunden oder Regionen.
- Bei Tapestry steht noch Stuart Weitzman, 2025 verkauft. Der Text ist teils älter als die Kennzahlen.

Die App zeigt den Abschnitt deshalb seit 10.12.2026 als „Eckdaten laut Firma“. Stärken, Strategie und Aktualität folgen aus 10-K und Calls (Bausteine 2 und 3).

**ISIN-Abweichungen (31):** Es geht um Aktiengattungen und ADRs (B-Aktien in Schweden und Dänemark, BRK.B, GOOG, HEN3, BF.B, US-Notierungen von BP, GSK, HSBC, Rio Tinto, Unilever, WPP).
- Nach den bekannten ISINs führt das Universum bei einigen die ISIN der anderen Gattung, etwa STO:ERIC_B mit der A-Aktie, BRK.B mit BRK.A, GOOG mit GOOGL.
- Bei MIL:ISP wirkt die Universum-ISIN dagegen richtig. Bei SIX:ROP war sie falsch (berichtigt 23.12.2026).
- Seit 10.12.2026 wird die von ROIC gelieferte ISIN mitgeführt (`roic_isin`), nicht übernommen. Die Klärung steht seit 23.12.2026 in `GATTUNGS-ISIN.md` (23 korrigiert, 8 ADRs mit geprüftem ISIN-Paar).

**Seit 10.12.2026:** je Lauf bis 40 Stapel (600 Titel, etwa 0,12 $), Zeitgrenze 30 min für die KI, Timeout 60 min. Der Rückstand von 1.188 Titeln ist damit nach 2 Läufen abgebaut.
