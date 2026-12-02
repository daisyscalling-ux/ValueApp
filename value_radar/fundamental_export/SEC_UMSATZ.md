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
