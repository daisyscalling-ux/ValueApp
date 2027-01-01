# Vorwärtstest des Risikoscores (risiko_vorwaerts_v1)

Stand 21.12.2026, P22. Keine Änderung am Score, an Gewichten oder Schwellen.

## Anlass und Entscheidung

Alle Schwellen und Gewichte des Risikoscores (Konstrukt 0.16, seit 23.12.2026 0.18, fünf Blöcke) sind vorläufig. Historisch geprüft ist bisher nur der Kursblock (30 %), siehe `VALIDATION.md` und `sec_pilot/PRICE-BLOCK-STUDY.md`. In der späteren Periode der täglichen Prüfung (`cf_risk_validation.json`, 1.258 Firmen) ist er kaum besser als die einfache Jahresvolatilität:

| Horizont | Rangkorrelation Kursscore | Rangkorrelation Volatilität |
|---|---:|---:|
| 1 Monat | 0,220 | 0,229 |
| 3 Monate | 0,204 | 0,197 |
| 6 Monate | 0,192 | 0,172 |

Für Finanz-, Bewertungs- und Wettbewerbsblock fehlen Daten mit nachgewiesenem Veröffentlichungsdatum. Der volle Score entstand bisher nur im Browser (`src/risk_view.ts`) und wurde nirgends gespeichert. `risk_observations` archiviert seit 05.11. nur Prüfsummen der Eingaben. Die Fundamentaldaten je Titel sichert der Lauf nur als Artefakt für 30 Tage. Eine Rekonstruktion ab dem 05.11. ist deshalb nicht möglich.

Entscheidungen des Nutzers (21.12.2026):
- Vorwärtstest des Gesamtmodells statt eines Rückblicks mit SEC-Daten.
- Zielgröße: Rückgang von mindestens 20 % ab Einstieg innerhalb von 63 Handelstagen. 21 und 126 Handelstage werden mitgeschrieben. Die Definition ist dieselbe wie in der bestehenden Kursprüfung.
- Gewichte nur prüfen, nicht schätzen.
- Kein Rückblick aus den Artefakten der letzten 30 Tage.

## Ablauf

1. `precompute-3tage` setzt `RISIKO_VORWAERTS=1`. `ts_bewertung.anwenden` gibt im **zweiten** Bewertungsdurchgang `RISK_FORWARD_DATA=<value_radar/daten>` an `scanner-evaluate.mjs` weiter. Im zweiten Durchgang liegen die Peer-Zeilen in dem Stand vor, den die App liest.
2. `scanner-evaluate.ts` rechnet je Titel `evaluateStock` wie `scannerFields` und danach `riskForward` (`risk-forward.ts`). Die Bewertungsfelder bleiben unberührt. Das Ergebnis steht unter `risiko_vorwaerts` und wird nicht in die Universumszeile übernommen.
3. `riskForward` stellt die Eingaben so zusammen wie `risk_view.ts` in der App und ruft unverändert `riskConstruct` auf:

| Eingabe | App (`risk_view.ts`) | Vorwärtstest |
|---|---|---|
| Kurshistorie | `/api/risk-history` → `selectPreparedRisk(cf_risk.json)`, sonst live bei ROIC | `selectPreparedRisk`, sonst offen |
| Marktvergleich | `marketCountry`, `/api/risk-benchmark` → `marketProxy` | gleich, ohne Live-Abruf |
| Peer-Historien | erste 5 Peers, je `/api/risk-history` | gleich, nur Peers mit Börsenkürzel |
| Branchenprüfung | `/api/risk-coverage`: Manifest, Teil mit SHA-256, `selectCoverage` | gleich, aus `daten/risk_app` |
| Bewertung, Fund | `evaluateStock` mit der Scannerzeile („ein Stand für alle“) | `evaluateStock` des Scanners |
| Referenz, Peers | `/api/peers` (`selectPeers`, Sektor und Branche klein) | `selectPeers` des Laufs, `referenceRow` |
| Führung und Recht | `frAuszug`, `checkFuehrungRecht` | gleich, aus `cf_fuehrung_recht.json` |

4. `risiko_vorwaerts.py` prüft jede Zeile erneut:
   - Notierung im Format `BÖRSE:KÜRZEL`, gleiche Notierung im Ergebnis, Methode.
   - Score und Befüllung zwischen 0 und 100, alle fünf Blöcke vorhanden.
   - Doppelte Notierungen werden beide verworfen, nicht eine ausgewählt.

   Jede Zeile trägt `inputIdentity` (Notierung, ISIN, Währung, Wertpapierart, Aktiengattung), den Kurs zum Stand, Score, Basis und Zuschlag, Befüllung, je Block Score und Befüllung, Volatilität, die Herkunft (Abruf der Kurshistorie, Marktreihe, Zahl der Peer-Historien, Stand der Branchenprüfung) und offene Gründe.
5. Je UTC-Tag entsteht eine Datei `daten/risiko_vorwaerts/<JJJJ-MM-TT>.json.gz` mit `kalibriert: false` und `scoreContribution: 0`. Der erste Stand eines Tages bleibt. `publish_cf.py` fügt neue Tage hinzu und ersetzt oder löscht nie vorhandene. Größe etwa 72 KB je Tag, rund 26 MB im Jahr.

## Probelauf (21.12.2026)

Grundlage:
- Bewertungseingaben aus Lauf 50621426085.
- Risikodaten von main vom 21.12. (cf_risk 20.12. 22:32, risk_app 21.12. 04:24).
- Zwei Builds (main und dieser Stand) mit fester Uhrzeit 21.12. 10:00 UTC (`probe_node`).

**Bewertung:** 0 von 1.342 Titeln weichen ab. Ohne feste Uhrzeit weicht main schon gegen sich selbst bei 107 Titeln ab, weil die Gewinnprognose taggenau gemischt wird. Diese Abweichungen kommen nicht aus der Änderung.

**Stand:** 1.339 Titel, alle mit Score. 3 sind abgelehnt, weil die Universumszeile keine Notierung trägt: CBOE, OCTV-SDB.ST, 5201.T. Die Befüllung liegt im Median bei 85 % (Quartile 85 / 85 / 90). Der Score liegt bei den Quartilen 27 / 34 / 43.

| Block | Titel mit Wert | Median |
|---|---:|---:|
| Kursrisiko | 1.327 | 49 |
| Finanzielle Verwundbarkeit | 1.214 | 16 |
| Umfeldstress | 1.339 | 21 |
| Bewertungsrisiko | 1.307 | 28 |
| Wettbewerbsanfälligkeit | 1.110 | 4 |

- **Profile:** 1.124 Unternehmen, 87 Banken, 74 Spezialfinanzierer, 54 Versicherer.
- **Kurshistorie nicht vorbereitet:** 11 Titel. Die App lädt sie live nach, hier bleibt der Kursblock offen: LSE:ROSE, MIL:REC, NASDAQ:ANT, NASDAQ:HONA, NASDAQ:SPCX, NYSE:FDXF, NYSE:HLT, NYSE:VMRK, NYSE:VYLR, TSE:543A, XETR:1COV.
- **Marktvergleich:** bei allen vorhanden.
- **Peer-Historien:** 5 bei 1.162 Titeln, 4 bei 130, 3 bei 41, 2 bei 6.
- **Beispiel Micron:** Score 40, Befüllung 90 %. Kursrisiko 96, Finanzen 0, Umfeld 21, Bewertung 26, Wettbewerb 0.

Laufzeit beider Durchgänge mit Risikoscore: 46 s für 1.342 Titel (lokal, nicht gegen main gemessen).

## Neustart der Messreihe (23.12.2026, P54)

**Eigener Fehler.** Im Scannerweg fehlten die Umsatz- und die Bruttomargenreihe, obwohl die ROIC-Blöcke vorliegen. Beide entstanden nur in `bundleLight`, das der Vorwärtstest nicht aufruft. Der Test verglich nur mit einem direkten Aufruf von `riskConstruct` auf demselben Fund und bemerkte das deshalb nicht. Seit Konstrukt 0.18 bildet `historyFromRoicRaw` beide Reihen für App und Scanner.

| Probelauf (1.340 Titel mit Score, feste Uhrzeit) | vorher | nachher |
|---|---:|---:|
| Wettbewerbsblock voll gefüllt | 0 | 1.088 |
| Wettbewerbsblock leer | 230 | 17 |
| Befüllung, Median | 85 % | 100 % |
| Risikoscore, Quartile | 26 / 34 / 42 | 25 / 32 / 40 |
| Micron / JPMorgan / Allianz | 40 / 34 / 22 | 36 / 32 / 21 |

Die Zahlen enthalten auch die Szenariokorrektur aus Konstrukt 0.18 (`RISIKOSCORE.md` der App).

Die Messreihe beginnt mit dem ersten Stand, dessen Zeilen alle Konstrukt 0.18 oder neuer tragen (`AB_KONSTRUKT`, `auswertbar`). Die Stände vom 21. bis 23.12.2026 bleiben unverändert gespeichert, zählen aber nicht. Die Fenster verschieben sich dadurch um wenige Handelstage. Die Tabellen im Abschnitt „Probelauf (21.12.2026)“ zeigen den alten Stand.

Konstrukt 0.19 (23.12.2026) ändert den Score bei 3 Titeln um höchstens 4 Punkte (Bruttomargen-Trend offen bei Marge über 100 %). Die Messreihe läuft weiter.

Konstrukt 0.20 (25.12.2026, P74) behandelt Einmalposten im EBITDA (`ebitda_risiko_v1`). Der Score ändert sich bei 63 von 1.340 Titeln, bei 16 davon um 5 Punkte oder mehr (größte Änderung: Hasbro 58 auf 40). Die Messreihe läuft weiter; jede Zeile führt ihre Konstruktversion, sodass die Auswertung den Wechsel ausweisen kann.

## Ausgeschlossener Stand vom 24.12.2026 (P22)

Entscheidung des Nutzers vom 24.12.2026: Der Stand vom 24.12. zählt nicht für die Auswertung.

- **Grund:** Der Marktvergleich war bei allen 1.340 Titeln nicht vorbereitet. Im Block Umfeldstress fehlten damit 10 von 15 Punkten (1.334 Titel mit 5 Punkten, 6 mit 0). Gegenüber dem 23.12. wich der Score bei 199 von 1.338 Titeln um mindestens 5 Punkte ab, höchstens um 42. Ein Teil davon kommt aus dem Wechsel von Konstrukt 0.16 auf 0.19 und ist nicht getrennt gemessen.
- **Umsetzung:** `AUSGESCHLOSSEN` in `risiko_vorwaerts.py` mit Grund, Entscheidungsdatum und SHA-256 der Datei. `auswertbar` gibt für diesen Tag `False` und den Grund zurück. Die Datei bleibt unverändert gespeichert.
- **Folge:** Die Messreihe beginnt frühestens mit dem Stand vom 25.12.2026.
- **Verzerrung:** Wer Stände ausschließt, nachdem das Ergebnis bekannt ist, kann sich die Auswertung schönrechnen. Der Ausschluss fiel deshalb am Tag des Stands, vor jeder Auswertung, und trifft alle Titel gleich. Weitere Ausschlüsse nur unter denselben Bedingungen.
- **Grenze:** Es gibt keine automatische Regel. Fällt der Marktvergleich wieder aus, zählt der Stand, bis er einzeln ausgeschlossen wird.

## Auswertung (folgt, eigener PR)

Sobald Fenster reif sind (21 Handelstage etwa ab Ende Januar 2027, 63 Handelstage etwa ab Ende März 2027):
- Einstieg zum Schlusskurs der nächsten Sitzung nach dem Stand, Ausgang aus den täglichen Kurshistorien.
- Je Block und für den Gesamtscore: Rangkorrelation mit dem späteren größten Rückgang und Ereignisquote je Scoregruppe, immer gegen die einfache Volatilität.
- Gewichte werden nicht geschätzt. Eine Änderung braucht eine vorab festgelegte Regel und die Entscheidung des Nutzers.

## Grenzen

- **Nur zeitnah, nicht zeitgleich mit der App.** Die App lädt fehlende Historien live und rechnet zur Uhrzeit des Aufrufs. Der Stand rechnet um etwa 21:30 UTC mit den vorbereiteten Daten.
- **Gleichlauf mit der App ist nicht live geprüft.** Der Test prüft die Zuordnung der Eingaben gegen einen direkten Aufruf von `riskConstruct`, nicht gegen die laufende App. Nach dem ersten Lauf deshalb drei Titel in der App vergleichen: MU, JPM, ALV.DE.
- **Ein Marktumfeld, überlappende Fenster.** Tägliche Stände über dieselben Firmen sind nicht unabhängig. Wenige Monate ergeben keine Kalibrierung und keine Signifikanz.
- **Keine Verlustwahrscheinlichkeit, kein Kaufsignal.**

## Verzerrungen

- **Survivorship:** Titel, die nach einem Stand aus dem Universum fallen (Übernahme, Delisting, Insolvenz), bleiben im Stand. Die Auswertung muss sie im Nenner halten und ihren Ausgang als offen ausweisen. Das Wegfiltern würde gerade die Verlustfälle entfernen (siehe `sec_pilot/LOSS-CASES.md`).
- **Befüllung:** Titel mit wenig Daten (Wettbewerbsblock bei 229 Titeln offen) können zu gut aussehen, weil der Teilscore nur befüllte Kennzahlen gewichtet. Die Auswertung trennt deshalb nach Befüllung.
- **Fehlende Kurshistorie:** Bei den 11 Titeln ohne vorbereitete Kurshistorie fehlt der stärkste Block. Sie werden in der Auswertung getrennt ausgewiesen.

## Dateien und Tests

- `risk-forward.ts`, `scanner-evaluate.ts`, `risiko_vorwaerts.py`, `ts_bewertung.py` (`rechnen` mit `umgebung`, `zwei_durchgaenge` mit `umgebung_zweit`, `_vorwaerts_schreiben`), `publish_cf.py`.
- App-Kopien neu: `worker/risk-coverage.ts` und `worker/risk-precompute.ts` (`app-copies.json`).
- Tests (Workflow `precompute-3tage`):
  - `test-risk-forward.ts`: Gleichlauf mit `riskConstruct`, Frische 36 h, Notierung, Prüfsumme und Stand der Branchenprüfung, Land, Peers ohne Kürzel, Führung und Recht.
  - `test_risiko_vorwaerts.py`: 13 Tests, darunter 15 Ablehnungsfälle für Zeilen und der Ausschluss einzelner Tage.
  - `test_ts_bewertung.py`: 4 neue Tests (nur zweiter Durchgang, kein Feld in der Universumszeile, Fehler stört den Lauf nicht, Umgebung an node).
  - `test_publish_cf.py`: 2 neue Tests (nur hinzufügen, leerer Ordner).

Konstrukt 0.21 (30.12.2026, P107) rechnet den FCFF mit den Investitionen aus Yahoo, wenn ROIC sie nicht oder falsch abzieht (`fcff_abgleich_v1`). Der Score steigt bei 26 von 1.340 Titeln, bei 3 davon um 5 Punkte oder mehr (AEP 25 auf 35).

Konstrukt 0.22 (30.12.2026, P108) rechnet 11 Makler, Rating- und Datenfirmen wie Unternehmen und gibt 58 Immobilienwerten eine eigene Skala für Nettoschulden/EBITDA (`finanz_klasse_v1`). Der Score steigt bei 40 Titeln und sinkt bei 23, bei 27 davon um mindestens 5 Punkte.

Konstrukt 0.23 (01.01.2027, P109) rechnet den Cashflow-Puffer mit den Investitionen aus dem Geschäftsbericht, wenn beide Anbieter einen Teil auslassen (`capex_bericht_v1`). Betrifft nur NextEra: Im Probelauf 52 → 45, weil dort der Cashflow-Puffer wegen veralteter Branchenprüfung nicht zählt. Mit frischer Prüfung ergeben die Blockwerte 48 → 50.
