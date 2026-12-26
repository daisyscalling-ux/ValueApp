# Terminkalender: nächste Berichtstermine (`termine_v1`)

Stand 26.12.2026 (P77, Entscheidung des Nutzers). Code: `value_radar/termine/termine.py`, Ergebnis `daten/cf_termine.json`, zweimal täglich im Workflow `news-trends`. Kein Netz, keine KI, keine Kosten. Nur Anzeige, `scoreContribution: 0`.

## Quellen

| Status | Quelle | Regel |
|---|---|---|
| `bestaetigt` | Überschrift einer Firmenmeldung im Nachrichtenarchiv | nur Business Wire, GlobeNewswire, PR Newswire; Firmenname am Anfang; Geschäftszahlen; genau ein Berichtstag, Montag bis Freitag, höchstens 120 Tage voraus |
| `geschaetzt` | Yahoo (`marktreaktion.naechster_termin`) | Stand höchstens 45 Tage alt |
| offen | – | Grund steht je Titel |

- **Vorrang:** Die Firmenmeldung geht vor. Liegen beide mehr als 30 Tage auseinander, zählt die Meldung nicht, weil sie vermutlich ein anderes Quartal meint.
- **Nach dem Bericht:** Nennt Yahoo bis zu 45 Tage nach einem gemeldeten, vergangenen Tag noch einen Termin, meint er denselben Bericht. Der nächste Termin bleibt dann offen.
- **Telefonkonferenz:** Nennt die Firma nur den Tag der Telefonkonferenz, steht das dabei. Die Zahlen können am Vorabend kommen.
- **Identität:** „FedEx Freight“ steht auch im Nachrichtenfeed von FedEx. Der Firmenteil der Überschrift muss deshalb der Anfang des Namens im Universum oder genau das Kürzel sein.
- **ROIC:** Der Earnings-Kalender gehört laut Doku und Preisliste zum Tarif Professional (89 $), nicht zu Individual. Nicht mit dem eigenen Schlüssel getestet.

## Messung (26.12.2026)

| Vergleich | prüfbar | genau | 1 Tag | 2 bis 13 Tage |
|---|---:|---:|---:|---:|
| Yahoo-Termin vom 29.11. gegen den tatsächlichen Bericht im Dezember | 34 | 32 | 2 | 0 |
| Yahoo-Termin gegen Firmenmeldungen für Januar und Februar | 21 | 12 | 4 | 5 |

- 10 weitere Dezembertermine sind nicht prüfbar, der Bericht fehlt bei Yahoo noch.
- **Folge:** `export_fundamentals.termin_nah` erneuert den Yahoo-Termin in den letzten 21 Tagen alle 3 Tage, ohne bekannten Termin alle 7 Tage (sonst alle 30).
- **Abdeckung:** 1.340 Titel, 20 bestätigt, 1.296 geschätzt, 24 offen.

## Zahlen je Termin

- **EPS erwartet:** Quartalskonsens, höchstens 7 Tage alt; das Quartal muss höchstens 120 Tage vor dem Termin enden.
- **Übliche Bewegung:** Median der Beträge aus bis zu acht Zwei-Tage-Reaktionen, mindestens vier. Gegen den Markt nur, wenn alle Quartale den Index haben. Den Median rechnet die App.

## Grenzen und Verzerrung

- Bestätigungen gibt es fast nur für US-Firmen, weil die Regeln englische Überschriften lesen. Ein geschätzter Termin ist deshalb kein schlechtes Zeichen für die Firma.
- Wie genau die geschätzten Termine außerhalb der USA sind, ist nicht gemessen.
- Die übliche Bewegung sagt nichts über die Richtung und ist keine Prognose.

Tests: `test_termine.py` (10), `test_marktreaktion.py` (1 neu).
