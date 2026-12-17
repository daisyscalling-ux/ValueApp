# Long/Short in der Pipeline (`long_short_ep_sector_v1`)

Stand: 30.11.2026, Entscheidungen des Nutzers. Ausführliche Begründung, Regeln und Grenzen stehen in der App-Doku
`valueapp-cf/LONG-SHORT.md`. Die Regeln sind dort und hier identisch.

## Was die Pipeline macht
- `long_short.py` läuft täglich im Workflow `fv-verlauf` nach dem Signalvergleich und schreibt
  `daten/cf_long_short.json`, nur wenn sich der Inhalt geändert hat.
- **`heute`:** die Long- und Short-Liste (je 20, höchstens 3 je Sektor) aus dem aktuellen Universum, mit Kontext je Titel.
- **`messung`:** Long gegen Short je Zeitraum, für die Liste und die ganzen Fünftel. Gerechnet wird aus
  `daten/signal_staende`: Die Auswahl wird für jeden gespeicherten Tag mit denselben Regeln nachgerechnet, deshalb sind keine
  eigenen Kursdaten nötig.
- **Rendite:** wie im Vorwärtstest, also geprüfte Schlusskurse, Währung, ISIN und Splits; marktbereinigt gegen den Median der
  Region.
- **Starttage:** erst ab dem 21.11.2026 (geprüfte Schlusskurse).

## Änderung am Signalvergleich
Der Tagesstand trägt seit 30.11.2026 `fx_offen` (Abschluss- und Kurswährung ohne Umrechnung), damit der Währungskonflikt
auch in der Messung ausgeschlossen wird. Ältere Stände kennen das Feld nicht; betroffen sind 2 Titel (TBC Bank, Bank of
Georgia).

## Stand 30.11.2026
- **Bewertet:** 1.140 Titel, je 248 im Fünftel.
- **Offen:** 158 in Gruppen unter 10 Titeln, 23 ohne Gewinn je Aktie, 17 mit Einmaleffekt, 2 mit Währungskonflikt.
- **Abgleich mit der App:** identisch.
- **Messung:** noch kein Zeitraum fällig; erste Monatswerte ab etwa 21.12.2026.

## Umsetzbarkeit und Paare (seit 30.11.2026, nur Hinweis)
- **`umsetzbarkeit()`** berechnet je Titel der Fünftel eine Ampel aus drei Quellen:
  - Kursstatistik aus `cf_risk.json` (Schwankung, Abstand zum 200-Tage-Schnitt, höchstens 36 Stunden alt);
  - nächster Bekanntgabetag aus der Ergänzungsdatei (`marktreaktion`);
  - Börsenwert in EUR (EZB-Kurs `cf_ecb_fx.json`).

  Die Konstanten sind dieselben wie in der App. Die Datei enthält die Rohwerte (`eingaben`), damit die App die Ampel selbst
  nachrechnet.
- **`paare()`:** je Long-Titel der Liste der Short-Titel derselben Gruppe, beide Ampeln nicht rot und nicht offen.
- **`ampel_schreiben()`:** speichert täglich die Ampelfarben der Fünftel unter `daten/long_short/ampel/JJJJ-MM-TT.json`,
  einmal je Tag. `messen()` trennt damit die Fünftel nach Farbe (`nach_ampel`).
- **Stand 30.11.:** Long-Fünftel 199 grün, 40 gelb, 8 rot, 1 offen; Short-Fünftel 139, 77, 28, 4. 19 Paare. Die Datei ist
  34 KB groß.

## Setups für 1–4 Wochen (`trade_setup_v1`, seit 30.11.2026)
- **`setups.py`:** Score je Titel und Richtung aus Drift nach Zahlen, Momentum 12-1, Trend, 1-Monats-Stärke und RSI-Lage,
  dazu Status und Risikoplan. Regeln und Begründung stehen im Kopf der Datei und in `valueapp-cf/LONG-SHORT.md`.
- **Daten:** Kursstatistik `cf_risk.json` mit dem neuen Block `technik` (App-Kopie `risk-statistics.ts`, kommt aus den
  täglichen Kursreihen von `daily-risk`) und die Marktreaktion aus der Ergänzungsdatei (letzte Meldung, nächster Termin).
- **Täglich:** `cf_long_short.json` erhält den Block `setups` (je Seite höchstens 20, mit Rohwerten für die App). Der
  Tagesstand aller angezeigten Setups wird für die Messung gespeichert (`daten/long_short/setups`).
- **`messen()`:** nach 2 und 4 Wochen (±4 Tage) aus den Signalständen. Gemessen werden die Rendite in Richtung gegen den
  Regionsmedian, die Trefferquote und ob zuerst das Ziel oder der Stopp erreicht wurde (Tagesschlusskurse).
- **Abgleich mit der App:** 120 von 120 Bewertungen identisch (Stichprobe 60 Titel, 30.11.).
- **Live-Plan (seit 30.11.2026):** Je Setup steht das Yahoo-Symbol aus der Ergänzungsdatei derselben Notierung in der Datei
  (`yahoo`, nur bei gültigem Format). Damit holt die App den laufenden Kurs für Stopp und Ziel. Auswahl und Messung bleiben
  der Tagesstand.
- **Erster Lauf:** Bis `daily-risk` die neuen technischen Werte geschrieben hat (≤ 36 Stunden), sind alle Titel offen und
  die Liste ist leer.

## Tests
`test_long_short.py` (13) und `test_setups.py` (7), aufgenommen in `fv-verlauf`.

## Regelstand aus den Zeilen (17.12.2026, P37, eigener Fehler)

- **Fehler:** `liste_aus_universum` hat `heute.fv_regeln` nach der Uhrzeit des Universumsstands gesetzt (`fv_regeln(stand)`). Den Signalvergleich und den Vorwärtstest hatte ich mit P34 schon auf die Kennung in den Zeilen umgestellt, Long/Short nicht.
- **Regel:** Long/Short übernimmt den Regelstand jetzt aus `stand_aus_universum`, also aus derselben Quelle wie der Signalvergleich:
  - Tragen alle Zeilen dieselbe bekannte Kennung, gilt diese.
  - Fehlt die Kennung, wird nach der Uhrzeit zugeordnet; das betrifft nur Stände vor dem 15.12.
  - Bei gemischten oder unbekannten Kennungen steht `unbekannt` da.
  - Neues Feld `fv_regeln_quelle` mit `zeile` oder `zeit`.
- **Messung:** 24 Versionen von `cf_long_short.json` seit 13.12. geprüft. In allen 24 war die Kennzeichnung trotzdem richtig, weil kein Lauf in die Zeit zwischen Merge und Schnittzeit fiel. Kein Programm in App oder Pipeline liest das Feld.
- **Probelauf** (Stand 17.12. 20:05): Listen, Ampeln und Regelstand sind unverändert; neu ist nur `fv_regeln_quelle: zeile`.
- **Tests:** `test_long_short.py` +1 mit 4 Fällen: Zeilen gegen Uhrzeit, gemischt, unbekannte Kennung, alter Stand ohne Kennung.
