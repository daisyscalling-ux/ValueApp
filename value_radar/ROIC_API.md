# ROIC-API: Nutzung, Tarif und Probe

Stand 20.12.2026. Tarif laut Nutzer: **Individual**.

Laut Preisliste von roic.ai umfasst der Tarif:
- 300 Abrufe je Minute;
- 5 Jahre Historie für Jahresabschlüsse, Kurse, Kennzahlen und Devisen;
- 20 Quartale;
- den Sammelabruf der letzten Kurse;
- Börsenzeiten und Feiertage.

Nicht enthalten (erst ab Professional): Earnings-Kalender, Bulk-Downloads, Filings, bearbeitete Transkripte, Folien, Audio sowie eine Historie über 5 Jahre hinaus.

Quellen:
- Doku: https://www.roic.ai/api/docs
- Spezifikation: https://api.roic.ai/openapi.json (v3.0.0)
- Preisliste: https://roic.ai/pricing

## Korrektur 11.12.2026: HTTP 402 lag an den eigenen Parametern (eigener Fehler)

**Nachtrag 20.12.2026: für die Quartale widerlegt.** Die Probe (Lauf 50640121245) zeigt: `limit` 24 liefert HTTP 200 und wird still auf 20 Quartale gekürzt. Die 402 vom 11.12. kam also nicht von `limit` 24, die Ursache bleibt offen. Möglich sind der Tarif zu dem Zeitpunkt, die Anmeldung (damals Schlüssel in der URL, in der Probe im Header) oder der erste Titel. Für die Kurse (6 statt 5 Jahre) ist die Vermutung weiter ungeprüft; der Rückfall 7 → 5 → 2 Jahre in `worker/risk-data.ts` spricht dafür. Der folgende Text ist der Stand vor der Probe.

Am 11.12. stand in `WENDE_RADAR.md`, Quartale und Kurse seien „nicht im Tarif“. Wahrscheinlich war die Anfrage selbst zu groß:

| Abruf | angefragt | Tarif Individual |
|---|---|---|
| Quartals-GuV (`period_type=quarterly`) | `limit` 24 | 20 Quartale |
| Kurse (`stock-prices`) | 6 Jahre | 5 Jahre |

ROIC antwortet mit 402, wenn der Tarif eine Anfrage nicht abdeckt („The authenticated caller's plan doesn't include access“). Belege:
- `worker/risk-data.ts` holt seit Langem 5 Jahre Kurse von ROIC. Bei 402 versucht der Abruf kürzere Zeiträume (7 → 5 → 2 Jahre).
- Der Risikolauf nutzt diese Kurse täglich.

Die Quartale prüft `roic_quartal_probe.py` (siehe unten). Bis dahin ist die Ursache nur vermutet.

## Was die Pipeline nutzt

| Endpunkt | Zweck | Dateien |
|---|---|---|
| `fundamental/income-statement`, `balance-sheet`, `cash-flow` (Jahre) | Jahresabschlüsse, Historie, Bonität | `roic_risk_annual.py`, `history_backfill.py`, `quantum_peers.py`, Backtests |
| `fundamental/ratios/profitability` | Rentabilität | `quantum_peers.py` |
| `stock-prices/{id}` (5 Jahre, `adjustment=total_return`) | Risikokennzahlen | `worker/risk-data.ts`, `roic.py` |
| `stock-prices/latest/{id}` | Einzelkurs | `quantum_peers.py` |
| `stock-splits` | Splits | `quantum_peers.py` |
| `tickers`, `tickers/search` | Zuordnung, ISIN-Prüfung | mehrere |
| `company/profile` | Profil | `quantum_peers.py` |
| `v2/company/news` | Firmennachrichten | `company_news.py`, `worker/company-data.ts` |
| `v2/company/earnings-calls/*` | Earnings-Calls | `roic.py` |

**Börsenwechsel (02.01.2027, P109):** Nach einem Wechsel der Börse liefert `fundamental/…` unter der neuen Notierung leere Listen, die Abschlüsse stehen noch unter der alten. `roic._get` holt sie dann dort, wenn ISIN und CIK gleich sind (`boersenwechsel_v1`, siehe `BEWERTUNG_RECHENWEG.md`). Betroffen am 02.01.: GM und KHC. Nur Titel ohne Unternehmenswert kosten dafür zusätzliche Abrufe (am 02.01.: 9 von 1.392).

## Im Tarif, aber ungenutzt

| Endpunkt | möglicher Nutzen | Bezug |
|---|---|---|
| `fundamental/income-statement?period_type=quarterly` (≤ 20), dazu Bilanz und Cashflow | Quartalsbasis für Prognosen, wenn Yahoo-Quartale fehlen (71 Titel am 20.12.); eigene Quartalsschätzung; zweite Quelle neben Yahoo | P12, P28, P36 |
| `period_type=ttm` | Werte der letzten zwölf Monate direkt | Gegenprobe der eigenen Summe aus vier Quartalen |
| `stock-prices/latest` (alle Titel, `exchange`, bis 2.000 je Seite) | letzte Kurse in wenigen Abrufen | Gegenprobe zu Yahoo; Tagesbalken ohne Uhrzeit, daher für den Vorwärtstest nur nach Börsenschluss nutzbar |
| `exchanges/trading-hours`, `exchanges/holidays` | Abgleich der Konstante `BOERSEN` (`kurszeit.py`), Feiertage | Vorwärtstest |
| `fundamental/per-share`, `multiples`, `enterprise-value` | Gegenprobe EPS und Multiples | QA |
| `company/employees` | Mitarbeiterzahlen | derzeit kein Bedarf |
| `forex-prices` | Devisen | derzeit EZB (`ecb_fx.py`), kein Bedarf |
| v3 `news/{id}`, `earnings-calls` | Ablösung der v2-Pfade | gleiche Daten, gleiches Kontingent; v2 ist nicht abgekündigt |

**Nicht in der API:** Analystenschätzungen (Konsens), Segmentwerte, Dividenden als eigener Endpunkt. Dividenden stehen als Feld in Cashflow und GuV.

## MCP-Server (https://mcp.roic.ai/mcp)

- **Inhalt:** 36 bis 37 Lesewerkzeuge mit denselben Daten und denselben Tarifgrenzen. Einige REST-Endpunkte fehlen, darunter Filings und Bulk-Downloads.
- **Anmeldung:** OAuth im Browser. Für GitHub Actions ist das ungeeignet. Die selbst gehostete Variante nutzt den API-Schlüssel und entspricht damit der REST-API.
- **Nutzen:** keiner für die Pipeline. Als Connector in claude.ai taugt er höchstens zur Erkundung, weil Antworten im Chat weder Quell-URL noch Prüfsumme haben (Grundsatz 4).

## Probe 20.12.2026 (`roic_quartal_probe_v1`, Workflow `roic-quartal-probe`, nur manuell)

- **Kontrolle:** 2 Abrufe für NASDAQ:AAPL mit `limit` 20 und `limit` 24.
  - Erwartet: 200 und 402. So wäre die Ursache belegt.
  - Liefert auch `limit` 20 eine 402, bricht der Lauf ab.
- **Titel:** Alle Titel mit „Gewinnbasis der letzten vier Quartale nicht prüfbar“ im Universum (71 am 20.12.), je 1 Abruf.
- **Ausgabe** (nur Artefakt): Status, Zahl der Quartale, jüngster Stichtag, Währung, EPS-Felder und sha256 der Antwort.
- **Grenzen:**
  - Schlüssel nur im Header, Pause 0,3 s, Abbruch bei 401 und 429.
  - Keine Wirkung auf Bewertung oder Score.
  - Eine Übernahme in die Quartalsbasis wäre eine eigene Methodenentscheidung, mit Identitätsprüfung und Abgleich gegen Yahoo, wo vorhanden.

### Ergebnis der Probe (20.12.2026, Lauf 50640121245)

- **Kontrolle:** AAPL liefert mit `limit` 20 und mit `limit` 24 jeweils HTTP 200 und 20 Quartale (2021-12-31 bis 2026-09-30). Die vermutete Ursache der 402 ist damit widerlegt (siehe Nachtrag oben).
- **71 Titel, alle HTTP 200:**

| Befund | Titel |
|---|---|
| ≥ 4 Quartalszeilen | 69 |
| davon mit EPS oder Gewinn je Quartal | 32 |
| Halbjahresberichter (LSE, Euronext, SIX u. a.) ohne Quartals-EPS | 39 |
| 0 Quartale (NASDAQ:GM, NYSE:VYLR) | 2 |

- **Nutzen für die Konsensbasis:** Bei 15 Titeln fehlt genau ein berichtetes Quartal, das bereinigte EPS ist vollständig. Bei 13 davon hat ROIC das Quartal. Bei JBL und LEN fehlt auch bei ROIC das Quartal zum 2026-11-30.
- **Kein Nutzen bei Halbjahresberichtern:** ROIC hat für sie nur Halbjahreszeilen ohne EPS.
- **Auffällig:** Das Universum führt General Motors als `NASDAQ:GM`, gehandelt wird GM an der NYSE. ROIC liefert unter diesem Symbol 0 Quartale. Das ist eine Frage der Notierungsdaten; hier wird nichts korrigiert.

### Nutzung seit 20.12.2026: Lückenfüller `roic_quartal_v1` (P41, Entscheidung des Nutzers „Nur Lücke füllen“)

Im Tageslauf (`fundamental_export/roic_quartale.py`, aufgerufen in `export_fundamentals.py`):

| Schritt | Regel |
|---|---|
| Wann wird abgerufen? | Im Vier-Quartals-Fenster fehlt genau ein berichtetes Quartal (Yahoo liefert weder EPS noch Gewinn), und alle vier Quartale haben ein bereinigtes EPS. Messung 20.12.: 130 von 1.756 Dateien. |
| Identität | `roic.aufloesen` mit strikter Notierungsprüfung. Die ISIN der ROIC-Notierung muss gleich der ISIN im Universum sein. Fehlt die ISIN im Universum, wird nicht abgerufen (20.12.: 11 Titel, u. a. kanadische Banken an der NYSE und `OTC:IFNNY`). |
| Abruf | `fundamental/income-statement?period_type=quarterly&order=desc&limit=8`. Je Titel 2 Abrufe (Suche, Quartale). Höchstens einmal in 7 Tagen, solange die Lücke dieselbe ist. |
| Zeilen | Nur Zeilen mit `period_type` quarterly, demselben Symbol und derselben Währung wie die Yahoo-Quartale. Verworfene Zeilen werden mit Grund gezählt. |
| Herkunft | Quell-URL, sha256 (kanonisches JSON der Antwortzeilen), `as_of`, `inputIdentity`. |
| Ablage | Eigener Block `quartal_roic`. Der Yahoo-Block `quartal_ist` bleibt unverändert. |

Ob ein Quartal ersetzt wird, entscheidet die App beim Lesen (`roic_quartal_eps_v1`, siehe `BEWERTUNG_RECHENWEG.md`). Probelauf 20.12.: 115 Blöcke für 130 Lücken, 72 Quartale eingesetzt, 43 mit Grund abgelehnt.

### Messung der Quartalsfelder (`roic_quartalsfelder_probe_v1`, P28, seit 22.12.2026)

**Frage:** Liefert ROIC je Quartal Umsatz, EBIT und verwässerte Aktienzahl, und stimmen die Werte mit Yahoo überein? Die Jahreszeilen haben die Felder; für Quartale ist das nicht gemessen.

| Punkt | Festlegung |
|---|---|
| Start | Workflow `roic-quartal-probe`, Art `felder`, nur manuell |
| Umfang | Titel des Universums mit Umsatz, EBIT und Gewinn im Jahresabschluss: 1.102 (22.12.2026), davon 1 ohne ISIN (kein Abruf) |
| Abrufe | je Titel Notierungssuche und Quartals-GuV (`limit` 8), rund 2.200, begrenzt auf 240 je Minute |
| Identität | wie `roic_quartal_v1`: gleiche ISIN, nur Quartalszeilen, Berichtswährung; doppelter Stichtag wird verworfen |
| Vergleich | Quartale mit Stichtag ±7 Tage; Aktienzahl gegen Gewinn ÷ EPS bei \|EPS\| ≥ 0,20 |
| Abbruch | nach 25 Titeln hintereinander ohne Antwort |
| Ergebnis | nur als Artefakt, 14 Tage; kein Commit, keine Wirkung auf Bewertung oder Score |

**Ergebnis (Lauf 51059666336, 22.12.2026, 14 Minuten, kein Abbruch):** 1.069 von 1.102 Titeln mit Quartalszeilen. Ohne: 26 mit anderer ISIN (meist B-Aktien und ADRs), 5 ohne Zeilen, 1 ohne ISIN im Universum, 1 ohne verwendbare Zeile.

| Feld | im jüngsten Quartal | verglichene Quartale | bis 1 % gleich | bis 5 % gleich |
|---|---|---|---|---|
| Umsatz | 817 Titel | 4.174 | 4.137 | 4.145 |
| EBIT | 812 | 4.130 | 4.051 | 4.077 |
| Gewinn | 815 | 4.172 | 3.942 | 4.053 |
| verwässerte Aktien (gegen Gewinn ÷ EPS) | 1.067 | 2.763 | 2.490 | 2.703 |

- **Lücke:** 224 Titel haben in keinem Quartal einen Umsatz, vor allem Halbjahresberichter (LSE 91 von 94, Euronext 77 von 108, SIX 38 von 48). Bei 28 weiteren fehlt er nur im jüngsten Quartal.
- **Neuer als Yahoo:** Bei 89 Titeln hat ROIC ein Quartal, das in der Yahoo-Quartals-GuV fehlt (z. B. Micron zum 30.11.2026).
- **Ausreißer beim EBIT** liegen meist in einem einzelnen Quartal (ACN, HON, CMI): Sonderposten sind anders zugeordnet.

### Nutzung seit 22.12.2026: Quartals-GuV `roic_quartal_guv_v1` (P28, Entscheidung des Nutzers „ROIC ergänzt Yahoo“)

`fundamental_export/roic_quartal_guv.py`, aufgerufen in `export_fundamentals.py`. Eigener Block `quartal_guv`; `quartal_ist` bleibt unverändert.

| Schritt | Regel | Begründung |
|---|---|---|
| Titel | Umsatz, EBIT und Gewinn im Jahresabschluss (seit 28.12. auch ohne EBIT, siehe unten) | ohne sie gibt es keine eigene Schätzung (Banken, Versicherer) |
| Abruf | erster Abruf; danach nur, wenn anderswo ein neueres Quartal gemeldet ist oder das jüngste älter als 120 Tage ist; höchstens ein Versuch je 7 Tage | 2 Abrufe je Titel; erster Lauf rund 2.200 Abrufe, etwa 13 Minuten zusätzlich |
| Identität | wie `roic_quartal_v1`: gleiche ISIN, nur Quartalszeilen, Währung des Jahresabschlusses, doppelter Stichtag verworfen | |
| Werte | Umsatz > 0, Aktienzahl > 0, sonst leer | |
| Gegenprobe je Feld | mindestens 2 überlappende Yahoo-Quartale, höchstens 1 weicht mehr als 2 % ab | ein einzelner Ausreißer ist meist ein Sonderposten |
| Fehler | der letzte gute Stand bleibt datiert stehen, `letzter_grund` nennt den Fehler | |

**Seit 28.12.2026 (P96, Entscheidung des Nutzers):** Auch Titel ohne EBIT im Jahresabschluss werden abgefragt (225, vor allem Banken und Versicherer), und jedes Quartal trägt das gemeldete `eps_diluted`. Damit füllt die App die Spalte „Heute“ (`heute_roic_v1`, nur Anzeige):

| Punkt | Regel | Begründung |
|---|---|---|
| Vorrang | nur wenn der bisherige Weg nichts ergibt | eigene Werte werden nie ersetzt |
| Nachweis | ROIC-Quartale des Abschlussjahres treffen Umsatz (±3 %) und Gewinn (±5 %) des Abschlusses | 683 schon gefüllte Titel: Umsatz bei 682 auf 2 %, Gewinn bei 682 auf 5 % gleich |
| Gewinn je Aktie | Summe der vier Quartals-EPS, nur wenn sie im Abschlussjahr das EPS des Abschlusses auf 5 % trifft | Gewinn ÷ Aktien enthielte Vorzugsdividenden und wäre bei 22 von 138 Titeln mehr als 2 % zu hoch (Public Storage 11 %, Citigroup 6,5 %) |
| Gegenprobe des bisherigen Wegs | Gewinn ÷ Aktien höchstens 5 % neben der Summe der Quartals-EPS, sonst offen | Devon Energy +8 %, Genuine Parts −14 % |
| Kosten | erster Lauf rund 2 Abrufe je neuem Titel; danach wie oben nur bei neuem Quartal | ein Quartal zählt ohne EBIT, sonst wäre der Titel jede Woche fällig |

Messung (Lauf 52388653478): 190 der 651 leeren „Heute“-Felder gefüllt, Bewertung bei 0 Titeln anders. Offen bleiben vor allem Halbjahresberichter. Grenze: Die Summe von vier Quartals-EPS weicht bei stark schwankender Aktienzahl leicht vom Jahreswert ab.

Ob ein Wert eingesetzt wird, entscheidet die App beim Lesen nach eigener Prüfung. Bis dahin hat der Block keine Wirkung (`scoreContribution` 0).

**Probelauf** (Antwortzeilen der Messung, Dateien von main, 1.080 Titel mit möglicher Jahresschätzung): 837 nutzbare Blöcke. Gegenprobe bestanden: Umsatz 828, EBIT 815, Gewinn 790, Aktienzahl 573.

| „Ist + Rest“ | ohne ROIC | mit ROIC |
|---|---|---|
| nutzbar | 743 | 749 |
| ohne Yahoo-Quartale | 214 | 214 |
| neues Quartal ohne Umsatz, EBIT oder Gewinn | 25 | 13 |
| Lücke oder mehr als 3 Quartale | 26 | 18 |
| kein neues Quartal | 59 | 54 |
| Vorjahresquartal fehlt | 12 | 8 |
| Quartalssumme des Vorjahres weicht mehr als 3 % vom Jahresumsatz ab | 1 | 24 |

34 Titel kommen hinzu, 28 fallen weg. Bei 23 davon war die Quartalssumme vorher nicht prüfbar und passt nicht zum Jahresumsatz (z. B. HON, CON, IFF): Die Schätzung hätte dort auf falscher Grundlage gerechnet. Bei 5 (z. B. AVGO) sind schon vier Quartale berichtet, der Jahresabschluss fehlt noch. Der Hauptnutzen kommt mit den nächsten Quartalen, für die Yahoo keinen Umsatz mehr liefert.

**Grenzen:** Die Gegenprobe beim Umsatz braucht den alten Yahoo-Bestand. Kommt dort nichts nach, fehlt sie ab etwa Ende 2027; dann bleibt die Quartalssumme gegen den Jahresumsatz. Halbjahresberichter bleiben offen.
