# Datierte Ersatzversorgung

## Ablauf

`fundamentals-daily` ergänzt täglich die bekannte Universumsliste. Jeder Titel wird getrennt mit maximal 45 Sekunden abgefragt. Ein Lauf hat 120 Minuten Budget und speichert nach jedem Titel. Der nächste Lauf beginnt bei den am längsten nicht versuchten Titeln. Eine vollständige tägliche Aktualisierung ist damit kein garantierter Zustand; die Abdeckung steht im Index.

Die Cloudflare-Einzelanalyse liest automatisch die Datei ihrer exakten Notierung. Bei fehlendem oder über 24 Stunden altem Snapshot kann sie einen GitHub-Einzelabruf starten. Dafür muss das bereits vorgesehene Secret `QUANTUM_GITHUB_TOKEN` im Worker vorhanden sein (ValueApp, Actions read/write). Ohne Token funktioniert die tägliche Versorgung, der Einzelabruf wird als nicht eingerichtet angezeigt. Nach Abschluss des Jobs erneut laden. Es ist keine manuelle Aktivierung einer Datenquelle notwendig.

## Quellen und Auswahl

- Yahoo: getrennte datierte Jahresabschluss-Tabellen, Kursdaten und Analystenbeobachtungen; keine Übernahme des undatierten Profil-EPS als Jahresabschluss-EPS.
- SEC: für bekannte CIKs und US-GAAP aus derselben 10-K/10-K-A-Einreichung. `SEC_USER_AGENT` wird ausschließlich aus dem vorhandenen GitHub-Secret gelesen. Keine erfundene Kontaktadresse. IFRS/unternehmensspezifische XBRL-Tags werden nicht geraten.
- Geprüfte Unternehmensberichte in `reviewed/` können die Lücke bis zum strukturierten Bericht schließen. Das sind explizit manuell geprüfte Daten mit Quelle/Veröffentlichungsdatum. Neuere strukturierte Berichte ersetzen sie. Initial ist Microns Bericht vom 30.09.2026 enthalten.

Primärdaten werden nur durch einen mindestens gleich neuen, passenden Jahresblock ersetzt. Währung, exakte Notierung und Zeitraum müssen passen. Abgeleitete historische Aktienzahlen aus altem Börsenwert/heutigem Kurs werden nicht als neue Anbieterbeobachtung verkauft. Unpassende Währungen (beispielsweise ADR gegenüber Heimatabschluss) bleiben offen; keine geratene ADR-Ratio oder Wechselkurskorrektur.

## Verbindliche Lückenregeln

- Eine neue Abrufzeit macht alte Berichtsperioden nicht neu.
- Fehlgeschlagene/ältere Antworten löschen keine neueren gespeicherten Jahresblöcke. Das ursprüngliche Abrufdatum des zurückbehaltenen Blocks bleibt erhalten.
- Annual: maximal 460 Tage alt, letzte erfolgreiche Bestätigung maximal sieben Tage. Meldet der Anbieter bereits ein neueres Geschäftsjahr, wird das alte nicht als aktuell akzeptiert.
- Kursblock: Snapshot maximal 36 Stunden, Kursbeobachtung maximal vier Kalendertage (Wochenendpuffer), Datum sichtbar.
- EPS-Prognosen ohne expliziten Zeitraum bleiben als Rohbeobachtung erhalten, werden aber nicht als gesicherte Forward-EPS importiert.
- CFO minus Brutto-Capex bleibt separat. Es ist kein bestätigter FCFF für den vorhandenen Unternehmenswert-DCF. Fehlende Nettoverschuldung wird in DCF/EV/EPV nicht mehr als null angenommen.
- Werden neue Jahresdaten gewählt, werden nicht passende alte Finanzkennzahlen, forensische Paare und Diagrammreihen entfernt. Sie werden nicht aus anderen Perioden aufgefüllt.

## Installation

Repository: Collector/Tests/Reviewed-Daten nach `value_radar/fundamental_export/`, Workflow nach `.github/workflows/fundamentals-daily.yml`. Ergebnisse: `value_radar/daten/fundamentals/`.

Nach Merge zuerst `fundamentals-daily` starten, anschließend den aktualisierten lokalen `cf`-Ordner wie bisher deployen. `SEC_USER_AGENT` ist bereits für das Risikoprojekt vorgesehen. Es sind keine kostenpflichtigen neuen Datenzugänge erforderlich.

## Was damit nicht behauptet wird

Keine Quelle garantiert alle Felder für jede Aktie. Vollständige Methodeneingaben müssen je Titel geprüft werden. Insbesondere FCFF, explizit datierter Analysten-EPS-Konsens, ADR-Umrechnungen und nicht standardisierte SEC-Tags können offen bleiben. Fehlende Werte sind sichtbar offen und kein Kauf-/Verkaufssignal. Diese Versorgung ersetzt noch nicht den Python-Bewertungskern des alten Screener-Exports; dessen verdächtige Werte werden durch die lokale Konsistenzprüfung unterdrückt.

## Tests

Python: Datums-/Währungsbasis, veraltete Yahoo-Tabellen, exakte Notierungen, SEC-Zeiträume und gleiche Einreichung, Erhalt älterer Bestätigungsdaten.
TypeScript: echte Blockübernahme, Nichtvermischung mit altem FCFF, falsche Währung/Identität, veraltete/future Snapshots, Primärdaten neuer als Ersatzdaten, begrenzte GitHub-Abrufe und Fehlerbehandlung.

## Dauerhafte Aufnahme neuer Aktien

Neue Zeilen in cf_universum.json werden im nächsten täglichen Lauf automatisch berücksichtigt. Explizit angefragte EXCHANGE:SYMBOL-Notierungen werden vor dem ersten Netzabruf in index.json unter registered gespeichert. Auch ein fehlgeschlagener erster Versuch oder ein erschöpftes Laufbudget entfernt diese Registrierung nicht. Erfolgreiche ältere Einzelabrufe werden ebenfalls in die tägliche Auswahl aufgenommen. Unbekannte unqualifizierte Namen werden abgewiesen; keine erfundene Börsenzuordnung.

Der Cloudflare-Worker benötigt zusätzlich sein aktualisiertes Deployment: Einzelanfragen werden dauerhaft in UNIVERSE unter fundamental-pending: gespeichert. Der vorhandene Viertelstunden-Cron prüft maximal fünf Einträge pro Durchgang mit fortgesetztem Seitencursor. Er bündelt Wiederholungen und wartet nach einem akzeptierten erneuten Start mindestens sechs Stunden. Ein Eintrag wird erst gelöscht, wenn ein neuerer, zur Notierung passender Datensatz veröffentlicht ist, nicht bereits nach HTTP 204. Das fängt ersetzte wartende GitHub-Läufe ab. Voraussetzung bleiben QUANTUM_GITHUB_TOKEN mit Actions-Zugriff und die bestehende UNIVERSE-Bindung.

Diese Mechanik garantiert Aufnahme und erneute Versuche, nicht die Verfügbarkeit beliebiger Daten beim Anbieter. Währungs-/ADR-Konflikte und unbekannte Börsen bleiben offen statt mit Ersatzwerten kaschiert zu werden. Der globale Coverage-Bericht beschreibt weiterhin den jeweils angefragten Lauf; ein Einzelabruf ist kein vollständiger Universumsnachweis.

## Teilabschlüsse und Währungseinheiten

Aktuelle Yahoo-Jahresabschlüsse mit positivem Umsatz werden auch ohne verwässertes EPS gespeichert. Fehlende Felder werden in missing_fields ausgewiesen; fehlendes EPS wird nicht aus TTM-Werten oder aktuellen Aktienzahlen nachgerechnet. coverage.json führt missing_eps zusätzlich zu without_annual auf. Echte veraltete Abschlüsse hinter lastFiscalYearEnd werden weiterhin zurückgewiesen.

Der Cloudflare-Adapter kann GBP und GBp/GBX über den festen Einheitenfaktor umrechnen. Preis, Analystenziel und 52-Wochen-Band erhalten dieselbe Einheit; Aktienzahl, Beta und Analystenanzahl bleiben unverändert. Bei Finanzblöcken werden Geldbeträge und EPS skaliert, Margen und Wachstumsraten nicht. coverage.json weist reine GBP/Pence-Fälle als minor_unit_difference aus; diese Liste ist eine Teilmenge der Roh-Währungsunterschiede. Andere Devisen und ADR-Verhältnisse werden nicht geraten.

Quellen: London Stock Exchange, https://www.londonstockexchange.com/stock/SSE/sse-plc/company-page (Handelswerte kleiner Einheiten werden in Hauptwährungen dargestellt); SEC/Investor.gov, https://www.investor.gov/introduction-investing/investing-basics/glossary/american-depositary-receipts-adrs (ein ADR kann mehrere Aktien oder einen Bruchteil repräsentieren).

## Datierte FX-Referenzen und bestätigte Aktienbasis

Ein EZB-Abruf pro Lauf liefert references.json und die FX-Metadaten in jedem Datensatz. Veraltete (>7 Tage), zukünftige, leere oder ungültige Referenzen werden abgewiesen. Es werden keine Ersatzkurse aus Aktienpreisen errechnet. Die Umrechnung dient der Bewertung in heutiger Handelswährung, nicht der historischen Neuberechnung des Jahresabschlusses.

share_basis.json enthält zunächst die primär belegten 1:1-Zuordnungen NYSE:SAP und LSE:EXPN mit Quelle und Prüfdatum. Der lokale Adapter benötigt eine exakt passende Notierung, Berichts-/Handelswährung, gewöhnliche EPS-Basis und maximal 180 Tage alte Prüfung. Andere ADR-Verhältnisse bleiben ausgeschlossen, bis auch der Nenner der Unternehmensbewertung verifiziert ist. Neue Währungspaare werden nicht pauschal freigeschaltet. SAP: https://www.sap.com/investors/en/stock/adr.html; Experian: https://www.experianplc.com/investors/shareholders.

Fehlende CIKs werden einmal je Lauf aus der offiziellen SEC-Börsen-/Tickerliste ergänzt. Symbol und Börse müssen exakt passen; mehrdeutige Treffer bleiben leer. Voraussetzung ist SEC_USER_AGENT. Ein Fehler dieser Referenzquelle verhindert nicht die bisherigen Abrufe. annual_diagnostics und annual_gap_reasons helfen zwischen leeren Anbietertabellen und veralteten/unvollständigen Jahresdaten zu unterscheiden.


## Identität vor Datenabdeckung
Ticker, Börse und Aktienklasse müssen passen. Ein beliebiger is_primary-Treffer oder gleicher ISIN-Ländercode genügt nicht. Der ursprüngliche Resolver verwendet listing_identity.py. Collector und Cloudflare sperren widersprüchliche Altzeilen. Für bekannte Yahoo-Suffixe erzeugt der Collector neue eindeutige Abrufe ohne alte CIK, ISIN, Namen oder Finanzdaten zu übernehmen.
Aktivierung: Merge, Desktop/cf deployen, precompute-3tage starten, danach fundamentals-daily ohne Symbolfilter. Bis der Universumsexport erneuert ist, kann der sichtbare Bestand kleiner sein. Zusätzliche GitHub-Quelldateien liegen lokal unter github-source-updates.

## Ergänzung trotz fehlendem EPS beim Zweitanbieter

Ein fehlendes Yahoo-EPS blockiert nicht länger alle Bilanz- und Cashflowwerte: Bei exakt gleicher Jahresperiode und Währung müssen Umsatz sowie entweder verwässertes EPS oder Jahresüberschuss zwischen den Quellen übereinstimmen (relative Toleranz 0,1 %). Ein vorhandener Widerspruch in einem dieser gemeinsamen Vergleichswerte sperrt die Ergänzung. Werte je Aktie und Aktienzahlen werden über den Jahresüberschuss-Abgleich nicht übertragen. Bereits vorhandene Werte und explizit gemeldete Nullen bleiben erhalten; negative Schulden werden nicht ergänzt. Fehlende Schulden werden niemals als null angenommen.

field_sources dokumentiert Quelle, Periode und verwendete Vergleichsfelder. Die App zeigt die ergänzende Quelle unter Datenstand und Quellen an. Beim Wechsel des Jahresblocks wird auch ein zuvor gespeicherter CFO-minus-Capex-Wert gelöscht, wenn die neue Periode dafür keine vollständigen Daten bietet. Dieser Wert ist weiterhin kein bestätigter FCFF.

annual_diagnostics nennt nun die konkret fehlenden Felder und unterscheidet fehlenden Umsatz, leere Tabellen, alte/zukünftige Perioden sowie eine Abweichung zum vom Anbieter gemeldeten Geschäftsjahresende. Daraus wird keine unbewiesene Aussage über einen noch unveröffentlichten Geschäftsbericht abgeleitet.

Aktivierung dieser Ergänzung: PR zusammenführen, nach dem bereits laufenden Universumsexport fundamentals-daily auf main starten. Der laufende Export braucht nicht abgebrochen oder neu gestartet zu werden. Für Quellenanzeige und Bereinigung alten Cashflows den aktualisierten cf-Ordner deployen. Der allgemeine Abgleich des Screener-Bewertungskerns mit der Einzelanalyse bleibt ein eigenes offenes Arbeitspaket.


## Nordische Aktiengattungen bei Yahoo (10. November 2026)

Seit der Notierungsreparatur vom 23.10.2026 tragen 41 nordische Notierungen Symbole wie `STO:ATCO_A` oder `CPH:NOVO_B`. `yahoo_symbol` übersetzte sie zu `ATCO_A.ST`, Yahoo kennt aber nur `ATCO-A.ST`. Die Abrufe scheiterten deshalb täglich mit `provider_or_identity`. Betroffen waren unter anderem Volvo, Novo Nordisk, Ericsson, Atlas Copco, H&M, Investor, SEB, Handelsbanken, Swedbank, Maersk und Carlsberg. Sie hatten keine Abschlussdateien unter dem Notierungssymbol, und ihre ADRs bekamen kein Umtauschverhältnis.

Neu gilt:
- An STO, CPH und HEL wird der Gattungsbuchstabe mit Bindestrich angehängt.
- Eine geänderte Yahoo-Zuordnung löst sofort einen neuen Versuch aus, ohne Wartezeit: `corrected_london_retry` gilt jetzt allgemein, wenn das gespeicherte `mapped_symbol` abweicht.

Geprüft: Alle 41 neuen Symbole liefern bei Yahoo Kurse (HTTP 200), die alten nicht (HTTP 404).

## Analystenempfehlungen `analysts` (17.11.2026)

`analyst_recommendations` schreibt den Yahoo-Empfehlungstrend des laufenden Monats (`recommendations`, Zeile `period=0m`) als Block `analysts`:
- Inhalt: Methode `yahoo_recommendations_0m_v1`, `as_of` (Abrufzeit), Quell-URL, `strong_buy`, `buy`, `hold`, `sell`, `strong_sell`.
- `usable=False` mit Grund, wenn die Zeile fehlt, eine Zahl fehlt, negativ oder nicht ganzzahlig ist oder alle null sind. Nichts wird geschätzt.

Das ist die einzige Quelle des Analystenvotums für App und Screener. `applyAnalystRatings` in `fundamental-supplement.ts` prüft Notierung, Methode und Alter (≤ 7 Tage) erneut. Der Grund: Im Abgleich vom 17.11.2026 nahm der Screener Yahoo und die App Finnhub; `FINNHUB_API_KEY` ist im Repo ValueApp leer.

Livetest 17.11.2026: AAPL 6/20/13/3/3, SAP.DE 6/18/5/0/0. Tests: `AnalystTests` in `test_export_fundamentals.py` (1 Positiv-, 7 Negativfälle).

## Gewinnüberraschungen `surprises` (17.11.2026)

`earnings_surprises` schreibt Yahoos `earnings_history` (die letzten Quartale) als Block `surprises` (`yahoo_earnings_history_v1`), neueste zuerst. Je Quartal stehen Quartalsende, Ist-EPS, Schätzung und `surprise_pct` = (Ist − Schätzung) / |Schätzung| × 100 darin, selbst gerechnet in Prozent. Yahoos `surprisePercent` ist ein Anteil und wird nicht übernommen.

Quartale ohne Ist, ohne Schätzung oder mit Schätzung 0 entfallen. Unter 2 Quartalen ist der Block `usable=False` mit Grund.

Das ist die einzige Quelle für App und Screener. `applyEarningsSurprises` prüft Notierung, Alter (Abruf ≤ 7 Tage, jüngstes Quartal ≤ 200 Tage) und Mindestzahl erneut.

Livetest 17.11.2026: AAPL 4 Quartale, jüngstes 2026-09-30 mit +5,80 %; Toyota (7203.T) +15,79 %. Tests: `SurpriseTests` (Prozentrechnung, Reihenfolge, Verlustquartal, 6 unvollständige Fälle).

## Kennzahlen je Aktie und Geschäftsjahr (`per_share`, seit 26.11.2026)
- **Wunsch des Nutzers:** KGV, KBV, Graham-Zahl, EPS, Gewinn, Gewinnwachstum und Dividende je Geschäftsjahr in der Einzelanalyse.
- **Block `per_share`** (`yahoo_annual_per_share_v1`, Funktion `kennzahlen_jahre`), bis zu 4 Geschäftsjahre:
  - aus den Yahoo-Jahresabschlüssen: `Diluted EPS`, `Net Income`, `Stockholders Equity`, `Ordinary Shares Number` (sonst `Share Issued`), `Cash Dividends Paid`;
  - aus der unbereinigten Kurshistorie (`history(period='6y', auto_adjust=False)`): Schlusskurs am letzten Handelstag bis zum Stichtag (höchstens 7 Tage davor, sonst `None`) und Summe der Dividenden je Aktie im Geschäftsjahr. Ohne Kurshistorie bleibt die Dividende `None`, nicht 0.
- **Rechnen:** KGV, KBV, Graham-Zahl, Rendite und Wachstum rechnet und prüft die App (`kennzahlen-je-aktie.ts`).
- **Laufendes Geschäftsjahr** (`per_share.laufend`, `dividende_laufend_v1`, seit 31.12.2026, P119): Summe und Zahl der Ausschüttungen je Aktie nach dem letzten
  Stichtag, höchstens 365 Tage, aus derselben Kurshistorie (kein zusätzlicher Abruf). Nur gezahlte Beträge (Ex-Tag), keine Prognose. Null heißt: keine Ausschüttung.
  Ohne Kurshistorie oder Währung bleibt der Block leer. Nur Anzeige in der App (`scoreContribution` 0). Anlass: Jumbo S.A., 2026 schon 2,20 € gezahlt.
- **Tests:** `test_per_share.py` (im Workflow `fundamentals-daily`).
- **Live-Probe ADI:** GJ 2022–2025 vollständig, z. B. GJ 2025: EPS 4,56 $, Dividende 3,89 $, Kurs zum Stichtag 234,13 $.

## EPS halten bei Anbieterausfall (`eps_frueherer_abruf_v1`, seit 03.12.2026)
**Befund:** Seit dem Lauf vom 01.12.2026 (ab etwa 13 Uhr UTC) liefert Yahoo für Titel außerhalb der USA in der Jahres-Gewinn- und Verlustrechnung keine Zeilen „Diluted EPS“, „Basic EPS“ und „Diluted Average Shares“ mehr.
- Geprüft am 03.12.: Henkel, SAP, Toyota, Nestlé und Shell ohne diese Zeilen, Apple mit. `yfinance` war unverändert 0.2.66, und der Export-Code hatte sich nicht geändert.
- **Folge:** 825 Yahoo-Abschlüsse ohne EPS (vorher 57). Die Prognose-EPS wurde „nicht prüfbar“, die Kurs-Gewinn-Methoden fielen weg.
- Am 02.12. änderte sich der Fair Value bei 239 Titeln um mehr als 15 %, im Median um +21 %. Henkel: 67,84 → 175,85 EUR, Urteil „meiden“ → „beobachten“.

**Regel** (Entscheidung des Nutzers, `eps_halten`):
- Fehlt das verwässerte EPS, übernimmt der Export EPS und verwässerte Aktienzahl desselben Abschlusses aus dem letzten Abruf mit Wert:
  - zuerst aus der vorigen Datei;
  - sonst aus der einmaligen Wiederherstellung `eps_wiederherstellung_2026-12-01.json` (Daten-Commit 880d4e5f7c vom 01.12.2026 14:32 UTC, für 2 Titel 380857774b vom 30.11.).
- Bedingungen: gleicher Stichtag, gleiche Währung, gleicher Jahresgewinn (0,1 %), kein Split nach dem damaligen Abruf.
- Kein 7-Tage-Limit, weil sich ein berichteter Jahreswert nicht ändert. Er gilt, bis ein neuerer Abschluss kommt. Liefert der Anbieter wieder ein EPS, hat dieses Vorrang.
- Kennzeichnung in `field_sources`: Methode, ursprünglicher Abrufzeitpunkt, Herkunft, Grund. Dazu ein Hinweis in `issues`.

**Probelauf** (Dateien von main, 03.12.):

| | Abschlüsse |
|---|---|
| ohne EPS | 832 |
| wiederhergestellt | 775 |
| bleiben offen | 57 (hatten schon vor dem 01.12. kein EPS) |

Bei 19 der wiederhergestellten Werte weicht EPS × Aktienzahl um mehr als 20 % vom Jahresgewinn ab (u. a. Syensqo, Mazda, Takeda; Minderheiten, Hybridkapital, Einheiten). Das war schon vor dem Ausfall so und bleibt ein eigener Prüfpunkt.

**App:** Fehlt das EPS trotzdem und tragen die Kurs-Gewinn-Methoden mehr als ein Drittel des Playbook-Gewichts, bleibt der Fair Value offen statt neu gewichtet (`fv_kernausfall_v1`, valueapp-cf `valuation.ts`). Im Normalbetrieb (Universum vom 01.12. vor dem Ausfall) betrifft das 3 Titel: Prosus, SCOR, Schroders Capital Global Innovation Trust.

**Grenze:** Ob Yahoo die Zeilen wieder liefert, ist offen. Für das nächste Geschäftsjahr gibt es ohne Anbieter kein EPS. Bis zu den Abschlüssen 2026 (ab Februar 2027) ist eine zweite Quelle nötig.

## EPS je Aktie halten (`per_share_eps_frueher_v1`, seit 12.12.2026)
**Befund (12.12.2026, Anlass Micron):** In der Tabelle „Kennzahlen · Jahresabschlüsse“ fehlte das EPS fast überall. Ursache ist ein eigener Fehler im Archiv der Kennzahlen je Aktie, kein neuer Ausfall:
- Yahoo liefert das verwässerte EPS seit dem 01.12.2026 nicht mehr (siehe oben). `eps_halten` sicherte nur den Jahresabschluss (`annual`), nicht den Block `per_share`.
- `per_share_archivieren` gibt einer neuen Yahoo-Lieferung desselben Stichtags Vorrang. Die neue Lieferung trug `eps_diluted: None` und überschrieb damit den früher gelieferten Wert.
- Messung auf main (12.12.): 6.575 von 6.605 Yahoo- und Archivjahren ohne EPS, 1.647 von 1.650 Titeln ganz ohne. Am 30.11. hatte Micron noch −5,34 / 0,70 / 7,59 / 74,33 $ (GJ 2023–2026).
- **Folge:** Ohne EPS blieben in diesen Jahren KGV und Graham-Zahl offen. Außerdem fand der SEC-Abgleich kein Jahr mehr („Kein Geschäftsjahr zum Abgleich mit Yahoo“, 538 Titel). Bei 443 Titeln stand dieser Grund neben einem älteren, behaltenen SEC-Block.

**Regel** (gleiche Regel wie `eps_halten`, Entscheidung des Nutzers vom 01.12.2026):
- Fehlt in einem Yahoo- oder Archivjahr das EPS, übernimmt der Export den früher von Yahoo gelieferten Wert desselben Stichtags:
  - zuerst aus der vorigen Datei;
  - sonst aus der einmaligen Wiederherstellung `eps_je_aktie_wiederherstellung_2026-12-01.json`. Sie enthält 1.639 Titel und 6.467 Jahre aus den Daten-Commits 880d4e5f7c (01.12.2026 14:32 UTC) und, falls dort kein Wert steht, 380857774b (30.11.2026).
- Bedingungen:
  - gleiche Notierung (`symbol`, `yahoo_symbol`);
  - gleicher Stichtag und gleiche Abschlusswährung;
  - gleicher Jahresgewinn (0,1 %);
  - kein Split nach dem Lieferdatum.
- Ein neu geliefertes EPS hat immer Vorrang. SEC- und EDINET-Jahre bleiben unberührt.
- Kennzeichnung je Jahr in `feld_quellen.eps_diluted` mit Methode, ursprünglichem Lieferdatum (bleibt über Folgeläufe erhalten), Herkunft und Grund.
- Die App prüft die Kennzeichnung beim Lesen und nennt die Jahre unter den Hinweisen der Tabelle.
- Das gehaltene EPS wird vor dem SEC-Abgleich eingesetzt (`collect`). So findet der Abgleich wieder Jahre, und der SEC-Block wird beim nächsten Abruf neu gebildet.
- Ohne Abruf trägt `schulden_nachtragen` die Werte bei jedem Lauf in alle gespeicherten Dateien nach.

**Verzerrung:** Die Regel setzt nur Werte ein, die Yahoo für denselben Abschluss selbst geliefert hat. Ein Restatement (anderer Gewinn) oder ein späterer Split lässt das Jahr offen. Sie schönt keinen Titel gegenüber dem Stand vor dem 01.12.

**Probelauf** (Kopie der Dateien von main, 12.12., nur diese Regel):

| | Jahre | Titel |
|---|---|---|
| mit EPS vorher | 30 | 3 |
| mit EPS nachher | 6.436 | 1.633 |
| bleiben offen | 169 | |

Die 169 offenen Jahre:
- 138 ohne früheren Wert, darunter Umicore 2024, Fujifilm 2025 und Sika 2024;
- 27 ohne Jahresgewinn (z. B. CHGCF);
- 4 nach einem Split seit dem Abruf (Fiserv).

Micron: GJ 2023–2026 = −5,34 / 0,70 / 7,59 / 74,33 $.

**Grenze:** Geschäftsjahre, die Yahoo erst nach dem 01.12.2026 liefert, haben weiter kein Yahoo-EPS. Für US-Titel deckt SEC das nur für Jahre vor dem ältesten Yahoo-Jahr ab. Eine Ergänzung desselben Jahres aus dem 10-K wäre eine eigene Methodenentscheidung.

## Zweite EPS-Quelle außerhalb der USA (`eps_zweitquelle.py`, seit 03.12.2026)
**Entscheidung des Nutzers:** EDINET für Japan, ROIC für die übrigen Titel, ROIC erst nach einer Messung.

**Japan** (`eps_edinet_v1`, `edinet_einsetzen`):
- Quelle: das verwässerte EPS aus dem amtlichen EDINET-Bericht desselben Geschäftsjahres (`daten/cf_edinet_je_aktie.json`). Ohne ausgewiesene Verwässerung gilt das unverwässerte EPS, gekennzeichnet.
- Bereinigt um Aktiensplits nach dem Stichtag (Splitliste der Datei).
- Nur bei gleichem Jahresgewinn (±2 %), damit EPS und übriger Abschluss zusammenpassen.
- Vorrang: Anbieter-EPS, dann EDINET (auch statt eines gehaltenen Yahoo-Werts), dann gehaltener Wert.
- **Messung** (03.12.2026, 224 Japan-Abschlüsse): mit Split-Bereinigung stimmt EDINET bei 204 auf 1 % mit dem bisherigen Wert überein.
- **Probelauf:** EDINET wird bei 208 Titeln eingesetzt. Vier bisherige Yahoo-Werte werden dabei korrigiert:
  - TSE:6302: 5.331 → 257 JPY
  - Takeda: +119,64 → −96,75 JPY bei Jahresverlust
  - TSE:5108: −4 %
  - TSE:6113: −2 %
- Offen bleiben: 9 Titel ohne EDINET-Daten, 4 mit anderem Jahresgewinn (z. B. Daiichi Sankyo 279,7 gegen 259,9 Mrd. JPY), 1 ohne Bericht zum Stichtag. Bei ihnen gilt weiter der gehaltene Wert.

**Messlauf ROIC** (03.12.2026, 666 Titel, Vergleich mit dem EPS des Jahresabschlusses 2025):

| Ergebnis | Titel |
|---|---|
| auf 1 % gleich | 492 |
| auf 5 % gleich | 65 |
| über 5 % abweichend | 49 |
| ohne ROIC-Wert | 60 |

Bei den Abweichungen liegt ROIC fast immer höher (36 von 40 Beispielen), oft bei Banken, Versicherern und Telekoms (ABN Amro, Société Générale, NN, Orange). ROIC rechnet das EPS offenbar aus Gewinn und Aktien ohne Abzug von Hybrid- und AT1-Kupons. Diese Titel sähen damit zu günstig aus.

**Freigabe je Titel** (Entscheidung des Nutzers, `roic_eps_freigabe_v1`):
- ROIC gilt nur für Titel, bei denen es im letzten bekannten Jahr auf 1 % mit dem berichteten EPS übereinstimmte.
- Die Liste steht in `roic_eps_freigabe.json`, mit `reviewed_on` und `review_expires` (1 Jahr). Gebaut wird sie aus dem Messlauf: `python eps_zweitquelle.py freigabe <messung.json> roic_eps_freigabe.json`.
- Ohne Liste oder nach Ablauf bleibt das EPS offen mit Grund. Für nicht freigegebene Titel wird ROIC gar nicht erst abgerufen.

**Übrige** (`eps_roic_v1`, `roic_eps`):
- Quelle: verwässertes EPS der ROIC-Jahreszeile, Stichtag ±7 Tage, gleiche Währung, Jahresgewinn ±2 %. Nur unverwässertes EPS genügt nicht.
- Noch nicht eingesetzt. Der Workflow `eps-zweitquelle-messung` vergleicht ROIC mit dem EPS des Jahresabschlusses (666 Titel); das Ergebnis steht im Artefakt.
- Bei hoher Übereinstimmung folgt der Einbau mit derselben Vorrangregel.

**Grenze:** Schweiz, Großbritannien und das übrige Europa haben bis dahin für neue Geschäftsjahre kein EPS. Die Abschlüsse 2026 kommen ab Februar 2027.

## Gesamtschulden ohne Anbieterwert (`schulden.py`, seit 06.12.2026)

**Befund (06.12.2026):** 45 Ergänzungsdateien ohne Gesamtschulden im Jahresabschluss. Bei 21 Titeln rechnete die App mit den ROIC-Nettoschulden desselben Jahres; ROIC setzt fehlende Schulden auf 0, die Nettoschulden waren dort nur −Kasse. Für Keyence, Fanuc und Nintendo stimmt das, für E.ON, Knorr-Bremse, Novonesis oder Siegfried nicht. Fehler im eigenen Code (App), jetzt behoben.

**Regel (Entscheidung des Nutzers „Offen, außer geprüft schuldenfrei“):**

| Fall | Ergebnis | Kennzeichnung |
|---|---|---|
| US-Abschluss, SEC-Finanzschulden desselben 10-K vollständig (Gesamtposten oder lang- plus kurzfristiger Teil) | Gesamtschulden = Finanzschulden, ohne Operating-Leasing; Leasing-Einordnung „nicht enthalten“ | `sec_finanzschulden_v1` |
| SEC-Posten unvollständig (nur langfristiger Teil, z. B. BDX) | offen, Hinweis „SEC-Finanzschulden unvollständig“ | – |
| Eintrag in `schuldenfrei.json` (Notierung, ISIN, Geschäftsjahr ±15 Tage, Beleg mit Quelle, Prüfsumme, Seite, Prüfung gültig) | Gesamtschulden 0 (Kredite, Anleihen; Leasing nicht enthalten) | `gepruefte_schuldenfreiheit_v1` |
| Eintrag in `schulden_bericht.json` (seit 31.12.2026, P118): Anbieter meldet genau den geprüft unvollständigen Wert | Summe der Posten aus der Konzernbilanz, mit Leasing; Begründung in `BEWERTUNG_RECHENWEG.md` | `schulden_bericht_v1` |
| ISIN abweichend, anderes Geschäftsjahr, Prüfung abgelaufen | offen, mit Grund | – |
| sonst | offen; die App rechnet ohne Nettoschulden, EV-Methoden entfallen | – |

Echte Anbieterschulden werden nie überschrieben. `schulden_nachtragen` wendet die Regel nach jedem Lauf auf alle gespeicherten Dateien an, ohne Abruf.

**Verzerrung:** Ein fehlender Schulden-Tag im 10-K ist kein Beleg für Schuldenfreiheit (45 US-Titel mit Yahoo-Schulden haben keinen der geprüften Tags, z. B. Cisco 29,5 Mrd. $). Deshalb nur kuratierte Belege. Schuldenfreiheit ohne Leasing beschönigt leasingintensive Firmen leicht; der Hinweis nennt das.

**Probelauf auf einer Kopie von main (06.12.2026):** 11 Dateien ergänzt: SEC 8 (ADI 13,11 Mrd., COR 11,27, CRH 17,65, EIX 40,39, FISV 29,00, HPQ 9,30, MET 15,18, WDC 1,05 Mrd. $), geprüft schuldenfrei 3 (Keyence, Fanuc, Nintendo). BDX erhält nur den Hinweis. Ohne Gesamtschulden: 45 → 34.

**Offen:** 34 Titel; weitere Belege für Schuldenfreiheit zu prüfen (u. a. Kyowa Kirin, Chugai, Trend Micro, Disco, Lasertec, Tokyo Electron, ISRG, ANET, MNST, Belimo, Huber+Suhner), je Firma etwa 10 Minuten. Liste je Geschäftsjahr neu prüfen (Ablauf 31.07.2027).

**Tests:** `test_schulden.py` (im Workflow `fundamentals-daily`), App `tests/schulden-ersatz.test.mjs`.

## EPS-Plausibilität (`eps_pruefung.py`, `eps_plausibel_v1`, seit 06.12.2026)

**Befund (06.12.2026):** Von 1.663 Jahresabschlüssen mit EPS weichen 13 um mehr als Faktor 2 von Jahresgewinn ÷ verwässerter Aktienzahl ab. Ursachen getrennt:
- **falscher Anbieterwert:** Airbnb (1,03 statt rund 4,03 $), Yamaha Motor (160,58 statt 16,58 ¥), Takeda-ADR (positiv bei Jahresverlust);
- **erklärbar, vom 10-K belegt:** Vorzugsdividenden (HPE, Invesco), Minderheitsanteile (Live Nation, TKO), Aktienzahl im 10-K ohne Mio.-Skalierung gemeldet (McDonald's: 716,4 Aktien);
- **EPS amtlich belegt, Gewinn aus anderem Jahr:** Sompo (EDINET 701,03 ¥), eigener PR;
- **unklar ohne Zweitquelle:** Porsche SE (Aktienzahl nur einer Gattung), Sparebanken Norge (Fusion), Syensqo.

**Regel (Entscheidung des Nutzers „Prüfregel + Zweitquelle“):**

| Fall | Ergebnis |
|---|---|
| EPS ÷ (Gewinn ÷ Aktien) zwischen 0,5 und 2 | gilt (`plausibel`) |
| außerhalb, aber SEC-10-K, EDINET oder freigegebene ROIC-Zeile nennen denselben Wert (±1 %) für dasselbe Geschäftsjahr | gilt (`bestaetigt`, mit Quelle) |
| außerhalb ohne Bestätigung | EPS offen, verworfener Wert und Grund bleiben sichtbar (`offen`) |
| Gewinn oder Aktienzahl fehlen | keine Prüfung möglich (`nicht_pruefbar`) |

SEC gilt als Bestätigung, wenn der Abschluss selbst aus SEC companyfacts stammt (EPS dort Pflichtfeld) oder der Abgleich der SEC-Jahre je Aktie den Stichtag enthält (`abgleich.je_jahr`, neu) bzw. alle Yahoo-Jahre ≤ 1 % abgeglichen hat. EDINET ohne Gewinnabgleich (geprüft wird nur das EPS). Die App rechnet den Faktor beim Lesen selbst nach.

**Verzerrung:** Die Regel entfernt nur Werte und setzt keine ein, sie kann keinen Titel besser aussehen lassen. Sie kann richtige Werte offen lassen (Porsche SE, zwei Gattungen); das ist der Preis für „offen statt falsch“.

**Probelauf auf einer Kopie von main:** 1.309 Universumsdateien: 1.293 plausibel, 6 bestätigt (5 × SEC, 1 × EDINET), 5 offen (ABNB, TSE:7272, SYENS, SBNOR, PAH3), 5 nicht prüfbar.

**Tests:** `test_eps_pruefung.py` (Workflow `fundamentals-daily`), App `tests/eps-pruefung.test.mjs`.
## Jahresgewinn aus EDINET (`gewinn_edinet_v1`, seit 06.12.2026)

**Befund (06.12.2026):** 214 japanische Titel haben einen EDINET-Bericht zum selben Stichtag. Bei 6 weicht der Yahoo-Jahresgewinn um mehr als 2 % ab:

| Titel | Yahoo | EDINET | Ursache |
|---|---|---|---|
| Mitsubishi Heavy (7011) | 245,4 Mrd. ¥ | 332,1 Mrd. ¥ | Yahoo-Wert ist der Vorjahresgewinn |
| JPX (8697) | 61,1 Mrd. ¥ | 79,1 Mrd. ¥ | Yahoo-Wert ist der Vorjahresgewinn |
| Sompo (8630) | 243,1 Mrd. ¥ | 640,1 Mrd. ¥ | Vorjahresgewinn (berichtigt 22.12.2026, vorher „andere Abgrenzung“; siehe `BEWERTUNG_RECHENWEG.md`, P47) |
| Chugai (4519) | fehlt | 434,0 Mrd. ¥ | kein Yahoo-Wert |
| Daiichi Sankyo (4568) | 259,9 Mrd. ¥ | 279,7 Mrd. ¥ | auch EPS abweichend, bleibt unverändert |
| Hoya (7741) | 253,1 Mrd. ¥ | fehlt | bleibt unverändert |

Das EPS ist in allen ersetzten Fällen in beiden Quellen gleich. Eigenkapital und EPS sind also aktuell, nur der Gewinn stammt aus einem anderen Jahr oder fehlt.

**Regel (Entscheidung des Nutzers „Gewinn aus EDINET, gekennzeichnet“):** Der EDINET-Gewinn gilt nur, wenn alle Bedingungen erfüllt sind:
- gleiche Notierung und ISIN;
- gleicher Stichtag;
- EPS ±1 % gleich EDINET;
- EDINET-Gewinn ÷ Aktienzahl ±5 % gleich dem EPS.

Die Herkunft nennt Bericht (`docID`), Prüfsumme, den ersetzten Wert und den Grund. Die App prüft beim Lesen erneut.

**Grenze:** Ist der Yahoo-Gewinn aus dem Vorjahr, können auch andere Felder der Yahoo-Gewinnrechnung (Umsatz, EBIT) aus dem Vorjahr stammen. Das lässt sich mit der EDINET-Übersicht nicht prüfen, sie enthält keinen Umsatz. Der Hinweis nennt den Vorjahresbefund.

**Probelauf auf einer Kopie von main:** 4 Titel ersetzt (Chugai, Mitsubishi Heavy, Sompo, JPX).

**Tests:** `test_gewinn_edinet.py` (Workflow `fundamentals-daily`), App `tests/gewinn-edinet.test.mjs`.

## Gehaltenen Yahoo-Abschluss bestätigen (`yahoo_abschluss_bestaetigt_v1`, seit 17.12.2026)

Seit Anfang Dezember liefert Yahoo die Zeilen „Total Revenue“ und „Diluted EPS“ nicht mehr. Der Fehler liegt beim Anbieter (yfinance #3095, #3083). Der gehaltene Block gilt dann weitere 7 Tage, wenn alle Bedingungen erfüllt sind:
- der heutige Abruf zeigt denselben Stichtag;
- es gibt kein neueres Geschäftsjahr;
- Jahresüberschuss und operativer Cashflow stimmen auf 0,5 % überein.

Es entstehen keine neuen Werte, `annual_retrieved_at` bleibt unverändert. Regeln, Messung und Probelauf (+1.063 Titel) stehen in [YAHOO_ABSCHLUSS.md](YAHOO_ABSCHLUSS.md).

## Nordea: Länderlinie in Helsinki (23.12.2026, P54 Paket 4)

Eigener Fehler: `yahoo_symbol` wandelte nur einbuchstabige Gattungen um (`VOLV_B` zu `VOLV-B.ST`). Aus `HEL:NDA_FI` wurde `NDA_FI.HE`, das Yahoo nicht kennt. Der Export schlug 16-mal in Folge fehl; die Notierung war als einzige von 1.653 ohne Datei. Jetzt gilt für Helsinki auch die Länderlinie `FI` (`NDA-FI.HE`), ebenso in `adr_home_quotes.py`. Andere zweibuchstabige Endungen bleiben unverändert, weil sie nicht geprüft sind. Die geänderte Zuordnung hebt die Wartezeit nach Fehlschlägen auf, der nächste Lauf von `fundamentals-daily` versucht es sofort. ISIN und Währung prüft der Export danach wie bei jedem Titel.

## Aktienbasis für den behaltenen Abschluss (P57, 23.12.2026)

Die Aktienbasis (`share_basis`, Regel `rule_ordinary_share_isin_v1`) entstand nur beim Yahoo-Abruf. Liefert Yahoo keinen Abschluss, fehlt dort die Berichtswährung; der gespeicherte Abschluss kommt erst danach dazu. Dadurch fehlte die Basis bei 74 Titeln, und die App wandte deren Abschluss nicht an. `basis_nachtragen()` prüft nach `preserve_annual()` mit derselben Regel erneut. Vorhandene Basen bleiben unverändert, ADRs und Sonderklassen bleiben ausgeschlossen. Wirkung: `BEWERTUNG_RECHENWEG.md`, Abschnitt P57.

## EZB-Kurs je Geschäftsjahr (`ezb_jahreskurs_v1`, 01.01.2027, P127, Entscheidung des Nutzers)

**Befund:** 82 Titel bilanzieren in einer anderen Währung, als die Aktie handelt (Novartis USD/CHF, Maersk USD/DKK). KGV, KBV und Graham-Zahl je Geschäftsjahr waren dort leer.

| Regel | Wert | Begründung |
| --- | --- | --- |
| Quelle | `eurofxref-hist.zip` der EZB, SHA-256 der CSV | amtlicher Referenzkurs mit voller Historie |
| Kurstag | Tag des Aktienkurses am Geschäftsjahresende, sonst der letzte davor, höchstens 7 Tage | überbrückt Feiertage |
| Speicher | `daten/fundamentals/ezb_jahreskurse.json`, Abruf nur bei neuem Kurstag | Kurse ändern sich nachträglich nicht |
| Aktienbasis | nur belegtes `share_basis` | ADR ohne Verhältnis bleiben offen |
| ADR ungleich 1:1 | EPS × Aktien ÷ Gewinn entscheidet je Jahr, ob das EPS je Aktie oder je ADR gemeldet ist (Faktor 1,6) | Yahoo mischt beides; passt beides oder nichts, bleibt das KGV offen |

Die Pipeline hängt am Laufende nur `umrechnung` an das Jahr. Kein Wert wird umgerechnet gespeichert. Die App prüft Methode, Quelle, Prüfsumme, Währungen und Tag und rechnet den Kurs aus den beiden EUR-Kursen neu (`kennzahlen-je-aktie.ts`).

**Messung (Daten vom 01.01.2027, App-Code):** 78 Titel, KGV 278 und KBV 304 Jahre gefüllt. Titel mit KGV-Lücke 190 → 122, mit KBV-Lücke 134 → 59 (letzte vier Geschäftsjahre).
Gegenprobe ROIC: KBV 301 Jahre, 93,7 % auf 1 %, 97,7 % auf 10 % genau; KGV 276 Jahre, 91,3 % auf 5 %, 96,7 % auf 10 % genau. Größere Abweichungen: Hochschild 2022, IAG 2022, Vallourec, Rockwool, Manulife, Rosebank 2025.

**Grenzen:**
- Offen bleiben Bank of Georgia und TBC (Lari, kein EZB-Kurs), PDD (Verhältnis nicht belegt) und Fiserv (Währung fehlt).
- Der Gewinn eines Jahres entsteht über das ganze Jahr, umgerechnet wird zum Stichtag. Bei starken Währungsschwankungen weicht das KGV von einer Rechnung mit Jahresdurchschnittskurs ab; das KBV betrifft das nicht.
- Forward-KGV bleibt bei fremder Währung offen. Nur Anzeige: Fair Value, Note und Urteil nutzen die Werte nicht.
- Keine Richtung zugunsten bestimmter Firmen: Die Regel gilt für alle Titel gleich und ersetzt keinen vorhandenen Wert.
- 245 weitere Dateien von Zweitnotierungen außerhalb des Universums bekommen den Kurs ebenfalls.

## Fehlender Gewinn je Aktie einzelner Jahre (`eps_edinet_jahr_v1`, `eps_sec_fehlend_v1`, 01.01.2027, P109)

**Befund, eigener Fehler:** Yahoo nennt in der Jahresreihe einzelne Jahre ohne EPS. Bei 16 japanischen Titeln stand der Wert schon in `cf_edinet_je_aktie.json` (Fünfjahresübersicht), genutzt wurde er nur für Jahre vor der Yahoo-Reihe. Bei Clorox und ResMed (GJ 2025) fehlt das Jahr ebenso, die SEC-Daten werden bei jedem Lauf geladen.

| Bedingung | Japan (EDINET) | USA (SEC) |
| --- | --- | --- |
| Identität | Notierung, ISIN, JPY | CIK, USD |
| Abgleich der Reihe mit Yahoo | mindestens ein Jahr | wie bisher |
| Jahresgewinn | auf 1 % gleich | – |
| EPS × Aktienzahl ÷ Gewinn | 0,9 bis 1,1 | 0,9 bis 1,1 |
| Aktienbasis | kein Split nach dem Stichtag | Splits umgerechnet; keine Abspaltung |
| Ablage | `feld_quellen.eps_diluted` mit docID, Prüfsumme, `eps_art` | `sec.abgleich.fehlend` |

Nennt der Bericht kein verwässertes EPS, gilt das unverwässerte, gekennzeichnet (1812, 4043, 6971, 7201). Ein vorhandener Wert wird nie ersetzt. Der Ersatz wird bei jedem Lauf neu belegt und fällt sonst weg. Die App prüft dieselben Bedingungen erneut.

**Messung (Daten vom 01.01.2027):** 16 Titel, je ein Jahr. „Gewinn je Aktie fehlt“ 70 → 54 Titel, KGV ebenso. Gegenprobe an 730 japanischen Jahren mit Yahoo-EPS: 97,4 % auf 2 %, 97,8 % auf 5 % genau. Die größten Abweichungen sind Splits (2801, 4901, 3382, 2802) und Jahre, in denen Yahoo selbst nicht zum Gewinn passt (4502, 6302). Die SEC-Regel ist lokal nicht messbar und wird nach dem nächsten Lauf geprüft.

**Zweiter eigener Fehler, behoben:** Ab dem zweiten Lauf galt das EPS aus dem Geschäftsbericht (OHB, Genmab) als „früherer Yahoo-Abruf“ und hätte den Ablauf der Prüfung überlebt. Ersatzwerte sind jetzt keine Kandidaten für das Halten mehr; die falsche Kennzeichnung wird bei gleichem Wert berichtigt.

**Grenzen:**
- Offen wegen Split nach dem Stichtag: 6305 und 9104 (29.12.2026, je vier Jahre) und 3697 (GJ 2022). Offen aus anderen Gründen: 6976 verfehlt die Aktienzahl (0,86), 4519 hat keinen Yahoo-Gewinn, 7741 keinen Gewinn im Bericht, 3401 und 543A kein EDINET-Jahr.
- Europäische Titel haben keine zweite maschinenlesbare Quelle und bleiben offen.
- Verzerrung: Die Regel gilt für Gewinn- und Verlustjahre gleich (Nissan −187,08 Yen). Nur Anzeige, kein Einfluss auf Fair Value, Note und Urteil.
