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

## Tests
`test_long_short.py` (13), aufgenommen in `fv-verlauf`.
