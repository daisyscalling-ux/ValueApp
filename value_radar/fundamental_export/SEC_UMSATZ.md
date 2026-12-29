# Umsatz aus SEC companyfacts (11. November 2026)

## Befund

`export_fundamentals.sec_annual` las den Umsatz zuerst aus `RevenueFromContractWithCustomerExcludingAssessedTax` (ASC 606). Dieses Feld enthält keine Miet-, Leasing-, Zins- oder Prämienerträge. Bei Firmen mit solchen Erträgen war der Jahresumsatz deshalb deutlich zu niedrig, zum Beispiel (in Mio. USD):

| Titel | ASC-606-Feld | Gesamtfeld `Revenues` | Yahoo |
|---|---|---|---|
| United Rentals | 3.695 | 16.099 | 16.099 |
| Archer-Daniels-Midland | 24.956 | 80.269 | – |
| UDR (REIT) | 11 | 1.712 | – |
| General Motors | 167.971 | 185.019 | – |

**Folgen:**
- Margen und Umsatzkennzahlen dieser Titel waren verzerrt.
- Der Abgleich mit dem Yahoo-Abschluss (`enrich_matching_annual`, Umsatz auf 0,1 % gleich) scheiterte. Dadurch fehlten Schulden und Kasse, und bei Spezialfinanzierern blieben die Nettofinanzschulden offen (United Rentals, Ameriprise, Blackstone).

**Messung** (385 SEC-Abschlüsse auf main, gleicher Stichtag wie der Yahoo-Block):
- Umsatz auf 0,1 % gleich: 295
- Abweichung 0,1–1 %: 17
- Abweichung 1–5 %: 19
- Abweichung über 5 %: 29
- kein Vergleich möglich: 25

## Korrektur

Reihenfolge der Umsatzfelder: zuerst `Revenues` (Gesamtumsatz), dann `RevenueFromContractWithCustomerExcludingAssessedTax`, dann `SalesRevenueNet`. Das ASC-606-Feld zählt nur, wenn kein Gesamtumsatz gemeldet ist.

## Prüfung (companyfacts direkt abgerufen)

- **48 Titel mit über 1 % Abweichung:** 27 jetzt auf 0,1 % gleich, 14 unter 5 %, 6 weiter über 5 %, 1 ohne CIK. Keiner wird schlechter.
  - Weiter über 5 % liegen Banken und ein REIT ohne Gesamtfeld (Camden, M&T, Huntington, American Express), dazu Blackstone und Altria. Altria meldet nur das ASC-606-Feld; Yahoo zieht Verbrauchsteuern ab.
- **Stichprobe von 40 der 295 passenden Titel:** alle bleiben auf 0,1 % gleich.
- **Test:** `test_sec_total_revenue_before_contract_revenue`.

## Grenzen

- Banken: Umsatz ist ohnehin nicht die Kennzahl ihres Profils. Die Bankbewertung nutzt Kapital, Liquidität und Kreditqualität.
- Die Wirkung tritt mit dem nächsten `fundamentals-daily` ein, weil companyfacts dann neu abgerufen werden.
- Erst dieser Lauf zeigt, wie viele Abschlüsse zusätzlich Schulden und Kasse aus Yahoo übernehmen.

## Periodenabgleich SEC ↔ Yahoo: Gewinn plus Umsatz oder EPS (2. Dezember 2026)

**Anlass:** QA-Prüfung F3. Bei 27 US-Titeln wich die operative Marge von EBIT ÷ Umsatz ab, z. B. Diamondback 8,4 % gegen 32,7 %.

**Ursachen** (Messung Lauf 01.12.2026, 393 SEC-Abschlüsse):
- **24 der 27:** Dem SEC-Abschluss fehlen die Gesamtschulden. Die App entfernt dann das EBIT des Abschlusses, holt die Nettoschulden aus der ROIC-Zeile desselben Jahres und mit ihnen das ROIC-EBIT, das anders abgegrenzt ist. Die Marge kam weiter aus dem Abschluss. Das war ein Fehler im eigenen Code der App, behoben in valueapp-cf `applySupplement`.
- **Gesamtschulden fehlten bei 75 von 393 SEC-Abschlüssen**, weil `enrich_matching_annual` Umsatz, EPS und Gewinn auf 0,1 % und einen exakt gleichen Stichtag verlangte:
  - 33: Umsatz anders abgegrenzt, Gewinn und EPS gleich (z. B. Altria 23,3 gegen 20,1 Mrd $, mit und ohne Verbrauchsteuern);
  - 14: EPS gerundet oder auf anderer Basis (AbbVie 2,36 gegen 2,37; Honeywell, Amphenol);
  - 25: kein Yahoo-Abschluss zum exakt gleichen Stichtag, darunter 52/53-Wochen-Jahre;
  - 2: Yahoo ohne Gesamtschulden;
  - 1: weder Gewinn noch EPS gleich.
- **3 der 27** haben andere Ursachen: Brown & Brown und Chevron (Abschluss ohne EBIT, ROIC-Marge gegen SEC-Umsatz, 0,2–0,7 Punkte) sowie Camden (siehe Grenzen).

**Regel** (Entscheidung des Nutzers, `enrich_matching_annual`):
- Stichtag ±7 Tage (`ABGLEICH_STICHTAG_TAGE`), gleiche Währung und Periodenart.
- Jahresgewinn gleich (0,1 %) und zusätzlich Umsatz (0,1 %) oder EPS (1 Cent oder 0,5 %).
- Abweichender Umsatz oder EPS blockiert nicht mehr, wird aber nie übernommen:
  - ohne gleichen Umsatz nur umsatzunabhängige Beträge (`ABGLEICH_OHNE_UMSATZ`: Schulden, Kasse, Bilanzsumme, Eigenkapital, Verbindlichkeiten, operativer Cashflow, Investitionen, Zinsaufwand);
  - kein Bruttogewinn, EBIT, EBITDA oder Wachstum;
  - EPS und Aktienzahl nur bei gleichem EPS.
- Fehlt der Gewinn auf einer Seite, gilt die alte strenge Regel: exakter Stichtag, Umsatz und EPS gleich.
- Herkunft: `field_sources` mit `matched_fields` und bei abweichendem Stichtag `quelle_stichtag`. Die App zeigt beides unter „Berechnung und Datenqualität“.

**Probelauf** (Funktion auf den Abschlüssen von main mit dem gespeicherten Yahoo-Abschluss):

| | vorher | nachher |
|---|---|---|
| SEC-Abschlüsse ohne Gesamtschulden | 75 | 14 |
| F3-Titel mit Gesamtschulden | 0 von 27 | 23 von 27 |

Zusätzlich ergänzt:
- Zinsaufwand 58, Verbindlichkeiten 62;
- EBITDA 29;
- Kasse 18, Investitionen 18;
- Bruttogewinn 14 (nur bei gleichem Umsatz).

Leasing (385 Blöcke mit Diagnose): 36 bisher offene Titel werden eingeordnet, 17 als „enthalten“ und 19 als „nicht enthalten“. Kein eingeordneter Titel ändert die Richtung.

**Verzerrung:** Ein Gewinn, der zufällig auf 0,1 % gleich ist, reicht allein nie. Ein zweiter Anker muss passen, und Beträge, die von der Umsatzabgrenzung abhängen, werden ohne gleichen Umsatz nicht übernommen. Die Nettoschulden kommen jetzt öfter aus SEC plus Yahoo statt aus ROIC. Beide beziehen sich auf dasselbe Geschäftsjahr, die Abgrenzung kann aber leicht abweichen.

**Grenzen:**
- Weiter ohne Gesamtschulden: 14 Titel, davon 8 ohne Yahoo-Abschluss, 3 mit Gewinn verschieden, 2 mit Yahoo ohne Schulden und 1 mit nur gleichem Gewinn.
- Camden (REIT) meldet kein `Revenues`. Der ASC-606-Umsatz (13 Mio. $ statt 1,57 Mrd. $) bleibt Primärumsatz. Margen und Umsatzkennzahlen von Camden sind deshalb falsch; das ist ein eigener Punkt.
- Weitere Titel mit SEC-Umsatz mehr als 10 % neben Yahoo, offen: M&T, Huntington, American Express (Banken und Finanzierer, Zinserträge), Republic Services, Altria, Blackstone (Abgrenzung).

## Umsatz-Ersatz bei mehr als 10 % Abweichung (2. Dezember 2026)

**Messung** (Lauf 01.12.2026, SEC-Abschlüsse mit Yahoo-Abschluss desselben Jahres): Bei 13 Titeln weicht der SEC-Umsatz um mehr als 2 % ab, bei 7 um mehr als 10 %. Bei allen 7 sind Gewinn und EPS gleich, die Periode ist also doppelt belegt.

| Titel | SEC-Umsatz | Yahoo-Gesamtumsatz | Ursache |
|---|---|---|---|
| Camden (REIT) | 0,013 Mrd $ | 1,574 | nur ASC 606, ohne Mieterlöse; `Revenues` fehlt |
| M&T Bank | 1,657 | 9,632 | nur ASC 606, ohne Zinserträge |
| Huntington | 1,562 | 8,131 | nur ASC 606, ohne Zinserträge |
| American Express | 41,304 | 72,230 | nur ASC 606, ohne Zins- und weitere Erträge |
| Republic Services | 19,027 | 16,591 | Abgrenzung des Tags `Revenues` |
| Altria | 23,279 | 20,139 | mit Verbrauchsteuern |
| Blackstone | 14,450 | 12,410 | Abgrenzung des Tags `Revenues` |

**Regel** (Entscheidung des Nutzers, `enrich_matching_annual`, Methode `umsatz_ersatz_gesamtumsatz_v1`):
- Weicht der SEC-Umsatz um mehr als 10 % (`UMSATZ_ERSATZ_SCHWELLE`) vom Gesamtumsatz der Zweitquelle ab und sind Gewinn und EPS gleich, gilt der Gesamtumsatz der Zweitquelle.
- Das Umsatzwachstum kommt dann ebenfalls aus der Zweitquelle; ohne Zweitwert bleibt es offen.
- Gewinn, EPS, EBIT und Bilanz bleiben SEC. Bruttogewinn, EBIT und EBITDA der Zweitquelle werden nicht übernommen.
- Kennzeichnung in `field_sources.revenue`: Methode, ersetzter Wert und Quelle, Abweichung, Grund, Abgleichsfelder.
- Unter 10 % Abweichung bleibt der SEC-Umsatz, z. B. Chevron 2,5 % oder Versicherer bis 3,5 %.
- **App:** `pruefeUmsatzErsatz` prüft die Kennzeichnung beim Lesen erneut (Methode, ersetzter Wert, Abweichung über 10 %, Gewinn und EPS abgeglichen, gleicher Stichtag, Quelle). Ohne Beleg gilt der ersetzte SEC-Wert, und das Wachstum bleibt offen. Der Ersatz erscheint unter „Berechnung und Datenqualität“.

**Probelauf** (Abschlüsse von main):

| Titel | Umsatz | Umsatzwachstum | operative Marge |
|---|---|---|---|
| Camden | 0,013 → 1,574 Mrd $ | +81,7 % → +1,9 % | — |
| American Express | 41,3 → 72,2 | +6,4 % → +9,5 % | — |
| M&T | 1,66 → 9,63 | +7,5 % → +4,3 % | — |
| Huntington | 1,56 → 8,13 | +6,4 % → +10,2 % | — |
| Altria | 23,3 → 20,1 | −3,1 % → −1,5 % | 42,5 % → 49,2 % |
| Republic Services | 19,0 → 16,6 | +3,3 % → +3,5 % | 17,4 % → 19,9 % |
| Blackstone | 14,5 → 12,4 | +9,2 % → +13,5 % | — |

**Verzerrung:**
- Der Ersatz greift nur bei doppelt belegter Periode (Gewinn und EPS gleich) und deutlicher Abweichung.
- Er ändert keinen Gewinn und keinen Schuldenwert. Er wirkt nur auf umsatzbezogene Kennzahlen: Kurs-Umsatz, Margen, Wachstum und die EPV-Rechnung (Marge × Umsatz).
- Bei Altria und Republic wird der Umsatz kleiner und die Marge höher. Das entspricht der üblichen Abgrenzung (ohne Verbrauchsteuern).

**Grenzen:**
- Die Tag-Ursache ist nur für Camden und die drei ASC-606-Fälle belegt. Bei Republic Services und Blackstone ist nicht geprüft, warum `Revenues` abweicht.
- Abweichungen von 2–10 % bleiben stehen: Ameriprise, Brown & Brown, Chevron, KeyCorp, Arch Capital, EQT.

## Umsatz-Tag mit Verbrauchsteuern (14. Dezember 2026)

**Anlass:** Bei J (Jacobs) und HRL (Hormel) fehlte der Jahresabschluss des Geschäftsjahres 2026, obwohl der 10-K vorliegt (`sec_jahre`: J bis 02.10.2026, HRL bis 25.10.2026). In der Bewertung galt deshalb noch das Geschäftsjahr 2025. Bei J blieb die Prognose gesperrt.

**Ursache (Fehler im eigenen Code):** `sec_annual` kannte den Tag `RevenueFromContractWithCustomerIncludingAssessedTax` nicht. Ohne Umsatz kam kein SEC-Abschluss zustande, es galt nur Yahoo. Das SEC-Umsatzarchiv (`risk_precompute/sec_revenue_history.py`) führt den Tag seit dem 20.11.

**Messung** (439 Titel mit SEC-Umsatzreihe):

| Konzept des jüngsten Jahres | Titel | in `sec_annual` |
|---|---|---|
| `RevenueFromContractWithCustomerExcludingAssessedTax` | 227 | ja |
| `Revenues` | 185 | ja |
| `RevenueFromContractWithCustomerIncludingAssessedTax` | 18 | **nein → jetzt ja** |
| `Revenue` (IFRS, 20-F: AZN, BP, GSK, RIO, UL, WPP, TRI, CCEP, FER) | 9 | nein, gewollt (nur US-GAAP-10-K) |

Die 18 Titel: AKAM, ARE, BALL, CPRT, CRWD, DUK, HAL, HRL, J, JBHT, KHC, NCLH, NEE, ODFL, SJM, TJX, VLO, WYNN.
- Bei 15 ist der SEC-Umsatz gleich dem heutigen Yahoo-Abschluss.
- Abweichend: ARE +2,8 %, DUK −1,5 %, NEE −5,9 %. Das Kundenumsatz-Feld ist dort nur ein Teil des Gesamtumsatzes.
- Die Abweichungen liegen unter der Schwelle des Umsatz-Ersatzes (10 %). Gilt der SEC-Umsatz, verschieben sich die Margen leicht nach oben (NEE etwa +6 % relativ). Das ist dieselbe Grenze wie beim schon genutzten ASC-606-Feld ohne Steuern.

**Regel:** Der Tag steht an letzter Stelle, wie in `sec_revenue_history.CONCEPTS`. Gesamtumsatz und ASC 606 ohne Steuern gehen vor.

**Wirkung:**
- Ab dem nächsten `fundamentals-daily`: Die 18 Titel bekommen den geprüften SEC-10-K-Abschluss, mit Abgleich gegen Yahoo (`enrich_matching_annual`). J und HRL bekommen das Geschäftsjahr 2026.
- Ein lokaler Probelauf ist nicht möglich, weil companyfacts nur im Workflow mit `SEC_USER_AGENT` abgerufen werden. Nach dem Lauf prüfen: Abschlussquelle, Stichtag und Umsatz der 18 Titel, sowie EPS-Prüfung und Prognose bei J.

**Übrige Titel mit neuerem Geschäftsjahr als dem Abschluss (18 von 20):** alle innerhalb der 120-Tage-Frist (`annual_overdue_120d_v1`: 0 überfällig).
- 7 US-Titel ohne eingereichten 10-K: A, ADBE, AVGO, DE, HPE, KEYS, SNPS.
- 11 Titel, bei denen Yahoo das neue Jahr noch nicht liefert: 3697.T, 4751.T, CPG.L, DPLM.L, EZJ.L, IFX.DE, IMB.L, NDA.DE, SGE.L, TKA.DE, TUI1.DE.

**Test:** `test_sec_revenue_including_assessed_tax_last`.
- Abschluss und Wachstum aus dem Tag.
- Rangfolge der drei vorrangigen Tags.
- Negativfälle: falsche CIK, 10-Q, zu kurze Periode, 8-K.

## Stichtag bei 52/53-Wochen-Jahren (`stichtag_5253_v1`, 16. Dezember 2026, P35)

**Befund (eigener Fehler).** Yahoo und ROIC führen das Geschäftsjahr mit dem Monatsende (Apple 30.09.2026). SEC führt den echten Stichtag (26.09.2026). An drei Stellen galt der SEC-Abschluss deshalb als älter:

- `build_supplement`: SEC nur, wenn `sec.end >= annual.end`;
- `preserve_annual`: Der alte Block bleibt, wenn sein Stichtag später ist;
- App `applySupplement`: kein Abschluss vor der ROIC-Periode.

Betroffen sind 33 Titel, darunter AAPL, NVDA, PEP, INTC, KHC, COST, AZO, NTAP und HAS. Ihr Yahoo-Block stammte vom 07.12. Er war älter als die 7 Tage, die die App für den Jahresabschluss zulässt. Bei allen 33 fiel der Abschluss deshalb weg, und die App rechnete nur mit der ROIC-Zeile. AMAT hatte den SEC-Block (25.10.), die App verwarf ihn gegen die ROIC-Periode 31.10.

**Regel.** Ein Stichtag gilt erst als älter, wenn er mehr als `ABGLEICH_STICHTAG_TAGE` = 7 Tage vor dem anderen liegt (`stichtag_aelter`). Diese Toleranz gilt im Exporter für beide Stellen und in der App (`STICHTAG_5253_TAGE`). Ein 52/53-Wochen-Jahr endet höchstens 6 Tage vor dem Monatsende. Zwei echte Geschäftsjahre liegen rund 365 Tage auseinander und bleiben getrennt.

**Probelauf** (1.342 Titel, Eingaben vom 15.12., Uhr fest auf 15.12. 23:30 UTC):

| Variante | Ergebnis |
|---|---|
| Stichtag der 33 Titel auf SEC verschoben, Abrufzeit frisch, Code von main | Abschluss nur bei KHC angewandt (ohne ROIC-Periode) |
| dieselben Eingaben, neuer Code | Abschluss bei allen 33 angewandt (inklusive AMAT) |

- Mit dem neuen Code ändern sich 116 Titel, die übrigen über Peer-Mediane:
  - Fair Value bei 96;
  - Verlässlichkeit bei 14;
  - Urteil bei 2: AMAT beobachten → meiden (Fair Value 409,79 → 277,15), NTAP kauf → meiden (249,94 → 142,39).
- Weitere große Änderungen:
  - INTC 46,30 → 19,98;
  - LITE 247,34 → 384,37;
  - KHC 38,41 → 25,18;
  - RL 467,79 → 393,58;
  - TPR 183,44 → 159,18.
- CRL: Die Kappung auf das Analystenziel entfällt, die Upside zeigt −69,8 % statt 10,8 %.
- Mit dem neuen Exporter und dem alten App-Code bliebe der Zustand wie heute. Ohne Deploy der App ändert sich also nichts.

**Grenzen.**
- Im Probelauf blieben die Beträge die von Yahoo; verschoben wurden nur Stichtag und Abrufzeit. Mit dem echten SEC-Block ist der Umsatz bei 31 Titeln gleich, bei HAS 14 % höher und bei NTAP 9,9 % niedriger. Bei HAS greift die Regel `umsatz_ersatz_gesamtumsatz_v1`, wenn Gewinn und EPS passen.
- AZO und COST fehlt im Yahoo-Abschluss das verwässerte EPS. Ihre KGV-Methoden fehlten im Probelauf deshalb. Die SEC liefert das EPS, nachprüfbar erst nach dem nächsten `fundamentals-daily`.
- BALL und HAL bleiben bei Yahoo. Die Ursache ist ohne die companyfacts-Daten nicht geklärt.

**Verzerrung.** Der Fehler traf nur Firmen mit 52/53-Wochen-Jahr: Handel, Halbleiter, Konsumgüter. Ihr Abschluss fiel nach 7 Tagen weg, bei Firmen mit Monatsende nicht. Die Toleranz gleicht das aus. Sie lässt keinen echten Vorjahresabschluss als aktuell gelten.

**Tests.**
- `test_export_fundamentals.py`:
  - `test_stichtag_5253_wochen`;
  - `test_sec_block_mit_5253_stichtag_verdraengt_yahoo_monatsende`.
- App `tests/fundamental-supplement.test.mjs`: 4 Tage gilt, 8 Tage nicht.

## Korrektur: Umsatz-Ersatz hat nie gewirkt (29. Dezember 2026)

**Befund (eigener Fehler).** `umsatz_ersatz_gesamtumsatz_v1` sollte seit dem 2.12. bei 7 Titeln den Gesamtumsatz statt des SEC-Teilumsatzes einsetzen. In den gespeicherten Daten stand trotzdem immer der SEC-Wert. Gefunden in der nächtlichen Datenprüfung an Camden (13,0 Mio. statt 1.573,5 Mio. $).

**Ursache.** `collect` setzt den Gesamtumsatz richtig ein. Danach gleicht `preserve_annual` mit dem vorigen Stand ab. Dessen SEC-Teilumsatz galt dort als „Zweitquelle“ und ersetzte den Gesamtumsatz wieder. Die gespeicherte Kennzeichnung zeigt es: Quelle und ersetzte Quelle waren beide „SEC companyfacts“, der ersetzte Wert 1.573,5 Mio. $.

**Korrektur.**
- Nur eine andere Quelle als die der Primärdaten darf den Umsatz ersetzen.
- Ein schon eingesetzter Ersatz wird nicht zurückgenommen.
- Fehlt die Zweitquelle später, bleibt der Ersatz mit ursprünglicher Quelle und Abrufzeit höchstens 7 Tage stehen (bestehende Frist von `preserve_annual`). Danach gilt wieder der SEC-Umsatz.
- Schwelle, Abgleich von Gewinn und EPS und Kennzeichnung sind unverändert.

**Probelauf.**

| Titel (Stand 07.12.) | Zweitquelle, Mio. $ | gespeichert mit altem Code | mit neuem Code |
|---|---:|---:|---:|
| Camden | 1.573,5 | 13,0 | 1.573,5 |
| American Express | 72.230 | 41.304 | 72.230 |
| M&T Bank | 9.632 | 1.657 | 9.632 |
| Huntington | 8.131 | 1.562 | 8.131 |
| Altria | 20.139 | 23.279 | 20.139 |
| Republic Services | 16.591 | 19.027 | 16.591 |
| Blackstone | 12.410 | 14.450 | 12.410 |

- Der alte Code trifft im Nachbau alle 7 echt gespeicherten Werte.
- Der Abgleich der 1.728 heutigen Abschlüsse mit sich selbst liefert mit altem und neuem Code dasselbe Ergebnis.

**Grenze: heute keine Wirkung auf die Daten.** Yahoo liefert seit Anfang Dezember keine Umsatzzeile mehr (`umsatz_fehlt`), also fehlt die Zweitquelle. Die 7 Titel und Hasbro behalten den SEC-Umsatz, bis es wieder eine gibt. Die Korrektur verhindert nur, dass ein Ersatz erneut verloren geht. Die Summe der vier ROIC-Quartale läge vor; ob sie als Zweitquelle gelten darf, ist eine Methodenentscheidung.

**Verzerrung.** Ein zu kleiner Umsatz macht EV/Umsatz zu hoch (M&T, American Express), ein zu großer macht Margen zu klein (Altria, Republic Services). Beides traf nur diese US-Titel.

**Test:** `test_umsatz_ersatz_wird_nicht_zurueckgenommen_29_12_2026` (Rücknahme, Halten, Ablauf nach 7 Tagen, gleiche Quelle).
