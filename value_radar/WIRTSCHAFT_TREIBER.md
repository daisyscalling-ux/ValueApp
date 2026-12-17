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
- Die genaue Formel ist eine Methodenfrage an den Nutzer und wird vor dem Bau gestellt.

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

- **Nur offizielle Schnittstellen:** EZB-Daten-API, Eurostat-API, FRED (falls aus GitHub Actions erreichbar), SEC über
  den bestehenden Weg mit `SEC_USER_AGENT`.
- Keine Scraper, kein Umgehen von Bot-Schutz.
- Jede Reihe mit Quell-URL, `sha256`, Periode und Abrufzeit.
- **Höchstalter:** Monatsreihen 75 Tage, Quartalsreihen 150 Tage, Jahresreihen 450 Tage. Ältere Werte bleiben datiert
  sichtbar, zählen aber nicht.

## Offene Punkte

- FRED aus GitHub Actions prüfen, mit einem Abruf.
- Methodenfrage zu Stufe 2 (Formel der Treiber-Prognose) vor dem Bau.
- Liste der Treiber je Branche (124 Branchen) als Entwurf zur Prüfung durch den Nutzer.
