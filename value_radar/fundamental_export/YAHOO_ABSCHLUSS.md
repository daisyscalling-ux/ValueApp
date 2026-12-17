# Yahoo-Jahresabschluss: Ausfall und Messung (`yahoo_abschluss_diagnose_v1`, 17. Dezember 2026, P36)

## Befund

Seit dem Lauf vom 07.12.2026 entsteht aus den Yahoo-Tabellen für fast alle Titel kein Jahresabschluss mehr. Der alte Block bleibt erhalten (`preserve_annual`), behält aber seinen Abrufzeitpunkt. Die App nimmt einen Abschluss höchstens 7 Tage nach dem Abruf.

| Stand | gehaltene, abgelaufene Blöcke (`retained_stale`) | Abschluss in der App angewandt |
|---|---:|---:|
| 08.–13.12. | 18–24 | 1.233–1.237 von 1.342 |
| 14.12. | 37 | 1.234 |
| 15.12. | 1.235 | 398 |
| 17.12. | 1.203 (nach P35 mehr SEC) | 431 |

Was feststeht:
- 1.180 von 1.283 Yahoo-Blöcken tragen den Abruf vom 07.12. Die Dateien selbst werden täglich neu geschrieben, der Abruf gelingt also (`last_run`: 1.650 erfolgreich, 0 gescheitert).
- Am Exporter gab es um den 07.12. keine Codeänderung.
- Ein Einzelabruf außerhalb von GitHub Actions (yfinance 0.2.66, MSFT) lieferte am 17.12. alle drei Tabellen. Die nächste Anfrage wurde mit „Too Many Requests“ abgewiesen; danach wurde nicht weiter angefragt (Grundsatz 9).
- `coverage.json` zählte gehaltene Blöcke als abgedeckt; `without_annual` blieb bei 12. Deshalb fiel der Ausfall nicht auf.

Nicht belegt: ob die Tabellen leer zurückkommen (yfinance fängt Fehler der Tabellenabfrage teils ab und liefert leere Tabellen) oder ob `yahoo_annual()` die gelieferten Jahre aus einem anderen Grund verwirft.

## Messung

Die Messung ändert keinen Wert, keine Auswahl und keinen Score (`scoreContribution: 0`).

**Je Titel** (Feld `yahoo_abschluss` in der Titeldatei):
- Zeilen, Spalten und Ausnahme je Tabelle (`income`, `balance`, `cashflow`).
- Bis zu 5 yfinance-Lognachrichten ab WARNING, je höchstens 200 Zeichen.
- `grund` nach denselben Regeln wie `yahoo_annual()`. Der Test `test_gleiche_regel_wie_yahoo_annual` prüft die Übereinstimmung.

| Grund | Bedeutung |
|---|---|
| `geliefert` | ein Jahr im Fenster mit Umsatz > 0 |
| `tabellen_leer` | Gewinn-und-Verlust-Tabelle leer |
| `kein_jahr_im_fenster` | kein Jahr zwischen 0 und 460 Tagen alt |
| `neueres_gj_fehlt` | Yahoo meldet ein Geschäftsjahresende mehr als 35 Tage nach dem jüngsten Jahr der Tabelle |
| `umsatz_fehlt` | Jahr vorhanden, Umsatz fehlt oder ≤ 0 |
| `abruf_fehler` | Ausnahme beim Abruf; wie bisher scheitert dann der Titel |

**Je Lauf** (`coverage.json`, Schlüssel `yahoo_abschluss`):
- Zählung der Gründe und die häufigsten Lognachrichten.
- Zustände aus `index.json` (`annualSupply`) und der Anteil `retained_stale`.

Liegt der Anteil über `WARN_ANTEIL_VERALTET` = 5 %, schreibt der Lauf eine GitHub-Warnung. Der Normalstand lag bis 14.12. bei 1–2 %. Mit dem Stand vom 17.12. lautet die Warnung: 1.203 von 1.675 (72 %).

## Grenzen

- Die Messung zeigt die Ursache erst nach dem nächsten `fundamentals-daily`.
- Die Behebung ist ein eigener Schritt. Mögliche Wege: Abruf drosseln, yfinance aktualisieren, andere Quelle. Darüber entscheidet der Nutzer nach der Messung.
- Kein Ersatz in der Zwischenzeit. Abgelaufene Blöcke zählen in der App weiter nicht (Grundsatz 5); die Titel rechnen mit der ROIC-Zeile.
- Nebenpunkt HAS (aus P35): Die Umsatz-Ersatzregel vergleicht SEC nur mit einem Yahoo-Abschluss aus demselben Abruf. Bei HAS gilt deshalb der SEC-Umsatz von 5,37 Mrd., 14 % über Yahoo. Mit wieder gelieferten Yahoo-Abschlüssen greift die Regel von selbst.

## Tests

`test_yahoo_diagnose.py`, 13 Tests:
- jeder Grund mit Positiv- und Negativfall, einschließlich der 35-Tage-Grenze;
- Übereinstimmung mit `yahoo_annual()`;
- Tabellengröße und unveränderte Daten;
- Lognachrichten gesammelt und gekürzt, der Sammler wird danach entfernt, auch bei einer Ausnahme;
- Ausnahme wird weitergereicht;
- Bericht mit Zählung, Warnung über der Schwelle, keine Warnung bis zur Schwelle, fremde Methode zählt nicht.

Die Tests sind in `fundamentals-daily.yml` aufgenommen.
