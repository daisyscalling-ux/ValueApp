# Consolidated holding-company capital evidence

The manually supplied `BHCF20260630.ZIP` and `Financial_Download_Dictionary.xlsx`
produce `daten/regulatory/bhcf-import.json`. The importer stores source hashes,
dictionary rows and effective dates, reporting period, raw ratios and normalized
fractions. It does not publish the source spreadsheet or the full financial archive.

Dictionary sheet `Financial`: BHCAP793 (row 290) is CET1; BHCA7206 (243) is
Tier 1, BHCA7205 (242) total capital, BHCA7204 (241) Tier 1 leverage.
These are distinct ratios. Units are percentage points, as documented in the
Federal Reserve FR Y-9C HC-R form linked in the export. Normalize by 100 once.
No parent-only BHCP or advanced-approaches BHCW values are substituted.

## Repeat for a new quarter

Download the official FFIEC BHCF archive and current dictionary manually. The
FFIEC download currently requires an interactive browser check. No automated
bypass is implemented. Locally install `openpyxl`, then run from the repo root:

```sh
python value_radar/regulatory_export/import_bhcf.py --archive /path/BHCF20260630.ZIP --dictionary /path/Financial_Download_Dictionary.xlsx --output value_radar/daten/regulatory/bhcf-import.json
python -m unittest discover -s value_radar/regulatory_export -p 'test_*.py'
```

Review and commit the JSON through a PR. `regulatory-daily` automatically
rebuilds `holding-links.json` using the FDIC holding RSSD identifier. The daily
job does **not** refresh the manually supplied holding snapshot. Its age remains
visible and is marked stale after 180 days; original publication time is unknown.
The data is not approved for point-in-time backtests.

## Scope boundaries

A matching RSSD identifies a holding reporting entity, possibly an intermediate
US holding of a foreign bank. It does not establish the listed ultimate parent's
identity. Name-only universe matches remain review candidates. Reviewed entries
in `holding-stock-map.json` authorize capital observations for exact NYSE common
stock listings only. `holding_stocks.py` checks the holding identifier/name,
listing name, unique universe symbol, review dates and snapshot age. It publishes
the ratios and evidence in `coverage.json`; it never creates a score. FDIC entity
and holding reporting periods are retained separately, including mismatches.
LCR, credit quality at holding level, bank-specific capital requirements, and
insurer solvency remain separate work. Missing entries stay null, never zero.

Initial June 2026 archive: 3,599 unique entities; 380 with at least one selected
ratio. Rows without these ratios are counted, not presented as covered entities.

The initial reviewed set is JPM, BAC, C, GS, WFC, SCHW, COF, USB and PNC on NYSE.
Each listing has an issuer/SEC source plus the official uploaded RSSD/name record
and original archive hash. Names are only a drift check after this manual review,
not an automatic identity match. Preferred shares, other exchanges and bare ticker
aliases receive no inherited mapping. A new listing needs its own documented
review. Existing mappings expire on 2027-04-18 and require renewed evidence.
No Cloudflare UI change is included: this publishes the verified data layer for
the subsequent single-stock display integration.

## Bankkonzerne im Profil „Spezialfinanzierer“ (9. November 2026)

Goldman Sachs und Charles Schwab ordnet der Datenanbieter als „Investment Banks/Brokers“ ein. Beide reichen aber FR Y-9C ein und sind Bankholdings. Für Spezialfinanzierer mit geprüftem Kapital der Ebene `listed_consolidated_holding` gilt deshalb:
- `risk_review.py` (`valid_credit`) nimmt ihre Kreditqualität in den gleichen US-Periodenvergleich auf.
- `regulatory-context.ts` zählt bei ihnen Kapitalquote, Anforderung und LCR als erfüllte Nachweise, wie bei Banken.
- `reviewed-liquidity.json` enthält ihre Konzern-LCR aus dem 10-Q zum 30.06.2026: GS 126 % aus berücksichtigungsfähigen HQLA, Schwab 135 %. Beide Dokumente lädt der Workflow `sec-bank-filings`.

Andere Spezialfinanzierer bleiben unverändert.

## S&P-500-Banken (11. November 2026)

Mit dem vollständigen S&P 500 kamen 13 weitere US-Bankholdings ins Universum: KeyCorp, Huntington, Regions, M&T, Fifth Third, Citizens, Truist, Northern Trust, State Street, BNY, Morgan Stanley, American Express und Synchrony.

- **Zuordnung** (`holding-stock-map.json`): Alle 13 stehen im vorhandenen FR-Y-9C-Bestand vom 30.06.2026 (gleiche Archivprüfsumme). Je Eintrag:
  - RSSD-ID und Name exakt wie im FR Y-9C.
  - Stammaktie mit Ticker und Börse laut SEC EDGAR (`data.sec.gov/submissions`, abgerufen 11.11.2026); Vorzugsaktien mit eigenem Kürzel ausgeschlossen.
  - ISIN aus dem Universum.
  - Für fünf Emittenten sperren die IR-Seiten automatisierte Abrufe. Deshalb dient einheitlich der SEC-Eintrag als Notierungsbeleg.
- **Anforderung** (`fed-capital-requirements.json`): Werte aus Tabelle 1 derselben Fed-Veröffentlichung vom 24.06.2026 (gleiche Prüfsumme). Fußnoten werden als `note` mitgeführt:
  - † bei KeyCorp, Huntington, Regions, Fifth Third und Citizens: SCB stammt aus dem Stresstest 2024.
  - ^ bei Synchrony: SCB von 2,5 % angenommen, noch keine stresstestbasierte SCB.
  - Raymond James reicht FR Y-9C ein, steht aber nicht in der Fed-Tabelle und bleibt deshalb ohne Zuordnung.
- **Spezialfinanzierer:** Northern Trust, State Street, BNY, Morgan Stanley, American Express und Synchrony werden mit geprüftem Holdingkapital als Bank bewertet (Regel vom 09.11.2026, wie Goldman Sachs und Schwab).
- **Test:** `RegistryFileTests` prüft jeden Eintrag gegen den FR-Y-9C-Bestand und die Fed-Tabelle.

**Probelauf** (Kopie von main, coverage.json offline neu gebaut):

| | vorher | nachher |
|---|---|---|
| geprüfte Holdings | 9 | 22 |
| S&P 500 gefüllt / offen | 80,69 % / 3,24 % | 80,95 % / 3,01 % |
| je neue Bank gefülltes Gewicht | 45–65 | 60–65 |

Kein Titel verschlechtert sich.

**Offen:**
- LCR: Die 10-Q-Berichte Q3 2026 von 18 Banken stehen in `sec-bank-filings.json`, folgt in einem eigenen PR. Banken der Kategorie IV veröffentlichen keine LCR; das wird je Bank aus dem 10-Q belegt.
- Kreditqualität: braucht das FFIEC-BHCF-Archiv lokal (Download nur interaktiv).
- Der FR-Y-9C-Bestand vom 30.06.2026 gilt nur bis 180 Tage nach Stichtag. Bis Ende Dezember muss das Q3-Archiv importiert werden, sonst verlieren alle 22 Holdings ihre Kapitaldaten.

## LCR der US-Banken zum 30.06.2026 (11. November 2026)

Die Konzern-LCR muss denselben Stichtag haben wie das FR-Y-9C-Kapital, also den 30.06.2026. Quelle sind die 10-Q-Berichte Q2 2026. Sie werden über `sec-bank-filings.json` und den Workflow `sec-bank-filings` mit `SEC_USER_AGENT` geladen. Für die Ausnahmen kommen die 10-K-Berichte 2025 hinzu.

- **Mit Beträgen** (HQLA / Nettoabflüsse, gegengeprüft):
  - American Express 18.922 / 9.626 Mio. USD = 197 %
  - Morgan Stanley 319.165 / 246.717 = 129 %
  - Wells Fargo 414.240 / 347.085 = 119 %
- **Nur Quote** (`basis: ratio_only`, Entscheidung des Nutzers):
  - Bank of America 112 % (HQLA 684 Mrd.)
  - State Street 107 % (111,55 Mrd.)
  - BNY 111 % (198 Mrd. Durchschnitt)
  - Truist 113 % (92,8 Mrd.)
  - U.S. Bancorp 107,6 %
  - Capital One 165 %
- **Ausnahme Kategorie IV** (`exemptions`, wörtliches Zitat): M&T (10-Q), KeyCorp, Regions, Citizens (je 10-K 2025, Kategorie IV im 10-Q Q2 bestätigt).
- **Offen:**
  - PNC, Northern Trust: keine LCR-Zahl im 10-Q; Beträge stehen in separaten LCR-Offenlegungen. PNC ist seit 12.11.2026 erledigt (Abschnitt unten). Northern Trust bleibt offen, weil der Host automatisierte Abrufe sperrt.
  - Fifth Third: 10-K nennt nur „calibrated LCR requirements“, ab Q3 2026 Kategorie III.
  - Huntington: im 10-K ausgenommen, zum 30.06. nicht belegt, ab Q3 Kategorie III.
  - Synchrony: kein Beleg gefunden.

Prüfung in `holding_liquidity.py` und `holding-liquidity.ts` (identisch mit valueapp-cf). Die Fundstelle ist jetzt Pflichtfeld.

Mit dem FR-Y-9C-Import für Q3 werden alle Einträge auf den 30.09.2026 umgestellt; die Q3-10-Q liegen bereits in `sec-bank-filings.json`.

**Probelauf** gegen main: US-LCR vorhanden 4 → 13, bewusst außerhalb 4, offen 19 → 6. S&P 500 offen 1,18 → 0,99 %. Kein Titel schlechter.

## LCR aus der gesetzlichen Offenlegung der Bank: PNC (12. November 2026)

US-Banken der Kategorien I–III müssen die LCR vierteljährlich auf der eigenen Website offenlegen (12 CFR 249 Subpart J, §§ 249.90–249.91), mit HQLA, Abflüssen und Zuflüssen im Quartalsdurchschnitt. Diese Offenlegung liegt nicht bei der SEC. Bisher galten nur SEC-Dokumente.

Neue Quellenart `sourceKind = bank_lcr_public_disclosure` in `reviewed-liquidity.json`:
- Pflicht: https, SHA-256 der Originaldatei, Fundstelle und Beträge (`basis = amounts`, HQLA / Nettoabflüsse gegen die Quote geprüft, Toleranz 0,5 Prozentpunkte).
- Eine reine Quote reicht bei dieser Quellenart nicht.
- Ohne `sourceKind` gilt weiterhin nur sec.gov.
- Geprüft in `holding_liquidity.py` und `holding-liquidity.ts` (identisch mit valueapp-cf). Die App nennt die Quelle („gesetzliche LCR-Offenlegung der Bank“) und zeigt die Prüfsumme.

PNC, Stichtag 30.09.2026:
- „PNC Liquidity Coverage Ratio Disclosure as of September 30, 2026“, verlinkt auf investor.pnc.com, Bereich Regulatory Disclosures.
- Table 1, PDF-Seite 4: HQLA 114.040 Mio. USD, bereinigte Nettoabflüsse 107.493 Mio. USD, LCR **106 %** (gerechnet 106,09 %).
- sha256 `ef5b8b82…`.

Verzerrung: Keine. Die Offenlegung ist die Pflichtquelle, aus der auch die 10-Q-Angaben anderer Banken stammen. Banken mit Kategorie-IV-Ausnahme werden dadurch nicht anders behandelt.

Probelauf (Kopie von main a8a22235): NYSE:PNC LCR befüllt, sonst keine Änderung. Notierungen ohne Lücke 1.260 → 1.261.

## Kreditqualität aller 22 Holdings, Archiv neu eingelesen (12. November 2026)

Der Nutzer hat die BHCF-Archive zum 31.03., 30.06. und 30.09.2026 bereitgestellt. Für den 30.06. hat die FFIEC eine korrigierte Datei veröffentlicht: SHA-256 `3cfbb530…` statt `a995a394…`. Geändert sind nur zwei Holdings außerhalb unserer Zuordnung (RSSD 2531245 und 5586741). Bei den 22 zugeordneten Holdings sind die Kapitalquoten identisch.

Vorgehen:
- Kapital (`bhcf-import.json`) und Kreditqualität (`bhcf-credit-quality.json`) stammen aus derselben neuen Datei. `regulatory_credit.py` verlangt gleiche Periode und gleiche Prüfsumme.
- `holding-stock-map.json`: Die Prüfsumme der Holding-Belege ist für alle 22 Einträge nachgeführt. RSSD und Name wurden vorher gegen die neue Datei geprüft.
- Ohne neues Datenwörterbuch übernehmen beide Importer die Felddefinitionen aus dem letzten, gegen das Wörterbuch (SHA `26c40652…`) geprüften Import (`--reviewed-definitions`, Kennzeichnung `definitions_source.kind = previous_reviewed_import`).
  - Voraussetzungen: dieselben Codes und Kennzahlen, Beschreibung unverändert, Gültigkeitszeitraum umfasst den Stichtag, Einheit angegeben, Prüfsumme des Wörterbuchs bekannt.
  - Sonst bricht der Import ab.
- Die Archive selbst werden nicht veröffentlicht.

Ergebnis:
- Kreditqualität für alle 22 Holdings, bisher 9.
- Probelauf: 13 US-Banken neu gefüllt (HBAN, NTRS, AXP, BNY, CFG, FITB, KEY, MS, MTB, RF, STT, SYF, TFC). Sonst keine Änderung.
- Spanne „notleidend + 90 Tage überfällig“: 0,01 % (Schwab) bis 2,0 % (Synchrony).

Bewusst auf dem 30.06. geblieben:
- Die geprüften LCR-Werte aus den 10-Q-Berichten sind an diesen Stichtag gebunden.
- Das Holdingkapital gilt höchstens 180 Tage, zum 30.06. also bis 27.12.2026.
- Vorher steht der Wechsel auf den 30.09. an: Kapital und Kreditqualität aus `BHCF20260930.ZIP` sowie die LCR-Werte aus den Q3-10-Q neu prüfen.
- Die Datei zum 30.09. enthält nur die 429 Holdings mit Quartalsmeldung; darunter sind alle 22 zugeordneten.

## Umstellung der US-Banken auf den 30.09.2026 (12. November 2026)

Grund: Das Holdingkapital gilt höchstens 180 Tage; der Stand zum 30.06. wäre am 27.12.2026 abgelaufen. Kapital, Kreditqualität und LCR müssen denselben Stichtag haben.

- **Kapital und Kreditqualität** kommen aus `BHCF20260930.ZIP` (SHA `c84ab31d…`, 429 Holdings mit Quartalsmeldung, darunter alle 22 zugeordneten). Die Felddefinitionen sind über zwei Quartale übernommen; der Hash des geprüften Wörterbuchs (`26c40652…`) wird mitgeführt.
- **Eigener Fehler, behoben:** `carried_definitions` fand diesen Hash bei verketteter Übernahme nicht (`definitions_source`). Neuer Test dafür.
- **Holding-Zuordnung:** Prüfsumme nachgeführt; RSSD und Namen gegen die Q3-Datei geprüft.
- **LCR aus den 10-Q zum 30.09.2026** (`reviewed-liquidity.json`, gültig bis 29.03.2027):

| Grundlage | Banken |
|---|---|
| Beträge gegengeprüft (≤ 0,5 Pp.) | Citigroup 114 %, JPMorgan 113 %, Goldman Sachs 132 %, Schwab 125 %, American Express 226 %, Morgan Stanley 133 %, Wells Fargo 122 % |
| Nur Quote | Bank of America 113 %, State Street 106 %, BNY 111 %, Truist 110 %, U.S. Bancorp 109,1 %, Capital One 163 % |
| Keine LCR-Pflicht, belegt | M&T (Zitat im 10-Q Q3), KeyCorp und Regions (Zitat im 10-K 2025, Kategorie IV im 10-Q Q3 bestätigt) |
| Offen | Citizens (Kategorie IV im 10-Q Q3 nicht bestätigt; die Ausnahme wird nicht fortgeschrieben), PNC und Northern Trust (keine Zahl im 10-Q) |

Die 10-Q von Citigroup, JPMorgan, Goldman Sachs und Schwab hat der Workflow `sec-bank-filings` geladen. Die Zugangsnummern hat er selbst mit `SEC_USER_AGENT` ermittelt (eigener PR „SEC-Abruf: Zugangsnummer per Workflow“).

Probelauf gegen main: Alle 22 Holdings stehen auf dem 30.09. LCR bei 13, Kreditqualität und Kapitalanforderung bei 22. Einzige Änderung in der Messung: Bei Citizens ist die LCR jetzt offen statt „bewusst außerhalb“.

Nächste Termine:
- Die Prüfung der Fed-Kapitalanforderungen (`fed-capital-requirements.json`) läuft am 31.03.2027 ab (am 01.12.2026 erneuert; Begründung und G-SIB-Zuschläge 2027 in `risk_precompute/PRUEFFRISTEN.md`).
- Das Q4-Archiv und die 10-K 2026 erscheinen ab Februar 2027.
