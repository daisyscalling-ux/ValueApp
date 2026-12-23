# Wirtschaftliche Abhängigkeiten und Treiber-Prognose (OPL P38)

Stand 17.12.2026. Konzept, noch kein Code. Dieses Dokument hält Ziel, Bestand, Methode, Regeln und Grenzen fest, bevor
gebaut wird. Jede Stufe kommt als eigene PR mit Tests und Probelauf.

## Ziel

Fair Value und 12M-Ziel sollen wirtschaftliche Abhängigkeiten jeder Firma berücksichtigen können, und zwar in allen
Sektoren, nicht nur bei Speicherherstellern. Gemeint sind Nachfrage von Kunden und Branchen, Rohstoffe, Zinsen, Währungen
und Konjunktur. Beispiel: Die KI-Investitionen der großen Cloud-Anbieter treiben den Umsatz von Speicherherstellern.

Wunsch des Nutzers: eine eigene Sicht, die vom Markt abweichen darf, also eine Chance (höher) oder ein Risiko (niedriger)
früher erkennen als der Konsens.

## Entscheidungen des Nutzers (17.12.2026)

1. **Quelle: Messung + Treiber.** Die Abhängigkeit jeder Firma wird aus ihrer Historie gemessen und durch feste Treiber
   je Branche ergänzt.
2. **Wirkung: erst Kontext, dann entscheiden.** Alle Ergebnisse tragen zunächst `scoreContribution: 0`. Über eine
   Wirkung auf Fair Value oder Ziel entscheidet der Nutzer erst nach einer Messung über mehrere Monate.
3. **Prognose aufnehmen.** Zusätzlich zur Abhängigkeit wird eine Treiber-Prognose gegen den Analystenkonsens gerechnet
   und vorwärts gemessen.
4. **Formel Stufe 2: Richtung + Prozent** (17.12.2026). Ein Richtungssignal gibt es für alle Firmen mit Treiber.
   Einen Prozentwert gibt es zusätzlich nur, wo mindestens 8 Jahresumsätze vorliegen (vor allem SEC-Firmen 2018–2025)
   und die Elastizität im Test außerhalb der Stichprobe hält.

5. **Schwellen** (17.12.2026):
   - **Messung je Firma:** t-Wert mindestens 2 in den ersten 48 Monaten UND dieselbe Richtung in den 12 Testmonaten.
   - **Richtungssignal:** „gleich“, solange die Änderung des Treibers (letzte 3 Monate gegen die 12 Monate davor)
     innerhalb von ±1 Standardabweichung seiner bisherigen Änderungen liegt.
   - **Begründung:** Bei rund 8.000 Prüfungen wären mit t ≥ 2 rein zufällig etwa 400 auffällig. Der Test außerhalb der
     Stichprobe filtert einen großen Teil davon.

## Heutiger Stand im Modell

Ein eigenes Modell für Wirtschaft oder Nachfrage gibt es nicht. Die Wirtschaft wirkt nur indirekt über fünf Wege:

| Weg | Wo | Beispiel Micron (17.12.) |
|---|---|---|
| Berichtete Zahlen | Umsatz, Marge, Cashflow in allen Methoden | Umsatz 37 → 133 Mrd. USD |
| Zyklusmitte | Marge bei Zyklikern auf den Fünfjahresschnitt | 82 % → 47 %; Fair Value 659 statt 879 |
| Analysten | Analystenziel als Fair-Value-Methode, Prognosegewinn und Konsensziel im 12M-Ziel | 32 % des Fair Value, 40 % Gewicht im 12M-Ziel |
| Markt | Peer-Multiples, 10-jährige Staatsanleihe, Beta, 52-Wochen-Band | – |
| Kontext ohne Wirkung | `cf_trends_ki`, `cf_basisraten`, `cf_sector_context` | – |

Folgen:

- Die Zyklusmitte kann einen Strukturwandel nicht von einem Gipfel unterscheiden.
- Bei Oracle wirkt der KI-Ausbau nur als Kosten: Der freie Cashflow ist negativ, und der DCF bleibt deshalb offen.
  Der Ertrag des Ausbaus steckt nur im Analystenziel.

## Bestand (Messung 17.12.2026)

| Was | Stand | Folge |
|---|---|---|
| Jahresumsatz je Firma | 5 Jahre bei 1.302 von 1.337 Titeln (ROIC-Archiv); SEC-Jahre ab 2018/19 bei 439 | Für eine Umsatz-Abhängigkeit je Firma zu kurz (5 Punkte) |
| Quartalsumsatz | nicht in der Breite | Erst aufbauen, wenn Stufe 2 es braucht |
| Kurse | 5 Jahre täglich (1.253 Beobachtungen) im Risikolauf; im Repo liegen nur Kennzahlen | Abhängigkeit der Aktie mit rund 60 Monatspunkten möglich |
| Umsatzkonsens | `revenue_estimates`, nutzbar bei 1.630 Notierungen; 135 davon mit weniger als 5 Analysten | Vergleichsbasis für die Prognose ist vorhanden |
| Wirtschaftsreihen | EZB-Daten-API und Eurostat-API erreichbar (je 1 Abruf, Antwort 200) | Quellen für Europa vorhanden |
| FRED | Verbindung von hier brach ab (HTTP/2-Fehler), nicht wiederholt | Test aus GitHub Actions nötig |
| Treiberreihe KI | Investitionen von MSFT, GOOGL, AMZN, META, ORCL aus SEC: 71 (2019), 95, 127, 155, 149 (2023), 224, 379 Mrd. USD (2025) | Erste Treiberreihe vorhanden |
| Gliederung | 22 Sektoren, 124 Branchen | höchstens 124 Treiber-Zuordnungen |
| Zeitpunktgenauigkeit | `cf_financial_history.pointInTimeUsable = false` | Rückrechnungen haben Vorgriffsrisiko |

## Stufen

### Stufe 1: Abhängigkeit (Kontext)

- **1a Gemessene Abhängigkeit der Aktie.** Monatliche Renditen der letzten 5 Jahre gegen Wirtschaftsreihen:
  Zinsänderung, Öl, Dollar gegen Euro, Industrieproduktion (Eurostat und USA), Branchenindex aus dem eigenen Universum.
  Gerechnet wird eine Regression mit allen Reihen gleichzeitig. Der Test außerhalb der Stichprobe nutzt die letzten
  12 Monate. Eine Abhängigkeit zählt nur, wenn sie dort hält und mindestens 48 Monatswerte vorliegen; sonst bleibt sie
  offen mit Grund. Die Schwellen werden vor dem Bau festgelegt und hier dokumentiert.
- **1b Treiber je Branche.** Eine kuratierte Zuordnung je Branche, z. B. Halbleiterspeicher ← Investitionen der
  Cloud-Anbieter, Fluglinien ← Öl, Banken ← Zinsstruktur, Chemie ← Gaspreis. Jede Zuordnung trägt Quelle, Begründung,
  `reviewed_on` und `review_expires` (12 Monate). Abgelaufene Zuordnungen gelten nicht.
- **Ausgabe:** `cf_wirtschaft_treiber.json` mit `scoreContribution: 0` und `inputIdentity` je Titel. Die App prüft beim
  Lesen erneut und zeigt das Ergebnis unter „Berechnung und Datenqualität“.

### Stufe 2: Treiber-Prognose gegen Konsens (Kontext, vorwärts gemessen)

- Aus Treiber und gemessener Abhängigkeit wird für jede Firma ein vom Treiber gestütztes Umsatzwachstum für das laufende
  und das nächste Geschäftsjahr gerechnet. Verglichen wird es mit dem Umsatzkonsens (`revenue_estimates`).
- Die Abweichung wird täglich gespeichert (`treiber_abweichung`). Nur Firmen mit nutzbarer Abhängigkeit und frischem
  Treiber bekommen einen Wert; die anderen bleiben offen mit Grund.
- **Messung:** Vorwärtstest und Signalvergleich prüfen, ob die Abweichung spätere Konsensänderungen (Umsatz und Gewinn
  nach 30, 90 und 180 Tagen) oder marktbereinigte Renditen vorhersagt. Ausgewertet wird getrennt nach Analystenzahl
  (unter 5 gegen 5 und mehr) und Richtung (über dem Konsens gegen darunter).
- **Richtungssignal (alle):** Die Dynamik des Treibers wird mit der Richtung der Abhängigkeit kombiniert. Dynamik heißt:
  letzte 3 Monate gegen die 12 Monate davor, bei Jahresreihen das letzte Jahr gegen den Schnitt davor. Die Richtung der
  Abhängigkeit kommt aus der Messung je Firma, sonst aus der Branche. Ergebnis: „Treiber spricht für mehr / gleich /
  weniger als der Konsens“. Die Schwellen für „gleich“ werden vor dem Bau festgelegt und hier eingetragen.
- **Prozentwert (wo belastbar):** Elastizität des Jahresumsatzes zum Treiber, gemessen über mindestens 8 Jahre, mal
  fortgeschriebene Treiberänderung. Das ergibt das vom Treiber gestützte Umsatzwachstum neben dem Konsens. Hält die
  Elastizität im Test außerhalb der Stichprobe nicht, bleibt nur die Richtung, mit Grund.

### Stufe 3: Entscheidung über die Wirkung

Erst nach mindestens 6 Monaten Vorwärtsmessung, mit mehreren unabhängigen Zeiträumen. Mögliche Wege:

- ein Szenarioband um den Fair Value;
- die Entscheidung Zyklus gegen Struktur in der Zyklusmitte;
- eine begrenzte, gekennzeichnete Anpassung des Prognosegewinns im 12M-Ziel.

Ohne messbaren Nutzen bleibt alles Kontext.

## Bewertung der Idee „dem Markt voraus“

- **Sinnvoll als prüfbare Hypothese, nicht als direkte Anhebung.** Bei viel beachteten Treibern ist der Konsens meist
  schon dort. Micron: Der Konsens erwartet 183 je Aktie gegenüber 74 berichtet, und das Konsensziel ist schon Teil von
  Fair Value und 12M-Ziel. Eine zusätzliche Anhebung würde dieselbe Erwartung doppelt zählen; die Analystenmeinung
  zählt heute schon dreifach.
- **Wo ein Vorsprung möglich ist:**
  - Zulieferer zweiter Reihe mit wenigen Analysten (135 Titel unter 5);
  - Schätzungen, die Analysten nur langsam anpassen;
  - die Gegenrichtung: Der Kurs unterstellt mehr Wachstum, als der Treiber trägt.
- **Risiken:**
  - Schein-Zusammenhänge bei wenigen Punkten. Beispiel 2023: Investitionen der Cloud-Anbieter −4 %, aber Micron-Umsatz
    −50 %, weil PC- und Handyspeicher wichtiger waren.
  - Eine Firma hängt selten nur an einem Treiber.
  - Hype-Verzerrung: Themen sehen dann am besten aus, wenn sie eingepreist sind.

## Verzerrungen (Grundsatz 8)

- Branchentreiber gelten für alle Firmen einer Branche gleich. Firmen mit anderem Geschäftsmix werden falsch gelesen;
  deshalb gilt die Messung je Firma (1a) vor der Branche.
- Die Messung begünstigt Firmen mit langer, ruhiger Kurshistorie. Junge Börsengänge bleiben offen, statt geschätzt zu
  werden.
- Die US-Datenlage ist besser (SEC, mehr Analysten). Europa und Japan bekommen seltener einen Wert; das wird je Region
  gezählt und ausgewiesen.
- Die Treiberauswahl ist eine menschliche Entscheidung. Sie wird mit Begründung dokumentiert und läuft nach 12 Monaten
  ab, damit alte Themen nicht stillschweigend weiterwirken.

## Quellen (Grundsatz 9)

- **Nur offizielle Schnittstellen:** EZB-Daten-API, Eurostat-API, Weltbank-Datei „CMO Historical Data Monthly“
  (Pink Sheet), FRED (falls aus GitHub Actions erreichbar), SEC über den bestehenden Weg mit `SEC_USER_AGENT`.
- Keine Scraper, kein Umgehen von Bot-Schutz.
- Jede Reihe mit Quell-URL, `sha256`, Periode und Abrufzeit.
- **Höchstalter:** Monatsreihen 75 Tage, Quartalsreihen 150 Tage, Jahresreihen 450 Tage, gerechnet ab dem Ende der
  Periode. Ausnahme Bauproduktion EU: 110 Tage (Entscheidung des Nutzers vom 17.12.2026), weil Eurostat sie erst etwa
  75–80 Tage nach Monatsende veröffentlicht. Ältere Werte bleiben datiert sichtbar, zählen aber nicht.

## Monatskurse (Stufe 1a, Datengrundlage, 17.12.2026)

- Der Risikolauf (`daily-risk`, `export-risk.ts`) holt je Titel ohnehin 5 Jahre Tageskurse (ROIC, `total_return`),
  speichert bisher aber nur Kennzahlen und 400 Tage für den Branchenvergleich.
- Neu speichert er aus derselben Reihe den Schlusskurs des letzten Handelstags je Monat: `daten/cf_monatskurse.json`,
  Methode `monatsschluss_total_return_v1`, `scoreContribution: 0`. Es gibt keine weitere Anfrage.
- **Regeln:**
  - Der laufende Monat fehlt, weil er unvollständig ist.
  - Ein Monat mit weniger als 10 Handelstagen fehlt, z. B. bei einem Börsengang mitten im Monat.
  - Höchstens 60 Monate.
  - Eine fehlerhafte oder widersprüchliche Tagesreihe verwirft die ganze Reihe des Titels; sie wird nicht repariert.
- **Prüfung beim Lesen** (`monatsreihePruefen`): Schema, Methode, Notierung, Bereinigung, Abruf höchstens 45 Tage alt,
  Monate aufsteigend und passend zum Datum.
- **Aufbau:** Titel, deren Risiko-Historie noch frisch ist, werden nicht neu abgerufen. Ihre Monatsreihe kommt mit dem
  nächsten regulären Abruf. Korrektur: Die Risiko-Historie gilt nur 18 Stunden als frisch, nicht 7 Tage. Die Datei
  füllt sich deshalb mit dem nächsten Tageslauf, nach 1–2 Tagen. Erster Lauf nach dem Merge (17.12.): 2 Reihen, weil
  1.328 Titel noch frisch waren.
- **Tests:** `test-monatskurse.ts` (5 Prüfungen, im Workflow `daily-risk.yml`).

## Branchentreiber (17.12.2026)

Datei: `wirtschaft/branchen_treiber.json` (`branchen_treiber_v1`). Vom Nutzer geprüft am 17.12.2026 (ValueApp#455):
`reviewed_on` 2026-12-17, `review_expires` 2027-12-17. Nach Ablauf gilt die Zuordnung nicht mehr.

- **Abdeckung:** 124 Branchen, 119 davon mit 1–3 Treibern. 5 bleiben offen mit Grund, zusammen 90 Titel: große
  Pharma, übrige Pharma, Medizintechnik, Gesundheitsdienstleister, Beteiligungsgesellschaften. Ihr Umsatz folgt
  Patenten, Zulassungen oder dem Portfolio, nicht einer Wirtschaftsreihe.
- **24 Treiberreihen aus 4 Quellen:**
  - Eurostat: Industrieproduktion gesamt und für Elektronik, Kraftfahrzeuge, Chemie, Maschinenbau und Luftfahrt;
    Bau, Einzelhandel, Verbrauchervertrauen, Inflation.
  - EZB: 10-jährige Rendite, Zinskurve, Unternehmenskredite, Dollar.
  - Weltbank: Öl, Gas, Kupfer, Aluminium, Eisenerz, Gold, Agrar, Dünger, Zellstoff.
  - SEC: Investitionen der Cloud-Anbieter.
- **Häufigste Treiber nach Titeln:** 10-jährige Rendite 302, Industrieproduktion 298, Verbrauchervertrauen 176,
  Investitionen der Cloud-Anbieter 151 (Halbleiter, Server, Netzwerk, Chipfabrik-Ausrüster, Elektrotechnik,
  Rechenzentrumsbau).
- Der Dollar ist keinem Branchenwert zugeordnet. Die Währungsabhängigkeit hängt am Absatzmarkt der einzelnen Firma und
  wird deshalb nur je Firma gemessen (1a).
- **Grenze:** Die Konjunkturreihen der Zuordnung sind europäisch. Seit 18.12.2026 gilt für US-Titel bei acht davon
  der amtliche US-Zwilling (Abschnitt „US-Reihen als Zwilling“). Für 225 japanische Titel ist noch keine Quelle
  geprüft (e-Stat/METI). Europäische Reihen werden nicht als Ersatz für US- oder japanische Firmen genutzt.
- Die Richtung „+/−“ ist eine Erwartung. Ist die Messung je Firma belastbar, gilt sie vor der Branche.

## Wirtschaftsreihen (Stufe 1, Datengrundlage, 17.12.2026)

Skript `wirtschaft/reihen.py`, Datei `daten/cf_wirtschaft_reihen.json`, Methode `wirtschaftsreihen_v1`,
`scoreContribution: 0`. Läuft täglich im Workflow `daily-risk` nach den SEC-Cashflows und hält bei einem Fehler den
Risikolauf nicht an.

- **Je Reihe:** Treiber, Quelle, Quell-URL, `sha256` der Antwort, Abrufzeit, Takt, Einheit, Aggregation, Höchstalter,
  Punkte ab 2015-01, Status `ok` oder `offen` mit Grund.
- **Identität:** Eurostat-Dimensionen müssen genau die erwartete Kategorie haben (z. B. `unit=I21`, `geo=EU27_2020`).
  Bei der EZB müssen Reihenschlüssel und Einheit passen. Bei der Weltbank wird die Spalte über den Namen gefunden, nie
  über die Lage, und die Einheit (z. B. `($/bbl)`) wird geprüft. Weicht etwas ab, bleibt die Reihe offen.
- **Tagesreihen** (Renditen): Wert des letzten Handelstags je Monat, passend zu den Monatskursen. Der laufende Monat
  fehlt.
- **Abgeleitet und gekennzeichnet:** `zinskurve` = `zins_10j` minus `zins_2j` (`abgeleitet_aus`). Ist ein Baustein
  offen, bleibt auch die Zinskurve offen.
- **Cloud-Investitionen (`ki_capex`):** Summe von `cashPpe` aus der geprüften SEC-Historie für MSFT, GOOGL, AMZN, META
  und ORCL, gebunden an Notierung und ISIN, je Kalenderjahr des Geschäftsjahresendes. Ein Jahr zählt nur, wenn alle
  fünf Werte haben; 2026 bleibt deshalb bis zu den Jahresberichten von GOOGL, AMZN und META offen. Alle Einzelwerte
  stehen mit Accession in `bestandteile`.
- **Fehler beim Abruf:** Ein abgelehnter Host wird im selben Lauf nicht erneut angefragt. Der letzte erfolgreiche Stand
  bleibt datiert mit `abruf_fehler` erhalten und zählt nur, solange er frisch ist.
- **Quellenwechsel:** Eurostat hat die HVPI-Jahresraten von `prc_hicp_manr` (endet 2025-12) nach `prc_hicp_minr`
  verlegt; dort heißt der Gesamtindex `coicop18=TOTAL`. Die Weltbank-Datei hat je Ausgabe eine neue Adresse; die alte
  Adresse lieferte nur Daten bis 2024-12. Eingetragen ist die Ausgabe Dezember 2026. Wechselt die Weltbank die Adresse,
  werden die Rohstoffreihen nach 75 Tagen offen und die Adresse muss nachgetragen werden.
- **Kredite an Unternehmen:** Jahreswachstum der EZB (`BSI … I … A`, um Umgliederungen bereinigt), nicht der Bestand.
- **Agrar und Dünger:** Weltbank-Indizes „Grains“ und „Fertilizers“ (2010=100).
- **Zellstoff bleibt offen:** Das Pink Sheet hat keinen Zellstoffpreis. Der Holzindex (Stämme, Schnittholz) ist kein
  gleichwertiger Ersatz.
- **FRED-Test (bis 18.12.2026):** aus GitHub Actions nicht erreichbar (TimeoutError). Ersetzt durch die amtlichen
  Primärquellen, siehe Abschnitt „US-Reihen als Zwilling“.
- **Grenzen:** Eurostat-Kennzeichen wie „vorläufig“ werden nicht übernommen. AMZN meldet seine Investitionen unter
  einem breiteren Posten (`PaymentsToAcquireProductiveAssets`) als die anderen vier. Die Lizenz des Pink Sheet ist
  nicht einzeln bestätigt; die Weltbank-Seite verweist auf ihre Nutzungsbedingungen und auf CC BY.
- **Tests:** `wirtschaft/test_reihen.py`, 29 Prüfungen: falsche Einheit, mehrere Reihen, falscher Schlüssel, doppelte
  Periode, zu alte Periode, Periode in der Zukunft, Wert außerhalb des Bereichs, zu wenige Werte, fehlende Prüfsumme,
  falsche ISIN, fehlende Firma, unvollständiges Jahr, alter SEC-Abruf, fehlende Spalte, fehlender Stand, abgelehnter
  Host, alter Stand nach Fehler, offener Baustein.
- **Probelauf 17.12.2026 (ohne FRED):** 24 von 27 Reihen ok, Daten ab 2015-01 (141–143 Monate). Letzte Periode:
  Eurostat 2026-10 (Bau 2026-09, Vertrauen und Inflation 2026-11), EZB und Weltbank 2026-11. `ki_capex` 2019–2025:
  71, 95, 127, 155, 149, 224, 379 Mrd. USD. Offen: Zellstoff (keine Quelle), `ip_us` und `zins_10j_us` (nicht
  abgerufen).

## Längere Historie: Renditen-Archiv statt 7 Jahre Kurse (18.12.2026)

- **17.12.:** ValueApp#460 stellte den Abruf auf 7 Jahre um, damit die Messung 60 + 12 Monate erreicht. 6 Jahre hätten
  nur 58 + 12 ergeben.
- **18.12., Ergebnis im Tageslauf:** ROIC lehnt 7 Jahre ab.
  - Der Abruf fiel nach HTTP 402 auf 5 Jahre zurück (`historyWindowYears: 5`).
  - CBOE wurde neu abgerufen und hat weiter 59 Monate ab 2022-01.
  - Die Risikowerte blieben unverändert: alle 1.628 Historien mit `requestedYears: 5`.
- **Entscheidung des Nutzers (18.12.): „46 + 12 und selbst fortschreiben“.**
  - Der Abruf geht zurück auf 5 Jahre (`MONATSKURSE_JAHRE = 5`, `MONATE_MAX = 60`). Damit entfällt die abgelehnte
    Anfrage je Lauf.
  - `worker/risk-data.ts` behält die Möglichkeit für 7 Jahre; die App nutzt sie nicht.
- **Renditen-Archiv** `daten/cf_monatsrenditen_archiv.json` (`monatsrenditen_archiv_v1`, `scoreContribution: 0`),
  geschrieben von `treiber_messung.py`:
  - Gespeichert werden abgeschlossene Monatsrenditen (Log, dividendenbereinigt) je Notierung, höchstens 72.
  - Renditen statt Kursen, weil sich bereinigte Kurse bei jeder Dividende rückwirkend verschieben. Die Rendite eines
    abgeschlossenen Monats bleibt dagegen gleich.
  - Neue Werte gewinnen immer. Ältere Monate aus dem Archiv kommen nur dazu, wenn diese drei Bedingungen erfüllt sind:
    - Notierung und Währung sind gleich;
    - mindestens 12 gemeinsame Monate liegen vor;
    - alle gemeinsamen Monate weichen höchstens 0,001 ab.
    Sonst beginnt das Archiv des Titels neu (Status `widerspruch`, `identitaet_neu`, `ueberlappung_zu_kurz`); es wird
    nichts angepasst.
  - Ein ungültiges Archiv wird beim Lesen verworfen.
  - Titel ohne neuen Abruf behalten ihr Archiv, werden aber ohne gültige aktuelle Reihe nicht gemessen.
  - Die Messung zeigt `archiv_monate`, also wie viele Monate aus dem Archiv stammen.
- **Wirkung:** Das Fenster wächst jeden Monat um einen Wert, von 46 + 12 bis 60 + 12, also nach etwa 14 Monaten
  (Februar 2028). Der Markt als Kontrolle nutzt dieselben Renditen; Monate mit weniger als 100 Titeln zählen nicht.
- **Verzerrung:**
  - Firmen, deren Archiv wegen Widerspruch oder neuer Notierung neu beginnt, bleiben länger beim kürzeren Fenster.
  - Börsengänge erreichen 44 + 12 frühestens nach 57 Monaten und bleiben bis dahin offen; die Richtung kommt dann aus
    der Branche.
- **Tests:**
  - `test_treiber_messung.py`, 7 neue Prüfungen: Fortschreiben, höchstens 72 Monate, Widerspruch, andere Währung oder
    Notierung, zu kurze Überlappung, ungültiges Archiv, Messung mit Archivmonaten.
  - `test-monatskurse.ts`: Abruf wieder mit 5 Jahren.

## Messung je Firma und Richtungssignal (Stufe 1, 17.12.2026)

Skript `wirtschaft/treiber_messung.py`, Datei `daten/cf_wirtschaft_treiber.json`, Methode `wirtschaft_treiber_v1`,
`scoreContribution: 0`. Läuft täglich im Workflow `daily-risk` direkt nach den Wirtschaftsreihen.

**Entscheidungen des Nutzers (17.12.2026):**
- **Reihen: Markt + Branchentreiber.** Die Monatsrendite jeder Aktie wird gleichzeitig gegen diese Reihen gerechnet:
  - den Markt als Kontrolle: Durchschnitt der Log-Renditen aller anderen geprüften Titel, nur Monate mit mindestens
    100 Titeln;
  - die 1–3 Treiber der Branche;
  - den Dollar als Kontrolle.
  Das sind höchstens 5 Reihen.
- **Fenster: 46 + 12 Monate, später länger** (seit 18.12. über das Renditen-Archiv, siehe oben). 5 Jahre Kurse
  ergeben höchstens 59 Monatsschlüsse und 58 Renditen.
  Die zuvor festgelegte Regel „48 + 12“ war damit nicht erreichbar; das war ein Fehler im eigenen Konzept.
  - Geschätzt wird mit allen Monaten vor den 12 Testmonaten, mindestens 44 und höchstens 60.
  - Mit dem Renditen-Archiv wächst das Fenster bis 60 + 12 (Abruf mit 7 Jahren lehnte ROIC ab, siehe oben).
  - Statistisch ändern 46 statt 48 Monate wenig: Der Standardfehler steigt um etwa 2 %, der kritische t-Wert bleibt
    bei etwa 2,02. Die eigentliche Grenze ist das kurze Fenster selbst; es enthält meist nur einen Zinszyklus.

**Regeln:**
- **Änderungen:**
  - Zinsen, Salden und Raten (Rendite, Zinskurve, Vertrauen, Inflation, Kreditwachstum) als Differenz.
  - Alle anderen Reihen als Log-Änderung.
  - Renditen nur zwischen direkt aufeinanderfolgenden Monaten.
- **Belastbar:** |t| ≥ 2 in der Schätzung (klassische Standardfehler) und dieselbe Richtung in den 12 Testmonaten.
  - Testgröße: Kovarianz zwischen der Treiberänderung und der Rendite ohne die übrigen geschätzten Anteile (partielle
    Prüfung).
  - Nur eine belastbare Messung ersetzt die Richtung der Branche (`richtung_quelle: messung`).
  - Widerspricht sie der Branche, wird das mit `widerspruch_zur_branche` gekennzeichnet.
- **Region:** EU-Reihen (Konjunktur, Euro-Zinsen, Erdgas Europa) gelten nur für Titel aus der EU, dem Vereinigten
  Königreich, der Schweiz, Norwegen, Island und Liechtenstein. Für andere Titel bleiben sie offen mit Grund
  („keine Ersatzreihe“).
- **Jahresreihen** (Cloud-Investitionen) gehen nicht in die Monatsmessung ein. Ihr Richtungssignal folgt der Branche.
- **Richtungssignal:** z-Wert der Kennzahl „Mittel der letzten 3 Monate gegen das Mittel der 12 Monate davor“ (bei
  Jahresreihen: letztes Jahr gegen Vorjahr), gemessen gegen alle früheren Werte derselben Kennzahl ab 2015.
  - „gleich“ bei |z| ≤ 1.
  - Kombiniert mit der Richtung der Abhängigkeit ergibt das „mehr“, „gleich“ oder „weniger“.
  - Mindestens 36 frühere Monatswerte bzw. 4 Jahreswerte.
  - Der Mittelwert ist der Bezug, nicht null. Ein Treiber mit stetigem Wachstum zeigt daher nur dann „steigt“, wenn
    er schneller wächst als bisher.
- **Prüfung der Eingaben:**
  - Monatskurse: Methode, Notierung, Währung gleich dem Titel, dividendenbereinigt, Abruf höchstens 45 Tage alt, nur
    abgeschlossene Monate.
  - Wirtschaftsreihen: höchstens 72 Stunden alt.
  - Branchenzuordnung: geprüft und nicht abgelaufen; sonst bleiben alle Titel offen.

**Simulation (Zufallsdaten, Öl 8 %, Aktie 6 % Eigenschwankung je Monat, 1.000 Läufe):**
- **Ohne echte Abhängigkeit:** 5,5 % mit t ≥ 2. Nach dem Test bleiben 3,3 % belastbar, also Zufallstreffer. Der
  12-Monats-Test filtert damit nur gut 40 %. Bei rund 2.500 Prüfungen sind etwa 80 Zufallstreffer zu erwarten.
- **Trefferquote bei echter Abhängigkeit (Beta):** 0,1 → 10 %, 0,2 → 32 %, 0,3 → 65 %, 0,5 → 95 %. Schwache
  Abhängigkeiten werden meist nicht erkannt; die Richtung kommt dann aus der Branche.

**Probelauf (Kopie von main, 17.12.2026, Wirtschaftsreihen aus dem Probelauf):**
- 1.342 Titel, 1.252 mit Treibern. 0 gemessen, weil die Monatskurse erst 2 Reihen haben; sie füllen sich mit dem
  nächsten Tageslauf.
- 1.150 Richtungssignale (aus der Branche): 230 „mehr“, 167 „weniger“, 753 „gleich“.
- 773 Titel haben mindestens ein Signal: 550 von 587 europäischen und 223 von 755 übrigen Titeln.
- Offen sind 921 Zuordnungen, weil EU-Reihen nicht für Titel außerhalb Europas gelten, und 9 wegen Zellstoff.
- Treiber mit Richtung am 17.12.:
  - steigt: Öl (z 1,27), Erdgas (1,25), Agrar (1,09), Cloud-Investitionen (1,75);
  - fällt: Gold (−1,58);
  - alle übrigen gleich.

**Verzerrung (Grundsatz 8):**
- Titel außerhalb Europas haben deutlich seltener ein Signal. Das ist gewollt: kein Ersatz durch EU-Reihen. Es macht
  US- und japanische Titel aber nicht „neutraler“; ihnen fehlt nur die Information.
- Die Richtung der Branche ist eine Erwartung, keine Messung. Für die meisten Titel bleibt es dabei, weil die Messung
  schwache Abhängigkeiten selten erkennt.
- Rund 3 % Zufallstreffer bedeuten: Eine einzelne belastbare Abhängigkeit ist ein Hinweis, kein Nachweis.
- Kein Signal ist eine Verlustwahrscheinlichkeit oder ein Kauf- oder Verkaufssignal.

**Tests:** `wirtschaft/test_treiber_messung.py`, 20 Prüfungen, unter anderem:
- Positivfälle: bekannte Koeffizienten, belastbare Abhängigkeit, Richtung aus der Branche.
- Fehler und Rechnung: singuläre Regression, Monatslücke, Differenz gegen Log-Änderung, steigend, ruhig, kurze
  Historie, Jahresreihe, Kombination des Signals.
- Eingaben: Währungskonflikt, fremde Notierung, nicht dividendenbereinigt, alter Abruf, laufender Monat.
- Zuordnung und Region: abgelaufene, ungeprüfte und künftige Prüfung, alte Wirtschaftsreihen, EU-Reihe für einen
  US-Titel, Branche ohne Treiber.

## Erste echte Messung (18.12.2026, daily-risk 08:21 UTC)

**Eingaben:**
- 1.330 Kurshistorien neu abgerufen, ohne Fehler. 1.330 Monatsreihen; 1.286 davon haben mindestens 59 Monate.
- `historyWindowYears: 5`, also keine abgelehnte Anfrage.
- Das Renditen-Archiv ist mit 1.218 Reihen gestartet.

**Ergebnis:**
- 552 Titel gemessen, meist mit 44–47 Schätzmonaten. Die Wirtschaftsreihen enden teils früher als die Kurse
  (Eurostat 2026-10), deshalb liegen manche Fenster unter 46.
- Offen sind 561 Titel, weil ihnen kein Treiber mit Monatsreihe zugeordnet ist (EU-Reihe bei Titel außerhalb Europas
  oder nur Jahresreihe). 11 Titel haben keine neuen Monatskurse, 4 eine zu kurze Historie.
- 807 Prüfungen, davon 54 belastbar (6,7 %; Zufall laut Simulation ~3,3 %, also etwa 27). 12 Treffer widersprechen
  der Richtung der Branche. Der Dollar ist bei 34 von 552 Titeln belastbar.

**Plausibilität:**
- **Öl, 20 Treffer:**
  - Positiv bei Ölförderern: XOM, CVX, SHELL, TTE, EQNR, GALP, OXY, EOG, FANG.
  - Positiv bei Ölfeld-Dienstleistern: HAL, BKR, SUBC.
  - Negativ bei Airlines: LHA −0,37 und RYA −0,33. DAL (−0,38, t −2,14) hielt den Test nicht.
  - Widerspruch: Rüstung (RHM, HAG) steigt mit Öl. Das ist eher die gemeinsame Ursache 2022 (Krieg) als eine echte
    Abhängigkeit; ein typischer Scheinzusammenhang.
- **10-jährige Rendite, 7 Treffer:** positiv bei Versicherern (AGN, G, MAP, SCR, UNI), negativ bei Versorgern
  (EOAN). Beides plausibel.
- **Kupfer** bei Bergbau (FCX, BOL, KGH, 5713.T), **Aluminium** bei NHY, **Gold** bei NEM, **Verbrauchervertrauen**
  bei Autos und Mode (VOW3, MBG, ITX, HM-B). Alles plausibel.
- **Banken und Zinskurve:** kein Treffer. Die Vorzeichen sind meist leicht negativ; die erwartete Abhängigkeit zeigt
  sich in diesem Fenster nicht.
- **Halbleiter und MU:** nicht gemessen. Ihr Haupttreiber, die Cloud-Investitionen, ist eine Jahresreihe. Die EU-Reihen
  für Elektronik und Kfz zeigen bei europäischen Halbleitern keinen Treffer.

**Eigener Fehler, behoben am 18.12.:** 107 britische Titel blieben offen („Währungskonflikt: Kurse in GBX, Titel in
GBP“). Pence sind eine Einheit des Pfunds, keine andere Notierung; das Projekt behandelt sie so bereits in
`qa-checks.ts`. Für Renditen ist der Faktor 100 ohne Wirkung. GBX/GBp gelten jetzt für GBP-Titel als gleiche Währung.

**Probelauf mit dem Fix** (Kopie von main nach dem Lauf):
- 658 statt 552 Titel gemessen, 958 Prüfungen, 65 belastbar, 13 Widersprüche zur Branche.
- Britische Treffer: Versorger NG, SVT und UU negativ zur Rendite, plausibel; Goldminen EDV und HOC positiv zu Gold.
- Archiv: 1.214 fortgeschrieben, 112 neu, 4 neu begonnen wegen zu kurzer Überlappung.

## US-Reihen als Zwilling europäischer Treiber (18.12.2026)

**Entscheidung des Nutzers:** „US-Zwilling je Treiber“. Für Titel mit Land `US` gilt statt einer europäischen Reihe
die amtliche US-Entsprechung. Die Alternativen „nur Gesamtgrößen“ und „nur als Kontext laden“ wurden nicht gewählt.

**Quellen** (je Lauf ein Abruf je Datei, Werke der US-Bundesregierung):

| Quelle | Datei | Reihen |
|---|---|---|
| Federal Reserve, G.17 | `releases/g17/Current/ipdisk/ip_sa.txt` | Industrieproduktion, saisonbereinigt, 2017=100 |
| US-Finanzministerium | Daily Treasury Par Yield Curve, CSV aller Jahre | Rendite 2 und 10 Jahre |

**Zuordnung** (`US_ZWILLING` in `treiber_messung.py`, gleich `WT_US_ZWILLING` in der App):

| Europäischer Treiber | US-Reihe | Code |
|---|---|---|
| `ip_eu` | `ip_us` Industrieproduktion gesamt | G.17 B50001 |
| `ip_eu_elektronik` | `ip_us_elektronik` Computer und Elektronik | G.17 G334 |
| `ip_eu_kfz` | `ip_us_kfz` Kraftfahrzeuge und Teile | G.17 G3361T3 |
| `ip_eu_chemie` | `ip_us_chemie` Chemie | G.17 G325 |
| `ip_eu_maschinen` | `ip_us_maschinen` Maschinenbau | G.17 G333 |
| `ip_eu_luftfahrt` | `ip_us_luftfahrt` Luft- und Raumfahrt, übrige Fahrzeuge | G.17 G3364T9 |
| `zins_10j` | `zins_10j_us` | Treasury „10 Yr“, Monatsletzter |
| `zinskurve` | `zinskurve_us` = 10 J − 2 J | Treasury „10 Yr“ − „2 Yr“ |

**Regeln**
- Identität der Quelle: G.17-Reihe nur mit genau einer Kennzeile und passender Bezeichnung; Treasury-Spalte über den
  Namen. Sonst bleibt die Reihe offen. Frische, Wertebereich und Mindestlänge wie die übrigen Monatsreihen (75 Tage).
- Jeder Treiber trägt `reihe` (die tatsächlich genutzte Reihe). Ein US-Zwilling trägt zusätzlich `reihe_region: "us"`;
  die App zeigt „(USA: …)“ und einen Satz unter „Berechnung und Datenqualität“.
- Zunächst kein Zwilling für Verbrauchervertrauen, Bau, Inflation, Einzelhandel, Unternehmenskredite und Erdgas Europa
  (vier davon seit der zweiten Stufe, siehe unten). Japan (225 Titel) bekommt keine US-Reihe; die Quelle dort ist noch
  offen.
- Nur der ISO-Code `US` zählt. 2 Titel tragen „United States“ im Universum und bleiben ohne Zwilling (Identität vor
  Inhalt); das Landfeld ist ein eigener Befund.
- Die App prüft die Zuordnung nach (`wtReiheFuer`): falscher Zwilling, EU-Reihe für einen US-Titel, Zwilling für
  Japan oder fehlende Kennzeichnung halten den Treiber offen.

**Probelauf** (Kopie von main, Reihen vom 18.12., US-Dateien von hier einmal abgerufen, gleiche Kurse und Archiv):

| | main | mit US-Zwilling |
|---|---|---|
| Titel gemessen | 658 | 918 |
| belastbare Abhängigkeiten | 65 | 101 |
| Richtungssignale | 1.150 | 1.513 |
| US-Titel gemessen | 90 | 350 |
| US-Titel ohne Signal | 376 | 130 |

- Nicht-US-Titel: 0 von 814 geändert.
- US-Treiber über Zwilling: 363. 36 belastbar, 310 nicht belastbar, 17 offen (Kurshistorie fehlt oder zu kurz).
  Quote 10,4 % der Prüfungen gegen 3,3 % Fehlalarm in der Simulation.
- Plausibel: gegen die 10-jährige Rendite belastbar negativ RKT (Hypotheken, t −5,5), FICO, REITs (AMT, O, SBAC, INVH,
  VICI, CCI, MAA, CPT, PSA, UDR, EXR), Hausbauer (LEN, DHI, PHM, NVR), VZ, TMUS, Versorger (ATO, AWK, LNT).
  Positiv zur Luftfahrtproduktion: HII.
- Banken gegen die US-Zinskurve: kein Treffer (26 Prüfungen), wie in Europa.
- **Auffällig:** 7 Titel hängen belastbar *negativ* an der Industrieproduktion (IR, PNR, GWW, FERG, BNY, OMC, FTV),
  entgegen der Branchenrichtung „+“. Sie sind als Widerspruch gekennzeichnet; es gilt die gemessene Richtung. Eine
  ökonomische Erklärung fehlt; Scheinzusammenhang ist möglich (Schätzfenster 2022–2025 mit Zinsschock). Beobachten.
- Treiberrichtung November 2026: US-Rendite 10 J steigt (z 1,04) → für zinssensible Titel Gegenwind (108 Signale
  „weniger“); Industrieproduktion in allen Teilreihen „gleich“.
- **Verzerrung:** US-Titel bekommen jetzt mehr Signale als japanische. Das betrifft nur die Abdeckung, nicht die
  Richtung; Kontext ohne Score-Beitrag.

**Prüfung nach dem Tageslauf** (daily-risk 18.12.2026, 12:27 UTC):
- Fed G.17 und US-Finanzministerium waren aus GitHub Actions erreichbar; alle 9 US-Reihen ok, Stand 2026-11.

| | Probelauf | Lauf |
|---|---|---|
| gemessen | 918 | 918 |
| belastbar | 101 | 102 |
| Signale | 1.513 | 1.513 |

- US-Teil identisch: 350 US-Titel gemessen, 130 ohne Signal, 363 Treiber über Zwilling.
- Die Abweichung von +1 belastbar kommt aus 3 europäischen Titeln an der Schwelle t ≥ 2 mit neueren Monatskursen:
  ACX.MC und EPI-A.ST neu belastbar, WRT1V.HE nicht mehr; 1 Signal anders.
- Die App liest die Datei mit 1.342 gültigen Titeln, rechnet 1.513 Signale gleich nach und meldet 0 Abweichungen.

## US-Zwillinge, zweite Stufe (18.12.2026)

**Entscheidungen des Nutzers:**
- Einzelhandel real über den CPI.
- Bau über den Fed-Index Baumaterial.
- Nach dem Probelauf: „Vier jetzt, zwei später“. Inflation und Einzelhandel werden abgerufen und gespeichert, aber noch
  nicht zugeordnet.

**Neue Quellen** (je Lauf einmal; Werke der US-Bundesregierung außer UMich):

| Quelle | Datei | Abrufe |
|---|---|---|
| BLS, Verbraucherpreise | API v1 ohne Schlüssel, `CUUR0000SA0` und `CUSR0000SA0` | 4 (2 Reihen × 2 Zeiträume) |
| University of Michigan | `tbmics.csv` (Index der Verbraucherstimmung) | 1 |
| Census, Einzelhandel | `mrtssales92-present.xlsx`, ein Blatt je Jahr | 1 |
| Federal Reserve H.8 | ZIP der ganzen Veröffentlichung (8,5 MB, 79 MB XML) | 1 |
| Fed G.17, Weltbank | wie bisher, neue Spalten | 0 |

- Die Census-API (`api.census.gov`) verlangt seit dieser Messung einen Schlüssel. Daher nutzen wir die freie Excel-Datei.
- FRED bleibt gesperrt.

**Zuordnung** (`US_ZWILLING`, gleich `WT_US_ZWILLING` in der App):

| Europäischer Treiber | US-Reihe | Quelle, Code | Hinweis |
|---|---|---|---|
| `bau_eu` | `bau_us` | G.17 B54100 „Construction supplies“ | Näherung: Baumaterial statt Bauleistung, im Namen gekennzeichnet |
| `vertrauen_eu` | `vertrauen_us` | UMich ICS_ALL | Index 1966=100, nicht saisonbereinigt; Messung als Differenz wie die EU-Salden |
| `kredit_unternehmen` | `kredit_us` | H.8 B1023NCBCMG (C&I, bruchbereinigt) | Abgeleitet: Mittel der annualisierten Monatsraten der letzten 12 Monate; Differenz |
| `erdgas_eu` | `erdgas_us` | Weltbank „Natural gas, US“ | Henry Hub, USD/mmbtu |

**Gespeichert, noch kein Zwilling** (`US_ZWILLING_SPAETER`, Feld `zwilling_spaeter_fuer`):

| Europäischer Treiber | US-Reihe | Ableitung |
|---|---|---|
| `inflation_eu` | `inflation_us` | CPI-U ohne Saisonbereinigung, Veränderung zum Vorjahresmonat |
| `einzelhandel_eu` | `einzelhandel_us` | Census, Einzelhandel ohne Kfz, saisonbereinigt (`einzelhandel_us_nominal`), geteilt durch CPI-U saisonbereinigt |

**Regeln**
- Quellidentität:
  - BLS: genau die erwartete Reihe je Antwort; nur M01–M12, das Jahresmittel M13 zählt nicht.
  - UMich: Kopf genau `Month, YYYY, ICS_ALL`.
  - Census: Monatskopf mit dem Jahr des Blatts; genau ein Abschnitt ADJUSTED und darin genau eine Zeile mit dem Namen.
  - H.8: genau eine Reihe mit dem Namen, monatlich und saisonbereinigt; die Kurzbeschreibung muss wörtlich stimmen.
  - Weicht etwas ab, bleibt die Reihe offen.
- BLS-Tagesgrenze: Lehnt die API ab („nicht ausgeführt“), wird der Host im Lauf nicht erneut angefragt (Grundsatz 9).
  Aus GitHub Actions ist die Grenze von 25 Abfragen am Tag je Adresse ein Risiko, weil sich viele Läufe eine Adresse
  teilen können. Dann bleiben CPI, Inflation und realer Einzelhandel offen und nennen den Grund.
- Ableitungen tragen `abgeleitet_aus` und `ableitung`. Ein Monat entsteht nur, wenn alle nötigen Werte da sind.
  Eine Lücke im Baustein bleibt eine Lücke, nie eine Schätzung.
- Bausteine (`cpi_us`, `cpi_us_sa`, `einzelhandel_us_nominal`, `kredit_us_rate`) tragen weder `treiber` noch
  `us_zwilling_fuer` und werden nicht gemessen. CPI und Kreditrate beginnen 2014, damit Vorjahr und 12-Monats-Mittel
  ab 2015 vorliegen.

**Befund: Der CPI für Oktober 2025 fehlt.**
- Die BLS hat ihn wegen der Haushaltssperre 2025 nicht erhoben.
- Folge:
  - `inflation_us` fehlt für 10/2025 und 10/2026.
  - `einzelhandel_us` fehlt für 10/2025.
- Wirkung im Probelauf mit allen sechs Reihen: Die gemeinsame Firmenmessung hatte nur 54 bzw. 55 Monate statt
  mindestens 56. 12 Titel hätten ihre Messung verloren: 8 Versicherer über die Inflation (AIZ, BRK-B, CB, EG, ERIE,
  HIG, L, TRV), 4 Verpacker über den Einzelhandel (AMCR, BALL, PKG, SW).
- Das Richtungssignal braucht 15 zusammenhängende Monate. Es bliebe offen: beim Einzelhandel bis etwa Februar 2027,
  bei der Inflation bis etwa Januar 2028.
- Deshalb sind beide noch keine Zwillinge. Wieder prüfen, sobald das Monatsarchiv länger ist (etwa Februar 2027).

**Probelauf** (Kopie von main, Reihen vom 18.12., neue US-Dateien von hier einmal abgerufen, gleiche Kurse und Archiv):

| | main | mit vier neuen Zwillingen |
|---|---|---|
| Titel gemessen | 918 | 978 |
| belastbare Abhängigkeiten | 102 | 109 |
| Richtungssignale | 1.513 | 1.687 |
| US-Titel gemessen | 350 | 410 |
| US-Titel ohne Signal | 130 | 86 |

- Nicht-US-Titel: 0 geändert. Kein Titel verliert seine Messung.
- Neue Zwilling-Treiber: 174. 6 belastbar, 162 nicht belastbar, 6 offen (Kurshistorie zu kurz).
- Belastbar zur Verbraucherstimmung positiv: ABNB, MGM, NCLH, RCL, TGT. VRSN ist negativ, entgegen der Branchenannahme
  „+“, und als Widerspruch gekennzeichnet.
- Bau, Kredite und Erdgas: kein belastbarer Treffer.
- Treiberrichtung November 2026: alle vier „gleich“ (z zwischen −0,6 und 0,5). Die 174 neuen Signale sind also „gleich“.
- Nebenwirkung der gemeinsamen Messung: Weitere Regressoren verschieben 3 bestehende Prüfungen. APA (Öl) und CAT
  (Getreide) sind neu belastbar, LNT (Rendite 10 J) nicht mehr. Kein Signal ändert sich.
- **Verzerrung:** US-Titel bekommen noch mehr Abdeckung als japanische und europäische Titel mit fehlenden Reihen.
  Das betrifft die Abdeckung, nicht die Richtung; Kontext ohne Score-Beitrag.
- Die App muss zuerst deployt werden: Die alte App verwirft 174 Treiber der neuen Datei („Zugeordnete Reihe weicht ab“).
  Die neue App nimmt eine Datei ohne den neuen Zwilling nur als offenen Treiber an.

**Prüfung nach dem Tageslauf** (daily-risk 18.12.2026, 16:30 UTC). Zwei eigene Fehler:

1. **BLS per GET:** Der Zeitraum wurde als GET-Parameter übergeben. Die API übergeht ihn dort und liefert die letzten
   3 Jahre. Beide Abfragen je Reihe waren gleich, deshalb „doppelte Periode“; CPI, Inflation und realer Einzelhandel
   blieben offen. Vorab getestet hatte ich POST, gebaut dann GET; der Probelauf stellte die Antworten nach und sah den
   Fehler deshalb nicht.
   - Behoben: POST mit JSON-Körper.
   - Neue Prüfung: Jedes Jahr muss im angefragten Zeitraum liegen.
   - Live-Abruf von hier: `cpi_us` und `cpi_us_sa` 2014-01 bis 2026-11, je 154 Werte (Oktober 2025 fehlt).
2. **UMich, laufender Monat:** Die Datei enthielt am Lauftag schon den vorläufigen Dezemberwert. Die Reihe wurde als
   „Letzte Periode liegt in der Zukunft“ verworfen.
   - Behoben: Der laufende Monat fällt weg, wie bei den Tagesreihen.

Die übrigen Quellen waren aus GitHub Actions erreichbar: Census, Fed H.8, G.17 Baumaterial und Weltbank Henry Hub.

| | Probelauf | Lauf 18.12. | Probelauf mit Korrektur |
|---|---|---|---|
| gemessen | 978 | 933 | 978 |
| belastbar | 109 | 103 | 109 |
| Signale | 1.687 | 1.616 | 1.687 |
| US-Titel ohne Signal | 86 | 119 | 86 |

- Die Lücke im Lauf erklärt sich vollständig durch die offene Verbraucherstimmung: 71 Treiber und 71 Signale; 6
  belastbare Abhängigkeiten.
- Die App liest die Lauf-Datei mit 0 Abweichungen (1.342 Titel, 1.616 Signale nachgerechnet gleich).

## Japan-Zwillinge, erste Stufe (18.12.2026)

**Bestand vorher** (Lauf 18.12.): 225 Titel mit Land JP, 44 gemessen, 154 ohne jedes Signal. Fast alle offenen
Treiber sind europäische Reihen ohne Ersatz für Japan (`ip_eu` 59, `zins_10j` 40, `vertrauen_eu` 39, `bau_eu` 33,
`ip_eu_kfz` 30, `erdgas_eu` 18, `ip_eu_elektronik` 17, `einzelhandel_eu` 16, `ip_eu_maschinen` 15, `ip_eu_chemie` 13,
`zinskurve` 12, `kredit_unternehmen` 9, `inflation_eu` 6).

**Entscheidungen des Nutzers:**
- Umfang „Ohne Schlüssel“: nur frei abrufbare amtliche Reihen. e-Stat (Branchenproduktion) braucht einen App-Schlüssel;
  METI lehnt automatische Abrufe ab (HTTP 403, nicht erneut angefragt).
- Bau Japan „Offen lassen“: Die OECD hat nur Baubeginne von Wohnungen; das ist ein zu schmaler Ersatz.
- Einzelhandel Japan: eigene Frischegrenze 110 Tage, wie bei der EU-Bauproduktion. Die OECD übernimmt die Reihe
  später als die Industrieproduktion (gemessen 18.12.: letzter Wert 2026-09, 79 Tage; Grenze sonst 75).

**Quellen** (je Lauf einmal abgerufen):

| Quelle | Datei | Abrufe |
|---|---|---|
| OECD, Kurzfristindikatoren | SDMX-CSV `DSD_STES@DF_INDSERV`, je Reihe ein Schlüssel | 2 |
| Finanzministerium Japan | `jgbcme_all.csv` (bis Ende Vormonat) und `jgbcme.csv` (laufender Monat) | 2 |
| Cabinet Office (ESRI) | `shouhi2.xlsx`, Tabelle 2, saisonbereinigt | 1 |
| Weltbank | wie bisher, Spalte „Liquefied natural gas, Japan“ | 0 |

**Zuordnung** (`JP_ZWILLING`, gleich `WT_JP_ZWILLING` in der App; Kennzeichnung `reihe_region: "jp"`):

| Europäischer Treiber | Japan-Reihe | Quelle, Schlüssel | Messung |
|---|---|---|---|
| `ip_eu` | `ip_jp` | OECD `JPN.M.PRVM.IX.BTE.Y._Z._Z.N` (B-D, Index 2015=100, saisonbereinigt) | Log-Änderung |
| `einzelhandel_eu` | `einzelhandel_jp` | OECD `JPN.M.TOVM.IX.G47.Y._Z._Z.N` (Volumen, real, saisonbereinigt) | Log-Änderung |
| `zins_10j` | `zins_10j_jp` | MOF, Spalte `10Y`, letzter Handelstag des Monats | Differenz |
| `zinskurve` | `zinskurve_jp` | abgeleitet: `zins_10j_jp` minus `zins_2j_jp` (MOF `2Y`) | Differenz |
| `vertrauen_eu` | `vertrauen_jp` | ESRI „Consumer Confidence Index“, Haushalte ab zwei Personen | Differenz |
| `erdgas_eu` | `erdgas_jp` | Weltbank LNG Japan, USD/mmbtu | Log-Änderung |

Für Japan offen bleiben: `bau_eu`, alle Branchen-Produktionen (`ip_eu_kfz`, `_elektronik`, `_maschinen`, `_chemie`,
`_luftfahrt`), `kredit_unternehmen`, `inflation_eu`.

**Regeln**
- OECD: Jede Zeile muss in allen neun Schlüsselfeldern zum Schlüssel passen, die Indexbasis 2015 tragen und den
  Einheitenfaktor 0 haben. Eine abweichende Zeile verwirft die Reihe. Abruf mit `Accept: application/vnd.sdmx.data+csv`.
- MOF: Einheit „(Unit : %)“ in der Titelzeile, Spalte über den Namen; „-“ ist kein Wert. Beide Dateien werden
  zusammengeführt; ein Tag in beiden muss denselben Wert haben, sonst bleibt die Reihe offen. Der laufende Monat fällt weg.
- ESRI: Tabelle muss als „seasonally adjusted series“ bestätigt sein. Der Code `JJJJ00MMMM` muss zum englischen Monat
  passen. Der laufende Monat fällt weg.
- Die Reihen tragen `jp_zwilling_fuer`; nie zugleich `us_zwilling_fuer`. Zwilling gilt nur für den ISO-Code `JP`.
- Hinweis an der Reihe `vertrauen_jp` und in der App: Seit Oktober 2018 wird per Post und online erhoben; die Quelle
  weist auf einen möglichen Bruch hin. Er liegt im Schätzfenster einzelner Titel; eine Monatsdifferenz ist betroffen.

**Probelauf** (Kopie von main, Reihen einmal live abgerufen, gleiche Kurse und gleiches Archiv für beide Läufe):

| | main | mit Japan-Zwillingen |
|---|---|---|
| Titel gemessen | 978 | 1.115 |
| belastbare Abhängigkeiten | 109 | 126 |
| Richtungssignale | 1.687 | 1.871 |
| JP-Titel gemessen | 44 | 181 |
| JP-Titel ohne Signal | 154 | 27 |

- Geändert: 157 Titel, alle mit Land JP. Kein Titel verliert seine Messung; kein bestehender Treiber ändert Status
  oder Signal.
- Neue Japan-Treiber: 184. 17 belastbar, 165 nicht belastbar, 2 offen (Kurshistorie zu kurz).
- Belastbar:
  - Zinskurve positiv bei 8 Banken (7186, 8306, 8308, 8309, 8316, 8331, 8354, 8411).
  - LNG negativ bei 3 Chemiewerten (4043, 4183, 4188), wie die Branchenannahme.
  - Rendite 10 J positiv bei 6178, 8591 und 8604; bei 8591 und 8604 entgegen der Branchenannahme „−“.
  - Verbrauchervertrauen: 6724 positiv; 4689 negativ, entgegen „+“.
  - Industrieproduktion: 9766 negativ, entgegen „+“.
  - Die vier Widersprüche sind gekennzeichnet; es gilt die gemessene Richtung.
- Treiberrichtung (letzte 3 gegen 12 Monate): `zins_10j_jp` steigt (z 1,68), `erdgas_jp` steigt (z 1,30), die übrigen
  „gleich“. Daraus: 126 neutral, 46 Gegenwind, 12 Rückenwind.
- Noch ohne Signal (27): 12 ohne Treiberzuordnung (Pharma, Gesundheit), 7 nur Kfz, 3 Elektronik und Kfz, 5 nur
  Inflation. Der Einzelhandel ist mit der 110-Tage-Grenze abgedeckt.
- App-Prüfung der Probelauf-Datei: 1.342 Titel gültig, 1.871 Signale nachgerechnet gleich, 0 Abweichungen. Die alte
  App verwirft die 184 Japan-Treiber („Zugeordnete Reihe weicht ab“). Deshalb zuerst die App deployen. Die neue App liest
  eine Datei ohne Japan-Reihe nur als offenen Treiber (1.687 Signale, 0 Abweichungen).

**Verzerrungen (Grundsatz 8)**
- Zinsen: Die Bank of Japan hielt die 10-jährige Rendite bis März 2024 nahe einem Zielwert. Im Schätzfenster
  (ab etwa 2022) schwankt sie deshalb wenig. Das macht belastbare Treffer seltener, nicht häufiger. Die 8 belastbaren
  Banken zur Zinskurve sollten mit wachsendem Archiv erneut geprüft werden.
- LNG Japan ist großteils an den Ölpreis gebunden. Bei Titeln mit Öl und Erdgas teilen sich beide Reihen die Wirkung;
  die einzelnen t-Werte werden kleiner. Auch das wirkt gegen, nicht für belastbare Treffer.
- Japanische Titel bekommen jetzt fast dieselbe Abdeckung wie US-Titel. Die restliche Lücke betrifft Branchen mit
  Kfz-, Elektronik- und Maschinenreihen. Kontext ohne Score-Beitrag.

## Mehr Treiber je Firma (P55, 23.12.2026)

**Anlass:** Wunsch des Nutzers, bei Meta standen nur zwei Punkte. Bestand: 91 Titel ohne Treiber, 546 mit einem, 581 mit
zwei, 124 mit drei.

**Entscheidung des Nutzers (23.12.2026): „Vorschlag umsetzen“.** Weiter höchstens drei Treiber je Branche (Grenze der
Regression: Markt, Dollar und drei Treiber).

| Änderung | Branchen | Gruppentest (t in erwarteter Richtung) |
|---|---|---|
| Rendite 10 Jahre, + | Major banks, Regional banks, Banks - Regional | große Banken EU 4,2, JP 5,7, US 0,5; regionale EU 2,4, JP 5,0, US −0,1 |
| Rendite 10 Jahre, − | Medical specialties | EU 1,9, US 3,3, JP 1,9 |
| Rendite 10 Jahre, − | Pharmaceuticals: major | EU 0,8, US 2,2, JP 3,6 |
| Rendite 10 Jahre, − | Household/Personal care | EU 2,6, US 1,9 |
| Rendite 10 Jahre, − | Beverages: non-alcoholic | US 3,6 |
| Rendite 10 Jahre, − | Food: specialty/candy | EU 1,3, US 2,5, JP 1,4 |
| Rendite 10 Jahre, − (Annahme, schwach) | Internet software/Services | EU 1,7, US 0,2, JP 1,4 |
| Rendite 10 Jahre, − (Annahme, schwach) | Packaged software | EU 1,1, US 0,5, JP 2,5 |
| Rendite 10 Jahre, − (Annahme, schwach) | Data processing services | US 2,0 |
| Öl, − | Household/Personal care | EU 2,7, US 2,6 |
| Verbrauchervertrauen, + | Homebuilding | EU 1,4, US 0,7, JP 2,9 |
| Öl von − auf **+** | Oil refining/Marketing | EU 4,6, US 3,9 |

Gruppentest: mittlere Monatsrendite der Titel einer Branche und Region gegen Markt, Dollar und den Kandidaten, ab 3 Titeln.

- **Eigener Fehler, behoben:** Bei Raffinerien stand Öl als Belastung. Die Kurse zeigen in beiden Regionen das Gegenteil.
- **Eigene Investitionen:** Für MSFT, GOOGL, GOOG, AMZN, META und ORCL sind die Cloud-Investitionen zuerst Kosten.
  Der Treiber bleibt sichtbar, trägt aber keine Richtung und kein Signal (`eigene_investition`). Betroffen sind heute
  META, GOOGL, GOOG und AMZN; MSFT und ORCL haben den Treiber nicht. Notierung oder ISIN genügt für die Zuordnung.
- **Dollar als eigene Zeile** (Feld `dollar` je Titel): war schon Teil jeder Messung. Eine Richtung gibt es nur bei
  belastbarer Messung, eine Branchenannahme nie.
- **Verworfen:** Einzelhandel für Internetfirmen (US −0,7, JP −1,1); Gold für Bergbau, weil es im Probelauf alle drei
  Kupfer-Treffer verdrängt.

**Probelauf** (Daten von main, 23.12.2026; alle Zahlen gegen denselben Stand ohne Änderung):
- 293 Titel mit geänderter Zuordnung; ohne Treiber 91 → 5; mit drei Treibern 124 → 250.
- Gemessen 1.114 → 1.214 Titel, belastbar 126 → 167 (51 neu, 10 entfallen), Signale 1.871 → 2.166.
- Bei 7 japanischen Banken ersetzt der Zins die Zinskurve, weil beide Reihen eng zusammenhängen.
- Dollarzeile bei 1.214 Titeln, 60 davon belastbar.

**Grenzen und Verzerrung (Grundsatz 8):**
- Rund 64 belastbare Treffer wären laut Simulation (3,3 %) auch durch Zufall zu erwarten.
- Die Kandidaten waren vorab wirtschaftlich begründet, die Auswahl daraus stützt sich aber auf dieselben Kurse. Der
  Beleg wirkt dadurch besser, als er ist. Erst neue Monate zeigen, ob er hält.
- Die Zinsannahme gilt für alle Titel einer Branche gleich. US-Banken bekommen sie, obwohl der Gruppentest dort nichts zeigt.
- Die übrigen Zuordnungen wurden nicht neu geprüft; das Ablaufdatum 17.12.2027 bleibt.
- Weiter reiner Kontext: `scoreContribution: 0`.

**Nachlaufprüfung** (daily-risk 23.12.2026, 16:55 UTC): 1.214 gemessen, 167 belastbar, 2.166 Signale, gleich dem Probelauf.
Ohne Treiber sind 5 Titel.

## Stufe 2: Richtung gegen Konsens (23.12.2026)

Skript `wirtschaft/treiber_konsens.py`, Methode `treiber_konsens_v1`, `scoreContribution: 0`. Läuft täglich im Workflow
`fv-verlauf`. Tagesstände in `daten/treiber_konsens/`, Auswertung in `daten/cf_treiber_konsens.json`.

**Entscheidung des Nutzers (23.12.2026): nur die Richtung, kein Prozentwert.** Sie ersetzt Punkt 4 der Entscheidungen vom
17.12.

### Warum kein Prozentwert

Gemessen an 346 US-Titeln mit 8 Jahresumsätzen (SEC), 535 Paare aus Titel und Treiber. Je Paar wurde jedes Jahr einmal
ausgelassen und aus den übrigen vorhergesagt. Vergleich: Die Firma wächst wie im Schnitt ihrer übrigen Jahre. Zahl =
mittlerer Fehler des Treibermodells gegen diesen Vergleich.

| Auswahl | alle Zieljahre | Zieljahre außerhalb 2020–2022 |
|---|---:|---:|
| alle Paare | +8 % | +12 % |
| t ≥ 2 und erwartete Richtung | −8 % | +6 % |
| gemeinsame Elastizität, 14 Ölwerte | −41 % | −6 % |

- Der Treiber des Zieljahres war dabei bekannt. In der Praxis müsste er geschätzt werden; das Ergebnis ist eine Obergrenze.
- Der Vorteil kommt fast nur aus den Pandemie-Jahren.
- Außerhalb der USA fehlt die Datenbasis: Das ROIC-Archiv hat meist 5 Jahre.

### Regeln

| Regel | Wert | Begründung |
|---|---|---|
| Signal je Titel | „mehr“ oder „weniger“, wenn mindestens ein Branchentreiber es zeigt und keiner dagegen; sonst „gleich“ oder „widerspruch“ | kein Saldo, weil die Treiber nicht gewichtet sind |
| Dollar | zählt nicht mit | nur Kontrolle in der Regression |
| Gemessen wird | Änderung von Umsatz- und Gewinnkonsens für das nächste Geschäftsjahr des Starttags | läuft über 180 Tage durch; gleiches Geschäftsjahr auf ±10 Tage |
| Horizonte | 30, 90, 180 Tage, ±5 | Konzept vom 17.12. |
| Vergleich | Median der Titel mit „gleich“ in derselben Region (ab 20); zusätzlich Region und Sektor (ab 10) | siehe Verzerrung |
| Mindestzahl | 200 Paare insgesamt, 30 je Teilgruppe | darunter offen |
| vorläufig | unter 4 unabhängigen Zeiträumen | wie im Signalvergleich |
| Frische | Treiber höchstens 72 Stunden, Konsens höchstens 7 Tage | älter ist kein Stand dieses Tages |
| Offen | Gewinnkonsens am Starttag nicht positiv; ISIN, Währung, Wertpapierart oder Aktiengattung geändert | keine sinnvolle Prozentänderung |

Teilgruppen: Signal, Treiber, Analystenzahl (unter 5, ab 5), Quelle der Richtung (Messung, Branche) und ob sich der
Gewinnkonsens in den 90 Tagen davor schon in Signalrichtung bewegt hatte.

### Bestand

Sechs Stände sind aus der Git-Historie nachgetragen (18. bis 23.12.2026, je Tag der letzte Commit, mit Commit-Kennung).

| Stand | Titel | mehr | weniger | gleich | Widerspruch |
|---|---:|---:|---:|---:|---:|
| 18.12. | 1.048 | 244 | 265 | 539 | 0 |
| 23.12. | 1.279 | 271 | 409 | 584 | 15 |

Am 23.12. sind 63 von 1.342 Titeln offen: 46 ohne Richtungssignal, 14 ohne nutzbaren Konsens, 2 ohne eindeutige Notierung,
1 ohne Konsens zur Notierung. Der Sprung zum 23.12. kommt von der neuen Zuordnung (P55). Je Tag rund 100 KB, etwa 37 MB im
Jahr.

Erste Auswertung: 30 Tage ab etwa 17.01.2027, 90 Tage ab etwa 18.03., 180 Tage ab etwa 16.06.2027.

### Verzerrung und Grenzen (Grundsatz 8)

- **Wenige Wetten:** Alle 680 Signale mit Richtung hängen an 6 Treibern (Zinsen, Cloud-Investitionen, Öl, Agrar, Erdgas, Gold).
  Viele Paare sind deshalb kein Beleg für viele unabhängige Treffer. Maßgeblich ist die Auswertung je Treiber.
- **Branche ist kein brauchbarer Vergleich:** Fast alle Titel einer Branche haben dasselbe Signal. Ein Vergleich in der Branche
  würde die Wirkung wegrechnen. Deshalb zählt die Region als Hauptvergleich. Dort kann aber ein Branchentrend wie ein Treffer
  des Treibers aussehen. Der engere Vergleich mit Region und Sektor ist nur bei 166 der 680 Titel möglich.
- **Laufende Trends:** Konsensänderungen setzen sich oft fort. Am 23.12. war der Gewinnkonsens der Titel mit „mehr“ in den 90
  Tagen davor im Median schon um 2,3 % gestiegen („weniger“: 0,0 %, „gleich“: 0,7 %). Ein Vorsprung zeigt sich nur in der
  Teilgruppe `konsens_zuvor:noch_nicht`.
- Renditen sind nicht ausgewertet. Sie lassen sich später über die Tagesstände des Signalvergleichs ergänzen.
- Die App zeigt die Messung noch nicht an.

## Offene Punkte

- US-Zwillinge für Inflation und Einzelhandel: Reihen werden gespeichert. Zuordnung wieder prüfen, wenn das Archiv
  länger ist (etwa Februar 2027). BLS, UMich, Census und H.8 waren im Lauf 18.12. 17:00 UTC erreichbar.
- Japan, zweite Stufe: Branchenproduktion (Kfz, Elektronik, Maschinen, Chemie) nur über e-Stat mit App-Schlüssel;
  Inflation und Kredite offen. Bau bleibt offen (Entscheidung des Nutzers).
- Erreichbarkeit von OECD, MOF und ESRI aus GitHub Actions im ersten Lauf prüfen; danach gegen den Probelauf
  abgleichen (1.115 / 126 / 1.871).
