# Prüffristen (Stand 16.11.2026)

`review_deadlines.py` listet alle Fristen, ohne etwas abzurufen. Es gibt zwei Arten:
- ausdrückliche Prüfdaten in kuratierten Dateien (`reviewExpires`, `review_expires`, `mappingReviewExpires`);
- abgeleitete Fristen: Stichtag + 270 Tage für internationale Bankkennzahlen, + 310 Tage für die gesonderte Kreditqualität (CR1, seit 17.12.2026, `INTL_BANKS.md`).

daily-risk schreibt die Fristen der nächsten 60 Tage in die Zusammenfassung jedes Laufs. Abgelaufene Werte zählen nicht mehr; die Kennzahl wird dann offen mit Grund, nicht falsch.

## Fällig bis Jahresende

| Ablauf | Was | Erneuerung | frühestens |
|---|---|---|---|
| ~~26.12.2026~~ 04.02.2027 | Kreditqualität (CR1) von 7 japanischen Banken: MUFG, SMFG, Mizuho, SMTH, Shizuoka, Chiba, Yokohama; Stichtag 31.03.2026 | CR1 zum 30.09.2026 aus den Halbjahres-Offenlegungen (Basel III, Pillar 3) der Banken, wie bei der Erstprüfung in `reviewed-key-metrics.json`; Höchstalter seit 17.12.2026 310 Tage | Mitte bis Ende Januar 2027 (Vorjahr: SMFG 15.01., MUFG 27.01.; gesetzliche Frist 31.01.) |
| ~~31.12.2026~~ 31.03.2027 | Fed-Kapitalanforderungen (CET1) der US-Banken | erneuert am 01.12.2026, siehe unten | — |
| ~~31.12.2026~~ 31.03.2027 | Crédit Agricole: Einheitenkorrektur der Säule-2-Anforderung (P2R 2026) | erneuert am 01.12.2026, siehe unten; danach SREP-Mitteilung für 2027 | — |

## Fed-Kapitalanforderungen (geprüft am 16.11.2026)

**Was feststeht:**
- Das Dokument vom 24.06.2026 ist unverändert (SHA-256 gleich) und laut Fed-Seite weiterhin die neueste Fassung.
- Laut Board-Beschluss vom Februar 2026 bleiben die Stresskapitalpuffer bis 2027 unverändert.

**Offen:** Ob sich die G-SIB-Zuschläge der Banken zum 01.01.2027 ändern. Wegen dieser Möglichkeit wurde die Frist auf den 31.12. gelegt. Beleg wären die Angaben der Banken zum erwarteten Zuschlag im 10-Q für Q3 2026. Die SEC-Abrufe laufen mit dem User-Agent-Secret nur in der Pipeline.

**Erst wenn die Zuschläge bestätigt sind:** Frist bis 30.06.2027 verlängern, also vor der nächsten Jahresveröffentlichung. Bis dahin keine Verlängerung.

## Erneuerung am 01.12.2026 (Fed und Crédit Agricole, Frist jetzt 31.03.2027)

**Fed-Kapitalanforderungen:**
- Fed-Seite: neueste Fassung weiterhin `large-bank-capital-requirements-20260624.pdf`, SHA-256 unverändert (`7a628b43…`).
- Tabelle 1, Fußnote *: Der G-SIB-Zuschlag in der Tabelle ist der ab 01.01.2026 gültige. Die Werte gelten also für jeden Kapitalstichtag im Jahr 2026, auch für den 31.12.2026.
- Stresspuffer: laut 10-Q Q3 2026 (State Street) bis 30.09.2027 unverändert.
- Zuschläge ab 01.01.2027 laut 10-Q Q3 2026 (Artefakt `sec-bank-filings` vom 12.11.2026):

| Bank | 2026 | ab 01.01.2027 | Beleg |
|---|---|---|---|
| Bank of America | 3,0 % | **3,5 %** | „on January 1, 2027, the Corporation’s G-SIB surcharge will increase by 50 bps … to 3.5 percent under Method 2“ |
| Goldman Sachs | 3,5 % | 3,5 % | „3.5% for 2026 and 2027“ |
| State Street | 1,0 % | 1,0 % | „will remain at 1.0% through December 31, 2027“ |
| Citigroup | 3,5 % | 3,5 % | 10-K 2025: „For 2026 and 2027, Citi’s GSIB surcharge under method 2 will remain at 3.5%“ |
| Morgan Stanley | 3,0 % | 3,0 % (abgeleitet) | 10-K 2025: Anstieg 3,0 → 3,5 % „would not take effect before January 1, 2028“ |
| JPMorgan | 4,5 % | offen | 10-K 2025 nennt nur 2026 (4,5 %) und für 2028 5,5 % (10-Q Q3) |
| Wells Fargo | 1,5 % | offen | 10-K 2025 und 10-Q Q3 nennen nur 2026 |
| BNY | 1,5 % | offen | 10-K 2025 ohne Angabe, 10-Q Q3: „subject to change“ |

- **Neue Frist 31.03.2027:** Die Prüfung vergleicht nur Kapitalstichtage bis zur Frist (`capital.period ≤ reviewExpires`). Der nächste Stichtag nach dem 31.12.2026 ist der 31.03.2027, dessen FR Y-9C erst ab Mitte Mai erscheint. Bis dahin ist die Frist abgelaufen. So wird kein Stichtag aus 2027 mit den Zuschlägen von 2026 verglichen; Bank of America würde sonst um 0,5 Punkte zu gut aussehen.
- Quellen: 10-Q Q3 2026 (Artefakt `sec-bank-filings` vom 12.11.2026) und 10-K 2025 (Artefakt vom 01.12.2026, Lauf 46686627622; Prüfsummen im `manifest.json` des Artefakts).
- **Bis 31.03.2027 nötig:**
  - neue Fed-Tabelle, oder
  - je Bank der Zuschlag 2027. Belegt sind 5 von 8: Bank of America 3,5 % (Anstieg), Goldman 3,5 %, State Street 1,0 %, Citigroup 3,5 %, Morgan Stanley 3,0 %. Offen sind JPMorgan, Wells Fargo und BNY; Quelle wären das 10-K 2026 (Ende Februar 2027) oder die Fed-Tabelle.

**Crédit Agricole S.A.:**
- Pflichtmitteilung vom 31.10.2025 über MFN erneut abgerufen: Wortlaut gleich (P2R 1,65 % und CET1-Anforderung 8,8 % ab 01.01.2026), Prüfsumme der Seite neu (`02b8b1e6…`, eingebettete Seitenteile ändern sich).
- Eine Mitteilung für 2027 liegt noch nicht vor (MFN-Liste bis 30.10.2026, im Vorjahr kam sie am 31.10.).
- Die P2R 2026 gilt für alle KM1-Stichtage bis 31.12.2026. Die Korrektur greift nur bei exakt gleichem gemeldeten Wert (0,9281) und wenn die korrigierte Anforderung höchstens 0,1 Punkte von 8,8 % abweicht. Ein KM1 zum 31.03.2027 erscheint erst nach der Frist.
