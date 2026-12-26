# Tägliche Plausibilitätsprüfung (`plausibilitaet_v1`, P62, 24.12.2026)

**Anlass:** Mehrere Datenfehler fielen erst bei Einzelprüfungen auf. Beim Ausfall der Yahoo-Abschlüsse am 15.12. vergingen zwei Tage. Entscheidung des Nutzers: Ausfallwarnung und Titelliste, beides auf der Startseite.

**Ablauf:** Workflow `aenderungen` nach jedem `precompute-3tage`. `plausibilitaet.py` schreibt `daten/cf_plausibilitaet.json` und den Vergleichsstand `daten/plausibilitaet/stand.json`. Scheitert die Prüfung, läuft die Änderungsliste trotzdem.

Nur Messung: `scoreContribution` 0, keine Wirkung auf Fair Value, Score oder Urteil.

## Ausfallwarnung

Überwacht werden 17 Angaben (Abschluss, Aktienbasis, Quartalszahlen, Schätzungen, Analystenziel, Marktvergleich, Fair Value u. a.) und der amtliche Zins je Währung.

| Regel | Wert | Begründung |
|---|---|---|
| Meldung | mindestens 30 Titel **und** 10 % | darunter normales Schwanken |
| Gesamtzahl | muss ebenfalls um 30 und 10 % fallen | sonst meldet ein Tausch der Titel einen Ausfall |
| Vergleich | letzte 7 Tage | fängt auch schleichende Ausfälle |
| Ende | wenn die Angabe zurück ist, spätestens nach 30 Tagen | danach dauerhafter Zustand |
| Regeländerung | nur bei gerechneten Größen (Fair Value, DCF u. a.) als mögliche Ursache genannt, Ende nach 7 Tagen | eine ausgefallene Quelle erklärt sie nie |

## Auffällige Titel

| Regel | Auffällig außerhalb von |
|---|---|
| Gewinn ÷ Aktien gegen berichtetes EPS (gleiche Währung) | 0,75 bis 1,33 |
| Fair Value gegen Analystenziel, Fair Value gegen Kurs, Prognose-EPS gegen EPS | 1/3 bis 3 |
| Analystenziel gegen Kurs | 0,5 bis 2 |
| KGV × EPS und KBV × Buchwert gegen Kurs | 0,9 bis 1,1 |
| Kurs × Aktien gegen Marktwert (ohne Pence-Titel) | 0,8 bis 1,25 |
| Kurs gegen 52-Wochen-Spanne | 5 % darüber oder darunter |
| EBITDA-Marge, Bruttomarge, Eigenkapitalrendite, EV/EBITDA | −300 bis 100, ±100, ±300, 0 bis 100 |
| Jahresabschluss vorhanden, aber nicht genutzt | mit belegtem Grund |

„Neu“ heißt: in den letzten 3 Tagen aufgetreten. Setzt ein Fall höchstens 7 Tage aus, behält er sein Datum. Titel, deren Abschluss wegen eines gemeldeten Ausfalls fehlt, stehen nur dort. Die Schwellen sind gesetzt, nicht kalibriert.

## Messung (53 Läufe vom 08.12. bis 24.12., nachgerechnet aus Git)

| Lauf | Meldung | Titel |
|---|---|---:|
| 15.12. 00:02 UTC | Jahresabschluss, Buchwert je Aktie | 842, 834 |
| 23.12. 23:38 UTC | Zins EUR | 302 |
| 24.12. 04:17 UTC | Zins GBP, Marktvergleich im Risikoscore | 113, 1.338 |

- Alle vier Ausfälle erscheinen im ersten betroffenen Lauf, der erste endet am 19.12. mit der Rückkehr der Daten. In den übrigen 40 Läufen gab es keine Meldung, also keinen Fehlalarm.
- Die erste Fassung meldete ab dem 19.12. fälschlich 66 fehlende DCF: Während des Ausfalls hatten andere Titel vorübergehend einen DCF. Deshalb muss auch die Gesamtzahl fallen.
- Titelliste am 24.12.: 210 Titel, davon 123 mit ungenutztem Abschluss. An den meisten Tagen kommen 0 bis 24 Titel neu dazu, am 19.12. waren es 48, als der Ausfall endete.
- Der mitgelieferte Stand stammt aus dieser Nachrechnung. So sind Beginn und offene Ausfälle bekannt.

## Grenzen

- Die Widerspruchsregeln hätten den falschen Fair Value von Maersk, Rockwool und Micron nicht gefunden. Maersk, Rockwool und Prosus erscheinen über „Abschluss nicht genutzt“.
- Auffällig heißt nicht falsch: Holdings und Immobilienfirmen haben oft EBITDA-Margen über 100 %, Firmen mit hohen Rückkäufen eine hohe Eigenkapitalrendite.
- Verzerrung: Titel ohne Gewinn oder ohne Analysten durchlaufen weniger Regeln und fallen seltener auf. Eine leere Liste heißt nicht fehlerfrei.
- Ausfälle unter 30 Titeln werden nicht gemeldet, auch nicht der Zins kleiner Währungen.
- Geprüft werden 1.340 von 1.342 Titeln; zwei haben keine eindeutige Notierung.

## Durchsicht der 144 auffälligen Titel (26.12.2026, P79)

Stand 05:32 UTC, 144 Titel mit 173 Meldungen.

| Regel | Meldungen | Ergebnis |
|---|---:|---|
| Abschluss nicht genutzt | 52 | 42 eigener Fehler in der Bestätigung (`YAHOO_ABSCHLUSS.md`), 5 warten auf den neuen Jahresbericht, 4 seit 14 Uhr UTC bestätigt, FLSmidth offen (Quelle meldet Gewinn 0) |
| Gewinn ÷ Aktien gegen EPS | 22 | 8 durch neue Aktien nach dem Bilanzstichtag (siehe unten), 1 falsche Aktienzahl (Investec), 13 erklärbar: Vorzugs- und Hybridkapital, Minderheiten, Verwässerung, aufgegebene Geschäfte, Zusammenschluss kurz vor dem Stichtag, Rundung |
| KGV × EPS gegen Kurs | 3 | Fehlalarm: Die Prüfung rechnete mit dem auf 2 Stellen gerundeten EPS (easyJet, Glencore, Informa). Behoben |
| Fair Value gegen Ziel und Kurs | 42 | keine falschen Eingaben gefunden, eine Prognose offen (Nordic Semiconductor, Währung der Schätzung). 11 Werte liegen genau auf der Untergrenze von 30 % des Kurses |
| Prognose gegen EPS | 13 | Vorjahr durch Einmaleffekte oder Zyklus gedrückt, plausibel |
| EV/EBITDA, EBITDA-Marge, Eigenkapitalrendite | 34 | erwartet: Holdings, Immobilien, junge Firmen, Rückkäufe |
| Analystenziel gegen Kurs | 7 | Kurs stark gefallen, Ziele hinken nach |

An Unternehmensmeldungen oder Berichten geprüft sind OTE, CVC, easyJet, Investec, PPC, Pennon, Kimberly-Clark und Skyworks. Die übrigen Einordnungen stützen sich auf den Vergleich der gespeicherten Quellen.

**Offen, Methode nötig:**
- **Neue Aktien nach dem Bilanzstichtag:** Bei 13 Titeln liegt die heutige Aktienzahl mehr als 25 % über der des Abschlusses (Fusion oder Kapitalerhöhung). Altes Eigenkapital und EBITDA werden durch die neue Aktienzahl geteilt. 11 davon haben einen Fair Value: Aedifica, Devon, Fifth Third, Huntington, Kimberly-Clark, Strategy, Pennon, PPC, Skyworks, Vivmark, Waters.
- **Investec:** Buchwert je Aktie 9,69 £ statt der gemeldeten 6,37 £. Das Eigenkapital umfasst beide Gesellschaften, die Aktienzahl nur Investec plc.

**Genaues EPS:** Die Gegenproben nutzen das EPS der Bewertung (4 Stellen), wenn es gerundet zur Zeile passt. Wirkung: genau die 3 Fehlalarme entfallen, sonst ändert sich nichts.
