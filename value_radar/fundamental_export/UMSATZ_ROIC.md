# Jahresumsatz aus ROIC bei US-Titeln (`umsatz_roic_jahr_v1`, 29. Dezember 2026, P97)

**Anlass:** Bei einigen US-Titeln nennt die SEC-Datenschnittstelle nur einen Teil des Umsatzes oder grenzt ihn anders ab. Die Regel `umsatz_ersatz_gesamtumsatz_v1` (02.12.2026) sollte das mit dem Yahoo-Umsatz berichtigen. Sie hat aus zwei Gründen nie gewirkt:
- **Eigener Fehler:** Der Abgleich mit dem Vortag setzte den Ersatz wieder zurück (ValueApp#554).
- **Quelle:** Yahoo liefert seit Anfang Dezember keinen Jahresumsatz mehr.

**Entscheidung des Nutzers (29.12.2026):** Der ROIC-Jahreswert aus `daten/roic_archiv` gilt als zweite Quelle. Bei allen 6 Titeln mit früherem Yahoo-Wert (Camden, American Express, M&T, Huntington, Altria, Republic Services) ist er genau gleich.

## Regel

Alles nötig, sonst bleibt der SEC-Umsatz:

| Prüfung | Grenze |
|---|---|
| Abschluss | SEC, USD; ROIC-Archiv mit gleicher Notierung, ISIN und Währung |
| Frische | Jahreswert von ROIC zuletzt vor höchstens 30 Tagen geliefert |
| Stichtag | ±7 Tage (52/53-Wochen-Jahre) |
| Abweichung SEC gegen ROIC | mehr als 10 % |
| Summe der vier ROIC-Quartale | auf 1 % gleich dem ROIC-Jahreswert |
| Gewinn der vier Quartale | auf 0,1 % gleich dem SEC-Gewinn |
| Yahoo-Quartale | mindestens 2, alle auf 2 % gleich |

- Das Wachstum kommt aus den beiden ROIC-Jahreswerten; ohne Vorjahr bleibt es offen.
- Gewinn, EPS, EBIT und Bilanz bleiben SEC.
- Ein Ersatz mit dem Yahoo-Jahreswert hat Vorrang.
- Der Ersatz wird bei jedem Lauf neu belegt. Vor dem Abgleich mit dem Vortag stellt `ohne_ersatz` den SEC-Wert wieder her, damit sich der Fehler vom 02.12. nicht wiederholt.
- `field_sources.revenue` trägt Methode, ersetzten Wert, Belegzahlen, Prüfsumme und Abrufdatum. Die App rechnet den Beleg nach und zeigt den Hinweis unter „Berechnung und Datenqualität“. Ohne Beleg gilt dort der SEC-Umsatz, das Wachstum bleibt offen.

Die Schwellen sind gesetzt, nicht kalibriert. 10 % stammt aus der Regel vom 02.12.

**Warum nicht das EPS als Beleg?** Bei Altria, Republic Services und Hasbro fehlt es in den ROIC-Quartalen. Die Yahoo-Quartale sind dafür ein Beleg aus einer anderen Quelle.

## Probelauf (1.342 Titel, gegen main ohne die Regel)

| Titel | Umsatz SEC → ROIC (Mrd. $) | Wachstum | Fair Value ($) | Gesamtnote |
|---|---|---|---|---|
| Camden | 0,013 → 1,574 | +81,7 % → +1,9 % | gleich | 51 → 46 |
| American Express | 41,3 → 72,2 | +6,4 % → +9,5 % | gleich | 54 → 55 |
| M&T | 1,66 → 9,63 | +7,5 % → +4,3 % | gleich | 35 → 32 |
| Huntington | 1,56 → 8,13 | +6,4 % → +10,2 % | offen | gleich |
| Altria | 23,3 → 20,1 | −3,1 % → −1,5 % | 69,98 → 73,44 | 65 → 66 |
| Republic Services | 19,0 → 16,6 | +3,3 % → +3,5 % | 152,69 → 156,97 | 41 → 42 |
| Hasbro | 5,37 → 4,70 | +13,1 % → +13,7 % | 65,93 → 58,76 | gleich |
| Raymond James | 17,5 → 15,5 | +10,2 % → +12,2 % | gleich | gleich |

Kein Urteil und kein weiterer Titel ändert sich. EV/Umsatz ist bei 7 Titeln berichtigt (M&T 13,15 → 2,26).

Abgelehnt:
- **Honeywell:** Ein ROIC-Quartal ist falsch (22,7 statt 6,9 Mrd. $). Der ROIC-Jahreswert gleicht dem SEC-Umsatz.
- **Blackstone:** ROIC nennt 14,9 Mrd. $, der SEC-Wert (14,5) weicht um weniger als 10 % ab. Yahoo nannte früher 12,4; welcher Wert richtig ist, ist ungeklärt.

## Verzerrung und Grenzen

- Der Fehler wirkte in beide Richtungen: Camden und M&T bekamen zu viele Punkte für Wachstum, American Express und Huntington zu wenige. Bei Altria und Republic Services war die Marge zu niedrig.
- Hasbros Fair Value sinkt, weil der kleinere Umsatz den Ertragswert mindert.
- Jahreswert und Quartale stammen vom selben Anbieter. Unabhängig belegt sind nur der Gewinn (SEC) und 2 bis 3 Quartale (Yahoo).
- Abweichungen von 2 bis 10 % und Titel ohne SEC-Abschluss bleiben, wie sie sind.

**Tests:** `test_umsatz_roic.py` (5), App `tests/umsatz-ersatz.test.mjs` (2 neue).
