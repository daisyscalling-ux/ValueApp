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

## Tests
`test_long_short.py` (9), aufgenommen in `fv-verlauf`.
