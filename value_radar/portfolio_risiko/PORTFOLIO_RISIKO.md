# Portfoliorisiko (`portfolio_risiko_v1`, P68, seit 24.12.2026)

Eingaben für den Abschnitt „Risiko im ganzen Portfolio“ der App: Monatsrenditen in Euro für alle Titel des Universums.
Das Portfolio selbst (Titel, Beträge) kennt nur die App; sie rechnet auch die Ergebnisse (`src/lib/portfolio-risiko.ts` in `valueapp-cf`).
Kontext mit `scoreContribution: 0`. Keine Vorhersage, keine Verlustwahrscheinlichkeit.

## Regeln

| Punkt | Regel | Begründung |
|---|---|---|
| Kurse | `cf_monatsrenditen_archiv.json`, dividendenbereinigt, höchstens 7 Tage alt | geprüfte eigene Quelle |
| Währung | Umrechnung in Euro mit dem letzten EZB-Kurs je Monat; URL und `sha256` stehen in der Datei | Sicht des Anlegers im Euroraum |
| Zeitraum | ein gemeinsames Fenster, 48 bis 60 Monate; ein Monat zählt, wenn 90 % der Titel ihn haben | alle Titel durchlaufen dieselben Marktphasen |
| Titel ohne volles Fenster | offen, mit Grund | ein junger Titel würde sonst das schwache Jahr 2022 auslassen |
| Vergleichsgruppen | mittlerer Gleichlauf je Branche, Sektor, Rest, jeweils auch nur für US-Börsen; ab 200 Paaren | Grundlage der Glättung |
| Fehler | alte Datei bleibt, Schritt meldet `::warning::` | die App lehnt Dateien über 10 Tage ab |

Die EZB-Datei ist dieselbe wie bei `ecb_fx.py`. Die zuerst geplante Datenschnittstelle der EZB antwortete im Test nur einmal;
480 Monatskurse aus beiden Quellen stimmen überein.

## Messung (Datenstand 24.12.2026)

- 1.285 von 1.340 Titeln haben das volle Fenster (58 Monate, Februar 2022 bis November 2026). Offen: 44 mit zu kurzer Historie, 11 ohne Kurshistorie.
- Mittlerer Gleichlauf: Branche 0,31 (US 0,44), Sektor 0,24 (US 0,33), Rest 0,15 (US 0,22).
- **Wie stabil ist das?** Erste gegen zweite Hälfte des Zeitraums, Zufallsportfolios:
  - Risikoanteile hängen nur mäßig zusammen (Median 0,36; mit halber Glättung 0,39). Daher die Glättung und der Hinweis „grobe Orientierung“.
  - Die drei größten Risikoträger trugen danach im Median das 1,3-Fache ihres Geldanteils.
  - Die drei engsten Paare fielen von 0,67 auf 0,26. In derselben Branche hielt sich ein Gleichlauf ab 0,70 deutlich besser (danach 0,56 bis 0,76) als sonst (0,31). Daher zeigt die App nur Paare derselben Branche.

## Verzerrungen und Grenzen

- Gerechnet wird mit den heutigen Titeln. Man hält oft, was gut gelaufen ist; der Rückblick sieht deshalb eher zu gut aus.
- Fehlende Titel sind meist jung und schwanken oft stärker. Die App nennt sie mit Grund und bleibt offen, wenn für mehr als ein Drittel die Historie fehlt.
- Der Einbruch 2020 liegt vor dem Zeitraum. Rückgänge innerhalb eines Monats sind nicht sichtbar.
- Die Anteile werden monatlich zurückgesetzt; Käufe, Verkäufe, Kosten und Steuern fehlen.

## Lauf

Schritt in `daily-risk.yml` nach `treiber_messung.py`; Dauer etwa 3 Sekunden, Datei etwa 0,7 MB.
Tests: `python -m unittest discover -s value_radar/portfolio_risiko -p 'test_*.py'` (8).
