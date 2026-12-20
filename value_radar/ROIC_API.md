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
