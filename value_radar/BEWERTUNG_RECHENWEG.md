# Ein Rechenweg für Scanner und Einzelanalyse

Stand 13.11.2026. Teil des Vorhabens „Bewertung mit den Daten des Risikoscores“ (`BEWERTUNG_RISIKODATEN.md`). Entscheidung des Nutzers vom 12.11.2026: Die App-Fassung in TypeScript wird der einzige Rechenweg. Am 13.11.2026 hat er entschieden, zuerst die Methode zu vereinheitlichen und danach die Daten.

## Was sich ändert

Der Cloudflare-Export (`export_cf.py`, Workflow precompute-3tage) holt die Daten wie bisher (`providers.get_fundamentals`). Die Bewertungsfelder in `cf_universum.json` kommen jetzt aber aus `scannerFields` → `evaluateStock`, also demselben Code wie die Einzelanalyse.

| Teil | Datei |
|---|---|
| App-Code, identische Kopie aus valueapp-cf | `risk_precompute/src/lib/`: `evaluation.ts`, `valuation.ts`, `scoring.ts`, `lifecycle.ts`, `scores.ts`, `scores_plus.ts`, `currency.ts`, `valuation-data.ts`, `scanner-evaluation.ts` |
| Node-Einstieg | `risk_precompute/scanner-evaluate.ts`, gebaut mit esbuild im Workflow |
| Übergabe und Rückschreiben | `ts_bewertung.py`; `precompute.score_ticker(..., mit_eingabe=True)` hängt die Eingangsdaten an (`_ts_input`, wird wieder entfernt) |

Ersetzte Felder: `composite`, `fair_value`, `upside`, `entry`, `quantum`, `kauf_urteil`, `momentum`, `quality`, `value`, `growth`, `catalyst`, `value_trap`, `vt_warnung`. Neue Felder: `scanner_method`, `playbook`, `lifecycle_phase`, `target_12m`, `fv_confidence`, `fv_reliable`, `valuation_issues`, `health`.

`value` war vorher immer leer: Python las die Kategorie „value“, sie heißt aber „valuation“. Jetzt steht dort der Bewertungsteilscore.

## Übernommene Python-Regeln (jetzt auch in der Einzelanalyse)

| Regel | Vorher | Jetzt |
|---|---|---|
| Analysten-Skepsis | nur Python: Quantum −4, wenn Konsensziel mehr als 20 % unter dem eigenen Fair Value liegt und der Upside über 25 % | in `evaluateStock`, für beide Wege |
| Fallende Kursziele | nur Python (eigene Historie) | Quantum −6, wenn die Pipeline `_analyst_trend` mitliefert; die Einzelanalyse hat diese Historie nicht |
| Angezeigter Upside | Python: bei gedeckeltem Fair Value das geprüfte Analystenziel | `displayUpside`, gleiche Regel |
| Kauf-Urteil | Python, mit Datenqualitätsstufe aus `valuation.datenqualitaet` | `kaufUrteil`: gleiche Schwellen (Upside ≥ 10, Qualität ≥ 55, Composite ≥ 55, keine Value-Trap); „belastbar“ heißt jetzt kein Rückfallwert, und Datenprüfung der App nicht gesperrt; gesperrt → „Daten prüfen“ mit Gründen in `valuation_issues` |

## Kennzeichnung und Ausfall

- Jede neu gerechnete Zeile trägt `scanner_method: ts-evaluate-v1`.
- Fällt der Node-Aufruf aus, bleiben die Python-Werte stehen und werden als `python-v1` gekennzeichnet.
- Zeilen aus früheren Läufen tragen kein Kennzeichen. Der Scanner zeigt an, wie viele Titel noch aus der früheren Rechnung stammen.

## Messung

Grundlage: 1.190 Titel mit identischen Eingängen aus `daten/fundamentals`, Abschluss- und Kurswährung gleich. Verglichen werden die bisherigen Scanner-Werte (Python, main) mit dem neuen Weg.

| Größe | Median | P90 |
|---|---:|---:|
| Composite | 2,3 Punkte | 4,8 |
| Fair Value | 2,4 % | 30,3 % |
| Upside | 2,0 Pp | 27,4 Pp |
| Quantum | 3,0 Punkte | 9,1 |

Kauf-Urteile 65 → 60, „beobachten“ 166 → 134, „meiden“ 959 → 996. Für alte Urteile ist das eine Näherung ohne Datenqualitätsstufe.

Die Phase ist bei 453 Titeln „unknown“, weil die Pipeline-Daten keine Phasenhistorie enthalten. Die Einzelanalyse hat sie aus dem ROIC-Bundle.

## Grenzen

- **Daten:** Die Datenquellen bleiben verschieden (Pipeline: `providers.py`; App: ROIC-Bundle über `/api/bundle`). Prüfungen der App, die die Rohantworten brauchen (Ersatzabschluss, Periodenabgleich, Währung), greifen im Scanner nur teilweise. Die Datenangleichung ist Schritt 2 und eine eigene Entscheidung (Abrufkosten).
- **Python-Teile außerhalb des Scanners:** Streamlit, E-Mail, Screener, Radar und Backtests rechnen weiter mit der Python-Fassung.
- **Kopien:** Die Kopien unter `risk_precompute/src/lib` müssen identisch mit valueapp-cf bleiben (Arbeitsstandard).

## Diagnose gesperrter Bewertungen (13.11.2026)

Sperrt die Datenprüfung der App eine Zeile („Daten prüfen“), schreibt der Export die Rohwerte und ihre Herkunft unter `valuation_check_inputs` mit: Kurs, Währung, Aktienzahl, Börsenwert, Enterprise Value, 52-Wochen-Band, EPS, Quelle, ROIC-Felder, Umrechnungsfaktor, Pence-Normalisierung. Diese Werte fließen in keine Rechnung.

Anlass: Am 13.11.2026 passte bei 52 Titeln der Börsenwert nicht zu Kurs × Aktienzahl (Faktor > 2). Das Universum enthielt die Aktienzahl nicht, die Ursache war ohne neuen Abruf nicht bestimmbar.

## Peers im Composite und im EV/EBITDA-Multiple (13.11.2026)

Erste Risikodaten in der Bewertung. Peers sind dieselbe Auswahl wie im Peer-Vergleich und im Risikoscore (`selectPeers`, bis zu 8 Titel aus `cf_universum.json`). Im Scanner wählt der App-Code sie aus dem kompletten Exportuniversum, frischen und übernommenen Zeilen.

| Regel | Wert | Begründung |
|---|---|---|
| Composite-Kennzahl gegen Peers | Perzentil, wenn mindestens 5 Peers einen gültigen Wert haben (`PEER_PERCENTILE_MIN`), sonst die bisherige feste Skala | Entscheidung des Nutzers. Bei 5 Werten verschiebt ein Peer das Perzentil höchstens um 20 Punkte. |
| Peer-Kennzahlen | EV/EBITDA, KBV, Forward-KGV, Eigenkapitalrendite, Bruttomarge, Umsatzwachstum, Nettoschulden/EBITDA | Diese Felder enthält die Universumszeile (Prozentfelder werden zu Anteilen). Die übrigen 6 Kennzahlen bleiben auf der Skala. |
| Negative Multiples von Peers | zählen nicht | Ein negatives KGV, KBV oder EV/EBITDA ist nicht vergleichbar. |
| EV/EBITDA-Ausgangsmultiple | Mittel aus Peer-Median und Sektortabelle bei mindestens 5 gültigen Peer-Multiples (0–60x), sonst nur Tabelle (`EV_EBITDA_PEER_SHARE = 0,5`) | Entscheidung des Nutzers. Der Peer-Median lag im Median 36 % über der Tabelle (15,5x gegen 12x; Rohstoffe +68 %, Energie +61 %). Das Mittel dämpft, dass ein teurer Markt sich selbst als fair bestätigt. Vorher genügte ein einziger Peer; Peers wurden aber nie übergeben. |
| Szenarien und Bewertungsrisiko | dieselben Peers (`_peer_funds`) | Sonst passt Base nicht zum Fair Value. |

**Kennzeichnung:**
- Scanner-Felder `peer_count`, `composite_peer_metrics` und `ev_ebitda_anchor`.
- Die Einzelanalyse zeigt an der Composite-Kachel, wie viele Kennzahlen gegen wie viele Peers bewertet wurden.
- Beim Fair Value nennt sie den EV/EBITDA-Anker samt Peer-Median und Tabellenwert.

**Messung:** 1.157 Titel mit identischen Eingängen und echtem Universum, ohne gegen mit Peers.
- Mindestens 5 Peers: 1.055 Titel.
- Mindestens eine Kennzahl gegen Peers: 1.053; alle sechs möglichen: 760.
- EV/EBITDA mit Peer-Anteil: 943.

| Größe | Median | P90 | Mittel |
|---|---:|---:|---:|
| Composite | 2 Pkt. | 5 | +0,6 |
| Fair Value | 0,6 % | 10,7 % | +3,2 % |
| Quantum | 1,0 Pkt. | 4,1 | +0,9 |

Kauf-Urteile 58 → 56, „beobachten“ 130 → 156, „meiden“ 969 → 945.

**Verzerrung:**
- Perzentile bewerten relativ zur Peergruppe. In einer teuren Branche wirkt ein Titel, der nur günstiger ist als seine Peers, gut. Das ist gewollt (Vergleich unter Gleichen), heißt aber nicht, dass der Titel absolut günstig ist.
- Der Fair Value steigt im Mittel um 3,2 %. Das kommt vom Peer-Anteil am EV/EBITDA-Multiple; ohne das Mittel aus Peer und Tabelle wären es 4,9 %.
- Die Peers sind nach Branche und Größe ausgewählt, nicht als direkte Wettbewerber geprüft.

**Grenze:** Die Peer-Werte stammen aus dem Export (Pipeline-Daten), die eigenen Werte in der Einzelanalyse aus dem ROIC-Bundle. Die Einheiten sind gleich, die Quellen verschieden (siehe Abschnitt „Grenzen“).

## Messung des Datenwegs (13.11.2026)

Scanner und Einzelanalyse rechnen gleich, holen ihre Daten aber verschieden: die Pipeline über `providers.py`, die App über das ROIC-Bundle.

Workflow `bundle-compare` (nur manuell):
1. Er ruft für eine feste Stichprobe (Standard 50, sortiert nach SHA-256 der Notierung) dasselbe Rohdaten-Bundle ab wie die Einzelanalyse (`worker/bundle-fetch.ts`, Kopie aus valueapp-cf).
2. Er formt es mit `bundleLight` zum Fund und bewertet es mit `scannerFields`, mit denselben Peers, derselben Bilanzprüfung und derselben Verteilung.
3. Er vergleicht Eingänge (Kurs, 52-Wochen-Band, EPS, Kursziel, Wachstum, Eigenkapitalrendite, EV/EBITDA, Börsenwert) und Ergebnisse (Playbook, Composite, Fair Value, Upside, Quantum, 12M-Ziel, Bilanz, Kauf-Urteil) mit den Scanner-Zeilen.

Er schreibt nichts ins Repo; das Ergebnis liegt als Artefakt vor. Abrufe je Lauf bei 50 Titeln: 450 ROIC, 200 Finnhub, 50 FMP. Auf dieser Grundlage entscheidet der Nutzer, ob der Scanner dauerhaft das App-Bundle nutzt.

## Datenbasierte Zyklik in Scanner und Einzelanalyse (13.11.2026)

Befund aus `bundle-compare`: Der Scanner stufte 398 Titel zusätzlich als zyklisch ein, weil ihre Nettomarge über 10 Jahre stark schwankt (`zyklisch_aus_margen`, Variationskoeffizient > 0,40, ROIC-Historie; Flag `_ist_zyklisch`). Die Einzelanalyse kannte das Merkmal nicht. Zyklisch heißt: kein DCF, EV/EBITDA auf 8,5x gedeckelt, Sicherheitsabschlag + 3 Prozentpunkte.

Entscheidung des Nutzers: das Merkmal in beiden Wegen, aber nicht für Finanzwerte und defensive Sektoren.

| Regel | Wert |
|---|---|
| Daten | `cyclicality` je Universumszeile: Methode `margin_cv_v1`, Margenreihe, Variationskoeffizient, Jahre |
| Prüfung beim Lesen (`dataCyclical`, valuation.ts) | Variationskoeffizient aus der Margenreihe nachgerechnet (mindestens 4 Jahre, gespeicherter Wert höchstens 0,01 daneben), Schwelle > 0,40 |
| Ausnahmen | Finanzwerte (Margen ohne Aussage), Versorger, Basiskonsum, Gesundheit (wie die Branchenregel) |
| Altes Flag `_ist_zyklisch` | entscheidet nicht mehr und wird nicht weitergegeben |
| Einzelanalyse | liest `cyclicality` aus der eigenen Universumszeile (`/api/peers`, `universeRow`, nur bei gleicher Notierung oder ISIN) |

**Wirkung** (Universum vom 13.11.2026): Von 398 Titeln, die nur über das Merkmal zyklisch waren, bleiben 208 zyklisch, jetzt auch in der Einzelanalyse. 190 entfallen: Finanzwerte 96, Gesundheit 43, Versorger 31, Basiskonsum 20. Diese laufen im Finanz-Playbook bzw. „quality“.

**Verzerrung:** Das zyklische Playbook bewertet vorsichtiger. Der Wegfall bei Finanzwerten und defensiven Sektoren hebt deren Fair Values tendenziell an. Dort ist eine schwankende Nettomarge aber meist keine Konjunkturzyklik (Rückstellungen, Sondereffekte).

## Historie im DCF: mehrjährige Cash-Conversion (13.11.2026)

Der DCF normalisiert den freien Cashflow als Jahresüberschuss × Cash-Conversion (`fcfBasis`). Die Conversion wurde bisher nie gesetzt; der DCF rechnete deshalb immer mit dem gemeldeten FCF eines Jahres.

| Regel | Wert | Begründung |
|---|---|---|
| Formel | Σ (operativer Cashflow − Investitionen) / Σ Jahresüberschuss über 3–5 aufeinanderfolgende Geschäftsjahre (`sum_fcf_over_sum_net_income_v1`) | Entscheidung des Nutzers. Robust gegen einzelne Ausreißerjahre. |
| Quelle | geprüfte ROIC-Historie (`cf_roic_history.json`), dieselben Jahre wie im Finanzverlauf: Notierungsidentität, ROIC-Quelle, Abruf ≤ 45 Tage, keine doppelten Jahre | Herkunft und Identität wie im Risikoscore |
| Bedingungen | eine Währung; Abstand der Jahre 300–430 Tage; letztes Jahr ≤ 550 Tage; Gewinnsumme > 0 | sonst offen mit Grund |
| Obergrenze | 1,5, gekennzeichnet (`clamped`) | vorsichtig: höhere Werte meist durch Sondereffekte |
| Untergrenze | keine | Entscheidung des Nutzers. Eine Untergrenze von 0,3 hätte 90 investitionsstarke Unternehmen beschönigt. |
| Summe FCF ≤ 0 | DCF offen, kein Rückfall auf ein Einzeljahr | Ein einzelnes besseres Jahr würde dauerhaft negativen freien Cashflow verdecken. |
| Profile | alle (Entscheidung des Nutzers) | Das Finanz-Playbook nutzt den DCF nicht; bei Banken streut der Wert stark (Kundengelder im operativen Cashflow). |

**Ablauf:**
1. `export-history-backfill.ts` rechnet die Conversion (`cash-conversion.ts`, identisch mit valueapp-cf).
2. `financial_history.py` legt sie unter `balance.cashConversion` in die Risikoabdeckung.
3. App und Scanner prüfen beim Lesen erneut (`verifiedCashConversion`): Methode, Jahre, Abstände, Alter, Summen und Begrenzung werden nachgerechnet.

Der Scanner liest sie aus `cf_risk_coverage.json` (`ts_bewertung.risikodaten`) und exportiert `cash_conversion` und `cash_conversion_source`. Die Einzelanalyse lädt `/api/risk-coverage` höchstens 4 s lang und nennt die DCF-Basis oder den Grund, warum der DCF offen ist.

**Messung:**
- Probelauf der Risikokette: 924 von 1.340 Notierungen mit Conversion (Unternehmen 768, Banken 62, Versicherer 34, Spezialfinanzierer 60).
- Offen 416: weniger als 3 geprüfte Jahre 301, Gewinnsumme ≤ 0 50, letztes Jahr zu alt 45, Jahre nicht aufeinanderfolgend 13, keine Historie 7.
- Unternehmen: Median 1,00, P10 0,20, P90 2,00; bei 143 greift die Obergrenze, bei 55 bleibt der DCF offen.

Wirkung im Scanner (1.157 Vergleichstitel, mit Peers):
- Fair Value geändert bei 355 Titeln (nur wo der DCF im Methodenkern liegt): Median 9,2 %, P90 32,1 %, im Mittel über alle 0,0 %.
- Quantum geändert bei 326: Median 3,0 Punkte.
- Kauf-Urteile 56 → 58, „beobachten“ 156 → 145, „meiden“ 945 → 954.

**Verzerrung:** Keine systematische Richtung (Mittel 0,0 %). Die Conversion normalisiert nur das Verhältnis von Cashflow zu Gewinn, nicht den Gewinn selbst. In einem Gewinnhochjahr bleibt die DCF-Basis hoch.

## Bilanz-Kategorie aus den geprüften Finanzkennzahlen (13.11.2026)

Entscheidung des Nutzers: alle Profile, als Rang im Profil.

| Regel | Wert | Begründung |
|---|---|---|
| Rohwert | 100 − gewichtetes Mittel der Kennzahlen im Block „Finanzielle Verwundbarkeit“ des Risikoscores (`financial-health.ts` → `riskConstruct`) | gleiche Skalen, Profile, Profilkorrekturen und Prüfungen wie im Risikoscore; der Gesamt-Risikoscore fließt nicht ein |
| Kennzahlen je Profil | Unternehmen: Nettoschulden/EBITDA, FCFF-Marge. Banken: CET1-Puffer, LCR, Kreditqualität. Versicherer: Solvenzquote. Spezialfinanzierer: Nettofinanzschulden/EK, Eigenkapitalrendite | |
| Bilanz im Composite | Rang (Perzentil) des Rohwerts unter allen Titeln desselben Profils im Universum, ab 20 Titeln (`HEALTH_RANK_MIN`) | Die Risikoskalen markieren nur Auffälligkeiten (Rohwert-Median Unternehmen 82, Finanzwerte 90). Absolut übernommen hätten sie den Composite im Mittel um 4,9 Punkte gehoben (Kauf-Urteile 58 → 84). |
| Ohne geprüfte Kennzahl oder ohne Verteilung | bisherige Bilanzrechnung, gekennzeichnet (`health_source`: `kennzahlen` bzw. `kennzahlen_ohne_rang`) | nie die absolute Skala |

**Daten:**
- Unternehmen: `risk_financial` aus derselben ROIC-Enterprise-Value-Zeile wie in der App (`roic.risk_financial`, Spiegel von `financialRiskInput`, kein zusätzlicher Abruf).
- Finanzwerte: die Bilanzprüfung der Risikopipeline (`cf_risk_coverage.json`, `ts_bewertung.risikodaten`).

**Verteilung:**
- Scanner: zwei Durchgänge in `scanner-evaluate.ts`. Zuerst die Rohwerte aller frisch gerechneten Titel, ergänzt um übernommene Zeilen aus dem App-Rechenweg; dann der Rang.
- Export: `health_raw` und `health_profile`.
- App: dieselbe Verteilung aus dem Universum (`/api/health-distribution`).

**Messung** (1.157 Vergleichstitel; `risk_financial` hier genähert aus dem Jahresabschluss in `daten/fundamentals`, im Lauf aus ROIC):
- Rang bei 1.047 Titeln (Unternehmen 916, Banken 75, Spezialfinanzierer 56).
- Ohne Rang 16: Versicherer, weil im Profil nur 16 geprüfte Werte vorliegen. Bisherige Rechnung bei 94.
- Bilanz-Median 42 → 52 (P10 8 → 9, P90 55 → 90).
- Composite: Abweichung Median 2 Punkte, Mittel +1,3.
- Kauf-Urteile 58 → 72, „beobachten“ 145 → 150, „meiden“ 954 → 935.

**Verzerrung:** Die verbleibende Anhebung kommt daher, dass die alte Bilanz nach unten verzerrt war: Median 42, weil feste Ersatzskalen und ein fehlender Liquiditätsgrad 50 bzw. niedrige Werte ergaben. Der Rang ist per Konstruktion mittig. Er bewertet relativ zum Profil; ein schwach finanziertes Profil insgesamt erscheint dadurch nicht schlechter.

## Gleichlauf der App-Kopien (13.11.2026)

`risk_precompute/app-copies.json` listet die 36 Kopien aus valueapp-cf mit SHA-256 des App-Originals.

**Prüfung:**
- Pipeline: `app_copies.py` / `test_app_copies.py`, in daily-risk über die Testsuite und in precompute-3tage als eigener Schritt.
- App: `npm run check-copies` gegen dieselbe öffentliche Liste.

**Erlaubte Abweichung:** nur die Importpfade in `worker/risk-benchmark.ts` (`normalize`).

**Abgleich nach einer App-Änderung:** `python value_radar/risk_precompute/app_copies.py abgleichen <pfad-zu-valueapp-cf>`.

**Bestand 13.11.2026:**
- 36 Kopien identisch.
- `insurer-solvency.ts` (Wurzel) wich nur in einem Kommentar ab und ist jetzt identisch.
- Die App-Ordner `risk-export/` und `fundamental-export/` sind alte Schnappschüsse von Pipeline-Dateien und keine App-Kopien; sie stehen nicht in der Liste.

## Börsenwert = Kurs × Aktienzahl, Prüfung gegen den Jahresabschluss (13.11.2026)

**Anlass:** 51 Titel standen auf „Daten prüfen“. Ursache war jedes Mal der Börsenwert. Der ROIC-Wert stammt aus der Enterprise-Value-Zeile zum Berichtsstichtag. Bei starken Kursbewegungen ist er veraltet: Micron 130 Mrd. gegen 873 Mrd. USD. Bei nordischen Werten ist er in USD angegeben, die Notierung in NOK/SEK/DKK (Verhältnis um 0,1).

**Methode (Entscheidung des Nutzers):** Börsenwert = Kurs × Aktienzahl, markiert `market_cap_source: kurs_x_aktien`. Der Anbieterwert bleibt als `market_cap_provider` mit Stichtag und Währung erhalten. `normalizeMarketCap` und `valuationDataCheck` (valuation-data.ts) prüfen die Aktienzahl in dieser Reihenfolge:

| Stufe | Vergleich | Bedingung | Abweichung > Faktor 2 |
|---|---|---|---|
| 1 | Anbieter-Börsenwert | Stichtag ≤ 120 Tage (`MCAP_PROVIDER_MAX_AGE_DAYS`), gleiche Währung | sperrt |
| 2 | Aktienzahl im Jahresabschluss (`weighted_shares`) | Abschluss ≤ 550 Tage (`ANNUAL_SHARES_MAX_AGE_DAYS`), gleiche Währung (GBP = GBp) oder geprüfte Aktienbasis (`share_basis`, ADR-Verhältnis) | sperrt |
| 3 | älterer Anbieter-Börsenwert | kein Jahresabschluss | sperrt (nur Größenordnung, siehe Nachtrag 14.11.) |
| 4 | kein Vergleichswert | – | nur Warnung „Aktienzahl nicht gegengeprüft“ |

**Datenweg:**
- `ts_bewertung.ersatzdaten` liest `daten/fundamentals/<listing_symbol>.json`, dieselbe Datei wie die App.
- Die Datei gilt nur, wenn `symbol == listing_symbol`.
- Übergeben werden nur die Aktienzahl, Stichtag, Währungen und `share_basis`.
- Die App prüft Symbol (`_supplement_symbol`), Alter und Basis erneut. Ohne `_supplement_symbol` verwirft sie die Datei.
- `market_cap` und `market_cap_source` kommen aus dem App-Rechenweg in die Universumszeile.

**Messung (Stand: Universum 13.11.2026, 1.340 Titel):**
- 1.292 Titel haben eine Jahresaktienzahl, die prüfbar ist:
  - 1.141 in gleicher Währung,
  - 79 GBP/GBp,
  - 67 Stammaktien mit Basis,
  - 5 ADR mit geprüftem Verhältnis.
- Offen bleiben 48 Titel:
  - 30 ohne `weighted_shares`,
  - 17 ohne Datei,
  - 1 mit abweichender Berichtswährung ohne Basis (PDD).
- Von den 51 gesperrten Titeln hat bei 50 die ROIC-Aktienzahl dieselbe Größe wie der Jahresabschluss (Faktor 0,94–1,16). Sie werden frei, sobald ihr Anbieterwert älter als 120 Tage ist oder eine andere Währung hat. Das genaue Alter steht nur im Lauf; die Zahl folgt nach dem nächsten precompute.
- PDD bleibt gesperrt (Stufe 3: Anbieterwert Faktor 10, kein Jahresabschluss in USD).

**Nebenbefund Einzelanalyse:** Die App übernimmt bei frischen Ersatzdaten die Yahoo-Aktienzahl. Gegen den Jahresabschluss liegen 23 von 1.291 außerhalb Faktor 2:
- Mehrfach-Gattungen: GOOG 0,46, GOOGL 0,48, VOW3 0,41, HEN3 0,37, MAERSK_B 0,32, NWS 0,32, SCHP, LISP, UHR.
- ADR in Stammaktien gezählt: VOD 9,6, WPP 5,0.
- Offensichtliche Anbieterfehler: MCD, TSE:8015.

Bisher ging das still in den Börsenwert ein, weil der Börsenwert aus derselben Aktienzahl gerechnet wurde. Jetzt sperrt Stufe 2.

**Verzerrung und Grenzen:**
- Faktor 2 erkennt Fehler in der Größenordnung, nicht eine Gattung mit 60 % Anteil. Solche Börsenwerte bleiben bis 40 % zu niedrig, und das EV/EBITDA wirkt dann günstiger.
- `weighted_shares` ist der Jahresdurchschnitt verwässert. Rückkäufe oder Kapitalerhöhungen danach verschieben das Verhältnis, Faktor 2 lässt dafür Raum.
- Ein veralteter Anbieterwert sperrt nicht mehr, wenn der Jahresabschluss die Aktienzahl bestätigt. Das bevorzugt keine Firmengruppe: Es betrifft Titel mit starker Kursbewegung seit dem Stichtag in beide Richtungen (Verhältnis 0,05–4,5).

### Nachtrag nach dem Lauf (14.11.2026)

**Ergebnis precompute 14.11.:**
- „Daten prüfen“ 51 → 19.
- 50 Titel sind frei geworden, wie im Probelauf gemessen.
- 18 Titel sind neu gesperrt, PDD bleibt gesperrt.
- 1.339 von 1.340 Zeilen tragen `kurs_x_aktien`.
- Börsenwert neu/alt: Median 1,10; 109 Titel über ×1,5, 61 unter ×0,67.
- Urteile ohne Sperrwechsel: 6 Änderungen.

**Die 18 neuen Sperren:**

| Ursache | Titel | Bewertung |
|---|---|---|
| Aktienzahl einer Gattung statt aller Aktien | HEN3 0,37, VOW3 0,41, TKO 0,40, CVNA 3,17, TIT 3,55 | richtig gesperrt |
| Aktienzahl des Anbieters fraglich | DD 0,33, HON 0,49 | richtig gesperrt, Ursache offen |
| Fehler in der Jahresaktienzahl (Einheit) | MCD (716,4 statt 716 Mio.), TSE:8015 (Tausend), SYENS (×10) | gesperrt, Vergleichswert falsch; offen statt falsch |
| ADR-Einheit (eigener Fehler, siehe `fundamental_export/ADR_BASIS.md`) | VOD, WPP | behoben: Abschluss je ADR |
| Währungskennung | EXPN, GALD, NOVN, PAF, PRX, ZEG | behoben, siehe unten |

**Währungskennung:** `risk_financial.currency` ist die Berichtswährung der ROIC-Zeile, nicht sicher die Währung des Börsenwerts. Bei Experian oder Novartis steht USD, der Wert passt aber zur Notierung (Verhältnis 1,03–1,26). Stufe 3 prüft deshalb nur die Größenordnung (Faktor 2) und nennt die abweichende Kennung als Warnung. Nordic-Werte in USD (Verhältnis um 0,1) sperren ohne Jahresabschluss weiter.

**Grenze:** Liegt der Wechselkurs nahe 1 (USD, EUR, CHF), erkennt Faktor 2 eine falsche Währung nicht.

**Erwartung nach dieser Korrektur:** 19 − 8 = 11 Sperren (VOD und WPP nach dem nächsten fundamentals-daily-Lauf).

## Geprüfte Prognose-EPS (14.11.2026)

**Anlass:**
- Bisher kam `eps_forward` im Scanner aus Yahoos `forwardEps` (gegen eine Trendfortschreibung geblendet). In der Einzelanalyse kam es aus Finnhub `epsForward` oder aus einer mechanischen Fortschreibung.
- Keiner dieser Werte hatte einen ausgewiesenen Horizont. `forwardEps` ist meist das **nächste** Geschäftsjahr (+1y). Bei japanischen Titeln ist es ein unklarer Wert (8053: 443 statt 149 laut Konsenstabelle).
- Die App hatte bei 43 von 49 verglichenen Titeln gar keine Prognose. Das war der Haupttreiber der Fair-Value-Lücke.

**Methode (Entscheidung des Nutzers):** 12-Monats-Mix aus laufendem (0y) und nächstem Geschäftsjahr (+1y), gewichtet nach der Restlaufzeit des laufenden Jahres. Bei Dezember-Abschluss sind das am 14.11. 13 % 0y und 87 % +1y. Gerechnet und geprüft wird nur in der App (`applyForwardEstimate`, fundamental-supplement.ts). Die Pipeline liefert die Rohdaten (`consensus_estimates`, export_fundamentals.py, Methode `consensus_0y_1y_v1`): Mittelwert, Spanne, Analystenzahl und Geschäftsjahresende je Jahr, Währung, Quelle und Abrufzeit.

| Regel | Konstante | sonst offen mit Grund |
|---|---|---|
| Datei gehört zur Notierung | – | „Keine Konsensschätzung für diese Notierung“ |
| Abruf ≤ 7 Tage | `ESTIMATE_MAX_AGE_DAYS` | „veraltet“ |
| ≥ 3 Analysten je Jahr | `FORWARD_MIN_ANALYSTS` | „Weniger als 3 Analysten“ |
| laufendes Jahr nicht abgelaufen | – | „Konsens noch nicht fortgeschrieben“ |
| Währung gleich, GBP/GBp oder EZB-Kurs ≤ 7 Tage; ADR mit Verhältnis ≠ 1 offen | – | Währungs- bzw. ADR-Grund |
| ≤ Faktor 2 zum berichteten EPS, beide > 0 | `FORWARD_MAX_FACTOR` | „bereinigte Gewinnbasis oder Sondereffekt“ |

**Weitere Änderungen:**
- Ungeprüfte Anbieterwerte und die mechanische Fortschreibung als Prognose entfallen in beiden Wegen.
- Das 12M-Kursziel behält seine gekennzeichnete Ersatzrechnung („Realisierter Gewinn x Wachstum (kein Konsens)“).
- Die Peers nutzen das Forward-KGV nur aus Zeilen mit `eps_forward_method: consensus_ntm_blend_v1`. Im ersten Lauf nach dem Merge hat keine Peer-Zeile diese Kennung; erst der zweite Lauf füllt das Forward-KGV der Peers.
- `eps_forward`, `eps_forward_method`, `eps_forward_source` und `eps_forward_status` gehen in die Universumszeile. Die Einzelanalyse zeigt den Grund unter „Forward-Gewinn offen“.

**Verzerrung:**
- Konsensschätzungen sind oft bereinigt (ohne Aktienvergütung, Sondereffekte). Die Grenze gegen das berichtete EPS verhindert, dass stark bereinigende Firmen im Forward-KGV zu billig wirken.
- Sie lässt aber auch echte Gewinnsprünge offen, etwa Wachstum über ×2 nach einem schwachen Jahr. Das trifft eher Wachstumswerte (ARM, ServiceNow) und Zykliker im Aufschwung (Micron: 12-Monats-Konsens etwa ×2,7 zum Vorjahr). Sie verlieren dann die Forward-Methoden, statt optimistisch bewertet zu werden.

**Messung (Stichprobe, 30 zufällige Titel des Universums, Abruf 14.11.):**
- 21 geprüft, 3 mit unter 3 Analysten (INVH, PLD, GPW:MIL), 6 über Faktor 2 (ASM, EDPR, ARM, ANET, NOW, NOD).
- Abweichung zum bisherigen Scannerwert (alle 21 geprüften):
  - Median −1 %;
  - große Fehler im alten Wert: VOE alt 1,43 / neu 4,37; TSE:8053 alt 285 / neu 146; TSE:8331 alt 116 / neu 196; DAL alt 10,13 / neu 7,04.
- Hochgerechnet auf das Universum: etwa 70 % mit geprüfter Prognose. Die genaue Zahl folgt nach fundamentals-daily und precompute.

**Nebenbefund (offen, nicht Teil dieser Änderung):** Nordische Zeilen mit USD-Bericht führen das ROIC-EPS in USD bei NOK/SEK-Kurs. OSL:NOD: EPS 0,085, KGV 2.124. Die neue Prüfung lässt die Prognose dort offen, das Trailing-KGV bleibt aber falsch. Umfang und Behebung sind ein eigenes Thema.

## Berichtswährung → Handelswährung mit EZB-Kurs (15.11.2026)

**Befund (Messung 15.11., 1.340 Titel):**
- Bei 75 Titeln weicht die Berichtswährung (Jahresabschluss der Ergänzungsdatei) von der Handelswährung ab. ADRs sind nicht mitgezählt; für sie gibt es eine eigene Prüfung.
- Bei 66 davon führt die Scanner-Zeile das EPS unumgerechnet in der Berichtswährung: Verhältnis Zeile/Abschluss 1,0 statt des Wechselkurses. 8 Titel sind nicht messbar, 1 ist unklar (ROCK_B).
- Ursache: `providers.py` rechnete nur über das Verhältnis zweier Kurse um, ohne Kennzeichnung und nur bei Faktor 0,2–5. ROIC notiert diese Titel meist in Handelswährung, deshalb ist das Kursverhältnis ≈ 1 und es wurde nichts umgerechnet.

Folge:
- 20 nordische Titel liegen um Faktor 7–11 daneben (Equinor, Mærsk, Vestas …).
- 53 Titel liegen um 5–30 % daneben; bei London-Titeln mit USD-Bericht ist der Fair Value etwa 32 % zu hoch.
- Darunter waren 14 Kaufurteile (Prudential, Wise, Fresnillo, Novartis, Temenos …).
- Die Einzelanalyse sperrte solche Titel („Berichtswährung und Handelswährung unterscheiden sich“), der Scanner prüfte das nicht.

**Methode (Entscheidung des Nutzers):** `convertReportCurrency` (valuation-data.ts) in beiden Wegen.
- Die Berichtswährung ist `risk_financial.currency`, also dieselbe ROIC-Zeile wie die Beträge.
- Umgerechnet wird mit dem EZB-Referenzkurs der Ergänzungsdatei (≤ 7 Tage, `REPORT_FX_MAX_AGE_DAYS`). Bei Pence-Notierung zusätzlich ×100.
- Umgerechnet werden alle Beträge und Je-Aktie-Werte. KGV, KBV und EV/EBITDA werden aus den umgerechneten Werten neu gebildet.
- **Pfund gegen Pence (pence_einheit_v1, 01.01.2027, P128, eigener Fehler):** Bei Abschluss in Pfund und Kurs in Pence wurde nichts umgerechnet, wenn kein Jahresblock griff (GSK in der Einzelanalyse: KGV 1.381 statt 13,8). Jetzt Faktor 100 ohne Wechselkurs, gekennzeichnet mit `report_einheit`; Börsenwert und Gewinn je Aktie der Anbieter werden vor der Prüfung auf dieselbe Einheit gebracht. Der Scanner rechnet London in Pfund: Probelauf über 1.342 Titel ohne Unterschied.
- Kennzeichnung: `report_fx` und der Hinweis „Abschluss in USD, umgerechnet in GBP zum EZB-Referenzkurs vom …“ unter den Datenhinweisen.
- Ohne gültigen Kurs bleibt die Bewertung gesperrt, mit Grund.
- Ein bereits umgerechneter Jahresblock der Ergänzungsdatei wird nicht noch einmal umgerechnet.
- Weicht in der Einzelanalyse die Währung des Gewinnberichts von der Finanzzeile ab, sperrt das („Berichtswährung uneinheitlich“).
- Die Pipeline rechnet nicht mehr um; das Kursverhältnis bleibt nur als Diagnose (`_roic_kursverhaeltnis`). Der Scanner prüft jetzt auf dem bewerteten Fund, also wie die App.

**Grenzen:**
- Der Kurs ist der des letzten EZB-Tages, nicht der des Berichtsstichtags. Für Bewertungen gegen den heutigen Kurs ist das richtig.
- Die historischen Reihen (Margen, Wachstum) sind einheitenlos und bleiben unberührt.
- Die Python-Bewertung (Streamlit, E-Mail) liest die Beträge jetzt unumgerechnet. Sie steht auf der Liste der noch umzustellenden Verbraucher.
- ~~48 Ergänzungsdateien haben einen EZB-Kurs vom 22.10.~~ Korrektur 15.11.: Die 80 Dateien mit altem Kurs gehören zu keinem Titel im Universum; es ist kein Titel betroffen.

**Erwartung:**
- Die 66 gemessenen Titel bekommen umgerechnete Werte.
- Fair Value bei London-USD-Berichtern etwa −24 % (Faktor 0,756), bei Nordics Größenordnung korrigiert.
- Ein Teil der 14 Kaufurteile fällt weg.
- Die genaue Wirkung zeigt der nächste precompute.

### Nachtrag nach dem Lauf (15.11.2026, 17:20 UTC)

**Ergebnis:**
- „Daten prüfen“ 11 → 13: neu gesperrt sind BGEO und TBCG. Ihr Abschluss ist in GEL, und dafür veröffentlicht die EZB keinen Referenzkurs; die Bewertung bleibt dauerhaft offen.
- Urteile: kauf 107 → 105, beobachten 265 → 254, meiden 957 → 968.
- Die 75 Titel mit abweichender Berichtswährung (ohne ADR): Fair Value im Median −7,9 %.
- Die London-USD-Berichter fallen um etwa 21 % (Faktor 0,756).
- Die Nordics steigen um Faktor 3–5, z. B. Equinor 148 → 709 NOK: Mit umgerechnetem EBITDA wirkt Öl im EV/EBITDA günstig.

| Gruppe | Anzahl |
|---|---|
| von 14 Kaufurteilen weiter kauf | 9 |
| davon jetzt beobachten (EXPN, FRES, TEMN) | 3 |
| davon jetzt meiden (NOVN, NSIS_B) | 2 |
| neu kauf (u. a. STO:EVO) | 2 |

- Auch ADRs sind betroffen, die nicht in der Liste standen. ASML (Abschluss EUR, Notierung USD): Fair Value +10 %. GSK: 48,7 → 61,7 USD, jetzt kauf; das EPS je ADR in GBP wird nun in USD umgerechnet.

**Lücke, mit dieser Änderung behoben:** Die angezeigten Kennzahlen der Zeile kamen weiter aus der Python-Seite und waren unumgerechnet (Equinor: EPS 1,94 USD bei KGV 209,6, KBV 25). Die Peers anderer Titel lesen diese Felder.
- Neu übernimmt die Zeile aus dem App-Rechenweg `eps_trailing`, `book_value_ps`, `pe`, `pb` und `ev_ebitda`, sobald umgerechnet wurde.
- Dazu kommen `report_fx` (Kennzeichnung) und `report_fx_status` (Grund, wenn offen).
- Wirkt ab dem nächsten precompute; die Peer-Kennzahlen stimmen danach für alle Titel.

## Aktiengattungen, Splits und Einheitenfehler bei der Aktienzahl (15.11.2026)

**Befund:** 7 der 11 Sperren aus dem Lauf vom 14.11. haben ihre Ursache in der Aktienzahl.

| Titel | Zeile | Jahresabschluss | Ursache |
|---|---|---|---|
| HEN3, VOW3, TKO | nur diese Gattung (151 / 206 / 78 Mio.) | alle Gattungen (414 / 501 / 194 Mio.) | mehrere Gattungen |
| CVNA | 711 Mio. | 224 Mio. (nur Klasse A) | 5:1-Split am 08.05.2026 |
| DD | 136 Mio. | 419 Mio. | 1:3-Zusammenlegung am 24.06.2026 |
| HON | 318 Mio. | 643 Mio. | nur Abspaltungsfaktoren (1,061; 0,9535), keine Erklärung |
| TIT | 7,55 Mrd. | 2,13 Mrd. (Yahoo, bereits bereinigt) | Zeile falsch |

Bei 3 weiteren Titeln stimmt die Aktie, aber der Vergleichswert hat einen Einheitenfehler der Quelle: MCD 716,4 (Mio. statt Stück), TSE:8015 (Tausend), SYENS (×10).

**Methode (Entscheidungen des Nutzers):**
1. **Alle Gattungen, gekennzeichnet.**
   - Liegt die Gesamtzahl aller Gattungen (Yahoo `impliedSharesOutstanding`) mehr als 15 % über der Zahl der notierten Gattung und passt sie zum Jahresabschluss (± 15 %, mit oder ohne Split-Bereinigung), gilt sie als Aktienzahl.
   - Der Börsenwert ist dann Kurs dieser Gattung × alle Aktien (`share_count_basis: alle_gattungen`). Der Hinweis nennt beide Zahlen.
   - Ein Anbieter-Börsenwert, der nur die Gattung abbildet, sperrt dann nicht.
2. **Split-Bereinigung.** Die Jahresaktienzahl wird um belegte Standard-Splits nach dem Stichtag bereinigt (1:20 bis 20:1, Export `splits`). Abspaltungsfaktoren zählen nicht. Die Prüfung gilt als bestanden, wenn die Zahl mit oder ohne Bereinigung passt, weil Yahoo Abschlüsse teils rückwirkend bereinigt.
3. **Einheitenfehler.** Weicht die Jahresaktienzahl um eine Zehnerpotenz ab (± 3 %, seit 16.11. ± 15 %, 10^1 bis 10^6), wird sie als Vergleich verworfen, mit Hinweis. Dann prüft der Börsenwert des Anbieters (Größenordnung).

**Verzerrung und Grenzen:**
- Kursunterschiede zwischen den Gattungen gehen nicht ein (VW Stamm/Vorzug etwa 5–15 %). Der Börsenwert ist eine Näherung zum Kurs der notierten Gattung.
- Bei Up-C-Strukturen (Carvana) zählen Abschluss und Zeile nur Klasse A. Es wird dann nicht umgestellt, das EPS bezieht sich auf das Klasse-A-Ergebnis.
- Honeywell, Telecom Italia und PDD bleiben gesperrt, mit Grund.

**Erwartung:**
- Nach fundamentals-daily (liefert `splits` und `implied_shares_out`) und precompute werden 8 Titel frei: HEN3, VOW3, TKO, CVNA, DD, MCD, 8015, SYENS.
- Gesperrt bleiben 5: HON, TIT, PDD, BGEO, TBCG.
- MCD, 8015 und SYENS werden schon ohne neue Exportdaten frei.

## Cash-Conversion: ROIC-Investitionen und Ersatz aus Yahoo (16.11.2026)

**Befund:** 414 Titel ohne Cash-Conversion, davon 301 mit „weniger als drei geprüfte Geschäftsjahre“ (200 US, 101 nicht-US). Ursache: In 20 % aller ROIC-Jahresabschlüsse fehlen die Investitionen, z. B. ADM 2021–2025, Micron, OMC.

**Fehler im eigenen Code:** `roic_risk_annual.py` verlangte ohne `cf_cap_expenditures` beide Bestandteile, also Sachanlagen- **und** Immaterialienkäufe. Fehlt die Zeile für immaterielle Werte, gingen die ganzen Investitionen verloren.

**Entscheidungen des Nutzers:**
1. **Sachanlagenkäufe allein reichen**, wenn die Zeile für immaterielle Werte fehlt. Kennzeichnung `derivation: ppe_only_intangibles_not_reported`. Positive Werte bleiben offen. Wirkt ab dem nächsten ROIC-Historienlauf.
2. **Ersatzquelle Yahoo**, wenn ROIC keine gültige Conversion liefert:
   - `export_fundamentals.yahoo_cash_history` schreibt bis zu 5 Geschäftsjahre mit operativem Cashflow, Investitionen und Jahresüberschuss desselben Datums in die Ergänzungsdatei (`cash_history`, Methode `yahoo_annual_cash_history_v1`).
   - Investitionen: gemeldete Summe, sonst Sachanlagen + Immaterielle, nie der Netto-Investitions-Cashflow.
   - Die App rechnet mit derselben Methode und denselben Prüfungen: 3–5 aufeinanderfolgende Jahre, eine Währung, ≤ 550 Tage, Deckel 1,5 (`cashConversionFromSupplement`, cash-conversion.ts).
   - ROIC hat Vorrang. Der Ersatz ist gekennzeichnet (`cash_conversion_origin: yahoo_annual_history`, Text „Yahoo-Jahresabschlüsse, Ersatz für fehlende ROIC-Historie“).

**Stichprobe** (30 von 301, Yahoo-Abruf 16.11.):
- 24 Titel mit mindestens 3 Jahren; hochgerechnet etwa 240 Titel.
- Ohne Investitionen auch bei Yahoo: REITs (BBOX, REG), Versicherer/Banken (CB, USB), TUB, TEF.

Die genaue Zahl zeigt der Lauf nach fundamentals-daily.

**Grenze:** Yahoo-Abschlüsse sind standardisiert und nicht zeitpunktgenau. Der Ersatz ist deshalb gekennzeichnet und überschreibt nie eine gültige ROIC-Conversion.

## Micron: Fair Value 1.119 → 622 in der Einzelanalyse (Prüfung 16.11.2026)

**Ursache:** Seit dem Deploy übernimmt die Einzelanalyse die Zyklik aus der Universumszeile. Micron gilt dort als zyklisch: Nettomargen +23 %, +3 %, −38 %, +28 %, Variationskoeffizient 6,2. Damit wechselt das Playbook von „inflection“ zu „cyclical“. Nachgerechnet mit dem App-Code auf dem SEC-Abschluss 2026 (EPS 74,33):

| Playbook | Fair Value |
|---|---|
| inflection | 1.119 |
| cyclical | 622 |

Die Prognose-EPS hat keinen Einfluss: Das Playbook „cyclical“ hat keine Forward-KGV-Methode.

**Bestandteile im Playbook „cyclical“:**
- EV/EBITDA mit höchstens 8,5× (Deckel für Zykliker).
- Ertragskraft (EPV, ohne Wachstum): 460.
- KBV (220) und Analystenziel (1.562) sind verworfen, weil sie mehr als Faktor 2 vom Median abweichen.

**Bewertung:** Im Sinne der Methode ist das plausibel. Bei Zyklikern im Hoch bremst sie bewusst; Gipfelgewinne sollen nicht billig wirken. Dagegen spricht der Konsens: Er erwartet für 2027 ein EPS von 176. Hält der Speicherzyklus an, ist 622 zu niedrig.

**Nebenbefund, offen:** Der Scanner rechnet für Micron noch mit dem ROIC-Geschäftsjahr 2025 (EPS 7,65, Fair Value 404,63). Den neueren Jahresblock der Ergänzungsdatei nutzt bisher nur die Einzelanalyse (`applySupplement`). In der ROIC-Risikohistorie liegen 28 von 392 Titeln ein Geschäftsjahr zurück (u. a. AAPL, V, QCOM, SBUX).

## Screener nutzt den Jahresblock wie die Einzelanalyse (16.11.2026)

**Befund:**
- Die Einzelanalyse ersetzt die ROIC-Jahreszahlen durch den Jahresabschluss der Ergänzungsdatei (`applySupplement`), sobald dieser gleich alt oder neuer ist. Der Screener nutzte immer ROIC.
- Bei 12 Titeln liegt ROIC ein Geschäftsjahr zurück: ACN, BEN, COST, CPRT, FDS, MU, ROK, SBUX, SMIN, SWKS, TDG, TEL. Beispiel Micron: Screener mit EPS 7,65 (Geschäftsjahr 2025), Einzelanalyse mit 74,33 (2026).

**Entscheidung des Nutzers:** Der Screener ruft denselben Schritt auf.
- Die Pipeline gibt den ROIC-Gewinnstichtag (`income_period`, `income_currency`, aus `roic.bundle`/`bundle_light`) und die vollständige Ergänzungsdatei mit; nur `risk_annual` und `annual_diagnostics` bleiben weg.
- Die Prüfung ist dieselbe wie in der Einzelanalyse: Notierung, Abruf ≤ 7 Tage, Abschluss ≤ 460 Tage, Währung, ADR-Basis.
- Die Datenprüfung des Screeners prüft jetzt auch „Anbieter meldet ein neueres Geschäftsjahr“.

**Folge 1 – der Cashflow:**
- Nach dem Jahresblock gibt es keinen berichteten FCFF mehr; operativer Cashflow minus Investitionen ist kein FCFF.
- Der DCF rechnet mit Gewinn × geprüfter Cash-Conversion, wie in der Einzelanalyse. Ohne Conversion bleibt er offen.

**Folge 2 – der Reverse DCF (Entscheidung des Nutzers):** Er nutzt jetzt dieselbe Basis wie der DCF: Gewinn × geprüfte Cash-Conversion, sonst berichteter FCFF (`reverseDcfInput`, valuation.ts). Das gilt für die Erwartungslücke im Screener (`cashflow_basis`) und in der Risikokarte. Die Abdeckungsmessung (`risk_construct_coverage.py`) zählt entsprechend.

**Messung (Daten vom 16.11.):**

| Gruppe | Titel |
|---|---|
| Screener übernimmt den Jahresblock | 1.316 von 1.340 |
| davon mit ROIC-Conversion | 915 |
| davon ohne ROIC-Conversion (DCF über den Yahoo-Ersatz aus #208, sonst offen) | 401 |
| ohne Jahresblock | 15 |
| Datei älter als 7 Tage | 5 |
| ohne Datei | 3 |
| Währung ohne Basis | 1 |

Die Wirkung auf Fair Value und Urteil zeigt der nächste precompute. Erwartung: große Änderungen bei den 12 Titeln mit neuerem Geschäftsjahr, kleine bei den übrigen (Jahreswerte statt ROIC-TTM).

### Nachtrag nach dem Lauf (16.11.2026, 00:24 UTC)

**Ergebnis** (1.341 Titel, Manulife neu):

| Größe | vorher | nachher |
|---|---|---|
| Cash-Conversion | 926 | 1.171 (+245 aus Yahoo) |
| ohne Cash-Conversion | 414 | 170 |
| Erwartungslücke mit Wert | – | 848 (841 Basis Gewinn × Conversion) |
| Daten prüfen | 13 | 11 |
| kauf | 105 | 86 |
| meiden | 968 | 1.051 |
| Fair Value | | Median −1,8 %, 200 Titel über ±25 % |

- Micron: 404,63 → 621,87, jetzt gleich wie in der Einzelanalyse.
- Gesperrt neu (wie in der Einzelanalyse): Anbieter meldet ein neueres Geschäftsjahr ohne verfügbaren Abschluss (TSE:4751, TSE:9983, BDX, DHI, IGG, PTC).
- Frei geworden: u. a. HEN3, TIT.

**Fehler im eigenen Code (seit Einführung des Jahresblocks, wirkte schon in der Einzelanalyse):**
- `applySupplement` löschte den ganzen Kennzahlenblock und setzte nur die Felder neu, die der Abschluss liefert.
- SEC-Abschlüsse liefern kein Wachstum, Versicherer keine Bruttomarge und kein EBIT; diese Felder fielen ersatzlos weg.
- Beispiel Hartford: begründetes KGV 203 → 127, Fair Value 221 → 125. Betroffen waren vor allem Versicherer und Banken; von 38 verlorenen Kaufurteilen viele Finanzwerte (HIG, GL, PZU, AMP, ISP, PKO …).

**Korrektur:**
- Bei gleichem Geschäftsjahr (Stichtage ≤ 35 Tage auseinander) bleiben aus der ROIC-Zeile derselben Periode erhalten: Wachstum (Umsatz, Gewinn), Brutto- und operative Marge, ROIC, EV/EBITDA. Bei gleicher Währung zusätzlich berichteter FCFF, Nettoschulden, Cash, Schulden und EBITDA/EBIT (nur mit Nettoschulden).
- Kennzeichnung: `supplement_retained_fields` und Hinweis im Status.
- Der Abschluss hat immer Vorrang.
- Bei neuerem Geschäftsjahr bleibt nichts aus dem Vorjahr.
- KGV und KBV werden aus den übernommenen Werten neu gebildet.
- Hartford im Nachbau: 117,8 → 134,6. Ohne Jahresblock wären es 154,3; der Rest ist ein echter Datenunterschied (Eigenkapitalrendite 20,2 % statt 22 %).

**Anzeige:** Nach Jahresblock oder Umrechnung übernimmt die Zeile EPS, Buchwert je Aktie, KGV, KBV und EV/EBITDA aus dem Rechenweg. Dazu kommt die Kennzeichnung `annual_supplement_applied`, `supplement_annual_end`, `supplement_retained_fields`. Bisher zeigte die Zeile alte Werte (Micron EPS 7,65, Equinor KGV 209,6).

## Umsatzwachstum aus SEC-Abschlüssen (16.11.2026)

**Befund:** 68 von 386 SEC-Jahresabschlüssen hatten kein Umsatzwachstum (Yahoo: 14 von 1.326). Betroffen sind u. a. Micron und Hartford. Das Wachstum kam bisher nur, wenn ein Yahoo-Abschluss mit exakt gleichem Stichtag dazu passte. Seit dem Behalten der ROIC-Felder (#210) zählt das bei Titeln mit **neuerem** Geschäftsjahr: Ohne den Wert fehlt dort das Wachstum ganz.

**Regel:** `sec_revenue_growth` nimmt den Vorjahresumsatz aus **derselben** Einreichung (Vergleichszahlen des 10-K) und mit **demselben** XBRL-Tag. Jahresdauer 330–400 Tage, Vorjahresende 330–400 Tage vor dem Stichtag, beide Umsätze positiv. Kennzeichnung `field_sources.revenue_growth.derivation = same_filing_prior_year` mit Tag und Vorjahresende. Ein Vorjahr aus einer anderen Einreichung oder mit anderem Tag zählt nicht.

**Wirkung:** Ab dem nächsten fundamentals-daily für die 68 Titel.

## Prognose-EPS über Faktor 2 bei gleicher Gewinnbasis (16.11.2026)

**Entscheidung des Nutzers:** Neben „höchstens Faktor 2 zum berichteten EPS“ gilt der Konsens auch dann, wenn zwei Bedingungen erfüllt sind:
- Das Vorjahres-Ist der Analysten (`year_ago_eps`) liegt höchstens 25 % neben dem berichteten EPS (`FORWARD_BASIS_TOLERANCE`). Dann ist es dieselbe Gewinnbasis, nicht bereinigt.
- Der 12-Monats-Konsens ist höchstens das Dreifache dieses Ist-Werts (`FORWARD_MAX_GROWTH`).

Kennzeichnung `eps_forward_check: gleiche_basis_bis_3fach` und Hinweis im Quellentext.

**Messung (1.121 prüfbare Titel):** gültig 896 → 944 (+48), u. a. Micron (Ist 75,52 zu 74,33, Konsens ×2,4), Advantest, Furukawa Electric. Weiter offen sind:
- über ×3, z. B. Kioxia ×12,9 und Aker BP ×16,7;
- bereinigte Basis, z. B. ServiceNow.

**Verzerrung:** Einmalgewinne im Konsens (Sapporo ×2,9) gehen bis ×3 durch. Die Basis-Prüfung schließt nur bereinigte Gewinne aus, keine Einmaleffekte in der Prognose.

## Cash-Conversion „nicht benötigt“ (16.11.2026)

Von den 170 Titeln ohne Cash-Conversion laufen 123 im Finanz- oder Zykliker-Modell. Beide Modelle haben keinen DCF. Sie tragen jetzt `cash_conversion_origin: not_required` mit Grund („nicht benötigt: Finanzmodell ohne DCF“) statt eines fehlenden Werts.

Bewertungsrelevant offen bleiben 47 Titel:
- 13 Verlustfirmen (DCF bewusst offen);
- 16 Japaner ohne aktuelles Jahr bei Yahoo/ROIC (EDINET folgt als eigenes Paket);
- 10 Versorger, REITs und Beteiligungen ohne gemeldete Investitionen;
- 8 sonstige.

### Nachtrag nach dem Lauf (16.11.2026, 11:25 UTC; mit #210, #212, #213)

| Größe | vorher (00:24) | nachher |
|---|---|---|
| kauf | 86 | 103 |
| beobachten | 193 | 232 |
| meiden | 1.051 | 996 |
| Daten prüfen | 11 | 10 |
| Finanzwerte mit kauf | 21 | 32 |
| Fair Value | | Median ±0 %, 89 Titel über ±25 % |

- **Felder behalten:** Hartford 124,6 → 164,8 (kauf), PZU 65 → 83 (kauf), Ameriprise 434 → 605 (kauf). Jahresblock bei 1.312 Titeln, davon 1.301 mit beibehaltenen ROIC-Feldern desselben Geschäftsjahres.
- **Prognose-EPS:** 958 geprüft (909 innerhalb Faktor 2, 49 bei gleicher Gewinnbasis bis ×3). Micron: Prognose 182,9 jetzt geprüft; der Fair Value bleibt 621,87, weil das Zykliker-Modell keine Forward-Methode hat.
- **Anzeige:** Equinor KGV 22,0 statt 209,6, Micron EPS 74,33.
- **Toyota Tsusho** ist frei (Toleranz ± 15 %).
- **Cash-Conversion:** 926 ROIC, 245 Yahoo, 123 „nicht benötigt“, 47 offen.
- **Erwartungslücke** mit Wert: 1.010.

**Noch nicht wirksam:** das SEC-Umsatzwachstum aus #211. fundamentals-daily lief vor dem Merge (Hartford noch ohne Wachstum im Abschluss).

**Korrektur Anzeige:** Fehlt dem Jahresblock ein Wert (Costco: kein EPS im Yahoo-Abschluss), zeigte die Zeile weiter den alten ROIC-Wert des Vorjahres (EPS 18,24). Jetzt werden die Rechenwerte auch leer übernommen.

## Abgleich App gegen Screener nach dem Deploy (bundle-compare v2, 16.11.2026)

50 Titel, alle abgerufen, keine Fehler, keine leeren ROIC-Blöcke.

| Größe | 13.11. | 16.11. |
|---|---|---|
| Fair Value, Median der Abweichung | 17 % | 0,01 % (P90 10 %) |
| 12M-Ziel, Median der Abweichung | 9 % | 6,8 % |
| Playbook-Unterschiede | 11 | 0 |
| Prognose-EPS beidseitig gleich | – | 33 von 33 (P90 0,004 %) |
| Erwartungslücke, Median der Abweichung | – | 0,1 Pp |
| Cash-Conversion-Herkunft unterschiedlich | – | 0 |

**Restliche Abweichungen:**
- 6 Titel nur in der App gesperrt: L'Oréal, EssilorLuxottica, Randstad, Umicore, AB InBev, mBank. Ursache war die Handelswährung aus dem ROIC-Profil statt aus der Kurszeile; korrigiert in `roic.ts` (Kopie aus valueapp-cf).
- Unilever: Jahresblock nur in der App. F5: Prognose nur im Screener. Ursache jeweils noch offen.
- PTC ist in beiden Wegen gesperrt (neueres Geschäftsjahr).

## Bewertungskennzahlen gleich gerechnet; fehlende Kennzahlen offen statt 50 (17.11.2026)

**Befund (bundle-compare v4, 16.11.2026, 50 Titel).**
- Die Kategorie Bewertung wich im Median um 8,8 Punkte ab. Ursache war ein Fehler im eigenen Code: Die Einzelanalyse berechnete Forward-KGV, PEG und FCF-Rendite nie. Bei 38 von 38 Titeln standen dort keine Eingänge, und die Teilnoten zählten neutral mit 50.
- Der Screener nahm dafür Yahoo `forwardPE` und `pegRatio` sowie die ROIC-FCF-Rendite (Teilnoten im Median 30, 32 und 20 Punkte anders).

**Methode `value_inputs_v1` (`src/lib/value-inputs.ts`, Entscheidungen des Nutzers).** Beide Wege rufen dieselbe Funktion in `evaluateStock` auf. Fremdwerte aus Yahoo und ROIC werden überschrieben.

| Kennzahl | Rechnung | Offen (zählt nicht) | Schlechteste Note (0) |
|---|---|---|---|
| Forward-KGV | Kurs / geprüftes 12M-Prognose-EPS (`consensus_ntm_blend_v1`) | kein geprüfter Konsens (mit dessen Grund), Kurs fehlt | geprüfter Konsens erwartet keinen Gewinn |
| PEG | Forward-KGV / Wachstum pro Jahr in % (seit 28.12.2026, P92, siehe unten; vorher das ganze Wachstum) | wie Forward-KGV; berichtetes EPS ≤ 0 | kein Gewinn erwartet; Prognose-EPS ≤ berichtetes EPS |
| FCF-Rendite | FCFF / (Börsenwert + Nettoschulden) | Abschlusswährung nicht umgerechnet; FCFF, Börsenwert oder Nettoschulden fehlen; Unternehmenswert ≤ 0 | – |

- **FCF-Rendite gegen den Unternehmenswert, nicht gegen den Börsenwert.** `free_cashflow` ist in beiden Wegen der Cashflow des Unternehmens vor Zinsen (ROIC `ttm_free_cash_flow_firm`). Geteilt durch den Börsenwert ließe er verschuldete Firmen systematisch billig erscheinen.
- **Schlechteste Note statt Lücke (Verzerrung).** Ohne diese Regel stünden Firmen mit erwartetem Verlust oder schrumpfendem Gewinn durch die fehlende Kennzahl besser da als Firmen mit hohem, aber positivem KGV. Bisher galt dasselbe über negative Yahoo-Werte. Dafür prüft `applyForwardEstimate` „Konsens erwartet keinen Gewinn“ jetzt vor dem berichteten EPS und setzt `eps_forward_no_profit`.
- **Fehlende Kennzahlen (alle Kategorien).** Sie zählen nicht mehr, statt neutral 50. Die Kategorie mittelt die vorhandenen Werte. Hat sie keinen, bleibt sie offen (`null`, `cat_neutral`) und fällt aus dem Composite; die Gewichte werden renormalisiert. Dasselbe gilt für Momentum ohne 52-Wochen-Spanne und Katalysator ohne Signal. `metric_open` nennt je Kennzahl den Grund.
- **Peers.** Sie lesen `value_inputs` ihrer Universumszeile nur mit Methode `value_inputs_v1`. Bis zum nächsten Precompute haben die Zeilen keine PEG- und FCF-Werte; diese Kennzahlen laufen dann auf der festen Skala (gekennzeichnet als `scale`).
- **Anzeige.** Die Einzelanalyse zeigt unter der Scoring-Matrix offene Kennzahlen und schlechteste Noten mit Grund; eine offene Kategorie erscheint als „offen“. Die Screener-Zeile trägt `value_inputs`, `eps_forward_no_profit` und in `score_diagnostics` Grund und Maßstab `open`.

**Messung am Universum vom 16.11.2026 (1.341 Titel), vor der Änderung.**
- Forward-KGV künftig gefüllt bei 963 Titeln, offen bei 377, schlechteste Note bei mindestens 1. Weitere Verlustfälle unter den 90 Titeln mit berichtetem EPS ≤ 0 zeigt erst der Precompute.
- PEG gefüllt bei 852, offen bei 377, schlechteste Note bei 112 (Prognose ≤ berichtetes EPS oder kein Gewinn).
- Bisher hatte der Screener Yahoo-Werte bei 1.103 (KGV) bzw. 1.006 (PEG) Titeln.
- FCF-Rendite: Der Bestand lässt sich aus den Universumszeilen nicht messen (FCFF und Nettoschulden stehen nicht darin). Messung im nächsten Precompute.

**Grenzen.**
- PEG nutzt das 12-Monats-Wachstum, nicht Yahoos 5-Jahres-Schätzung. Es ist kurzfristiger, dafür nachvollziehbar.
- Bei Banken und Versicherern ist FCFF wenig aussagekräftig; die Kennzahl bleibt wie bisher Teil der Bewertung.
- Das Composite kann sich im ganzen Universum verschieben, weil 50er-Platzhalter wegfallen. Die Wirkung misst der nächste Precompute mit Bundle-Compare. Ein Probelauf der vollen Kette ist offline nicht möglich, weil die Scanner-Eingänge nur im Precompute entstehen.

**Tests.** `tests/value-inputs.test.mjs` mit 9 Fällen (gefüllt, offen mit Grund, Verlust und kein Wachstum, FCF offen, Fremdwerte überschrieben, Konsens-Flag, Kategorien und Composite, Peers mit/ohne Methode, Screener-Zeile). `tests/peer-valuation.test.mjs` ist angepasst. `npm test` 272/272.

**Pipeline.** `ts_bewertung.FELDER` übernimmt `value_inputs` und `eps_forward_no_profit` in die Universumszeile, damit die Peers dieselben Kennzahlen lesen. `value-inputs.ts` steht in `app-copies.json` (41 Dateien, identisch).

## Bundle-Compare v5: Analystenvotum im App-Weg messen (17.11.2026)

**Befund v4.** Der Katalysator wich im Median um 15,8 Punkte ab. Das Teilsignal „Analystenvotum“ fehlte im App-Weg bei 38 von 38 Titeln, im Screener war es bei allen 38 vorhanden. Beide Wege fragen Finnhub `stock/recommendation` ab; im App-Weg (`worker/bundle-fetch.ts`) verschluckt `finnhub()` jeden Fehler als `null`.

**Neu in v5 (nur Messung, keine Rechenwirkung).** Je Titel schreibt der Vergleich unter `rows[].analyst` mit:
- die Finnhub-Antwort: abgefragtes Symbol, HTTP-Status, Zeilenzahl, Typ, Zeitlimit oder Abruffehler; nie den Schlüssel;
- die Analystenzahl in App und Screener;
- ob das Analystenvotum in die Katalysator-Note eingeht.

`outputSummary.analystProbe` zählt die Status über alle Titel, auch über gescheiterte. Bis zu 10 Beispiele leerer Antworten stehen mit Symbol dabei.

**Erwartete Ursachen, die der Lauf trennt.**
- Abrufgrenze: 429.
- Berechtigung: 401/403.
- Falsches Symbol: leere Antwort, etwa bei Nicht-US-Notierungen, wo der nackte Ticker übergeben wird.
- Fehler beim Lesen in `bundleLight`: Antwort gefüllt, Votum trotzdem leer.

**Prüfung.** Build mit esbuild; Lauf mit nachgebildeten Antworten (Finnhub 429) ergibt `status: {"429": 2}` für 2 Titel.

## Screener: FCF und EV/EBITDA nur von ROIC (17.11.2026)

**Befund (bundle-compare v5, 50 Titel).**
- Bei 10 Titeln fehlte im App-Weg der freie Cashflow, darunter IBM, Pfizer, Tesco, Baxter, Weyerhaeuser, Stellantis und Rocket Lab; im Screener war er vorhanden. Ebenso EV/EBITDA bei 5 Titeln.
- Ursache: `providers.py` beginnt mit den Yahoo-Werten und überschreibt sie mit ROIC. Fehlt ein Feld bei ROIC, bleibt still der Yahoo-Wert stehen (`freeCashflow` = Cashflow nach Zinsen, `enterpriseToEbitda`), ohne Kennzeichnung und teils in anderer Währung.
- Die App nimmt beide Felder nur von ROIC.

**Regel (Entscheidung des Nutzers).** `ts_bewertung.eingabe` verwirft `free_cashflow` und `ev_ebitda` (`NUR_ROIC`), wenn sie nicht in `_roic_felder` stehen. Die Kennzahl bleibt dann wie in der App offen (FCF-Rendite „Freier Cashflow fehlt“, EV/EBITDA „Keine Daten“). Verworfene Felder stehen in `_pruef_eingang.nur_roic_verworfen`.

**Wirkung.** Etwas weniger Abdeckung im Screener (in der Stichprobe 10 FCF- und 5 EV/EBITDA-Werte). Dafür rechnen beide Wege dieselbe Definition. Die volle Zahl zeigt der nächste Precompute.

**Tests.** `test_ts_bewertung`: verworfen ohne ROIC-Herkunft, behalten mit ROIC-Herkunft, ohne Herkunftsliste verworfen; das Jumbo-Beispiel trägt die ROIC-Herkunft. 15/15 mit gebautem Scanner.

## Screener: zweiter Durchgang mit fertigen Peer-Zeilen (17.11.2026)

**Befund (bundle-compare v5, 17.11.2026, 10:30 UTC, 50 Titel).**
- Katalysator, Quantum und Eingänge stimmen jetzt überein: Katalysator im Median 0, Quantum 0,8, Analystenvotum in beiden Wegen 50/50.
- Die Kategorie Bewertung wich weiter um 4,6 Punkte im Median ab. Ursache: Der Screener bewertete Forward-KGV, PEG und FCF-Rendite immer auf der festen Skala (`scale`), die App gegen Peers (`peers`); betroffen waren 25, 21 und 30 Titel.
- Der Grund liegt im Ablauf: `ts_bewertung.anwenden` übergibt dem App-Code die Zeilen des laufenden Precompute als Peer-Universum. Diese waren alle frisch gescannt (1.341 von 1.341) und tragen die App-Felder (`value_inputs`, geprüfter Konsens, umgerechnete Kennzahlen) erst nach der Bewertung. Die App liest dagegen das fertige Universum.
- Das wäre auch mit weiteren Läufen nicht verschwunden; meine Einschätzung vom 17.11. früh („Übergang“) war falsch.

**Regel.**
- `anwenden` rechnet zweimal. Der erste Durchgang füllt eine vorläufige Kopie der Zeilen mit denselben Übernahmeregeln wie die fertige Zeile (`_uebernehmen`: FELDER und umgerechnete Kennzahlen). Der zweite Durchgang rechnet mit diesen Peer-Zeilen und liefert das Ergebnis.
- Fällt der zweite Durchgang aus, gilt der erste (`durchgaenge: 1` in der Statistik). Übernommene Zeilen bleiben unverändert.
- Laufzeit: Die TS-Bewertung dauert nur wenige Minuten des 104-Minuten-Laufs, ein zweiter Durchgang fällt kaum ins Gewicht.

**Tests.** `test_ts_bewertung`: zweiter Durchgang sieht Peer-Zeilen mit App-Feldern und umgerechneten Kennzahlen; übernommene Zeilen unverändert; Ausfall des zweiten Durchgangs behält den ersten. 17/17 mit gebautem Scanner; alle Precompute-Testschritte OK.

**Messung.** Ein Probelauf ist offline nicht möglich, weil die Scanner-Eingänge nur im Precompute entstehen. Erwartung für den nächsten Bundle-Compare: Maßstab `peers` in beiden Wegen; Bewertung im Median nahe 0.

## 12M-Kursziel: ROIC-Rohblöcke für den Screener (17.11.2026)

**Befund.** Das 12M-Kursziel wich im Median um 5,4 % ab (p90 23 %, bundle-compare v5, 100 Titel). Der Screener bekam KGV-Band (`pe_hist_*`), EBITDA-Reihe, `pe_history`, `phase_history` und `capital_return_period` nie. Die App leitet sie in `bundleLight` aus ROIC-Mehrjahresblöcken ab. Python lieferte nur `hist_pe_median` (1.296 Titel), das das Kursziel nicht liest.

**Regel (Entscheidung des Nutzers).**
- `roic.rohbloecke(t)` holt `multiples` (annual, 5), `enterprise_value`, `income` (annual, 3) und `cashflow` (annual, 3), mit denselben Pfaden und Parametern wie `worker/bundle-fetch.ts`. Ein Test prüft beide Seiten.
- `precompute.score_ticker` hängt die Blöcke als `_roic_raw` (`roic_raw_blocks_v1`, mit ROIC-Symbol) an die TS-Eingabe.
- Der App-Code (`historyFromRoicRaw`) leitet daraus alles ab wie in der Einzelanalyse, nur bei gleicher Notierung; sonst bleibt es offen mit `roic_history_status` (neu in FELDER).

**Kosten.** Bis zu 3 zusätzliche ROIC-Abrufe je Titel; die EV-Reihe ist schon im Zwischenspeicher. Der Lauf scannte am 17.11. rund 9 Titel je Minute, die ROIC-Grenze liegt bei 240 Abrufen je Minute. Mehrlaufzeit erwartet im Bereich weniger Minuten; der nächste Lauf misst es.

**Tests.** `test_ts_bewertung`: Pfade und Parameter wie in der App, ohne Schlüssel `None`, FELDER. Alle Precompute-Testschritte OK. App-Kopien: 41 Dateien identisch.

## Screener: auch Margen, Renditen, KBV und Current Ratio nur von ROIC (17.11.2026)

**Befund (bundle-compare v5, 17.11.2026, 17:22 UTC, 50 Titel).** Die Qualität wich bei 7 Titeln um mehr als 5 Punkte ab. Alle sieben sind Banken oder Versicherer: KeyCorp 9,5 gegen 38,3, Danske, CaixaBank, mBank, BPER, Julius Bär und Talanx. ROIC liefert für Banken keine Brutto- und operative Marge. `providers.py` ließ dann still die Yahoo-Werte stehen (Bruttomarge 0 %, operative Marge 35–59 %). Die App hat dort keine Werte.

**Regel.** `NUR_ROIC` umfasst jetzt `free_cashflow`, `ev_ebitda`, `pb`, `roe`, `roa`, `gross_margin`, `operating_margin` und `current_ratio`. Alle liest die App aus denselben ROIC-Feldern (`bundleLight`). Ohne ROIC-Herkunft verwirft der Screener den Wert, und die Kennzahl zählt wie in der App nicht. Ausnahme: `net_debt_ebitda`, das die App selbst aus Nettoschulden und EBITDA rechnet.

**Tests.** `test_ts_bewertung`: Bankfall KeyCorp (Yahoo-Margen verworfen, ROIC-Renditen behalten, `net_debt_ebitda` unberührt). Alle Precompute-Testschritte OK.

## Sektor „Industrial services“ nicht mehr pauschal Energie (17.11.2026)

`sektor._SEKTOR_ALIAS` (und die App-Kopie in `valuation.ts`) machte alle 41 Titel von FactSet „Industrial services“ zu „Energy“. Damit liefen sie im Zyklik-Modell und mit Energie-Multiples; Waste Management bekam z. B. einen Fair Value von 0,32× Kurs. Neu gibt `normalisieren(sector, industry)` nur bei Energie-Branchen (oil…, gas, drilling, pipeline) „Energy“ zurück, sonst „Industrials“. Alle Aufrufer geben die Branche mit.

Messung am Universum vom 17.11.: 22 von 41 Titeln verlassen das Zyklik-Modell (20 → Qualität, 2 → Wachstumswende), 19 bleiben zyklisch (7 Energie, 12 über die Margenschwankung). Tests: `tests/test_sektor_industrial_services.py`, im Workflow `precompute-3tage`; das Muster ist mit der App identisch, per Test geprüft.

## 52-Wochen-Band: Aktiensplits herausgerechnet (17.11.2026)

**Befund (QA-Analyse 17.11.2026).** 10 Titel hatten den Kurs auf dem 52-Wochen-Tief und ein Hoch von über 3,5× Kurs: 7 in Japan (u. a. Mitsui Kinzoku 41×, Furukawa Electric 32×, Kioxia 13,6×), dazu Netflix (Hoch 1.157,50 bei Kurs 59,85 nach dem 10:1-Split), CSG und Swissquote. Ursache: Seit K52 (13.11.) entsteht das Band aus unbereinigten ROIC-Schlusskursen, damit Dividenden den Abstand zum Kurs nicht verfälschen. Splits wurden dabei aber auch nicht bereinigt. Das verfälschte Momentum, Momentum-Teilziel und 52-Wochen-Position.

**Regel.**
- `roic.kursband` liest dieselbe Reihe mit `close` und `adj_close`. Springt das Verhältnis `adj_close/close` zwischen zwei Handelstagen um mehr als 25 % (`SPLIT_SPRUNG`), gilt das als Split (Faktor = Verhältnissprung).
- Kurse vor dem Split werden durch den Faktor geteilt, auf die heutige Aktienbasis. Dividendenschritte (wenige Prozent) bleiben unbereinigt.
- Erkannte Splits stehen in der Zeile als `52w_split_adjusted` (`adj_close_ratio_step_v1`, Datum, Faktor).

**Grenzen.**
- Tage ohne `adj_close` gehen unbereinigt ein; ein Split in einer solchen Lücke wird nicht erkannt.
- Eine Sonderdividende über 25 % des Kurses würde als Split gewertet.
- Analystenziele nach einem Split sind nicht Teil dieser Änderung: Bei den japanischen Fällen liegt das Analystenziel teils 2–3× über dem Kurs. Das prüft der nächste Abgleich.

**Tests.** `tests/test_roic_52w.py`: 10:1-Split im Fenster, Dividenden kein Split, Zusammenlegung, fehlendes `adj_close`, Einlesen der jüngsten Tage. Die volle Zahl der betroffenen Titel zeigt der nächste Precompute (Feld `52w_split_adjusted`).

## 52-Wochen-Band nach Splits: Ersatz aus der Ergänzungsdatei (17.11.2026, zweiter Schritt)

**Befund nach dem Lauf vom 17.11. (19:27 UTC).** Die Split-Erkennung aus dem vorigen Abschnitt (`roic.kursband`, Sprung von `adj_close/close`) hat bei keinem Titel gegriffen (`52w_split_adjusted` 0×); die 10 bekannten Fälle standen unverändert im Universum. Vermutlich ist `adj_close` bei ROIC für diese Titel nicht split-bereinigt oder fehlt. Ohne ROIC-Zugang in der Analyse ließ sich das nicht weiter klären.

**Regel.**
- `ts_bewertung.band_nach_split` prüft die Splits der Ergänzungsdatei derselben Notierung (Yahoo, Datum und Verhältnis) über die letzten 365 Tage. Liegt dort einer, gilt das ROIC-Band nicht.
- Ersatz ist das split-bereinigte Yahoo-Band derselben Datei, wenn es höchstens 7 Tage alt ist und dessen Kurs auf 10 % zum Kurs der Zeile passt. Ein exakter Faktor 100 zwischen Pence und Pfund wird umgerechnet und vermerkt.
- Sonst bleibt das Band offen (`None`). Die Kennzeichnung steht in `52w_band` (`supplement_split_band_v1`, Splits, Quelle, Stand, Einheitenfaktor, Grund).
- Das Band ändert sich in Zeile und App-Eingang zugleich (Momentum, Momentum-Teilziel).

**Messung am Universum vom 17.11. (offline mit den echten Ergänzungsdateien).**
- 51 Titel haben einen Split oder eine Abspaltung in den letzten 365 Tagen; alle 51 bekommen das bereinigte Band.
- Rund 30 hatten vorher ein Hoch über dem 3-Fachen des Kurses, z. B. Mitsui Kinzoku 40,8×, Booking 35,6×, Furukawa Electric 32,2×, Netflix 19,4×, KLA 16,7×, Swissquote 14,6×, Kioxia 13,6×, ServiceNow 9,6×, Carvana 6,7×.
- Bei Abspaltungen (Honeywell, FedEx, Becton Dickinson, Comcast) ist die Änderung klein.

**Grenzen.** Yahoo führt auch Abspaltungsfaktoren als Split; das Band ist dann um die Abspaltung bereinigt. Ein Split ohne Eintrag in der Ergänzungsdatei wird nicht erkannt.

**Tests.** `test_ts_bewertung`: Ersatz, Split außerhalb des Fensters, ohne Ergänzungsdatei, veraltet, Kurs passt nicht, Band fehlt, Pence-Umrechnung.

## 52-Wochen-Band: Fenster 400 Tage, Widerspruch ohne Split (19.11.2026)

**Befund (Lauf 19.11.2026).** 50 Titel bekamen das bereinigte Band. Danach hatten noch 13 Titel ein Hoch über dem 3-Fachen des Kurses. 10 davon sind echte Kursstürze, Yahoo zeigt dasselbe Band (z. B. SanDisk, Alnylam, Alstom, Stellantis). Drei sind Fehler:
- Netflix: Split am 17.11.2025, nach 367 Tagen aus dem 365-Tage-Fenster gefallen. Das ROIC-Band umfasst 260 Handelstage, also etwas mehr als ein Kalenderjahr.
- Compass Group: ROIC-Band 27–2.527 durch gemischte Pence- und Pfund-Kurse, ohne Split.
- Keyence: Kurs 14.690 unter dem Yahoo-Tief 51.510, vermutlich ein ganz frischer Split, den Yahoo noch nicht führt. Die Kurse beider Quellen passen nicht zusammen; dieser Fall bleibt unverändert und offen benannt.

**Regel.**
- Das Split-Fenster umfasst 400 Tage (`SPLIT_FENSTER_TAGE`).
- Ohne Split: Weichen ROIC- und Yahoo-Band (gleiche Notierung, höchstens 7 Tage, Kurs auf 10 %) an einem Ende um mehr als 1,5× ab, gilt das engere der beiden Bänder, das den Kurs enthält. Enthält keines den Kurs, bleibt das Band offen. Kennzeichnung: `52w_band.conflict`.
- Offline am Universum vom 19.11. trifft die neue Regel 3 Titel: Compass und Netflix bekommen das Yahoo-Band, Rose Petroleum behält das ROIC-Band (dort ist das Yahoo-Band mit 0,03–3,95 fehlerhaft).

**Tests.** `test_ts_bewertung`: Compass, Rose, keines passt, kein Widerspruch, veraltete Datei, Netflix im 400-Tage-Fenster.

## Mehrjahresreihen bei gleicher Periode (20.11.2026, Fehlerbehebung)

**Fehler:** `applySupplement` löschte die ROIC-Reihen (`reihe_umsatz`, `reihe_ebitda`, `reihe_fcf`) und `umsatz_3j` immer, wenn der Jahresabschluss der Ergänzungsdatei übernommen wurde.
- Das betraf 1.315 von 1.341 Titeln, auch wenn es dasselbe Geschäftsjahr war.
- Bundle-Compare v6 vom 20.11.: Der EV-Block lieferte bei 49 von 50 Titeln 5 Geschäftsjahre; Ergänzungsdatei und ROIC hatten bei 49 von 49 Titeln dieselbe Periode.
- Folge: `terminal_growth` stand bei 1.330 Titeln auf „standard“ (2,5 %), nur 11 hatten `umsatz_3j`. Die Regeln „Endwachstum aus dem Dreijahres-Umsatz“ und „Dreijahreswachstum in der Modellwahl“ griffen fast nie, in App und Scanner gleich. Die Säulendiagramme der Einzelanalyse fehlten ebenfalls.

**Regel jetzt:**
- Jede Reihenzeile trägt den Stichtag der ROIC-Zeile (`ende`).
- Liegt der letzte Stichtag höchstens `SAME_PERIOD_DAYS` = 35 Tage vom übernommenen Abschluss entfernt, bleiben die Reihen. Kennzeichnung: `history_series_basis`.
- Bei einer neueren Periode oder einer Reihe ohne Stichtag werden sie gelöscht wie bisher. Sonst würde eine Reihe bis zum Vorjahr neben dem neuen Abschluss stehen.

**Grenze:** `phase_history` und `capital_return_period` werden weiter immer gelöscht. Ob sie bei gleicher Periode bleiben dürfen, ist eine eigene Methodenfrage (Lebenszyklus-Phase), noch offen.

**Wirkung:** Wird nach dem nächsten precompute gemessen (Zahl der Titel mit `umsatz_3j`, mit geändertem Endwachstum und mit geändertem Modell).

## Kennzahlen-Tabelle: SEC-Jahre vor ROIC (20.11.2026, Entscheidung des Nutzers)

**Messung `roic-jahre` (40 Titel, `limit=30`):** ROIC liefert höchstens 5 Geschäftsjahre (37×5, 1×4, 2×3; keine Lücken), auch auf Anfrage nicht mehr. Für US-Titel enthält `cf_sec_cashflow_history.json` operativen Cashflow und Capex bis 2018: 345 von 443 Titeln mit 8 Jahren; 275 mit 3 Jahren vor 2021.

**Pipeline:**
- `sec_revenue_history.py` liest den Jahresumsatz aus derselben companyfacts-Antwort; es entsteht keine zusätzliche SEC-Anfrage.
  - Ein Konzept je Titel, und zwar das erste, das den jüngsten Jahreszeitraum abdeckt. Reihenfolge: `Revenues`, dann ASC 606 ohne Steuern, dann `SalesRevenueNet`, dann ASC 606 mit Steuern, dann IFRS `Revenue`.
  - Nur Jahresberichte mit 330–400 Tagen Dauer, höchstens 8 Jahre alt. Je Stichtag zählt der neueste Bericht; widersprüchliche Werte im selben Bericht verwerfen den Stichtag.
- Titel ohne Umsatzreihe werden einmal neu abgerufen (`REVENUE_POLICY`); danach gilt der übliche 7-Tage-Takt.
- `sec_jahre_export.py` (daily-risk) schreibt je Universumstitel `daten/sec_jahre/<Notierung>.json` mit Umsatz und „operativer CF − Capex“ (nur us-gaap `PaymentsToAcquirePropertyPlantAndEquipment`).
  - Voraussetzung: gleiche `inputIdentity` und CIK, Abruf höchstens 14 Tage alt.
- Kein Score nutzt diese Daten.

**App (Regel):**
- Die Umsatzzeile wird nur um ältere SEC-Jahre verlängert, wenn SEC und ROIC in mindestens 2 überlappenden Jahren (Stichtag ± 35 Tage) jeweils höchstens 1 % auseinanderliegen. Sonst bleibt sie bei den ROIC-Jahren, und die Karte nennt den Grund.
- „Operativer CF − Capex (SEC)“ steht als eigene, gekennzeichnete Zeile. Das ist nicht der FCFF von ROIC.
- EBITDA, FCFF und Margen bleiben bei den ROIC-Jahren.

**Grenzen:**
- Nur US-Titel mit SEC-Daten.
- Der Umsatz kommt erst nach dem Nachabruf; gestaffelt durch das Abrufbudget, rund 300 Titel je Lauf.
- Weichen die Definitionen von SEC und ROIC ab (laut `SEC_UMSATZ.md` bei 29 von 360 Titeln über 5 %), wird nicht verlängert.

## Neueres Geschäftsjahr, Composite ohne Kennzahl, Finanzlage-Schwelle (20.11.2026)

- **Neueres Geschäftsjahr in der Kennzahlen-Tabelle:** Bringt die Ergänzungsdatei ein neueres Geschäftsjahr als ROIC, entfallen wie bisher die Rechenreihen (`reihe_*`, `umsatz_3j`). Die Anzeige-Reihe `jahresreihe` bleibt dagegen erhalten: Das neue Jahr kommt als eigene, kursive Spalte aus dem Abschluss dazu (Umsatz und EBITDA; FCFF offen), mit Hinweis `jahresreihe_hinweis`. Voraussetzung sind dieselbe Währung und ein positiver Umsatz; sonst entfällt die Reihe mit Grund.
  - Anlass: Micron, Ergänzungsdatei mit GJ 2026 (Stichtag 03.09.2026), ROIC bis 31.08.2025. Dort zeigte die Karte nur den Grund und keine Werte.
- **Composite ohne jede Kennzahl:** bleibt offen (`null`) statt des Platzhalters 50. Anlass: Anthropic am ersten Handelstag mit leerem ROIC-Block, angezeigt mit Composite 50 und Quantum 50. Quantum rechnet dann nur mit den übrigen Teilen oder bleibt ebenfalls offen. Das Kauf-Urteil behandelt einen offenen Composite wie bisher als 0, also kein „kauf“.
- **Finanzlage:** Ein Urteil gibt es erst ab `FINANZLAGE_MIN_KENNZAHLEN` = 5 bewerteten Kennzahlen (von 18). Vorher stand „Finanziell Solide“ bei 0 von 0.

## Frische der Marktwerte und EV/EBITDA zum aktuellen Kurs (21.11.2026, Entscheidungen des Nutzers nach dem QA-Lauf)

- **Marktwerte der Ergänzungsdatei** (Kurs, 52-Wochen-Band, Aktienzahl, Analystenziel, Beta): Maßgeblich ist der Kurszeitpunkt `quote_at` ≤ 4 Tage. Die Datei selbst darf wie bisher höchstens 7 Tage alt sein. Vorher galt zusätzlich ein Abruf ≤ 36 h. Weil fundamentals-daily nicht jeden Titel täglich abruft, rechneten etwa 700 Titel je nach Tageszeit anders: Die App hatte kein Band, eine andere Aktienzahl und ein anderes Analystenziel, der Scanner am Vorabend schon (QA K1 und E4). Ein älterer Yahoo-Kurs ersetzt weiterhin nie einen neueren ROIC-Kurs.
- **EV/EBITDA** = (Marktkapitalisierung + Nettoverschuldung) ÷ EBITDA zum aktuellen Kurs (`aktuelleMultiples`). Der ROIC-Wert zum Geschäftsjahresende bleibt als `ev_ebitda_year_end` erhalten; ohne Basis bleibt er mit `ev_ebitda_basis` stehen. Anlass: QA F2, 830 Titel; der Wert geht mit 40 % in die EV/EBITDA-Methode ein.
- **Wirkung auf Fair Value und Scanner:** wird nach dem nächsten precompute und QA-Lauf gemessen.

## Archiv der Jahreswerte (21.11.2026, Wunsch des Nutzers)

ROIC liefert höchstens 5 Geschäftsjahre. Mit jedem neuen Geschäftsjahr fällt das älteste weg; ab 2027 wäre etwa 2021 verloren. Die SEC-Reihe umfasst 8 Jahre. Beide Quellen werden deshalb archiviert:

- **ROIC** (`value_radar/roic_archiv.py`, `roic_annual_archive_v1`):
  - precompute schreibt die Jahreszeilen des EV-Blocks je Notierung nach `daten/roic_archiv/` (Umsatz, EBITDA, FCFF, Nettogewinn, EBIT; Berichtswährung).
  - Quelle sind die Rohblöcke, die precompute ohnehin holt; keine zusätzlichen Abrufe.
  - Es wird nie gelöscht. Spätere Anpassungen ersetzen den Wert; der alte bleibt mit Datum unter `frueher`.
  - Bei anderer ISIN oder Währung wird nichts eingetragen.
  - Veröffentlicht wird mit dem Universum (`publish_cf.py`); vorhandene Dateien bleiben bestehen.
- **SEC** (`sec_jahre_export.py`): Ältere Jahre bleiben in `daten/sec_jahre/` erhalten (`archiviert: true`), bei gleicher Identität, CIK und gleichem Umsatzkonzept. Der Ordner wird nicht mehr bei jedem Lauf gelöscht.
- **App:**
  - Die Kennzahlen-Tabelle zeigt Archivjahre vor dem ältesten ROIC-Jahr kursiv, mit Tooltip „ROIC-Archiv (zuletzt geliefert …)“.
  - Die SEC-Verlängerung prüft die Überlappung auch gegen Archivjahre.
  - Die Bewertung rechnet weiter nur mit den aktuellen Jahren.
- **Grenzen:**
  - Das Archiv beginnt mit dem ersten precompute nach dem Merge. Was ROIC bis dahin schon nicht mehr lieferte, ist nicht enthalten. Am 20.11. lieferte ROIC meist 2021–2025.
  - Titel, die precompute in einem Lauf nicht frisch abruft (Zeitbudget), werden erst beim nächsten Abruf ergänzt.

## Investitionsanteil der bereinigten EKR aus dem Jahresabschluss (22.11.2026, Entscheidung des Nutzers nach QA K1)
- **Befund:** Im QA-Lauf vom 22.11. wichen 317 Titel beim fairen KGV in der Profitabilitätsstufe ab. Die App rechnete immer mit dem Standard 35 %, weil ihr der operative Cashflow fehlte. Der Scanner nahm den operativen Cashflow ungeprüft von Yahoo und zog den ROIC-FCFF ab.
- **Neu (`capex_share_annual_v1`, `valuation.ts investitionsanteil`):**
  - Der Anteil ist Investitionen ÷ operativer Cashflow aus demselben geprüften Jahresabschluss der Ergänzungsdatei (`applySupplement`). App und Scanner nutzen denselben Code.
  - Die Grenzen 25–80 % bleiben.
  - Ohne Abschluss gilt der gekennzeichnete Standard 35 %.
  - Der Yahoo-Wert `operating_cashflow` aus `providers.py` fließt nicht mehr in die Bewertung.
- **Probelauf (offline, Universum 22.11.):**
  - Anteil aus dem Abschluss bei 1.168 von 1.342 Titeln.
  - Faires KGV im Scanner bei 133 Titeln anders.
  - Fair Value näherungsweise im Median −1,9 %, bei 20 Titeln mehr als 5 %.
  - Einzelheiten: `valueapp-cf/QA-EINZELANALYSE.md`, Abschnitt 12.

## US-Abstand im Fair Value: Messung und DCF-Diagnose (22.11.2026, Wunsch des Nutzers: erst messen)
**Messung** (Universum 22.11., Modell Qualität; Methode ÷ Kurs − 1, Median):

| Methode | USA (299) | Europa (308) | Japan (128) |
|---|---:|---:|---:|
| DCF | −33 % | −16 % | −10 % |
| begründetes KGV | −29 % | −23 % | −19 % |
| EV/EBITDA | −11 % | +11 % | +26 % |
| Analysten | +16 % | +15 % | +18 % |
| Upside des Fair Value | −11,9 % | +3,2 % | +5,6 % |

**Eingänge im Vergleich** (Median USA / Europa / Japan):
- risikoloser Zins 4,92 / 3,44 / 2,87 %; Endwachstum überall 2,5 %;
- Beta 0,86 / 0,76 / 0,48;
- Nettoschulden/EBITDA 1,6 / 0,9 / 0,2;
- KGV 26,8 / 24,2 / 18,3, faires KGV 17,6 / 15,0 / 13,5;
- EV/EBITDA 15,7 / 11,3 / 9,7 bei einer weltweit gleichen Branchentabelle als halbem Anker.

**Innerhalb gleicher KGV-Bänder** liegen US-Titel weiter etwa 10 Prozentpunkte unter Europa (KGV 15–25: −6 % gegen +4 %; KGV 25–40: −23 % gegen −14 %).

**Näherung ohne Einzeleingänge:** Ein einheitlicher Zins von 4,2 % hebt den US-DCF nur von −33 % auf etwa −26 % und senkt Japan auf etwa −27 %. Der Zins allein erklärt den Abstand also nicht.

**DCF-Diagnose (neu):**
- Der Scanner schreibt je Titel `score_diagnostics.dcf_inputs` mit diesen Feldern:
  - Cashflow-Basis und Quelle, Conversion;
  - Anfangs- und Endwachstum mit Quelle;
  - Zins, Beta, Eigenkapitalkosten, WACC vor Untergrenze, Untergrenze, verwendeter Satz und was ihn bindet (WACC, Untergrenze oder Mindestabstand zum Endwachstum);
  - Fremdkapitalanteil, Barwert der 10 Jahre, Barwert des Endwerts, Nettoschulden, Aktien;
  - bei fehlendem Wert der Grund.
- `valuation.ts dcfZerlegung` rechnet dabei unverändert. Geprüft: 20.000 Zufallsfälle gegen den bisherigen Code ergeben 0 Abweichungen.
- Nach dem nächsten Precompute folgt die genaue Zerlegung des US-Abstands; erst danach eine Methodenentscheidung.

## US-Abstand: Zerlegung mit der DCF-Diagnose (22.11.2026, nach dem Precompute 16:30 UTC)
**Daten:** `score_diagnostics.dcf_inputs` für alle 1.340 Titel, 808 mit DCF-Wert. Ausgewertet sind Qualitätsfirmen, deren DCF sich aus den Eingängen auf 1 % genau nachrechnen lässt: USA 248, Europa 250, Japan 89.

| Median | USA | Europa | Japan |
|---|---:|---:|---:|
| DCF ÷ Kurs − 1 | −48 % | −27 % | −15 % |
| Kapitalkosten r | 8,9 % | 7,5 % | 7,0 % |
| risikoloser Zins | 4,9 % | 3,4 % | 2,9 % |
| Beta | 0,86 | 0,75 | 0,49 |
| FCF-Rendite (Startwert ÷ Börsenwert) | 3,8 % | 5,0 % | 3,8 % |
| Nettoschulden ÷ Börsenwert | 0,10 | 0,11 | −0,02 |
| Anfangswachstum / Endwachstum | 7,3 % / 2,5 % | 4,0 % / 2,5 % | 5,2 % / 2,5 % |
| Satz gebunden an Untergrenze „Zins + 4 %“ | 138 von 248 | 179 von 250 | 21 von 89 |

**Kontrafaktisch:** Für die US-Titel wird jeweils ein Eingang auf den Europa-Median gesetzt und der DCF nachgerechnet; der Ausgangswert ist −48 %.

| Eingang auf Europa-Median gesetzt | DCF ÷ Kurs − 1 | Wirkung |
|---|---:|---:|
| Kapitalkosten (7,5 % statt 8,9 %) | −22 % | +26 Pp |
| FCF-Rendite (5,0 % statt 3,8 %) | −26 % | +23 Pp |
| Endwachstum | −45 % | +3 Pp |
| Nettoschulden | −46 % | +2 Pp |
| Anfangswachstum (USA höher) | −54 % | −6 Pp |
| alle fünf zusammen | −2 % | |

**Deutung:**
- **Zins, etwa die Hälfte des Abstands:** Der US-Zins liegt 1,5 Punkte höher, das Endwachstum ist überall gleich. Die Inflationserwartungen unterscheiden sich nach Marktdaten nur um etwa 0,3–0,5 Punkte. Der Abstand kommt also überwiegend aus höheren realen Zinsen; ein Abschlag ist insoweit begründet.
- **Marktniveau, die andere Hälfte:** Der US-Markt bezahlt mehr pro Euro freiem Cashflow (FCF-Rendite 3,8 % statt 5,0 %). Unser DCF mit 10 Jahren und gedeckeltem Wachstum bildet das nicht ab und nennt die Titel teuer. Das ist eine Bewertungshaltung, kein Rechenfehler.

**Entscheidung des Nutzers (22.11.2026): erst den Vorwärtstest abwarten.** Die Methode bleibt unverändert. Der Vorwärtstest zeigt die Wertung jetzt je Region (valueapp-cf, `forwardNachRegion`). Sind die US-Fair-Values nach drei Monaten systematisch zu niedrig, wird mit diesen Zahlen neu entschieden. Mögliche Wege dann: Endwachstum an die Inflationserwartung koppeln (geschätzt +5 bis +8 Pp) oder die Untergrenze der Kapitalkosten senken.

**Nebenbefund, geprüft am 22.11.2026:** Bei 64 Titeln ist der DCF offen, weil die Nettoschulden den Unternehmenswert übersteigen. Datenfehler gab es keine; meist ist der DCF-Unternehmenswert zu klein.

| Gruppe | Anzahl | Folge |
|---|---|---|
| Finanzmodell | 24 | eigener Grund, ohne Wirkung |
| Gewinnknick | 9 | neue Sperre |
| Finanzsparte | 7 | neue Sperre |
| Niedrige Conversion | 9 | unverändert |
| Leasing und Konzessionen | 5 | US-Leasing wird gemessen |
| Echt hoch verschuldet (Charter) | 1 | unverändert |
| Übrige | 9 | unverändert |

Regeln, Messung und Grenzen stehen in valueapp-cf `BEWERTUNG-RISIKODATEN.md`, Abschnitt „DCF offen bei Gewinnknick, Finanzsparte und im Finanzmodell“. Kopien hier: `src/lib/valuation.ts` (`dcfSperre`), `cash-conversion.ts` (`gewinnKnick`), `finanzsparte.ts` (neu), `evaluation.ts`.

Probelauf auf main: Universumsweit 27 Titel mit Gewinnknick und 15 mit Finanzsparte. 6 Fair Values ändern sich, weil der DCF im Kern war: Porsche AG +3,6 %, Mazda +22,7 %, Subaru +7,0 %, Carrefour +29,1 %, STMicro +21,5 %, Tesla +40,6 % (Näherung).

US-Leasing: Unter US-GAAP mindert die Miete den operativen Cashflow, „Total Debt“ (Yahoo) enthält die Mietverpflichtungen aber zusätzlich (MGM 31 Mrd $). Das zählt doppelt. Die Wirkung wird vor einer Methodenänderung gemessen (Entscheidung des Nutzers).

## US-Leasing aus den Nettoschulden der Bewertung (23.11.2026)
- **Messung** (`us-leasing-messung`, 416 US-Titel): Total Debt enthält das Operating-Leasing bei 195, bei 77 nicht, 144 nicht prüfbar. Ohne Leasing steigt der DCF je Titel im Median um 2,1 %, bei 19 Titeln um mehr als 10 %. DCF/Kurs im Median 0,556 → 0,573, also kaum Einfluss auf den US-Abstand.
- **Regel** (Entscheidung des Nutzers): `fundamental_export/operating_lease.py` schreibt den Block `operating_lease` (Methode `us_operating_lease_v1`) in die Ergänzungsdatei, aus derselben SEC-Antwort wie der Jahresabschluss, ohne zusätzlichen Abruf. Die App rechnet nur bei belegtem „enthalten“ ohne Leasing (`applyOperatingLease`); der Risikoscore behält es. Details: valueapp-cf `BEWERTUNG-RISIKODATEN.md`.
- **Wirksam:** nach dem nächsten `fundamentals-daily` (je Titel beim Neuabruf) und `precompute-3tage`.
- **Tests:** `fundamental_export/test_operating_lease.py` (im Workflow `fundamentals-daily`), App `tests/operating-lease.test.mjs`.

## Archiv der Kennzahlen je Aktie (26.11.2026, Entscheidung des Nutzers)
- **Messung** (`daten/fundamentals`, 1.751 Dateien): Der Block `per_share` hat bei 1.553 Titeln 4 Geschäftsjahre mit Gewinn je Aktie, bei 81 Titeln 3. 107 Dateien haben noch keinen Block. Das älteste Jahr ist bei 1.180 Titeln 2022 und bei 447 Titeln 2023. Yahoo liefert nur vier Geschäftsjahre, ROIC in unserem Tarif höchstens fünf.
- **Regel** (`per_share_archivieren`, Methode `per_share_archive_v1`): Jahre aus der bisherigen Datei, die Yahoo nicht mehr liefert, bleiben erhalten.
  - Sie tragen `herkunft: 'archiv'` und `zuletzt_geliefert`, das Datum der letzten echten Lieferung.
  - Gelieferte Jahre tragen `herkunft: 'yahoo'`. Liefert Yahoo einen Stichtag erneut, gilt der neue Wert.
  - Übernommen wird nur bei gleicher Notierung (`symbol`, `yahoo_symbol`) und gleicher Methode, sonst verworfen mit Eintrag in `issues`.
  - Schlägt der Abruf fehl, bleibt der bisherige Block.
  - Es wird nie gelöscht.
- **App** (`kennzahlen-je-aktie.ts`): prüft die Herkunft je Jahr. Unbekannte Herkunft oder ein Archivjahr ohne Lieferdatum wird verworfen und gezählt. Archivjahre stehen mit Lieferdatum im Hinweis unter der Tabelle. Gewinnwachstum nur zwischen direkt aufeinanderfolgenden Geschäftsjahren. Höchstens 20 Jahre.
- **Grenze:** Das Archiv füllt keine Vergangenheit auf. Es verhindert nur, dass Jahre wegfallen; die Reihe wächst ab jetzt um ein Jahr je Geschäftsjahr. Ältere Jahre brauchen eine eigene Quelle: SEC für US-Titel, EDINET für Japan; beide folgen als eigene PRs.
- **Probelauf** auf einer Kopie von main (ADI, KO, IMO, echter Yahoo-Abruf): je 4 Jahre mit `herkunft: 'yahoo'`, kein Archivjahr, kein Fehler. Das erste Archivjahr entsteht, sobald Yahoo ein neues Geschäftsjahr liefert und 2022 dafür wegfällt.
- **Tests:** `fundamental_export/test_per_share.py` (Workflow `fundamentals-daily`): Archivjahr mit Datum, Weitergabe über mehrere Läufe, andere Notierung oder Methode, fehlgeschlagener Abruf. Ergebnis: 45 Tests in `test_per_share.py` und `test_export_fundamentals.py`.

## Kennzahlen je Aktie: ältere US-Jahre aus SEC (27.11.2026, Entscheidung des Nutzers)
- **Ziel:** Gewinn je Aktie, Gewinn, KGV, KBV, Graham-Zahl und Dividende für US-Titel vor dem ältesten Yahoo-Jahr (meist 2022). Betrifft 483 Titel mit US-ISIN. XBRL-Daten gibt es etwa ab Geschäftsjahr 2009–2011, gespeichert werden höchstens 20 Jahre (`SEC_PS_MAX_JAHRE`).
- **Quelle:** dieselbe SEC-companyfacts-Antwort, die `collect` schon für den Jahresabschluss lädt. Es gibt keinen zusätzlichen Abruf, die Prüfsumme (`sha256`) steht im Block `per_share.sec`.
- **Gemessen vorab** (`daten/fundamentals`, Stand main): Der Yahoo-Kurs ist split-bereinigt, nicht dividendenbereinigt. NVDA stand am 31.01.2023 bei rund 195 $, Yahoo zeigt 19,54 $. Auch Gewinn je Aktie und Aktienzahl sind bei Yahoo rückwirkend umgerechnet (NVDA GJ 2023: 0,174 statt 1,74). Die bisherige App-Fußnote „Kurse unbereinigt“ war deshalb missverständlich; sie ist korrigiert.
- **Regel** (`sec_jahre_je_aktie`, Methode `sec_annual_per_share_v1`):
  - Nur US-GAAP-10-K und 10-K/A mit gültiger Accession. Flussgrößen (Gewinn, Gewinn je Aktie) nur mit Jahresdauer (330–400 Tage). Tags: `EarningsPerShareDiluted`, `NetIncomeLoss`, `StockholdersEquity`, `CommonStockSharesOutstanding`.
  - Je Stichtag gilt die zuletzt eingereichte Zahl (Anpassungen späterer 10-K). Gewinn je Aktie und Aktienzahl werden mit allen Yahoo-Splits nach dem Einreichungsdatum auf die heutige Aktienbasis gebracht, Abspaltungen seit 29.12.2026 ab dem Stichtag (`abspaltung_stichtag_v1`). Gewinn und Eigenkapital bleiben unverändert.
  - Abschluss und Notierung müssen in USD sein, die CIK muss passen.
  - **Abgleich Pflicht:** In mindestens einem Jahr, das auch Yahoo liefert, darf der Gewinn je Aktie höchstens 2 % abweichen (`SEC_PS_TOLERANZ`). Stichtage dürfen dabei bis 7 Tage auseinanderliegen (52/53-Wochen-Jahre). Gibt es kein Abgleichsjahr oder ein unerklärt abweichendes Jahr (seit 29.12.2026, siehe `jahr_stimmig_v1`), wird der ganze SEC-Block verworfen und der Grund steht in `per_share.sec_status`.
  - SEC ergänzt nur Jahre vor dem ältesten Yahoo-Jahr. Ein früher von Yahoo geliefertes Archivjahr hat Vorrang vor SEC. Fällt der SEC-Abruf aus, bleiben die SEC-Jahre samt Block erhalten.
  - Kurs am Stichtag (höchstens 7 Tage davor) und Dividenden im Geschäftsjahr aus der Yahoo-Kurshistorie, jetzt 20 statt 6 Jahre. Die Dividende bleibt offen, wenn die Kurshistorie das Geschäftsjahr nicht ganz abdeckt.
- **App:** prüft Block (Methode, Prüfsumme, Abgleich ≥ 1 Jahr, ≤ 2 %) und je Jahr USD, Accession, SEC-Adresse und Split-Faktor. Ältere Jahre erscheinen als zusätzliche Spalten vor der ROIC-Reihe, nur in den Zeilen je Aktie, kursiv mit Accession.
- **Verzerrung:** Der Abgleich prüft nur die Jahre, die es auch bei Yahoo gibt. Ein Fehler, der nur ältere Jahre betrifft (etwa ein Split, den Yahoo nicht kennt), fällt dabei nicht auf. Gewinn und Eigenkapital sind davon nicht betroffen, Gewinn je Aktie, KGV und KBV schon. Titel, die nicht mehr notiert sind, fehlen ganz, weil das Universum nur heutige Titel enthält. Die lange Reihe zeigt also nur Überlebende.
- **Probelauf:** hier nicht möglich, weil `SEC_USER_AGENT` nur im Workflow liegt. Geprüft ist mit synthetischen companyfacts nach dem Muster von NVDA: Split 4:1 (2021) und 10:1 (2024), Original und angepasster 10-K. Messung nach dem ersten `fundamentals-daily`-Lauf: Zahl der Titel mit SEC-Jahren, ältestes Jahr, Gründe in `sec_status`.
- **Tests:** `fundamental_export/test_sec_je_aktie.py` mit 10 Fällen im Workflow `fundamentals-daily`; zusammen mit den übrigen Workflow-Tests 82 grün.

## EBITDA vor den ROIC-Jahren aus SEC (27.11.2026, Entscheidung des Nutzers: nur EBITDA ableiten)
- **Ziel:** Die EBITDA-Zeile der Kennzahlen-Tabelle für US-Titel so weit zurück wie der Umsatz (8 Jahre, bis etwa 2018). FCFF bleibt bei ROIC, weil SEC keine gleich definierte Größe hat. Die eigene Zeile „Operativer CF − Capex (SEC)“ bleibt.
- **Regel** (`sec_ebitda_history.py`, Methode `sec-annual-ebitda-v1`):
  - EBITDA = `OperatingIncomeLoss` + Abschreibungen. Für die Abschreibungen gilt das erste Konzept aus `DepreciationDepletionAndAmortization`, `DepreciationAndAmortization`, `DepreciationAmortizationAndAccretionNet`, das den jüngsten Stichtag abdeckt; ein Konzept je Titel.
  - Beide Bestandteile müssen aus demselben 10-K (Accession) und demselben Zeitraum stammen (330–400 Tage).
  - Je Stichtag gilt der neueste Bericht. Ein Widerspruch oder negative Abschreibungen im neuesten Bericht verwerfen den Stichtag, ohne Rückfall auf ältere Berichte.
- **Abruf:** dieselbe companyfacts-Antwort wie Umsatz und Cashflow (`sec_cashflow_history.py`), kein zusätzlicher Abruf. Neue Richtlinie `EBITDA_POLICY`: Titel ohne EBITDA werden einmal neu geholt.
- **Export** in `daten/sec_jahre/<Notierung>.json` als `ebitda` (Wert, operativ, Abschreibungen, Konzept, Accession). Ältere Jahre bleiben wie beim Umsatz erhalten (`behalten`).
- **App:** übernimmt die Werte nur bei mindestens 2 überlappenden Jahren mit höchstens 5 % Abweichung zu ROIC (`SEC_EBITDA_MAX_DIFF`). Beim Umsatz gilt 1 %; ROIC kann die Abschreibungen anders abgrenzen. Werte kursiv und als abgeleitet gekennzeichnet; EBITDA-Marge nur, wo Umsatz und EBITDA beide verlängert sind.
- **Verzerrung:** Die Abschreibungen aus der Kapitalflussrechnung können Wertminderungen oder Abschreibungen auf aktivierte Kosten enthalten. Das EBITDA fiele dann höher aus. Der Abgleich mit ROIC in den gemeinsamen Jahren fängt systematische Unterschiede ab, einzelne Sonderjahre vor ROIC nicht.
- **Probelauf:** hier nicht möglich (`SEC_USER_AGENT` nur im Workflow). Messung nach dem ersten `daily-risk`-Lauf: Titel mit EBITDA, Anteil innerhalb der 5-%-Grenze, Verteilung der Abweichungen.
- **Tests:** `test_sec_ebitda_history.py` mit 6 Fällen, läuft im Workflow über `test_sec*.py` mit; alle 126 SEC-Tests grün.

## 28.11.2026 · Ein Stand für alle (App)
Die App zeigt in Einzelanalyse und Portfolio jetzt Fair Value, Einstieg, 12M-Ziel und Methoden aus dem Scannerlauf (`cf_universum.json`) statt einer Live-Rechnung. So stimmen Startseite, Scanner und Einzelanalyse überein (vorher z. B. Socionext 1.463 gegen rund 1.130 JPY).
- Die App prüft die Zeile beim Lesen erneut: Methode `ts-evaluate-v1`, gleiche Notierung, ISIN und Währung, höchstens 36 h alt, Wertebereiche, Nachrechnung des Fair Value aus Kernmethoden × Gewichten (Toleranz 2 %).
- Die Pipeline übernimmt die App-Kopien `src/lib/scanner-stand.ts`, `evaluation.ts` und `valuation.ts` (`METHODEN_HERKUNFT` exportiert).
- Der Scanner ruft `evaluateStock` ohne Scannerzeile auf. Sein Rechenweg und seine Ergebnisse bleiben unverändert.
- Messung 28.11.2026: 1.323 von 1.342 Zeilen bestehen die Prüfung. 17 haben keinen Fair Value, 2 keine Notierung.
- Details und Grenzen stehen in `valueapp-cf/FORTSCHRITT.md`.

## 28.11.2026 · Operating-Leasing: Einordnung muss die Gesamtschulden erklären (Entscheidung des Nutzers)
Bisher galt Leasing als in „Total Debt“ enthalten, sobald „Total Debt“ näher an Finanzschulden + Leasing lag als an den Finanzschulden allein. Das passte auch dann, wenn ein großer Rest ungeklärt blieb. Beispiel Invesco: Total Debt 9,78 Mrd $, Finanzschulden 1,83, Leasing 0,41, Rest 7,55 Mrd $, vermutlich Schulden konsolidierter Fonds.

**Neue Regel** (`operating_lease.ERKLAER_ANTEIL = 0,5`, App `LEASE_ERKLAER_ANTEIL`): Der Rest der gewählten Einordnung darf höchstens halb so groß sein wie das Leasing. Sonst bleibt die Einordnung offen, mit Grund „Gesamtschulden durch Finanzschulden und Leasing nicht erklärt“, und die Bewertung rechnet mit Leasing (wie vor dem 23.11.). Die App prüft das beim Lesen selbst nach. Das gilt auch für Dateien, die noch nach der alten Regel als „enthalten“ eingestuft sind.

**Begründung der Schwelle:** Ist der ungeklärte Rest größer als das halbe Leasing, kann das Leasing die Lücke nicht belegen. Dann ist die Zuordnung der Gesamtschulden selbst unklar (anderes SEC-Tag, Fondsschulden, Finanzierungstochter).

**Messung** (Ergänzungsdateien vom 28.11.2026):
- Von 228 „enthalten“ bleiben 175. 53 werden offen.
- Unter den 53 sind 12 Finanzwerte (dort keine Wirkung) und 41 andere.
- Bei den 41 anderen steht EV/EBITDA 36-mal im Kern des Fair Value, DCF 7-mal.
- Das Leasing je Aktie beträgt im Median 0,9 % des Kurses. Größte Fälle: American Airlines 82 %, United 17 %, Charter 8 %, Target 5 %.

**Grenzen:**
- Die Schwelle ist begründet, aber nicht kalibriert.
- Bei den 53 Titeln kann das Leasing doppelt zählen, wenn es tatsächlich enthalten ist. Das entspricht dem Stand vor dem 23.11. und ist konservativ: Der Fair Value wird eher zu niedrig.
- Ursache des Rests je Titel noch nicht geprüft (Aufwand mittel). Bei Nucor, Domino's und Ball ist das gefundene SEC-Schulden-Tag auffällig klein.

**Tests:** neue Fälle in `fundamental_export/test_operating_lease.py` (Invesco, Grenze) und in `valueapp-cf/tests/operating-lease.test.mjs`.

## 28.11.2026 · Umsatzkonsens und Konsensverlauf (Modul „Eigene Schätzung“, Schritt 1)
Der Export speichert je Titel den Block `revenue_estimates` (`consensus_revenue_trend_0y_1y_v1`). Er stammt aus demselben Yahoo-Abruf wie der Gewinnkonsens (earningsTrend), daher ohne zusätzliche Anfrage. Inhalt je Geschäftsjahr (laufendes und nächstes):
- Umsatzkonsens: Mittel, tief, hoch, Zahl der Analysten, Vorjahresumsatz.
- Gewinnkonsens je Aktie: heute, vor 30 und vor 90 Tagen.

`usable=False` mit Grund, wenn Währung oder Geschäftsjahresende fehlen, ein Mittelwert fehlt, Werte nicht positiv sind oder das Mittel außerhalb von tief bis hoch liegt. Nur Anzeige (scoreContribution 0).

**Probelauf** 28.11.2026: ADI, SAP und Toyota nutzbar. Bei Toyota passt der Vorjahresumsatz von Yahoo (18,3 Bio. JPY) nicht zum Konsens (54,2 Bio. JPY). Die App gleicht ihn deshalb gegen den berichteten Jahresumsatz ab und verwirft ihn bei Abweichung.

## 29.11.2026 · Stetige Methodengewichtung im Fair Value (`fv_stetig_v1`, Entscheidung des Nutzers)

**Problem:** Eine Methode zählte ganz oder gar nicht. Sie fiel heraus unter 0,25 × bzw. über 4 × Kurs (Zykliker 0,12 / 5) und bei mehr als Faktor 2 vom Median der Methoden. Kleinste Änderungen an einer Kante kippten so den Fair Value.
- **Mondelez** sprang ohne neue Daten von 61,36 über 42,01 auf 61,38 $ (27.–29.11.). Der DCF lag mit 16,90–16,95 genau an der Kante 0,25 × 67,77 = 16,94; dadurch verschob sich der Median, und das begründete KGV fiel abwechselnd hinein und heraus.
- **Gemessen über 9 Tage:** 86 von 107 Sprüngen ≥ 10 % kamen nur aus solchen Wechseln.

**Neue Regel** (`methodenFaktoren`, Konstanten in `valuation.ts`): Jede Methode bekommt einen Faktor von 0 bis 1. Das wirksame Gewicht ist Grundgewicht × Faktor.

| Teil | volles Gewicht | gleitend auf 0 | Begründung |
|---|---|---|---|
| Kursband | 0,35 × bis 2,86 × Kurs (`FV_BAND_VOLL` 1,4) | an 0,25 × bzw. 4 × Kurs (alte Kante) | gleiche äußere Grenze wie bisher, aber ohne Sprung |
| Abstand zum Median | bis Faktor 1,5 (`FV_MEDIAN_VOLL`) | bei Faktor 3 (`FV_MEDIAN_NULL`) | bisher harte Kante bei 2; jetzt liegt 2 mitten im Übergang |
| Median | über **alle** Methoden | – | Die Menge ist fest, deshalb ändert sich der Median stetig. Zur Wahl standen der Median über die Methoden im Kursband und ein gewichteter geometrischer Mittelwert; beide sprangen in der Simulation häufiger (9 bzw. 21 Sprünge ohne neue Daten gegen 5). |
| Analystenziel | nur Kursband | – | Anker wie bisher |

Der Verlauf zwischen voll und null ist linear im Logarithmus. Verlässlichkeit, Konfidenz und Spanne zählen nur Methoden mit mindestens halbem Gewicht (vergleichbar mit dem bisherigen Kern).

**Streuung:** Liegt der höchste Methodenwert ohne Analystenziel mindestens beim 4-Fachen des niedrigsten (`FV_STREUUNG_WARNUNG`), zeigt die App den Hinweis „Methoden widersprechen sich“, und das Urteil ist höchstens „beobachten“ (Entscheidung des Nutzers). Gemessen am 29.11.: 212 von 1.337 Titeln; das Urteil „kauf“ fällt bei 6 davon weg.

**Weitere Änderungen:**
- **Scannerzeile:** Sie speichert jetzt die wirksamen Gewichte (`fv_methods.weights`) sowie `fv_streuung` und `fv_streuung_warnung`.
- **Folgerechnungen:** Nachrechnung in der App, Bewertungsrisiko, QA-Prüfung F5 und KI-Erklärung nutzen die wirksamen Gewichte (`wirksamesGewicht`).
- **Änderungsliste:**
  - „Rechenweg geändert“ erscheint nur noch, wenn sich der Code geändert hat **und** bei diesem Titel Methodenwerte (±2 %) oder wirksame Gewichte (±0,005) geändert haben, ohne neuen Abschluss, neuen Konsens oder Datenkorrektur. Vorher stand der Grund bei allen 34 Einträgen vom 28./29.11., weil irgendeine geteilte Datei geändert war.
  - Der Text zum Methodenwechsel nennt die neue Regel.

**Messung mit dem echten Code** auf den gespeicherten Methodenwerten der letzten 10 Scannerläufe (11.958 Tagespaare):

| | vorher | stetig |
|---|---|---|
| Sprünge ≥ 10 % insgesamt | 150 | 95 |
| davon ohne neue Daten (Methodenwerte ±2 %, Kurs ±3 %, 9.600 Paare) | 34 | 6 |

- **Einmalige Wirkung:** Der Fair Value ändert sich bei 165 von 1.325 Titeln um mindestens 10 %, etwa Mondelez 61,38 → 44,82 $, Welltower 91,82 → 131,39 $, LSEG 115,92 → 80,02 £. ADI bleibt bei 554,27 $.
- **Die übrigen Sprünge** kommen von echten neuen Daten (Abschlüsse, Konsens, Kurs).

**Grenzen:**
- Die Schwellen (1,4; 1,5; 3; 4) sind begründet, aber nicht kalibriert.
- Liegen Methoden weit auseinander, bleibt der Fair Value unsicher, auch wenn er nun stetig ist. Deshalb gibt es den Hinweis zur Streuung.

**Tests:** `valueapp-cf/tests/fv-stetig.test.mjs` (5 Fälle, darunter Mondelez an drei Tagen und die Stetigkeit an beiden Kanten), neuer Fall in `aenderungen/test_aenderungen.py`.

## 29.11.2026 · Ausreißer einzelner Methoden (`methoden_ausreisser_v1`, Entscheidung des Nutzers)

**Messung vorab** (Universum 29.11.): Bei 212 von 1.337 Titeln lag der höchste Methodenwert ohne Analystenziel mindestens beim 4-Fachen des niedrigsten, bei 59 sogar beim 10-Fachen oder mehr. Fast immer fiel eine Methode weit nach **unten**, auf rund 15 % des Kurses:

| Ausreißer | Anzahl (davon ab 10-fach) | Ursache |
|---|---|---|
| Begründetes KGV | 48 (19) | Gewinn eingebrochen, heutiges KGV 226–4.240 (Swatch, Kering, STMicro, CoStar) |
| DCF | 48 (15) | Nettoschulden 70–100 % des Unternehmenswerts (Kroger, Grifols, Hitachi Construction); Endwachstum oft 0 % |
| Kurs-Buchwert | 47 (10) | fester Ziel-KBV, passt nicht zu kapitalleichten Firmen (Datadog) |
| Ertragskraft | 37 | ohne Wachstum, vor allem japanische Zykliker |
| EV/EBITDA | 32 | Branchen-Multiple bei niedriger Marge |

**Neue Regeln** (Konstanten in `valuation.ts`):
- **Begründetes KGV offen bei Gewinneinbruch:** heutiges KGV über 60 (`KGV_GEWINNEINBRUCH`), Grund in der Einzelanalyse. Ein fast leerer Gewinn × faires KGV ist keine Bewertungsbasis. Das Forward-KGV bleibt.
- **DCF offen bei hohem Hebel:** Nettoschulden über 70 % des Unternehmenswerts (`DCF_HEBEL_MAX`), Grund in der Einzelanalyse. Dann hängt der Wert je Aktie fast nur an den Schulden.

**Verworfen nach Messung:** ein fairer KBV aus der Eigenkapitalrendite, (EKR − g) ÷ (Eigenkapitalkosten − g); für Zykliker als Mehrjahresmittel. Er behob Einzelfälle (Cboe, Ameriprise), rückte den KBV aber im Schnitt weiter von den übrigen Methoden weg:
- Finanzwerte: typischer Abstand 1,47 → 1,67-fach.
- Zykliker: 1,63 → 2,01-fach; mehr als Faktor 3 entfernt 36 → 74 Titel.
- Zudem hätten sich 336 Fair Values um mindestens 10 % verschoben.
Eine bessere KBV-Methode ist offen.

**Verzerrung:** Die Regeln entfernen einen sehr niedrigen Wert. Unter der stetigen Gewichtung hatte dieser aber meist schon kein Gewicht mehr (über Faktor 3 vom Median). Deshalb ändern sich nur 21 Fair Values um mindestens 10 %. Die Streuungswarnung wird dagegen ehrlicher: Sie meldet nicht mehr Titel, deren einziger Widerspruch eine sinnlose Methode war.

**Wirkung** (gespeicherte Methodenwerte vom 29.11., echte Gewichtung):
- Streuungswarnung (ab dem 4-Fachen): 212 → 171 Titel.
- Extremfälle ab dem 10-Fachen: 59 → 31.
- Bei 33 Titeln bleibt nur eine Bewertungsmethode plus Analystenziel; ihre Verlässlichkeit ist dann ehrlich niedrig.
- Fair Value ±10 %: 21 Titel.

**Offen:** Ertragskraft bei japanischen Zyklikern, EV/EBITDA bei niedriger Marge, KBV bei kapitalleichten Firmen. Jeweils erst messen, dann entscheiden.

**Tests:** `valueapp-cf/tests/methoden-ausreisser.test.mjs` und ein neuer Fall in `tests/dcf-zerlegung.test.mjs`; der Referenztest des DCF kennt die Hebel-Regel.

## 29.11.2026 · Verlässlichkeit aus den eigenen Methoden (Entscheidung des Nutzers)

**Messung vorab** (Universum 29.11., mit stetiger Gewichtung und Ausreißer-Regeln nachgerechnet): 430 Titel „niedrig“.

| Grund | Anzahl |
|---|---|
| Analystenziel weit über den eigenen Methoden (Median das 2,9-Fache), die eigenen Methoden aber einig | rund 225 |
| Unternehmensphase Verlustjahr bzw. Hyperwachstum (Regel setzt immer „niedrig“) | 137 |
| eigene Methoden uneinig | rund 106 |
| kein Fair Value | 17 |

**Neue Regel** (`fvVerlaesslichkeit`):
- Die Spanne der Verlässlichkeit zählt nur die eigenen tragenden Methoden (Gewichtsfaktor ≥ 0,5). Das Analystenziel zählt als Anker für die Anzahl, nicht für die Spanne.
- Die Schwellen bleiben gleich: hoch ab 3 Methoden und Spanne ≤ 35 %; mittel ab 2 Methoden und Spanne ≤ 90 % oder bei einer eigenen Methode mit Anker; gedeckelt höchstens mittel.
- Der Abstand des Analystenziels (`analyst_abstand`, Analystenziel ÷ Median der eigenen Methoden) erscheint ab dem 2-Fachen bzw. der Hälfte als eigener Hinweis.
- `spread_pct` bleibt unverändert, weil der Quantum-Score ihn nutzt.

**Begründung:** Die Verlässlichkeit soll sagen, wie gut das eigene Modell in sich übereinstimmt. Ein Analystenziel weit darüber zeigt, dass Markt und Modell den Titel sehr unterschiedlich sehen. Das ist wichtig, aber eine andere Aussage und wird deshalb getrennt gezeigt.

**Verzerrung:** Titel, bei denen die Analysten viel höher liegen (oft Wachstumswerte), gelten jetzt häufiger als verlässlich, obwohl der Markt anders urteilt. Deshalb steht der Hinweis gut sichtbar in der Einzelanalyse.

**Wirkung:** „niedrig“ 430 → 245, „mittel“ 733, „hoch“ 130 → 347; Hinweis zum Analystenabstand bei 245 Titeln.

**Weiter „niedrig“:** 137 wegen der Unternehmensphase (Regel auf Wunsch unverändert), 106 mit uneinigen eigenen Methoden, 2 mit zu wenigen Methoden. Für diese Titel ist „niedrig“ die ehrliche Angabe.

**Tests:** `valueapp-cf/tests/verlaesslichkeit.test.mjs`.

## 29.11.2026 · Unternehmensphase: höchstens „mittel“ statt pauschal „niedrig“ (Entscheidung des Nutzers)

**Wo die Phase wirkt (gemessen 29.11.):**
- **Methodenwahl, bleibt:** Bei Hyperwachstum oder steigender Marge mit positivem Konsens-Gewinn rechnet der Fair Value mit dem erwarteten Gewinn (Forward-KGV, Forward-Mix), 40 Titel. In allen anderen Phasen sind die Gewichte gleich dem Standard; bei Banken und Zyklikern spielt die Phase keine Rolle.
- **Verlässlichkeit, geändert:** Bisher setzte die Phase bei 137 Titeln (Verlustjahr 61, Hyperwachstum 76) pauschal „niedrig“, auch wenn die eigenen Methoden übereinstimmten. Jetzt gilt höchstens „mittel“ (`PHASE_HOECHSTENS_MITTEL`), mit Hinweis in der Einzelanalyse. Uneinige Methoden bleiben „niedrig“.
- **Bezeichnung:** „Aufbau / Verluste“ heißt jetzt „Verlust im letzten Geschäftsjahr“, weil die Phase genau das misst. Die interne Kennung `startup` bleibt, damit Daten und Änderungsliste stimmig bleiben.

**Verzerrung:** Titel im Verlustjahr oder in starkem Wachstum können jetzt „mittel“ zeigen. Der Hinweis zur Phase bleibt sichtbar, und „hoch“ ist dort ausgeschlossen.

**Wirkung zusammen mit stetiger Gewichtung, Ausreißer-Regeln und Verlässlichkeit aus den eigenen Methoden** (Methodenwerte vom 29.11.): hoch 347, mittel 866, niedrig 112 (vorher 430). Die 112 haben uneinige eigene Methoden (110) oder zu wenige Methoden (2).

## 01.12.2026 · Operating-Leasing: Bestand und Diagnose der Schulden-Tags (ohne Methodenänderung)
**Messung (Stand 30.11.2026, 528 US-Titel, 502 mit Leasing-Block):** enthalten 172, nicht enthalten 73, offen 257.

| Grund für „offen“ | Finanzwerte | Andere | Ursache |
|---|---|---|---|
| Finanzschulden ohne Leasing im 10-K nicht gefunden | 25 | 87 | keiner der 7 Schulden-Tags zum Stichtag (z. B. GM, Accenture, Air Products) |
| Gesamtschulden nicht erklärt | 17 | 53 | gewählter Tag trägt oft nur einen Bruchteil: Marriott 0,02 Mrd bei 17,1 Mrd Total Debt, Ball 0,002 bei 7,0, Nucor 0,19 bei 7,1, Domino's 0,01 bei 5,0 |
| Total Debt fehlt | 12 | 34 | SEC-Abschluss ohne Schulden-Tag, Yahoo-Ergänzung nicht übernommen (z. B. AbbVie, Chevron); die Bewertung nutzt dann die Basisdaten, nur die Leasingprüfung bleibt offen |
| Kein Operating-Leasing im 10-K | 8 | 21 | z. B. Cisco, Intel, McDonald's (anderer Tag oder kein Ausweis) |

**Ursache noch nicht belegt:** Die companyfacts liegen nur im Lauf mit `SEC_USER_AGENT` vor, nicht in den Daten. Ob der kleine Wert ein Teilbetrag ist (z. B. nur Wandelanleihen), ein zweiter Wert zum selben Stichtag oder ein anderer Tag die Bilanzzeile trägt, ist offen.

**Diagnose:** `operating_lease.schulden_kandidaten` schreibt in den Block `schulden_kandidaten` je Tag aus `DIAGNOSE_TAGS` (26 Schulden-Tags, u. a. `LongTermDebtNoncurrent`, `LongTermDebtAndCapitalLeaseObligations`, `DebtCurrent`, `SeniorNotes`, `FinanceLeaseLiability`) den gewählten Wert zum Stichtag (±5 Tage, nur 10-K) sowie Anzahl, Minimum und Maximum der verschiedenen 10-K-Werte zum selben Stichtag. Die Einordnung ändert sich dadurch nicht; die App liest das Feld nicht.

**Nächster Schritt:** Nach dem nächsten `fundamentals-daily` misst `value_radar/sec_pilot/leasing_kandidaten.py`, welcher Tag die Lücke schließt. Danach legt der Nutzer die Methode fest (z. B. Rangfolge der Tags oder Bilanzzeile vor Teilbetrag); erst dann ändert sich die Einordnung und die App-Prüfung.

## 01.12.2026 · Operating-Leasing v2: Finanzschulden mit Finanzierungsleasing (Entscheidung des Nutzers)
**Messung der Diagnose** (Lauf 01.12.2026, `sec_pilot/leasing_kandidaten.py`, 263 offene Blöcke):
- Kein Schulden-Tag hat mehr als einen 10-K-Wert zum Stichtag. Die kleinen Werte sind echte Teilposten.
- Die Lücke schließen meist die Bilanzposten inklusive Finanzierungsleasing:

| Tag | erklärt die Lücke |
|---|---|
| `LongTermDebtAndCapitalLeaseObligations` | 26 |
| `…IncludingCurrentMaturities` | 23 |
| `DebtAndCapitalLeaseObligations` | 21 |

- Nicht übernommen werden:
  - `DebtInstrumentCarryingAmount` (oft einzelne Anleihen);
  - `LongTermDebtFairValue` (Marktwert);
  - Finanzierungsleasing als Zuschlag: In der Simulation wechselten dann 10 bisher eingeordnete Titel die Richtung, z. B. Costco.

**Regel** (`operating_lease.py`, Methode `us_operating_lease_v2`):
- Finanzschulden zuerst aus `DebtAndCapitalLeaseObligations`, dann `LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities`, dann `LongTermDebtAndCapitalLeaseObligations` plus `…Current`, jeweils plus Kurzkredite und Commercial Paper. Sonst gilt v1.
- Die v1-Abgrenzung steht als `finanzschulden_ohne_finanzleasing` im Block.
- Ordnen beide Abgrenzungen eindeutig verschieden ein, bleibt der Block offen mit Grund „Finanzschulden mit und ohne Finanzierungsleasing führen zu verschiedenen Einordnungen“.
- Die App rechnet das beim Lesen nach.

**Probelauf** (Modul auf den 506 Blöcken von main, Fakten aus `schulden_kandidaten` nachgebildet):
- offen 263 → 217;
- 41 neu enthalten, 18 neu nicht enthalten;
- 13 bisher eingeordnete werden offen (5 enthalten, 8 nicht enthalten);
- kein Richtungswechsel.

Details und Verzerrungen: valueapp-cf `BEWERTUNG-RISIKODATEN.md`.

## 06.12.2026 · Gesamtschulden ohne Anbieterwert: offen, außer belegt (Entscheidung des Nutzers)

- **Fehler im eigenen Code:** Bei gleichem Geschäftsjahr übernahm die App Schulden und Nettoschulden aus der ROIC-Zeile, auch wenn ROIC die Schulden mangels Angabe auf 0 setzte. 21 Titel rechneten dadurch mit Nettoschulden = −Kasse (z. B. E.ON, Knorr-Bremse).
- **Neu:** ROIC-Schulden und -Nettoschulden nur noch, wenn ROIC Schulden > 0 meldet. Sonst bleiben die Nettoschulden offen; EBITDA/EBIT und damit die EV-Methoden entfallen (wie bisher ohne Nettoschulden).
- Fehlende Gesamtschulden setzt die Pipeline nur gekennzeichnet ein (`sec_finanzschulden_v1`, `gepruefte_schuldenfreiheit_v1`, Details `fundamental_export/README.md`). Die App prüft beim Lesen Methode, Stichtag, Herkunft, Prüfsumme und Prüfdatum erneut; sonst offen. Der Hinweis steht unter „Berechnung und Datenqualität“.
- **Probelauf:** 11 Dateien ergänzt (8 SEC, 3 schuldenfrei), ohne Gesamtschulden 45 → 34.

## 06.12.2026 · EPS-Plausibilität (eps_plausibel_v1, Entscheidung des Nutzers)

- Jahres-EPS außerhalb Faktor 0,5–2 von Gewinn ÷ Aktien gilt nur mit Bestätigung durch SEC, EDINET oder die freigegebene ROIC-Zeile (±1 %). Sonst offen; das KGV und das begründete KGV entfallen, der Grund steht unter „Berechnung und Datenqualität“.
- Probelauf: 5 von 1.309 offen (Airbnb, Yamaha Motor, Syensqo, Sparebanken Norge, Porsche SE), 6 bestätigt. Details `fundamental_export/README.md`.

## 06.12.2026 · Jahresgewinn aus EDINET (gewinn_edinet_v1, Entscheidung des Nutzers)

- Japan: Weicht der Yahoo-Jahresgewinn vom EDINET-Bericht desselben Stichtags ab und ist das EPS in beiden gleich, gilt der EDINET-Gewinn, gekennzeichnet. Probelauf: 4 Titel (Mitsubishi Heavy und JPX hatten den Vorjahresgewinn, Sompo eine andere Abgrenzung, Chugai keinen Wert). Wirkt auf Gewinnmarge, Eigenkapitalrendite und KGV-Plausibilität. Details `fundamental_export/README.md`.

## 08.12.2026 · Stetige Methodenkanten (methodenkanten_glatt_v1, Entscheidung des Nutzers)

**Anlass:** Bei GLW, P, HSIC und SYY sprangen Fair Value oder 12M-Ziel ohne neue Daten, weil sie an harten Schaltern lagen. Das einmalige EPS-Flackern vom 02. und 04.12. ist eine andere Ursache und hier nicht betroffen (436 der 505 KGV-Wechsel in der Änderungsliste).

| Kante | vorher | jetzt | Konstanten | gemessen am 08.12. |
|---|---|---|---|---|
| Begründetes KGV | fällt bei KGV > 60 ganz weg | volles Gewicht bis KGV 60, abnehmend (`fvRampe`, logarithmisch) bis null bei KGV 90 | `KGV_GEWINNEINBRUCH` 60, `KGV_GEWINNEINBRUCH_NULL` 90 | 8 Titel mit KGV 54–60, Sprung im Median 22 % (GLW, WST bis 40 %) |
| Kursanker | Kursband aus, wenn Median der Methoden < 0,30 × Kurs | Band wirkt voll ab Median 0,35 × Kurs, gar nicht ab 0,25 × Kurs, dazwischen anteilig | `KURSANKER_VOLL` 0,35, `KURSANKER_NULL` 0,25 | 11 Titel nahe der Kante, spürbar nur P (±2 % Kurs → ±38 % Fair Value) |
| 12M-Ziel, fundamentaler Teil | Drittel-Weg zum Fair Value bei Spanne ≤ 90 %, sonst Gewinn × KGV | Gewicht g des Fair Value: 1 bei verlässlichem Fair Value; ist er nur wegen der Spanne nicht verlässlich, `fvRampe(Spanne, 90, 200)`; Teil = g × Drittel-Weg + (1 − g) × Gewinn × KGV | `KZ_FV_SPANNE_VOLL` 90, `KZ_FV_SPANNE_NULL` 200 | 67 Titel mit 81–99 % Spanne, Sprung im Median 24,5 % vom Kurs; 69 Ziele zeigten gegen den Fair Value |

**Ohne Gewinn × KGV:** Fehlt dieser Teil, zählt der Drittel-Weg in der Mischung mit g × 50 % statt 50 %. So springt auch dort nichts.

**Weitergabe:** g steht als `ziel_fv_gewicht` mit `eigene_spanne` in `score_diagnostics.fv_check`. Die App prüft beim Lesen:
- Wertebereich 0–1;
- genau 1 bei verlässlichem Fair Value;
- über 0 bei nicht verlässlichem nur mit Spanne über 90 %.

Ältere Zeilen ohne Feld rechnen wie bisher: 1 bei verlässlich, sonst 0.

**Verzerrung:**
- Die KGV-Rampe liegt bewusst oberhalb von 60. Eine symmetrische Rampe 45–75 hätte 25 von 41 Titeln mit KGV 45–60 einen höheren Fair Value gegeben (bis +9 %) und keinem einen niedrigeren; teure Titel sähen besser aus.
- 60–90 senkt eher: 35 Titel mit KGV 60–90 bekommen das begründete KGV anteilig zurück.
- Über die Kursanker-Rampe kann das Kursband dabei mit abschalten, wenn das begründete KGV den Median der Methoden unter 0,35 × Kurs zieht. Beispiel ARES, Finanzwert mit KGV 78: Schätzung −63 %, weil das Buchwert-Verfahren zurückkehrt.

**Probelauf** (gespeicherte Zeilen vom 08.12., 13:04 UTC):
- Grundlage: Alte Regeln rechnen den Fair Value bei 1.318 von 1.319 Titeln und das 12M-Ziel bei 1.311 von 1.319 auf ±1 % nach. Ein voller Lauf braucht Live-Daten.
- Das begründete KGV der Titel mit KGV 60–90 fehlt in den Zeilen. Es ist mit dem Median (Spanne: 1. bis 3. Quartil) der fairen KGVs je Playbook geschätzt.
- Fair Value ändert sich um mehr als 1 % bei 16 Titeln (17–21 je nach Schätzung), 14 davon nach unten, Median 5,7 %:
  - KGV-Rampe (geschätzt): ARES −63 %, BPT.L −22 %, IR −18 % (−15 bis −30 %), HLT −11 % (−4 bis −25 %), EQIX −11 %, CDNS −11 %, HWM −7 % (0 bis −30 %);
  - Kursanker: P −25 %, SECT-B −5 %, GE +5 %, TKA −3 %, ARM −3 %, STX +3 %, NBIS −2 %, BCP −1 %.
- 12M-Ziel ändert sich um mehr als 1 % bei 116 Titeln (35 höher, 81 niedriger, Median 9,2 %). 113 Titel haben jetzt ein Gewicht zwischen 0 und 1. Beispiele:
  - HSIC 116,95 → 88,42 (g 0,89);
  - SYY 102,67 → 88,31 (g 0,71);
  - größte Änderung SSAB-B +39 % (g 0,84).
- Urteil (Schätzung bei unverändertem Composite): P beobachten → meiden; TER nur in der hohen Schätzung beobachten → meiden.

**Grenzen:**
- Die Rampen glätten Sprünge, sie sind nicht kalibriert.
- Die Gewichte der Methoden ab 0,5 Faktor („tragend“) und die Konfidenzstufen bleiben Schwellen. Sie verschieben aber nur Verlässlichkeit und Konfidenz, nicht mehr den Fair Value.
- Die tatsächlichen Zahlen nach dem nächsten precompute-Lauf gegen diesen Probelauf prüfen.

## 08.12.2026 · Begründetes KGV anteilig in den Medianen (zusatz_anteilig_median_v1, Entscheidung des Nutzers)

**Anlass.** Seit methodenkanten_glatt_v1 zählt das begründete KGV zwischen KGV 60 und 90 mit verringertem Gewicht (Faktor z). In den beiden Medianen von `methodenFaktoren` zählte es aber voll mit. Dadurch entschied eine Methode mit z. B. 36 % Gewicht ganz, ob der Kurs als Anker taugt und welche anderen Methoden als Ausreißer gelten. Im Probelauf fiel der Fair Value von ARES (Finanzwert, KGV 78) deshalb um 63 %.

**Regel.** Methoden mit Zusatzfaktor unter 1 (heute nur das begründete KGV) zählen in beiden Medianen anteilig:

| Größe | vorher | jetzt |
|---|---|---|
| Kursanker-Stärke | aus dem Median aller Methoden | ohne die Methode + z × (mit − ohne) |
| Medianabstand der übrigen Methoden | Abstand zum Median aller Methoden | Faktor ohne + z × (Faktor mit − Faktor ohne) |
| Medianabstand der Methode selbst | Median aller Methoden | unverändert |

z ist der kleinste Zusatzfaktor. Bei z = 1 gilt die alte Rechnung, bei z = 0 die Rechnung ganz ohne die Methode, dazwischen ein stetiger Übergang. Zusatzfaktoren außerhalb von 0–1 werden begrenzt, sodass kein Faktor negativ werden kann.

**Verzerrung.** Die Regel schont keine Firmengruppe. Sie verhindert nur, dass ein schwach gewichteter Gewinnwert bei eingebrochenem Gewinn andere niedrige Methoden zurückholt und den Fair Value nach unten zieht. Umgekehrt kann er hohe Ausreißer auch nicht mehr voll zurückholen.

**Probelauf** auf dem Stand vom 08.12.2026 13:04 UTC (1.319 Titel). Code und Simulation stimmen bei allen Titeln überein. Gegenüber main ändert sich der Fair Value bei 6 Titeln um mehr als 0,1 %. Bei vier Titeln wurde das begründete KGV wie im ersten Probelauf aus dem mittleren fairen KGV des Playbooks geschätzt.

| Titel | vor methodenkanten_glatt_v1 | main | neu (gegenüber vor glatt_v1) |
|---|---|---|---|
| ARES | 147,86 | 54,30 | 102,12 (−31 %) |
| BPT.L | 3,20 | 2,51 | 3,00 (−6 %) |
| CDNS | 217,34 | 208,38 | 215,83 (−1 %) |
| CAST.ST | 214,25 | 207,63 | 211,07 (−1 %) |
| DIM.PA | 216,29 | 208,06 | 206,32 (−5 %) |
| IR | 73,98 | 64,26 | 64,45 (−13 %) |

**Grenzen.** ARES bleibt deutlich unter dem alten Wert, weil das begründete KGV und die Buchwert-Methode beide niedrig liegen. Ob 102 näher an der Wahrheit liegt als 148, misst der Probelauf nicht. Er zeigt nur, dass eine Methode mit 36 % Gewicht nicht mehr allein über den Wert entscheidet.

Tests: `tests/kgv-anteilig-median.test.mjs` (5 Fälle: z = 0, z = 1, Stetigkeit, Medianabstand, Randfälle).

## 11.12.2026 · Jahresreihe für die Zyklusmitte (zyklus_jahresreihe_v1, Schritt A, ohne Wirkung)

**Anlass.** Der Nutzer hat entschieden, dass der Fair Value von Zyklikern zur Zyklusmitte gerechnet wird statt auf dem aktuellen EBITDA. Bisher begrenzt das Zykliker-Playbook nur das Multiple auf 8,5 × EBITDA; das EBITDA selbst bleibt das aktuelle. Micron: Nettomarge 63,8 % gegen 16,1 % im Fünfjahresmittel, Fair Value 818 $ bei 710 $ Kurs, Urteil „kauf“. Insgesamt laufen 292 Titel im Zykliker-Playbook; bei 44 liegt die aktuelle Nettomarge beim Doppelten des Mittels oder darüber.

**Warum zuerst nur Daten.** Ein Probelauf mit der Nettomargenreihe (`margin_cv_v1`) zeigte zwei Fehler dieser Basis:

1. Abschreibungen auf Firmenwerte und Sonderjahre verzerren das Mittel. Take-Two hat −79,5 % und −70 % Nettomarge, Boeing liegt fünf Jahre unter null. Die Verschiebung strich dort EV/EBITDA und Ertragskraftwert. Der Fair Value stieg dann, weil Analystenziel und Buchwert übrig blieben: Take-Two +268 %, Boeing +238 %, DoorDash +212 %.
2. Bei 15 Titeln liegt die Nettomarge über der EBITDA-Marge, etwa durch Veräußerungsgewinne. Die Nettomarge taugt dann nicht als Maß für das operative Geschäft.

Die passende Basis ist die EBITDA-Marge je Jahr. Sie kommt aus demselben ROIC-Abruf (`kennzahl_historie`), wurde bisher aber nicht weitergegeben.

**Regel.** `valuation.zyklus_jahresreihe` legt je Geschäftsjahr folgende Felder an: Jahr, Stichtag, Umsatz, EBITDA, EBITDA-Marge (nur bei positivem Umsatz, sonst offen, nie 0), operative Marge und Nettomarge. Das neueste Jahr steht zuerst, höchstens zehn Jahre; bei doppelten Jahren gilt das erste. Die Reihe geht als `cyclicality.history` (`zyklus_jahresreihe_v1`) in Scanner-Eingabe und Universum. Nettomargenreihe, Variationskoeffizient und Playbook-Zuordnung bleiben unverändert. Es entstehen keine zusätzlichen Abrufe.

**Wirkung.** Keine auf Fair Value, Score oder Urteil. Schritt B (Fair Value zur Zyklusmitte auf der EBITDA-Margenreihe, mit Schutz gegen steigende Werte durch wegfallende Methoden) folgt nach dem nächsten Lauf von `precompute-3tage`, mit Probelauf auf den echten Reihen.

Tests: `tests/test_ts_bewertung.py`, `test_zyklus_jahresreihe_exported_with_cyclicality` (Reihenfolge, Duplikat, Umsatz 0, NaN, Begrenzung auf zehn Jahre, Export nur mit Reihe).

## 11.12.2026 · Fair Value zur Zyklusmitte (zyklus_mitte_v1, Schritt B, Entscheidung des Nutzers)

**Anlass.** Zykliker wurden auf ihrem aktuellen EBITDA bewertet; das Playbook begrenzte nur das Multiple auf 8,5. Am Gipfel sahen sie dadurch billig aus. Micron: EBITDA-Marge 81,7 % gegen 46,8 % im Schnitt 2022–2026, Urteil „kauf“.

**Regel** (`zyklusMitte`, `zyklusFund` in `valuation.ts`, App und Pipeline identisch):

| Schritt | Regel |
|---|---|
| Geltung | nur Playbook „cyclical“ |
| Basis | EBITDA-Marge der jüngsten bis zu 5 **aufeinanderfolgenden** Geschäftsjahre aus `cyclicality.history` (`zyklus_jahresreihe_v1`); ein Loch beendet die Reihe |
| Mindestens | 4 Jahre; das jüngste Jahr höchstens 2 Kalenderjahre alt; jede Marge innerhalb ±100 % |
| Verschiebung | d = EBITDA-Marge heute (EBITDA ÷ Umsatz) − Schnitt |
| Wirkung | EBITDA_mitte = EBITDA − d × Umsatz; operative Marge − d. Gilt für EV/EBITDA, Ertragskraftwert und Forward-EV/EBITDA |
| Abwärts (d > 0) | immer |
| Aufwärts (d < 0) | nur bei schwankender Nettomarge (`dataCyclical`) **und** zyklischer Branche nach der Playbook-Liste (`branchenZyklisch`) |
| Schutzregel | Senkt die Verschiebung das EBITDA, darf der Fair Value nicht über dem Wert ohne Verschiebung liegen; bei Anhebung nicht darunter. Greift sie, gilt der Wert ohne Verschiebung (`geschuetzt`) |
| Offen | fehlende, kurze, lückenhafte, veraltete oder unplausible Reihe, fehlender Umsatz oder fehlendes EBITDA: keine Verschiebung, gelber Hinweis „Zyklusmitte offen“ mit Grund |

Die Einzelanalyse zeigt unter „Berechnung und Datenqualität“ Marge heute, Schnitt mit Jahren, Verschiebung und gegebenenfalls die Schutzregel. Scanner und Universum führen das Feld `fv_zyklus_mitte`.

**Warum die EBITDA-Marge.** Ein erster Probelauf mit der Nettomarge hob den Fair Value bei Take-Two (+268 %), Boeing (+238 %) und DoorDash (+212 %). Der Grund waren Firmenwert-Abschreibungen: Durch sie fielen EV/EBITDA und Ertragskraftwert weg, übrig blieben Analystenziel und Buchwert. Die EBITDA-Marge enthält diese Abschreibungen nicht.

**Warum die Schutzregel.** Die Gewichtung der Methoden ist nicht monoton. Fällt eine Methode weg oder rückt sie an den Median, bekommen Analystenziel und Buchwert mehr Gewicht. Dann kann eine Absenkung des EBITDA den Fair Value heben. Das geschah im Probelauf bei 25 Absenkungen und 9 Anhebungen. Die Regel lässt den Wert in diesen Fällen unverändert, statt ihn in die falsche Richtung zu bewegen.

**Verzerrungen.**
- **Anhebung.** Ohne die Branchenbedingung hob die Regel Firmen, deren Marge strukturell sinkt: WPP +45 %, Telefónica +28 %, Hasbro +24 %. Mit der Bedingung entfallen diese Fälle. Die Kehrseite: Zykliker außerhalb der Branchenliste werden im Tal nicht angehoben, z. B. Halbleiter, deren Branchenbezeichnung „Semiconductors“ nicht auf der Liste steht. Der Fehler geht damit in die vorsichtige Richtung.
- **Fünf Jahre.** Ein Schnitt über fünf Jahre enthält Sonderphasen. Airlines tragen die Coronajahre, japanische Reedereien den Frachtboom 2021/22. Bei den Reedereien war das jüngste Fünfjahresfenster schon weitgehend normal: Kawasaki Kisen −3 %, Mitsui O.S.K. unverändert (Schutzregel), Nippon Yusen +4 %. Längere Reihen hat ROIC für die meisten Titel nicht (1.281 Titel mit 5 Jahren, 40 mit 4).
- **Ausgangspunkt.** Die heutige Marge stammt aus den letzten zwölf Monaten, der Schnitt aus Geschäftsjahren. Fällt der Gipfel in die letzten Quartale, ist er im Schnitt noch kaum enthalten.

**Probelauf** auf dem Universum vom 11.12.2026, 18:37 UTC. Der Fair Value wurde aus den exportierten Methodenwerten, EV/EBITDA, Nettoschulden/EBITDA und EBITDA-Marge nachgerechnet; die Nachrechnung trifft den heutigen Fair Value bei 288 von 288 Zyklikern auf 1 %. Die Rohdaten der Pipeline brauchen den ROIC-Schlüssel und liegen lokal nicht vor.

| Wirkung auf 288 Zykliker | Anzahl |
|---|---:|
| Zyklusmitte offen (2 ohne Reihe, 2 zu kurz, 3 Marge außerhalb ±100 %, 9 EBITDA nicht nachrechenbar) | 16 |
| Fair Value ≥ 30 % niedriger | 9 |
| 10–30 % niedriger | 38 |
| 1–10 % niedriger | 61 |
| unverändert (±1 %) | 146 |
| 1–10 % höher | 6 |
| 10–30 % höher | 11 |
| ≥ 30 % höher | 1 |

| Titel | Urteil heute | Fair Value vorher | nachher | Kurs | EBITDA-Marge heute / Schnitt |
|---|---|---:|---:|---:|---|
| Micron | kauf | 817,87 | 518,39 | 761,72 | 81,7 % / 46,8 % |
| SanDisk | beobachten | 112,71 | 88,74 | 85,99 | 61,9 % / 3,9 % |
| Hochschild | kauf | 5,05 | 3,69 | 4,32 | 47,2 % / 34,4 % |
| Mitsui Kinzoku | kauf | 1.603,96 | 1.159,82 | 1.161,50 | 21,2 % / 13,7 % |
| IAG | beobachten | 9,11 | 5,08 | 4,71 | 23,0 % / 13,5 % |
| Newmont | meiden | 93,47 | 61,30 | 108,94 | 59,4 % / 30,1 % |
| Take-Two | meiden | 78,89 | 78,89 (Schutzregel) | 233,29 | 17,6 % / −7,7 % |
| ArcelorMittal | beobachten | 78,52 | 91,38 | 54,90 | 10,7 % / 13,8 % |
| Mosaic | beobachten | 50,10 | 57,22 | 21,11 | 15,5 % / 20,7 % |

Von 11 Zyklikern mit Urteil „kauf“ haben nachher 4 keinen positiven Abstand zum Fair Value mehr: Micron, Hochschild, Mitsui Kinzoku (0 %) und Palantir (unverändert −70 %). Bei Zyklikern mit „kauf“ oder „beobachten“ sinkt die Zahl mit positivem Abstand von 65 auf 59. Das Urteil selbst berechnet die App aus weiteren Bausteinen. Den tatsächlichen Wechsel zeigt der nächste Lauf.

**Grenzen.** Der Python-Rechenweg (`python-v1`, nur bei Ausfall der TS-Rechnung; am 11.12.2026 bei 0 von 1.342 Titeln) kennt die Zyklusmitte nicht. Das 12-Monats-Ziel aus Gewinn × KGV und der Konsens-EPS bleiben unverändert; bei Micron erwartet der Konsens 183 $ EPS. Die Lage im Zyklus geht noch nicht in den Risikoscore ein (nächster Schritt).

Tests: `tests/zyklus-mitte.test.mjs` in valueapp-cf (6 Fälle, darunter Gipfel, Tal mit und ohne Branche, Lücke, veraltete Reihe, Werte außerhalb des Bereichs, Schutzregel); Pipeline `test_ts_bewertung.py` mit gebautem Scanner (23 Tests).

### 12.12.2026 · Nachprüfung nach dem Lauf (precompute-3tage vom 11.12., Universum 12.12. 02:39 UTC)

**Ergebnis gegen den Fair Value vor der Änderung** (288 Zykliker aus dem Probelauf):

| | Probelauf | tatsächlich |
|---|---:|---:|
| niedriger (> 1 %) | 108 | 124 |
| davon ≤ −30 % | 9 | 12 |
| höher (> 1 %) | 18 | 13 |
| gleich (± 1 %) | 146 | 151 |
| „kauf“ unter den Zyklikern | 4 von 11 ohne positiven Abstand (andere Zählung) | 12 → 7 |

**Zyklusmitte im Export** (`fv_zyklus_mitte`, 292 Zykliker): 166-mal abwärts (davon 32 durch die Schutzregel auf den alten Wert gehalten), 25-mal aufwärts (10 gehalten), 90-mal ohne Verschiebung, 11 offen.

**Kontrolltitel treffen den Probelauf:**
- Micron: 517,76 statt 518,39 im Probelauf
- Mitsui Kinzoku: 1186,13 statt 1159,82
- Take-Two: unverändert (Schutzregel)

**Abweichungen vom Probelauf: Ursache ist das Probeskript, nicht die App.**
- **Umfang:** 160 Titel liegen innerhalb von 1 %, 70 innerhalb von 5 %, 42 weichen um mehr als 5 % ab.
- **40 der 42 großen Abweichungen** haben eine andere „Marge heute“.
  - Das Probeskript nahm die exportierte `ebitda_margin`. Sie stammt aus den Daten der letzten 12 Monate vor der Jahresabschluss-Ergänzung.
  - Die App rechnet mit `fund.ebitda / fund.revenue` *nach* der Ergänzung, also meist mit dem letzten Jahresabschluss. Beispiel Mitsui Mining (TSE:5714): 8,8 % gegen 14,8 %.
  - Mit genau diesem Wert rechnen EV/EBITDA und der Ertragskraftwert. Die App ist also in sich stimmig, und der Vergleich Jahresabschluss gegen Jahresreihe ist sauberer als der im Probelauf.
  - Die mittlere Marge der Vorjahre stimmt bei allen Titeln mit dem Probelauf überein.
- **Die 2 übrigen:**
  - GE Vernova: Das Probeskript bildete die Methoden nur nach und hielt den Wert fälschlich per Schutzregel. Die App rechnet 214,77 und liegt damit unter dem Wert ohne Verschiebung (239,43); das ist zulässig.
  - IAG: 4,72 statt 5,08; beide Male ein Rückgang von über 40 %.
- **Lehre für künftige Probeläufe:** Bewertungen über `evaluate` mit derselben Ergänzungsdatei rechnen, nicht aus Exportfeldern nachbauen.

## 12.12.2026 · Zyklusmitte im 12M-Ziel (ziel_zyklusmitte_v1, Entscheidung des Nutzers)

**Anlass:** Bei Micron fiel der Fair Value durch die Zyklusmitte von 817,87 auf 517,76, das 12M-Ziel stieg aber von 1010 auf 1136.
- **Ursache:** Die Spannweite der eigenen Methoden (219–496 um den Median 242, also 114 %) senkte die Verlässlichkeit auf „niedrig“.
- **Wirkung:** Das Gewicht des Fair Value im Ziel sank. Mehr zählte „Prognosegewinn × KGV“, also 195 $ × 10,1, der Gipfelgewinn ohne Zyklusbereinigung.
- **Ausmaß:** Die Zyklusmitte (Schritt B) erfasste das 12M-Ziel nicht. Betroffen waren 3 von 103 Zyklikern mit gesunkenem Fair Value: Vestas, Micron, TSE:9107.

**Regel:** Senkt die Zyklusmitte die Marge (Richtung abwärts), wird der Prognosegewinn im Teil „Gewinn × KGV“ mit dem Faktor *EBITDA zur Zyklusmitte / gemeldetes EBITDA* multipliziert. Bei Micron sind das 0,57.
- **Kein positiver Gewinn zur Mitte:** Dann entfällt Gewinn × KGV.
- **Tal:** Keine Anhebung im Ziel, wie entschieden: Die Korrektur gilt nur dem Gipfel.
- **Offene Zyklusmitte:** Kein Eingriff.
- **Anzeige:** Der Faktor steht in der Herleitung und als `score_diagnostics.target.zyklus_faktor`.

**Grenzen:**
- **EBITDA-Verhältnis als Näherung:** Der Faktor ist ein EBITDA-Verhältnis, kein Gewinnverhältnis. Abschreibungen und Zinsen bleiben fest, deshalb fällt der Gewinn je Aktie zur Zyklusmitte eigentlich stärker. Die Kürzung ist damit eher mild.
- **Andere Ziel-Teile:** Analystenziel und Kurstrend im Ziel bleiben unverändert.

**Probelauf** (12.12.2026, aus den gespeicherten Ziel-Teilen nachgerechnet, weil die Eingaben von `evaluate` nicht im Repo liegen):
- **Ohne Wirkung:** 150 der 166 abgesenkten Zykliker; ihr Ziel läuft ganz über den Fair Value oder hat keinen Gewinn × KGV-Teil.
- **Mit Wirkung:** 9 Titel auf 1 % genau nachgebaut, Median −2,0 %. Vestas 217,31 → 189 (vor der Zyklusmitte 185), IAG 4,59 → 4,09, TSE:5713 −5,8 %, TSE:8002 −4,2 %, übrige unter 3 %.
- **Micron:** Der Nachbau trifft das heutige Ziel nur auf 1,3 %. Geschätzt sinkt es von 1136 auf etwa 1027 (vor der Zyklusmitte 1010).
- **Nicht nachgebaut:** 7 Titel (fehlende Teile oder Nachbau ungenau).
- **Prüfung:** Nach dem nächsten precompute-3tage gegen diese Zahlen abgleichen.

**Tests** (`tests/zyklus-mitte.test.mjs`, 3 neu):
- Gipfel kürzt den Prognosegewinn um den Faktor, und das Ziel sinkt.
- Kein Eingriff bei anderem Playbook, im Tal und bei offener Zyklusmitte.
- Ohne positiven Gewinn zur Mitte entfällt Gewinn × KGV.

## 12.12.2026 · Modellwahl Zykliker überarbeitet (zyklik_regel_v2, Entscheidung des Nutzers)

**Anlass:** Nachfrage des Nutzers, ob die Einordnung in die Modelle stimmt. Gemessen am Universum vom 12.12.2026 (1.342 Titel): Qualität 739, zyklisch 292 (164 über die Marge, 128 über die Branche), Finanz 275, Wachstum 36. Microsoft und Meta waren nie zyklisch, Micron zu Recht (Nettomarge −38 % bis +64 %).

**Ursache 1, eigener Fehler: Die Branchenliste passte nicht zu den Daten.** Die Stichwörter stammten aus dem Yahoo-Format, die Daten nutzen ROIC/FactSet-Namen. 9 von 24 Wörtern trafen nie, zum Beispiel „auto manufacturers“ statt „Motor vehicles“. Ebenso „semiconductor equipment“, „memory“, „mining“, „building materials“, „lumber“, „gold“, „silver“, „copper“ und „agricultural inputs“. Dazu kamen Fehltreffer über Wortteile: „paper“ traf Zeitungsverlage, „gas“ Gasversorger. Autobauer, Lkw-, Bau- und Landmaschinen, Reifen und Hotels liefen deshalb im Qualitätsmodell mit DCF.

**Ursache 2: Die Margenregel misst Schwankung, nicht Zyklus.** Sie erfasste drei Gruppen, die keine Zykliker sind:
- Firmen, deren Marge stetig aus dem Verlust steigt: Palantir −34 % → +36 %, Okta, Twilio, DoorDash.
- Firmen mit Marge nahe null: AEON 0–1 %, Cardinal Health, CVS.
- Firmen mit Einmaleffekten. Dieser Teil bleibt offen, siehe Grenzen.

**Neue Regeln:**

| Regel | Vorher | Jetzt |
|---|---|---|
| Branche | Wortteil im Yahoo-Format | exakter FactSet-Name aus fester Liste (`CYCLICAL_INDUSTRIES`, App und Pipeline gleich) |
| Neue Branchen | – | Motor vehicles, Automotive aftermarket, Trucks/Construction/Farm machinery, Building products, Hotels/Resorts/Cruise lines, Metal fabrication, Forest products |
| Weggefallen | Gasversorger, Zeitungsverlage über Wortteile | – |
| Margenregel | Schwankung > 0,40, auch ohne das stärkste Ausreißerjahr | dazu Standardabweichung ≥ 3 Prozentpunkte (`ZYKLIK_MIN_STD`) |
| Aufbau | – | ältestes Jahr Verlust und Trend ≥ 0,8 → kein Zyklus (`ZYKLIK_AUFBAU_TREND`) |
| Sektoren Energie und Rohstoffe | zyklisch | unverändert |
| Defensive Sektoren und Finanzwerte | nie zyklisch | unverändert |

Der Trend ist der Anteil steigender minus fallender Jahrespaare in zeitlicher Reihenfolge, von −1 bis +1. Die Margenreihe steht mit dem neuesten Jahr zuerst. Die Pipeline (`zyklisch_aus_margen`) rechnet jetzt dieselbe Regel einschließlich des robusten Werts, der bisher nur in der App galt. Die Sektor-Ausschlüsse prüft weiter die App.

**Probelauf** (App-Code alt gegen neu auf dem Universum vom 12.12.2026):
- Der alte Code trifft den Export bei 1.319 von 1.342 Titeln. Die übrigen weichen nur ab, weil die Dreijahres-Umsatzreihe im Hilfsaufbau fehlt.
- 55 Titel werden zyklisch, alle über die Branche:
  - Autos: VW, BMW, Mercedes, Porsche, Stellantis, Toyota, Honda, Ford, GM, Tesla, Ferrari.
  - Lkw-, Bau- und Landmaschinen: Caterpillar, Deere, Volvo, Daimler Truck, Komatsu, Sandvik, Epiroc.
  - Reifen: Michelin, Bridgestone, Pirelli.
  - Bauprodukte: Saint-Gobain, Masco, KONE.
  - Hotels: Marriott, Hilton, Accor, Airbnb.
- 22 Titel sind nicht mehr zyklisch, alle über die Margenregel:
  - Aufbau aus dem Verlust (11): Palantir, Okta, Twilio, DoorDash, Astera Labs, AUTO1, GE Vernova, Siemens Energy, Saipem, SoftBank, Telecom Italia. Cardinal Health (−1 % → +1 %) zählt technisch ebenfalls dazu.
  - Kleinstmarge (10): AEON, CVS, Serco, Orange, Glencore, Shimizu, Furukawa Electric, Seiko Epson, Nippon Express, WPP.
- Zykliker: 325 statt 292.
- Pipeline-Merkmal `cyclicality.cyclical`, das auch der Geschäftstrend liest: 217 statt 508 Titel.

**Wirkung auf den Fair Value:** Lokal nicht messbar. Die Rohdaten der Anbieter holt nur der Workflow (`precompute-3tage`), und der läuft immer auf `main`. Die Richtung ist bekannt: Das Zyklikermodell rechnet ohne DCF, mit EV/EBITDA höchstens 8,5× und mit 3 Prozentpunkten mehr Sicherheitsabschlag. Die Zahlen werden nach dem ersten Lauf gemessen. Der Fair-Value-Verlauf markiert den Wechsel als Methodenänderung.

**Verzerrung:**
- Autos, Maschinen und Hotels bekommen vorsichtigere Fair Values. Bisher wirkten sie über einen DCF auf Gewinnen im Hoch zu günstig. Das beseitigt eine Schönfärbung.
- Aufbau-Firmen (Palantir, DoorDash, Okta) verlieren den Zyklikerabschlag und bekommen den DCF. Ihr Fair Value kann deutlich steigen. Das ist die größte Gefahr, etwas schönzurechnen, und wird nach dem Lauf einzeln geprüft.
- Glencore (FactSet: „Wholesale distributors“), Saipem und Siemens Energy fallen heraus, obwohl sie eher zyklisch sind. Glencore schwankt zu wenig (Standardabweichung unter 3 Prozentpunkten), Saipem und Siemens Energy fallen wegen des stetigen Anstiegs aus dem Verlust heraus. Sie stehen auf der Prüfliste.
- Airbnb, Hilton und Marriott vermitteln oder verwalten Hotels, statt sie zu besitzen, und Ferrari ist ein Luxuswert. Ihre Gewinne hängen weniger an der Konjunktur. Für sie ist das Zyklikermodell eher zu vorsichtig.

**Grenzen:**
- Halbleiter-Ausrüster (ASML, Lam Research, Tokyo Electron, KLA) lassen sich über die FactSet-Branche nicht abgrenzen. Sie stehen unter „Industrial machinery“ oder „Semiconductors“, gemeinsam mit nicht zyklischen Firmen. Sie bleiben der Margenregel überlassen; ihre Margen sind derzeit stabil.
- Einmaleffekte in der Nettomarge bleiben, etwa eBay mit 131 % in einem Jahr, Smiths oder Informa. Mit der Betriebsmarge fielen aber auch echte Zykliker heraus (Reedereien: Nettomarge bis 85 %, Betriebsmarge 2–10 %).
- Offene Befunde ohne Änderung:
  - Im Wachstumsmodell zählen Übernahmen als Wachstum (DSV, ONEOK).
  - Das Finanzmodell umfasst REITs (40), Immobilienentwickler (19) und Beteiligungsgesellschaften (Investor AB). Für sie ist Kurs-Buchwert nur bedingt passend.

**Tests:**
- `valueapp-cf/tests/data-cyclicality.test.mjs`: 3 neue Tests.
- `value_radar/tests/test_playbook_sector.py`, Klasse `ZyklikRegelV2`: 2 neue Tests.
- Beide decken ab: Mindestausschlag, Aufbau, Rückgang in den Verlust (bleibt zyklisch), Micron, Kreuzfahrt (über die Branche), exakte Branchennamen, frühere Fehltreffer, defensiver Sektor vor Branche.

## 12.12.2026 · Steuersatz je Sitzland (oecd_cit_isin_v1, Entscheidung des Nutzers)

**Befund:** DCF (Steuerersparnis aus Schulden in den Kapitalkosten) und Ertragswert (EPV, NOPAT = EBIT × (1 − Steuer)) rechneten für alle Titel mit 21 %, dem US-Bundessatz. Das gilt auch für Japan, Deutschland, Frankreich oder Irland. Im Datensatz gibt es keine Steuerquote je Firma. Das Feld `country` ist die Börse (ROIC `country_code`), nicht der Sitz: ASML, Accenture, Medtronic, Linde und Chubb stehen auf „US“. Bei 83 Titeln weicht das ISIN-Land vom Börsenland ab.

**Entscheidung (12.12.2026):**
- Land: Sitz laut ISIN, mindestens 15 %.
- Satz: OECD-Gesamtsatz (mit Ländern und Gemeinden).

**Regel (`src/lib/steuersatz.ts`):**

| Fall | Satz | `quelle` |
|---|---|---|
| Gültige ISIN (Prüfsumme ISO 6166), Land in der Tabelle, Satz ≥ 15 % | OECD-Gesamtsatz 2026 (Israel 2025) | `oecd_sitz` |
| Satz unter 15 % (IE 12,5 %; JE, BM, IM, KY 0 %) | 15 % (globale Mindeststeuer, Pillar Two) | `untergrenze` |
| Keine gültige ISIN, Land nicht in der Tabelle, Prüfung abgelaufen | 21 % wie bisher | `ersatz` |

- **Quelle:** OECD Corporate Tax Statistics, `DSD_TAX_CIT@DF_CIT` (2.0), Statutory, General government. Abruf 12.12.2026, SHA-256 `b3490944…7e3ab`. Die Abfrage-URL steht im Code.
- **Prüfung:** gilt bis `review_expires` 2027-12-31. Danach gilt für alle Titel der Ersatz, bis die Tabelle erneuert ist.
- **Einige Sätze:** US 25,5 %, JP 29,7 %, GB 25 %, DE 30,1 %, FR 36,1 %, CH 19,5 %, NL 25,8 %, IT 27,8 %. Frankreich enthält den befristeten Zuschlag für Großunternehmen 2025/26.
- **Wirkt auf:** DCF (WACC vor Untergrenze), DCF-Diagnose und Ertragswert.
- **Bewusst nicht im Reverse DCF:** Er speist die Erwartungslücke im Risikoscore. Eine Änderung dort ist eine eigene Entscheidung.
- **Ausweis:**
  - Scanner-Feld `fv_steuersatz` {value, source, land, year, method}, übernommen in `ts_bewertung.FELDER`.
  - Zeile unter „Berechnung und Datenqualität“. Untergrenze und Ersatz sind gelb markiert.
- `isin-korrektur.ts` (ISIN-Prüfsumme) liegt jetzt auch als App-Kopie in der Pipeline.

**Vorab gemessen (Universum vom 12.12.2026, 1.342 Titel, Näherung):**
- **Steuersatz:**
  - 1.297 Titel mit OECD-Satz.
  - 41 an der Untergrenze: IE 22, JE 10, BM 7, IM 1, KY 1.
  - 4 Ersatz: 2 ohne ISIN, CY (nicht im OECD-Datensatz) und AN (alte Vorwahl der Niederländischen Antillen, SLB).
- **DCF:** exakt aus `dcf_inputs` nachgerechnet (579 von 579 reproduziert).
  - Median-Änderung 0, weil der Kapitalkostensatz meist an der Untergrenze (Zins + 4 %) liegt.
  - 57 Titel steigen, 3 sinken; Spanne −0,8 % bis +3,0 %.
  - Der höhere Satz macht Fremdkapital nach Steuern billiger.
- **Ertragswert (nur Zyklikermodell):** 249 Titel; Median −7,8 %, 211 sinken, 31 steigen.
- **Gewichtete Kernmethoden:** 1.333 Titel, Median 0. 126 Titel sinken um mehr als 0,5 %, 22 steigen.
  - Am stärksten sinken französische, japanische und italienische Zykliker: Valeo −13,3 %, Teijin −9,3 %, Konica Minolta −9,2 %, Nexi −6,3 %, TotalEnergies −5,2 %.
  - Am stärksten steigen irische Titel und Entain (IM), um höchstens +1,9 %.
- **Rechenweg der Näherung:** EPV über den Anteil des Unternehmenswerts, Fair Value als gewichteter Mittelwert der Kernmethoden, ohne Spannen- und Kursgrenzen. Der genaue Abgleich folgt mit dem Probelauf (`bewertung_eingaben_v1`).

**Verzerrung:**
- Der Grenzsatz am Sitz ist nicht die tatsächliche Steuerquote eines Konzerns.
- Bisher schnitten Titel aus Hochsteuerländern zu gut ab (FR, JP, DE, IT). Sie verlieren jetzt im Ertragswert.
- Konzerne mit Sitz in Irland oder auf Inseln (Accenture, Medtronic, Linde, Aon, Glencore) zahlen meist deutlich mehr als 15 %. Für sie bleibt der Wert eher zu hoch. Die Untergrenze dämpft das, beseitigt es aber nicht.
- US-Titel rechnen mit 25,5 % statt 21 %. Das ist der Satz mit Bundesstaaten. Einzelne Firmen zahlen durch Abzüge weniger.
- Reedereien und Kreuzfahrt (Tonnagesteuer) zahlen fast keine Gewinnsteuer. Für sie ist jeder Satz zu hoch, also vorsichtig.

**Grenzen:**
- Keine eigene Steuerquote je Firma. Dafür fehlen Steueraufwand und Vorsteuergewinn im Fundamentalexport.
- Die ISIN zeigt den Sitz der Aktiengattung. Bei New Yorker Aktien ausländischer Firmen kann das die US-ISIN sein, etwa ASML (US-Satz 25,5 % statt NL 25,8 %).
- Die Tabelle enthält nur Länder, die im Universum vorkommen. Neue Länder fallen gekennzeichnet auf den Ersatz.

**Tests:** `valueapp-cf/tests/steuersatz.test.mjs`, 6 Tests. Sie decken ab:
- Methode und Quelle;
- Sätze je Land;
- Untergrenze mit sichtbarem OECD-Wert;
- Ersatz bei fehlender, falscher oder kleingeschriebener ISIN, fehlendem Land und abgelaufener Prüfung (letzter gültiger Tag);
- Richtung bei EPV und DCF, ohne Schulden kein Einfluss;
- Ausweis im Fair Value;
- Reverse DCF unverändert.

## 12.12.2026 · Wachstum aus drei Geschäftsjahren für DCF und faires KGV (umsatz_3j_v1, Entscheidung des Nutzers)

**Befund (Prüfung des Rechenwegs, 12.12.2026):** Zwei Bausteine nahmen das Umsatzwachstum nur des letzten Jahres (`revenue_growth`):
- die erste DCF-Phase (Startwachstum, fällt linear auf das Endwachstum);
- die Wachstumsstufe des fairen KGV (Stufen 0 bis 9).

Modellwahl und Endwachstum rechnen seit dem 19.11.2026 schon mit drei Geschäftsjahren. Eine Übernahme oder ein Ausnahmejahr ging so voll in zehn DCF-Jahre ein. Im Universum stand die Quelle des DCF-Startwachstums bei 1.339 von 1.342 Titeln auf „letztes Jahr“.

**Regel (`wachstumBasis` in `valuation.ts`, Methode `umsatz_3j_v1`):**

| Rang | Quelle (`quelle`) | Bedingung |
|---|---|---|
| 1 | `umsatz_3j` | Drei aufeinanderfolgende Geschäftsjahre in `reihe_umsatz`, alle Werte > 0 (`umsatzCagr3`, wie Endwachstum und Modellwahl) |
| 2 | `umsatz` | Ersatz: Umsatzwachstum des letzten Jahres |
| 3 | `gewinn` | Ersatz: Gewinnwachstum |
| 4 | `standard` | DCF 6 %, faires KGV 0 % (wie bisher) |

- **Unverändert:** Deckel im DCF (16 %, Wachstumsmodell 25 %), Untergrenze −3 %, Stufen des fairen KGV.
- **Mit umgestellt, damit nichts auseinanderläuft:**
  - DCF-Diagnose (Endwertanteil).
  - Szenario-Spreizung: ±50 % des genutzten Wachstums, mindestens 3 Punkte.
  - Szenarioverschiebung: `_wachstum_delta`, weil die Reihe selbst unverändert bleibt.
  - QA-Abgleich K1: Der Scanner speichert das genutzte Wachstum in `kgv_inputs.wachstum` und `wachstum_quelle`.
- **Kennzeichnung:**
  - Der Scanner exportiert `fv_wachstum` {value, source, method}; `ts_bewertung.FELDER` übernimmt das Feld.
  - Die Einzelanalyse zeigt unter „Berechnung und Datenqualität“ Wachstum und Quelle. Ein Ersatz ist gelb markiert.

**Wirkung:**
- Lokal nicht messbar: Die Umsatzreihen kommen erst im Workflow von ROIC, und lokal gibt es keine ROIC-Abrufe.
- Gemessen wird mit dem Probelauf `python ts_bewertung.py probelauf <eingaben> <alt.mjs> <neu.mjs> <ergebnis>` (bewertung_eingaben_v1). Voraussetzung: ein Artefakt `bewertung-eingaben` aus einem precompute-Lauf.
- Bis dahin ist nur die Richtung bekannt:
  - Nach einem Sprungjahr sinkt der DCF, und die KGV-Stufe fällt.
  - Bei beschleunigtem Wachstum steigt beides.
- Der Fair-Value-Verlauf markiert den Wechsel als Methodenänderung (neuer Scanner-Stand).

**Verzerrung:**
- **Abflauendes Wachstum:** Ein Titel mit zwei starken und einem schwachen Jahr bekommt mehr Wachstum als bisher. Das kann schönrechnen. Der Deckel von 16 % begrenzt es. Liegt das letzte Jahr deutlich unter dem Dreijahreswert, wird das nach dem Probelauf einzeln geprüft.
- **Beschleunigtes Wachstum:** Die neue Regel ist vorsichtiger. Das ist gewollt, weil ein einzelnes Jahr kein Trend ist.
- **Übernahmen:** Zwei Wachstumsschritte verdünnen eine Übernahme nur, sie bereinigen sie nicht. Das bleibt offen (DSV, ONEOK).
- **Währung:** Die Reihe steht in Berichtswährung, Wechselkurseffekte bleiben im Wachstum, wie bisher.
- **Ersatzwerte:** Titel ohne gültige Reihe (junge Notierungen, Lücken) behalten das letzte Jahr. Sie werden nicht besser oder schlechter gestellt als bisher, aber sichtbar gekennzeichnet.

**Grenzen:**
- Drei Geschäftsjahre sind zwei Wachstumsschritte. Mehr liefert `reihe_umsatz` nicht.
- Weiter mit dem letzten Jahr, nicht Teil dieser Entscheidung:
  - 12M-Ziel (Deckel 12 %);
  - Wachstumsaufschlag beim EV/EBITDA;
  - Forward-Composite.
- Der Python-Rückfall (`python-v1`, am 11.12.2026 bei 0 von 1.342 Titeln) kennt die Regel nicht.

**Tests:**
- `valueapp-cf/tests/wachstum-3j.test.mjs`, 9 Tests. Sie decken ab:
  - Quellenrang;
  - ungültige Reihen: Lücke, Null, negativ, ohne Jahr, zu kurz;
  - Deckel und Untergrenze;
  - DCF und Diagnose gleich;
  - KGV-Stufe;
  - Ausweis im Fair Value;
  - Szenario-Verschiebung und Spreizung;
  - QA-Abgleich mit und ohne gespeichertes Wachstum.
- Angepasst:
  - `terminal-growth.test.mjs`: Vergleich mit gleichem Startwachstum;
  - `qa-k1-kgv.test.mjs`: neue Beschriftung mit Quelle.

## 13.12.2026 · Geprüft und verworfen: Bruttomarge relativ zum Sektor im fairen KGV (kgv_marge_sektor_v1, Entscheidung des Nutzers)

**Anlass:** Im Ursachen-Audit der Verlässlichkeit (13.12.) lag das begründete KGV im Quality-Modell bei 146 Titeln am unteren Ende der Spanne. Je niedriger die Bruttomarge war, desto tiefer lag es. Die Vermutung: Die festen Margenstufen der Stufe `pos` im fairen KGV (< 30 % / 40 % / 50 % / 65 %) benachteiligen Branchen, deren Bruttomarge strukturell niedrig ist.

**Geprüfte Regel:**
- Margenäquivalent = Bruttomarge ÷ Sektormedian × 42,2 % (Universumsmedian).
- Darauf die bisherigen Stufen. Eine Firma genau auf dem Sektormedian erhält Stufe 2.
- Sektormediane aus den Eingaben vom 12.12.2026, 1.129 Titel mit 0 < Marge ≤ 1:

| Sektor | Median | Titel |
|---|---|---|
| Basic Materials | 28,9 % | 101 |
| Communication Services | 61,1 % | 23 |
| Consumer Cyclical | 33,3 % | 151 |
| Consumer Defensive | 46,9 % | 75 |
| Energy | 23,4 % | 36 |
| Financial Services | 65,6 % | 106 |
| Healthcare | 64,7 % | 105 |
| Industrials | 33,4 % | 267 |
| Technology | 48,8 % | 199 |
| Utilities | 42,9 % | 65 |

**Vorprüfung:** Begründetes KGV ÷ Median der übrigen eigenen Methoden, Quality-Modell, 585 Titel:

| Stufe | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| absolute Marge | < 30 %: 0,59 | 30–40 %: 0,65 | 40–50 %: 0,75 | 50–65 %: 0,93 | > 65 %: 0,99 |
| Marge relativ zum Sektor | < 0,7: 0,59 | 0,7–0,9: 0,64 | 0,9–1,1: 0,78 | 1,1–1,4: 0,90 | > 1,4: 0,92 |

Das Gefälle besteht auch innerhalb der Sektoren. Es kommt also nicht von der Branchenmischung. Zudem liegt das begründete KGV in allen Sektoren unter den übrigen Methoden: Healthcare 0,92, Consumer Defensive 0,90, Technology 0,75, Industrials 0,70, Utilities 0,45.

**Probelauf** (Eingaben `bewertung-eingaben-49007689100`, 1.342 Titel, main gegen Variante):

| | main | relativ | nur anheben (Maximum aus absolut und relativ) |
|---|---|---|---|
| Verlässlichkeit hoch | 360 | 348 | 366 |
| mittel | 863 | 875 | 861 |
| niedrig | 119 | 119 | 115 |
| Fair Value geändert | – | 329 | 137 |
| steigt / sinkt | – | 142 / 187 | 113 / 24 |
| Median der Änderung | – | −1,4 % | +3,1 % |
| Urteil geändert | – | 20 | 4 |

Variante „relativ“, Methodenstreuung je Sektor (besser / schlechter):

| Sektor | besser | schlechter |
|---|---|---|
| Industrials | 40 | 7 |
| Consumer Cyclical | 22 | 13 |
| Healthcare | 19 | 32 |
| Technology | 7 | 27 |
| Financial Services | 21 | 20 |
| gesamt | 119 | 112 |

- Die relative Marge senkt Titel in Sektoren mit hoher Marge, etwa GSK −13 % und Novartis −13 %. Dort lag das begründete KGV ohnehin schon am nächsten an den übrigen Methoden.
- Die Variante „nur anheben“ verbessert die Verlässlichkeit leicht, verschiebt aber fast nur nach oben (113 zu 24). Nach Grundsatz 8 ist das eine systematische Beschönigung.

**Entscheidung des Nutzers (13.12.):** Verworfen. Die Margenstufe bleibt absolut wie bisher. Es gibt keinen Code und kein neues Feld.

**Offene Frage, getrennt zu prüfen:** das Niveau des fairen KGV. Es liegt im Median bei 14,4, das tatsächliche KGV bei 24,2.
- Übereinstimmung der Methoden ist nicht dasselbe wie Richtigkeit.
- Ein Niveau, das auf Übereinstimmung abgestimmt ist, wäre eine Kalibrierung, die nicht gemessen wurde.
- Prüfmaßstab sind deshalb realisierte Kurse im Vorwärtstest (`VORWAERTSTEST.md`), nicht die Spanne.

**Prüfung des Niveaus (13.12.2026, Entscheidung des Nutzers: Niveau bleibt, keine Methodenänderung)**

Messung: Stand main (mit Finanzwerte-Änderung), Eingaben vom 12.12., 704 Quality-Titel.

| Größe | Median |
|---|---|
| faires KGV | 16,0 |
| tatsächliches KGV (662 mit positivem Gewinn) | 25,1 |
| faires ÷ tatsächliches KGV | 0,65 (Quartile 0,45 / 0,88) |
| begründetes KGV ÷ Kurs (617) | 0,66 |
| DCF ÷ Kurs (531) | 0,68 |
| EV/EBITDA ÷ Kurs (656) | 0,94 |
| Analystenziel ÷ Kurs (700) | 1,13 |
| Fair Value ÷ Kurs | 0,90 |

Urteile Quality: 530 meiden, 104 beobachten, 57 kauf, 13 „Daten prüfen“. Zum Vergleich faires ÷ tatsächliches KGV im Median: Finanzwerte 13 ÷ 14,4, Zykliker 13 ÷ 21, Inflection 27,5 ÷ 37.

Bestandteile (Median): Stabilität 2, Rentabilität 3, Marge 2, Burggraben 4, Wachstum 2.
- 131 Titel haben Rentabilität 0 (ungehebelte EKR unter 5 %), damit Burggraben 0.
- 103 davon haben ein positives KGV, 29 eine berichtete ROE ≥ 10 % (stark fremdfinanziert).
- Kein Titel erreicht die Obergrenze 42, keiner die Untergrenze 6.

| Bruttomarge | n | faires KGV | tatsächliches KGV |
|---|---|---|---|
| unter 30 % | 152 | 12,8 | 21,4 |
| 30–40 % | 119 | 14,5 | 26,5 |
| 40–50 % | 96 | 17,0 | 25,1 |
| 50–65 % | 129 | 20,7 | 27,8 |
| über 65 % | 148 | 24,5 | 26,0 |

| Umsatzwachstum (3 J.) | n | faires KGV | tatsächliches KGV |
|---|---|---|---|
| unter 0 % | 111 | 11,5 | 24,3 |
| 0–3 % | 107 | 14,5 | 23,8 |
| 3–7 % | 190 | 15,5 | 24,8 |
| 7–15 % | 194 | 20,0 | 26,1 |
| über 15 % | 60 | 20,8 | 31,2 |

Der Markt zahlt fast unabhängig von Marge und Wachstum rund 25. Die Stufen staffeln dagegen stark, vor allem nach der Marge.

Ursachen getrennt:
- **Kein Rechenfehler.** Die Stufen werden wie dokumentiert angewandt.
- **Formelvergleich.** Ein Gordon-KGV (Ausschüttung 60 %, EK-Kosten 8,5 %, Wachstum 4 %) ergibt etwa 14, Graham (8,5 + 2 × 5) etwa 18,5. Das Niveau 16 liegt dazwischen. Der Markt mit 25 unterstellt höheres Wachstum oder niedrigere Kapitalkosten.
- **Belege aus realisierten Kursen fehlen.**
  - Der Vorwärtstest läuft erst seit 19./21.11.; der 1M-Horizont ist um den 21.12. fällig.
  - Der Langfrist-Backtest (`backtest_langfrist_ergebnis.json`, S&P 500, Stand 08.12., n = 17.798, Anteil, der den Markt nach 1 Jahr schlägt, oberes gegen unteres Drittel):

    | Faktor | Spread |
    |---|---|
    | KGV | −5,0 Punkte |
    | Umsatzwachstum | +4,1 |
    | Margentrend | +5,2 |
    | Bruttomarge | −3,5 |

  - Das niedrige KGV schlug den Markt also öfter. Das spricht nicht für ein höheres Niveau, sagt aber auch nichts über das richtige Niveau, weil nur Ränge verglichen werden.
  - Der Margeneffekt ist mit dem KGV vermischt (hohe Marge, hohes KGV).
  - Die z-Werte sind wegen überlappender Monatsstichproben zu hoch.

Verworfene Wege:
- **Anlehnung an das Marktniveau** (Skala × Index-KGV ÷ langjähriges Mittel): Der Fair Value würde dem Kurs folgen. Das ist zirkulär.
- **Gordon-Formel statt Stufen:** Das Niveau bliebe ähnlich, die Reihenfolge änderte sich. Ohne Beleg gibt es keinen Grund für den Umbau.
- **Marge schwächer gewichten:** Der Beleg ist schwach (vermischt, nur S&P 500).

Verzerrung (Grundsatz 8):
- Das Niveau lässt Quality-Titel systematisch teurer aussehen als Finanzwerte (0,65 gegen 0,9 des tatsächlichen KGV). Das ist offen benannt, nicht behoben.
- Ein Anheben nur für Quality würde dagegen mehr Titel als die heutigen 57 auf „kauf“ heben, ohne dass ein Kursbeleg vorliegt.

**Nächste Prüfung:** nach dem 3M-Horizont des Vorwärtstests (etwa 21.02.2027). Maßstab ist, ob „Fair Value über Kurs“ bei Quality besser abschneidet als „unter Kurs“, getrennt nach Margenstufe.

Randbefund, nicht Teil dieser Prüfung: Sony (6758.T) hat im Datensatz einen Jahresgewinn von −327 Mrd. ¥ (EPS −54). Das ist vermutlich ein Sondereffekt der Abspaltung der Finanzsparte. Das wurde nicht geprüft.

## 13.12.2026 · Medianabstand nach Bandanteil (median_bandanteil_v1, Entscheidung des Nutzers)

**Anlass:** Probelauf vom 12.12. In `methodenFaktoren` zählten im Median für die Ausreißerprüfung auch Methoden, die selbst Faktor 0 erhalten. Ein Ertragswert knapp über null bestimmte so ohne eigenes Gewicht, wie stark die übrigen Methoden gedämpft werden:
- **Neste:** Ertragswert 0,04 € gegen ≤ 0; das reichte für einen Fair Value von −25 %, ausgelöst durch 1 Prozentpunkt Steuersatz.
- **Nippon Steel:** Ertragswert 68 ¥ bei Kurs 670 gegen ≤ 0; Fair Value +37 %.
- Auf denselben Eingaben verschob eine solche Methode bei 91 von 1.342 Titeln den Median.

**Regel:**
- Im Medianabstand zählt jede andere Methode nur mit ihrem Anteil `p = Zusatzfaktor × Bandfaktor`.
- Der Abstand ist der Erwartungswert über alle Teilmengen der anteiligen Methoden (Gewicht Π p bzw. 1 − p). Die beurteilte Methode zählt immer voll.
- Folgen:
  - Eine Methode mit Bandfaktor 0 wirkt wie nicht vorhanden.
  - Im Übergang des Bands wächst ihr Einfluss stetig.
  - Gibt es nur eine anteilige Methode, ist das genau `zusatz_anteilig_median_v1` (ohne + z × (mit − ohne)).
- Der Kursanker (oberer Median) bleibt unverändert. Der Bandfaktor hängt von ihm ab; ihn ebenfalls anteilig zu rechnen, wäre ein Zirkel.
- Begründetes KGV bei ARES: Es liegt selbst unter dem Band und zählt nun mit Zusatzfaktor × Bandfaktor. Der Buchwert wächst deshalb etwa mit z³ statt z², weiterhin stetig und monoton; die Endpunkte bleiben gleich.

**Probelauf** (Eingaben `bewertung-eingaben-49007689100`, 1.342 Titel, main gegen diese Änderung):

| | Titel |
|---|---|
| Fair Value geändert | 148 |
| steigt / sinkt | 124 / 21 |
| Median / Mittel der Änderung | +3,5 % / +5,9 % |
| über +15 % / unter −15 % | 22 / 4 |
| Urteil geändert | 4 („meiden“ → „beobachten“) |
| verlässlich ↔ nicht verlässlich | 8 / 2 |

- Größte Anstiege: 4183.T +44 %, Nebius +37 %, Avolta +34 %, Neste +33 % (17,43 → 23,20 €), Flex +29 %.
- Größte Rückgänge: BMW −25 %, Norsk Hydro −25 %, Carrefour −24 %, 7261.T −15 %.
- Nippon Steel bleibt bei 804,93 ¥. Der Ertragswert fällt dort schon auf main ganz weg, der Fair Value hängt aber nicht mehr am Steuersatz.
- Forvia: 17,65 → 16,91 €.

**Verzerrung:** Die Regel ist symmetrisch, die Daten sind es nicht. Bei den steigenden Titeln liegen die herausfallenden Methoden fast immer unter dem Band:

| Methode unter dem Band | Titel |
|---|---|
| DCF | 39 |
| Ertragswert | 24 |
| begründetes KGV | 11 |
| Buchwert | 10 |
| EV/EBITDA | 7 |

Bisher zog ein zusammengebrochener Cashflow- oder Ertragswert den Median nach unten. Hohe Methoden wie Buchwert oder EV/EBITDA galten dadurch eher als Ausreißer. Jetzt werden sie nur an den Methoden im Band gemessen. Titel mit schwacher Ertragslage bekommen deshalb im Schnitt einen höheren Fair Value. Das ist die Folge der Entscheidung vom 08.12., Methoden außerhalb des Bands kein Gewicht zu geben: Bewertet wird nicht mehr zusätzlich über den Median. Wer schwache Ertragskraft als Warnung braucht, findet sie im Ertragswert, in der Streuung und im Risikoscore, nicht im Fair Value.

**Tests:**
- Neu: `tests/median-bandanteil.test.mjs` (valueapp-cf, 6). Abgedeckt:
  - Nippon Steel und Neste mit den Originalwerten;
  - Stetigkeit über die Bandgrenze (Schritte ≤ 0,03);
  - unverändert, wenn alle Methoden im Band liegen;
  - ohne Kurs;
  - acht Methoden.
- Angepasst: `tests/kgv-anteilig-median.test.mjs` (z³ statt z²).
- App: `npm test` 708 OK.

## 13.12.2026 · Abschreibungskorrektur des EV/EBITDA-Ankers (ev_ebitda_abschreibung_v1, Entscheidung des Nutzers)

**Anlass:** Ursachen-Audit der Verlässlichkeit vom 13.12. Im Quality-Modell war EV/EBITDA die häufigste Methode am oberen Ende der Spanne (114 Titel). Der Abstand wuchs mit dem Anteil der Abschreibungen am EBITDA:

| Abschreibungsanteil | < 15 % | 15–25 % | 25–35 % | 35–50 % | > 50 % |
|---|---|---|---|---|---|
| EV/EBITDA ÷ übrige Methoden (Median) | 1,21 | 1,35 | 1,52 | 1,68 | 1,94 |

EBITDA überzeichnet bei hoher Kapitalintensität die Ertragskraft. Der Anker (Peers und Sektortabelle) sah das nicht.

**Regel:**
- Ankermultiple × (1 − eigener Anteil) ÷ (1 − Sektoranteil). Das entspricht EV/EBIT gegen dieselbe Vergleichsbasis.
- Eigener Anteil = 1 − EBIT/EBITDA. Sektoranteile (`DA_ANTEIL_SEKTOR`) = Median im Universum, Eingaben 12.12.2026, 1.143 Titel mit 0 < EBIT ≤ EBITDA. Real Estate hatte keine Stichprobe und nutzt `_default` (26,1 %).
- Faktor begrenzt auf 0,5–1,0 (`EV_DA_FAKTOR_MIN/MAX`): **nur Abschlag**.
- EBIT fehlt oder EBITDA ≤ 0: Faktor 1, Grund „EBIT fehlt, Anker ohne Abschreibungskorrektur“. Keine Schätzung.
- EBIT ≤ 0: Mindestfaktor 0,5.
- Nicht im Zykliker-Modell (eigene Zyklusmitte, Deckel 8,5×).
- Die Universumszeilen tragen kein EBIT, daher keine Peer-Anteile, nur die Sektortabelle.
- Ausgabe: `fv_ev_abschreibung` (Methode, Faktor, Anteil, Referenz, Sektor, Grund). Die Einzelanalyse zeigt die Zeile unter dem EV/EBITDA-Anker, bei fehlendem Anteil gelb.

**Warum nur Abschlag:** Der erste Probelauf mit 0,5–1,5 verschlechterte die Streuung bei anlagenarmen Firmen (< 15 %: 77 schlechter, 16 besser). EV/EBITDA lag dort schon vorher 21 % über den übrigen Methoden. Ein Aufschlag hätte anlagenarme Firmen zusätzlich geschönt.

**Probelauf** (Eingaben `bewertung-eingaben-49007689100`, 1.342 Titel, main gegen diese Änderung):

| | Titel |
|---|---|
| Faktor im Band (< 1) | 424 |
| nur Abschlag, Faktor 1 | 398 |
| EBIT fehlt, Faktor 1 | 140 |
| unter Mindestfaktor begrenzt | 48 |
| EBIT ≤ 0, Faktor 0,5 | 7 |
| Fair Value geändert (361 Quality, 4 Inflection) | 365 |
| sinkt / steigt | 345 / 20 |
| Median / Mittel der Änderung | −3,7 % / −5,7 % |
| unter −15 % / über +15 % | 44 / 7 |
| Urteil „beobachten“ → „meiden“ | 7 |
| nicht verlässlich → verlässlich / umgekehrt | 30 / 13 |

| Verlässlichkeit | hoch | mittel | niedrig |
|---|---|---|---|
| main | 360 | 863 | 119 |
| neu | 374 | 866 | 102 |

Streuung der Methoden (Median) je Abschreibungsanteil:

| Anteil | Titel | vorher | nachher | besser / schlechter |
|---|---|---|---|---|
| < 15 % | 213 | 1,81 | 1,81 | 0 / 0 |
| 15–25 % | 179 | 1,78 | 1,77 | 16 / 0 |
| 25–35 % | 149 | 2,05 | 1,96 | 70 / 10 |
| 35–50 % | 180 | 2,21 | 1,96 | 113 / 8 |
| > 50 % | 106 | 2,33 | 1,96 | 63 / 11 |

- Größte Rückgänge: Pegasystems (P) −52 % (Faktor 0,5), Enel −38 %, Avolta −38 %, WPP −35 %.
- Microsoft 452,78 → 448,26 $; AT&T 40,34 → 39,46 $ (hoch → mittel). Micron unverändert (Zykliker).
- **Anstiege trotz Abschlag (20):** Zwei Mechanismen der bestehenden Gewichtung:
  - OMC, Twilio: Der niedrigere EV/EBITDA-Wert rückt weiter von den übrigen Methoden weg und verliert über den Medianabstand Gewicht (`median_bandanteil_v1`).
  - Carrefour +98 %: Der EV/EBITDA-Wert sinkt von 4,6× auf 3× Kurs und rückt damit vom Bandfaktor 0 auf 0,41. Die Eingaben sind auffällig (EV/EBITDA 1,85, Buchwert-Methode 62 € bei Kurs 13,55 €). Offener Datenpunkt, nicht Teil dieser Änderung.

**Verzerrung:** Die Regel trifft kapitalintensive Branchen (Versorger, Telekom, Handel, Werbeagenturen mit Leasing): Sie werden niedriger bewertet. Das ist gewollt, weil Abschreibungen echte Reinvestition sind. Anlagenarme Firmen bekommen keinen Aufschlag und bleiben damit eher zu hoch, wie vorher. Leasing nach IFRS 16 erhöht EBITDA und Abschreibungen; die Regel behandelt es wie eigene Anlagen. Die Sektortabelle ist ein Stichtagsmedian und keine Kalibrierung.

**Grenzen:** Keine Peer-Anteile (EBIT fehlt im Universum). 140 Titel ohne EBIT bleiben unkorrigiert und gekennzeichnet. Zykliker unverändert, ihr EV/EBITDA-Problem (44 Titel am unteren Ende) bleibt offen.

**Tests:** `tests/ev-abschreibung.test.mjs` (valueapp-cf, 12): kapitalintensiv, anlagenarm ohne Aufschlag, genau Sektoranteil, Mindestfaktor, EBIT ≤ 0, EBIT fehlt/nicht endlich, EBITDA ≤ 0, EBIT > EBITDA, unbekannter Sektor, Faktor stets in [0,5; 1,0], Wirkrichtung im Quality-Modell, keine Wirkung bei Zyklikern. `npm test` 720 OK, Build OK, tsc unverändert 1.013.

## 12.12.2026 · Probelauf für Fair-Value-Änderungen (bewertung_eingaben_v1, Entscheidung des Nutzers)

**Anlass:** Die Prüfung des Rechenwegs vom 12.12.2026 fand mehrere Annahmen aus der Anfangszeit:
- Steuersatz 21 % für alle Länder.
- Wachstum aus einem einzigen Jahr.
- KBV der Finanzwerte fest 1,3.
- Zykliker-Deckel 8,5× auf schon geglättete EBITDA.

Eine Änderung am Fair Value ließ sich bisher nicht vorab messen. Die Rohdaten je Titel entstehen nur im Workflow, weil nur er die Schlüssel der Anbieter hat, und wurden nicht gespeichert.

**Neu:**
- `ts_bewertung.anwenden` schreibt die Eingaben beider Bewertungsdurchgänge in eine gzip-JSON-Datei, sobald `BEWERTUNG_EINGABEN` gesetzt ist. Die Datei enthält:
  - die Eingaben je Titel,
  - das Peer-Universum des ersten Durchgangs,
  - die Zinsdatei, einmal statt je Titel,
  - `inputIdentity` (Notierung, ISIN, Währung, Wertpapierart, Aktiengattung),
  - Prüfsumme des Inhalts, Prüfsumme des Scanner-Builds und den Zeitpunkt.
- `precompute-3tage` lädt die Datei als Artefakt `bewertung-eingaben-<Lauf>` hoch, 30 Tage aufbewahrt, nicht im Repo.
- Schlägt die Sicherung fehl, läuft die Bewertung unverändert weiter. Der Fehler steht im Zähler `eingaben_gesichert`.
- `python ts_bewertung.py probelauf <eingaben.json.gz> <scanner_alt.mjs> <scanner_neu.mjs> <ergebnis.json>` rechnet dieselben Eingaben mit zwei Builds in beiden Durchgängen. Ausgegeben werden die abweichenden Felder je Titel: Modell, Fair Value, Upside, Verlässlichkeit, Urteil, Streuung.
- Vor dem Rechnen prüft `eingaben_laden` Schema, Methode und Prüfsumme.

**Wirkung auf den Lauf:** keine. Fair Values und Scores bleiben gleich. Die Datei ist nur ein zusätzliches Artefakt.

**Grenzen:**
- Der Probelauf misst nur den Rechenweg. Daten, die erst ein neuer Abruf liefern würde (neue Felder der Anbieter), sind nicht enthalten.
- Eine Methode, die zusätzliche Eingaben braucht, lässt sich erst nach einem Lauf mit erweiterter Eingabe messen.
- Artefakte verfallen nach 30 Tagen.

**Tests** (`tests/test_ts_bewertung.py`, Klasse `ProbelaufEingaben`, 5 neu):
- Sichern und Laden mit Identität und einmaliger Zinsdatei.
- Ohne Variable entsteht keine Datei.
- Scheitert die Sicherung, läuft der Lauf weiter.
- Eine manipulierte Prüfsumme oder eine fremde Methode wird abgelehnt.
- Probelauf mit zwei Builds: Abweichung erkannt, gleiche Builds ohne Abweichung, Ausfall eines Builds als Fehler.

### 12.12.2026 · Probelauf auf dem Lauf 49007689100 (Zyklik v2, Wachstum 3J, Steuersatz)

**Eingaben:** Artefakt `bewertung-eingaben-49007689100`, erzeugt 12.12.2026 20:47 UTC, 1.342 Titel, sha256 `103b80f8…af3eda`. Jede Änderung ist einzeln gerechnet, alter gegen neuen Build:

| Änderung | Build alt → neu |
|---|---|
| Zyklik v2 | a2466663c5 → ff62322240 |
| Wachstum 3J | ff62322240 → b07a5f1b6f |
| Steuersatz | 4cf2614f6c → 7548beaa7b |

| Änderung | Titel mit Abweichung | Fair Value geändert | runter / hoch | Median | über ±15 % | Urteil geändert | verlässlich ↔ nicht |
|---|---|---|---|---|---|---|---|
| Zyklik v2 | 84 (77 mit anderem Modell) | 82 | 44 / 38 | −3,6 % | 53 | 14 | 7 / 6 |
| Wachstum 3J | 745 | 682 | 323 / 339 | +0,1 % | 44 | 18 | 21 / 21 |
| Steuersatz | 445 | 357 | 142 / 132 | 0,0 % | 3 | 2 | 5 / 10 |

**Zyklik v2:** Die großen Sprünge kommen vom Modellwechsel selbst:

| Titel | Modell alt → neu | Fair Value |
|---|---|---|
| Tesla | quality → cyclical | −74 % |
| GTT | inflection → cyclical | −64 %, Urteil „kauf“ → „meiden“ |
| Airbnb | quality → cyclical | −56 % |
| GE Vernova | cyclical → quality | +121 % |
| Cardinal Health | cyclical → quality | +122 % |
| Palantir | cyclical → inflection | 53,95 → 68,00 $ |
| DoorDash | cyclical → inflection | 79,76 → 130,75 $ |
| Okta | cyclical → quality | 134,48 → 139,40 $ |

**Wachstum 3J:** Im Mittel neutral. Ausreißer sind Titel, deren Dreijahreswachstum stark vom Einjahreswert abweicht: Big Yellow +70 %, NextEra +43 %, Apollo −31 %.

**Steuersatz gegen die Vorabschätzung:**
- Die Schätzung (126 runter, 22 hoch) galt nur für die Kernmethoden Ertragswert und faires KGV. Im ganzen Fair Value steigen mehr Titel, weil ein höherer Satz über den Steuervorteil der Schulden den WACC im DCF senkt.
- Valeo (Schätzung −13 %) entspricht Forvia mit −13,4 %. Der Grund ist derselbe: Der Ertragswert fällt von 20,02 auf 12,97 €.

**Die drei Ausreißer über ±15 %** (nachgerechnet mit protokollierten Methodenwerten im Scannerpfad):

| Titel | Fair Value | Satz | Ursache |
|---|---|---|---|
| Nippon Steel (5401.T) | +37 % | 29,74 % statt 21 % | Ertragswert bei 21 %: 68 ¥ (Kurs 670), Faktor 0. Bei 29,74 % ist er ≤ 0 und entfällt ganz. Ohne ihn steigt der obere Median der Methoden. Der Buchwert bekommt Faktor 0,345 statt 0,016, EV/EBITDA 0,829 statt 1. |
| Neste (NESTE.HE) | −25 % | 20 % statt 21 % | Der Fair Value ist der ungeglättete Wert (Schutzregel der Zyklusmitte). Ungeglättet ist der Ertragswert bei 21 % ≤ 0 und fehlt. Bei 20 % ist er knapp positiv (0,04 €), Faktor 0. Allein seine Anwesenheit verschiebt den Median, EV/EBITDA bekommt Faktor 0,733 statt 0,20. |
| Nissan (7201.T) | −27 % | 29,74 % statt 21 % | Hebel: Nettoschulden 7,34 Bio. ¥ (einschließlich Absatzfinanzierung) bei 0,83 Bio. ¥ Börsenwert. NOPAT −11 % halbiert den Ertragswert (570 → 275 ¥). Zusätzlich bekommt EV/EBITDA Faktor 0,379 statt 0. |

**Befund:**
- Ein Fehler im Steuersatz liegt nicht vor.
- Zwei der drei Ausreißer (Nippon Steel, Neste) zeigen eine verbliebene Kante in `methodenFaktoren`: Der obere Median, der Kursanker und Ausreißerfaktoren bestimmt, zählt alle Methoden mit positivem Wert. Das gilt auch für Methoden, die selbst Faktor 0 erhalten. Ein Ertragswert nahe null wirkt so ohne eigenes Gewicht auf die Gewichte der anderen Methoden. Wechselt er das Vorzeichen, springt der Fair Value.
- Gemessen auf denselben Eingaben (Build 7548beaa7b, Hauptdurchgang):
  - 255 von 1.342 Titeln haben eine Methode mit Faktor 0 (ohne Analystenziel);
  - bei 91 davon verschiebt sie den oberen Median, darunter 2768.T, 3401.T, 4005.T, 6861.T und 7201.T.
- Der dritte Fall (Nissan) ist eine echte Hebelwirkung. Fraglich ist dort die Eingabe: Schulden der Absatzfinanzierung stecken in den Nettoschulden. Das betrifft Industriekonzerne mit Finanzsparte allgemein.

**Offen (Methodenentscheidung, nicht umgesetzt):**
- Median nur über Methoden mit Faktor > 0 bilden oder Methoden anteilig zu ihrem Faktor einrechnen, wie `zusatz_anteilig_median_v1`.
- Schulden der Finanzsparte im Ertragswert und im EV/EBITDA abziehen (`finanzsparte` sperrt bisher nur den DCF).

## 13.12.2026 · Grund der Verlässlichkeit je Titel (fv_verlaesslichkeit_grund_v1, Entscheidung des Nutzers)

**Anlass:** Micron stand seit dem 11.12. auf „niedrig“ (Einführung der Zyklusmitte, Fair Value 818 → 518 $), ohne dass die App den Grund nannte. Ziel des Nutzers ist eine hohe Verlässlichkeit überall. Dafür muss zuerst je Titel sichtbar sein, was sie begrenzt.

**Neu:**
- `verlaesslichkeitGrund` (`valuation.ts`) erklärt die Stufe. Stufe und Fair Value bleiben unverändert.
- Ursachen in Prüfreihenfolge:
  1. gesperrt (Datenprüfung oder Kernausfall);
  2. Rückfall;
  3. zu wenige tragende Methoden (unter 3 einschließlich Analystenziel), mit den offenen oder gedämpften Methoden;
  4. Spanne der eigenen Methoden über 35 %;
  5. einig, aber begrenzt (Deckel oder Unternehmensphase).
- Treiber der Spanne ist die Methode, ohne die die Spanne am kleinsten wäre (ab drei Methoden). Bei zwei Methoden ist es die weiter von der Mitte entfernte.
- Scanner-Feld `fv_verlaesslichkeit_grund`. Die App zeigt den Text unter „Verlässlichkeit“ im Fazit und unter „Berechnung und Datenqualität“.

**Messung** (Eingaben `bewertung-eingaben-49007689100`, Stand main 13.12. mit `median_bandanteil_v1`, 1.342 Titel):

| Stufe | Ursache | Titel |
|---|---|---|
| hoch | einig | 360 |
| mittel | Spanne 35–90 % | 563 |
| mittel | zu wenige Methoden | 270 |
| mittel | einig, begrenzt (Deckel/Phase) | 30 |
| niedrig | Spanne über 90 % | 107 |
| niedrig | gesperrt | 9 |
| niedrig | zu wenige Methoden | 3 |

Widersprüche zwischen „hoch“ und „einig“: 0.

**Häufigste Treiber der Spanne:**

| Modell | Methode | Lage | Titel |
|---|---|---|---|
| quality | begründetes KGV | unten | 146 |
| quality | EV/EBITDA | oben | 114 |
| quality | DCF | unten | 76 |
| cyclical | Ertragswert | unten | 50 |
| cyclical | EV/EBITDA | unten | 44 |
| financial | begründetes KGV | unten | 35 |
| financial | Buchwert | unten / oben | 34 / 28 |
| cyclical | Buchwert | oben | 29 |

- Micron: „Spanne der eigenen Methoden 120 %; treibend: EV/EBITDA (am oberen Ende), ohne sie 5 %“. Buchwert (219 $) und Ertragswert zur Zyklusmitte (230 $) sind sich einig, EV/EBITDA zur Zyklusmitte liegt bei 496 $. Kurs 757 $, Analystenziel 1.432 $.
- Die Marge stieg in einem Jahr von 23 % auf 82 %. Diese Unsicherheit ist echt.

**Befunde für die nächsten Methodenentscheidungen** (gemessen, nicht umgesetzt; quality, alle Titel mit mindestens zwei eigenen Methoden):

EV/EBITDA ÷ übrige Methoden, nach Anteil der Abschreibungen am EBITDA:

| Abschreibungen ÷ EBITDA | < 15 % | 15–25 % | 25–35 % | 35–50 % | > 50 % |
|---|---|---|---|---|---|
| Median | 1,21 | 1,35 | 1,52 | 1,68 | 1,94 |

Der Anker (Mittel aus Vergleichsfirmen und Sektortabelle) berücksichtigt die Kapitalintensität nicht. EBITDA überzeichnet bei hohen Abschreibungen die Ertragskraft.

Begründetes KGV ÷ übrige Methoden, nach Bruttomarge:

| Bruttomarge | < 30 % | 30–40 % | 40–50 % | 50–65 % | > 65 % |
|---|---|---|---|---|---|
| Median | 0,58 | 0,67 | 0,72 | 0,85 | 0,95 |

Die Punkteskala des fairen KGV (7 + Stabilität + Eigenkapitalrendite × Bruttomarge + Wachstum) nutzt die Bruttomarge als Burggraben. Sie bestraft damit Handel und Industrie strukturell. Das faire KGV liegt im Median bei 14,4, das tatsächliche bei 24,2. Die Skala ist nicht kalibriert.

**Grenzen:**
- Der Treiber ist eine rechnerische Zuordnung (größte Verringerung der Spanne), kein Nachweis, dass diese Methode falsch liegt.
- Die Phasenbegrenzung wird nur genannt, wenn die Methoden sonst „hoch“ ergeben hätten.

**Tests:** `tests/verlaesslichkeit-grund.test.mjs` (valueapp-cf, 5). Abgedeckt:
- Micron mit Originalwerten;
- Treiber unten;
- zu wenige Methoden;
- gesperrt und Rückfall;
- begrenzt durch Phase oder Deckel;
- einig.

App: `npm test` 713 OK. Probelauf gegen main: kein Fair Value geändert (1 Titel mit 1 Cent Rundungsrauschen, das auch zwischen zwei Läufen desselben Builds auftritt).

## 13.12.2026 · Nettoschulden-Prüfung (nettoschulden_pruefung_v1, Entscheidung des Nutzers)

**Anlass:** Carrefour lag im Probelauf zur Abschreibungskorrektur mit +98 % auffällig hoch. Ursache war ein Fehler im eigenen Code: Es fehlte eine Plausibilitätsprüfung der Nettoschulden.
- Der Yahoo-Jahresabschluss meldet Gesamtschulden von 5,26 Mrd. € bei 6,18 Mrd. € Kasse.
- Die App bildete daraus Nettoschulden von −0,92 Mrd. €, also eine Nettokasse, und ersetzte damit den ROIC-Wert von 4,15 Mrd. €.
- Laut Geschäftsbericht betragen die Nettofinanzschulden zum 31.12.2025 3,965 Mrd. € (Pressemitteilung Q4/GJ 2025, carrefour.com).

**Bestand** (Eingaben 12.12.2026, bewertete Werte nach Ergänzung und Umrechnung, 1.342 Titel):

| Befund | Titel |
|---|---|
| Nettoschulden = Gesamtschulden − Kasse (stimmig) | 1.238 |
| Abschluss höher als ROIC (≥ 0,5× EBITDA): ROIC ließ Schulden weg, Abschluss gilt zu Recht | 196 |
| **A:** Abschluss niedriger als ROIC (≥ 0,5× EBITDA) | 3 (Carrefour, VYLR, MET) |
| **B:** Nettoschulden = −Kasse, obwohl dieselbe ROIC-Zeile Schulden meldet | 20 (13 ohne Finanzwerte) |
| Nettoschulden fehlen | 11 |

- Bei B kommt der Wert aus dem ROIC-Bilanzfeld `net_debt` (Pipeline `roic.py`). Das Feld enthält dort nur die negative Kasse.
- Die Einzelanalyse rechnet dagegen schon immer Schulden minus Kasse (`roic.ts`). Screener und Einzelanalyse wichen bei diesen Titeln deshalb voneinander ab.
- Beispiele für weggelassene Schulden, als Vielfaches des EBITDA: NTN 7,8×, Kawasaki Heavy 5,3×, E.ON 4,75×, SFS 3,0×, Knorr-Bremse 1,8×, Vestas 1,6×.

**Regeln** (`fundamental-supplement.ts`):
- **A (Quellenwiderspruch):**
  - Bedingung: Die Nettoschulden aus dem Jahresabschluss liegen um mindestens `ND_QUELLEN_ABWEICHUNG_EBITDA` = 0,5 × EBITDA unter denen der ROIC-Zeile.
  - Verglichen werden Beträge, beide bezogen auf das EBITDA des Abschlusses.
  - Geprüft wird nur, wenn ROIC-Zeile und Abschluss dieselbe Währung haben; sonst bleibt der Fall ungeprüft.
  - Folge: Die Nettoschulden bleiben offen, EBITDA und EBIT entfallen. Damit entfallen EV/EBITDA, DCF und Ertragswert, jeweils mit Grund.
  - Nach oben gilt der Abschluss.
  - Bewusst nicht gewählt: der höhere Wert. Er wäre ohne Nachweis.
- **B (Schulden weggelassen):**
  - Bedingung: |Nettoschulden + Kasse| ≤ `ND_KASSE_TOLERANZ` = 0,5 % von (Schulden + Kasse), und die Schulden betragen mindestens `ND_SCHULDEN_MIN_ANTEIL` = 5 % davon.
  - Folge: Nettoschulden = Gesamtschulden − Kasse derselben Zeile. Gekennzeichnet mit `net_debt_anbieter` und Hinweis.
- Ausgabe:
  - `nettoschulden_pruefung` mit Methode, Regel und Werten;
  - in der Einzelanalyse eine gelbe Zeile mit dem Grund.

**Erster Probelauf verworfen:** Regel A verglich zunächst die Nettoschulden je EBITDA der jeweiligen Quelle. Sie schlug dadurch bei 73 statt 3 Titeln an, etwa bei Datadog (ROIC-EBITDA 51× gegen 4,5×) und Boeing (+238 %).

**Probelauf** (Eingaben `bewertung-eingaben-49007689100`, 1.342 Titel, main gegen diese Änderung):

| | Titel |
|---|---|
| Regel A / Regel B ausgelöst | 3 / 20 |
| Fair Value geändert | 21 (15 durch die Regeln, 6 als Folge über Peer-Mediane im 2. Durchgang, −0,3 bis −2,7 %) |
| sinkt / steigt | 18 / 3 |
| Verlässlichkeit hoch / mittel / niedrig | 374 / 865 / 103 → 375 / 865 / 102 |
| Urteil geändert | 3 |

- NTN: 1.288 → 727 ¥ (−44 %).
- Carrefour: 23,27 → 13,97 € (−40 %), EV-Methoden offen.
- Kawasaki Heavy: 1.894 → 1.525 ¥ (−20 %), Verlässlichkeit hoch → niedrig.
- E.ON: 26,67 → 21,67 € (−19 %).
- Knorr-Bremse: 71,08 → 58,75 € (−17 %).
- VYLR: 65,23 → 84,94 $ (+30 %).
  - Mit offenen Nettoschulden entfallen auch DCF und Ertragswert.
  - Es bleiben begründetes KGV, Buchwert und Analystenziel.
  - Offen heißt hier: weniger Methoden, nicht vorsichtiger.
- Vestas und Evolution: nahezu unverändert. Ihre EV-Methoden hatten wegen des Bandfaktors schon vorher kein Gewicht.

**Verzerrung:** Regel B nimmt Firmen mit hoher Verschuldung die zu gute Bewertung. Bisher sahen gerade die am höchsten verschuldeten (NTN, Kawasaki, E.ON) am besten aus. Regel A trifft nur Quellenwidersprüche nach unten. Dass der Abschluss bei 196 Titeln höhere Schulden meldet, bleibt unangetastet; der vorsichtigere Wert gilt dort bereits.

**Grenzen:**
- Die Einzelanalyse lädt das ROIC-Bilanzfeld `net_debt` nicht. Regel A greift dort nicht, Carrefour und VYLR zeigen dort weiter eine Nettokasse. Behebung: Der Worker lädt den ROIC-Bilanzendpunkt zusätzlich, mittlerer Aufwand.
- 11 Titel ohne Nettoschulden bleiben wie bisher ohne EV-Methoden.
- ROIC-Zeilen, deren Nettoschulden anders als Schulden − Kasse definiert sind (z. B. Nordic Semiconductor), bleiben ungeprüft.

**Tests:** `tests/nettoschulden-pruefung.test.mjs` (valueapp-cf, 12). Abgedeckt:
- Carrefour, E.ON;
- Abschluss höher als ROIC;
- Schwelle;
- Umrechnung und abweichende Währung;
- abweichendes ROIC-EBITDA (Datadog);
- Leasing-Bereinigung;
- fehlende oder ungültige Felder;
- A vor B.

`npm test` 737 OK, Build OK, tsc unverändert 1.013.

## 13.12.2026 · Zykliker: begründetes KBV, Abschreibungskorrektur, Schutzregel (kbv_zyklus_v1, ev_abschreibung_zykliker_v1, zyklus_korrektur_schutz_v1, Entscheidung des Nutzers)

**Anlass:** Bei Zyklikern war die Verlässlichkeit am schwächsten.

**Ursachen-Audit** (325 Zykliker, main nach #208):
- Verlässlichkeit: 77 hoch, 216 mittel, 32 niedrig.
- Häufigste Ursache der Streuung zwischen den Methoden:
  - EV/EBITDA: 71 Titel;
  - Ertragswert: 51 Titel;
  - Buchwert: 43 Titel.

| Befund | Messung |
|---|---|
| Buchwert-Wert ÷ übrige Methoden, nach Eigenkapitalrendite | < 5 %: 1,96 · > 20 %: 0,72 |
| EV/EBITDA ÷ Ertragswert, nach Anteil der Abschreibungen am EBITDA | < 20 %: 1,17 · > 50 %: 1,81 |

- Der feste Ziel-KBV von 1,8 überbewertete renditeschwache Zykliker und unterbewertete renditestarke.
- Der EV/EBITDA-Anker ignorierte bei Zyklikern die Abschreibungen. Die Korrektur `ev_ebitda_abschreibung_v1` galt bisher nur für Quality und Inflection.

**Regeln** (`valuation.ts`):

| Regel | Inhalt |
|---|---|
| `kbv_zyklus_v1` | Ziel-KBV = Eigenkapitalrendite zur Zyklusmitte ÷ Eigenkapitalkosten (Gordon ohne Wachstum), begrenzt auf `KBV_ZYKLUS_MIN` 0,5 bis `KBV_ZYKLUS_MAX` 3,0. |
| Eigenkapitalrendite zur Zyklusmitte | Ø Jahresgewinn (Nettomarge × Umsatz) der jüngsten 4–5 aufeinanderfolgenden Jahre der Reihe `zyklus_jahresreihe_v1` ÷ heutiges Eigenkapital (Buchwert je Aktie × Aktien). Abgeleitet und so gekennzeichnet. |
| Eigenkapitalkosten | Zins + Beta × 5 %. Untergrenze ist Zins + `WACC_FLOOR_SPREAD` 4 %, wie im DCF. |
| offen mit Grund | Buchwert oder Aktienzahl fehlt; Gewinnreihe fehlt oder hat eine andere Methode; weniger als 4 Jahre oder eine Lücke; jüngstes Jahr älter als 2 Jahre; Nettomarge außerhalb von ±100 %. Dann entfällt die Buchwert-Methode. Kein Rückfall auf 1,8. |
| `ev_abschreibung_zykliker_v1` | Abschreibungsfaktor (0,5–1,0) wie bei Quality. Er wird auf das gedeckelte Multiple angewandt: min(Anker, 8,5) × Faktor. |
| `zyklus_korrektur_schutz_v1` | Vergleichslauf ohne beide Korrekturen (KBV 1,8, Faktor 1). Senken die Korrekturen nur, gilt höchstens dessen Fair Value. Heben sie nur, gilt mindestens dieser. Bei gemischter Richtung gibt es keinen Schutz; das ist gekennzeichnet. |

- Ausgabe:
  - `fv_kbv_zyklus` und `fv_korrektur_schutz` je Titel;
  - in der Einzelanalyse eine Zeile zur Buchwert-Methode, bei Schutz oder gemischter Richtung eine weitere.

**Frühere Ablehnung (29.11., `methoden_ausreisser_v1`):**
- Damals wurde ein begründetes KBV aus der laufenden Eigenkapitalrendite gemessen und verworfen.
- Bei Zyklikern stieg der Abstand zum Median damals von 1,63 auf 2,01, die Fälle über 3× von 36 auf 74.
- Mit der Rendite zur Zyklusmitte sinkt er heute von 1,84 auf 1,66, die Fälle über 3× von 72 auf 45.
- Der Unterschied liegt in der Gewinnbasis: Die laufende Rendite eines Zyklikers misst den Zykluspunkt, nicht die Ertragskraft.

**Verworfene Varianten** (alle auf denselben Eingaben, Verlässlichkeit gesamt vorher 375 / 865 / 102):

| Variante | hoch / mittel / niedrig | FV geändert | > +15 % / < −15 % | Befund |
|---|---|---|---|---|
| nur KBV | 369 / 867 / 106 | 301 | 25 / 92 | Lumentum +167 %, AT&S +108 % |
| nur Abschreibungsfaktor | 369 / 876 / 97 | 172 | 32 / 41 | AT&S +194 %: gesenkte EV-Methode fiel aus dem Band, es blieb nur das Analystenziel |
| beide ohne Schutz | 378 / 865 / 99 | 305 | 26 / 123 | 15 der Anstiege über 15 % aus Bandeffekten: Shin-Etsu-Chemical (4004.T) +135 %, Micron 517 → 650 $ |
| beide mit Schutz, Kosten ohne Untergrenze | – | – | – | Oji 3 % Eigenkapitalkosten, Mitsui & Co 5 %: Ziel-KBV nur durch niedrige Zinsen hoch |

**Probelauf** (gewählte Fassung, Eingaben `bewertung-eingaben-49007689100`, 1.342 Titel, main gegen diese Änderung; Bündel identisch mit dem PR-Stand):

| | Wert |
|---|---|
| Verlässlichkeit gesamt hoch / mittel / niedrig | 375 / 865 / 102 → 383 / 867 / 92 |
| Verlässlichkeit Zykliker | 79 / 214 / 32 → 87 / 216 / 22 |
| Fair Value geändert | 250 (249 Zykliker, 1 Inflection über Peer-Mediane) |
| steigt / sinkt | 38 / 212 |
| Median der Änderung | −18,4 % |
| > +15 % / < −15 % | 6 / 135 |
| Urteil beobachten → meiden | 26 |
| Schutzregel | senkt 256 (davon 37 geschützt), hebt 40 (10 geschützt), gemischt 24, keine 5 |
| KBV offen | 21 von 325 |
| KBV an der Grenze | 71 bei 0,5, 24 bei 3,0 |
| Median Ziel-KBV / Eigenkapitalkosten | 1,13 / 8,9 % |
| Abschreibungsfaktor Zykliker | Median 0,907; unter 1 bei 190, Mindestfaktor 0,5 bei 56 |

Beispiele:
- **Micron:**
  - Fair Value unverändert 516,57 $, weil die Schutzregel greift.
  - Ziel-KBV 0,82: Rendite zur Zyklusmitte 14 %, Kosten 17,2 %.
  - Verlässlichkeit niedrig → mittel.
- **Größte Rückgänge:**
  - Vodafone −69 %;
  - Evonik −61 %;
  - Charles River −59 %;
  - Intel −57 %, Rendite zur Zyklusmitte 1,8 %.
  - Alle vier liegen auf dem Mindest-KBV 0,5 und haben einen hohen Abschreibungsanteil.
- **Größte Anstiege**, jeweils Richtung „hebt“ oder „gemischt“:
  - Nippon Yusen (9104.T) +94 %: Ziel-KBV 2,5 bei 16,7 % Rendite;
  - Ferrovial +82 %;
  - weiter Phillips 66, LyondellBasell, Holcim und Ball mit +24 bis +31 %.

**Verzerrung:**
- Die Regeln nehmen renditeschwachen und anlagenintensiven Zyklikern die zu gute Bewertung. Gerade sie sahen mit KBV 1,8 und unkorrigiertem EV/EBITDA bisher am günstigsten aus.
- Renditestarke Zykliker steigen nur, wenn der Vergleichslauf das zulässt.
- Das Mindest-KBV 0,5 begrenzt den Abschlag bei Verlustphasen. Es kann Firmen mit dauerhaft negativer Rendite noch zu gut aussehen lassen; das betrifft 71 Titel.

**Grenzen:**
- Die Rendite zur Zyklusmitte teilt alte Gewinne durch das heutige Eigenkapital. Nach Kapitalerhöhungen oder Rückkäufen ist das schief.
- Die Spanne 0,5–3,0 und die 4–5 Jahre sind gesetzt, nicht kalibriert.
- Ein Rückgang des Medians um 18 % ist eine große Verschiebung. Sie wird im Vorwärtstest beobachtet und ist kein Kauf- oder Verkaufssignal.

## 13.12.2026 · Nettoschulden-Prüfung auch in der Einzelanalyse (Nachtrag zu nettoschulden_pruefung_v1)

**Korrektur 13.12.2026:** Der ursprüngliche Befund war falsch.
- Behauptet war: Regel A wirke in der Einzelanalyse nicht, Carrefour zeige dort weiter eine Nettokasse. Diese Annahme war aus dem Unternehmenswert des Screeners abgeleitet und nicht geprüft.
- Ein Screenshot der Einzelanalyse vom 13.12. (vor dieser Änderung) zeigt das Gegenteil: „Nettoschulden offen: Jahresabschluss −0,2× EBITDA, ROIC-Zeile 0,89× EBITDA“.
- Schulden − Kasse aus dem ROIC-EV-Block ergibt bei Carrefour also ebenfalls rund 4,16 Mrd. €; Regel A griff schon.
- Die Änderung gleicht nur die Vergleichsgröße an den Screener an, das Bilanzfeld `net_debt` statt Schulden − Kasse des EV-Blocks. Ob sie bei einem Titel etwas ändert, ist nicht gemessen.

**Jetzt:**
- `bundleLight` liest das Bilanzfeld `net_debt` des jüngsten Jahres aus dem Bilanzblock, den `/api/bundle` ohnehin abruft. Es gibt keinen zusätzlichen ROIC-Aufruf.
- Das Feld heißt `_roic_bilanz_net_debt` und dient nur der Prüfung; die Bewertung rechnet weiter mit Schulden − Kasse.
- Fehlt das Feld, bleibt die Prüfung aus. Es gibt keinen Rückfall auf den EV-Block.
- Regel B braucht die Einzelanalyse nicht: Sie rechnete schon immer Schulden − Kasse.

**Probelauf Screener** (Eingaben `bewertung-eingaben-49091085110`, 1.342 Titel, main gegen diese Änderung):
- Verlässlichkeit und Urteile bei allen Titeln gleich.
- Ein Fair Value weicht um 0,01 ab, Prognose-EPS um höchstens 0,002 %. Das ist Rundungsrauschen, dasselbe wie im Abgleich main gegen Produktion.

**Grenze:** Die Wirkung in der Einzelanalyse ist nicht lokal messbar, weil dafür Live-Daten von ROIC nötig sind. Bei Carrefour ändert sich nichts.

## 13.12.2026 · Finanzwerte: begründetes KBV, KGV mit berichteter ROE, Schutzregel (kbv_finanz_v1, kgv_roe_finanz_v1, finanz_korrektur_schutz_v1, Entscheidungen des Nutzers)

**Audit** (275 Finanzwerte, Eingaben `bewertung-eingaben-49091085110`; Verlässlichkeit 114 hoch, 138 mittel, 23 niedrig):
- Methoden: Analystenziel 270, Buchwert 268, begründetes KGV 256, Forward-KGV 205. DCF, Ertragswert und EV/EBITDA haben bei Finanzwerten kein Gewicht.
- Häufigste Ursache für „mittel“ oder „niedrig“ ist die Spanne der Methoden (118 Titel), danach zu wenige Methoden (36, davon 17 Immobilienwerte).

| Befund | Messung |
|---|---|
| Buchwert-Methode ÷ übrige Methoden, nach Eigenkapitalrendite | < 5 %: 1,76 · 8–12 %: 0,96 · > 20 %: 0,28 |
| Markt-KBV nach ROE ÷ Eigenkapitalkosten | < 0,5: 1,02 · 1–1,5: 1,25 · > 2: 3,32 |
| Rangkorrelation ROE ÷ Kosten zu Markt-KBV | Banken 0,62 · Versicherer 0,57 · Immobilien 0,28 |
| Profitabilitätsstufe des fairen KGV bei Banken | 76 von 107 mit 0 Punkten, 63 davon mit berichteter ROE ≥ 8 %; ungehebelte ROE im Median 3,2 %, berichtete 12,4 % |

- Das feste Ziel-KBV 1,3 überbewertete renditeschwache Finanzwerte und unterbewertete renditestarke.
- **Fehler in der Methode:** Das faire KGV rechnete mit der ungehebelten Eigenkapitalrendite, also Gewinn ÷ (Bilanzsumme × Investitionsanteil). Bei Banken bläht der Einlagenbestand die Bilanzsumme auf. Das faire KGV der Banken lag im Median bei 10, das Markt-KGV der Finanzwerte bei 14,7.

**Regeln** (`valuation.ts`):

| Regel | Inhalt |
|---|---|
| `kbv_finanz_v1` | Ziel-KBV = laufende ROE ÷ Eigenkapitalkosten, begrenzt auf 0,5–3,0. Kosten = Zins + Beta × 5 %, mindestens Zins + 4 % (`ekKostenKbv`, wie bei den Zyklikern). Offen mit Grund, wenn die ROE fehlt oder außerhalb von ±100 % liegt; kein Rückfall auf 1,3. |
| ausgenommen | Branchen „Real estate investment trusts“, „Real estate development“, „Investment managers“, „Financial conglomerates“ (101 Titel). Sie behalten das Sektor-KBV, gekennzeichnet mit Grund. |
| `kgv_roe_finanz_v1` | Die Profitabilitätsstufe des fairen KGV nutzt bei Finanzwerten die berichtete ROE statt der ungehebelten. Stufen und Deckel 18 bleiben. |
| `finanz_korrektur_schutz_v1` | Wie bei den Zyklikern. Ein Vergleichslauf rechnet ohne die neuen Regeln, also mit Sektor-KBV und ungehebelter ROE. Betroffen sind Buchwert, begründetes und Forward-KGV. Senken die Regeln nur, gilt höchstens der Fair Value des Vergleichslaufs; heben sie nur, gilt mindestens dieser. Bei gemischter Richtung gibt es keinen Schutz, das ist gekennzeichnet. |

- Ausgabe: `fv_kbv_finanz` und `fv_korrektur_schutz` je Titel; in der Einzelanalyse eine Zeile zur Buchwert-Methode.

**Verworfene Varianten und Ausnahmen:**

| Variante | hoch / mittel / niedrig | Befund |
|---|---|---|
| main | 384 / 866 / 92 | – |
| Ø-Gewinn 4–5 Jahre wie bei Zyklikern | – | Abstand zu den übrigen Methoden 0,41 → 0,43, 47 offen. 21 davon mit Nettomarge über 100 %, weil der Umsatz bei Banken uneinheitlich definiert ist. |
| beide Regeln, ohne Schutz | 391 / 868 / 83 | Bei 38 Titeln stieg der Fair Value trotz gesenktem Buchwert, weil dieser aus dem Kursband fiel: Ventas 63,6 → 100,4, Allfunds +58 %, BP Marsh +49 %. Dazu 12 Immobilienwerte auf dem Mindest-KBV. |
| mit Schutz, ohne Immobilien | 384 / 869 / 89 | Abstand bei Vermögensverwaltern 0,65 → 0,78 und bei Beteiligungsholdings 0,43 → 0,65; beide schlechter. |
| **gewählt:** zusätzlich ohne Vermögensverwalter und Holdings | **390 / 865 / 87** | – |

**Probelauf** (gewählte Fassung, main gegen diese Änderung, 1.342 Titel):

| | Wert |
|---|---|
| Verlässlichkeit gesamt | 384 / 866 / 92 → 390 / 865 / 87 |
| Verlässlichkeit Finanzwerte | 114 / 138 / 23 → 120 / 137 / 18 |
| Abstand Buchwert-Methode zu den übrigen (Median, Betrag des Logarithmus) | 0,43 → 0,32; Fälle über dem Dreifachen 36 → 26 |
| Abstand begründetes KGV zu den übrigen | 0,30 → 0,27; Fälle über dem Dreifachen 13 → 9 |
| Faires KGV Finanzwerte (Median) | 12 → 13 |
| Fair Value geändert | 199, alle Finanzwerte; 129 höher, 70 niedriger; Median +5,9 % |
| > +15 % / < −15 % | 55 / 15 |
| Urteile | meiden → beobachten 11, beobachten → kauf 3, kauf → beobachten 2 |
| Schutzregel | hebt 132 (20 geschützt), senkt 51 (6 geschützt), gemischt 48, keine 44 |
| Ziel-KBV | Median 1,63 bei Kosten 8,5 %; 6 bei 0,5, 16 bei 3,0; 1 offen (Munich Re: ROE fehlt) |

Beispiele:
- Capital One 247 → 116 $ (ROE 2,2 % im Jahr der Discover-Übernahme, Ziel-KBV 0,5).
- Citigroup 132 → 94 $ (ROE 6,7 %).
- NN Group 91,8 → 59,6 € (ROE 5,6 %).
- JPMorgan 229 → 276 $ (ROE 15,7 %).
- Allianz 330 → 433 € (ROE 17,2 %).
- BBVA 19,7 → 27,0 € (ROE 18,3 %).
- Intesa Sanpaolo 5,75 → 8,63 €.

**Verzerrung:**
- **Wirkung:** Die Regeln nehmen renditeschwachen Banken und Versicherern die zu gute Bewertung und heben renditestarke an; der Fair Value steigt bei den meisten.
- **Ein einzelnes Jahr:** Die laufende ROE schönt Ausnahmejahre, etwa Zinshochs oder Versicherer ohne Großschäden, und straft Sonderbelastungen, wie bei Capital One. Ein Mehrjahresschnitt war mit unseren Daten nicht belastbar (siehe oben).
- **Euro-Banken:** Niedrige Zinsen in Euro senken die Eigenkapitalkosten und heben das Ziel-KBV; die Untergrenze Zins + 4 % dämpft das.
- **Ausnahmen:** Die ausgenommenen Branchen behalten die alte Schieflage nach Rendite.

**Grenzen:**
- Die Spanne 0,5–3,0 ist gesetzt, nicht kalibriert.
- Die Branchenzuordnung stammt aus dem Universum. Falsch eingeordnete Titel bekommen die falsche Regel.
- Ein FFO-Modell für Immobilien fehlt (17 Immobilienwerte mit zu wenigen Methoden).
- Kein Kauf- oder Verkaufssignal.

## 13.12.2026 · Audit Inflection: keine Methodenänderung (Entscheidung des Nutzers)

**Bestand** (38 Titel; Eingaben `bewertung-eingaben-49091085110`, Stand main mit #400–#406):
- Verlässlichkeit: 6 hoch, 32 mittel, 0 niedrig.

| Ursache | Titel | Phase |
|---|---|---|
| begrenzt: Methoden einig (Spanne 0–34 %), Phase „Starkes Wachstum“ höchstens „mittel“ (Regel vom 29.11.) | 10 | alle Starkes Wachstum |
| zu wenige Methoden: Prognose-EPS, positives EBITDA oder DCF fehlen, z. B. RKLB, SMCI, CVNA, ZEAL | 10 | alle Starkes Wachstum |
| Spanne der Methoden | 12 | 11 Starkes Wachstum, 1 reif |
| einig („hoch“) | 6 | reif oder unbekannt |

- 31 der 38 Titel sind in der Phase „Starkes Wachstum“. Für sie ist „hoch“ nach der Phasenregel ausgeschlossen.
- Eine Methodenänderung könnte die Verlässlichkeit daher höchstens bei einem Titel heben (MTX.DE, reif).

**Methoden** (Wert ÷ Median der übrigen):

| Methode | Titel | Median | Quartile |
|---|---|---|---|
| Forward-KGV | 19 | 1,27 | 0,98–1,53 |
| Forward-Mischung | 30 | 0,72 | 0,64–0,86 |
| DCF | 26 | 0,92 | 0,47–1,25 |
| Analystenziel | 35 | 1,16 | 0,75–1,73 |

- Die Forward-Mischung liegt systematisch unter den übrigen Methoden und treibt 8 der 12 Streufälle (Eli Lilly, Palantir, DSV, Reddit, argenx).
- Ursache ist ihr EV-Teil: Sektor-EV/EBITDA auf das EBITDA des nächsten Jahres, Wachstum auf höchstens 30 % begrenzt. Für Hochwachstum ist das zu niedrig.

**Entscheidung:** Keine Methodenänderung.
- Ein wachstumsabhängiges Multiple wäre eine neue, ungeprüfte Annahme, und wegen der Phasenregel bliebe die Verlässlichkeit fast unverändert.
- Das Niveau des fairen KGV wirkt über das Forward-KGV auch hier und wird als Nächstes geprüft.
- Die 10 Titel ohne tragende Methoden bleiben bewusst offen; kein Auffüllen.

**Verzerrung:** Die Forward-Mischung drückt den Fair Value von Hochwachstumstiteln eher nach unten. Bei „mittel“ und Analystenziel im Mix ist die Wirkung begrenzt. Sie bleibt als bekannte Schieflage stehen.

## 13.12.2026 · Finanzsparte: Segmentwerte als Kontext (captive_finance_segment_v1, anker_ohne_finanzsparte_v1, Entscheidungen des Nutzers)

**Anlass:** 18 kuratierte Konzerne mit Finanzsparte, alle im Modell der Zykliker. Die Konzern-Nettoschulden enthalten das Finanzierungsgeschäft. Bezogen auf den Börsenwert:

| Konzern | Nettoschulden ÷ Börsenwert |
|---|---|
| Nissan | 8,9 |
| Renault | 6,5 |
| VW | 4,9 |
| Ford | 3,1 |
| BMW | 2,1 |

EV/EBITDA und Ertragswert fallen deshalb aus oder werden winzig: Toyota 0,26 und 0,13 × Kurs, Deere 0,21 und 0,09 ×.

**Verworfen:** Beide Methoden sperren wie den DCF. Dann bleiben nur Buchwert und Analystenziel. 12 von 18 Fair Values stiegen, keiner sank (CAT 0,52 → 1,51 × Kurs); das widerspricht Grundsatz 8.

**Gebaut:**
- **Segmentwerte je Konzern** (`finanzsparte.ts`):
  - Nettoschulden, EBITDA und EBIT des Industriegeschäfts;
  - EBITDA und EBIT des Konzerns aus demselben Bericht;
  - Eigenkapital der Finanzsparte.

  Dazu kommen Quell-URL, sha256 des Dokuments, Fundstelle, Stichtag, Berichtszeitraum, Prüfdatum und Ablauf. Abgeleitete Nettoschulden tragen ihre Herleitung (`nettoschulden_abgeleitet`).
- **Prüfung beim Lesen.** Die Segmentwerte gelten nur, wenn:
  - die Herkunft vollständig ist und die Prüfung nicht abgelaufen;
  - der Stichtag höchstens 550 Tage alt ist;
  - die Währung gleich der Kennzahlenwährung ist;
  - EBIT ≤ EBITDA und das Eigenkapital ≥ 0 ist;
  - der Anteil des Industriegeschäfts am EBITDA 5–150 % beträgt;
  - das Konzern-EBITDA, auf 12 Monate hochgerechnet, beim 0,5- bis 2-Fachen des Kennzahlen-EBITDA liegt.
- **Industrie-Bewertung:** Multiple × (Konzern-EBITDA zur Zyklusmitte × Anteil des Industriegeschäfts) − Nettoschulden des Industriegeschäfts + Eigenkapital der Finanzsparte zum Buchwert.
  - Der Ertragswert rechnet mit einem WACC, der nur die Nettoschulden des Industriegeschäfts als Fremdkapital zählt.
  - Der Peer-Anker lässt Peers mit kuratierter Finanzsparte weg, weil deren Konzern-Multiple die Finanzschulden enthält (Ford 51,7 ×). Bleiben weniger als 5 Peers, gilt die Sektortabelle.

**Abgrenzung:** Das Industriegeschäft ist jeweils so abgegrenzt, wie der Konzern seine Nettoliquidität des Industriegeschäfts berichtet:

| Konzern | Industriegeschäft |
|---|---|
| BMW | Automobile + Motorräder |
| VW | Konzernbereich Automobile |
| Mercedes | Konzern − Mercedes-Benz Financial Services |
| Daimler Truck | Konzern − Financial Services, einschließlich Trucks Asia (aufgegebener Bereich) |
| Toyota | Nicht-Finanzgeschäft |
| Deere | Equipment Operations |
| Nissan | Automobile & Eliminierungen |
| Ford | Ford Blue + Model e + Ford Pro |

Abgeleitete Nettoschulden: Toyota und Deere berichten keine Kennzahl; sie sind aus der Segmentbilanz abgeleitet und in der App gekennzeichnet. Ford nutzt das erste Halbjahr 2026 (10-Q); für den Abgleich wird es auf 12 Monate hochgerechnet.

**Daten** (geprüft 13.12.2026, nur von den Investor-Relations-Seiten der Konzerne, keine SEC-Abrufe):

| Konzern | Status |
|---|---|
| BMW, VW, Mercedes, Daimler Truck, Toyota, Deere | gültig |
| Nissan | offen: Industrie-EBITDA 8 Mrd. ¥ = 1 % des Konzerns |
| Ford | offen: Kennzahlen-EBITDA 3,6 Mrd. $ gegen 20 Mrd. $ laut Bericht (Sonderposten 2025) |
| GM, Caterpillar, PACCAR, Honda, Renault | keine Werte: Abruf mit 403 bzw. 401 abgelehnt, nicht erneut angefragt |
| Volvo | keine Werte: Bot-Sperrseite, nicht umgangen |
| Porsche | keine Werte: Eigenkapital der Finanzsparte nicht berichtet |
| Yamaha | keine Werte: weder Nettoschulden des Industriegeschäfts noch Eigenkapital der Finanzsparte berichtet |
| Iveco | keine Werte: Bericht auf der Seite nicht gefunden |
| Stellantis | nicht eingetragen: ausgewiesenes EBITDA 2025 negativ (−19,2 Mrd. €), wäre abgewiesen worden |

**Probelauf** (Eingaben vom 12.12., Wirkung, wenn die Industrie-Bewertung zählen würde; Fair Value ÷ Kurs):

| Konzern | bisher | mit Industrie-Bewertung |
|---|---|---|
| BMW | 1,01 | 3,0 |
| VW | 1,48 | 2,73 |
| Mercedes | 1,31 | 2,2 |
| Toyota | 1,02 | 1,31 |
| Daimler Truck | 0,83 | 1,01 |
| Deere | 0,57 | 0,52 |

- Ohne Daten wären bei 10 Konzernen EV/EBITDA und Ertragswert offen geblieben; 8 dieser 10 Fair Values wären gestiegen.
- Der bereinigte Peer-Anker änderte wenig: BMW und Daimler Truck 7,98 → 6,95; bei Toyota, Mercedes und VW gilt die Sektortabelle.
- Ursache der Sprünge: Bei BMW, VW und Mercedes liegen Netto-Liquidität plus Eigenkapital der Finanzsparte über dem Börsenwert. Der Markt bewertet das Autogeschäft also mit null oder weniger.

**Entscheidung des Nutzers:** Nur Kontext.
- Die Industrie-Bewertung steht in der Einzelanalyse und im Scanner-Feld `fv_industrie`, mit `scoreContribution: 0`.
- EV/EBITDA und Ertragswert im Fair Value rechnen weiter mit den Konzern-Nettoschulden und sind gekennzeichnet („enthält die Schulden der Finanzsparte“).
- Probelauf über alle 1.342 Titel: 0 Fair Values, Urteile oder Verlässlichkeiten geändert. Zwei Abweichungen von 0,01 kommen aus der zeitabhängigen Forward-Schätzung zwischen den beiden Läufen.

**Grenzen:**
- Die Zyklusmitte bleibt die des Konzerns, mit dem Anteil aus einem Berichtsjahr.
- Das Eigenkapital der Finanzsparte zählt zum Buchwert; der Markt bewertet Finanzsparten teils darunter.
- Bei BMW enthält die Netto-Liquidität 31,4 Mrd. € Forderungen an die eigene Finanzsparte. Das ist korrekt, solange deren Eigenkapital getrennt zählt.

**Nächste Prüfung:** mit dem Vorwärtstest, wie beim fairen KGV.

## 13.12.2026 · REITs: Kurs/Cashflow statt KGV-Methoden (reit_kurs_cashflow_v1, Entscheidung des Nutzers)

**Anlass (Messung 40 REITs, Eingaben 12.12.):** Im Finanzmodell rechnen begründetes und Forward-KGV mit dem Gewinn nach Gebäudeabschreibungen. Das ist ein Fehler unserer Methode, keine Datenlücke.
- Das KGV liegt oft bei 35 bis 200 (VTR 164, WELL 181, DOC 200, IRM 209).
- Begründetes KGV im Median 0,51 × Kurs, Forward-KGV 0,63 ×.
- Bei 5 Titeln greift die Gewinneinbruch-Sperre (CCI, IRM, DOC, VTR, WELL).
- Fair Value der 28 US-REITs im Median 0,72 × Kurs.

**Verworfen:**
- Gewinn + Abschreibungen als FFO-Näherung. Unter IFRS enthält der Gewinn Neubewertungen: SHC.L 11,5 × operativer Cashflow, BLND.L 2,4 ×, ARE negativ.
- Peer-EV/EBITDA. Stärker gestreut (mittlere Hälfte 0,59–1,37 × Kurs), ARE negativ, WELL 87 ×.

**Regel:** Wert = operativer Cashflow je Aktie × Median Kurs/Cashflow der REIT-Peers.

| Punkt | Festlegung |
|---|---|
| Geltung | Branche „Real estate investment trusts“ im Finanzmodell; Entwickler bleiben unverändert |
| Gewichte | Buchwert 0,35 · Kurs/Cashflow 0,50 · Analystenziel 0,15 (ersetzt begründetes KGV 0,30 und Forward-KGV 0,20) |
| Eigener Wert offen | Cashflow fehlt oder ≤ 0; EBITDA ≤ 0; Cashflow/EBITDA außerhalb 0,3–1,5; Kurs/Cashflow außerhalb 3–60; Datenprüfung gesperrt |
| Peers | Zeilenfeld `kurs_cashflow` (Methode und Bereich 3–60 beim Lesen erneut geprüft), mindestens 5 Werte (`PEER_PERCENTILE_MIN`); sonst offen, kein Ersatz aus einer Sektortabelle |
| Kennzeichnung | `fv_reit_cashflow` mit Hinweis „Cashflow-Näherung, kein FFO“; Zeile unter „Berechnung und Datenqualität“ |
| Szenarien | Cashflow wird wie EBITDA und freier Cashflow um ±12 % verschoben |

Der zweite Bewertungsdurchgang des Laufs liest `kurs_cashflow` aus den Zeilen des ersten. Die App rechnet danach mit genau diesen Zeilen.

**Probelauf** (Eingaben Lauf 49091085110, main gegen Änderung):
- Außerhalb der REITs keine eigene Wirkung. 2 Titel weichen um 0,01 ab (zeitabhängige Prognose, bekannt).
- Kurs/Cashflow vorhanden: 36 von 40. Offen bleiben 4:
  - AED.BR, MRL.MC: Cashflow fehlt;
  - ARE: Cashflow/EBITDA 3,3;
  - SHC.L: Cashflow/EBITDA 0,13.
- Peer-Median je Titel 13,3–22,1.

| Kennzahl | vorher | nachher |
|---|---|---|
| Fair Value ÷ Kurs, Median (alle 40) | 0,83 | 1,02 |
| US (28) | 0,72 | 0,97 |
| Europa (12) | 1,24 | 1,46 |
| Urteil meiden / beobachten / kauf | 27 / 7 / 6 | 21 / 11 / 8 |
| Verlässlichkeit hoch / mittel / niedrig | 13 / 24 / 3 | 9 / 30 / 1 |
| Ursache zu wenige Methoden | 12 | 15 |

**Verzerrung (Grundsatz 8):**
- Kurs/Cashflow ist ein Eigenkapital-Multiple. Hoch verschuldete REITs wirken gegenüber ihren Peers günstiger: COV.PA 2,43 × Kurs, URW.PA 1,94 ×, GFC.PA 2,06 ×.
- Der Peer-Median zieht das Niveau zur Branche. Ist die ganze Branche teuer, ist das nicht sichtbar.
- Erhaltungsinvestitionen und Working Capital sind nicht abgezogen. Es zählt nur ein Geschäftsjahr, ohne Glättung.

**Grenzen und offene Punkte:**
- **Buchwert bei US-REITs** (Anschaffungskosten nach Abschreibung): Bei 11 Titeln fehlt er oder fällt aus dem Kursband. Deshalb gibt es 15 statt 12 Fälle mit zu wenigen Methoden.
- **Sektor-KBV 1,8 bei IFRS-REITs** (Buchwert zum Marktwert) ist zu großzügig: Buchwert-Methode allein GFC.PA 2,92 × Kurs, COV.PA 2,25 ×.

Beide Punkte gehören in einen eigenen PR. Aufwand: Unterscheidung der Rechnungslegung, etwa 1 Tag.

## 13.12.2026 · Zykliker: Zyklusmitte bei verkürzter Historie im Tief offen; Quantum offen bei offenem Fair Value (zyklus_tief_historie_v1, quantum_fv_offen_v1, Entscheidungen des Nutzers)

**Anlass:** Der Nutzer fragte, warum sich Fair Value und Quantum bei SanDisk, Micron und anderen stark verändert haben. Die Prüfung trennt drei Ursachen.

| Titel | Kurs | 11.12. mittags | 11.12. abends | 13.12. 11:47 | 13.12. 14:11 | Ursache |
|---|---|---|---|---|---|---|
| Micron | 757 | 818 | 518 | 515 | 515 | Zyklusmitte (11.12.) |
| SanDisk | 85,6 | 113 | 77,5 | 90 | 42 | Zyklusmitte, dann Kursanker |
| Intel | 54,7 | 40 | 40 | 47 | 20 | begründetes KBV, Abschreibungsfaktor (13.12.) |

Der Composite blieb unverändert (Micron 91, SanDisk 80). Quantum folgt dem Fair Value.

**Bewertung der Ursachen:**
- **Micron: plausibel, keine Änderung.** Der Schnitt über 5 Jahre (2022–2026) enthält Boom und Einbruch. Grenze: Ein dauerhaft höheres Niveau, etwa durch KI-Speicher, sieht das Modell nicht.
- **Intel und die übrigen Zykliker: plausibel, keine Änderung.** Im Lauf vom 13.12. haben sich 93 von 320 Zyklikern um mehr als 25 % bewegt. Firmen mit einer Eigenkapitalrendite unter den Kapitalkosten sind weniger als ihren Buchwert wert. Das feste KBV von 1,8 hatte genau sie geschönt.
- **SanDisk: nicht plausibel.**
  - Die Zyklusmitte stützt sich auf nur 4 Jahre (2023–2026), davon 3 mit negativer EBITDA-Marge im tiefsten Einbruch bei Flash-Speicher. Die Durchschnittsmarge beträgt 3,9 %, heute sind es 65 %.
  - Alle eigenen Methoden liegen beim 0,07- bis 0,29-Fachen des Kurses.
  - Der Fair Value hängt fast nur am Analystenziel (236). Ob 42 oder 90 herauskommt, entscheidet allein, ob die Kursband-Regel noch dämpft. Das kippte, als der Buchwert von 24,9 auf 7,0 fiel.
- **Gegenprobe Beta-Deckel (0,5–2,5):** SanDisk 42,12 → 42,69, nur 4 Titel betroffen. Daran liegt es nicht; der Deckel wurde verworfen.

**Regel 1, `zyklus_tief_historie_v1`:** Gilt bei weniger als 5 Jahren in der Zyklusmitte, wenn mehr als ein Jahr eine negative EBITDA-Marge hat.
- EV/EBITDA, Ertragswert und Forward-Mischung bleiben offen.
- Der Fair Value bleibt offen. Es gibt keine Neugewichtung aus Buchwert und Analystenziel, denn die beiden offenen Methoden tragen 60 % des Gewichts.
- Urteil: „Daten prüfen“; Verlässlichkeit „niedrig“ mit Ursache „gesperrt“.
- Das gemeldete Gipfel-EBITDA wäre ebenso falsch, der Fair Value läge dann bei 113.
- Am 13.12. betroffen: nur SanDisk. Von 325 Zyklikern haben 9 nur 4 Jahre; die übrigen 8 haben höchstens ein Verlustjahr.
- Mit 5 Jahren gilt wieder der Schnitt.

**Regel 2, `quantum_fv_offen_v1`:** Ist der Fair Value offen (Kernmethoden-Ausfall oder Regel 1), bleibt auch Quantum offen, mit Grund.
- Bisher fiel der Bewertungsteil (40 %) heraus, und die übrigen Teile wurden neu gewichtet. SanDisk stiege dadurch von 43 auf 72,7, nur weil die Bewertung fehlt (Grundsatz 8).
- Der Composite bleibt sichtbar.

**Probelauf** (Eingaben vom 13.12., main gegen Änderung):

| Titel | Änderung |
|---|---|
| SanDisk | Fair Value 42,12 → offen; meiden → Daten prüfen; Quantum 43 → offen |
| CABK.MC, IVZ, SBNOR.OL, SCR.PA, SDLF.L (EPS fehlt) | Quantum 48,5 / 54,8 / 62,7 / 67,4 / 51 → offen |
| übrige Titel | keine Änderung (6857.T um 0,01, zeitabhängige Prognose) |

**Grenze:** SanDisk bleibt bis zum fünften Geschäftsjahr nach der Abspaltung ohne Fair Value. Das ist voraussichtlich mit dem Abschluss im Juni 2027.

## 13.12.2026 · 12M-Ziel offen bei offenem Fair Value (ziel_fv_offen_v1, Entscheidung des Nutzers)

**Anlass:** Die Prüfung der Einordnung bei SanDisk zeigte Fair Value offen, aber ein 12M-Ziel von 136,94 USD (+60 %). Ohne Fair Value fehlte der fundamentale Teil; das Ziel stammte nur aus Analystenziel (236 USD) und Marktlage (52-Wochen-Band). Das widerspricht der offenen Bewertung.

**Regel:** Ist der Fair Value offen (Kernmethoden-Ausfall oder `zyklus_tief_historie_v1`, also `offen_grund`), bleibt auch das 12M-Ziel offen.
- Grund: „12M-Ziel offen: <Grund des Fair Value>. Analystenziel und Marktlage allein ergeben kein Ziel.“
- Das gilt auch, wenn ein Scannerlauf noch ein Ziel enthält.
- In der Einzelanalyse ist das Kursband 1–6 Monate offen, weil seine Mitte dem Ziel folgt.
- In der Einordnung (`fv_kontext_v1`) steht der Satz „12-Monats-Ziel offen …“. Die Worker-Prüfung lehnt Eingaben mit offenem Fair Value und Ziel ab.
- Das Analystenziel bleibt als eigene Angabe sichtbar.
- Titel mit Datenprüfung „gesperrt“ hatten schon vorher kein Ziel.

**Verzerrung (Grundsatz 8):** Ohne die Regel sah ein Titel ohne eigene Bewertung über das Analystenziel oft günstig aus (SanDisk +60 %). Die Regel verbirgt nichts: Analystenziel und Grund bleiben sichtbar.

**Probelauf** (Eingaben vom 13.12., main gegen Änderung, alle 1.342 Titel):

| Titel | 12M-Ziel |
|---|---|
| SNDK | 136,94 → offen |
| CABK.MC, IVZ, SBNOR.OL, SCR.PA, SDLF.L (EPS fehlt) | 12,83 / 33,55 / 214,27 / 37,45 / 8,98 → offen |
| übrige Titel | keine Änderung (6532.T, 6857.T Fair Value um 0,01, zeitabhängige Prognose) |

Titel mit offenem Fair Value und Ziel: 6 → 0. Titel ohne Ziel: 22 → 28.

## 13.12.2026 · Messung Verlässlichkeit, EV/EBITDA und Leasing nach IFRS 16 (ohne Methodenänderung)

**Anlass:** Fragen des Nutzers, warum so viele Fair Values nur „mittel“ verlässlich sind, ob EV/EBITDA als Methode taugt und ob Leasing die Schulden verzerrt. Grundlage: Probelauf mit main-Stand auf den Eingaben vom 13.12. (1.342 Titel).

**1. Verlässlichkeit:** hoch 386, mittel 870, niedrig 86.
- **Methoden zu weit auseinander (657 Titel):** Bei 448 läge die Spanne ohne eine einzige treibende Methode bei höchstens 35 %. Bei 185 Titeln gibt es nur zwei eigene Methoden, ein Treiber ist nicht bestimmbar. Echter Dissens auch ohne Treiber besteht bei 24.
- **Häufigste Treiber (Wert ÷ Kurs im Median):**
  - Quality, EV/EBITDA hoch: 100 Titel; EV/EBITDA 0,98, übrige Methoden 0,57.
  - Quality, DCF tief: 55.
  - Quality, begründetes KGV tief: 54, dazu 89 mit nur zwei Methoden.
  - Finanzwerte, Forward-KGV hoch: 42.
  - Zykliker, EV/EBITDA hoch: 33.
  - Zykliker, Ertragswert tief: 30.
- **Keine regionale Häufung:** Spanne als Ursache bei 49 % der US-Titel, 49 % Europa und übrige, 44 % Japan.
- **Zu wenige Methoden (258 Titel),** je Titel nach Hauptursache:
  - wirtschaftlich 94 (freier Cashflow ≤ 0, Wert nach Nettoschulden ≤ 0, EPS ≤ 0);
  - eigene Regel 80 (Gewinneinbruch oder Nettoschulden > 70 % im DCF, KGV-Sperre, Konsensprüfung, Ertragswert nicht nachweislich zyklisch);
  - nur Kursband (berechnet, aber verworfen oder gedämpft) 57;
  - fehlende Daten 27, davon 14 Finanzwerte ohne prüfbaren Konsens.
- Grenze: Bei Buchwert (15) und Ertragswert (23) ist „wirtschaftlich“ aus den Eingaben abgeleitet, nicht einzeln geprüft.

**2. EV/EBITDA:** Die einzige marktrelative Methode, über die Peers und 40 % des heutigen Multiples.
- 656 Titel außerhalb der Zykliker: EV/EBITDA ÷ Kurs im Median 0,94, übrige eigene Methoden 0,65.
- Probe ohne den Anteil des heutigen Multiples:
  - Median 0,94 → 0,90; Werte zwischen 0,8 und 1,25 × Kurs: 52 % → 32 %.
  - Fair Value ÷ Kurs im Median 0,904 → 0,906; 14 Urteile wechseln.
  - Verlässlichkeit gemischt: 77 mittel → hoch, 46 hoch → mittel, niedrig 86 → 100.
- Die Nähe zum Kurs kommt also vor allem von den Peers. Die Spanne zeigt einen echten Konflikt zwischen relativer und absoluter Bewertung.
- **Ergebnis:** EV/EBITDA bleibt, das heutige Multiple bleibt (Empfehlung; der Nutzer hat keine Änderung beauftragt). Die Methode ist schon heute ausgeschlossen bei Banken, Versicherern und REITs, bei EBITDA ≤ 0 und bei Wert nach Schulden ≤ 0. Für Konzerne mit Finanzsparte gilt der Industriewert nur als Kontext.
- **Verzerrung (Grundsatz 8):** Ohne EV/EBITDA bliebe nur die vorsichtige absolute Sicht; schon heute steht bei 1.008 von 1.342 Titeln „meiden“.

**3. Leasing nach IFRS 16 außerhalb der USA:** Stichprobe von 139 Titeln (99 aus Handel, Transport, Konsumdienstleistung, Kommunikation und Gesundheitsdiensten, 40 zufällig). Jahresbilanz von Yahoo am 13.12. abgerufen.

| Befund | Titel |
|---|---|
| Schulden der Bewertung = Yahoo „Total Debt“ (Abweichung ≤ 3 %) | 136 von 136 mit Wert |
| „Total Debt“ = Finanzschulden + Leasing (±5 %) | 112 von 113 mit Leasingposten |
| kein Leasingposten ausgewiesen | 23, davon 19 japanische Bilanzen nach J-GAAP |
| „Total Debt“ fehlt bei Yahoo | 3 |

- **IFRS:** Die Leasingkosten fehlen im EBITDA, die Leasingschulden zählen zu den Nettoschulden. Das ist stimmig, weder doppelt noch fehlend.
- **J-GAAP:** Operatives Leasing steht nicht in der Bilanz, die Miete steckt im EBITDA. Das ist ebenfalls stimmig.
- **USA:** unverändert über `us_operating_lease_v2`. Bei offener Einordnung zählt das Leasing doppelt; das ist konservativ.
- Leasing beträgt im Median 4,2 % des Unternehmenswerts (Näherung: Börsenwert plus Nettoschulden). Hoch ist der Anteil bei Sainsbury, Kingfisher, TUI und Whitbread, dort korrekt als Schuld erfasst.
- **Ergebnis:** Keine Leasingregel für IFRS-Firmen.
- **Grenzen:**
  - Bei den Vergleichsfirmen für EV/EBITDA stehen IFRS- und US-Bilanzen nebeneinander. Das betrifft die Vergleichbarkeit, nicht die Zählung.
  - KION (KGX.DE) führt vermutlich auch das Kundenleasing als Leasingschuld, ähnlich einer Finanzsparte; einzeln zu prüfen.
  - Siemens und drei weitere zeigen keinen Leasingposten. Wahrscheinlich ist er nur nicht aufgeschlüsselt; keine Wirkung, weil die Bewertung dieselbe Gesamtzahl nutzt.
  - Die Stichprobe ist nicht vollständig: 139 von 635 Nicht-US-Titeln außerhalb der Finanzwerte.

## 13.12.2026 · „kauf“ nur bei Kurs ≤ Einstieg (kauf_einstieg_v1, Entscheidung des Nutzers)

**Befund:** 37 von 105 „kauf“-Titeln lagen über ihrem eigenen Einstieg (Fair Value × (1 − Sicherheitsabschlag)), im Median 10 % darüber. Die Regel verlangte nur 10 % Abstand, der Abschlag liegt aber je Modell bei 18–35 % plus Risikoaufschlägen.

| Regel | vorher | jetzt |
|---|---|---|
| kauf | Abstand ≥ 10 %, Qualität ≥ 55, Firmenprofil ≥ 55, keine Value-Trap | zusätzlich Kurs ≤ Einstieg (Gleichstand zählt) |
| Kurs über Einstieg | kauf möglich | höchstens „beobachten“ |
| Kurs oder Einstieg offen/ungültig | – | kein „kauf“ |
| beobachten, meiden | unverändert | unverändert |

**Probelauf** (1.342 Titel, Eingaben von main): kauf 105 → 68, beobachten 245 → 282, meiden 964 unverändert. Genau 37 Wechsel kauf → beobachten (Quality 17, Zykliker 9, Finanz 8, Inflection 3).

**Verworfen:** halber Abschlag (kauf 99, zweite Schwelle neben dem angezeigten Einstieg) und angezeigter Abstand ≥ Abschlag ÷ (1 − Abschlag) (kauf 69, nutzt bei gedeckeltem Fair Value das Analystenziel: Marvell).

**Verzerrung:** Titel mit hohem Abschlag (Zykliker, hohe Verschuldung, negativer FCF) brauchen mehr Abstand, wie der Abschlag es vorsieht. Der Abschlag selbst ist nicht kalibriert.

Kopie: `risk_precompute/src/lib/scanner-evaluation.ts` aus valueapp-cf (Branch `claude/kauf-einstieg`), Prüfsumme in `app-copies.json`.

## 13.12.2026 · DCF als Eigenkapital-Rechnung (dcf_fcfe_v1, Entscheidung des Nutzers)

**Fehler im eigenen Code:** Die DCF-Basis liegt nach Zinsen, ist also ein Eigenkapital-Cashflow. Das gilt für Gewinn × Cash-Conversion und für den berichteten freien Cashflow (Yahoo). Sie wurde trotzdem mit dem WACC abgezinst und danach noch um die Nettoschulden gekürzt. Die Schulden zählten damit doppelt: einmal über den niedrigeren Zins im Nenner, einmal über den Abzug.

| Regel | Wert | Begründung |
|---|---|---|
| Abzinsung | Eigenkapitalkosten = Zins + Beta × 5 % | passt zum Eigenkapital-Cashflow |
| Untergrenze | Zins + 4 Pp. (ohne Tageszins 8,5 %) | unverändert (`WACC_FLOOR_SPREAD`) |
| Abstand zum Endwachstum | ≥ 4,5 Pp. (`DCF_ABSTAND_MIN`) | unverändert |
| Nettoschulden | kein Abzug | stecken schon in den Zinsen der Basis |
| Schuldensperre | offen über 70 % Nettoschulden ÷ (Eigenkapitalwert + Nettoschulden) | bleibt; Eigenkapital-Cashflow hängt dann an Zinsen und Refinanzierung |
| DCF-Diagnose | gleicher Zins (`zins_dcf`); `wacc` bleibt WACC | Checkliste ROIC > WACC |

**Verworfene Variante FCFF:** Basis + Zinsen × (1 − Steuer), WACC, minus Nettoschulden. Der Zinsaufwand ist in der App nicht verdrahtet. 72 Titel hätten den DCF verloren. Median × 1,11, 32 Urteilswechsel.

**Nicht geändert:** Reverse DCF und Erwartungslücke haben denselben Fehler. Sie speisen den Risikoscore, deshalb ist das eine eigene Entscheidung. EPV und EV/EBITDA rechnen auf Unternehmensebene und ziehen die Schulden zu Recht ab.

**Probelauf** (1.342 Titel, Bewertungseingaben von main, 0 Fehler):
- DCF-Wert bei 556 Titeln in beiden Ständen: Median × 1,09 (P10 0,92, P90 1,71).
- 32 Titel haben neu einen DCF, vorher gesperrt durch die Schuldenregel oder „Eigenkapitalwert ≤ 0“. Ihr DCF liegt im Median bei 0,41 × Kurs. 0 Titel verlieren den DCF.
- Fair Value geändert bei 533 Titeln, Median × 1,008.
- Urteile auf main mit kauf_einstieg_v1: kauf 68 → 69, beobachten 282 → 290, meiden 964 → 955 (26 Wechsel). Ohne kauf_einstieg_v1 wären es kauf 105 → 109 gewesen.

| Nettoschulden ÷ (Börsenwert + Nettoschulden) | Titel | DCF neu ÷ alt (Median) |
|---|---|---|
| Nettokasse | 131 | 0,94 |
| unter 10 % | 188 | 1,07 |
| 10–25 % | 166 | 1,30 |
| über 25 % | 71 | 1,61 |

**Verzerrung:**
- Verschuldete Firmen steigen, weil der doppelte Abzug entfällt.
- Firmen mit Nettokasse sinken leicht; ihre Zinserträge stecken schon im Gewinn.
- Die Eigenkapitalkosten werden nicht nach Verschuldung angepasst (kein neu gehebeltes Beta). Das unterschätzt das Risiko hoch verschuldeter Firmen. Deshalb bleiben die Schuldensperre und die Modellfilter (unter 0,25 × bzw. über 4 × Kurs).

Kopie: `risk_precompute/src/lib/valuation.ts` aus valueapp-cf (Branch `claude/dcf-fcfe-v2`), Prüfsumme in `app-copies.json`.

## 13.12.2026 · Methodenfamilien, Wachstum an Rendite, Fair Value ohne Kursanker (Entscheidungen des Nutzers)

Abgleich der App-Kopien `valuation.ts`, `scanner-evaluation.ts` und `qa-checks.ts` aus valueapp-cf. Die Branches sind gestapelt: `claude/methodenfamilien` → `claude/wachstum-rendite` → `claude/fv-ohne-kursanker`. Einzelheiten stehen in valueapp-cf `FORTSCHRITT.md`.

| Regel | Methode | Wirkung im Probelauf (1.342 Titel) |
|---|---|---|
| „hoch“ braucht mindestens 3 Familien einschließlich Analystenziel (Gewinn-Multiple, EV-Multiple, Barwert, Buchwert, Cashflow-Multiple) | `methodenfamilien_v1` | hoch 380 → 366 (11 Finanzwerte, 3 Inflection); Fair Value und Urteil unverändert |
| Wachstumspunkte im fairen KGV × Faktor: voll ab Rendite ≥ Kapitalkosten, 0 bei halber Hürde (WACC zur ungehebelten Rendite, Eigenkapitalkosten zur ROE) | `wachstum_rendite_v1` | faires KGV bei 291 Titeln im Median × 0,90; Fair Value bei 132 (75 runter, 57 hoch über das Kursband); kauf 69 → 67 |
| Fair Value ohne Kursanker als Kontext (Grundgewichte, ohne Kursband, Medianabstand und Deckel), `scoreContribution: 0` | `fv_ohne_kursanker_v1` | Fair Value und Urteil unverändert; 329 Titel mehr als 10 % tiefer, 43 mehr als 10 % höher |

**Verzerrung:**
- Familien: Finanzwerte sehen weniger sicher aus, nicht teurer.
- Wachstum: Kapitalintensive Firmen mit niedriger Rendite und Banken mit ROE unter den Eigenkapitalkosten verlieren Punkte.
- Steigende Fair Values: Sinkt das begründete KGV unter das Kursband, verliert es sein Gewicht, und die übrigen Methoden tragen den Wert. Das ist die Wirkung des Kursankers; die neue Kontextzahl macht sie sichtbar.

**Pipeline:** Neues Feld `fv_ohne_kursanker` in `ts_bewertung.FELDER`, Test in `tests/test_ts_bewertung.py`. `kgv_inputs` enthält jetzt `wachstum_huerde` und `wachstum_faktor`.

## 13.12.2026 · Reverse DCF auf Eigenkapitalebene (reverse_dcf_fcfe_v1, Konstrukt 0.13, Entscheidung des Nutzers)

Abgleich von `valuation.ts`, `scanner-evaluation.ts` und `risk-construct.ts` aus valueapp-cf (Branch `claude/reverse-dcf-fcfe`).

**Änderung:**
- Der Reverse DCF der Erwartungslücke hatte denselben Doppelabzug der Schulden wie der alte DCF.
- Ziel ist jetzt der Börsenwert statt Börsenwert + Nettoschulden. Abgezinst wird mit den Eigenkapitalkosten statt dem WACC.
- Die Methode der Erwartungslücke heißt `reverse_dcf_minus_revenue_growth_v2`.

**Probelauf** (1.342 Titel):
- Das vorausgesetzte Wachstum sinkt im Median um 0,9 Pp. Bei Verschuldung über 25 % sind es −5,4 Pp., bei Nettokasse +0,6 Pp.
- Die Punkte der Erwartungslücke ändern sich bei 472 Titeln, das Mittel sinkt von 38,7 auf 34,4.

Regeln, Verzerrung und Tests stehen in valueapp-cf `RISIKOSCORE.md`, Abschnitt „Version 0.13“. Nach dem Tageslauf `daily-risk` bitte die tatsächliche Wirkung auf den Score gegen diesen Probelauf prüfen.

## Prognose-EPS über die Quartalsbasis (konsens_quartalsbasis_v1, 14.12.2026)

**Befund:** 161 von 1.342 Titeln hatten kein Prognose-EPS, weil der Konsens mehr als Faktor 2 vom berichteten EPS abwich und das Vorjahres-Ist der Analysten nicht zum berichteten EPS passte. Ursachen (Messung auf dem Scannerlauf vom 14.12., 00:04):

| Ursache | Titel |
|---|---|
| Analysten auf bereinigter Basis, eigenes Jahres-EPS stimmig (Gewinn ÷ Aktienzahl, gleiche Periode) | 133 |
| davon berichtet niedriger als das Analysten-Ist (Abschreibungen, Sonderlasten) | 123 |
| davon berichtet höher (Einmalgewinne) | 10 |
| EPS je Stammaktie weicht von Gewinn ÷ Aktienzahl ab (Vorzugs- und Hybridkapital, Minderheiten) | 10 |
| Vergleich mit dem Anbieter-EPS, weil kein aktueller Jahresabschluss übernommen wurde | 14 |
| davon fehlt der neue Abschluss (EZJ, IFX, J; Geschäftsjahr 2026 bekannt, nicht geliefert) | 3 |
| Konsenswährung falsch gekennzeichnet (GMAB, YAR) | 2 |
| Daten fehlen (EPS 0 oder Ist 0) | 2 |

Ein Fehler im eigenen Code lag nicht vor. Die Sperre war bei allen Titeln begründet. Die nordischen Titel GMAB, YAR, NOD, NSIS und ROCK liefern den Yahoo-Konsens in Notierungswährung, gekennzeichnet als Berichtswährung. Sie bleiben wie bisher offen, weil die Kennzeichnung nicht stimmt (Identität vor Inhalt).

**Entscheidung des Nutzers:** Quartalsprüfung. Der Konsens gilt auch über Faktor 2, wenn bereinigter und berichteter Gewinn der letzten vier Quartale höchstens ×1,33 auseinanderliegen. Dann war die Abweichung im Geschäftsjahr ein Einmaleffekt.
- Quellen: Yahoo-Ist der Analysten (`surprises`, `yahoo_earnings_history_v1`) und berichtetes verwässertes Quartals-EPS (`quartal_ist`, `yahoo_quarterly_actuals_v1`), dieselben vier jüngsten Stichtage.
- Frische: Abruf ≤ 45 Tage, jüngstes Quartal ≤ 200 Tage. Beide Summen > 0. Der Konsens ist höchstens das Dreifache des bereinigten Quartals-Ist (`FORWARD_MAX_GROWTH`).
- Kennzeichnung `eps_forward_check: quartale_gleiche_basis`, `eps_forward_basis` (Methode, Verhältnis, Quartale, `scoreContribution: 0`) und Quellentext.
- PEG bleibt bei diesen Titeln offen. Ein Wachstum gegen ein Einmaleffektjahr wäre Scheinwachstum (OMV vorher PEG 0,04).
- Liegt das Verhältnis über ×1,33, bleibt die Prognose offen. Der Grund nennt jetzt das Verhältnis oder warum die Quartale nicht prüfbar sind.
- Gültige Prognosen mit dauerhaft bereinigter Basis (über ×1,33) bekommen nur einen Hinweis. Sie zählen nicht anders.

Neues Scannerfeld `eps_forward_basis` (FELDER in `ts_bewertung.py`).

**Probelauf** (Eingaben aus Lauf 49166500398, 1.342 Titel, alter gegen neuen Build):
- Prognose neu gültig bei 25 Titeln: ALAB, ALNY, CCI, COF, CVNA, EXPE, GLW, HSY, IR, LOOMIS.ST, MET, NESTE.HE, NHY.OL, NXPI, OMV.VI, OXY, PKN.WA, PODD, PSX, REP.MC, SALM.OL, SHOP, SOBI.ST, SWK, VLO. Keine Prognose fällt weg.
- Weiter offen: 136 Titel. 88 sind nicht prüfbar (Quartalszahlen fehlen oder es gibt keine vier passenden Quartale, vor allem Europa und Japan). 45 haben eine dauerhaft bereinigte Basis, 3 einen Quartalsgewinn ≤ 0.
- Hinweis „bereinigte Gewinnbasis“ bei 41 gültigen Prognosen.
- Urteile: kauf 67 → 69 (ALNY, PODD). Sonst ALAB meiden → beobachten, OMV meiden → beobachten, TOM.OL meiden → beobachten, CVNA beobachten → meiden, 8411.T beobachten → meiden.
- Fair Value bei 6 Titeln geändert. ALAB 87,78 → 238,70 (Streuung 14,2, Urteil höchstens beobachten), ALNY 217 → 286, PODD 138 → 198, MET 68,6 → 81,3 (Verlässlichkeit hoch → niedrig), COF 153 → 172, CVNA 82 → 55.
- Value-Note bei 159 weiteren Titeln über die Peers verschoben (Median −0,4, −12,6 bis +9,3). Bei 43 Titeln reicht die Zahl der Peers mit Prognose jetzt für Forward-KGV und PEG im Peer-Vergleich.
- CVNA gilt nur mit den Eingaben vor split_basis_v1. Mit bereinigten Fundamentaldaten ist das EPS offen, die Prognose also nicht prüfbar.

**Verzerrung:**
- Die Regel öffnet nur Titel, deren jüngste Quartale die Bereinigung nicht mehr brauchen. Firmen, die dauerhaft bereinigen (Abschreibungen auf Zukäufe, Aktienvergütung), bleiben offen. Sie sähen sonst mit dem bereinigten Konsens systematisch billig aus.
- Einmalverluste im Jahres-EPS machen die Titel nicht billiger: Der PEG bleibt offen. Das begründete KGV rechnet weiter mit dem berichteten EPS (bei berichtet > 1,4 × Konsens mit dem Konsens, `epsBasis`).
- Grenze bei ×1,33: ALAB (1,32) und MET (1,32) liegen knapp darunter, TWLO (0,75, also ×1,34 in die andere Richtung) knapp darüber. Die Grenze ist nicht kalibriert. Sie entspricht der bisherigen Toleranz für die Gewinnbasis (25 % in die andere Richtung).
- Europa und Japan profitieren kaum, weil Yahoo dort oft keine Quartalszahlen liefert (88 Titel nicht prüfbar).

Regeln und Tests stehen in valueapp-cf `FORTSCHRITT.md` (14.12.2026) und `tests/konsens-quartalsbasis.test.mjs`.

## Abgeleitetes Quartals-EPS für die Konsensbasis (quartal_eps_aus_gewinn_v1, 15.12.2026, Entscheidung des Nutzers)

**Befund** (Universum 15.12., 02:51 UTC): 88 Titel hatten kein Prognose-EPS, weil die Gewinnbasis der letzten vier Quartale nicht prüfbar war (P12).

| Ursache | Titel | Umgang |
|---|---|---|
| Quartal vorhanden, Yahoo liefert kein verwässertes EPS, nur den Gewinn | 33 | jetzt Ableitung |
| jüngstes Quartal noch nicht in der Quartals-GuV (Verzug) | 12 | löst sich mit dem nächsten Abruf |
| keine Quartalszahlen (fast nur London, Paris, Schweiz: Halbjahresberichter) | 40 | offen, keine freie Quelle |
| Gewinn der letzten vier Quartale ≤ 0 | 3 | offen |

**Regel:** Fehlt das EPS eines Quartals, gilt Quartalsgewinn der Stammaktionäre ÷ verwässerte Aktienzahl des letzten Jahresabschlusses. Das gilt nur für die Prüfung der Gewinnbasis, nie für KGV oder Fair Value. Bedingungen:

| Bedingung | Wert |
|---|---|
| Gewinn ÷ Aktienzahl trifft das Jahres-EPS | ±2 % |
| Jahresabschluss höchstens | 456 Tage alt |
| gleiche Währung von Abschluss und Quartalen | ja |
| kein Split seit Beginn des ältesten Quartals (oder seit dem Abschluss) | ja, ungültiges Split-Datum sperrt |
| kein offener Befund der Split-Prüfung | ja |
| Gegenprobe: mindestens ein Quartal im Fenster mit geliefertem EPS, jedes trifft die Ableitung | ±10 % (Bezug mindestens Jahres-EPS ÷ 4) |

Die abgeleiteten Quartale stehen maschinenlesbar in `eps_forward_basis.eps_abgeleitet` und im Hinweistext der Einzelanalyse. Der Exporter speichert dafür `net_income_common` je Quartal.

**Genauigkeit** (alle 644 Quartale von 312 Titeln, bei denen Yahoo EPS und Gewinn liefert): Abweichung der Ableitung im Median 0,7 %, P90 3,7 %, P95 6,3 %. Die Ausreißer über 33 % (12 Quartale) haben zwei Ursachen: Splits (5802.T, 5803.T, 6861.T, 8267.T, die Split-Sperre greift) und mehrere Aktiengattungen oder Fehler im Yahoo-EPS (SRT3.DE, FE, 9503.T, 543A.T, 6472.T, 6762.T). Deshalb gibt es die Gegenprobe; ohne sie wäre Sartorius (geliefert 0,96 gegen abgeleitet 0,42) durchgerutscht.

**Probelauf** (Eingaben des Laufs 49397775314, Uhr fest auf 02:51 UTC, Quartalsgewinne für die 361 betroffenen Titel einmalig abgerufen; ohne Gewinne ist das Ergebnis bei allen 1.342 Titeln gleich main):

| Ergebnis für die 33 Titel | Titel |
|---|---|
| Prognose gilt neu | 10: 3405.T, 6981.T, 7011.T, 7211.T, ADM, CVS, FIS, HUM, KGX.DE, VNA.DE |
| offen: dauerhaft bereinigte Basis | 9: DIM.PA, DSV.CO, EVK.DE, LEG.DE, LTMC.MI, R3NK.DE, RHM.DE, ZAL.DE, ZBH |
| offen: Konsens über dem Dreifachen des Quartals-Ist | 2 |
| offen: Ableitung gesperrt (Gegenprobe fehlt 2, verfehlt 2, Jahres-EPS nicht getroffen 2, Jahres-EPS offen 1) | 7 |
| unverändert offen: jüngstes Quartal fehlt in der Quartals-GuV (8630.T, AKE.PA, IFX.DE), Analysten-Ist fehlt (HAG.DE), Gewinn Q4 2025 fehlt (MRL.MC) | 5 |

Dazu bekommen 4 Titel mit schon gültiger Prognose einen neuen Hinweis zur bereinigten Basis (ADEN.SW, AIG, RWE.DE, XYZ; `scoreContribution: 0`). Kein Urteil wechselt. Composite steigt bei ADM 19 → 37 und 7011.T 35 → 42, weil die Bewertungskategorie erst mit der Prognose die Mindestabdeckung erreicht. Ein Fair Value ändert sich: Vonovia 39,49 → 25,24. Ursache ist nicht die Genauigkeit der Ableitung (abgeleitet nur Q4 2025, die drei Gegenproben passen), sondern dass mit dem vierten Quartal die bestehende Regel `konsens_quartalsbasis_v1` greift, knapp an der Grenze (×0,752 bei Grenze ×0,752). Danach gilt der bereinigte Konsens 1,76 €, das Forward-KGV kommt hinzu, und der Korrektur-Schutz greift.

**Verzerrung:** Die Ableitung macht Titel nur prüfbar; das Ergebnis kann „gültig“ oder „offen“ sein (10 gegen 18 im Probelauf). Abweichungen der Jahres-Aktienzahl von der Quartals-Aktienzahl (Rückkäufe, Ausgaben) liegen meist unter 5 % und damit weit innerhalb der Toleranz ×1,33 der Basisprüfung. Halbjahresberichter bleiben offen; das trifft systematisch London und Paris.

**Grenzen:** Die Grenze ×1,33 der Basisprüfung ist nicht kalibriert; Titel nahe der Grenze (Vonovia) können zwischen offen und gültig wechseln. Bis der nächste fundamentals-daily `net_income_common` schreibt, wirkt die Regel nicht. **Eigenes Versäumnis, behoben am 15.12.:** Der Exporter fragt die Quartals-GuV nur nach 30 Tagen oder nach einem Berichtstermin neu ab. Nach dem ersten Lauf hatten deshalb nur 147 von 1.319 Dateien den Quartalsgewinn, von den 361 betroffenen Titeln 1, von den 10 Zieltiteln keiner. Der Probelauf hatte die Gewinne für alle eingesetzt. Jetzt wird ein Stand ohne das Feld einmalig neu abgefragt. Die Regelkennung des Vorwärtstests steigt auf `bewertung_15_12_2026`.

## EV/Umsatz für wachsende Verlustbringer als Kontext (ev_umsatz_kontext_v1, 16.12.2026, Entscheidung des Nutzers)

**Anlass:** Ein Lernvideo zur Methodenwahl („match the tool to the company“) empfiehlt für wachsende Firmen mit Verlust ein Umsatz-Multiple. Die Playbooks wählen die Methoden bereits nach Firmentyp: Banken über KBV, Zykliker über EV/EBITDA, KBV und Ertragswert, reife Firmen über DCF und KGV, REITs über Kurs/Cashflow. Bei Verlust fällt das KGV weg. Eine Umsatz-Methode fehlte.

**Befund** (Universum 15.12., 18:47 UTC): 79 Titel mit EPS ≤ 0, alle mit Fair Value aus EV/EBITDA, KBV, Ertragswert oder DCF. Mit geprüfter Dreijahresreihe wachsen 8 davon um mindestens 15 % p. a. Die übrigen sind Zykliker im Tief (Ford, Dow, Intel), Firmen mit Sonderabschreibungen (Sony, Bayer) oder schrumpfende Firmen (Puma, Stellantis). Bei ihnen liegt das Problem in der Marge, nicht im frühen Wachstum; ein Umsatz-Multiple wäre dort falsch. Meine erste Zählung (10) hatte das Ersatzwachstum aus dem letzten Jahr mitgezählt (ANT, ABVX.PA); beide haben keine geprüfte Reihe und keinen Umsatz in den Kennzahlen.

**Entscheidung:** Zunächst nur Kontext (`scoreContribution: 0`). Fair Value, Urteil und Scores bleiben unverändert. Über die Aufnahme in den Fair Value entscheidet der Nutzer nach der Prüfung (unten).

| Regel | Wert |
|---|---|
| eigenes EV/Umsatz (`evUmsatz`, Feld `ev_umsatz` jeder Universumszeile) | (Kurs × Aktien + Nettoschulden) ÷ Umsatz |
| gültiger Bereich | 0,05–100; Unternehmenswert ≤ 0, fehlende Nettoschulden, fehlender Umsatz oder gesperrte Datenprüfung: offen mit Grund |
| Kontext nur, wenn | EPS ≤ 0, kein Finanzmodell, geprüfte Dreijahresreihe des Umsatzes (`umsatzCagr3`, kein Ersatz) ≥ 15 % p. a. |
| Vergleichswert je Aktie | (Median EV/Umsatz der Peers × Umsatz − Nettoschulden) ÷ Aktien |
| Peers | mindestens 5 mit geprüftem `ev_umsatz` (Methode und Bereich werden beim Lesen erneut geprüft) |
| daneben | Bruttomarge des Titels und Median der Peers |

Keine Sektortabelle: Gemessene Branchen-Multiples für EV/Umsatz liegen nicht vor, eine geschätzte Tabelle wäre eine ungeprüfte Kalibrierung. Fehlen Peers, bleibt der Wert offen.

**Anzeige:** Kachel „Umsatz-Multiple (Kontext)“ unter „Gegenprüfungen“ mit Abstand zum Kurs, nie als „gut“ oder „Warnung“. Dazu eine gelbe Zeile unter „Berechnung und Datenqualität“.

**Probelauf** (Eingaben des Laufs 49652298351, Uhr fest auf 15.12. 23:30 UTC, gegen main): Außer den beiden neuen Feldern ändert sich bei keinem der 1.342 Titel ein Feld. `ev_umsatz` hat bei 1.290 Titeln einen Wert. Offen sind 16 ohne Umsatz, 16 mit Nettoliquidität über dem Börsenwert, 13 ohne Nettoschulden, 4 mit gesperrter Datenprüfung, 1 ohne Kurs oder Aktienzahl und 2 außerhalb des Bereichs.

| Titel | Wachstum p. a. | EV/Umsatz | Median Peers | Wert je Aktie | zum Kurs | Fair Value |
|---|---|---|---|---|---|---|
| BE | 23,2 % | 25,9 | 3,1 | 20,84 | −88 % | 57,19 |
| CRWD | 25,5 % | 47,8 | 16,6 | 81,93 | −64 % | 256,24 |
| CRWV | 373,4 % | 7,2 | 5,3 | 18,60 | −53 % | 75,01 |
| DHER.DE | 18,9 % | 1,0 | 1,4 | 54,83 | +46 % | 17,56 |
| LITE | 48,9 % | 17,2 | 4,5 | 153,38 | −73 % | 247,34 |
| RKLB | 56,9 % | 58,7 | 4,1 | 4,96 | −91 % | 90,32 |
| IP, SPCX | – | – | offen: nur 4 Peers | – | – | – |

Der Umsatzvergleich liegt bei 5 von 6 Titeln weit unter dem Kurs und dem Fair Value. Ein möglicher Grund: Die Peers wachsen langsamer, und der Median bildet das Wachstum nicht ab. Gemessen ist das nicht.

**Verzerrung:** Ein Umsatz-Multiple übersieht die Marge. Die Peers sind meist profitabel; an ihrem Multiple gemessen sieht ein Verlustbringer zu gut aus. Deshalb steht die Bruttomarge daneben, etwa CRWV 14,6 % gegen 70,8 % der Peers. In Hype-Phasen sind die Multiples der ganzen Branche überhöht; der Peer-Median zeigt das nicht. Umgekehrt kann der Median schnell wachsende Titel unterschätzen, wenn die Peers langsam wachsen. Beides spricht dafür, die Zahl vorerst nur zu zeigen.

**Grenzen:** 8 Titel, davon 2 offen; Aussagen über die Treffsicherheit sind damit nicht möglich. Die Schwelle von 15 % ist eine gesetzte Grenze, nicht gemessen. Die Peers stammen aus der allgemeinen Peer-Auswahl, nicht aus einer Auswahl nach Wachstum.

**Prüfung am 27.01.2027:** Für die Titel mit Kontext gegenüberstellen, wie sich Kurs, Fair Value und Umsatzvergleich seit dem 16.12. entwickelt haben, und ob sich Titel oder Peers geändert haben. Danach entscheidet der Nutzer: weiter nur Kontext, Aufnahme in den Fair Value mit festem Gewicht, oder Fair Value der Gruppe offen.

## Reverse DCF mit dem Zins des DCF (reverse_dcf_abstand_v1, 14.12.2026)

**Entscheidung des Nutzers:** Der Reverse DCF zinst mit `dcfZins` ab, also mit demselben Zins wie der DCF. Der Abstand zum Endwachstum ist 4,5 statt 4 Pp. Erwartungslücke `reverse_dcf_minus_revenue_growth_v3`, Konstrukt 0.14.

**Probelauf** (Lauf 49166500398, 1.342 Titel):
- Betroffen sind 88 Titel mit niedrigem Zins (78 Japan, 10 Schweden). Das vorausgesetzte Wachstum steigt dort im Median um 0,9 Pp.
- Lückenpunkte bei 28 Titeln höher (bis +7,3).
- Fair Value und Urteile unverändert.

Regeln, Verzerrung und Tests stehen in valueapp-cf `RISIKOSCORE.md`, Version 0.14.

## Gemeldeter freier Cashflow nur mit Investitionsnachweis (fcf_capex_nachweis_v1, Konstrukt 0.15, 14.12.2026)

Entscheidung des Nutzers nach Prüfung von KION. Code in `risk_precompute/src/lib/roic.ts` (`fcfInvestitionsnachweis`) und `valuation.ts` (`fcfBasis`, `fcfNachweis`); identische Kopien aus `valueapp-cf`.

- **Befund:** ROIC meldet bei 279 von 1.334 Titeln keine Investitionsfelder, obwohl der Investitions-Cashflow negativ ist. `cf_free_cash_flow` ist dort gleich dem operativen Cashflow, und der FCFF enthält keinen Capex-Abzug. KION: FCFF 1.364 Mio €, eigener FCF laut Geschäftsbericht 709,5 Mio €.
- **Regel:** Der Rückfall des DCF auf den gemeldeten FCF (ohne geprüfte Cash-Conversion) zählt nur, wenn die ROIC-Cashflow-Zeile desselben Stichtags ein Investitionsfeld meldet oder ihr FCF um mehr als 0,1 % vom operativen Cashflow abweicht. Sonst bleiben DCF und Reverse DCF offen, mit Grund. Die Erwartungslücke im Risikokonstrukt fällt auf den EV/EBITDA-Ersatz.
- **Prüfung beim Lesen:** Der Nachweis wird im Scanner aus den ROIC-Rohblöcken neu gerechnet. Ein mitgelieferter Wert wird verworfen.
- **Probelauf** (Eingaben aus Lauf 49166500398, Scanner-Bundle main gegen Branch):
  - Fair Value bei 13 Titeln geändert, kein Urteil und kein Composite. KION 62,88 → 48,14; Omnicom 169,14 → 78,84; Veolia 65,04 → 43,82.
  - Erwartungslücke bei 46 Titeln neu offen; dort wirkt der EV/EBITDA-Ersatz.
- **Offen:** Bei 19 von 20 Rückfällen ist der gemeldete Wert ein FCFF vor Zinsen im Eigenkapital-DCF. Dafür braucht es eine eigene Entscheidung.
- **Grenze:** Die Python-Reihe `fcf_reihe` (nur Anzeige) nutzt weiter `cf_free_cash_flow`.
- Details in `valueapp-cf/RISIKOSCORE.md`, Version 0.15.

## Schutzregel: Ausnahme bei ausgefallenem Buchwert (korrektur_schutz_kbv_ausfall_v1, 14.12.2026)

Entscheidung des Nutzers nach dem Vergleich mit dem Python-Dashboard (Micron: Streamlit 831 $, App 515 $).

**Zerlegung Micron** (Kurs 756,75 $):

| Schritt | Streamlit (`valuation.py`) | App |
|---|---|---|
| EV/EBITDA (Multiple 8,5) | 849 (EBITDA 108,8 Mrd, Gipfel) | 496 (EBITDA 62,3 Mrd zur Zyklusmitte) |
| Ertragswert | 453 | 230 |
| Buchwert | KBV 1,8 → 220, verworfen | KBV 0,82 → 100, verworfen |
| Analystenziel | 1.418 | 1.421 |
| Fair Value | 831 | ohne Zyklusmitte 808, mit 648, nach Schutzregel 515 |

Kein Rechenfehler. Die Schutzregel `zyklus_korrektur_schutz_v1` hielt 515 fest, weil das Verwerfen des Buchwerts den Wert hob. Der Vergleichswert beruht aber auf dem festen KBV 1,8, das `kbv_zyklus_v1` als zu hoch verworfen hat.

**Regel:** Bei Zyklikern entfällt der Schutz, wenn alle drei Bedingungen gelten:

1. Nur der Buchwert wurde gesenkt.
2. Der Buchwert fehlt im Kern.
3. Mindestens `KBV_AUSFALL_MIN_TRAGEND = 2` eigene Methoden (ohne Analystenziel) tragen mit mindestens halbem Gewicht.

Wurde auch EV/EBITDA über den Abschreibungsfaktor gesenkt, gilt der Schutz unverändert. Kennzeichnung: `fv_korrektur_schutz.kbv_ausfall` (Methode, tragende Methoden).

**Verworfen:** Den Buchwert im Vergleichslauf gar nicht zurückzusetzen. Das änderte 70 Fair Values, darunter LITE +167 % und ECHO +49 %, bei denen nur das Analystenziel übrig bliebe.

**Probelauf** (1.342 Titel, gegen main):

- 9 Fair Values steigen, Median +11 %: MU, EBAY, AKRBP.OL, NDX1.DE, ROCK-B.CO, NKT.CO, EQNR.OL, EDV.L, SMIN.L.
- Urteile und Composite ändern sich nicht. Der Quantum ändert sich bei 7 Titeln.
- 66 Zykliker bleiben geschützt.

**Grenze:** Streamlit rechnet weiter mit Gipfel-EBITDA und festem KBV 1,8. Die Werte beider Oberflächen sind bei Zyklikern nicht vergleichbar.

## „kauf“ nur mit Gegenprobe ohne Kursanker (kauf_gegenprobe_v1, 14.12.2026)

Entscheidung des Nutzers (OPL P08). Kopie von `scanner-evaluation.ts` aus valueapp-cf#235.

- **Befund** (1.314 Titel): Kursband und Medianabstand (`fv_stetig_v1`) heben den Fair Value bei 326 Titeln um mehr
  als 10 % und senken ihn nur bei 44. Von 66 „kauf“ hingen 5 am Anker.
- **Regel:** „kauf“ gilt nur, wenn der Kurs auch beim Einstieg ohne Kursanker liegt (`fv_ohne_kursanker.wert` ×
  (1 − Sicherheitsabschlag)). Ist der Wert ohne Kursanker offen, gibt es kein „kauf“. Fair Value, Einstieg und die übrigen
  Urteile bleiben unverändert.
- **Probelauf** (1.342 Titel, Eingaben aus Lauf 49255435667, gegen main): PLUS.L, FTK.DE, PGR, 6857.T und 9022.T
  wechseln von kauf zu beobachten, danach 61 statt 66 „kauf“. Sonst keine Wirkung.

## FCF-Reihe des Python-Dashboards mit Investitionsnachweis (14.12.2026)

`roic.cashflow_reihe` (Cash-Conversion im lokalen Streamlit-Dashboard, `fcf_reihe`) nahm `cf_free_cash_flow` ungeprüft. Bei Firmen, deren ROIC-FCF dem operativen Cashflow gleicht (KION 2025: 1.131,8 Mio. statt eigener 709,5 Mio.), war die Reihe zu hoch. Jetzt gilt dieselbe Regel wie in der App (`fcf_capex_nachweis_v1`, valueapp-cf `src/lib/roic.ts`):

- Gemeldeter FCF zählt mit Investitionsfeld (auch 0) oder mit mehr als 0,1 % Abstand zum operativen Cashflow.
- Sonst gilt operativer Cashflow minus Investitionen, wenn beide vorliegen.
- Sonst bleibt das Jahr offen.
- Neu erkannt werden die ROIC-Schlüssel `cf_cash_from_oper` und `cf_cap_expenditures`. Gesucht wurde bisher nach `cf_cash_from_operations` und `cf_capital_expenditures`.

**Wirkung:** Der Pfad läuft nur mit ROIC-Schlüssel, also nicht in den GitHub-Läufen. Veröffentlichte Daten ändern sich nicht. Die Cash-Conversion der App (`cash-conversion.ts`) verlangt schon immer ein Investitionsfeld. Tests: `tests/test_roic_fcf_nachweis.py` (7), im Workflow `precompute-3tage`.
## Unternehmens-DCF für den gemeldeten freien Cashflow (dcf_fcff_v1, Konstrukt 0.16, 14.12.2026)

Kopien aus valueapp-cf (`valuation.ts`, `scanner-evaluation.ts`, `risk-construct.ts`).
- Der gemeldete FCF (ROIC `ttm_free_cash_flow_firm`, vor Zinsen) wird mit dem WACC abgezinst; danach werden die Nettoschulden abgezogen.
- Die normalisierte Basis (Gewinn × Cash-Conversion) bleibt bei `dcf_fcfe_v1`.
- Der Reverse DCF zielt beim gemeldeten FCF auf Börsenwert + Nettoschulden (Erwartungslücke `…_v4`).
- Probelauf über 1.342 Titel: 16 DCF, 15 Fair Values und 31 Erwartungslücken ändern sich. 1 Urteil wechselt (COLO-B „kauf“ → „beobachten“). Regeln, Begründung und Grenzen stehen in valueapp-cf `RISIKOSCORE.md` (0.16).

## Immobilien mit Zeitwertbilanzierung: Ziel-KBV 1,0 (kbv_immobilien_nav_v1, 14.12.2026)

Entscheidung des Nutzers (OPL P09). Kopie von `valuation.ts` aus valueapp-cf#234.

- **Befund** (59 REITs und Immobilienentwickler im Finanzmodell): Das feste Sektor-KBV 1,8 passt nur zur
  Kostenbilanzierung.
  - USA: Markt-KBV im Median 2,31; die Buchwert-Methode ergibt 0,78 × Kurs.
  - Außerhalb USA/Japan (IFRS/IAS 40, Swiss GAAP FER, Buchwert ≈ NAV): Markt-KBV 0,91; die Buchwert-Methode ergab
    1,98 × Kurs.
- **Regel:** Zeitwert-Länder (`IMMOBILIEN_ZEITWERT_LAENDER`) bekommen Ziel-KBV 1,0. USA und Japan behalten das
  Sektor-KBV. Bei anderem oder fehlendem Land bleibt die Methode offen, mit Grund. `fv_kbv_finanz` trägt dann
  `immobilien_nav: "kbv_immobilien_nav_v1"`.
- **Probelauf** (1.342 Titel, Eingaben aus Lauf 49255435667, zweiter Durchgang mit Peer-Kurs/Cashflow, gegen main):
  - 25 Fair Values sinken, im Median −10,9 % (−7,3 bis −19,5 %).
  - MRL.MC wechselt von kauf zu beobachten, LAND.L von beobachten zu meiden.
  - Außerhalb der Immobilien keine Wirkung.
- **Grenzen:** Das Land ist eine Näherung für den Standard (IAS 40 erlaubt auch das Kostenmodell). Abschläge für
  latente Steuern (EPRA NTA) fehlen.

## Mindestabdeckung der Bewertungskategorie (value_mindestabdeckung_v1, 14.12.2026)

Entscheidung des Nutzers (OPL P23). Kopien von `scoring.ts` und `scanner-evaluation.ts` aus valueapp-cf#236.

- **Befund** (1.341 Titel): Offene Bewertungskennzahlen fallen aus der Kategorie, der Rest wird neu gewichtet. Bei nur
  einer verbliebenen Kennzahl (22 Titel, meist KBV) lag der Value-Score im Median bei 100.
- **Regel:** Die Kategorie zählt nur mit mindestens 3 von 5 Kennzahlen (schlechteste Note zählt als vorhanden), sonst
  offen mit Grund und nicht im Firmenprofil. „kauf“ setzt sie voraus.
- **Probelauf** (1.342 Titel, Eingaben aus Lauf 49255435667, gegen main): 115 Kategorien offen, Firmenprofil dort im
  Median −6. 15 Urteile, davon kauf → beobachten III.L, INDU-C.ST, INVE-B.ST, LEG.DE; kauf → meiden PAH3.DE.


## Quantum: Momentum nur einmal (quantum_momentum_einmal_v1, 17.12.2026)

Entscheidung des Nutzers (OPL P19, Option „Nur Momentum“). Kopien von `evaluation.ts` und `scoring.ts` aus valueapp-cf
`claude/quantum-momentum`.

- **Befund** (1.342 Titel, Formel in `scoring.ts`): Das Quantum besteht aus 30 % Firmenprofil, 40 % Abstand zum Fair Value,
  15 % Analystenvotum und 15 % Momentum. Momentum steckt aber auch im Firmenprofil (je Playbook 10–15 %). Die nominellen
  Gewichte waren deshalb: Abstand 40 %, Momentum 18–19,5 %, Votum 15,5 %, Bewertungskennzahlen und Qualität je 4,5–9 %,
  Wachstum 3–10,5 %, Bilanz 3–6 %. Spearman mit dem Quantum: Abstand 0,76, Firmenprofil 0,47, Votum 0,20, Momentum 0,19.
- **Regel:** Für den Profilteil im Quantum gelten dieselben Playbook-Gewichte ohne Momentum, neu normiert. Er heißt
  „Firmenprofil ohne Momentum“ (`QUANTUM_PROFIL_TEIL`), die Methode ist `QUANTUM_METHODE`. Das Firmenprofil selbst
  (Composite) bleibt unverändert. Ohne übrige Kategorie bleibt der Teil offen.
- **Nicht geändert:** Die Analystenmeinung zählt weiter dreifach (Votum, Katalysator, Analystenziel als
  Fair-Value-Methode bei 1.330 von 1.342 Titeln, median 16 % des Fair-Value-Gewichts). Das war eine eigene Option;
  der Nutzer hat sie nicht gewählt.
- **Probelauf** (Scanner-Eingaben 17.12. 11:35 mit den Fundamentaldateien nach dem ersten Bestätigungslauf). Verglichen
  wurde gegen main mit nachgezogener `fundamental-supplement.ts` (ValueApp#451), damit nur diese Wirkung zählt:
  - Quantum geändert bei 1.287 von 1.326 Titeln; median |Δ| 0,9, p90 1,9, max 4,7 Punkte; Mittel −0,5.
  - 114 Titel ändern sich um ≥ 2 Punkte, 23 um ≥ 3 Punkte.
  - Urteil 0 geändert, Firmenprofil 0 geändert, kein Wechsel offen/gefüllt.
  - Rangfolge: Top 20 zu 17 gleich, Top 50 zu 49, Top 100 zu 92.
  - Die Korrelation von Momentum und Δ ist −0,80. Größte Rückgänge EXO.AS −4,7, SIGN.SW, SOF.BR, WELL je −4,5
    (Momentum 79–90); größte Anstiege ZEAL.CO +3,2, PAF.L +2,9, NVDA +2,8, IP +2,7 (Momentum 19–24).
- **Verzerrung:** Vorher sahen Titel mit starkem Kurstrend systematisch besser aus, als das genannte Gewicht von 15 % sagt.
  Die Änderung wirkt in beide Richtungen und begünstigt keine Firmengruppe außer über den Trend selbst.
- **Grenzen:**
  - Die Gewichte sind weiter nicht kalibriert.
  - Der Signalvergleich (`signalvergleich.py`, Signal „quantum“) und der Vorwärtstest mischen ab dem 17.12. beide
    Methoden. Der Methodenname steht im App-Ergebnis (`q.methode`), nicht in `cf_universum`.
  - Die Änderungsübersicht der App (Schwelle ±10 Punkte) schlägt durch diese Umstellung nicht an.

## Schutzregel: gleitende Ausnahme bei ausgefallenem Buchwert (korrektur_schutz_kbv_ausfall_v2, 19.12.2026)

Entscheidung des Nutzers („Gleitender Übergang“) nach dem Sprung bei Micron.

**Befund:** Der Fair Value von Micron fiel am 19.12. von 658,81 $ auf 503,99 $, obwohl sich die Eingaben kaum bewegten (EV/EBITDA 496,07, Ertragswert 231,6 → 230,5, Analystenziel 1.395 → 1.353). Der Faktor des Ertragswerts sank von 0,500 auf 0,479. Damit trugen nur noch eine statt zwei eigene Methoden mit mindestens halbem Gewicht; die Ausnahme v1 entfiel, und die Schutzregel setzte den Wert ganz auf den Vergleichswert 503,99. Seit Einführung am 14.12. kippte nur Micron. Kein Rechenfehler, aber eine harte Schwelle mit 24 % Wirkung bei 0,02 Faktorpunkten.

**Regel:** Bedingungen 1 und 2 wie v1 (nur der Buchwert gesenkt, Buchwert nicht im Kern). Statt der harten Schwelle gilt ein Anteil nach dem Faktor `f₂` der zweitstärksten eigenen Kernmethode (ohne Analystenziel und Ersatzwert):

| `f₂` | Anteil der Ausnahme | Fair Value |
|---|---|---|
| ≤ 0,4 | 0 | Vergleichswert (Schutz voll) |
| 0,4 – 0,6 | (f₂ − 0,4) ÷ 0,2, auf 3 Stellen | Vergleichswert + Anteil × (gewichteter Wert − Vergleichswert) |
| ≥ 0,6 | 1 | gewichteter Wert (Ausnahme voll) |

Konstanten: `KBV_AUSFALL_RAMPE = [0.4, 0.6]`, `KBV_AUSFALL_MIN_TRAGEND = 2`, Funktion `kbvAusfallAnteil`. Die Mitte der Rampe liegt auf der alten Schwelle 0,5. Kennzeichnung: `fv_korrektur_schutz.kbv_ausfall` mit `faktor` und `anteil`; die Einzelanalyse nennt „zu X % ausgesetzt“ und den Faktor. `geschuetzt` ist nur bei Anteil 0 wahr.

**Probelauf** (Bewertungseingaben aus Lauf 50419754592, 1.342 Titel, alter gegen neuer Scanner-Build, gleiche Eingaben):
- 1 Titel ändert sich: MU 503,99 → 562,50 $ (+11,6 %, Anteil 0,395 bei Faktor 0,479). Abstand zum Kurs −41,4 → −34,6 %, Quantum 52,3 → 55,6, Einstieg 362,87 → 405,00, 12M-Ziel 989,15 → 998,44. Urteil unverändert.
- Ausnahme: 8 → 9 Titel, davon 1 mit Teilanteil. Geschützt: 68 → 67.
- Zwischen 0,5 und 0,6, wo v2 weniger hebt als v1, liegt derzeit kein Titel.
- 9983.T zeigt 0,01 Abweichung; dieselbe tritt zwischen zwei Läufen des alten Builds auf (Rauschen, nicht diese Regel).

**Verzerrung:** Unter 0,5 hebt v2 gegenüber v1, zwischen 0,5 und 0,6 senkt v2. Die Regel wirkt nur nach oben gegenüber dem Vergleichswert und nur, wenn Ertragswert und EV/EBITDA (beide zur Zyklusmitte) tragen, nie über das Analystenziel. Die Rampe nimmt einen Sprung heraus, sie ist nicht kalibriert.

**Grenze:** Die Herkunftszerlegung (`nach_herkunft`) bezieht sich auf den gewichteten Wert, nicht auf den gemischten; das gilt wie bisher auch bei voller Schutzregel.

### Nachprüfung 21.12.2026 (P40, 7 Stände 19.12. 21:01 bis 21.12. 04:08 UTC)

**Zustand im letzten Stand** (1.340 Titel): Korrektur-Schutz bei 600 Titeln ausgewertet, 64 davon geschützt; Ausnahme bei ausgefallenem Buchwert bei 9 Titeln, 8 mit Anteil 100 %, Micron mit 58 % (Faktor 0,516). Zyklusmitte-Schutz bei 315 Titeln ausgewertet, 47 geschützt.

**Wechsel zwischen den Ständen:** 2 echte Wechsel. Kein Anteil änderte sich um 10 Pp. oder mehr.

| Titel | Lauf | Wechsel | Fair Value | Grundtext aus `_schutz_gruende` |
|---|---|---|---|---|
| NYSE:VMRK | 20.12. 03:46 → 14:35 | Finanzwert-Korrekturschutz entfällt | 40,75 → 40,77 | „Schutzregel Finanzwert-Korrekturen greift nicht mehr“ |
| NASDAQ:CRWD | 20.12. 14:35 → 22:31 | Zyklusmitte-Schutz entfällt | 256,42 → 256,73 | „Zyklusmitte-Schutz greift nicht mehr“ |

Micron blieb in allen 7 Ständen bei 58 %. Der Fair Value ging von 579,34 auf 576,42 zurück (−0,5 %).

**Ergebnis:** Keine der 7 Änderungslisten seit dem 19.12. trägt den Grund `schutzregel`. Das ist richtig: Beide Wechsel bewegen den Fair Value um weniger als 0,1 %, und die Liste nimmt einen Titel erst ab 10 % auf (`SCHWELLE_REL`). Der Grund wird nur für aufgenommene Einträge gesucht. An der Grenze liegt der geschützte Wert nahe am Vergleichswert, daher entsteht kein Sprung. Das ist das gewünschte Verhalten seit v2. Auf den echten Ständen erzeugt der Code die richtigen Texte. Fällt ein Wechsel mit einer großen Änderung aus anderem Grund zusammen, erscheint er als zusätzlicher Grund; das prüft `test_schutzregel_als_grund`.

**Grenze:** Ein Wechsel ohne große Änderung bleibt in der Liste unsichtbar. Er steht nur im Stand (`daten/aenderungen/stand.json`, Feld `schutz`). Keine Methodenänderung.

## 19.12.2026 · Finanzsparte: Segmentwerte GM, Caterpillar, PACCAR aus SEC-Jahresberichten (P17, ohne Methodenänderung)

**Quelle:** Workflow `sec-finanzsparten` (ValueApp#473) lädt die Jahresberichte mit `SEC_USER_AGENT` aus dem SEC-Archiv. Zwei Läufe ergaben dieselben Prüfsummen (45 Dokumente). Die Werte stehen in `src/lib/finanzsparte.ts`, Kopie aus valueapp-cf.

**Erfasst:** Stichtag 31.12.2025, Prüfung bis 19.12.2027.

| Konzern | Anteil Industriegeschäft am EBITDA / EBIT | Nettoschulden Industrie | Eigenkapital Finanzsparte |
|---|---|---|---|
| GM | 69,7 % / 79,6 % | −5,45 Mrd $ | 13,81 Mrd $ |
| Caterpillar | 92,3 % / 97,6 % | 1,66 Mrd $ | 4,84 Mrd $ |
| PACCAR | 76,1 % / 83,6 % | −9,25 Mrd $ | 5,62 Mrd $ |

- Die Nettoschulden sind aus den Segmentbilanzen abgeleitet; die Herleitung steht in `nettoschulden_abgeleitet`.
- GM: Das Eigenkapital von GM Financial (15,81 Mrd $) stammt aus dessen eigenem 10-K; davon sind 2,0 Mrd $ Vorzugsaktien Dritter abgezogen.

**Nicht erfasst, Grund jetzt in der App** (`segment_offen`): Honda, Stellantis, Porsche, Renault, Iveco, Yamaha, Volvo.
- Honda: Das Industrie-EBITDA im Geschäftsjahr bis 3/2026 beträgt 0,1 % des Konzerns.
- Stellantis: Das Kennzahlen-EBITDA ist negativ.

**Probelauf** (1.342 Titel, Eingaben 18.12., alter gegen neuen Build):
- Fair Value unverändert. Es gibt nur das bekannte Rauschen von ≤ 0,04 bei 7 Yen-Titeln, das auch zwischen zwei Läufen des alten Builds auftritt.
- Gültige Industrie-Bewertung (Kontext, `scoreContribution 0`): 5 → 7 Konzerne, neu sind CAT und PCAR.
- Bei allen 18 Konzernen ändert sich nur der Text von `fv_industrie`.

**Offen** (4 der 11 Konzerne mit Segmentwerten):
- GM und Deere: Der SEC-Abschluss (companyfacts) liefert kein EBITDA, `applySupplement` entfernt das Anbieter-EBITDA. Damit fehlt der Abgleich 0,5–2,0.
- Ford: Abgleich 5,54 × (bestand schon vorher).
- Nissan: Industrieanteil 1 %.

**Verzerrung:** Keine Wirkung auf Score oder Fair Value. Die Auswahl hängt davon ab, welcher Bericht abrufbar ist; das sind vor allem US-Firmen. Darum zeigt die App bei den übrigen Konzernen den Grund, nicht eine Schätzung.

### Nachprüfung 20.12.2026 (Lauf 03:43 UTC, precompute-3tage 50556330975)

**Industrie-Bewertung** (Kontext, `scoreContribution 0`):

| Konzern | Lauf | Probelauf 19.12. |
|---|---|---|
| CAT: EV/EBITDA Industrie | 241,08 $ | 241,08 $ |
| CAT: Ertragswert Industrie | 133,35 $ | 133,26 $ |
| PCAR: EV/EBITDA Industrie | 74,81 $ | 74,81 $ |
| PCAR: Ertragswert Industrie | 64,64 $ | 64,61 $ |

- Die Ertragswerte weichen um bis zu 0,09 $ ab; Ursache sind neue Eingaben.
- GM, Ford und Nissan sind offen, mit denselben Gründen wie im Probelauf.
- Die 7 Konzerne ohne Segmentwerte zeigen ihren `segment_offen`-Grund.

**Abweichung Deere:** Die Industrie-Bewertung ist gültig (EV/EBITDA 266,68 $, Ertragswert 217,87 $). Im Probelauf war sie offen. Gültig sind damit 8 statt 7 Konzerne.

- **Ursache sind neue Eingaben, nicht P17:**
  - Die ROIC-Zeile für das Geschäftsjahr bis 11/2026 passt jetzt zum SEC-Abschluss.
  - Nach der bestehenden Regel (`fundamental-supplement.ts`, gleiches Geschäftsjahr) bleiben deshalb Nettoschulden und EBITDA erhalten (`supplement_retained_fields`).
- **Belege:**
  - Alter und neuer Build rechnen auf den Eingaben dieses Laufs gleich: kein Fair Value weicht ab, auch bei Deere ist die Bewertung in beiden gültig.
  - Der Fair Value von Deere fiel schon im Lauf vom 19.12., 21:00 UTC, von 516,91 auf 332,21 $ (vor dem Merge von P17). Grund laut Änderungsliste: EV/EBITDA kommt neu in den Fair Value.

**Lehre für Probeläufe:** Der Scanner rechnet mit der Uhrzeit des Aufrufs. Ein Probelauf viele Stunden nach dem Export der Eingaben kann Frischegrenzen reißen.

*Nachtrag 21.12.2026 (P42): Die Uhrzeit war nicht die ganze Ursache. Die Nachrechnung dieses Abschnitts rief den Scanner direkt auf, ohne die Zinsdatei einzusetzen und mit nur einem Durchgang. Richtig ist `ts_bewertung.py probelauf` mit `--jetzt`; siehe den Abschnitt zu P42. Die Spalte „Lauf“ der Tabelle oben ist davon nicht berührt. Die Spalte „Probelauf 19.12.“ kann leicht verzerrt sein; der Vergleich alter gegen neuer Build bleibt gültig.*

- Beispiel: Mit den Eingaben vom 19.12., 03:12 UTC, gerechnet um 22:00 statt um 03:10, ergibt sich derselbe Unterschied zwischen altem und neuem Build. Die Absolutwerte weichen aber bei vielen Titeln ab.
- Für Absolutwerte deshalb mit der Exportzeit rechnen (`Date` auf den Exportzeitpunkt setzen). Der Vergleich alt gegen neu bleibt auch ohne das gültig.

**Folgethema:** GM bleibt offen, weil sein SEC-Abschluss ohne EBITDA keine ROIC-Zeile desselben Jahres hat, die das ausgleicht.

## ROIC-Quartals-EPS als Lückenfüller der Konsensbasis (roic_quartal_eps_v1, 20.12.2026, P41, Entscheidung des Nutzers „Nur Lücke füllen“)

**Anlass.** Die Gewinnbasis des Konsens wird an den letzten vier Quartalen geprüft (`konsens_quartalsbasis_v1`). Jedes Quartal braucht dafür ein bereinigtes EPS (Yahoo-Gewinnüberraschungen) und ein berichtetes EPS oder einen Quartalsgewinn (Yahoo-Quartals-GuV). Am 20.12. fehlte bei 130 von 1.756 Dateien genau ein berichtetes Quartal, meist das jüngste, weil die Yahoo-Quartals-GuV nachhinkt. Laut Probe vom 20.12. liefert ROIC im Tarif Individual Quartals-GuVs.

**Regel.**

| Schritt | Regel | Konstante |
|---|---|---|
| Wann | Im Fenster fehlen bei genau einem Quartal sowohl das Yahoo-EPS als auch der Yahoo-Gewinn. Bei zwei oder mehr Lücken bleibt die Kennzahl offen. | – |
| Pipeline | Block `quartal_roic` (`roic_quartal_v1`). Die ISIN der ROIC-Notierung muss gleich der des Universums sein. Nur Quartalszeilen in derselben Währung. Mit Quell-URL, sha256 und `inputIdentity`. | `LIMIT` 8, Abruf höchstens alle 7 Tage |
| Identität (App) | Notierung gleich; ISIN gültig und gleich der ISIN der ROIC-Notierung. | – |
| Herkunft, Frische | Quell-URL der ROIC-GuV und sha256 vorhanden, Block höchstens 45 Tage alt, nicht in der Zukunft. | `QUARTAL_MAX_AGE_DAYS` 45 |
| Währung | Block und Zeilen in der Währung der Yahoo-Quartale. | – |
| Stichtag | Genau eine ROIC-Zeile mit Stichtag ±7 Tage zum fehlenden Quartal. | `ROIC_QUARTAL_TAGE` 7 |
| Split | Kein Split seit Beginn des ältesten Quartals, kein offener Befund der Split-Prüfung. | – |
| Gegenprobe | Mindestens 2 übrige Quartale mit geliefertem Yahoo-EPS, ROIC trifft jedes davon auf ±5 %. Bezug ist der größere Wert aus \|EPS\| und \|Jahres-EPS\| ÷ 4. | `ROIC_QUARTAL_MIN_PROBEN` 2, `ROIC_QUARTAL_GEGENPROBE` 0,05 |
| Verwendung | Nur für die Prüfung der Gewinnbasis, nie für KGV oder Fair Value. Ein Yahoo-Wert wird nie ersetzt. | – |
| Kennzeichnung | `eps_forward_basis.eps_roic` mit Methode, Quartal, ROIC-Stichtag, Zahl der Gegenproben, `as_of`, Quell-URL und sha256; dazu ein Hinweistext unter „Berechnung und Datenqualität“. Offene Fälle nennen den Grund („ROIC-Ersatz für … nicht möglich: …“). | `scoreContribution: 0` |

**Begründung der Schwellen.** 5 % liegt über der Rundung von Quartals-EPS. Es ist enger als die 10 % der Ableitung aus dem Gewinn, weil hier ein fremder Wert eingesetzt wird und keine eigene Rechnung. Zwei Gegenproben verhindern, dass ein einzelner zufälliger Treffer reicht. Mit zwei Lücken blieben nur zwei Vergleiche bei halbem Fenster, deshalb bleibt die Kennzahl dann offen.

**Verzerrung.** ROIC liefert nur das berichtete EPS, das bereinigte bleibt bei Yahoo. Rechnet ROIC das EPS anders, etwa ohne Abzug von Hybridkupons, sähe die Basis gleicher aus, und mehr Prognosen würden gültig. Dagegen steht die Gegenprobe an den übrigen Quartalen desselben Titels. Im Probelauf deckt der Ersatz öfter eine dauerhaft bereinigte Gewinnbasis auf, als er eine Prognose freigibt (siehe unten). Firmen werden also eher strenger als günstiger gelesen.

**Probelauf 20.12.2026** (Eingaben aus precompute-3tage Lauf 50621426085, ROIC-Blöcke aus roic-quartal-probe Lauf 50648287971; App-Stand von main und des Branches zur selben Uhrzeit):

| Befund | Titel |
|---|---|
| Dateien mit genau einer Lücke | 130 |
| ROIC-Block erzeugt | 115 |
| kein Block: ISIN fehlt im Universum | 11 |
| kein Block: ISIN der ROIC-Notierung abweichend (u. a. HSBC-ADR, Brown-Forman B, Rockwool B) | 3 |
| kein Block: keine Quartalszeilen | 1 |
| ROIC-Quartal eingesetzt (alle 115 im Scanner) | 72 |
| ROIC-Ersatz abgelehnt: ROIC ohne EPS für das Quartal | 28 |
| ROIC-Ersatz abgelehnt: weniger als 2 Gegenproben | 8 |
| ROIC-Ersatz abgelehnt: Split im Zeitraum | 4 |
| ROIC-Ersatz abgelehnt: Gegenprobe über 5 % | 3 |

Von den 72 eingesetzten Quartalen ergeben 69 eine prüfbare Basis. Bei 3 bleibt sie aus anderen Gründen offen: die Ableitung eines weiteren Quartals scheitert (2), oder der Gewinn der vier Quartale ist ≤ 0 (1).

Wirkung auf Prognose und Bewertung (1.342 Scanner-Titel):

| Wirkung | Titel |
|---|---|
| Prognose neu gültig (`quartale_gleiche_basis`) | 1 (Kroger: Basis ×1,04, Forward-KGV 12,6, Value-Score 29,2 → 40,6, Gesamt 29 → 32; *korrigiert 21.12.2026, P42: zuerst stand hier 33,6 → 46,7 und 30 → 33 aus einer fehlerhaften Nachrechnung*) |
| Value-Score der Peers von Kroger (Forward-KGV im Peer-Vergleich) | 8 leicht verändert, höchstens 1,8 Punkte (u. a. Seven & i −1,0, Tesco −1,4, Jerónimo Martins −1,8), Gesamt bei 2 um −1; *im ersten Bericht übersehen* |
| weiter offen, Grund jetzt genauer: dauerhaft bereinigte Basis | 6 (ADSK ×1,40, CRM ×1,58, FLEX ×1,44, OKTA ×1,87, P ×3,18, WDAY ×2,16) |
| weiter offen, ROIC-Ersatz mit Grund abgelehnt | 8 (AKE, IFX, JBL, LEN ohne ROIC-EPS; 8630.T, NDA ohne 2 Gegenproben; BDX Split; J Gegenprobe) |
| gültige Prognose, neuer Hinweis „Bereinigte Gewinnbasis“ (nur Anzeige) | 8 (ABT ×2,01, COO, HRL, KEYS, MRVL, ORCL, TUI, VEEV) |
| Fair Value geändert | 0 |

Nachlauf 21.12.2026 (Universum 20.12. 22:28 und 21.12. 04:05): 115 Blöcke, dieselben 15 Ablehnungen, dieselben 9 gekennzeichneten Titel, Kroger wie im korrigierten Probelauf. Die Peers ändern sich bei 7 von 8 wie berechnet; bei ZAB.WA änderten neue Eingaben den Wert zusätzlich.

Trotzdem gilt die neue Kennung `bewertung_21_12_2026`. Der Fair Value liest die Prognose (`eps_forward`), daher kann der Ersatz ihn grundsätzlich ändern. Im Probelauf geschah das nicht.

**Grenzen.**
- Bei Halbjahresberichtern hilft ROIC nicht, weil es keine Quartals-EPS hat.
- Titel ohne ISIN im Universum bleiben offen.
- Das jüngste Quartal fehlt oft auch bei ROIC: 28 Fälle, davon 9 mit Stichtag 2026-11-30.
- Die Pipeline ruft nur ab, wenn eine Datei im Tageslauf bearbeitet wird. Bis alle 130 Dateien einen Block haben, können einige Tage vergehen.
- Die Ursache der ROIC-402 vom 11.12. ist ungeklärt (siehe `ROIC_API.md`).

## Nachrechnung für Probeläufe: nur über `ts_bewertung.py probelauf` (P42, 21.12.2026, eigener Fehler)

**Befund.** Am 20.12. habe ich für P41 den Scanner direkt mit den gespeicherten Eingaben (`bewertung_eingaben_v1`) aufgerufen. Das Ergebnis traf das veröffentlichte Universum vom selben Zeitpunkt nicht, auch mit dem unveränderten Code von main:

| Feld | Titel abweichend (von 1.342) | Median | P90 |
|---|---|---|---|
| Value-Score | 1.062 | 6,1 Punkte | 20,9 Punkte |
| Fair Value | 1.117 | 3,1 % | 11,0 % |

**Ursache (eigener Fehler, nicht die Pipeline).** Der direkte Aufruf ließ zwei Schritte des Laufs aus:
1. Die Eingabendatei speichert die Zinsdatei einmal und je Titel nur den Verweis `_rates: "zinsen"`. `eingaben_laden` setzt die Zinsen wieder ein. Ohne diesen Schritt fiel der risikofreie Zins still auf die US-Konstante zurück.
2. Der Lauf rechnet zweimal (`zwei_durchgaenge`), damit die Peers schon bewertet sind. Der direkte Aufruf rechnete einmal.

**Beleg.** Über `eingaben_laden` und `zwei_durchgaenge`, mit der Exportzeit, ergibt main bei 1.342 von 1.342 Titeln denselben Value-Score und Fair Value wie das Universum. Ausnahme sind 2 Titel mit 0,01 ¥ Rundung.

**Folgen für frühere Berichte:**
- **P41:** Der Probelauf nannte für Kroger Value 33,6 → 46,7 und Gesamt 30 → 33. Richtig ist 29,2 → 40,6 und 29 → 32, was dem Tageslauf genau entspricht. Übersehen war die Wirkung auf 8 Peers von Kroger (höchstens 1,8 Punkte Value). Der Abschnitt oben ist korrigiert.
- **P17:** Die Nachlaufprüfung vom 20.12. nutzte denselben direkten Aufruf. Die dort genannte „Lehre“ (nur die Uhrzeit) war unvollständig; Nachtrag im Abschnitt.
- **Frühere Probeläufe** (u. a. P40) liefen über `ts_bewertung.py probelauf` und sind nicht betroffen.

**Behoben:**
- `scanner-evaluate.ts` lehnt einen unaufgelösten Zinsverweis je Titel mit Grund ab („Zinsverweis nicht aufgelöst …“). Vorher rechnete er still mit der US-Konstante weiter.
- `ts_bewertung.py probelauf … --jetzt <ISO-Zeit>` rechnet mit einer festen Uhrzeit (`probe_zeit.mjs`, `probe_zeit_v1`). Für Absolutwerte gilt die Exportzeit (`generatedAt`); für alt gegen neu reicht eine gemeinsame Zeit. Ohne `--jetzt` rechnet der Scanner mit der echten Uhrzeit, eine leere oder ungültige Zeit bricht ab.
- Tests in `tests/test_ts_bewertung.py`: Zinsverweis wird abgelehnt, Uhrzeit wird gesetzt, ungültige Zeit bricht ab (30 Tests, im Workflow precompute-3tage).

**Regel für Probeläufe ab jetzt:** Nur `ts_bewertung.py probelauf` oder dessen Funktionen (`eingaben_laden`, `zwei_durchgaenge`). Ergänzte Daten wie die ROIC-Blöcke von P41 werden nach `eingaben_laden` in die Eingaben gesetzt, nie in die Rohdatei.

## Externe Sterne-Ratings: nicht verwendet (P25, 21.12.2026, Entscheidung des Nutzers „Nicht verfolgen“)

**Frage:** Sollen Ratings externer Anbieter in Fair Value, 12M-Ziel oder Score einfließen? Geprüft wurden Morningstar (Sterne), Zacks Rank, CFRA STARS, TipRanks Smart Score und theScreener.

**Befund** (14.12., am 21.12. erneut geprüft):
- **Keine Quelle mit Abrufrecht für die Pipeline.** Morningstar, Zacks, CFRA und theScreener gibt es nur per Unternehmensvertrag mit Preis auf Anfrage. TipRanks hat eine API mit offenem Preis und offenen Bedingungen.
- **Morningstar-Connector für Claude:** Es gibt ihn, aber nur interaktiv mit eigenem Konto, nicht in GitHub-Läufen. Speichern und Anzeigen in der App ist damit nicht abgedeckt.
- **Scraper** (z. B. Apify) verstoßen gegen Grundsatz 9.
- **Inhaltlich:**
  - Sterne sind kein Wert in Währung und können deshalb keinen Fair Value bilden.
  - Zacks, CFRA, TipRanks und theScreener beruhen überwiegend auf Analystenurteilen, Schätzungsrevisionen und Kurstrend. Diese fließen schon als Analystenziel, Votum, Kurszieltrend und Momentum ein; ein zusätzliches Rating würde sie doppelt zählen.

**Entscheidung:** Nicht verwendet. Eine Wiederaufnahme kommt nur in Frage, wenn eine lizenzierte Quelle mit Recht zum Abruf in der Pipeline und zur Anzeige in der App vorliegt. Auch dann nur als Kontext (`scoreContribution: 0`) mit Identitätsbindung (`inputIdentity`), Herkunft und Vorwärtstest, nie im Fair Value.

**Verzerrung:** Ratings, die auf Analystenurteilen beruhen, würden Titel mit vielen Analysten (große US-Werte) systematisch stärker gewichten. Kleinere europäische und japanische Werte hätten öfter kein Rating.

## Quartals-GuV: EBIT und verwässerte Aktienzahl je Quartal (P28, 21.12.2026, Entscheidung des Nutzers „Ist fest, Rest schätzen“)

Die eigene Jahresschätzung der App soll die schon berichteten Quartale des laufenden Geschäftsjahres als festes Ist nehmen. Geschätzt werden nur die restlichen Quartale. Dafür braucht sie je Quartal neben Umsatz und Gewinn auch EBIT und die Aktienzahl.

| Feld in `quartal_ist` | Yahoo-Zeile (Quartals-GuV) | Regel |
|---|---|---|
| `ebit` | Operating Income | Verlust bleibt; NaN wird zu offen |
| `weighted_shares` | Diluted Average Shares | ≤ 0 oder NaN wird zu offen |

- Die Methode bleibt `yahoo_quarterly_actuals_v1`. Die Felder kommen aus derselben Tabelle wie Umsatz und EPS, also ohne zusätzliche Anfrage. Ein leerer Wert wird wie bisher aus dem Vorstand desselben Quartals ergänzt und gekennzeichnet (`ergaenzt_aus_vorstand`).
- Stände ohne das Feld `ebit` fragt die Pipeline einmalig neu ab, wie am 15.12. beim Gewinn.
- Wirkung auf Fair Value, Scores und Risikoscore: keine. Die Felder liest bisher nur die eigene Schätzung (App, Folge-PR).

Bestand vor der Änderung (Ergänzungsdateien 21.12., 1.339 Universumstitel):

| Lage | Titel |
|---|---|
| 3 Quartale nach dem letzten Jahresabschluss, Umsatz und Gewinn vollständig | 642 |
| 2 Quartale, vollständig | 256 |
| 1 Quartal, vollständig | 58 |
| mit Lücke in einem dieser Quartale | 40 |
| kein Quartal nach dem Jahresabschluss | 82 |
| `quartal_ist` nicht nutzbar | 258 |
| ohne Jahresende | 3 |

Grenze: Wie viele Titel EBIT und Aktienzahl tatsächlich bekommen, messe ich nach dem ersten `fundamentals-daily`-Lauf. Lokal frage ich Yahoo nicht ab. Banken liefern oft kein Operating Income; sie bleiben in der eigenen Schätzung ohnehin offen.

**Nachmessung 22.12.2026** (Lauf `fundamentals-daily` 50992423937, jüngstes Quartal je Titel, 1.082 Titel mit Quartalen):

| Feld | vorhanden | davon frisch von Yahoo |
|---|---|---|
| Gewinn der Stammaktionäre | 1.065 (von 1.066 neu abgefragten) | nicht getrennt gemessen |
| EBIT | 929 (von 1.066); 131 der 137 Lücken sind Finanztitel | alle, das Feld ist neu |
| Umsatz | 1.061 | **0**, alles aus dem Bestand (`ergaenzt_aus_vorstand`) |
| verwässertes EPS | 817 | **0**, alles aus dem Bestand |
| verwässerte Aktienzahl | **0** | 0 |

Folgen: `weighted_shares` je Quartal bringt nichts. Neue Quartale kämen ohne Umsatz an. Bei 120 Titeln melden die Gewinnüberraschungen schon ein neueres Quartal als die Quartals-GuV (z. B. Micron zum 30.11.2026). Entscheidungen des Nutzers vom 22.12.2026:

- **Quelle:** ROIC ergänzt fehlende Werte, gekennzeichnet und an überlappenden Yahoo-Quartalen geprüft. Vorher misst `roic-quartal-probe` (Art `felder`), was ROIC liefert, siehe `ROIC_API.md`.
- **Nächstes Geschäftsjahr:** eigener Wachstumsregler, Startwert aus dem Umsatzkonsens.
- **Startmarge der Restquartale:** letzte vier Quartale; fehlt eines, gekennzeichnet die Marge des letzten Jahresabschlusses.

## EPS aus dem Geschäftsbericht (eps_geschaeftsbericht_v1, 21.12.2026, Fall OHB, Entscheidung des Nutzers „Aus dem Geschäftsbericht“)

Anlass: Für OHB (XETR:OHB, DE0005936124) liefert Yahoo weder ein verwässertes EPS noch eine Aktienzahl. ROIC ist nicht freigegeben. Ohne EPS fehlten KGV, KGV-Historie und die EPS-Zeile je Geschäftsjahr.

Ursachen, getrennt:

| Ursache | Art | Behandlung |
|---|---|---|
| Yahoo ohne `Diluted EPS` und `Diluted Average Shares` | Quelle | kuratierter Eintrag aus dem Geschäftsbericht (diese Regel) |
| ROIC ohne Freigabe | Quelle | bleibt so. OHB fehlte im Messlauf vom 03.12.2026, weil es kein berichtetes EPS als Vergleich gab. |
| Grundtext „Abweichung zum berichteten EPS im Messjahr“ für OHB | **eigener Fehler** (ungenauer Text) | behoben: Ist der Titel nicht in der Messdatei, lautet der Text jetzt „nicht gemessen“. 23 Dateien trugen den Text: 22 sind richtig eingeordnet (gemessen, abweichend), 1 war falsch eingeordnet (OHB). |

Regel (`fundamental_export/eps_bericht.py`, Liste `eps_bericht.json`, je Geschäftsjahr ein Eintrag):

| Prüfung | Wirkung bei Verstoß |
|---|---|
| Eintrag hat Notierung, ISIN, Währung, Stichtag, https-Quelle, SHA-256 der PDF (64 Zeichen), PDF-Seite, Beleg und eine nicht abgelaufene Prüfung (`reviewed_on` ≤ heute ≤ `review_expires`) | Eintrag gilt nicht; Hinweis in `issues` |
| Der Anbieter hat kein EPS für dieses Jahr | Anbieterwert bleibt (Vorrang) |
| Gleiche Notierung und ISIN wie die Universumszeile | verworfen, „ISIN abweichend oder unbekannt“ |
| Gleiche Abschlusswährung, Stichtag ±15 Tage | verworfen mit Grund, bzw. still bei anderem Jahr |
| Aktionärsanteil am Jahresergebnis laut Bericht ≤ 2 % vom Jahresgewinn der Datei | verworfen, „Jahresgewinn abweichend“ |
| Kein Aktiensplit nach dem Stichtag | nicht eingesetzt, Hinweis |
| Aktienzahl nur, wenn verwässertes = unverwässertes EPS und die Datei keine eigene hat | Aktienzahl bleibt offen |

Gefüllt werden `annual.fields.eps_trailing` (mit `field_sources.eps_trailing`) und `per_share.jahre[].fields.eps_diluted` (mit `feld_quellen.eps_diluted`), beide mit Quelle, Prüfsumme, Fundstelle und Prüfdatum. Die Regel läuft im Abruf nach Split-Basis und Archiv sowie in `schulden_nachtragen` auch ohne neuen Abruf.

Die App prüft beim Lesen erneut (`epsBerichtGueltig` in `fundamental-supplement.ts`): Methode, https, SHA-256, Fundstelle, Stichtag gleich dem Abschluss, Prüfung gültig. Ist eine Prüfung ungültig, bleiben das EPS und die Aktienzahl derselben Quelle offen, mit Grund im Status. Die Quelle erscheint unter „Berechnung und Datenqualität“, die Jahreswerte in der Tabelle je Aktie kursiv mit Fundstelle.

OHB-Einträge (verwässert, den Aktionären der OHB SE zuzurechnen; Aktionärsanteil gleich `net_income` laut Yahoo in allen vier Jahren):

| GJ | EPS € | Aktionärsanteil T€ | Ø Aktien | PDF-Seite |
|---|---|---|---|---|
| 2022 | 1,86 (fortgeführt 1,97) | 32.242 | 17.360.907 | 44 |
| 2023 | 4,10 | 71.287 | 17.401.465 | 44 |
| 2024 | −0,01 | −196 | 19.152.480 | 40 |
| 2025 | 2,61 | 49.950 | 19.152.920 | 42 |

Probelauf auf der OHB-Datei: EPS 2,61 €, Aktienzahl 19.152.920. Die EPS-Zeile je Jahr ist 2022–2025 gefüllt. KGV 2022 17,3, 2023 10,3, 2024 offen (Verlust), 2025 44,6 jeweils zum Jahresschlusskurs.

Verzerrung: Die Regel füllt nur Lücken und schreibt die Zahl des Unternehmens selbst ab; sie bevorzugt keine Firma durch eine Schätzung. 2022 steht das Gesamt-EPS mit dem nicht fortgeführten Bereich (1,86), nicht das höhere fortgeführte (1,97), wie bei Yahoo üblich. Grenze: Die Liste wird von Hand gepflegt. Für das Geschäftsjahr 2026 braucht OHB einen neuen Eintrag. Bis dahin bleibt das EPS nach dem nächsten Jahresabschluss offen, weil der Stichtag nicht passt.

## Einheitenfehler der Jahres-Aktienzahl (aktien_einheit_v1, P46, 22.12.2026)

**Befund:** Bei 2 von 1.662 Abschlüssen liegt die verwässerte Aktienzahl um eine Zehnerpotenz daneben.

| Titel | geliefert | gilt | heute | Gewinn ÷ EPS |
|---|---|---|---|---|
| NYSE:MCD | 716,4 (SEC, Millionen statt Stück) | 716.400.000 | 705.784.744 | 716.569.038 |
| EURONEXT:SYENS | 1.028.643.990 (Yahoo, ×10) | 102.864.399 | 101.966.526 | 103.333.333 |

Bei Syensqo war das ein **eigener Fehler**: `eps_plausibel_v1` hat das richtige EPS von −0,60 € verworfen, weil der Maßstab (Gewinn ÷ Aktienzahl) falsch war.

**Regel** (`fundamental_export/aktien_einheit.py`, läuft vor der EPS-Prüfung): Berichtigt wird nur, wenn zwei Belege dieselbe Zehnerpotenz (10^±1 bis 10^±6) nennen.
1. Heutige Aktienzahl, ±15 % (wie `DECADE_TOLERANCE` beim Börsenwert).
2. Jahresgewinn ÷ EPS desselben Abschlusses, ±5 %. Ein EPS, das `eps_plausibel_v1` für denselben Abschluss verworfen hat, zählt als Beleg und wird danach neu geprüft.

Der gelieferte Wert, die Zehnerpotenz und beide Belege stehen in `annual.aktien_einheit`, der Hinweis in `issues`.

**Warum zwei Belege:** Bei ADRs mit Verhältnis 1:10 oder 1:100 weicht die heutige Zahl ebenfalls um eine Zehnerpotenz ab, ohne Fehler (OTC:PCCYF). Dort passt das EPS zur gemeldeten Zahl, deshalb bleibt sie. Mehrere Aktiengattungen lösen die Regel nicht aus.

**Wirkung (Probelauf 22.12.2026):** 1.727 Dateien, geändert nur diese 2. Fair Value unverändert (MCD 218,87, SYENS 56,93). Bei SYENS ist das EPS mit −0,60 € wieder sichtbar; ein KGV gibt es wegen des Verlusts nicht. Bei MCD wechselt die EPS-Prüfung von „bestätigt durch SEC“ auf „plausibel“.

**Verzerrung und Grenzen:** Die Regel ändert nur die Einheit, nicht den Gewinn. Fehlt das EPS oder die heutige Aktienzahl, bleibt der gelieferte Wert stehen.

### Honeywell geklärt

Das Verhältnis 318 zu 643 Mio. Aktien war am 15.11.2026 ohne Erklärung. Ursache: Am 29.06.2026 hat Honeywell die Luftfahrtsparte (HONA) abgespalten und zugleich 2:1 zusammengelegt, rund 634 → 317 Mio. Aktien ([Honeywell](https://honeywell.gcs-web.com/reverse-stock-split)). Yahoo führt beides als einen Faktor 0,9535.
- Die Aktienzahl im Abschluss 2025 ist also richtig, beschreibt aber die Firma vor der Abspaltung. EPS und Fair Value bleiben richtig offen, bis der Abschluss 2026 vorliegt.
- Eine Umrechnung mit 2:1 wäre falsch: Umsatz und Gewinn 2025 enthalten die Luftfahrt noch.
- Die eigene Schätzung der App rechnete dort noch mit dem alten Abschluss. Sie bleibt jetzt ebenfalls offen (Repo `valueapp-cf`, `EIGENE-SCHAETZUNG.md`).

## Vertauschte Geschäftsjahre in Japan (jahrestausch_edinet_v1, P47, 22.12.2026)

**Befund:** Bei Mitsubishi Heavy (7011), JPX (8697) und Sompo (8630) führen Yahoo und ROIC die Erfolgsrechnung bis März 2026 unter März 2025 und umgekehrt. Geprüft wurden 416 Jahrespaare japanischer Titel gegen EDINET, dazu Sompo einzeln (Wechsel des Rechnungslegungsstandards). Bilanz und Cashflow stehen im richtigen Jahr.

**Eigener Fehler:** Der richtige Gewinn und das richtige EPS lagen seit 06.12. vor, der Abschluss wurde aber seit dem Yahoo-Ausfall nicht mehr angewandt. Die Bestätigung (`yahoo_abschluss_bestaetigt_v1`) lehnte jeden Abschluss mit EDINET-Gewinn ab. Das Universum rechnete deshalb mit dem vertauschten ROIC-Jahr. Umsatz und EBIT des Abschlusses waren schon vorher die des falschen Jahres.

**Beleg** (`fundamental_export/jahrestausch.py`), alle Bedingungen nötig:

| Prüfung | Grenze |
|---|---|
| TSE, JPY, gleiche ISIN, EDINET-Bericht zum Stichtag | exakt |
| Gewinn der ROIC-Zeile des Vorjahres = EDINET-Gewinn des Abschlussjahres | 0,1 % |
| EPS derselben Zeile = EDINET-EPS | 2 % (ROIC rechnet mit eigener Aktienzahl, JPX 1,0 %) |
| Gewinn der ROIC-Zeile des Abschlussjahres weicht vom EDINET-Gewinn ab | mehr als 2 % |
| Vorjahresgewinn laut EDINET = ROIC-Zeile des Abschlussjahres, falls derselbe Standard | 0,1 % |
| Umsatz des Abschlusses stammt aus einer der beiden Zeilen | 0,5 % |

**Folge:**
- Umsatz, Rohertrag, EBIT und Zinsaufwand kommen aus der belegten Zeile. EBITDA bleibt offen, weil es Werte beider Jahre mischt.
- Die Reihe je Aktie ist für beide Jahre berichtigt.
- Das Schlussquartal beider Jahre bleibt offen. Der Anbieter leitet es offenbar aus dem falschen Jahr ab (Sompo: −275 Mrd. ¥ Gewinn bis März 2026).
- Die App rechnet den Beleg beim Lesen neu und tauscht die ROIC-Jahreszeilen (`src/lib/jahrestausch.ts`). Gilt der Abschluss nicht, bleiben EPS und KGV offen statt falsch.
- Die Bestätigung vergleicht bei EDINET-Gewinn den ersetzten Anbieterwert mit dem heutigen.
- Hat ROIC die Jahre berichtigt, greift die Regel nicht mehr.

**Wirkung (Probelauf 22.12.2026, ganzes Universum):** 3 Dateien, 3 Fair Values, kein anderer Titel.

| Titel | EPS vorher | EPS | Umsatzwachstum vorher | Umsatzwachstum | Fair Value vorher | Fair Value |
|---|---:|---:|---:|---:|---:|---:|
| 7011 | 73,04 | 98,84 | −12,3 % | +14,1 % | 2.935,64 | 3.203,17 |
| 8697 | 5,54 | 76,81 | −17,5 % | +21,2 % | 1.702,95 | 1.537,89 |
| 8630 | 250,90 | 701,03 | −10,5 % | +11,7 % | 4.589,54 | 8.660,26 |

**Grenzen:** Der Umsatz ist nicht selbst aus EDINET belegt, nur über Gewinn und EPS derselben Zeile. Titel ohne EDINET-Bericht und andere Länder sind nicht geprüft. Die eigene Schätzung rechnet bei den drei Titeln ohne das offene Quartal mit dem ganzen Jahr.
**Verzerrung:** Die Regel wirkt in beide Richtungen. Hier steigt der Gewinn bei allen drei Titeln, im umgekehrten Fall fiele er.

## Buchwert je Aktie, ROIC-Beträge und Aktienbasis (buchwert_gattungen_v1, P57, 23.12.2026, Entscheidung des Nutzers „alle drei umsetzen“)

**Eigene Fehler:** Drei Fehler lagen in unserer Übernahme des Jahresabschlusses, nicht in den Quellen.

| Fehler | Titel | Korrektur |
|---|---:|---|
| Buchwert je Aktie = Eigenkapital der ganzen Firma ÷ Aktien nur der notierten Gattung | 67, davon 17 mit anderem Fair Value | Aktien aller Gattungen, wenn ROIC es bestätigt |
| Freier Cashflow (ROIC, gleiches Jahr) fiel bei Währungsumrechnung weg | 5 (GSK, UL, VOD, WPP, EXPN.L) | Umrechnung zum selben EZB-Kurs wie der Abschluss |
| Aktienbasis fehlte, wenn Yahoo keinen neuen Abschluss liefert | 74 | im Export nachgetragen (`basis_nachtragen`) |

**Regel Buchwert je Aktie** (`fundamental-supplement.ts`). Die Aktienzahl aller Gattungen (Yahoo `implied_shares_out`) gilt nur, wenn alles zutrifft, sonst bleibt die notierte Zahl:

| Bedingung | Grenze |
|---|---|
| Gesamtzahl über der notierten Zahl | mehr als 5 %; darunter bleibt der Unterschied unkorrigiert |
| ROIC-Buchwert je Aktie desselben Geschäftsjahres vorhanden, Währung bekannt | Stichtage höchstens 35 Tage auseinander |
| Buchwert mit allen Gattungen nahe am ROIC-Wert | höchstens 15 % (wie `SHARE_CLASS_TOLERANCE`) und näher als mit der notierten Gattung |

Der zweite Beleg ist nötig, weil bei Up-C-Firmen (TKO, Carvana) das ausgewiesene Eigenkapital nur der notierten Klasse gehört. Kennzeichnung: `buchwert_basis` in der Scannerzeile und ein Hinweis im Datenstand der App. Die Grenzen sind gesetzt, nicht kalibriert.

| Titel | Buchwert je Aktie vorher | jetzt |
|---|---:|---:|
| GOOGL | 70,53 | 33,78 |
| HEN3.DE | 135,33 | 50,62 |
| VOW3.DE | 913,06 | 375,58 |
| BRK-B | 511,05 | 337,69 |

**Regel ROIC-Beträge:** Freier Cashflow, Kasse, Schulden, EBITDA und EBIT aus der ROIC-Zeile bleiben auch bei Umrechnung, wenn Geschäftsjahr und Berichtswährung gleich sind. Bei anderer oder unbekannter ROIC-Währung bleiben sie offen.

**Wirkung (Probelauf 23.12.2026, 1.342 Titel, gleiche Eingaben):** 92 Fair Values ändern sich, 15 davon um mehr als 10 %, dazu 10 Urteile. Bei den 74 Titeln mit neuer Aktienbasis liegt die mittlere Änderung (Median, 71 Titel) bei −0,5 %.

| Schritt | Fair Values | über 10 % | Urteile |
|---|---:|---:|---:|
| Buchwert und ROIC-Beträge | 20 | 4 | 2 |
| Aktienbasis | 72 | 11 | 8 |

| Titel | Fair Value vorher | jetzt | Urteil |
|---|---:|---:|---|
| GSK | 60,36 | 61,42 | beobachten → kauf (freier Cashflow wieder da, Bewertung nicht mehr offen) |
| EDV.L | 47,95 | 45,48 | kauf → beobachten |
| SHELL.AS | 49,93 | 44,22 | beobachten → meiden |
| YAR.OL | 407,96 | 343,75 | beobachten → meiden |
| MOWI.OL | 222,50 | 212,57 | beobachten → meiden |
| SBMO.AS | 38,86 | 36,70 | beobachten → meiden |
| IAG.L | 4,57 | 4,32 | beobachten → meiden |
| TOM.OL | 86,03 | 78,29 | beobachten → meiden |
| ORA.PA | 20,20 | 20,20 | beobachten → meiden (nur über die Vergleichsgruppe beim freien Cashflow) |
| ZEG.L | 22,50 | offen | meiden → Daten prüfen (Aktienzahl passt nicht zum Abschluss) |

**Prosus (88,80 → 56,06 €):** Im Yahoo-Abschluss fehlt das verwässerte EPS. Für ROIC gibt es keine Freigabe, weil kein Vergleichswert vorliegt. Nach der Regel „nur belegtes EPS“ bleibt es offen, damit fällt die Methode mit dem erwarteten KGV weg. Auch GALD.SW und PAF.L verlieren so ihr EPS, ihr Fair Value ändert sich um höchstens 1,3 %.

**Grenzen:**
- Yahoo und ROIC grenzen EBITDA teils anders ab. Prosus hat bei Yahoo das 37-fache EBITDA von ROIC (EV/EBITDA 6,7 statt 244), dadurch steigt dort die Bewertungsnote von 30 auf 57. Das ist nicht behoben und steht als P58 auf der offenen Liste (27 Titel).
- Bei 3 der 74 Titel wird der Abschluss weiter nicht angewandt: BGEO.L und TBCG.L (kein EZB-Kurs für den Lari) und GMAB.CO (Abschluss nicht bestätigt).
- Die Aktienbasis wirkt erst nach dem nächsten Abruf je Titel in `fundamentals-daily`.

**Verzerrung:** Der alte Buchwert ließ Firmen mit mehreren Gattungen zu billig aussehen (KBV zu niedrig). Die Korrektur senkt ihn bei allen 67 Titeln. Ohne ROIC-Beleg bleibt der alte Wert stehen; solche Titel können weiter zu günstig wirken.

## EBITDA einheitlich von ROIC (ebitda_roic_v1, P58, 23.12.2026, Entscheidung des Nutzers „ROIC für alle“)

**Befund:** Zwei Definitionen von EBITDA waren gemischt.

| Quelle | Rechnung | Nachgerechnet | Titel bisher |
|---|---|---:|---:|
| Yahoo-Abschluss | Vorsteuergewinn + Zinsaufwand + Abschreibungen, also mit Beteiligungs- und Einmalerträgen | 680 von 714 | 723 |
| ROIC | operatives Ergebnis + Abschreibungen, teils weitere Posten | 662 von 1.129 | 498 |

Vergleichsfirmen mischten dadurch beide Definitionen. Bei zyklischen Firmen stand die Yahoo-Marge von heute gegen eine Margenreihe von ROIC. Prosus hatte 12,9 Mrd. USD EBITDA bei Yahoo und 0,35 Mrd. USD bei ROIC.

**Regel** (`ebitdaAusRoic` in `fundamental-supplement.ts`): Das EBITDA des Abschlusses wird durch das der ROIC-Zeile ersetzt, wenn alles zutrifft:
- gleiches Geschäftsjahr (Stichtage höchstens 35 Tage auseinander),
- bekannte Währung, dieselbe Umrechnung wie beim Abschluss,
- ROIC-EBITDA nicht kleiner als das operative Ergebnis des Abschlusses (Toleranz 0,1 %). Sonst ist der Wert nicht plausibel, zum Beispiel Moncler mit 338 bei 913 Mio. EUR EBIT.

Sonst bleibt der Wert des Abschlusses. EBITDA-Marge, Schuldenquote und EV/EBITDA folgen dem neuen Wert; das operative Ergebnis bleibt unverändert. Kennzeichnung: `ebitda_basis` in der Scannerzeile, ab 20 % Abstand ein Satz in der App.

**Gemessene Varianten (Probelauf 23.12.2026, 1.342 Titel, Stand nach P57):**

| Variante | Fair Values | über 10 % | Urteile |
|---|---:|---:|---:|
| **A: ROIC für alle (gewählt)** | 641 | 36 | 18 |
| B: ROIC nur ab 20 % Abstand | 156 | 18 | 9 |
| C: operatives Ergebnis + Abschreibungen selbst gerechnet | 875 | 78 | 23 |

B lässt die Mischung bestehen. C passt nicht zur Margenreihe von ROIC. Bei A greift die Regel bei 684 Titeln, davon 91 mit mindestens 20 % Abstand. 253 Fair Values sinken, 387 steigen, einer wird offen; die mittlere Änderung (Median) beträgt 0,07 %.

| Urteil | Titel |
|---|---|
| → kauf | 7269.T, EDV.L |
| kauf → beobachten | GSK |
| meiden → beobachten | 1963.T, 6762.T, 7741.T, BP, CAST.ST, SBMO.AS, SHELL.AS |
| beobachten → meiden | 5233.T, 9984.T, ENI.MI, FR.PA, OMV.VI, TEG.DE, VNA.DE |
| meiden → Daten prüfen | PRX.AS (nur noch DCF und Analystenziel, Fair Value offen) |

**Grenzen:**
- Bei 41 % der Titel lässt sich die ROIC-Rechnung nicht auf 2 % nachbilden. ROIC zieht dort weitere Posten ein, zum Beispiel Wertminderungen.
- Titel mit unplausiblem oder fehlendem ROIC-Wert behalten das Yahoo-EBITDA.
- Fällt EV/EBITDA weg, weil das operative EBITDA negativ oder sehr klein ist, bleibt mitunter nur das Analystenziel: Nebius 47,31 → 218,27, SoftBank 4.598 → 6.691. Beide stehen auf „meiden“. Das betrifft schon vorher 41 Titel und wird als P59 behandelt.

**Verzerrung:** Yahoo ließ Firmen mit hohen Beteiligungserträgen zu günstig aussehen. Mit ROIC ist es umgekehrt: Der Unternehmenswert enthält die Beteiligungen, das EBITDA nicht mehr. Holdings wie Prosus oder Mitsubishi wirken bei EV/EBITDA deshalb eher zu teuer.

## Fair Value offen ohne eigene Methode (fv_nur_analyst_v1, P59, 23.12.2026, Entscheidung des Nutzers)

**Befund (1.342 Titel, Stand nach P58):** Bei 43 Titeln zählt im Fair Value keine eigene Methode, nur das Analystenziel.

| Ursache | Titel |
|---|---:|
| keine eigene Methode liefert einen Wert (meist Verlust) | 21 |
| eigene Werte zu weit vom Kurs oder voneinander entfernt, Gewicht 0 | 22 |

Bei 31 der 43 Titel war der Fair Value genau das Analystenziel, zum Beispiel Nebius mit 218,27 USD (+135 %). Bei 12 lag er darunter: Dort begrenzt eine Schutzregel (Zyklusmitte oder Korrektur-Schutz) den Wert auf das Ergebnis der Vergleichsrechnung (4004.T, AAL, ALLFG.AS, BA, BE, CRL, DHER.DE, ECHO, LITE, MCHP, TTWO, WYNN).

**Regel** (`fairValue` in `valuation.ts`): Zählt keine eigene Methode, bleiben Fair Value, Einstieg, 12M-Ziel und Quantum offen. Das Urteil lautet „Daten prüfen“ und nennt die Ursache. Das Analystenziel bleibt als Einzelwert sichtbar. Dieselbe Regel galt schon bei verkauften Sparten (P50).

**Reihenfolge:** Die Vergleichsläufe der Schutzregeln (Rückgang, Zyklusmitte, Korrektur) und die Szenarien Bär und Bulle rechnen ohne die Regel; sie gilt nur für das Endergebnis. Sonst blieben vier Titel zu Unrecht offen, bei denen im gewählten Lauf EV/EBITDA zählt (GIS, KER.PA, 6723.T, UHR.SW).

**Varianten:**

| Variante | Titel ohne Fair Value | Bewertung |
|---|---:|---|
| **A: offen ohne eigene Methode (gewählt)** | 43 | gleiche Regel wie P50 |
| B: nur „kauf“ sperren | 0 | ein Titel betroffen (ZEAL.CO), der fremde Wert bliebe stehen |
| C: offen, wenn eigene Methoden unter einem Drittel tragen | rund 55 | Grenze gesetzt, nicht gemessen |

**Wirkung (Probelauf):** 43 Fair Values offen, bei keinem anderen Titel ändert sich ein Feld. Urteile: 37 „meiden“, 5 „beobachten“ und 1 „kauf“ (ZEAL.CO) werden „Daten prüfen“. Das Firmenprofil ändert sich nicht. Insgesamt sind 60 Fair Values offen (vorher 17).

**Grenzen:**
- Bei den 37 Titeln entfällt die Warnung „meiden“. „Daten prüfen“ ist kein besseres Urteil, sondern keines.
- Bei 8 Titeln entfallen Value-Trap-Hinweise, die sich auf den Fair Value stützen („günstig, aber fallender Kurs“).
- Der Übergang ist hart: Bekommt eine eigene Methode nur ein kleines Gewicht, erscheint der Fair Value wieder, obwohl das Analystenziel überwiegt (rund 12 Titel, Variante C).

**Verzerrung:** Vorher sahen Firmen mit Verlusten und optimistischen Analysten zu gut aus. Jetzt fehlen gerade diese Firmen häufiger in Auswertungen, die einen Fair Value brauchen.

## Ausreißer begrenzen statt ausblenden (P63, 23.12.2026, vom Nutzer verworfen)

**Befund:** Weit abweichende Methoden verlieren ihr Gewicht. Steigt ihr Wert, zählen sie wieder und ziehen den Fair Value nach unten. Test mit 10 % mehr Gewinn: Bei 98 von 1.282 Titeln fällt der Fair Value um mehr als 1 %, obwohl keine Methode fällt.

**Geprüft:** volles Gewicht mit begrenztem Wert, nie höher als bisher. Das hätte 219 Fair Values um mehr als 10 % gesenkt und bei Micron den bewusst ausgeblendeten Buchwert zurückgeholt (604,27 → 490,59). Ein Beleg für bessere Treffer fehlt. **Die Regel wurde nicht eingeführt, der Befund bleibt eine bekannte Grenze.**

## Letzte vier Quartale statt Jahresabschluss (vier_quartale_v1, P60, 24.12.2026, Entscheidung des Nutzers, Variante D)

**Befund (23.12.2026):** Bei 912 Titeln war der Abschluss 273 bis 363 Tage alt. Der Gewinn der letzten vier Quartale wich bei 587 von 884 Titeln um mehr als 10 % ab, bei 322 um mehr als 25 %.

**Regel** (`vier-quartale.ts`, Auswahl in `evaluation.ts`):

| Punkt | Inhalt |
|---|---|
| Umgestellt | Umsatz, EBIT, EBITDA, Gewinn, EPS, operative und Nettomarge, ROE, Nettoschulden/EBITDA. Nur gemeinsam. |
| Bleibt beim Abschluss | Bilanz, Abschreibungen, freier Cashflow, Wachstum, Mehrjahresreihen |
| Abgleich | Vorjahresquartale gegen Abschluss: Umsatz ±3 %, EBIT und Gewinn ±5 % (`VQ_ABGLEICH`) |
| Aktienzahl | Stand des letzten Quartals, belegt durch Abschluss oder aktuelle Aktienzahl (±10 %) |
| Einmaleffekte | Gewinnänderung über 25 % muss vom EBIT getragen sein; kein Quartal mit negativer EBIT-Marge oder mehr als dem Doppelten des Medians |
| Zykliker | bleiben beim Jahresabschluss |
| Gegenlauf | Läuft der Fair Value ab 1 % gegen alle eigenen Methoden, bleibt der Jahresabschluss. Das gilt in beide Richtungen und auch, wenn ein Fair Value erst durch fallende Methoden entstünde. |

Jede Zeile trägt `fv_basis` mit Grundlage, Stichtagen, Veränderungen und Grund. Die App rechnet die Quartale selbst nach. Welche Grundlage gilt, übernimmt sie vom gültigen Scannerstand, damit Eingaben, Szenarien und Fair Value zusammenpassen.

**Der Gegenlauf-Schutz** fängt die Grenze aus P63 ab. Er greift bei 23 Titeln, darunter Arista (228,39 statt 159,59) und Corning (91,81 statt 69,51). ZEAL.CO wäre ohne ihn von „Daten prüfen“ auf „kauf“ gesprungen, obwohl der Gewinn um 52 % fiel.

**Wirkung (Probelauf, Eingaben vom 23.12., gegen den Stand ohne die Änderung):**

| Messgröße | Ergebnis |
|---|---:|
| umgestellte Titel | 296 von 1.342 |
| Fair Value ändert sich um mehr als 5 % / 10 % / 25 % | 162 / 86 / 10 |
| davon über 10 % höher / tiefer | 75 / 11 |
| „meiden“ → „beobachten“ / umgekehrt | 15 / 6 |
| „kauf“ | 46 → 48 (neu 4503.T und 5803.T) |
| Streuung der eigenen Methoden (Median der umgestellten) | 1,79 → 1,67; enger 180, weiter 84 |
| Verlässlichkeit besser / schlechter | 32 / 19 |
| neu offen | 1 (SJM, über geänderte Vergleichsfirmen) |

Größte Änderungen: Dell 216,04 → 419,41 (Gewinn +161 %), 5803.T +53 %, Nvidia 124,63 → 181,99; Verbund −29 %, 9602.T −19 %, Merck KGaA −17 %. Micron bleibt bei 604,27. Bei 72 nicht umgestellten Titeln ändert sich der Fair Value um mehr als 1 %, weil sich Vergleichsfirmen ändern; am stärksten ARM mit −14 %.

**Beleg:** Bei 136 Titeln ohne Zykliker, die den Schutz vor Einmaleffekten bestanden und deren Gewinn sich um mehr als 10 % änderte, lagen die vier Quartale in 66 % der Fälle näher am nächsten Quartalsgewinn als das Geschäftsjahr. Ob der Fair Value dadurch Kurse besser trifft, ist nicht belegt.

**Nicht umgestellt (häufigste Gründe):** keine Quartalszahlen 237; Wert im neuen Quartal fehlt 128; Wert im Vorjahresquartal fehlt 122; Gewinn nicht vom EBIT getragen 103; EBIT passt nicht zum Abschluss 102; Zykliker 83; noch kein neues Quartal 65.

**Grenzen:**
- EBITDA nutzt die Abschreibungen des Abschlusses und ist bei stark wachsenden Investitionen etwas zu niedrig.
- Zwischen umgestellten und nicht umgestellten Firmen sind die Zeiträume verschieden, auch in den Peer-Vergleichen.
- Bei 4507.T und EDP fällt der Fair Value um 16 %, obwohl der Gewinn steigt: Dort fällt mindestens eine eigene Methode. Bei Walmart (+15 %) und Norfolk Southern (+5 %) ist es umgekehrt.

**Verzerrung:** In einer Phase steigender Gewinne hebt die Umstellung mehr Fair Values an, als sie senkt. Der Gegenlauf-Schutz wirkt heute überwiegend nach oben: Bei 20 der 23 Titel bleibt der höhere Wert stehen. Umgestellt sind 32 % der japanischen, 27 % der US- und 13 % der europäischen Titel; viele europäische berichten nur halbjährlich.

## Ein Kurs je Scannerzeile (kurszeit_zeile_v1, P64, 24.12.2026, Fehlerkorrektur)

**Befund (Hinweis des Nutzers, Arista):** Startseite „beobachten“, Einzelanalyse „meiden“, beide mit Fair Value 228,39 USD.

**Ursachen:**
1. **Fehler im eigenen Code.** Der Scannerlauf holt den Kurs frisch, `applySupplement` ersetzte ihn aber durch den Kurs der Ergänzungsdatei. Der Schutz „älterer Kurs ersetzt nie einen neueren“ prüfte nur den ROIC-Quote-Block der App; den hat der Scanner nicht. In der Zeile stand dann der neue Kurs (231,83 USD), Potenzial und Urteil gehörten zum Vortageskurs (226,30 USD).
2. **Anzeige.** Die Startseite zeigt den Stand vom Tag der Änderung. Spätere Läufe waren dort nicht zu sehen.

**Regel:** Ohne ROIC-Quote zählt die Kurszeit der Zeile (`price_time`). Fehlt sie, ist sie ungültig oder liegt sie in der Zukunft, gilt das bisherige Verhalten.

**Wirkung (Eingaben des Laufs vom 23.12., 23:36 UTC, Regeln einschließlich P60, 1.342 Titel):**

| Messgröße | vorher | nachher |
|---|---:|---:|
| Potenzial passt nicht zum Kurs der Zeile (über 0,2 Punkte) | 749 | 17 |
| davon über 1 Punkt | 136 | 10 |

Fair Value ändert sich um mehr als 1 % bei 39 Titeln, um mehr als 5 % bei 3 (EXR −6,9 %, JBHT +6,5 %, GLW +5,5 %), weil Plausibilitätsgrenzen am Kurs hängen. Das Urteil wechselt bei 11 Titeln; ADI und NEM.DE fallen von „kauf“ auf „beobachten“. Von den 17 übrigen Titeln zeigen die mit begrenztem Fair Value absichtlich das Potenzial zum Analystenziel (z. B. AMD), beim Rest wirkt die Rundung kleiner Kurse.

**Anzeige:** Die Startseite nennt unter einem Eintrag den Stand des letzten Laufs, wenn Urteil oder Fair Value abweichen (`aktueller_stand_v1`). Die Einzelanalyse nennt das Urteil des Scannerlaufs und dessen Kurs, wenn ihr eigenes anders ausfällt.

**Grenzen:** Die Einzelanalyse nutzt den Kurs beim Öffnen, der Scanner den des Laufs. Liegt ein Titel nahe am Fair Value, kann das Urteil deshalb weiter abweichen: Eine Kursbewegung von 1 % ändert bei 24 von 1.283 Titeln das Vorzeichen des Potenzials, 3 % bei 87. Quellen, die nur einen Kurstag liefern (Tiingo), nutzen weiter das alte Verhalten; im Lauf vom 23.12. betraf das keinen Titel.

## Letzter gültiger Zins statt US-Ersatz (zins_letzter_wert_v1, P65, 24.12.2026, Fehlerkorrektur)

**Befund (Kontrolle des Laufs vom 24.12., 04:15 UTC):** 302 EUR- und 113 GBP-Titel rechneten mit dem US-Ersatz (4,2 %, Untergrenze 8,5 %).
- **EUR, Fehler im eigenen Code:** Der EZB-Abruf scheiterte am 23.12. einmal. `export_rates.py` schrieb die Datei neu und verwarf den Wert vom 21.12. (3,26 %), obwohl er noch 5 Tage gegolten hätte.
- **GBP:** Der jüngste Wert der Bank of England stammte vom 17.12. Der Export zählt Kalendertage, der Rechenweg zählte Stunden; nachts um 04:15 UTC war der Wert dort schon abgelaufen.

**Regel:**

| Punkt | Inhalt |
|---|---|
| Wiederholung | bis zu 3 Versuche bei Zeitüberschreitung, Netzfehler und HTTP 5xx, höchstens 180 s; nie bei HTTP 4xx |
| Letzter Wert | bleibt mit altem Stichtag und alter Prüfsumme gültig, gleiche Quelle, bis zum Höchstalter; Kennzeichnung `uebernommen` mit Grund, Hinweis in der App |
| Höchstalter | 7 Kalendertage, GBP 10 (Entscheidung des Nutzers), DKK, PLN und seit 02.01.2027 HKD 75 (monatlich veröffentlicht; HKD siehe `UNIVERSUM.md`, Abschnitt China und Indien) |
| Danach | US-Ersatz wie bisher, gekennzeichnet |

**Wirkung (Eingaben vom 24.12., gegen den Stand ohne die Änderung):** 290 Fair Values ändern sich um mehr als 1 % (199 höher, 91 tiefer), 167 um mehr als 5 %, 46 um mehr als 10 %. 20 Urteile wechseln: 13 „meiden“ → „beobachten“, 4 „beobachten“ → „kauf“, 3 „beobachten“ → „meiden“.

**Verzerrung:** Der Ersatz wirkte je Währung in eine Richtung. EUR-Titel standen meist zu niedrig, GBP-Titel zu hoch.

**Grenzen:** Ein bis zu 10 Tage alter Pfund-Zins kann bei schnellen Zinsbewegungen abweichen. CHF hat weiter keine Tagesquelle (59 Titel mit Ersatz).

## EBITDA operativ gerechnet (ebitda_operativ_v1, P71, 25.12.2026, Entscheidung des Nutzers)

**Befund (Eingaben vom 25.12.2026):** ROIC leitet das EBITDA bei einem Teil der Titel aus dem Ergebnis vor Steuern ab. Wertminderungen und andere Einmalposten sind dann abgezogen. Das betrifft 250 von 1.041 prüfbaren Titeln ohne Finanzwerte. Die Annahme aus P58, ROIC rechne operativ, war dort falsch. Bei 53 Titeln liegt das EBITDA unter dem operativen Ergebnis derselben Zeile und ist als operative Größe unmöglich.

| Titel (Mio.) | EBITDA bisher | operativ | EV/EBITDA |
|---|---:|---:|---:|
| Hasbro | 182 | 1.229 | 96 → 14 |
| Viatris | −395 | 3.052 | 204 → 12 |
| Bayer | 1.921 | 8.924 | 44 → 9,5 |

**Regel** (`src/lib/ebitda-operativ.ts`):

| Punkt | Inhalt |
|---|---|
| Auslöser | ROIC-EBITDA mehr als 0,1 % unter dem operativen Ergebnis derselben ROIC-Zeile |
| Ersatz | operatives Ergebnis + Abschreibungen, beides von ROIC, gleicher Stichtag, gleiche Währung |
| EBIT, operative Marge | aus derselben Quelle, sonst wäre EBITDA − EBIT keine Abschreibung |
| Zyklusmitte | Margen derselben Jahre gleich gerechnet, soweit ROIC die Zeilen liefert (3 Jahre) |
| Offen | Abschreibung fehlt, ist 0 oder negativ; Summe über 100 % des Umsatzes; anderes Geschäftsjahr als der Abschluss |
| Kennzeichnung | `ebitda_operativ` in der Scannerzeile, Satz in der App mit beiden Werten, Wertminderung und Zahl der betroffenen Jahre |

**Wirkung (gegen denselben Stand ohne die Änderung, 1.342 Titel):** Die Regel greift bei 51 Titeln (2 der 53 haben kein verwendbares EBITDA). 156 Fair Values ändern sich, 38 davon direkt, der Rest über die Vergleichsfirmen: 30 steigen, 121 sinken, 5 kommen neu hinzu (Dentsu, Centene, Hasbro, J.M. Smucker, Viatris). 89 ändern sich um mehr als 1 %, 22 um mehr als 5 %, 10 um mehr als 10 %. 8 Urteile wechseln: 5 „Daten prüfen“ → „meiden“, 3 „beobachten“ → „meiden“ (LY Corporation, Bellway, Rightmove). Größte Änderungen: Air Products −40 %, Renault −15 %, FedEx Freight +31 %, Taylor Wimpey +25 %, Rockwool +24 %, CVS +17 %. Ohne die Korrektur der Vorjahre wären Orlen (−15 %) und International Paper (−24 %) zu stark gefallen; jetzt bleiben beide unter 5 %.

**Verworfen:** alle 704 abweichenden Titel umstellen (737 Fair Values, 103 über 5 %, ungeklärte Sprünge wie Bolloré +243 %). EV/EBITDA bei den 53 Titeln offen lassen (2 Fair Values fallen weg).

**Verzerrung:** Firmen, die jedes Jahr „einmalige“ Kosten melden, sehen operativ gerechnet besser aus. Der Hinweis nennt deshalb, in wie vielen der geprüften Jahre das so war (26 Titel mehrfach, z. B. Entain, Delivery Hero, Block). Nettogewinn, KGV und Cashflow bleiben unverändert.

**Grenzen:**
- Bei rund 200 weiteren Titeln enthält das EBITDA Einmalposten, liegt aber über dem operativen Ergebnis und bleibt.
- Zykliker mit nur einem früheren solchen Jahr und 8 Titel ohne Abschreibung: seit P75 geregelt, siehe nächster Abschnitt. Die hier zuerst genannte Zahl von 23 Zyklikern war falsch, es sind 14.
- Risikoscore und Belastungstest lasen zunächst weiter das EBITDA der Quelle. Seit Konstrukt 0.20 (P74) gilt dort `ebitda_risiko_v1`, siehe `RISIKOSCORE.md` der App.
- Renault: Der Fair Value sinkt, weil die Nettoschulden das Finanzierungsgeschäft enthalten und EV/EBITDA danach keinen Wert liefert.

## Fehlende und verzerrte Abschreibungen (25.12.2026, P75, Entscheidung des Nutzers)

**Ursachen der 8 Titel:**
- **Eigener Fehler:** `providers.py` setzte im Yahoo-Weg das EBIT gleich dem EBITDA (71 Titel, darunter Octave, SHIFT, Ferguson, Infineon, Skydance). Das EBIT bleibt dort jetzt offen. Für sich genommen ändert das keinen Fair Value.
- **Quelle:** Bei DeNA, Chugai und Airbnb weist ROIC im jüngsten Abschluss keine Abschreibung aus, das EBITDA entspricht dem EBIT.

| Regel | Inhalt |
|---|---|
| `zyklus_operativ_v1` | Früheres Jahr der Zyklusreihe mit EBITDA unter dem operativen Ergebnis: Marge aus operativem Ergebnis + Abschreibungen. Nur wenn die Marge der Reihe zum ROIC-Wert passt (0,5 Prozentpunkte). |
| `abschreibung_vorabschluss_v1` | EBIT fehlt: Abschreibungsanteil des letzten vollständigen ROIC-Abschlusses, höchstens 550 Tage alt (ein Geschäftsjahr und sechs Monate Meldefrist), nur mit positivem operativem Ergebnis. EBIT und EBITDA bleiben unverändert. |
| `ebitda_ohne_abschreibung_v1` | EBITDA = EBIT ohne Abschreibung: Wert bleibt, die App zeigt einen Hinweis. Kein Abschlag, weil das EBITDA schon zu niedrig ist. |

**Wirkung (Eingaben vom 25.12., 1.342 Titel, gegen main):** 8 Fair Values und 3 Urteile ändern sich.

| Titel | bisher | neu | Urteil |
|---|---:|---:|---|
| Umicore | 11,24 | 23,30 | meiden → beobachten |
| Take-Two | offen | 68,75 | Daten prüfen → meiden |
| Ericsson | 62,86 | 77,17 | meiden |
| Newmont | 56,65 | 64,89 | meiden |
| Smiths Group | 20,05 | 20,62 | meiden |
| Vallourec | 16,25 | 16,61 | meiden → beobachten |
| GTT | 136,21 | 136,83 | meiden |
| Infineon | 67,87 | 54,62 | beobachten |

Der Risikowert der Scannerzeile ändert sich bei 6 Titeln: Umicore 48 → 43, Take-Two 32 → 35, vier weitere um 1 Punkt. Die Methode des Risikoscores bleibt gleich.

**Verworfen:** EV/EBITDA bei DeNA und Airbnb offen lassen. Ihr Fair Value stiege um 17 % und 21 %, die Datenlücke ließe sie also besser aussehen.

**Verzerrung:** Firmen mit früheren Wertminderungen sehen besser aus. Umicore verdoppelt sich, weil 2024 allein den Schnitt drückte. Die App nennt die betroffenen Jahre.

**Grenzen:** Der Ersatzanteil greift bei 3 Titeln, nur bei Infineon senkt er den Wert; SHIFT und Ferguson liegen unter dem Sektorwert. ROIC liefert 3 Jahre, ältere Jahre der Reihe bleiben ungeprüft. Octave und Skydance haben keine ROIC-Reihe, ihr Anker bleibt ohne Abschlag.

## Neue Aktien nach dem Bilanzstichtag (26.12.2026, P79, `neue_aktien_nach_abschluss_v1`)

**Eigener Fehler:** Nach einer Fusion oder Kapitalerhöhung teilte die Bewertung Eigenkapital, EBITDA und Cashflow des alten Abschlusses durch die neue Aktienzahl. **Entscheidung des Nutzers:** Der Fair Value bleibt offen, bis ein Abschluss mit der neuen Aktienzahl vorliegt.

| Regel | Wert |
|---|---|
| Auslöser | heutige Aktienzahl mehr als 25 % über der am Bilanzstichtag |
| Aktienzahl am Stichtag | Block `per_share`, Stichtag ±10 Tage; fehlt sie, die gewichtete des Abschlusses |
| Split | gesperrt wird nur, wenn der Wert mit und ohne belegten Split abweicht |
| Ausnahme | mehrere Aktiengattungen (`alle_gattungen`): Die Quelle zählt am Stichtag oft nur eine |

Die Schwelle ist gesetzt (wie `UMBAU_ABWEICHUNG`), nicht kalibriert.

**Probelauf** (Bewertungseingaben vom 26.12., 05:29 UTC, gegen main ohne die Änderung): 11 Fair Values entfallen, alle mit Urteil „meiden“ → „Daten prüfen“. Auch Score und 12-Monats-Ziel bleiben dort offen.

| Titel | Aktien am Stichtag (Mio.) | heute (Mio.) | Fair Value bisher | Kurs |
|---|---:|---:|---:|---:|
| Aedifica | 47,5 | 92,6 | 51,74 | 67,70 |
| Devon | 622 | 1.140 | 33,59 | 43,59 |
| Fifth Third | 661 | 904 | 40,47 | 47,27 |
| Huntington Bancshares | 1.568 | 2.015 | 14,71 | 13,59 |
| Kimberly-Clark | 332 | 614 | 85,40 | 103,35 |
| Strategy | 312 | 416 | 154,16 | 65,90 |
| Pennon | 472 | 692 | 2,75 | 3,56 |
| PPC | 349 | 587 | 28,69 | 21,90 |
| Skyworks | 149 | 235 | 46,06 | 78,44 |
| Vivmark | 391 | 775 | 42,46 | 68,72 |
| Waters | 59,5 | 98,3 | 318,03 | 486,12 |

ARCHION nennt den Grund zusätzlich, der Fair Value war schon offen. 12 Titel ändern sich über ihre Vergleichsgruppen, meist US-Immobilien (Vivmark fällt dort als Vergleich weg), höchstens um 8,5 %. Ein Urteil wechselt: Public Storage beobachten → meiden.

**Verzerrung:** Die Regel nimmt vor allem zu niedrige Werte heraus, begünstigt Fusionen aber nicht: Statt eines Werts steht „Daten prüfen“. Rückkäufe lösen sie nicht aus.

**Grenzen:** Zwischen 15 und 25 % neuen Aktien (Poste Italiane, Martin Marietta) bleibt die Verzerrung bestehen. Rosebank hat keine gewichtete Aktienzahl und wird nicht geprüft, der Fair Value ist dort ohnehin offen. Bei Kapitalerhöhungen kurz nach dem Stichtag dauert die Sperre bis zum nächsten Jahresbericht.

## Investec: Buchwert laut Geschäftsbericht (26.12.2026, P79, `buchwert_geschaeftsbericht_v1`)

Investec besteht aus zwei notierten Gesellschaften (Investec plc in London, Investec Limited in Johannesburg) mit einem gemeinsamen Abschluss. **Zwei Fehler** steckten im Buchwert je Aktie:

| | bisher (Yahoo) | laut Bericht 31.03.2026 |
|---|---:|---:|
| Eigenkapital (Mio. £) | 6.071,7, mit Vorzugsaktien und Nachranganleihen | 5.343,8, nur Stammaktionäre |
| Aktien (Mio.) | 626,6, nur Investec plc | 839,4, beide Gesellschaften |
| Gewinn (Mio. £) | 724,5 | 655,4, nur Stammaktionäre |
| Eigenkapitalrendite | 11,9 % | 12,3 % |
| **Buchwert je Aktie (£)** | **9,69** | **6,366** |

Der Buchwert je Aktie, das Eigenkapital und der Gewinn stehen im Bericht. Die Aktienzahl folgt daraus (Eigenkapital ÷ Buchwert je Aktie). Sie gilt auch für den Börsenwert, wie bei mehreren Aktiengattungen; Kursunterschiede zwischen London und Johannesburg bleiben unberücksichtigt.

**Prüfung:** Liste `fundamental_export/buchwert_bericht.json`, gebunden an Notierung, ISIN, Währung und Geschäftsjahr. Jahresgewinn auf 2 % und Aktienzahl auf 10 % gleich dem Abschluss. Pipeline und App prüfen getrennt. Passt der Eintrag nicht oder ist die Prüfung abgelaufen (30.06.2027), bleibt der Buchwert offen: Der selbst gerechnete Wert ist hier bekannt falsch.

**Probelauf** (Eingaben vom 26.12., 05:29 UTC): Methode Buchwert 12,79 → 8,64 £, Fair Value 9,64 → 8,21 £, Score 44 → 46, 12-Monats-Ziel 6,88 → 6,61 £, Urteil unverändert „meiden“. Kein anderer Titel ändert sich.

**Grenzen:** Der neue Eintrag muss nach jedem Jahresbericht (Mai) von Hand geprüft werden. Nachranganleihen und Vorzugsaktien stecken auch bei anderen Banken im Yahoo-Eigenkapital; die Anzahl ist nicht gemessen. In der Buchwert-Methode kürzt sich das Eigenkapital heraus, solange das Ziel-KBV nicht an einer Grenze liegt; das angezeigte KBV ist dort aber zu niedrig.

## Finanzwerte: Gewinn der Stammaktionäre (27.12.2026, P82, `gewinn_stammaktionaere_v1`)

**Anlass:** Der Jahresgewinn der Quellen enthält Dividenden auf Vorzugsaktien und Zinsen auf Nachranganleihen. Sie stehen den Stammaktionären nicht zu; das EPS zieht sie bereits ab. Die Buchwert-Methode (`kbv_finanz_v1`) rechnete mit dem ganzen Gewinn und lag zu hoch. **Entscheidung des Nutzers:** nur noch der Gewinn der Stammaktionäre.

| Regel | Wert |
|---|---|
| Anteil | verwässertes EPS × verwässerte Aktien ÷ Jahresgewinn, alles aus demselben Abschluss |
| Wirkt auf | Ziel-KBV der Buchwert-Methode und Gegenprüfung „Ertragskraft gegen Buchwert“, nur im Finanzmodell |
| Mindestlücke | 1 %, und größer als die Rundung des EPS |
| Obergrenze | 20 %; darüber keine Kürzung, mit Grund (höchste Bank 13,9 %) |
| Ohne EPS, Aktienzahl oder bei Verlust | keine Kürzung |

Beide Grenzen sind gesetzt, nicht kalibriert.

**Messung** (107 Banken und Börsenfirmen ohne Investec): 45 mit einer Lücke über 1 %, 41 davon auch über die Kapitalquoten bestätigt (Tier 1 minus CET1). 24 weitere zeigen solche Anleihen nur in den Quoten (z. B. BNP Paribas, ING, Intesa); dort bleibt die Rechnung unverändert. Die Regel gilt auch für Versicherer und Leasingfirmen im Finanzmodell.

**Probelauf** (Eingaben vom 27.12., 03:21 UTC, gegen main ohne die Änderung): 52 Fair Values ändern sich, im Mittel −1,7 %, bei 25 mindestens −2 %. Am stärksten: Barclays −4,8 %, Société Générale und NN Group −4,7 %, Deutsche Bank −4,6 %, ABN AMRO −4,4 %. Kein Urteil und kein Score wechselt, kein Titel ändert sich indirekt. Darin steckt Investec (−4,1 %) noch ohne den Beleg aus dem Geschäftsbericht; mit Beleg greift diese Regel dort nicht.

**Verzerrung:** Die Regel senkt nur, nie erhöht sie. Die 24 Titel ohne belegte Lücke könnten dadurch im Vergleich leicht zu gut aussehen.

**Grenzen:** Angezeigte Eigenkapitalrendite, KBV und das faire KGV rechnen weiter mit dem ganzen Gewinn beziehungsweise Eigenkapital. Aviva (Lücke 26 %) bleibt ungekürzt, die Ursache ist nicht geklärt. Die Lücke kann auch andere Gründe haben, etwa aufgegebene Geschäfte oder mehrere Gewinnklassen.

## Aktienzahl aller Gattungen mit weiteren Belegen (27.12.2026, P80, `alle_gattungen_v2`)

**Anlass:** Gewinn, EBITDA und Schulden der ganzen Firma wurden bei einigen Titeln durch die Aktien nur einer Gattung geteilt. Die Regel vom 15.11. prüft die Gesamtzahl (Yahoo `impliedSharesOutstanding`) nur gegen den Jahresschnitt. Der zählt bei Porsche SE selbst nur eine Gattung, fehlt bei Puig und stammt bei Medline aus der Zeit vor dem Börsengang. Gefunden in der nächtlichen Datenprüfung.

**Entscheidung des Nutzers:** Die Gesamtzahl gilt ab 5 % Abstand zur notierten Gattung. Die Regel vom 15.11. (15 %) bleibt und läuft zuerst.

| Regel | Wert |
|---|---|
| Mindestabstand Gesamtzahl zu notierter Gattung | 5 % |
| Beleg | Aktien am Bilanzstichtag, Jahresschnitt oder letztes Quartal (höchstens 200 Tage alt) |
| Toleranz zum Beleg | 5 %; der Beleg muss näher an der Gesamtzahl liegen als an der notierten Gattung |
| Splits nach dem Stichtag | Beleg gilt mit und ohne Bereinigung |
| Nur das Quartal belegt die Zahl | Prüfung auf neue Aktien (`neue_aktien_nach_abschluss_v1`) läuft mit der notierten Gattung weiter |
| Kein passender Beleg | keine Umstellung |

Die Grenzen sind gesetzt, nicht kalibriert. Die App zeigt den Beleg im Hinweis.

**Probelauf** (Eingaben vom 27.12., 03:21 UTC, gegen main ohne die Änderung): 40 Titel umgestellt, 27 Fair Values sinken, im Median −5,4 %.

| Titel | bisher | neu |
|---|---|---|
| Puig | 42,41 | 27,21 |
| Medline | 42,52 | 32,43 |
| Porsche SE | 67,39 | 56,16 |
| UHS | 352,77 | 317,57 |

Urteile: NIBE von „beobachten“ auf „meiden“, ISS durch die Rangfolge von „meiden“ auf „beobachten“. Über die Vergleichsgruppen ändern sich weitere Fair Values, am stärksten Roper (−6,9 %) und Autodesk (−4,9 %). Kein gesperrter Titel wird frei. Mit 15 % Abstand wären es 5 umgestellte Titel und 3 geänderte Fair Values.

**Verzerrung:** Die Regel erhöht die Aktienzahl und senkt damit Werte je Aktie. 16 Titel mit mehr als 5 % Abstand haben keinen passenden Beleg und bleiben unverändert: IBKR, BX, FOXA, EXO, SAGA_B, CHTR, RKT, ARES, SPG, TREL_B, UDR, BXP, BPT, ESS, RKLB, DOC. Sie könnten im Vergleich zu gut aussehen.

**Grenzen:**
- Kursunterschiede zwischen den Gattungen gehen nicht ein.
- Risikoscore: Bei Spezialfinanzierern rechnet die Verschuldung mit Buchwert je Aktie × Aktienzahl, jetzt mit allen Aktien. Überschlagen aus den Eingaben ändert sich nur diese eine Kennzahl bei Balder (40 → 36 Punkte) und ICG (65 → 61).
- Porsche SE bleibt mit 56,16 € fraglich, die Verlässlichkeit steigt sogar auf „hoch“: Das EBITDA der Holding besteht vor allem aus dem VW-Anteil. Das EPS 8,65 bleibt verworfen; freigegeben ändert es den Fair Value nicht (gemessen).

## Beteiligungsholding mit gemeldetem Substanzwert (27.12.2026, P84, `substanzwert_bericht_v1`)

**Anlass:** Das EBITDA der Porsche SE ist das anteilige Ergebnis von Volkswagen und Porsche AG samt Zu- und Abschreibungen, kein eigenes Geschäft: operative Marge 98 %, Geldzufluss 26 % des EBITDA. EV/EBITDA und Ertragswert ergaben 54,8 und 72,0 €, der Fair Value 56,16 € bei Verlässlichkeit „hoch“.

**Messung:** 1.333 Titel mit ROIC-Abschluss. Das Muster (operative Marge über 60 %, wenig Geldzufluss oder hohe unbare Erträge) zeigen Porsche SE, Balder und Merlin. Die beiden Immobilienfirmen rechnen über Buchwert und KGV und sind nicht betroffen. ROIC füllt das Feld für Beteiligungsergebnisse nie; der Anteil ist aus der Gewinnrechnung abgeleitet.

**Entscheidung des Nutzers:** Substanzwert (Net Asset Value) laut Bericht nutzen.

| Regel | Wert |
|---|---|
| Substanzwert je Aktie | (Marktwert der Beteiligungen − Nettoschulden) ÷ Aktien aller Gattungen, alles laut Bericht |
| Gewicht | 0,85, das Gewicht aller ersetzten Methoden; Analystenziel wie bisher 0,15 |
| Entfallen | EV/EBITDA, Ertragswert, Buchwert und alle übrigen eigenen Methoden |
| Höchstalter des Stichtags | 200 Tage |
| Aktienzahl | höchstens 2 % Abstand zur Gesamtzahl der Quelle |
| Rechnung im Bericht | auf 0,1 % nachvollziehbar |
| Kein gültiger Eintrag | Fair Value offen mit Grund, kein Rückfall auf die operativen Methoden |
| Szenarien | Marktwert der Beteiligungen ±20 %, Schulden gleich |

Der Buchwert (123,48 € je Aktie) enthält dieselben Beteiligungen zum höheren Nutzungswert und zählt deshalb nicht. Die Buchwert-Methode war schon vorher offen, weil die Nettomarge 2024 außerhalb von ±100 % liegt. Die Grenzen sind gesetzt, nicht kalibriert. Die Einträge stehen in `fundamental_export/substanzwert_bericht.json`; Pipeline und App prüfen getrennt.

**Quelle:** Mitteilung zum 3. Quartal 2026 der Porsche SE, Stichtag 30.09.2026: 17.543 − 5.103 = 12.440 Mio. €, geteilt durch 306,25 Mio. Aktien sind 40,62 €. Der Halbjahresbericht (12.507 Mio. €, 40,84 €) ist damit überholt.

**Probelauf** (Eingaben vom 27.12., 03:21 UTC, gegen den Stand mit P80): 1 von 1.342 Titeln ändert sich.

| Porsche SE | vorher | nachher |
|---|---|---|
| Fair Value | 56,16 | 39,49 |
| Einstieg | 42,12 | 29,62 |
| 12M-Ziel | 33,55 | 30,62 |
| Verlässlichkeit | hoch | niedrig |

Das Urteil bleibt „meiden“. „Niedrig“ folgt aus `fv_eigene_methoden_v1`: Es zählt nur eine eigene Methode.

**Verzerrung:** Holdings notieren meist unter ihrem Substanzwert; Porsche SE nannte zum 31.12.2025 einen Abschlag von 31 %. Ein Abschlag ist nicht eingerechnet, weil er gesetzt wäre. Der Fair Value kann deshalb zu gut aussehen; die App nennt das im Hinweis.

**Grenzen:**
- Der Wert folgt den Kursen von VW und Porsche AG erst mit dem nächsten Bericht. Der Eintrag muss vierteljährlich erneuert werden und läuft am 18.04.2027 ab.
- KGV, EV/EBITDA, Schuldenquote, Risikoscore und Teilscores der Porsche SE rechnen weiter mit dem gemeldeten Ergebnis. Ihr EV/EBITDA zählt auch weiter in der Vergleichsgruppe der Autohersteller.
- 49 Titel haben mindestens 40 % des Gewinns außerhalb des EBITDA, 24 davon mit EV/EBITDA, DCF oder Ertragswert. Ein systematischer Nachteil ist nicht messbar (Fair Value zu Kurs im Median 0,97 gegen 0,86 bei allen). Bolloré (2,57 bei Kurs 4,03) ist noch einzeln zu prüfen.

## Umbau nach dem Jahresabschluss (27.12.2026, P81, `umbau_nach_abschluss_v1`)

**Anlass:** Nach einem großen Kauf oder Verkauf zeigen Gewinn und EBITDA des Jahresabschlusses noch die alte Firma, Schulden und Prognosen schon die neue. Charter stand nach dem Kauf von Cox auf „kauf“ (Fair Value 387,13 bei Kurs 184,47). Die Regel `neue_aktien_nach_abschluss_v1` (P79) greift erst ab 25 % neuen Aktien und sieht bar bezahlte Käufe und Abspaltungen nicht.

**Messung** (Stand 27.12., 03:20 UTC): 83 Titel mit 8-K-Meldung Item 2.01, davon 51 nach dem Stichtag des Abschlusses.

**Entscheidung des Nutzers:** Fair Value offen ab 15 Prozentpunkten Abstand.

| Regel | Wert |
|---|---|
| Beleg | Eigene SEC-Meldung 8-K, Item 2.01 (Kauf oder Verkauf bedeutender Vermögenswerte abgeschlossen), nach dem Stichtag. Berichtigungen (8-K/A) zählen nicht |
| Erwartetes Wachstum | Umsatzkonsens gegen Vorjahresquartal, laufendes und nächstes Quartal, mindestens 2 Analysten, höchstens 45 Tage alt |
| Welche Quartale | Beginn nach der Meldung (Spielraum 14 Tage), Vorjahresquartal endet vor der Meldung |
| Ohne passende Prognose | gemeldetes Quartal nach dem Umbau gegen Vorjahr |
| Bisheriges Wachstum | Geschäftsjahr und letztes Quartal vor der Meldung |
| Schwelle | Alle Vergleiche zeigen in dieselbe Richtung, und der kleinste Abstand beträgt mindestens 15 Punkte |
| Verlangsamung | zählt nur, wenn der Umsatz schrumpft |
| Ende | erster Jahresabschluss mit Stichtag nach der Meldung |

Die übrigen Grenzen (2 Analysten, 14 und 45 Tage) sind gesetzt, nicht kalibriert.

**Gegenüber der Messung vor der Entscheidung geändert:**
- ONEOK fällt weg: Der Umsatz wuchs 2025 um 55 % und soll weiter um 9 bis 16 % wachsen. Das ist eine Normalisierung, kein Umbau.
- 2 statt 3 Analysten: Sonst greift die Regel bei Sysco nie (nur 2 Schätzungen).
- Es zählt jede Meldung nach dem Abschluss, nicht nur die letzte. Dadurch kommt Martin Marietta dazu (Meldung vom 23.02.2026, 28 Punkte).

**Probelauf** (Eingaben vom 27.12., 03:21 UTC, gegen den Stand mit P84): 10 von 1.342 Fair Values werden offen.

| Titel | Fair Value vorher | Kurs | Urteil vorher | Umsatz erwartet / bisher |
|---|---|---|---|---|
| Charter | 387,13 | 184,47 | kauf | +20 / −1 % |
| Sysco | 68,34 | 78,58 | meiden | +22 / +4 % |
| Keurig Dr Pepper | 28,87 | 33,41 | meiden | +69 / +9 % |
| Paramount Skydance | 6,97 | 8,77 | meiden | +127 / +4 % |
| Global Payments | 100,88 | 90,33 | meiden | +36 / 0 % |
| Constellation Energy | 249,78 | 280,65 | meiden | +46 / +13 % |
| Martin Marietta | 236,60 | 566,03 | meiden | +37 / +9 % |
| Copart | 26,72 | 34,14 | meiden | +21 / +2 % |
| Aptiv | 42,57 | 37,58 | meiden | −36 / +3 % |
| International Paper | 24,49 | 30,10 | meiden | −32 / +49 % |

Alle zehn stehen danach auf „Daten prüfen“. Acht weitere Titel waren schon offen und bekommen nur einen zusätzlichen Grund. Kein anderer Fair Value ändert sich. Für Sysco ist die Meldung im Probelauf von Hand eingesetzt; im Betrieb kommt sie erst nach einem Lauf von `sec-8k`.

**Vorgängernummer (`cik_vorgaenger_v1`):** Sysco (seit 16.12.2026) und ExxonMobil (seit 01.07.2026) melden unter einer neuen Muttergesellschaft mit neuer SEC-Nummer. Dort gibt es noch keinen Jahresabschluss, und der gespeicherte Abschluss ließ sich nicht erneuern. `fundamental_export/cik_vorgaenger.json` nennt die alte Nummer mit Quelle, Prüfsumme und Ablauf (Sysco 31.10.2027, ExxonMobil 30.04.2027). Sie gilt nur, solange die neue Nummer keinen Jahresabschluss liefert. Bei Sysco ist die Mitteilung der Firma gelesen; die SEC-Meldung zur Rechtsnachfolge ist nur über die Websuche geprüft.

**Verzerrung:** Die Regel wirkt nur bei US-Emittenten mit 8-K-Pflicht. Firmen aus Europa und Asien sowie ausländische Emittenten in den USA behalten ihren Fair Value nach einem Umbau und können dadurch zu gut oder zu schlecht aussehen. Ein Wachstumssprung ohne Meldung genügt nicht: Das träfe 38 weitere Titel, darunter Micron, BP und Equinor, meist wegen Preisen und Zyklus.

**Grenzen:**
- Verkauft eine wachsende Firma einen kleineren Teil und wächst weiter, greift die Regel nicht. Käufe unter der Schwelle auch nicht (S&P Global 13 Punkte Rückgang, Fox 14 Punkte Anstieg).
- Der erste Abschluss nach dem Umbau enthält die neue Firma oft nur für einige Monate (Charter: gut vier). Der Fair Value kehrt dann zurück, obwohl Gewinn und EBITDA noch zu niedrig sein können.
- Ohne Prognose und ohne gemeldetes Quartal ist der Umbau nicht prüfbar, der Fair Value bleibt.
- Risikoscore, KGV und Teilscores rechnen weiter mit dem gemeldeten Abschluss.

## Marktdaten gelten 7 statt 4 Tage (27.12.2026, P86, `marktdaten_frist_v2`)

**Fehler im eigenen Code:** Kurs, Aktienzahl, 52-Wochen-Band, Analystenziel, Analystenzahl und Beta der Ergänzungsdatei galten nur 4 Kalendertage ab Kurszeit. Viele Börsen hatten den letzten Kurs vor Weihnachten am 23.12. gegen 16:30 Uhr UTC. Der Precompute vom 27.12. rechnete um 18:39 Uhr, die Daten von 317 Titeln waren abgelaufen. Ohne Hinweis galten dann die älteren ROIC-Werte, etwa die Aktienzahl des letzten Jahresabschlusses.

**Entscheidung des Nutzers (27.12.2026):** 7 Tage, wie beim letzten Kurs im Arbeitsstandard. Ersetzt die 4 Tage vom 21.11.2026. Läuft die Frist ab, nennt der Status der Datenquellen Datum und fehlende Werte.

**Probelauf** (Eingaben und Uhrzeit des Laufs vom 27.12., gegen dessen Ergebnis): 149 von 1.342 Fair Values ändern sich, 85 steigen. 8 Urteile wechseln: Adidas, Alpha Bank, Castellum, Orkla und PZU von „meiden“ auf „beobachten“, Genmab von „Daten prüfen“ auf „beobachten“, Telecom Italia von „Daten prüfen“ auf „meiden“, PPC von „meiden“ auf „Daten prüfen“.

| Titel | Lauf 27.12. | mit 7 Tagen |
|---|---|---|
| Lundbergs | 611,58 | 746,32 |
| Castellum | 153,20 | 178,14 |
| Trelleborg | 299,68 | 339,02 |
| Var Energi | 98,79 | 90,82 |
| PPC | 37,74 | offen (587 statt 349 Mio. Aktien) |

**Verzerrung:** Die Aktienzahl des Jahresabschlusses wirkt in beide Richtungen: Nach Rückkäufen ist sie zu hoch, nach Kapitalerhöhungen zu niedrig, der Fair Value also zu hoch.

**Grenzen:**
- Nach einer Kapitalerhöhung oder einem neuen Kursziel kann der alte Wert bis zu 3 Tage länger gelten als bisher.
- Schließt eine Börse länger als 7 Tage oder fällt der Abruf so lange aus, gelten wieder die ROIC-Werte, dann mit Hinweis im Status.

## Prognose am Jahreswechsel (28.12.2026, P89, `konsens_uebergang_v1`)

**Fehler im eigenen Code:** Die Prognose mischt die Schätzungen für das laufende und das nächste Geschäftsjahr nach Restlaufzeit. War das laufende Jahr zu Ende, fiel sie ganz weg („Konsens noch nicht fortgeschrieben“). Yahoo führt das alte Jahr aber über das Jahresende hinaus als laufendes: H&M und McCormick (Ende 30.11.) standen am 27.12. noch auf dem alten Jahr. Am 31.12. endet das Geschäftsjahr bei rund 700 Titeln.

**Entscheidung des Nutzers (28.12.2026):**

| Punkt | Regel |
|---|---|
| Übergang | nach dem Jahresende zählt allein die Schätzung für das Folgejahr |
| Frist | höchstens 120 Tage (`UEBERGANG_MAX_TAGE`); bis dahin liegt in der Regel der Jahresbericht vor. Danach offen mit Grund |
| Kennzeichnung | `eps_forward_uebergang` mit beiden Jahresenden, Tagen und Hinweistext; die App zeigt ihn |
| Folgejahr | muss 330 bis 400 Tage nach dem alten Jahr enden |
| Schon fortgeschrieben | Liegt das volle Ist des alten Jahres näher am Vorjahreswert der Quelle als an ihrer Schätzung, meint sie schon das nächste Jahr: offen |
| Vorjahres-Ist | zählt nicht mehr als Vergleich, sobald der Abschluss des alten Jahres übernommen ist |
| Übrige Prüfungen | unverändert (Alter, Analysten, Währung, Faktor 2 und 3) |

**Begründung:** Am letzten Tag des Jahres zählt das alte Jahr in der Mischung ohnehin 0 %. Die Regel setzt den Wert ohne Sprung fort.

**Probelauf (Eingaben und Uhrzeit des Laufs vom 28.12., Prognose auf den 31.12. gestellt):**

| Kennzahl | alte Regel | neue Regel |
|---|---|---|
| Prognosen | 1.006 → 308 | 1.018 → 1.017 |
| Fair Values verändert | 183 | 17 (höchstens 0,9 %) |
| davon über 10 % | 52 | 0 |
| Urteilswechsel | 65 | 1 |
| Gesamtnote mindestens 5 Punkte anders | 241 | 1 |

Schon heute: 12 Prognosen kehren zurück (Jahresende 27. und 28.12. und 30.11.), kein Fair Value ändert sich, ein Urteil wechselt (McKesson „beobachten“ → „meiden“). Johnson & Johnson fällt von Gesamtnote 75 auf 64, den Wert vor dem Ausfall.

**Verzerrung:** Der Wegfall beschönigte teure Titel, weil ihre schwache Bewertungsnote fehlte (Johnson & Johnson). Im Übergang ist die Prognose eher zu vorsichtig: Der echte 12-Monats-Mix enthielte schon einen Teil des übernächsten Jahres.

**Grenzen:**
- Stellt Yahoo die Schätzung um, bevor das vierte Quartal in den Quartalszahlen steht, ist das nicht erkennbar; dann gilt kurz die Schätzung für das übernächste Jahr.
- Das PEG teilt durch das Wachstum vom letzten berichteten Gewinn bis zur Prognose, als wäre es ein Jahr. Am Jahresende liegen bei 441 von 600 Titeln mit PEG zwei Jahre dazwischen; das PEG wirkt dann zu günstig. Das galt schon vor dieser Regel; behoben mit P92 (siehe unten, dort auch die berichtigte Zahl).

## Pfund-Zins gilt 14 statt 10 Tage (28.12.2026, P90)

**Befund:** Der jüngste Wert der Bank of England ist vom 17.12. (5,04 %). Am 28.12. um 00:00 UTC lief die Frist von 10 Tagen ab, 113 Pfund-Titel rechneten mit dem US-Ersatz (4,2 %).

**Entscheidung des Nutzers (28.12.2026):** 14 Kalendertage in Export und Rechenweg. Der Wert vom 17.12. gilt damit bis einschließlich 31.12. Andere Währungen bleiben bei 7 Tagen.

**Wirkung (gegen den Lauf vom 28.12.):** 78 Fair Values, 73 davon tiefer, 11 um mehr als 5 % (Mitie −9,0 %). 6 Urteile: EDV.L „kauf“ → „beobachten“; BWY.L, CCC.L, EXPN.L, RMV.L und SN.L „beobachten“ → „meiden“.

**Verzerrung:** Der Ersatz ist 0,84 Punkte niedriger und lässt britische Titel meist zu günstig aussehen.

**Grenze:** Veröffentlicht die Bank of England bis zum 31.12. keinen neuen Wert, greift ab dem 01.01. wieder der Ersatz.

## PEG mit Wachstum pro Jahr (28.12.2026, P92, `peg_pro_jahr_v1`)

**Fehler im eigenen Code:** Das PEG teilte das Forward-KGV durch das gesamte Wachstum vom letzten Jahresabschluss bis zur Prognose, als läge ein Jahr dazwischen. Gemessen am 28.12.: 866 Titel mit PEG, Abstand im Median 1,99 Jahre, bei 623 über 1,75 Jahre. Auch Titel, deren Fair Value die letzten vier Quartale nutzt, rechnen das PEG gegen den Jahresabschluss; die im Abschnitt zu P89 genannten 441 Titel waren deshalb zu niedrig.

**Entscheidung des Nutzers (28.12.2026):**

| Punkt | Regel |
|---|---|
| Wachstum | (Prognose-EPS ÷ berichtetes EPS)^(1 ÷ Jahre) − 1 |
| Jahre | Zielende der Prognose (`ziel_ende`) minus Stichtag des Abschlusses (`supplement_annual_end`) |
| Zielende | gewichtetes Mittel beider Geschäftsjahresenden, also zwölf Monate ab heute; im Übergang nach dem Jahresende das Ende des Folgejahres |
| Zulässig | 0,9 bis 2,6 Jahre (52-Wochen-Jahre; Abschluss höchstens 550 Tage alt plus zwölf Monate), sonst offen mit Grund |
| Prognose ≤ berichtetes EPS | unverändert schlechteste Note |
| Kennzeichnung | `peg_methode` und `peg_wachstum` (Jahre, Wachstum pro Jahr, von, bis) in `value_inputs`; die App zeigt beides |
| Vergleichsfirmen | nur mit `peg_methode`, damit nie zwei Rechenarten verglichen werden |

**Verworfen:** Wachstum allein aus dem Konsens (Folgejahr gegen laufendes Jahr). 773 Bewertungsnoten und 25 Urteile hätten sich geändert. Das ändert die Aussage der Kennzahl und nicht nur den Zeitfehler.

**Probelauf (1.342 Titel, Eingaben des Laufs vom 28.12., gegen main):**

| Kennzahl | vorher | nachher |
|---|---|---|
| PEG im Median | 0,54 | 1,10 |
| PEG unter 1 | 632 | 396 |
| PEG vorhanden | 866 | 857 |

- 383 Bewertungsnoten anders, 328 davon tiefer (Median −3,7, höchstens −15,1).
- 302 Gesamtnoten anders (−4 bis +3). Kein Fair Value ändert sich.
- 4 Urteile: STZ „kauf“ → „beobachten“, UMG.AS „beobachten“ → „meiden“, 8601.T und ALO.PA „meiden“ → „beobachten“ (ihre Vergleichsfirmen schneiden schlechter ab).
- 9 PEG-Werte bleiben offen, weil der Stichtag des Abschlusses fehlt: 3697.T, 9983.T, CCL, FERG, IGG.L, NDA-FI.HE, PDD, SB1NO.OL, TREL-B.ST.

**Verzerrung:** Vorher sahen Titel mit altem Jahresabschluss (Ende Dezember) günstiger aus als solche mit frischem (z. B. Apple und Micron, 1,3 Jahre), und das PEG sprang mit jedem neuen Abschluss. Beides entfällt.

**Grenzen:**
- Die feste Skala (0,5 bis 3) bleibt. Sie ist nicht kalibriert; mit den höheren PEG-Werten sinken die Noten auf ihr im Schnitt.
- Das Wachstum pro Jahr unterstellt gleichmäßiges Wachstum über den Zeitraum.

## Falsches KGV ohne Wechselkurs und veraltetes EPS ohne Jahresabschluss (28.12.2026, P79)

Zwei Fehler im eigenen Code, gefunden von der nächtlichen Datenprüfung.

**1. Kennzahlen aus zwei Währungen (`waehrung_offen_v1`).** TBC Bank und Bank of Georgia berichten in Lari, für den die EZB keinen Kurs veröffentlicht. Fair Value und Urteil waren gesperrt, KGV und KBV blieben aber stehen: Kurs in Pfund geteilt durch Gewinn in Lari (KGV 2,4 und 2,8, KBV 0,52 und 0,71). Jetzt bleiben EPS, Buchwert je Aktie, KGV, KBV und EV/EBITDA offen (`WAEHRUNG_OFFEN_FELDER`). Quoten ohne Kursbezug (Eigenkapitalrendite, Margen) bleiben. Die falschen KBV zählen damit auch nicht mehr als Vergleichswert anderer Banken.

**2. Anbieter-EPS ohne eigenen Jahresabschluss (`eps_ohne_abschluss_v1`).** Octave Intelligence hat bei Yahoo keinen Jahresabschluss. Der Fair Value stützte sich auf ein EPS von 11,57 SEK, obwohl die Firma für das zweite Quartal 2026 einen Verlust von 1.971 Mio. $ meldet.

| Punkt | Regel |
|---|---|
| Geltung | nur ohne übernommenen Jahresabschluss und bei positivem EPS |
| Nachweis | Gewinn der Stammaktionäre aus den gemeldeten Quartalen der letzten zwölf Monate, dieselbe Notierung, Abruf höchstens 45 Tage alt |
| Widerlegt | Summe negativ; mit nur drei Quartalen muss der Verlust auch das beste gemeldete Quartal übersteigen |
| Folge | EPS und KGV offen, Grund in `eps_pruefung` und in der App |

**Probelauf (1.342 Titel, gegen main):** 1 Fair Value entfällt (Octave 170,56 SEK, „meiden“ → „Daten prüfen“, weil nur noch das Analystenziel bliebe). Kein anderer Fair Value, keine Note und kein Urteil ändert sich. Bei 2 Titeln werden KGV und KBV offen.

**Verzerrung:** Die Prüfung wirkt nur gegen ein zu gutes EPS. Ein Verlust-EPS trotz Quartalsgewinnen bleibt stehen, es macht eine Firma nicht zu günstig.

**Grenzen:**
- Ein positives, aber deutlich zu hohes EPS ohne Verlust in den Quartalen erkennt die Regel nicht. 9 der 23 Titel ohne übernommenen Jahresabschluss haben ohnehin keinen Fair Value; bei den übrigen 13 außer Octave gibt es keinen solchen Widerspruch (Exor meldet keine Quartale).
- Fällt die EZB-Datei aus, bleiben KGV und KBV aller betroffenen Titel offen, statt falsch zu stehen.

## Cash-Conversion: fehlendes Geschäftsjahr aus EDINET (`cash_edinet_v1`, 28.12.2026, P91)

**Anlass:** 52 Titel haben keine Cash-Conversion, obwohl ihr Modell sie braucht. Bei 10 davon ist das letzte Geschäftsjahr bei Yahoo älter als 550 Tage. Für 7 japanische Titel liegt das fehlende Jahr schon in unseren EDINET-Daten. Entscheidung des Nutzers vom 28.12.2026: EDINET als Ersatz, SEC nicht.

**Quellenvergleich (gleiche Geschäftsjahre in beiden Quellen):**

| Quelle gegen Yahoo | Investitionen auf 1 % gleich | über 20 % niedriger |
|---|---|---|
| EDINET | 125 von 134 | 1 |
| SEC | 957 von 1.198 | 112 |

Der Jahresgewinn stimmt bei EDINET in 733 von 739 Jahren auf 1 % überein. Die SEC-Reihe enthält nur Sachanlagen; ihr freier Cashflow wäre zu hoch.

**Regel:** `cash_edinet.py` legt das Jahr als Block `cash_history.edinet` neben die Yahoo-Jahre, die App prüft erneut und hängt es an. Bedingungen:

- gleiche Notierung und ISIN, JPY, volles Geschäftsjahr (330 bis 400 Tage), 300 bis 430 Tage nach dem letzten Yahoo-Jahr
- Abruf höchstens 400 Tage alt; die Altersgrenze von 550 Tagen für das Geschäftsjahr gilt weiter
- Investitionen brutto aus Sachanlagen und Immateriellen, nie der Netto-Investitions-Cashflow
- Jahresgewinn aus demselben Bericht; der Gewinn des letzten Yahoo-Jahres stimmt auf 1 % mit EDINET überein
- Liefert Yahoo das Jahr selbst, entfällt der Block. Eine gültige ROIC-Historie geht immer vor.

**Probelauf (1.342 Titel, gegen den Stand mit P79):** 17 Titel tragen den Block, bei 7 wirkt er. Keine Note ändert sich.

| Titel | Fair Value (JPY) | Conversion | Urteil |
|---|---|---|---|
| Nexon (3659) | 3.780 → 3.235 | 1,26 | beobachten → meiden |
| Kao (4452) | 3.631 → 4.184 | 1,27 | meiden → beobachten |
| Ajinomoto (2802) | 3.696 → 3.983 | 1,01 | meiden |
| M3 (2413) | 2.594 → 2.450 | 1,11 | beobachten |
| Panasonic (6752) | 2.417 → 2.192 | 0,18 | meiden |
| Nitto Denko (6988) | 4.357 → 4.511 | 0,85 | beobachten |
| SoftBank Corp. (9434) | 284 → 283 | 1,28 | meiden |

**Verzerrung:** 4 Fair Values sinken, 3 steigen. Die Regel gilt für alle japanischen Titel mit Bericht, nicht nur für diese 7.

**Grenzen:** Dentsu (4324) und LY (4689) bleiben offen, dort fehlen die Investitionen im Bericht. Fortive (SEC) bleibt offen. Ob die Investitionen eines einzelnen Titels gleich abgegrenzt sind, ist nicht je Titel prüfbar, weil EDINET nur das jüngste Jahr liefert.

## Finanzwerte: Eigenkapital der Stammaktionäre (`stammkapital_v1`, 28.12.2026, P82)

**Anlass:** Das Eigenkapital der Quellen enthält Vorzugsaktien und Nachranganleihen (AT1). Je Stammaktie gerechnet war der Buchwert zu hoch und das KBV zu niedrig, Banken wirkten zu billig (Barclays 0,70 statt 0,83). Der Gewinn war seit `gewinn_stammaktionaere_v1` schon gekürzt. Entscheidung des Nutzers vom 28.12.2026: Regel für alle 62 messbaren Titel.

**Regel:** `stammkapital.py` legt die Rohwerte desselben Stichtags als Block `annual.stammkapital` ab, die App prüft erneut und rechnet.

| Art | Bedingung | Titel |
|---|---|---|
| `getrennt` | Yahoo meldet „Common Stock Equity“ 1 bis 50 % unter dem Eigenkapital | 34 (SEC bestätigt 18 von 19) |
| `nachrangkapital` | „Other Equity Interest“ 1 bis 25 % des Eigenkapitals, Ausschüttung 3 bis 12 % des Durchschnitts zweier Jahre | 28 |

- Nur Finanzmodell, exakt gleicher Stichtag, gleiche Währung, Eigenkapital auf 0,5 % gleich dem gespeicherten Abschluss.
- Das Modell („financial“) stammt aus der Universumszeile der Pipeline. Die App prüft nur die Angabe im Block, weil ihr beim Lesen des Abschlusses der Sektor noch fehlen kann.
- Mehrere Aktiengattungen: zuerst die Aktienzahl (`buchwert_gattungen_v1`), dann die Kürzung.
- Der Block wird erst dem endgültigen Abschluss zugeordnet. So bekommen ihn auch Titel mit behaltenem Abschluss, bei denen Yahoo die Umsatzzeile nicht mehr liefert (z. B. Barclays).
- Fehlt die Zeile in einem Abruf, gilt der Block desselben Abschlusses mit altem Abrufzeitpunkt weiter.
- **Rendite:** Gewinnanteil aus dem EPS, sonst aus derselben Quelle (0 bis 20 %, Gewinn auf 2 % gleich), geteilt durch das Stammkapital. Ohne belegten Anteil (Ares, Invesco) bleibt die Rendite beim gesamten Eigenkapital, sonst stünde der ganze Gewinn über dem gekürzten Kapital.

**Fehler im ersten Probelauf:** Bei BNP, Commerzbank, BAWAG, Legal & General und Unipol zeigt das EPS keine Lücke. Dort war nur das Eigenkapital gekürzt, die Rendite also zu hoch. Mit dem Gewinnanteil der Quelle sinkt der Fair Value der Commerzbank jetzt um 5,1 %, der von BNP um 2,0 % (vorher +4,3 %).

**Probelauf (1.342 Titel, gegen denselben Stand ohne Regel):** Die Regel wirkt bei 61 Titeln. Investec rechnet weiter mit dem Geschäftsbericht. Der Buchwert je Aktie sinkt im Median um 9 %, das KBV steigt um 10 %.

- 43 Fair Values, 17 davon über 1 %: von −5,1 % (Commerzbank) bis +5,3 % (Nordnet)
- 43 Gesamtnoten, −2 bis +6 (Goldman Sachs, Ares); 23 dieser Titel ändern sich nur über Vergleichsfirmen
- 2 Urteile meiden → beobachten: Erste Group und Orix, beide 49 → 51. Orix nur über Vergleichsfirmen
- Risikoscore: 4 Titel um je 1 Punkt. Im Probelauf fehlen Branchenprüfung und Marktvergleich, die Kapitaldaten der Banken wirken also nicht mit

**Verzerrung:** Die Fair Values ändern sich wenig, weil Buchwert und Rendite gegenläufig wirken (weniger Buchwert, höhere Rendite). Banken ohne getrennte Angabe wirken gegenüber den gekürzten weiter etwas zu billig.

**Grenzen:**
- Bei 26 Finanzwerten zeigt der Gewinn eine Lücke, das Eigenkapital ist aber nicht getrennt (z. B. Capital One, PNC, MetLife, Santander, BBVA, Crédit Agricole). Sie bleiben unverändert.
- „Other Equity Interest“ heißt nicht eindeutig AT1; die Höhe der Ausschüttung ist ein Beleg, kein Nachweis im Bericht.
- Die KBV-Reihe früherer Jahre in den Kennzahlen je Aktie rechnet weiter mit dem gesamten Eigenkapital und ist mit dem heutigen KBV dieser Titel nicht direkt vergleichbar.
- Die Regel wirkt erst, wenn `fundamentals-daily` den jeweiligen Titel neu abgerufen hat.

## US-Titel: Jahresumsatz aus ROIC statt Teilumsatz der SEC (`umsatz_roic_jahr_v1`, 29.12.2026, P97)

Weicht der SEC-Umsatz um mehr als 10 % vom ROIC-Jahreswert ab, gilt der ROIC-Wert, wenn vier ROIC-Quartale den Jahresumsatz (1 %) und den SEC-Gewinn (0,1 %) treffen und Yahoo mindestens zwei Quartale bestätigt (2 %). Entscheidung des Nutzers.

**Probelauf (1.342 Titel):** 8 Titel mit neuem Umsatz, 3 Fair Values (Altria 69,98 → 73,44, Republic Services 152,69 → 156,97, Hasbro 65,93 → 58,76), 5 Gesamtnoten (Camden −5, M&T −3, drei Titel +1), kein Urteil. Regeln, Verzerrung und Grenzen: `fundamental_export/UMSATZ_ROIC.md`.

## Kennzahlen je Aktie: Stimmigkeit je Jahr (`jahr_stimmig_v1`, 29.12.2026, P98)

**Anlass:** Die nächtliche Prüfung fand falsche KGV und KBV früherer Jahre (Berkshire B: KBV 0,001; FirstEnergy: KGV 102). Entscheidung des Nutzers: KBV mit belegter Aktienbasis berichtigen, KGV ersetzen oder offen lassen.

**Messung (1.339 Titel, 11.833 Jahre):** EPS × Aktien ÷ Gewinn weicht um mehr als Faktor 1,6 ab bei
- KBV: 55 sichtbaren Jahren (24 Titel), weil die Aktienzahl nicht zur notierten Aktie gehört
- KGV: 35 sichtbaren Jahren (23 Titel), weil das EPS widerspricht und keine Quelle es belegt
- 52 weiteren Jahren (42 Titel), die 10-K, SEC-Abgleich oder Abschluss belegen (Vorzugsdividenden, Minderheiten). Sie bleiben.

**Regel der App** (`kennzahlen-je-aktie.ts`), vom jüngsten zum ältesten Jahr. Maßstab ist die Aktienzahl des Folgejahres, im jüngsten Jahr die heutige Aktienzahl aller Gattungen:

| Fall | Ergebnis |
|---|---|
| Aktienzahl daneben, Gewinn ÷ EPS trifft den Maßstab (0,8 bis 1,25) | KBV mit Gewinn ÷ EPS als Aktienzahl, gekennzeichnet |
| Aktienzahl passt, EPS belegt | unverändert |
| Aktienzahl passt, EPS unbelegt | SEC-, EDINET- oder Abschlusswert, wenn er Gewinn ÷ Aktien trifft (0,8 bis 1,25); sonst EPS und KGV offen |
| nichts passt oder kein Maßstab | KBV offen, unbelegtes EPS offen |

**Drei Fehler in der eigenen Pipeline, mitbehoben:**
1. **Abgleich mit SEC und EDINET:** Ein einziges abweichendes Yahoo-Jahr verwarf alle älteren Jahre (40 SEC-, 21 EDINET-Titel). Jetzt blockiert ein Jahr nur noch, wenn die Abweichung über 25 % liegt und der Yahoo-Wert zu Gewinn ÷ Aktien passt oder der Behördenwert nicht (`ps_abgleich`). Honeywell und DuPont (andere Aktienbasis) bleiben verworfen.
2. **Abspaltungen** (`abspaltung_stichtag_v1`): Yahoo führt sie als Split und bereinigt auch die Kurse. Der 10-K rechnet dafür nie zurück. Die Umrechnung ließ den Faktor weg, sobald der letzte 10-K nach der Abspaltung kam (eBay 2013: EPS 2,18 statt 0,92 $, KGV 10,6 statt 25). Jetzt gilt er für jeden Stichtag davor. Bei 50 von 436 SEC-Titeln springt der Faktor um ein krummes Verhältnis; dort können zwei bis drei Jahre betroffen sein.
3. **Krumme, aber echte Zusammenlegungen** (Willis Towers Watson 0,3775) erkennt `split_zurueckgerechnet` an Stichtagen, die vor und nach dem Datum gemeldet wurden.

**Probelauf (1.342 Titel, heutige Daten, ohne neuen SEC-Abruf):** KBV in 46 Jahren (17 Titel) berichtigt und in 16 Jahren (9 Titel) offen, KGV in 3 Jahren berichtigt und in 32 Jahren (22 Titel) offen. Berkshire B 2025 0,001 → 1,51, HSBC 6,80 → 1,47, BP 10,07 → 1,76, Lindt PS 0,54 → 5,42, FirstEnergy 2025 KGV 101,8 → 25,4.
SEC-Jahre ohne die neue Kennzeichnung behalten ein KBV nur bei groben Meldefehlern (Aktienzahl unter 20 % des Maßstabs); Boeing, eBay, Everest, Motorola und NiSource bleiben bis zum nächsten `fundamentals-daily` offen. Die Wirkung der Pipeline-Teile ist hier nicht messbar, weil `SEC_USER_AGENT` nur im Workflow liegt.

**Verzerrung:** Die Regel nimmt meist zu hohe KGV weg und hebt zu niedrige KBV an. Sie macht also keinen Titel günstiger, als belegt ist. Einige richtige Werte bleiben offen, wenn Gewinn und EPS verschieden abgegrenzt sind (Sparebanken Norge, vermutlich LEG und Safran).

**Grenzen:** Schwellen gesetzt, nicht kalibriert. Abweichungen unter Faktor 1,6 bleiben unentdeckt. Yahoo rechnet das EPS der letzten vier Jahre bei Abspaltungen nicht zurück, den Kurs schon; behoben mit P100, siehe nächster Abschnitt. Nur Anzeige: kein Einfluss auf Fair Value, Score oder Urteil.

## Kennzahlen je Aktie: letzte Jahre vor einer Abspaltung (P100, 29.12.2026)

**Anlass:** Yahoo rechnet eine Abspaltung aus dem alten Kurs heraus, aus Gewinn je Aktie und Aktienzahl aber nicht. KGV und KBV dieser Jahre waren um den Abspaltungsfaktor zu niedrig. Gemessen: 17 US-Titel, KBV in 46 Jahren, KGV in 37 Jahren bei 14 Titeln. Beispiel Becton Dickinson 2022: KGV 29,8 statt 37,9.

**Regel `abspaltung_yahoo_v1`** (Entscheidung des Nutzers: auch den angezeigten Gewinn je Aktie umrechnen):

| Schritt | Wo | Inhalt |
|---|---|---|
| Beleg | Pipeline | SEC-Gewinn je Aktie auf Kursbasis × Faktor trifft das Yahoo-EPS auf 2 % und besser als ohne Faktor |
| Beleg ohne Yahoo-EPS | Pipeline | SEC-Gewinn je Aktie × Faktor trifft Gewinn ÷ Aktienzahl auf 10 % und besser als ohne Faktor |
| Nachbarjahr | Pipeline | Ein Beleg gilt für andere Jahre, wenn er alle krummen Bereinigungen dieser Jahre umfasst |
| Zusammenlegung im selben Schritt | Pipeline | Ganzzahliges Vielfaches (Honeywell 2:1), nur mit zwei Belegjahren |
| Kennzeichnung | Pipeline | `abspaltung` je Jahr mit Faktor, Ereignissen und Beleg; Rohwerte bleiben unverändert |
| Umrechnung | App | prüft Faktor, Daten und Beleg erneut, dann EPS ÷ Faktor und Aktienzahl × Faktor; kursiv, gemeldeter Wert im Hinweis |

Eine ungültige Angabe lässt Gewinn je Aktie, KGV und KBV des Jahres offen. Der Abgleich mit der SEC rechnet mit demselben Faktor. Dadurch gelten Titel wie Becton Dickinson und FedEx nicht mehr als abweichend und können ältere SEC-Jahre zurückbekommen.

**Probelauf (29.12.2026):** 44 Jahre bei 16 Titeln umgerechnet, andere Jahre dieser Titel unverändert. SEC-Dokumente liegen lokal nicht vor. Grundlage waren die gespeicherten SEC-Abgleichswerte, bei Honeywell ist das zweite Belegjahr angenommen. Maßgeblich ist der nächste Lauf von `fundamentals-daily`.

**Verzerrung:** Vorher sahen Titel nach einer Abspaltung in früheren Jahren zu billig aus. Die Umrechnung nimmt diesen Vorteil weg.

**Grenzen:**
- Berichtigt am 30.12.: Western Digital 2023 und 2024 sind umgerechnet (KBV 1,03 und 2,35 statt 0,78 und 1,78). Der Probelauf hatte keinen Beleg; `fundamentals-daily` vom 29.12. fand ihn in der SEC-Meldung zu 2023. Insgesamt 46 Jahre bei 17 Titeln.
- Nur US-Titel mit SEC-Abschluss in USD. Unklar bleiben Prosus 2023 und Galp 2023; bei 9 weiteren Titeln ist das EPS erkennbar schon umgerechnet.
- Der umgerechnete Gewinn enthält noch das abgespaltene Geschäft, der Kurs vor der Abspaltung auch.
- Nur Anzeige und Lynch-Prüfung. Kein Einfluss auf Fair Value, Scores und Urteile.

## Eigenkapital aus der Yahoo-Jahresreihe (P103, 30.12.2026)

Bei 25 US-Titeln nennt die SEC-Datenschnittstelle kein Eigenkapital; KBV, Eigenkapitalrendite und Buchwertmethode fehlten. Es kommt jetzt gekennzeichnet aus der Yahoo-Jahresreihe, wenn Jahresgewinn, Währung und Stichtag passen. CaixaBank bekommt so den Gewinn je Aktie. 5 Fair Values, 3 Urteile, 68 Gesamtnoten. Regeln, Zahlen und Grenzen: `fundamental_export/JAHRESREIHE_ERSATZ.md`.

## Cash-Conversion aus Yahoo bei abweichenden Investitionen (capex_abgleich_v1, P95, 30.12.2026, Entscheidung des Nutzers)

**Befund:** ROIC (`cf_cap_expenditures`) weicht bei 36 von 1.173 Titeln mit beiden Quellen in mindestens einem Jahr um mehr als 10 % des operativen Cashflows von Yahoo ab, 27-mal nach unten, 11-mal nach oben (2-mal beides).
- **Zu niedrig:** ROIC nennt oft nur einen Restposten. NiSource 2025: ROIC 373, SEC 2.782 (nur Sachanlagen), Yahoo 3.156 Mio. $.
- **Zu hoch:** einzelne Jahre genau verdoppelt (RWE, SSAB, Dassault Aviation). Der Wert steht so bei ROIC, kein Fehler im eigenen Code.
- **Gegenprobe mit der SEC (10 Jahre):** 8-mal liegt Yahoo näher, 2-mal ROIC (Akamai, EchoStar). Die SEC-Zahl enthält aber nur Sachanlagen.

| Punkt | Regel |
|---|---|
| Vergleich | gleiches Geschäftsjahr, gleiche Währung, Jahre der ROIC-Conversion |
| Grenze | Abweichung über 10 % des operativen Cashflows von Yahoo (`CAPEX_ABWEICHUNG`), beide Richtungen |
| Folge | die ganze Yahoo-Reihe zählt, keine Mischung (`yahoo_capex_abgleich`) |
| Yahoo ohne drei Jahre | Conversion und gemeldeter freier Cashflow offen (`capex_konflikt`) |
| Kennzeichnung | Jahr und beide Werte in `cash_conversion_source` |

Die Pipeline speichert dafür die Investitionen je Jahr (`cashConversion.periods[].capex`). Ohne sie gilt die Regel nicht; sie wirkt erst, wenn `daily-risk` und danach der Precompute gelaufen sind.

**Wirkung (Probelauf, Eingaben vom 30.12., 04:27 UTC, 1.342 Titel):** 29 Titel nutzen die Yahoo-Reihe, 9 Fair Values, 3 Urteile, keine Gesamtnote.

| Titel | Fair Value | Urteil |
|---|---|---|
| AEP | 148,80 → 109,32 | beobachten → meiden |
| Ralph Lauren | 389,24 → 341,71 | beobachten → meiden |
| Insulet | 198,83 → 204,50 | kauf → beobachten |
| CMS Energy | 69,38 → 56,51 | unverändert |
| NiSource | 54,52 → 47,12 | unverändert |
| NRG | 73,59 → 100,68 | unverändert |
| Ryohin Keikaku | 3.949,85 → 4.303,93 | unverändert |
| Akamai | 81,66 → 80,68 | unverändert |
| Interpump | 27,07 → 28,07 | unverändert |

**Verzerrung:** Zu niedrige Investitionen ließen vor allem Versorger zu gut aussehen. Bei NRG, Insulet und Interpump steigt der Fair Value, obwohl der DCF fällt (NRG 47,15 → 29,25 $): Der niedrigere DCF gilt eher als Ausreißer und zählt weniger (NRG Gewicht 0,37 → 0,03). Das ist die bekannte Grenze der Ausreißer-Gewichtung (P63), sie lässt diese drei Titel besser aussehen.

**Grenzen:**
- Die 10 % sind gesetzt, nicht kalibriert (bei 5 % 43 Titel, bei 20 % 29).
- Yahoo reicht meist nur 4 statt 5 Jahre zurück.
- Titel ohne gemeinsames Jahr in gleicher Währung bleiben ungeprüft.
- Der Risikoscore rechnet seinen freien Cashflow je Bilanzsumme weiter mit den ROIC-Investitionen (nicht geändert).

## Finanzwerte auf Basis der letzten vier Quartale (vier_quartale_finanz_v1, P105, 30.12.2026, Entscheidung des Nutzers)

**Befund:** 238 Finanzwerte mit Fair Value rechneten mit dem Jahresabschluss, meist weil die Quartalsregel (`vier_quartale_v1`, P60) ein EBIT verlangt, das Banken und Versicherer nicht melden.

| Punkt | Regel |
|---|---|
| Wann | Finanzmodell, und die allgemeine Regel konnte nicht prüfen. Hat sie einen Einmaleffekt erkannt, gibt es keine zweite Chance. |
| Umgestellt | Gewinn, Gewinn je Aktie, Eigenkapitalrendite; Umsatz und Nettomarge nur, wenn die Vorjahresquartale den Jahresumsatz auf 3 % treffen |
| Bleibt | Buchwert, Bilanz, Wachstum |
| Verhältnis | letzte vier Quartale ÷ vier Vorjahresquartale aus derselben Quelle (ROIC, sonst Yahoo mit ROIC-Ergänzung). Eine andere Abgrenzung, etwa Vorzugsdividenden, kürzt sich so weitgehend. |
| Abgleich | Gewinn der Vorjahresquartale trifft den Abschluss auf 5 %; Aktienzahl des letzten Quartals auf 10 % belegt |
| Ausreißerquartal | kein Verlust, keines über dem Doppelten des Medians (`VQ_FINANZ_AUSREISSER`) |
| Konsens | ab 25 % Gewinnänderung (`VQ_FINANZ_KONSENS_AB`) muss der neue Gewinn je Aktie näher am geprüften Konsens liegen als der alte |
| REITs | bleiben beim Abschluss, ihr Gewinn enthält Verkaufserlöse |
| Gegenlauf-Schutz | wie P60 |

**Wirkung (Probelauf, Eingaben vom 30.12., 04:27 UTC, gegen den Stand mit P95):** 110 Titel umgestellt (USA 41, Japan 16, Europa und übrige 53).

| Messgröße | Ergebnis |
|---|---:|
| Fair Value über 5 % / 10 % / 25 % anders | 73 / 41 / 4 |
| über 5 % höher / tiefer | 65 / 8 |
| Urteile | 9 × „meiden“ → „beobachten“, Alpha Bank umgekehrt |
| Gesamtnoten geändert / um mindestens 3 Punkte | 102 / 39 |
| Methoden enger / weiter beisammen | 76 / 19 |

Beispiele: Capital One 170,99 → 222,69, Citigroup 87,32 → 106,55, Goldman Sachs 729,71 → 881,13, Lloyds 0,85 → 1,02, Bank Pekao 307,68 → 281,85.

**Verglichene Varianten:** ohne Schutz 123 Titel und 14 Urteile, nur mit Ausreißerschutz 114 und 12. Der Konsens hält unter anderem XTB zurück (sonst 116,91 → 196,29).

**Beleg:** Bei 77 von 110 Titeln lagen die vier Quartale vor dem jüngsten näher am jüngsten Quartalsgewinn als der Abschluss (33-mal umgekehrt), Fehler im Median 15,5 → 12,7 %. Dieselben Titel wurden mit dem jüngsten Quartal ausgewählt, der Vergleich ist also nicht unabhängig. Ob der Fair Value Kurse besser trifft, ist nicht belegt.

**Nicht umgestellt (Finanzwerte, häufigste Gründe):** keine Quartalszahlen 40; REIT 29; Quartal fehlt 16; von der allgemeinen Regel als Einmaleffekt erkannt 14; Gewinn schon bereinigt 9; noch kein neues Quartal 8.

**Verzerrung:** Nach steigenden Gewinnen hebt die Umstellung mehr Fair Values, als sie senkt: Das mittlere Potenzial der 110 Titel geht von −2,0 auf +5,5 %. Zykliker bleiben beim Abschluss und bekommen diesen Auftrieb nicht. Fallen die Bankgewinne, wirkt es umgekehrt.

**Grenzen:** Schwellen gesetzt, nicht kalibriert. Die Eigenkapitalrendite teilt den neuen Gewinn durch das Eigenkapital des Abschlusses und ist bei stark wachsendem Eigenkapital etwas zu hoch.

## Geschäftsjahr aus dem Originalbericht (30.12.2026, P106, `jahr_bericht_v1`)

Bei SanDisk ergänzt das Geschäftsjahr 2022 aus dem S-1 die Zyklusreihe. Fair Value offen → 54,31 $, Urteil „meiden“; kein anderer Titel ändert sich. Regel, Beleg und Grenzen: `fundamental_export/JAHR_BERICHT.md`.

## Freier Cashflow vor Zinsen mit Yahoo-Investitionen (fcff_abgleich_v1, P107, 30.12.2026, Entscheidung des Nutzers)

**Anlass:** `capex_abgleich_v1` (P95) und `fcf_capex_nachweis_v1` schützen nur den DCF. Die FCF-Rendite (Kategorie Bewertung der Gesamtnote) und der Cashflow-Puffer im Risikoscore nutzten den FCFF von ROIC ungeprüft. Fehler im eigenen Code.

**Befund:** Bei 35 von 1.105 prüfbaren Titeln stecken im FCFF andere Investitionen, als Yahoo für denselben Stichtag meldet. Bei den meisten fehlen sie ganz.

| Punkt | Festlegung |
|---|---|
| Rückrechnung | operativer Cashflow + Zinsaufwand × (1 − Steuersatz) − FCFF |
| Auslöser | Abstand zu Yahoo über 10 % des operativen Cashflows |
| Folge | FCFF mit den Yahoo-Investitionen, in beide Richtungen, Vermerk `fcff_abgleich` mit Quell- und neuem Wert |
| Voraussetzung | gleicher Stichtag, gleiche Währung, operativer Cashflow auf 1 % gleich, Rest durch das ROIC-Feld erklärbar |

**Wirkung (Probelauf, 1.342 Titel, Eingaben vom 30.12., 04:27 UTC, gegen main):**

| Messgröße | Ergebnis |
|---|---|
| FCFF sinkt / steigt | 32 / 3 (Dassault Aviation, DSM-Firmenich, RWE) |
| Gesamtnoten | 67, davon 12 um mindestens 3 Punkte (Stora Enso 44 → 36, AEP 55 → 49, Shell 69 → 63) |
| Fair Values | AEP 109,32 → 119,84, NiSource 47,12 → 46,75 |
| Urteile | NiSource und Intesa „beobachten“ → „meiden“ |
| Risikoscore | 26 höher, keiner tiefer |

**Gegenprobe:** Bei 300 von 317 US-Titeln mit SEC-Zahl liegen die Yahoo-Investitionen innerhalb von 10 % des operativen Cashflows. Von 13 betroffenen Titeln passen 11 genau. NiSource: SEC 2.782, Yahoo 3.156 Mio. $. AEP: Unsere SEC-Reihe führt nur den Zukauf von Anlagen (3.453 Mio. $), Yahoo Bau und Zukauf (12.036 Mio. $).

**Nebenwirkung:** Der Fair Value von AEP steigt, obwohl der Cashflow fällt. Das begründete KGV sinkt und zählt als Ausreißer weniger (wie P63).

**Verzerrung und Grenzen:** siehe `RISIKOSCORE.md` der App, Version 0.21. 58 Titel ohne Beleg behalten den ROIC-Wert. Das Feld `fcff_margin` der Universumsdatei zeigte bis 01.01.2027 weiter den Quellenwert (seitdem `cashflow_marge_v1`, P109).

## Kleinere Umsatzerwartung statt vergangenes Wachstum (wachstum_erwartung_v1, P112, 31.12.2026, Entscheidung des Nutzers: Variante A)

**Anlass:** Der Fair Value schrieb das Umsatzwachstum der letzten drei Geschäftsjahre fort, auch wenn Analysten deutlich weniger erwarten. Novo Nordisk rechnete mit 15,4 % pro Jahr, erwartet werden 1,2 %. Bei Swisscom kamen 16,6 % aus einer Übernahme, erwartet werden −1,3 %.

**Regel (`wachstum-erwartung.ts`, gewählt einmal in `evaluateStock`):**

| Punkt | Festlegung |
|---|---|
| Wachstum | das kleinere aus Dreijahresumsatz (`umsatz_3j_v1`) und Umsatzkonsens für die zwei nächsten Geschäftsjahre, je Jahr |
| Wirkung auf | erste DCF-Phase, Wachstumsstufe des fairen KGV, Spreizung der Szenarien |
| Unverändert | Endwachstum, Modellwahl, Phase, 12M-Zuschlag |
| Prüfung | wie `umsatz_prognose_v1`: höchstens 7 Tage alt, Währung des Abschlusses, anschließende Geschäftsjahre, Vorjahresumsatz höchstens 3 % neben dem Abschluss |
| Nicht prüfbar | Dreijahreswachstum wie bisher, Grund in `fv_wachstum_erwartung` |
| Yen-Ausnahme der Anzeige | galt hier bis 31.12.2026 nicht: Der Vorjahreswert der Quelle ist dort falsch. Seit 01.01.2027 zählt die Erwartung auch dort, siehe `umsatzbasis_abschluss_v1` (P120) |
| Schutz | Steigt der Fair Value durch die kleinere Zahl, gilt das Dreijahreswachstum |

**Warum der Schutz:** In der Vormessung stiegen 17 Fair Values, obwohl das Wachstum sank (Tyson 40,22 → 47,77). Die Ursache ist bei allen 17 dieselbe: Ohne Kursgrenzen sinkt der Wert überall (Tyson 30,00 → 28,19). Eine eigene Methode fällt weiter unter den Kurs und verliert Gewicht, dadurch zählt das höhere Analystenziel mehr. Dieselbe Hausregel gilt schon für Zyklusmitte (`zyklus_mitte_v1`) und Rückgang (`rueckgang_schutz_v1`).

**Wirkung (Probelauf, 1.342 Titel, Eingaben vom 31.12., 04:19 UTC, gegen main):**

| Messgröße | Ergebnis |
|---|---|
| Erwartung prüfbar | 923; 419 nicht (188 messen den Umsatz anders, 185 mit falschem Yen-Vorjahr, 46 sonstige) |
| Erwartung kleiner | 354, davon 338 angewandt und 16 durch den Schutz ausgesetzt |
| Fair Values | 197 tiefer, keiner höher, keiner offen; 97 um mindestens 5 %, 48 um mindestens 10 %, Median −4,9 % |
| Größte Änderungen | Swisscom −33 %, Novo Nordisk −27 %, FDJ United −25 %, Boston Scientific −24 % |
| Urteile | 23: 8 „kauf“ → „beobachten“, 15 „beobachten“ → „meiden“ |
| Gesamtnoten | keine; Quantum bei 181 Titeln, davon 55 um mindestens 3 Punkte |
| Risikoscore | 58 Titel (Bewertungsrisiko): 53 höher, 5 tiefer, höchstens 4 Punkte (HONA 15 → 11, weil die Szenarien enger liegen) |

Bei 122 der 338 Titel mit Fair Value ändert sich nichts: Zykliker rechnen ohne Wachstum, oder der Wert bleibt in derselben Stufe. Reddit bleibt bei 192,02 $, weil auch die Erwartung von 39,9 % über der obersten KGV-Stufe (35 %) und dem DCF-Deckel liegt.

**Verzerrung:** Die Regel senkt nur. Titel ohne prüfbare Erwartung behalten das vergangene Wachstum und sehen im Vergleich besser aus: 216 der 419 sind japanische Titel, dazu viele Finanzwerte. Höhere Erwartungen zählen bewusst nicht (Vorsicht, nicht gemessen).

**Grenzen:**
- Bei Abspaltungen zeigt die Erwartung den Umbau, kein Wachstum (Honeywell −46 % im ersten Jahr). 23 Titel haben einen Rückgang über 10 % in einem der beiden Jahre; nur bei Siemens und Textron ändert das den Fair Value. Der DCF rechnet nie unter −3 %.
- Die KGV-Stufen sind Sprünge: Eine kleine Änderung des Konsens kann eine Stufe kosten.
- Ob der Fair Value dadurch Kurse besser trifft, ist nicht belegt. Der Vorwärtstest führt die Reihe unter neuer Kennung.

## Belegte Schulden statt reiner Leasingwerte (schulden_bericht_v1, P118, 31.12.2026, Entscheidung des Nutzers)

**Anlass:** Yahoo und ROIC melden bei einigen Titeln nur die Leasingverbindlichkeiten als Gesamtschulden. Beide Quellen haben denselben Fehler, deshalb erkennt ihn die Prüfung `nettoschulden_pruefung_v1` nicht. Der Unternehmenswert je Aktie war dadurch zu hoch.

**Geprüft:** 18 auffällige Titel (Nettoschulden = −Kasse), davon 15 von Hand gegen Unternehmenszahlen und drei weitere mit demselben Muster. 7 sind falsch, 10 richtig, DeNA ist offen.

| Titel | Stichtag | Anbieter | Konzernbilanz (mit Leasing) | Fair Value |
|---|---|---|---|---|
| Orange | 31.12.2025 | 7.522 Mio. € | 45.517 Mio. € | 20,19 → 15,89 € (−21 %), „beobachten“ → „meiden“ |
| Swisscom | 31.12.2025 | 3.729 Mio. CHF | 16.718 Mio. CHF | 494,80 → 476,35 CHF |
| Carrefour | 31.12.2025 | 5.259 Mio. € | 15.592 Mio. € | 21,77 → 22,08 € |
| Siemens Healthineers | 30.09.2026 | 866 Mio. € | 14.741 Mio. € | 46,26 → 44,66 € |
| Galenica | 31.12.2025 | 244 Mio. CHF | 1.061 Mio. CHF | 69,74 → 67,60 CHF |
| Bechtle | 31.12.2025 | 250 Mio. € | 723 Mio. € | 31,76 → 31,42 € |

**Regel (`fundamental_export/schulden_bericht.json`, `schulden.py`):** Notierung, ISIN, Währung und Stichtag müssen passen, die Posten müssen die Summe ergeben, Quelle, Prüfsumme und Seite sind Pflicht. Der Ersatz gilt nur, solange der Anbieter genau den geprüften falschen Wert liefert (Toleranz 0,1 %). Korrigiert der Anbieter seinen Wert oder kommt ein neuer Abschluss, gilt wieder der Anbieter. Die App prüft beim Lesen erneut, auch gegen die Gesamtverbindlichkeiten; ein ungültiger Beleg lässt die Schulden offen.

**Abgrenzung:** Bilanzwerte ohne Abzug von Wertpapieren und Derivaten, wie bei allen anderen Titeln (Schulden − Kasse). Die gemeldeten Nettoschulden liegen deshalb tiefer: Orange 30,0 Mrd. € mit Leasing gegen 33,4 Mrd. € hier, Swisscom 15,6 gegen 16,5 Mrd. CHF.

**Wirkung (Probelauf, 1.342 Titel, Eingaben vom 31.12.):** 14 Fair Values: die 6 Titel und 8 Vergleichstitel, deren Branchenmedian sich verschiebt (höchstens 1,5 %). 2 Urteile: Orange „beobachten“ → „meiden“, Cencora „meiden“ → „beobachten“ (362,36 → 366,00 $). Risikoscore: Swisscom 7 → 11, Carrefour 25 → 27, Healthineers und Galenica je +1.

**Nebenwirkung:** Der Fair Value von Carrefour steigt um 1,4 %, obwohl die Schulden höher sind. EV/EBITDA fällt von 39,44 auf 30,67 €. Das begründete KGV sinkt von 4,23 auf 3,99 € und fällt als Ausreißer ganz weg, dadurch zählt EV/EBITDA doppelt so stark. Das Urteil bleibt „meiden“.

**Warnung (`schulden_verdacht_v1`, nur Hinweis, `scoreContribution: 0`):** Laut ROIC entsprechen die Nettoschulden der Kasse, und die Zinsen liegen bei mindestens 5 % der Schulden und 3 % des EBITDA. Die Grenzen sind gesetzt, nicht kalibriert. Ohne Finanzwerte trifft sie 4 weitere Titel: Honeywell Aerospace, GEA, Inditex und Nexon. GEA ist geprüft richtig (Zinsen aus anderen Posten), Inditex und Nexon sind nicht geprüft.

**Grenzen:**
- Honeywell Aerospace bleibt unkorrigiert: Der Anbieterwert stimmt zum 31.12.2025, die Anleihen (rund 16 Mrd. $) kamen erst 2026. Die Regel ersetzt nur Werte zum selben Stichtag. Die Warnung erscheint. Im Versuch mit den neuen Schulden sank der Fair Value von 127,43 auf 121,25 $.
- Titel mit niedrigen Zinsen erkennt die Warnung nicht (Healthineers).
- Die Einträge müssen nach dem nächsten Jahresabschluss neu geprüft werden (Ablauf 30.04.2027, Healthineers 30.12.2027).

## „kauf“ nur mit Rückhalt der Analysten (kauf_analystenziel_v1, P121, 31.12.2026, Entscheidung des Nutzers: Variante A)

**Anlass:** Frage des Nutzers, ob unser Fair Value zu hoch ist. Gemessen an 1.267 Titeln mit Fair Value liegt er im Median beim 0,89-Fachen des Kurses und beim 0,78-Fachen des Analystenziels, also nicht zu hoch. Bei den 40 „kauf“-Titeln sind es das 1,52-Fache des Kurses und das 1,31-Fache des Analystenziels. Die Kaufliste wählt die höchsten Fair Values aus und sammelt damit auch die größten Fehleinschätzungen. Firmenprobleme wie einen Patentablauf kennt das Modell nicht.

**Regel (`scanner-evaluation.ts`):** „kauf“ gilt nur, wenn das geprüfte Analystenziel (`analystTarget`, dasselbe wie im Fair Value) mindestens 10 % über dem Kurs liegt. Genau 10 % reicht. Fehlt das Ziel oder ist es unplausibel (unter dem 0,3- oder über dem 3,5-Fachen des Kurses), höchstens „beobachten“. Fair Value, Einstieg, Scores, „beobachten“ und „meiden“ bleiben unverändert. Die 10 % entsprechen dem Mindestabstand zum Fair Value; sie sind gesetzt, nicht kalibriert.

**Verglichene Varianten:**

| Variante | „kauf“ bleibt | Befund |
|---|---|---|
| A: Analystenziel mindestens 10 % über dem Kurs | 27 | gewählt |
| B: Einstieg aus dem Mittel von Fair Value und Ziel | 26 | Astellas bleibt „kauf“, weil ein sehr hoher Fair Value den Mittelwert trägt |
| C: Einstieg aus dem kleineren Wert | 10 | sehr streng |
| D: Fair Value höchstens 1,3-mal Ziel | 37 | kaum Wirkung |

**Wirkung (Probelauf, 1.342 Titel, Eingaben vom 31.12.):** 13 Titel wechseln von „kauf“ zu „beobachten“: Astellas, Shionogi, Allstate, Comcast, Evolution, Fox (beide Gattungen), Gen Digital, Novo Nordisk, Royal Unibrew, T. Rowe Price, Universal Health Services, Wolters Kluwer. „kauf“ 40 → 27. Kein Fair Value ändert sich, die Kennung bleibt `bewertung_25_01_2027`. Bei den verbleibenden Titeln liegt der Fair Value im Median beim 1,22-Fachen des Analystenziels.

**Messung:** Jede Zeile führt `kauf_analystenziel` mit Abstand und `nur_daran` (ohne die Hürde wäre es „kauf“). So lässt sich später prüfen, ob die ausgeschlossenen Titel schlechter liefen.

**Verzerrung und Grenzen:**
- Analystenziele sind selbst oft optimistisch und hängen dem Kurs nach. Die Hürde ist eine zweite Meinung, kein Beweis.
- 37 Titel ohne prüfbares Ziel können kein „kauf“ mehr werden. Betroffen ist heute nur die Fox-Aktie FOX. Das trifft vor allem wenig beobachtete Firmen und Zweitgattungen.
- Titel mit begeisterten Analysten sehen im Vergleich besser aus. Die übrigen Bedingungen (Einstieg, Qualität, Gegenprobe) gelten weiter.
- Ein Titel nahe 10 % kann mit dem Kurs täglich wechseln (FOXA 9,8 %).

## Einmalgewinne in den letzten vier Quartalen begrenzen (einmalgewinn_quartal_v1, P123, 31.12.2026, Entscheidung des Nutzers: Variante A mit Deckel, ohne Versorger)

**Anlass:** Boston Scientific meldete im 1. Quartal 2026 mehr Gewinn (1.341 Mio. $) als operatives Ergebnis (1.072 Mio. $). Seit `vier_quartale_v1` steckt so ein Einmalgewinn im Gewinn je Aktie des fairen KGV. Der bisherige Schutz greift erst, wenn der Gewinn sich um mehr als 25 % ändert und das EBIT ihn nicht trägt.

**Regel (`vier-quartale.ts`):** Liegt der Gewinn eines der vier Quartale über dem EBIT, zählt er höchstens mit dem Median aus Gewinn/EBIT der übrigen Quartale (Vorjahr und laufende).

| Bedingung | Schwelle | Grund |
|---|---|---|
| Vergleichsquartale mit positivem EBIT | mindestens 4 | sonst kein belastbarer Median |
| Median Gewinn/EBIT | unter 0,9 | darüber ist der hohe Gewinn dauerhaft (Zinserträge, Beteiligungen) |
| Überschuss | über 5 % des Gewinns der vier Quartale | kleine Schwankungen bleiben |
| Sektor | nicht Versorger | Gewinn schwankt mit Saison und Steuergutschriften (Alliant Energy −8,6 %) |
| Deckel | Fair Value darf nie steigen | sonst hoben Methodengewichte und Rückfall auf den Jahresabschluss 4 Fair Values an |

Die Schwellen sind gesetzt, nicht kalibriert. Die Begrenzung läuft nach den bisherigen Prüfungen der gemeldeten Werte. Sie ändert Gewinn, Gewinn je Aktie, Nettomarge und Eigenkapitalrendite, nicht Umsatz, EBIT oder EBITDA. `fv_basis.einmalgewinn` führt Quartal, gemeldeten Gewinn, EBIT, übliches Verhältnis, Abzug und den Fair Value ohne die Regel. Die App nennt sie unter „Berechnung und Datenqualität“ und übernimmt die Wahl des Scannerstands.

**Verglichene Varianten (vor Deckel und Ausnahme):**

| Variante | niedriger | höher | Befund |
|---|---|---|---|
| A: nur Einmalgewinne, ab 5 % | 27 | 4 | gewählt |
| B: auch Einmalverluste | 32 | 16 | hebt Werte ohne belegte Ursache (Hellenic Telecom +22 %) |
| C: nur Einmalgewinne, ab 10 % | 17 | 3 | verfehlt Isetan Mitsukoshi, Meta und Microsoft |

**Wirkung (Probelauf mit der gebauten Regel, 1.342 Titel, Eingaben vom 31.12., gegen P112 + P118 + P121):** 28 Titel begrenzt, 26 Fair Values niedriger, keiner höher, Median −8,3 %, 11 um mindestens 10 %. Urteile: Isetan Mitsukoshi kauf → beobachten; Netflix, Meta und Microsoft beobachten → meiden; CyberAgent beobachten → meiden nur über den Peer-Rang (Score 51 → 50). Boston Scientific 52,27 → 46,51 $. Der Deckel greift bei 4 Titeln, die Ausnahme für Versorger bei 2.

**Gegenprobe mit gemeldeten Beträgen (Websuche, Originalberichte nicht gelesen):** Microsoft 7,35 statt 7,58 Mrd. $ (OpenAI). Fair Value Regel gegen Rechnung mit dem gemeldeten Betrag: Netflix 61,05 / 60,70, Meta 673 / 667, Tokyo Electron 9.271 / 9.200, Mercari 4.028 / 4.178, Isetan 1.719 / 1.814, Boston Scientific 46,51 / 47,99 bis 51,22.

**Verzerrung und Grenzen:**
- Einmalverluste bleiben unkorrigiert. Solche Titel wirken weiter zu schwach, die Regel wirkt nur nach unten.
- Bei Boston Scientific ist sie eher zu streng, bei den meisten Titeln ist die Ursache nicht einzeln geprüft.
- Titel, die mit dem Jahresabschluss rechnen, bleiben unberührt, auch wenn ein Einmalgewinn im Abschluss steckt. Finanzwerte ohne EBIT haben ihre eigene Regel.

## Erwartetes Umsatzwachstum Jahr für Jahr (wachstum_pfad_v1, P124, 31.12.2026, Entscheidung des Nutzers: Variante 3)

**Anlass:** `wachstum_erwartung_v1` nutzt den Schnitt der zwei erwarteten Jahre. Bei Incyte sind das 10,8 % aus +17,8 % (2026) und +4,2 % (2027). Der Schnitt schreibt damit mehr Wachstum fort, als Analysten zuletzt erwarten.

**Regel (`wachstum-erwartung.ts`, `pfadWaehlen`):** Liegt das zweite erwartete Jahr unter dem bisher genutzten Wachstum, gilt:

| Teil | Rechnung |
|---|---|
| DCF, Jahr 1 und 2 | die beiden erwarteten Jahre einzeln, je Jahr höchstens das Dreijahreswachstum und die Obergrenze des Modells (16 %, Wachstumsfirmen 25 %) |
| DCF, Jahr 3 bis 10 | linear vom zweiten Jahr zum Endwachstum |
| faires KGV | Wachstum des zweiten Jahres |

| Ausnahme | Titel | Grund |
|---|---|---|
| Zykliker | 66 | ein schwaches Jahr gehört zum Zyklus |
| Finanzwerte | 42 | der Umsatz schwankt mit Zinsen und Märkten (Goldman Sachs fiele um 15 %) |
| Umsatzsprung: erstes Jahr mindestens 15 Punkte über dem Dreijahreswachstum | 11 | meist eine Übernahme, die Jahre sind nicht vergleichbar (Omnicom fiele um 27 %) |
| Deckel: Fair Value stiege | 47 | Methodengewichte verschieben sich |

Die Schwelle ist gesetzt, nicht kalibriert. Es gelten dieselben Prüfungen der Schätzung wie bei `wachstum_erwartung_v1`. `fv_wachstum_erwartung.pfad` führt beide Jahre, Wahl, Ausnahme und den Fair Value ohne die Regel; `dcf_inputs.g2` das zweite DCF-Jahr. Die App prüft den Pfad erneut und übernimmt die Wahl des Scannerstands.

**Verglichene Varianten (gleiche Ausnahmen):**

| Variante | niedriger | Median | Incyte (vorher 153,00 $) | Befund |
|---|---|---|---|---|
| 1: nur das zweite Jahr | 107 | −1,9 % | 133,02 $ | lässt das starke erste Jahr weg |
| 2: halb Schnitt, halb zweites Jahr | 107 | −1,0 % | 143,53 $ | ohne sachlichen Grund |
| 3: Jahr für Jahr | 84 | −1,6 % | 138,55 $ | gewählt |

**Wirkung (Probelauf mit der gebauten Regel, 1.342 Titel, Eingaben vom 31.12., gegen den Stand mit P123):** 103 Titel mit Jahrespfad, 84 Fair Values niedriger, keiner höher, Median −1,6 %, 1 um mindestens 10 % (Mycronic −10,6 %). Urteile: Boston Scientific und Mycronic beobachten → meiden. Incyte bleibt knapp auf kauf (Einstieg 113,61 $).

**Verzerrung und Grenzen:**
- Die Ausnahme für Umsatzsprünge trifft auch Firmen, die vermutlich aus eigener Kraft wachsen (Lam Research, Super Micro). Sie behalten das höhere Wachstum.
- Titel ohne prüfbare Schätzung behalten das Dreijahreswachstum, ebenso bis 31.12.2026 die meisten japanischen Titel (seit 01.01.2027 umgestellt, P120).
- Jahr 1 ist das laufende Geschäftsjahr. Rechnet der Titel mit den letzten vier Quartalen, steckt ein Teil dieses Wachstums schon in der Basis.
- Median aus Fair Value zu Kurs der Gruppe: 0,89 vorher, 0,88 nachher. Die Regel korrigiert Einzelfälle, kein allgemeines Problem. Patentabläufe kennt das Modell nicht.

## Mindestgewicht der eigenen Methoden (fv_mindestgewicht_v1 und kauf_eigenes_gewicht_v1, P116, 31.12.2026, Entscheidung des Nutzers: beide Stufen)

**Anlass:** `fv_nur_analyst_v1` (P59) lässt den Fair Value offen, wenn keine eigene Methode zählt. Mit einem winzigen Restgewicht griff das nicht. Mercedes: einzige eigene Methode Buchwert 192,76 € mit Gewicht 0,023 gegen Analystenziel 46,38 € mit 0,15. Der Fair Value stand bei 65,84 € und stieg mit dem Kurs. First Solar stand so auf kauf.

**Regel:** Maß ist der Anteil der eigenen Methoden am Gewicht im Kern (eigene Methoden plus Analystenziel, `eigenerAnteil`).

| Anteil | Folge | Titel |
|---|---|---|
| unter 1/3 | Fair Value offen, Urteil „Daten prüfen“ | 12 |
| 1/3 bis unter 1/2 | Fair Value bleibt, höchstens „beobachten“ | 13, keiner auf kauf |

Die Prüfung läuft auf dem Endergebnis, nach Schutzregeln, vier Quartalen und Wachstum. In einem früheren Versuch innerhalb der Rechnung wichen Arista, BESI und Carvana auf eine andere Grundlage aus, statt offen zu bleiben. Die App verwirft Scannerzeilen dieser Kennung, die der Regel widersprechen. Das Feld `kauf_eigenes_gewicht` führt Anteil und ob nur diese Hürde „kauf“ verhindert.

**Wirkung (Probelauf mit der gebauten Regel, 1.342 Titel, Eingaben vom 31.12., gegen den Stand mit P124):** offen sind First Solar, Mercedes-Benz, Arista, American Water, Rocket, CenterPoint, Huber+Suhner, Comet, Carvana, Ares, BESI und Technoprobe (vorher 9 meiden, 2 beobachten, 1 kauf). Alle übrigen Fair Values und Urteile sind unverändert; kauf 26 → 25.

**Verzerrung und Grenzen:**
- Beide Schwellen sind gesetzt, nicht kalibriert.
- Titel nahe der Schwelle können zwischen offen und Wert wechseln. In der Probe mit ±5 % Kurs betraf das 5 Titel, 3 davon wechseln schon ohne die Regel. First Solar hat bei 2 % höherem Kurs wieder einen Fair Value (347,98 $), das Urteil bleibt dann „beobachten“.
- Betroffen sind Titel, deren eigene Methoden weit vom Kurs liegen. Das sind teure Titel (9 auf meiden) und scheinbar billige (First Solar); offen heißt nicht neutral.

## Springende Fair Values (P115, 31.12.2026)

**Messung:** 18 Stände vom 25. bis 31.12., 1.342 Titel. 18 Titel sprangen um mehr als 8 % (oder zwischen Wert und offen) und kamen später zurück. Bei den meisten davon änderten sich nicht die Eingaben, sondern die Regeln.

Daten, die zeitweise fehlen:

| Titel | Ursache | Folge |
|---|---|---|
| 4506.T | ROIC-Tickersuche ohne Treffer oder ohne Antwort, alle ROIC-Daten fehlen | 3.214 → 1.476 JPY, beobachten → meiden |
| Genmab | Yahoo zeigt den Jahresgewinn nur zeitweise | 3.780 ↔ 4.343 DKK |
| Tritax Big Box, 3i | Yahoo zeigt das Geschäftsjahresende nur zeitweise, Prognose verworfen | Tritax: 1,92 £ ↔ offen |

Infineon (54,36 → 50,83 €) ist kein Ausfall: ROIC liefert das am 30.09. beendete Geschäftsjahr jetzt vollständig.

**Behoben (eigener Fehler, 4506.T):**
- `roic._get`: Bei Netzfehler, 408, 429 und 5xx zwei weitere Versuche nach 3 und 8 s, höchstens 40 je Lauf. Gescheiterte Abrufe stehen nach Grund gezählt im Protokoll.
- `export_cf.py`: Fehlt einer neuen Zeile ISIN oder Notierung, obwohl der letzte Stand beide belegt, bleibt dieser datierte Stand stehen (`export_status: retained`, höchstens 14 Tage). Die Titel stehen in `identity_lost`.

**Verzerrung und Grenzen:** Der behaltene Stand kann über oder unter dem neuen Wert liegen; bevorzugt wird keine Richtung. Die App übernimmt Stände nur bis 36 Stunden. Fehlt nur ein einzelner ROIC-Block (3 Titel in 19 Läufen: 9843.T, DLTR, 2432.T), helfen nur die weiteren Versuche. Warum ROIC am 31.12. nichts lieferte, steht nicht im Protokoll. Genmab und das Geschäftsjahresende: siehe Teil 2.

### Teil 2: Geschäftsjahresende und Genmab (31.12.2026, Entscheidung des Nutzers)

**Geschäftsjahresende aus dem Abschluss (`geschaeftsjahr_abschluss_v1`, `geschaeftsjahr_ersatz.py`):**

| Regel | Inhalt |
|---|---|
| Wann | Yahoo nennt weder das letzte noch das nächste Geschäftsjahresende. Ein einzelnes oder widersprüchliches Datum bleibt offen. |
| Grundlage | Jahresabschluss aus demselben Abruf oder in ihm bestätigt. Laufendes Jahr = Stichtag + 1 Jahr, nächstes = + 2 Jahre. |
| Nach dem Jahresende | Yahoo könnte schon weitergerückt sein. Nur mit Nachweis: Vorjahres-Ist der Schätzung auf 0,5 % gleich dem Abschluss, einem Stand bis zum Jahresende oder einem Stand, in dem Yahoo dieses Jahresende selbst nannte. |
| Kennzeichnung | `geschaeftsjahr_ersatz` im Block, Hinweis unter „Berechnung und Datenqualität“. `latest_fiscal_end` bleibt leer. Die App prüft alles erneut. |

Die 0,5 % sind gesetzt, nicht kalibriert.

**Genmab (`eps_geschaeftsbericht_v1` erweitert):** Fehlt der Jahresgewinn in der Datei, gilt ein Eintrag nur, wenn der belegte Umsatz auf 0,5 % gleich ist und Gewinn ÷ verwässerte Aktien auf 1 % zum EPS passt. Eingetragen aus dem Form 20-F 2025: Umsatz 3.720 Mio. $, Gewinn 963 Mio. $, verwässertes EPS 15,37 $, 62.691.630 Aktien. Die Bestätigung des gehaltenen Abschlusses (`yahoo_abschluss_bestaetigt_v1`) vergleicht diesen Gewinn mit Yahoo, wenn Yahoo einen nennt, sonst Eigenkapital und Bilanzsumme. So bleibt sie an beiden Arten von Tagen bestehen.

**Probelauf (1.342 Titel, Eingaben vom 31.12., 14:12 UTC):** 3 Titel mit Ersatzdatum (Tritax, Michelin, Archion), 1 mit Gewinn aus dem Bericht. 2 Fair Values ändern sich:

| Titel | vorher | nachher |
|---|---|---|
| Tritax Big Box | offen, Daten prüfen | 1,92 £, meiden |
| Genmab | 4.343 DKK, beobachten | 3.798 DKK, beobachten |

**Verzerrung und Grenzen:** Beide Änderungen beschönigen nicht: Tritax wird bewertbar und „meiden“, Genmab sinkt um 12,6 %. Liegt ein neues Jahres-Ist zufällig auf 0,5 % beim alten, bliebe ein Weiterrücken der Quelle unbemerkt. Läuft die Regel erstmals erst nach dem 01.01.2027, fehlt für Tritax der Stand bis zum Jahresende; dann bleibt der Titel offen, bis Yahoo das Datum wieder nennt oder der neue Abschluss da ist.

## Freier Cashflow bei Verlust oder Steuerertrag (fcff_abgeleitet_v1, P109, 31.12.2026, Entscheidung des Nutzers)

**Befund (Eingaben vom 31.12., 14:12 UTC, 1.342 Titel):** Der freie Cashflow vor Zinsen (FCFF) fehlt bei 117 Titeln, davon 94 normale Firmen und 23 Finanz- und Immobilienwerte. Bei 77 der 94 ist die Ursache ein Verlust vor Steuern oder ein negativer Steueraufwand: ROIC rechnet operativer Cashflow + Zinsaufwand × (1 − Steuersatz) − Investitionen und liefert ohne sinnvollen Steuersatz nichts. Die Kennzahlen-Tabelle leitete den Wert schon ab (`kennzahlen_luecken_v1`), Bewertung und Note nicht. Folge: Mit weniger als drei Bewertungskennzahlen zählt die Kategorie neutral. AMD hatte so Note 78 bei EV/EBITDA 117.

**Regel** (`fcffAbleitenJahr`, `src/lib/cash-conversion.ts`):

| Punkt | Inhalt |
|---|---|
| Wann | FCFF der jüngsten ROIC-Jahreszeile fehlt, und Ergebnis vor Steuern ≤ 0 oder Steueraufwand < 0 |
| Rechnung | operativer Cashflow + Zinsaufwand − Investitionen (Steuersatz 0) |
| Bestätigung | Yahoo nennt für denselben Stichtag und dieselbe Währung denselben operativen Cashflow (1 %) |
| Investitionen | ROIC; weicht der Wert um mehr als 10 % des operativen Cashflows ab oder fehlt er, Yahoo |
| Gegenprobe | Die Formel trifft jedes prüfbare Jahr mit eigenem ROIC-Wert auf 1 %, sonst offen |
| Zinsaufwand fehlt | nur, wenn 10 % Zins auf die Schulden höchstens 1 % des operativen Cashflows wären (Reddit, Astera Labs) |
| Nicht für | Banken, Versicherer, übrige Finanzwerte, Immobilienwerte |

Die Grenzen 10 % Zins und 1 % sind gesetzt, nicht kalibriert.

**Ausnahme Rakuten (ISIN JP3967200001):** bleibt offen. Im operativen Cashflow 2025 (424.093 Mio. JPY) stecken 1.420.349 Mio. JPY neue Kundeneinlagen der Rakuten Bank. Abgeleitet ergäbe das 30 % Cashflow-Rendite und Note 59 statt 38. Beleg: [Konzernabschluss 2025, Seite 17](https://global.rakuten.com/corp/investors/assets/doc/documents/25Q4tanshin_E.pdf), Prüfsumme im Code, geprüft am 31.12.2026, neu zu prüfen bis 31.12.2027. Nach Ablauf bleibt der Wert offen, damit die Einlagen nicht ungeprüft zählen.

**Wo der Wert zählt:** FCF-Rendite, faires KGV (Stabilität), Sicherheitsmarge (negativer Cashflow) und, ohne mehrjährige Cash-Conversion, DCF und Reverse DCF. Der Cashflow-Puffer im Risikoscore bleibt unverändert, er hat einen eigenen gekennzeichneten Ersatz. Kennzeichnung: Feld `fcff_abgeleitet`, Rechnung unter „Berechnung und Datenqualität“.

**Probelauf (gleiche Eingaben mit und ohne Regel):** 68 Titel mit abgeleitetem Wert, davon 15 negativ; bei 4 kommen die Investitionen von Yahoo. 16 Fair Values: 7 höher, 7 tiefer, 2 neu. Note bei 37 höher, 20 tiefer, 9 gleich. Weitere 115 Titel verschieben sich in der Note um höchstens 4 Punkte, weil sie im Branchenvergleich zählt.

| Titel | Fair Value | Urteil |
|---|---|---|
| Shiseido | offen → 2.797 JPY | Daten prüfen → meiden |
| Soitec | offen → 67,47 € | Daten prüfen → meiden |
| argenx | 1.093 → 1.117 € | meiden → beobachten |
| Renesas | 3.224 JPY, gleich | meiden → beobachten |
| Takeda | 5.560 → 6.944 JPY | meiden |
| Bayer | 70,00 → 58,03 € | meiden |
| Cellnex | 24,48 → 16,88 € | meiden |
| Viatris | 15,18 → 12,10 $ | meiden |
| Reddit | 185,29 → 170,21 $ | kauf |

**Verzerrung und Grenzen:** Die Regel wirkt in beide Richtungen; negative Werte zählen genauso. Wer Verluste später verrechnet, hat einen etwas zu hohen Wert, höchstens um Zinsaufwand × Steuersatz. Ein einzelnes Jahr kann durch Umlaufvermögen verzerrt sein; der DCF nutzt es nur, wenn keine mehrjährige Cash-Conversion vorliegt (Takeda, Bayer, Cellnex). Andere Mischkonzerne mit Bankgeschäft sind nicht einzeln geprüft; nach Rakuten ist die höchste abgeleitete Rendite 16 % (Centene). Offen bleiben 26 der 94 Firmen.

## Gelieferte ROIC-Jahre behalten (roic_jahr_bestand_v1, P125, 01.01.2027, Entscheidung des Nutzers)

**Anlass:** Seit dem 01.01.2027, 00:00 UTC, liefert ROIC das Geschäftsjahr 2021 nicht mehr, obwohl 2026 noch nicht vorliegt. Zyklusreihe und KGV-Band hatten dadurch 4 statt 5 Jahre. Der precompute lief über Mitternacht: 30 Titel ab Waters verloren ein Jahr, kein früher abgerufener. Das EV-Archiv (`roic_archiv`) half nicht, es enthält weder Margen noch KGV.

**Regel** (`roic_bestand.py`, Bestand in `daten/roic_bestand.json`):

| Punkt | Festlegung |
|---|---|
| Festhalten | jedes gelieferte Jahr mit Datum der letzten Lieferung; es wird nie gelöscht |
| Vorrang | ein geliefertes Jahr gilt immer vor dem Bestand |
| Ergänzen | nur direkt vor dem ältesten gelieferten Jahr, lückenlos, höchstens bis 5 Jahre (wie bisher) |
| Ende | mit dem neuen Geschäftsjahr sind es wieder 5 gelieferte Jahre, 2021 fällt aus der Rechnung und bleibt im Bestand |
| Identität | gleiche Notierung, ISIN, Währung und Berichtswährung, sonst offen |
| Ausfall | unter 3 gelieferten Jahren keine Ergänzung: Der Bestand verdeckt keinen Ausfall |
| Höchstalter | 550 Tage seit der letzten Lieferung, wie beim Jahresabschluss |
| Kennzeichnung | `cyclicality.history.bestand_jahre`, `bestand_methode`, `bestand_zuletzt`; an der KGV-Zeile `bestand` |

`hist_pe_median` wird nur neu gebildet, wenn der heutige Wert nachweislich aus denselben ROIC-Zeilen stammt oder fehlt.

**Jahreshistorie für die Cash-Conversion** (`cf_roic_history.json`): `history_backfill.py` ersetzte beim Auffrischen alle Jahre eines Titels. Frühere Jahre bleiben jetzt erhalten, lückenlos, mit eigenem Abrufdatum und höchstens 12. Die Cash-Conversion rechnet weiter mit höchstens 5 Jahren. Am 01.01. war dort noch kein Jahr verloren (2021 bei 1.128 Titeln).

**Anfangsbestand:** aus den gesicherten Eingaben des precompute vom 31.12., 18:21 UTC (Lauf 52993104923), 1.334 Titel, davon 925 mit Margen und 931 mit KGV-Zeile für 2021.

**Probelauf** (Eingaben vom 01.01., 00:04 UTC, 1.342 Titel; 2021 bei allen entfernt, wie es der nächste Lauf sähe):

| | ohne Regel gegen mit Regel |
|---|---:|
| Fair Values anders | 189 (69 um mehr als 5 %, 6 zwischen Wert und offen) |
| Urteile anders | 21 |
| Bewertungsmodell anders | 28 |

- Ohne die Regel wären z. B. GoDaddy (140,87 statt 58,14 $) und APA zu „kauf“ geworden; Reddit hätte den Fair Value verloren.
- Mit der Regel stimmen Zyklus- und KGV-Eingaben bei je 1.341 von 1.342 Titeln mit dem Stand vom 31.12. überein. Ausnahmen: Centene und Maersk, dort hat ROIC Werte geändert.
- Gegen den veröffentlichten Stand vom 01.01. ändern sich 5 Fair Values: Williams 46,12 auf 37,25 $, Wynn 63,88 $ auf offen (Daten prüfen), Yara 410,52 auf 390,79 NOK (meiden), dazu Exxon und Block.

**Verzerrung und Grenzen:** 2021 war für viele Firmen ein Ausnahmejahr (Erholung nach Corona). Es zählt nicht länger als bisher, nur bis zum nächsten Abschluss. Titel ohne Notierung bei ROIC oder ohne Mehrjahresblöcke (8) haben keinen Bestand. Die Wirkung auf die Cash-Conversion ist durch Tests geprüft, nicht über alle Titel gemessen. Der Hinweistext in der App fehlt noch: Dort steht „Schnitt 2021–2025 (5 Jahre)“, ohne Vermerk, dass 2021 aus dem Bestand stammt.

## Durchschnittsmarge nahe null verwirft die Jahresreihe nicht mehr (marge_nahe_null_v1, P125, 01.01.2027)

**Anlass:** Im precompute vom 01.01., 04:26 UTC, fehlte bei Ford, Rocket, Shiseido und St. James's Place die ganze Zyklusreihe. Der Bestand konnte 2021 deshalb nicht ergänzen; Ford verlor die Zyklusmitte und damit den Fair Value (9,97 $ auf offen).

**Ursache: eigener Fehler, kein Ausfall bei ROIC.** Ohne 2021 liegt die Durchschnittsmarge dieser vier Titel unter 0,1 % (Ford 0,006 %). Die Schwankung lässt sich dann nicht bestimmen, und `zyklisch_aus_margen` gab keine Margen zurück. `ts_bewertung.zyklik` verwarf daraufhin auch Umsatz und EBITDA der gelieferten Jahre.

**Korrektur:** Die Margenreihe wird auch in diesem Fall übergeben. Das Merkmal „zyklisch“ bleibt wie bisher nicht gesetzt, die Schwankung (`cv`) bleibt leer. Unter vier Jahren gibt es weiter keine Reihe.

**Probelauf** (Eingaben vom 01.01., 04:26 UTC, 1.342 Titel, ohne gegen mit Korrektur): Bei allen vier Titeln sind wieder 5 Jahre da. Ein Fair Value und ein Urteil ändern sich: Ford offen auf 9,97 $ (Daten prüfen auf meiden).

**Grenzen:** Carvana, Live Nation und Endeavour Mining hatten bis zum 31.12. ebenfalls keine Reihe; für sie ist 2021 deshalb nicht im Bestand, sie rechnen bis zum nächsten Abschluss mit 4 Jahren. Ob auch dort die Marge nahe null die Ursache war, ist nicht geprüft. Ein zusätzlicher Schutz für Ausfälle der Quelle ist nicht gebaut: In den geprüften Ständen vom 31.12. und 01.01. gab es nur einen echten Ausfall (Sumitomo Pharma, Notierung nicht aufgelöst), und den fängt seit P115 der letzte Stand ab.

## Belegte Einmalgewinne im Jahresabschluss begrenzen (einmalgewinn_jahr_v1, P123, 01.01.2027, Entscheidung des Nutzers: Variante 2)

**Anlass:** `einmalgewinn_quartal_v1` prüft nur die letzten vier Quartale. Rechnet der Fair Value mit dem Jahresabschluss, zählten Einmalgewinne voll: Qualcomm (Steuerertrag), PTC (Firmenverkäufe).

**Regel** (Konstanten in `vier-quartale.ts`, gesetzt und nicht kalibriert):

| Schritt | Wert |
|---|---|
| Verdacht | Jahresgewinn über dem EBIT, EBIT und Vorsteuergewinn positiv |
| üblich | Median Gewinn/EBIT der Vorjahre, mindestens 3, Median unter 0,9 |
| Beleg | Posten derselben Gewinnrechnung nach Steuern: Steuerertrag gegen 25 %, sonstiges nicht operatives Ergebnis, aufgegebene Sparte |
| Abzug | der kleinere Betrag aus Überschuss und Beleg, mehr als 5 % des Gewinns |
| Steuersatz | der eigene, wenn er zwischen 10 und 35 % liegt, sonst 25 % |
| gleicher Abschluss | Stichtag höchstens 10 Tage Abstand; Nettomarge von Gewinnrechnung, Bewertung und jüngstem Jahr der Reihe gleich (0,5 Punkte oder 3 %) |
| Deckel | der Fair Value darf weder steigen noch entstehen oder wegfallen |

Gekürzt werden Gewinn, Gewinn je Aktie, Nettomarge und Eigenkapitalrendite. Ausgenommen mit Grund: Zykliker-Modell, Finanzwerte, Versorger, bereits bereinigter Gewinn je Aktie. Feld: `fv_basis.einmalgewinn_jahr`.

**PEG:** rechnet weiter mit dem gemeldeten Gewinn je Aktie (`eps_gemeldet`). Mit der gekürzten Basis entstünde Scheinwachstum: PTC fiel in der Messung von 6,98 auf 0,46, der Score stieg von 64 auf 69.

**Probelauf** (Eingaben vom 01.01., 04:26 UTC, 1.342 Titel, ohne gegen mit Regel):

| Titel | Fair Value ohne | mit | Urteil | Abzug vom Gewinn |
|---|---:|---:|---|---:|
| PTC | 207,05 | 152,25 $ | beobachten auf meiden | 35 % |
| Qualcomm | 183,95 | 142,10 $ | beobachten auf meiden | 48 % |
| Temenos | 87,82 | 69,56 CHF | beobachten auf meiden | 28 % |
| Cooper | 51,64 | 37,56 $ | meiden | 38 % |
| Fujitsu | 3.754,72 | 3.493,92 JPY | meiden | 36 % |
| Alphabet C / A | 243,18 / 244,10 | 227,05 / 228,02 $ | meiden | 14 % |
| Everpure | 43,03 | 41,33 $ | meiden | 23 % |

Kein anderer Fair Value und kein anderes Urteil ändert sich. Der Score sinkt bei 6 Titeln um 1 bis 2 Punkte und steigt bei keinem. Weitere 25 Fälle bleiben mit Grund unverändert: 14 Zykliker, 6 Finanzwerte, 3 bereinigt, 2 Versorger.

**Nicht gewählt:** ohne Beleg (Variante 1: 7 Fair Values, PTC zu streng); ohne die Bedingung „Gewinn über EBIT“ (Variante 3: 28 Fair Values, darunter BAT ohne belegten Einmalgewinn).

**Verzerrung und Grenzen:**
- Einmalverluste werden nicht korrigiert, solche Firmen wirken eher zu schwach. Der Deckel wirkt nur nach unten.
- Eher etwas zu streng: Qualcomm rechnet mit 6,66 $ je Aktie gegen 7,38 $ ohne den gemeldeten Steuereffekt, PTC mit 5,8 gegen rund 6,1 $.
- Die Regel belegt den Posten, nicht, dass er einmalig ist. Wiederkehrende Beteiligungserträge (Alphabet) werden gekürzt, soweit sie über dem Üblichen der Vorjahre liegen.
- 29 Titel mit Gewinn über EBIT haben weniger als 3 Vergleichsjahre und bleiben ohne Prüfung.

## Umsatzerwartung bei Yen-Abschlüssen (umsatzbasis_abschluss_v1, P120, 01.01.2027, Entscheidung des Nutzers)

**Anlass:** Die Konsensquelle nennt bei japanischen Titeln falsche Vorjahresumsätze. Von 221 Yen-Titeln mit nutzbarem Konsens passt der Vorjahreswert nur bei 9 auf 3 %, im Median liegt er bei 41 % des Abschlusses (Astellas 888 statt 2.139 Mrd. JPY). `wachstum_erwartung_v1` sperrte sie deshalb. Zum Rechnen braucht die Regel diesen Wert nicht: Sie setzt die Schätzung ins Verhältnis zum geprüften Abschlussumsatz.

| Regel | Wert |
| --- | --- |
| Basis | Umsatz des geprüften Jahresabschlusses, wie bei allen anderen Titeln |
| Prüfung | Schätzung des ersten Jahres beim 0,7- bis 2-Fachen davon (`umsatz_prognose_v1`, gesetzt, nicht kalibriert) |
| Ausgenommen | Finanz- und Immobilienwerte und Titel ohne Sektor: Dort misst der Konsens den Umsatz anders |
| Übrige Bedingungen | unverändert: höchstens 7 Tage alt, gleiche Währung, anschließende Geschäftsjahre, nur senken, Schutz, Jahrespfad und seine Ausnahmen |
| Kennzeichnung | `fv_wachstum_erwartung.basis`, Hinweis in „Berechnung und Datenqualität“ |

**Wirkung (Probelauf, 1.342 Titel, Eingaben vom 01.01., gegen main):** 185 Titel jetzt prüfbar, bei 52 zählt die kleinere Erwartung, bei 45 der Jahrespfad, 2 durch den Schutz ausgesetzt. 46 Fair Values niedriger, keiner höher, Median −6,6 %, 11 um mindestens 10 % (Nintendo −24,8 %, Japan Tobacco −19,7 %, Daiichi Sankyo −15,4 %). Urteile: 4452.T, 7741.T und 9843.T beobachten → meiden. Die Messung vom 31.12. nannte 28 Titel und 1 Urteil; der Jahrespfad (P124) kam erst danach dazu.

**Verzerrung und Grenzen:**
- Bisher sahen japanische Titel im Vergleich zu gut aus, weil nur bei ihnen das vergangene Wachstum ungebremst weiterlief.
- Der Abgleich ist schwächer als bei anderen Titeln: Geprüft ist nur die Größenordnung. Misst der Konsens den Umsatz etwas anders, fällt das innerhalb der Spanne nicht auf. Ein Fehler kann den Fair Value nur senken.
- Bei 4 Titeln steigt der Quantum-Score trotz niedrigerem Fair Value, am stärksten Japan Tobacco (61,6 auf 68,5): Die Methoden liegen näher beieinander, deshalb steigt die Verlässlichkeit.
- Astellas bleibt unverändert, dort greift der Schutz. Der Patentablauf von XTANDI steckt weiter in keiner eigenen Methode.

## Cashflow-Marge und Investitionen aus dem Geschäftsbericht (cashflow_marge_v1, capex_bericht_v1, P109, 01.01.2027)

### Cashflow-Marge (`cashflow_marge_v1`)

**Befund (eigener Fehler, 1.342 Titel):** `precompute.py` bildete `fcff_margin` vor der Bewertung. Der Aktienvergleich zeigte deshalb einen anderen Cashflow als FCF-Rendite und Fair Value:

| Gruppe | Titel | Bisher gezeigt |
| --- | ---: | --- |
| Abgeleiteter Cashflow (`fcff_abgeleitet_v1`, `capex_bericht_v1`) | 68 | Yahoo-Wert der letzten 12 Monate oder nichts |
| Berichtigter Cashflow (`fcff_abgleich_v1`) | 32 | falscher Quellenwert |
| Kein Cashflow von ROIC | 30 | Yahoo-Wert der letzten 12 Monate, ohne Kennzeichnung |

**Regel:** Die Marge entsteht nach der Bewertung aus demselben Cashflow. `fcff_margin_quelle` nennt die Quelle (`roic`, `fcff_abgleich_v1`, `fcff_abgeleitet_v1`, `capex_bericht_v1`). Abgeleitete und berichtigte Werte gelten nur bei gleichem Geschäftsjahr und gleicher Währung wie der Umsatz. Sonst bleibt das Feld offen. Die App nimmt nur bekannte Quellen an und zeigt die Kennzeichnung.

**Wirkung:** 99 Margen ändern sich oder kommen dazu, 30 werden offen, 1.192 bleiben gleich. 55 weichen um mehr als 5 Prozentpunkte ab, 12 wechseln das Vorzeichen (AEP +24,3 → −14,3 %). Noten, Urteile und Fair Values hängen nicht an diesem Feld.

### Investitionen aus dem Geschäftsbericht (`capex_bericht_v1`)

**Befund (eigener Fehler in `fcff_abgeleitet_v1` vom 31.12.2026):** Bei NextEra nennen Yahoo und ROIC übereinstimmend 9,27 Mrd. $ Investitionen für 2025. Das sind nur FPL und Kernbrennstoff. Die 15,33 Mrd. $ der Tochter NEER fehlen. Weil beide Quellen gleich lauten, schlug der Abgleich nicht an. Der abgeleitete Cashflow vor Zinsen war +7,8 statt −7,5 Mrd. $.

**Beleg:** [Geschäftsbericht 2025 (10-K)](https://www.investor.nexteraenergy.com/~/media/Files/N/NEE-IR/NEE%202025%2010-K.pdf), PDF-Seite 65, SHA-256 `17031733a7d77de28ea0b60ba9d8bbfe84e31e92847fad50c16cd35481ba31c3`, geprüft am 01.01.2027, gültig bis 31.12.2027.

| Mio. $ | 2025 | 2024 | 2023 |
| --- | ---: | ---: | ---: |
| Operativer Cashflow | 12.485 | 13.260 | 11.301 |
| Investitionen FPL | 8.719 | 7.992 | 9.302 |
| Investitionen NEER | 15.332 | 16.215 | 15.565 |
| Kernbrennstoff | 553 | 399 | 185 |
| Übrige | 2 | 123 | 61 |
| **Summe Investitionen** | **24.606** | **24.729** | **25.113** |

**Regel:** Gebunden an die ISIN (`CAPEX_BERICHT` in `cash-conversion.ts`). In geprüften Jahren ersetzt die Summe aus dem Bericht die Investitionen schon in den Rohzeilen. Jedes andere Jahr bleibt offen, auch wenn der Anbieter dafür einen Wert nennt, und alle nach Ablauf der Prüfung. Der operative Cashflow muss auf 1 % passen.

**Wirkung (Probelauf gegen main):** Nur NextEra ändert den Fair Value (54,65 → 53,90 $), das Urteil bleibt „meiden“. Gesamtnote 48 → 43, FCF-Rendite +2,9 → −2,9 %, Cash-Conversion 0,28 → −1,77. Durch die Rangbildung ändert sich bei 82 Titeln die Bilanznote (außer NextEra um 0,1) und bei Duke Energy die Gesamtnote um 1 Punkt.

**Suche nach gleichen Fällen:** Bei 1.000 Titeln ohne Finanz- und Immobilienwerte wurde der gesamte Mittelabfluss aus Investitionstätigkeit mit den gemeldeten Investitionen verglichen. 17 Titel haben nach Abzug der Übernahmen in jedem Jahr eine Lücke über 40 % des operativen Cashflows. Die übrigen 16 wurden nach ihrem Geschäft eingeordnet (Wertpapierkäufe, Kredite, Firmenkäufe), nicht einzeln am Bericht geprüft. Kleinere Lücken fallen nicht auf.

**Verzerrung und Grenzen:**
- Ohne die Regel sah NextEra zu günstig und zu sicher aus. Die Ausnahme senkt nur, sie hebt nichts an.
- NEERs Investitionen enthalten viel Wachstum. Ein negativer Cashflow ist hier kein Zeichen akuter Not.
- Der Bericht 2026 muss nach Erscheinen eingetragen werden, sonst bleibt der Cashflow dann offen.

## Pfund-Zins gilt 30 statt 14 Tage (01.01.2027, P90)

**Befund:** Die Bank of England hat seit dem 17.12. (5,04 %) keinen neuen Wert veröffentlicht, weder in der Datenbank noch in der Kurvendatei (beide am 01.01. abgerufen). Am 01.01. lief die Frist von 14 Tagen ab. 113 Pfund-Titel rechneten wieder mit dem US-Ersatz (4,2 %). Die Frist vom 28.12. war zu knapp gewählt.

**Messung** (Bank of England, 2.741 Tageswerte seit Februar 2016): Betrag der Zinsänderung in Prozentpunkten

| Alter des Werts | Median | 95 % der Fälle | Höchster Wert |
| --- | ---: | ---: | ---: |
| 7 Tage | 0,07 | 0,24 | 1,10 |
| 14 Tage | 0,09 | 0,33 | 1,24 |
| 21 Tage | 0,11 | 0,40 | 1,34 |
| 30 Tage | 0,13 | 0,48 | 1,79 |

Der US-Ersatz lag am 01.01. um 0,84 Prozentpunkte daneben. Ein 30 Tage alter Wert war nur an 42 von 2.741 Tagen (1,5 %) schlechter.

**Regel:** Höchstalter für Pfund 30 Kalendertage, in Export und App. Andere Währungen bleiben bei 7 Tagen. Ist ein Tageswert älter als 7 Tage, nennt „Berechnung und Datenqualität“ sein Alter. Der Abruf reicht jetzt 40 statt 20 Tage zurück. `rates-daily` startet nach einer Änderung der Regel von selbst.

**Wirkung** (Probelauf, 1.342 Titel): 78 Fair Values ändern sich, 72 davon sinken, Median −2,9 %, höchstens −7,3 % (CCC). Drei Urteile gehen von beobachten auf meiden: Bellway, Next, Sage. Gesamtnoten ändern sich nicht.

**Grenze und Verzerrung:** Bei einem schnellen Zinssprung wie im Herbst 2022 wäre ein alter Wert deutlich zu niedrig, britische Titel sähen dann zu günstig aus. Kommt bis zum 16.01.2027 kein neuer Wert, gilt ab dem 17.01. wieder der US-Ersatz.

## Eigenkapital aus dem Geschäftsbericht, KBV je Jahr von ROIC (01.01.2027, P109)

**Befund:** In der Bewertung fehlte das Eigenkapital nur bei Münchener Rück und Belimo; Yahoo liefert es für 2025 nicht. In der Kennzahlen-Tabelle fehlte ein KBV bei 134 Titeln (letzte vier Geschäftsjahre), davon bei 27 wegen fehlendem Eigenkapital.

**Regel 1, `eigenkapital_geschaeftsbericht_v1`** (Bewertung): geprüfte Liste `fundamental_export/eigenkapital_bericht.json` mit Quelle, Prüfsumme, Fundstelle und Ablauf am 31.12.2027. Notierung, ISIN, Währung und Stichtag müssen passen, Gewinn und Bilanzsumme auf 1 %. Ein vorhandener Wert wird nie ersetzt. Die App prüft alles erneut.

| Titel | Eigenkapital der Aktionäre 2025 | Fundstelle |
| --- | ---: | --- |
| Münchener Rück | 33.248 Mio. € (ohne 173 Mio. € Anteile Dritter) | Annual Report 2025, S. 225 |
| Belimo | 621,8 Mio. CHF | Annual Report 2025, S. 200–201 |

Nicht gewählt: Bilanzsumme minus Schulden für alle. Bei 405 von 881 Titeln weicht das um mehr als 1 % vom Eigenkapital der Aktionäre ab.

**Regel 2, `kbv_roic_v1`** (nur Anzeige): Fehlt das KBV eines Jahres allein wegen Eigenkapital oder Aktienzahl, kommt es von ROIC. Bedingung: ROIC trifft das eigene KBV in allen anderen Jahren auf 5 %, mindestens ein Vergleichsjahr. Gegenprobe (je ein Jahr weggelassen, 4.400 Jahre): 98,3 % auf 2 %, 99,6 % auf 5 % genau. Widersprüchliche Aktienzahl, verschiedene Währungen und negatives Eigenkapital bleiben offen.

**Wirkung** (Probelauf gegen den Stand mit Pfund-Zins, 1.342 Titel):

- Münchener Rück: Fair Value 540 → 678 €, Einstieg 432 → 543 €, Gesamtnote 34 → 45, Risikoscore 23 → 19. Das Urteil bleibt meiden.
- Belimo: Fair Value und Note unverändert. Generali: Note 48 → 49 (Vergleichsgruppe).
- Tabelle: 51 Jahre bei 47 Titeln ergänzt. Titel mit KBV-Lücke 134 → 119, wegen Eigenkapital 27 → 13.

**Grenze und Verzerrung:** ROIC kann sich in einem einzelnen Jahr irren, auch wenn die anderen passen (0,4 % der Jahre, z. B. Oracle 2026). Deshalb nur Anzeige. Offen bleiben 82 Titel mit verschiedenen Währungen und 13 ohne Eigenkapital, meist junge Abspaltungen; bei Trelleborg fehlt ein Vergleichsjahr.

## Yen-Zins gilt 14 statt 7 Tage (02.01.2027, P136, Entscheidung des Nutzers)

**Befund:** Das japanische Finanzministerium nennt als jüngsten Wert den 25.12. (2,765 %). Seit dem 02.01. ist er älter als 7 Tage. Alle 225 Yen-Titel rechneten mit dem US-Ersatz (4,2 %). Kein Fehler im Code, gleiche Ursache wie beim Pfund (P90).

**Messung** (Finanzministerium, 2.645 Tageswerte von Februar 2016 bis November 2026): Betrag der Zinsänderung in Prozentpunkten

| Alter des Werts | Median | 95 % der Fälle | Höchster Wert |
| --- | ---: | ---: | ---: |
| 7 Tage | 0,02 | 0,09 | 0,38 |
| 14 Tage | 0,03 | 0,14 | 0,42 |
| 21 Tage | 0,03 | 0,17 | 0,38 |
| 30 Tage | 0,04 | 0,20 | 0,42 |

Der US-Ersatz lag am 02.01. um 1,44 Prozentpunkte daneben. So weit lag ein 14 Tage alter Wert an keinem dieser Tage daneben. Über Neujahr fehlen in der Reihe regelmäßig 6 bis 7 Tage, dazu kommt die Verzögerung bei der Veröffentlichung.

**Regel:** Höchstalter für Yen 14 Kalendertage, in Export und App. Pfund bleibt bei 30, andere Tageswerte bei 7 Tagen. Ist der Wert älter als 7 Tage, nennt „Berechnung und Datenqualität“ sein Alter.

**Wirkung** (Probelauf, 1.342 Titel, Eingaben vom 02.01., 03:59 UTC): 172 Fair Values ändern sich, alle bei Yen-Titeln, 138 höher und 34 tiefer, Median +8,3 %, 80 um mindestens 10 %. Am stärksten: Nippon Yusen 10.350 → 6.111 JPY, Mitsubishi Heavy 2.500 → 3.212 JPY. Neun Urteile: Japan Tobacco, ZOZO und SCREEN von beobachten auf kauf; JGC, Isetan Mitsukoshi, TDK, Toyota Tsusho, ORIX und Daiichi Life von meiden auf beobachten. Die Gesamtnote ändert sich bei 4 Titeln.

**Grenze und Verzerrung:** Steigt der Zins schnell, ist ein alter Wert zu niedrig und japanische Titel sehen zu günstig aus. Kommt bis zum 08.01.2027 kein neuer Wert, gilt ab dem 09.01. wieder der US-Ersatz.

## Länderaufschlag China für Hongkonger Titel (02.01.2027, P132, Entscheidung des Nutzers)

**Regel (`laenderaufschlag_china_v1`):** Zins und Untergrenze der Kapitalkosten steigen bei den 50 HSCEI-Notierungen und PDD um 0,91 Prozentpunkte (Damodaran, China A1, Stand 05.01.2026). Er wirkt in allen Methoden mit Kapitalkosten und im Reverse DCF, auch auf den Fremdkapitalzins; dort wäre der reine Ausfallaufschlag (0,60 %) genauer, der Unterschied ist klein. Die Notierung entscheidet, nicht die ISIN.

**Schutz:** Ein niedrigerer Methodenwert kann die Gewichte verschieben und den Fair Value heben. Dann gilt der niedrigere Wert ohne Aufschlag (5 von 50 Titeln). Nach Ablauf der Prüfung (30.06.2027) bleibt der Fair Value offen.

**Steuersatz:** China 25 % und Hongkong 16,5 % aus derselben geprüften OECD-Datei ergänzt.

Messung, Verzerrungen und Urteilsdeckel: `UNIVERSUM.md`.

## Zeile mit den Kennzahlen der Bewertung (02.01.2027, P137)

**Befund (eigener Fehler):** 93 Titel zeigten 0,0 % Bruttomarge, 92 davon Finanzwerte. Der Wert kam nicht von ROIC, sondern ungekennzeichnet von Yahoo. Die Bewertung verwirft Yahoo bei diesen Kennzahlen (`NUR_ROIC`), die Universumszeile entstand aber davor und behielt ihn. Aus demselben Grund blieben Rendite und Verschuldung der Zeile beim Jahresstand, während die Bewertung mit vier Quartalen rechnet. Betroffen waren der Aktienvergleich, die Peer-Tabelle und die Qualitätsnote, denn dort zählt der eigene Wert gegen die Zeilenwerte der Vergleichsfirmen.

**Regel (`zeile_wie_bewertung_v1`):** `gross_margin`, `roe`, `ev_ebitda`, `pb`, `net_debt_ebitda` und `revenue_growth` der Zeile kommen nach der Bewertung aus deren Ergebnis (`zeile_kennzahlen`). Fehlt dort ein Wert, bleibt er offen. Den Grund für Bruttomarge, Rendite und Nettoschulden/EBITDA nennt `kennzahlen_offen`, der Aktienvergleich zeigt ihn.

**Messung (Probelauf über 1.342 Titel, Lauf vom 02.01. 03:59 UTC, mit gegen ohne Regel):**

| Kennzahl | Wirkung |
|---|---|
| Bruttomarge | 196 offen (170 Finanzwerte, 93 davon mit 0 %), 17 berichtigt, kein Wert mit 0 % mehr |
| Eigenkapitalrendite | 310 um mehr als 2 Punkte anders, 32 offen (oft negatives Eigenkapital) |
| Nettoschulden/EBITDA | 568 um mehr als 0,15 anders, 119 um mehr als 1 (Viatris 96,8 → 4,4), 37 offen |
| EV/EBITDA | 10 berichtigt (Adobe 13,9 → 8,3, Lennar 12,0 → 5,7: veralteter Börsenwert), 2 offen |
| Umsatzwachstum | 46 anders |
| Gesamtnote | 311 anders, 280 davon um höchstens 2 Punkte |
| Fair Value | 16 anders, höchstens 1,5 % |
| Urteil | 15 anders, nahe der Schwelle: 8253.T, Cognizant und Unibail auf „kauf“, drei auf „beobachten“, neun auf „meiden“ |

**Verzerrung:** Mit 0 % als Vergleichswert stand jede Bank oder Versicherung mit echter Marge besser da als belegt. Neun der 15 Urteile fallen schlechter aus, alle bei Finanzwerten; welchen Anteil die Bruttomarge allein hat, ist nicht gemessen.

**Grenzen:** 103 offene Bruttomargen waren Yahoo-Werte über 0, darunter plausible (Rakuten 22,0 %). Sie bleiben offen, weil die Bewertung sie auch nicht nutzt. Die EBITDA-Marge gehört nicht zur Regel: Fehlt die Schuldenangabe, löscht die Bewertung das EBITDA für die EV-Methoden (23 Titel, z. B. Arista), die Marge ist trotzdem richtig.

## Aktienzahl bei mehreren Gattungen, zweiter Teil (02.01.2027, P135)

**Anlass:** Dieselbe Umrechnung wie in Hongkong (P134) macht ROIC auch bei Carlsberg B, Rockwool B, News Corp A und Fox A. Beim Prüfen kamen vier eigene Lücken dazu.

| Lücke | Regel | Titel (Aktien in Mio.) |
|---|---|---|
| Ohne Jahresabschluss der Ergänzungsdatei wurde die Gesamtzahl nie geprüft (eigener Fehler) | `alle_gattungen_v3`: Der jüngste Bilanzstichtag (höchstens 550 Tage, gleiche Währung, kein Hinterlegungsschein) belegt sie | Rocket 1.913 → 2.838, Trelleborg B 192 → 221 |
| Yahoo nennt eine falsche Gesamtzahl | `gesamtzahl_stichtag_v1`: Die Zahl vom Bilanzstichtag gilt, wenn sie mehr als 5 % über der notierten und mehr als 5 % unter der genannten Gesamtzahl liegt und der Jahresschnitt sie auf 5 % bestätigt | Fox A 348 → 420, Kesko B 435 → 398 |
| ROIC rechnet Aktien je Gattung mit dem Kursverhältnis um | Regel aus P134 auch an anderen Börsen, aber nur im voll belegten Fall; ohne Nachweis bleibt alles unverändert und wird nicht gesperrt. Die Quartalsaktien werden mit berichtigt | Carlsberg B (1,114), Rockwool B (1,090), News Corp A (1,134), Fox A (0,893) |
| Die Gegenprüfung verglich Kurs × Aktien mit sich selbst, sobald der Kurs von Yahoo kam (eigener Fehler) | Der gemeldete Börsenwert bleibt für die Prüfung erhalten, in anderer Währung zum EZB-Kurs. Ohne Abschluss ist zuerst die Aktienzahl am Bilanzstichtag der Maßstab | alle mit Yahoo-Kurs |

**Messung** (1.342 Titel vom 02.01., 03:59 UTC, und 50 Hongkonger Titel, mit gegen ohne Regel): 3 Fair Values, 4 Börsenwerte, 2 Gesamtnoten, kein Urteil, keine neue Sperre.

| Titel | Fair Value | Sonst |
|---|---|---|
| Fox A | 101,18 → 105,27 USD | Börsenwert 25,6 → 30,9 Mrd. USD, Note 60 → 56. Ohne den Quartalsfehler gelten jetzt vier Quartale wie bei Fox B; das gleicht die höhere Aktienzahl mehr als aus |
| Kesko B | 19,54 → 20,91 EUR | Note 36 → 37, Verlässlichkeit mittel → niedrig |
| Trelleborg B | 338,16 → 303,76 SEK | Börsenwert 94 → 108 Mrd. SEK |
| Rocket | offen, unverändert | Börsenwert 27,5 → 40,8 Mrd. USD, EV/EBITDA 11,1 → 14,5 |

Bei Carlsberg, Rockwool und News Corp war die Aktienzahl der Bewertung schon richtig. Berichtigt werden dort die Historienfelder aus ROIC; Fair Value und Note ändern sich nicht.

**Bewusst unverändert:** Exor (Yahoos Summe enthält Aktien, die der Stichtag nicht bestätigt: 202 statt 316), Sagax B (Jahresschnitt 338, Stichtag 465, Summe 495: kein Beleg passt doppelt), Interactive Brokers, Blackstone und die US-REITs (Partnerschaftsanteile).

**Verzerrung:** Eine zu kleine Aktienzahl macht Firmen mit zwei Gattungen zu billig. Das traf Fox A, Trelleborg und Rocket. Ein älterer Stichtag übersieht Rückkäufe und neue Aktien; deshalb ersetzt er nur eine widerlegte Zahl.

**Grenzen:** Die Schwellen sind gesetzt, nicht kalibriert. Kursunterschiede zwischen den Gattungen bleiben unberücksichtigt. Der Nachweis für `gesamtzahl_stichtag_v1` stammt ganz von Yahoo, aus zwei Abschlussangaben.

## Abschlüsse nach einem Börsenwechsel (`boersenwechsel_v1`, 02.01.2027, P109)

**Anlass:** General Motors und Kraft Heinz hatten keinen Fair Value. Beide haben die Börse gewechselt: General Motors im November 2026 von der NYSE zur Nasdaq ([8-K](https://www.sec.gov/Archives/edgar/data/0001467858/000119312526432602/d53522d8k.htm)), Kraft Heinz im September 2026 von der Nasdaq zur NYSE ([8-K](https://www.sec.gov/Archives/edgar/data/0001637459/000163745926000057/khc-20260824.htm)). ROIC führt Kurs und Profil sofort unter der neuen Notierung, die Abschlüsse aber weiter unter der alten.

**Regel:** Hat die heutige US-Notierung (NYSE, Nasdaq, NYSE American) keinen Unternehmenswert, gelten die Abschlusszeilen der früheren Notierung mit demselben Kürzel, wenn alles zutrifft:

| Prüfung | Grund |
|---|---|
| ISIN und CIK beider Profile sind vorhanden und gleich | gleiche Firma und gleiches Papier, nie nur das Kürzel |
| Kurswährung gleich | keine andere Linie |
| Letzter Kurs der alten Notierung liegt 3 bis 400 Tage vor dem der neuen | der Handel dort ist beendet, die Abschlüsse sind nicht zu alt |
| ROIC hat geantwortet | ein Ausfall ist kein Beleg für fehlende Abschlüsse |

Kurs und Profil kommen immer von der heutigen Notierung, eigene Zeilen gehen immer vor. Sobald ROIC umstellt, endet der Ersatz von selbst; eine gepflegte Liste ist nicht nötig. Jede Zeile trägt `symbol_quelle`, der Titel `fundament_notierung`; die App prüft beides beim Lesen erneut und zeigt einen Hinweis. Die Regel steht gleich in `roic.py` und `src/lib/boersenwechsel.ts`.

**Messung** (1.342 Titel vom 02.01., 03:59 UTC, Abschlüsse beider Titel live geholt):

| Titel | Fair Value | Gesamtnote | Urteil | Verlässlichkeit |
|---|---|---|---|---|
| General Motors | offen → 82,68 USD (Kurs 90,31) | 49 → 36 | Daten prüfen → meiden | niedrig |
| Kraft Heinz | offen → 20,08 USD (Kurs 24,07) | 41 → 47 | Daten prüfen → meiden | mittel |

Bei den übrigen 1.340 Titeln ändert sich kein Urteil. Über die Vergleichsgruppen bewegen sich ein Fair Value (Toyota Tsusho, +0,4 %) und neun Gesamtnoten um 1 bis 3 Punkte.

**Bewusst ohne Ersatz:** Paramount Skydance und die Abspaltung von Warner Bros. Discovery sind neue Firmen mit anderer ISIN oder CIK. Die Regel lehnt sie ab, geprüft an den echten ROIC-Antworten.

**Verzerrung:** Ohne Regel fehlten solche Firmen in der Bewertung, mit ihr können die Zahlen bis zur Umstellung durch ROIC einen Abschluss zurückliegen. Der Abschluss der Ergänzungsdatei (SEC) ist davon unabhängig.

**Grenzen:** Die Schwellen sind gesetzt, nicht kalibriert. Ändert sich mit der Börse auch das Kürzel, greift die Regel nicht. Bei General Motors zählt nur eine eigene Methode (Buchwert), daher die niedrige Verlässlichkeit.
