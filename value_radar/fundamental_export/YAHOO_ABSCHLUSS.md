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

## Messergebnis 17.12.2026 und Behebung (yahoo_abschluss_bestaetigt_v1)

**Messung** (erster Lauf mit Diagnose, 388 abgerufene Titel):

| Grund | Anzahl |
|---|---:|
| `umsatz_fehlt` | 374 |
| `neueres_gj_fehlt` | 10 |
| `kein_jahr_im_fenster` | 4 |
| `tabellen_leer` | 0 |

Die Tabellen kommen vollständig, zum Beispiel ERIC mit 43 × 5 Zeilen und Spalten in der Erfolgsrechnung. Es gibt keine Drosselung, die Vermutung aus dem ersten Schritt ist widerlegt.

**Ursache beim Anbieter.** Yahoo liefert im Timeseries-API seit Anfang Dezember die Zeilen „Total Revenue“ und „Diluted EPS“ nicht mehr, „Operating Revenue“ aber schon (yfinance-Issues #3095 vom 08.12. und #3083 vom 04.12.). Die Korrektur in yfinance (#3086, Ersatz über dataIdV2-Codes) liegt nur auf dem dev-Zweig. Sie ist nicht in 1.8.0 enthalten; wir nutzen 0.2.66. Im gesamten Bestand haben 1.217 Titel `latest_income_revenue_missing`.

**Eigener Fehler.** `annual_diagnostics` meldete den Ausfall schon ab dem 08.12. je Titel, aber kein Bericht zählte das Feld. Das ist jetzt mit `yahoo_abschluss` behoben.

**Befund.** Bei 1.206 der 1.217 Titel hat der gehaltene Block denselben Stichtag wie die neueste Spalte, die Yahoo heute liefert. Es fehlt also kein neueres Geschäftsjahr, sondern nur die Zeilenbezeichnung.

**Entscheidung des Nutzers (17.12.2026): Bestätigung statt Ersatz.** Modul `yahoo_bestaetigung.py`, Feld `annual_bestaetigung`:

| Regel | Wert |
|---|---|
| Anlass | Diagnose dieses Abrufs `umsatz_fehlt` |
| Quelle des gehaltenen Blocks | `Yahoo annual statements`, Jahresabschluss |
| Stichtag | neueste Spalte der heutigen Erfolgsrechnung = Stichtag des Blocks; `lastFiscalYearEnd` höchstens 35 Tage danach |
| Währung | gleich |
| Vergleich | Jahresüberschuss und operativer Cashflow, je ≤ 0,5 % (`TOLERANZ`), gleiche Richtung, eigene Yahoo-Werte (kein `field_sources`) |
| Geltung | 7 Tage ab Bestätigung (`queue_policy.annual_supply_status`, App `pruefeBestaetigung`) |
| Herkunft | `annual_retrieved_at` bleibt der Abruf der Werte; `annual_bestaetigung` trägt `bestaetigt_am`, `abgerufen_am`, die verglichenen Werte und einen Hinweis |

Die App prüft beim Lesen erneut:
- Methode und Quelle;
- Stichtag und Abrufdatum;
- Alter der Bestätigung: höchstens 7 Tage, nicht in der Zukunft, nach dem Abruf;
- Gleichheit mit dem Block und Toleranz.

Den Hinweis zeigt sie unter „Berechnung und Datenqualität“. `coverage.json` zählt das Ergebnis je Titel unter `yahoo_abschluss.bestaetigung`.

**Probelauf auf main vom 17.12.** Die Vergleichswerte stammen aus `cash_history` desselben Abrufs (gleiche Zeilen „Net Income“ und „Operating Cash Flow“):

| | vorher | nachher |
|---|---:|---:|
| bestätigt | – | 1.063 (alle exakt gleich) |
| `annualSupply` `retained_stale` | 1.203 | 151 |
| App-Tor für den Jahresabschluss (gleiche Prüffunktion, 1.753 Titel) | 436 | 1.499 |

Nicht bestätigt:

| Grund | Anzahl |
|---|---:|
| `stichtag_abweichend` | 110 |
| `neueres_gj` | 18 |
| `abgeleiteter_wert` | 2 |
| `wert_abweichend` | 1 |
| `wert_fehlt` | 1 |

`stichtag_abweichend` ist im Probelauf überzeichnet: `cash_history` führt ein Jahr nur mit Investitionsausgaben. Im echten Lauf kommen die Vergleichswerte direkt aus der Tabelle. Die Wirkung baut sich mit dem Abruftakt auf, je Lauf werden rund 390 Titel neu abgerufen.

**Grenzen.**
- Eine Korrektur von Umsatz oder EPS bei unverändertem Gewinn und Cashflow wird nicht erkannt.
- Neue Geschäftsjahre nach dem Ausfall bleiben offen, bis Yahoo den Umsatz wieder liefert oder yfinance die Korrektur veröffentlicht. Betroffen sind 18 Titel mit `neueres_gj`, dazu die Titel mit abweichendem Stichtag.

**Verzerrung.** Die Regel bestätigt nur den Block desselben Geschäftsjahres. Ein Titel mit neuem Jahr wird nicht mit dem Vorjahr dargestellt.

Die Regel entfällt von selbst, sobald `yahoo_annual()` wieder liefert. Dann ist der Grund `geliefert`, und es gibt keine Bestätigung. Auf eine yfinance-Version mit #3086 wechseln wir in einem eigenen Schritt mit Probelauf.

Tests: `test_yahoo_bestaetigung.py` mit 9 Tests, darunter alle Negativfälle, Manipulation, die Geltung von 7 Tagen und das Abrufdatum der Werte. Die Tests stehen in `fundamentals-daily.yml`.

## Nachtrag 17.12.2026: App-Kopie nachgezogen (eigener Fehler)

`fundamental-supplement.ts` ist eine App-Kopie unter `risk_precompute/src/lib`. Der Pipeline-Scanner (`scanner-evaluate`, `cf_universum`) wendet den Jahresabschluss damit selbst an. Nach valueapp-cf#245 hatte ich die Kopie nicht nachgezogen. `app_copies.py` ohne Argument prüft nur die Pipeline-Kopien gegen die gespeicherte Liste und meldete deshalb „identisch“. Bis zur Korrektur ließ der Pipeline-Scanner bestätigte Blöcke nicht zu.

**Probelauf** mit den Scanner-Eingaben vom 17.12. 11:35, darin die Fundamentaldateien nach dem ersten Lauf mit Bestätigung (250 bestätigt):

| | Kopie von main | nachgezogen |
|---|---:|---:|
| Jahresabschluss angewandt | 431 | 656 |
| Fair Value geändert | – | 326 Titel (median 1,7 %, 42 Titel ≥ 10 %; SBNOR.OL wird offen) |
| Urteil geändert | – | 24 (12 meiden → beobachten, 10 beobachten → meiden, 1 beobachten → kauf, 1 → Daten prüfen) |

**Vorkehrung.** Vor jeder App-PR mit einer Datei aus `app-copies.json` gleiche ich die Kopien mit `app_copies.py abgleichen` gegen den App-Branch ab, nicht nur gegen die Liste.

## Nachmessung 22.12.2026 und Probe von yfinance 1.9.0 (yfinance_probe_v1)

**Wirkung der Bestätigung** (Lauf 51100480701, Universum vom 22.12. 06:38):

| | 17.12. | 22.12. |
|---|---:|---:|
| Jahresabschluss angewandt | 656 (Probelauf) | 1.194 von 1.342 |
| Abschluss höchstens 7 Tage alt (abgerufen oder bestätigt) | – | 1.271 von 1.341 mit Datei |

Nicht nutzbar sind 60 Abschlüsse: 46 `umsatz_fehlt`, 13 `neueres_gj_fehlt`, 1 `kein_jahr_im_fenster`. Bei 10 Titeln fehlt der Abschluss ganz. Vor dem Ausfall waren 1.234 angewandt.

**Warum das nicht reicht:** Die Bestätigung hält nur den alten Abschluss. Neue Geschäftsjahre bleiben ohne Umsatz offen. Ab Februar 2027 betrifft das alle Titel, deren Abschluss 2026 nur über Yahoo kommt.

**yfinance 1.9.0** (17.12.2026) enthält die Korrektur: „Total Revenue“, „Diluted EPS“, „Basic EPS“ und beide Aktienzahlen kommen über die neuen Yahoo-Codes, wenn die alte Zeile leer ist (Quelltext geprüft). Alle von uns genutzten Schnittstellen gibt es noch, die 271 Tests des Exports laufen damit durch. Zwei Punkte sind offen und werden gemessen:
- Die neuen Codes liefern den nachträglich angepassten Wert (`restatedValue`) statt des berichteten. Beide können abweichen.
- Zwischen 0.2.66 und 1.9.0 liegen viele Änderungen; andere Blöcke könnten ausfallen.

**Probe** (`yfinance-probe.yml`, manuell): 300 Titel, je Version ein Lauf mit derselben Auswahl. Alle offenen Titel sind dabei. Verglichen wird mit den gespeicherten Dateien (±0,5 %). Bei US-Titeln stammen sie von der SEC und sind damit ein unabhängiger Beleg. Kein Commit, keine Schlüssel, `scoreContribution: 0`. Nach 15 Fehlern in Folge bricht der Lauf ab.

Der Wechsel folgt als eigener PR, wenn die Werte passen und kein Block ausfällt.

## Ergebnis der Probe vom 22.12.2026: kein Wechsel auf yfinance 1.9.0

Lauf 51133720301, je Version 300 Titel, 0 Abrufe gescheitert. Einen Abschluss liefert 0.2.66 bei 0 Titeln, 1.9.0 bei 252. Alle übrigen Blöcke (Schätzungen, Überraschungen, Bekanntgabetage) sind bei beiden Versionen gleich oft nutzbar.

**Geschäftsjahre, die wir schon kennen: Werte überwiegend richtig**

| Vergleich | gleich (±0,5 %) | abweichend |
|---|---:|---:|
| Umsatz gegen SEC | 77 | 1 (RJF, brutto statt netto) |
| EPS gegen SEC | 76 | 0 |
| Umsatz gegen gespeicherten Yahoo-Wert | 145 | 6 (AXA −14 %, Deutsche Börse −11 %) |
| EPS gegen gespeicherten Wert | 127 | 18 |
| Quartalsumsatz gegen gespeicherten Wert | 951 | 54 |

Einzelne Werte sind klar falsch:
- **Kumuliert statt Quartal:** XETR:DB1 meldet für Q4 2025 den Jahresumsatz (6.543 statt 1.936 Mio. €), EURONEXT:WDP für Q3 2026 vermutlich neun Monate (364 statt 131 Mio. €). ROIC bestätigt die gespeicherten Werte.
- **Japan:** Bei TSE:7011 und TSE:8697 steht der Vorjahresgewinn. Das EPS ist daraus abgeleitet (73,02 statt 98,84 und 5,54 statt 76,81 JPY). Unsere Regel gibt dem Anbieterwert Vorrang; EDINET würde verdrängt.

**Neue Geschäftsjahre: der eigentliche Grund gegen den Wechsel**

Bei 28 von 34 Titeln mit Geschäftsjahresende ab 31.08.2026 kommen nur Umsatz, EPS und Aktienzahl. Gewinn, EBIT, Cashflow, Schulden, Kasse und Eigenkapital fehlen. Dasselbe gilt für Quartale: Bei 16 von 18 Titeln mit Quartalsende Oktober 2026 fehlt der Gewinn. Yahoo füllt die alten Zeilen für neue Perioden offenbar kaum noch, und yfinance kennt bisher nur für sechs Zeilen neue Codes (auch im Entwicklungsstand vom 17.12.).

Mit 1.9.0 würde ein solcher lückenhafter Abschluss den vollständigen alten verdrängen. Mit 0.2.66 bleibt er draußen (`neueres_gj_fehlt`), und die App rechnet mit der ROIC-Zeile. **Deshalb bleibt 0.2.66.**

**Was ohne Yahoo-Abschluss passiert.** 12 Titel haben schon ein neueres Geschäftsjahr und keinen angewandten Abschluss (z. B. IFX, TUI1, AVGO, NDA, CPG):
- EPS und Fair Value sind bei allen 12 vorhanden, das EPS kommt aus der ROIC-Zeile und gleicht dem neuen Yahoo-Wert bei 11 auf 1 % (TUI1 0,98 gegen 1,02 €).
- Der Buchwert je Aktie fehlt bei 12 von 12 (sonst 2 %).
- Die eigene Schätzung rechnet noch mit dem Vorjahr und fällt weg, sobald der alte Abschluss älter als 15 Monate ist.

**Ausblick:** 897 der 1.342 Titel beziehen den Abschluss von Yahoo, davon 224 aus Japan; 618 haben ein Geschäftsjahr bis Dezember. Ohne neue Quelle verlieren sie mit dem Abschluss 2026 Buchwert und Aktualität der eigenen Schätzung, ab dem 02.04.2027 die Schätzung ganz (Abschluss 2025 dann über 456 Tage alt).

**Verzerrung:** Ein lückenhafter Abschluss ließe Schulden und Buchwert offen und bevorzugte damit verschuldete Firmen. Auch das spricht gegen den Wechsel.

Die Probe zählt lückenhafte Abschlüsse jetzt als eigene Messgröße und lässt sich mit jeder neuen yfinance-Version wiederholen.

## Messung vom 22.12.2026: ROIC als Quelle für den Jahresabschluss

**Frage:** Kann ROIC den Abschluss liefern, wenn Yahoo das neue Geschäftsjahr nicht mehr füllt? Verglichen wurden die ROIC-Jahreszeilen, die `precompute` ohnehin je Titel holt (Lauf vom 22.12., 1.342 Titel), mit dem gespeicherten Abschluss desselben Stichtags in derselben Währung. Kein neuer Abruf, nichts eingebaut.

**Übereinstimmung auf 0,5 %** (Zahl der Titel, bei denen beide Werte vorliegen)

| Feld | ROIC-Feld | Yahoo ohne Japan | Japan | SEC |
|---|---|---:|---:|---:|
| Umsatz | `is_sales_revenue_turnover` | 661 von 668 | 224 von 224 | 349 von 378 |
| Gewinn | `is_net_income` | 665 von 666 | 221 von 224 | 376 von 378 |
| EBIT | `is_oper_income` | 550 von 554 | 205 von 205 | 125 von 287 |
| Operativer Cashflow | `cf_cash_from_oper` | 659 von 660 | 201 von 201 | 368 von 368 |
| Schulden | `short_and_long_term_debt` | 657 von 658 | 212 von 212 | 70 von 303 |
| Kasse | `bs_cash_near_cash_item` | 665 von 666 | 224 von 224 | 313 von 319 |
| Eigenkapital | abgeleitet: `bs_tot_cap` − Schulden − Minderheiten | 657 von 658 | 212 von 212 | 353 von 355 |
| EPS verwässert | `diluted_eps` | 488 von 639 | 197 von 223 | 325 von 372 |

- Yahoo und ROIC haben vermutlich dieselbe Vorquelle. Ihre Übereinstimmung zeigt gleiche Abgrenzung, ist aber kein unabhängiger Nachweis. Unabhängig ist der Vergleich mit der SEC; Schulden und EBIT sind dort anders abgegrenzt.
- Beim Gewinn passt `is_net_income` (886 von 890 auf 1 %) besser als `is_earn_for_common` (853).
- Investitionen fehlen bei ROIC in diesen Zeilen bei 102 Titeln, der Zinsaufwand bei 89. Die Bilanzsumme steht nicht darin; der Block `cf_roic_risk_annual.json` hat sie und stimmt bei 737 von 738 vergleichbaren Titeln.

**Vorjahresprobe** (Umsatz, Gewinn, Eigenkapital, Schulden, Kasse und operativer Cashflow des gespeicherten Yahoo-Abschlusses auf 1 % gleich):

| Ergebnis | Titel von 897 |
|---|---:|
| besteht | 829 |
| mindestens ein Feld nicht vergleichbar (meist operativer Cashflow, Eigenkapital oder Schulden) | 54 |
| Wert weicht ab (ICG, 3i, Investor, Porsche SE, Sofina, Vallourec, 3 aus Japan) | 9 |
| Stichtag oder Währung passt nicht | 5 |

Sagt das Vorjahr etwas über das Folgejahr? War der Gewinn im Vorjahr gleich, war er es im Folgejahr bei 879 von 882 Titeln, das Eigenkapital bei 862 von 862. Das EPS ist weniger verlässlich.

**Die drei Ausnahmen sind vertauschte Geschäftsjahre.** Bei TSE:7011, TSE:8697 und TSE:8630 steht der Gewinn für März 2026 laut EDINET bei ROIC und Yahoo unter März 2025 und umgekehrt (Mitsubishi Heavy: EDINET 332,1 Mrd. ¥, ROIC 245,4 Mrd. ¥). Die Vorjahresprobe erkennt das nicht, EDINET schon. Bei Sompo (8630) war die frühere Erklärung „andere Abgrenzung“ damit falsch.

**Neue Geschäftsjahre:** Von den 12 Titeln ohne angewandten Abschluss sind 10 bei ROIC vollständig. AVGO fehlt der operative Cashflow, IFX ist noch leer. Eine Vorjahresprobe bestehen 9 der 10 (TUI1, SGE, EZJ, TKA, DPLM, NDA, 4751, CPG, IMB); TSE:9983 hat keinen gespeicherten Vorjahresabschluss.

**Folge für einen Einbau (am 22.12. entschieden, siehe nächster Abschnitt):** nur als Lückenfüller, gekennzeichnet, mit bestandener Vorjahresprobe, vollständigen Kernfeldern und in Japan mit EDINET als Gegenprobe. Verzerrung: Banken und Beteiligungsgesellschaften fallen öfter heraus, bleiben dann aber offen und werden nicht geschönt.

## ROIC als Lückenfüller (roic_abschluss_v1, P36, 22.12.2026)

Entscheidungen des Nutzers: ROIC einbauen, EPS nur belegt.

Der Block `annual_roic` steht neben dem gespeicherten Yahoo-Abschluss. Dieser bleibt unverändert und dient als Beleg. Die App rechnet alle Prüfungen neu (`src/lib/roic-abschluss.ts`) und setzt den Block erst dann an die Stelle des Vorjahres. Liefert Yahoo das Jahr doch noch, entfällt der Block.

| Prüfung | Grenze |
|---|---|
| Yahoo nennt ein neueres Geschäftsjahr als der gespeicherte Yahoo-Abschluss | mehr als 35 Tage |
| ISIN, Notierung, Berichtswährung, Stichtag in allen Tabellen | exakt, Stichtag zu Yahoo ± 7 Tage |
| Vorjahresprobe: Umsatz, Gewinn, Eigenkapital, Schulden, Kasse, operativer Cashflow | 1 % |
| Dieselben sechs Felder im neuen Jahr | vorhanden, Umsatz und Schulden über 0 (ROIC schreibt fehlende Schulden als 0) |
| Japan: Gewinn gegen EDINET | 2 %, ohne Bericht offen (schützt vor vertauschten Jahren wie in P47) |
| EPS | Japan EDINET; sonst ROIC-EPS im Vorjahr auf 1 % gleich, ohne unabhängiges Vorjahres-EPS die Freigabeliste |
| Alter des Abrufs | höchstens 7 Tage, neuer Abruf nach 4 Tagen, bei Lücken nach 2 |

**Probelauf 22.12.2026** (gespeicherte ROIC-Zeilen des Laufs vom 22.12., 1.342 Titel; der Abruf selbst ist erst im nächsten `fundamentals-daily` geprüft):

| Ergebnis | Titel |
|---|---|
| übernommen (9) | TSE:4751, CPG, DPLM, EZJ, IMB, NDA, SGE, TKA, TUI1 (EPS offen) |
| ROIC noch leer oder unvollständig (3) | TSE:3697, IFX, AVGO (operativer Cashflow fehlt) |
| Geschäftsjahr noch nicht bei ROIC (2) | ADBE, LEN |

Fair Value vorher und nachher (Berichts- oder Handelswährung wie im Universum):

| Titel | vorher | nachher | Hauptgrund |
|---|---:|---:|---|
| EZJ | 6,27 | 5,31 | Nettoschulden −0,20 → 0,67 Mrd. £, KBV kommt hinzu |
| TKA | 13,67 | 12,79 | Nettokasse 4,66 → 3,99 Mrd. € |
| TUI1 | 14,21 | 14,50 | Nettoschulden −0,07 → 2,08 Mrd. €; KGV-Methode entfällt |
| NDA | 155,25 | 154,29 | |
| IMB | 31,04 | 30,82 | |
| CPG | 32,54 | 32,45 | |
| DPLM | 64,02 | 63,93 | |
| SGE | 13,52 | 13,50 | |

TSE:4751 behält den Fair Value; Qualität 33,7 → 30,6, das Urteil wechselt von „beobachten“ auf „meiden“. Bei DPZ, DRI und GWW verschiebt sich nur der Value-Score um höchstens 3,6 Punkte, weil die Vergleichsgruppe andere EV/EBITDA-Werte hat. TSE:6857 weicht um 0,01 ¥ ab.

**Befund nebenbei:** Ohne Abschluss rechnet die App mit den ROIC-Nettoschulden der Bilanz. Diese lassen offenbar Leasing weg. Die Schulden im Abschluss enthalten es, wie bei allen anderen Yahoo-Titeln. Titel ohne neuen Abschluss sahen dadurch zu günstig aus.

**Verzerrung:**
- Offenes EPS kann den Fair Value heben, wenn die KGV-Methode die niedrigste war (TUI1 +2 %). Bei TUI1 entfällt dadurch auch die Gewinnprognose. Die Verlässlichkeit sinkt sichtbar von „hoch“ auf „mittel“.
- Banken und Beteiligungsgesellschaften bestehen die Probe seltener. Sie bleiben beim bisherigen Weg mit der ROIC-Zeile.
- Schuldenfreie Firmen bleiben offen, weil ROIC 0 und „fehlt“ nicht unterscheidet (3 von 897).

**Grenzen:**
- Yahoo und ROIC haben vermutlich dieselbe Vorquelle. Die Probe zeigt gleiche Abgrenzung, keinen unabhängigen Nachweis.
- Der Beleg reicht ein Jahr zurück. Liefert Yahoo auch 2027 keine vollständigen Abschlüsse, braucht das Geschäftsjahr danach eine neue Regel (ab Herbst 2027).
- Die Reihe „Bewertung je Aktie“ bekommt das neue Jahr nicht.
- Mit den Abschlüssen Dezember 2026 kommen bis zu 618 Titel dazu, höchstens etwa 620 ROIC-Abrufe je Tag (4 je Titel, alle 4 Tage).

`coverage.json` führt unter `roic_abschluss` jeden Kandidaten mit Ergebnis und Grund.

## Lücke in der Bestätigung (26.12.2026, P79, eigener Fehler)

**Befund** (Durchsicht der 144 auffälligen Titel): 61 gehaltene Abschlüsse blieben unbestätigt und liefen nach 7 Tagen ab, obwohl Yahoo denselben Stichtag und Gewinn zeigt. 42 davon stehen im Universum. Das Eigenkapital des heutigen Abrufs (`per_share`) ist bei allen 61 gleich.

| Ursache | Dateien | im Universum | Regel ab jetzt |
|---|---:|---:|---|
| Cashflow unter dem zweiten Namen des Anbieters, als abgeleitet gewertet | 21 | 13 | dieselbe gemeldete Zeile wird verglichen |
| Gewinn oder Cashflow fehlt im Block und heute (meist Japan: kein Cashflow) | 40 | 29 | Eigenkapital **und** Bilanzsumme müssen auf 0,5 % gleich sein |

Mindestens ein Hauptwert (Gewinn oder Cashflow) bleibt Pflicht. Nennt nur eine Seite den Wert, bleibt der Block unbestätigt. Die App prüft beides neu.

**Probelauf** (Bewertungseingaben vom 26.12., 05:29 UTC, gleicher Code, nur die Bestätigung ergänzt):
- 41 Abschlüsse gelten wieder. TUB bleibt offen, weil sein Umsatz 0 ist.
- 39 Fair Values dieser Titel ändern sich, 7 um mindestens 10 %: Kirin +27 %, Telefónica +25 %, Recruit +21 %, ASML Amsterdam +21 %, Genmab +15 %, Chugai +13 %, NX Holdings −11 %.
- 54 weitere Titel ändern sich über ihre Vergleichsgruppen, höchstens 6,4 %. 2 Urteile wechseln: Sumitomo Pharma kauf → beobachten, Constellation Brands beobachten → kauf.
- Bilanzsumme und zweiter Cashflow-Name von heute waren nicht gespeichert und sind im Probelauf als gleich angenommen. Der erste Lauf prüft sie wirklich; es können also weniger Titel werden.

**Weiter offen:** FLSmidth (Yahoo meldet Gewinn 0, Vergleich nicht möglich) und fünf Titel mit neuerem Geschäftsjahr ohne Bericht der Quelle (Carnival, Lennar, Adobe, SHIFT, Infineon).

**Verzerrung:** Betroffen waren vor allem Japan, Versicherer und Holdings. Ihr Fair Value beruhte auf den älteren Anbieterwerten, teils zu hoch, teils zu tief (−11 % bis +27 %).
